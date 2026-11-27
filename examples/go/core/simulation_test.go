package core_test

import (
	"fmt"
	"math/rand"
	"reflect"
	"sort"
	"strings"
	"testing"

	"github.com/ravinsharma7/advance-testing/examples/go/core"
)

// Everything in this file is test-only: go build ignores *_test.go.
// The model represents atomic writes indexed by operation ID. It does not claim
// to reproduce a SQL engine, filesystem, operating-system scheduler, or network.
type modelOperation struct {
	value   string
	outcome core.WriteOutcome // Zero means accepted but not yet applied/failed.
}

type world struct {
	t          *testing.T
	state      core.State
	ops        map[uint64]*modelOperation
	stored     map[uint64]string
	requests   map[uint64]string
	accepted   map[uint64]uint64 // Driver-observed request -> submitted operation.
	deadlines  map[uint64]bool
	replies    []core.Effect
	trace      []string
}

func newWorld(t *testing.T) *world {
	t.Helper()
	return &world{
		t: t, ops: make(map[uint64]*modelOperation),
		stored: make(map[uint64]string), requests: make(map[uint64]string),
		accepted: make(map[uint64]uint64), deadlines: make(map[uint64]bool),
	}
}

func (w *world) submit(request uint64, value string) uint64 {
	w.t.Helper()
	if _, exists := w.requests[request]; exists || request == 0 {
		w.t.Fatal("driver must supply unique, nonzero request IDs")
	}
	w.requests[request] = value
	w.deliver(core.Event{Kind: core.Submit, Request: request, Value: value})
	return w.state.Snapshot().PendingOperation
}

func (w *world) deliver(event core.Event) {
	w.t.Helper()
	effects := core.OnEvent(&w.state, event)
	for _, effect := range effects {
		switch effect.Kind {
		case core.StoreWrite:
			if event.Kind != core.Submit || event.Request == 0 {
				w.t.Fatal("write must belong to the submitted request")
			}
			if _, exists := w.ops[effect.Operation]; exists {
				w.t.Fatal("operation ID was reused")
			}
			if len(w.ops) >= 64 {
				w.t.Fatal("test model operation limit exceeded")
			}
			w.accepted[event.Request] = effect.Operation
			w.ops[effect.Operation] = &modelOperation{value: effect.Value}
		case core.ArmDeadline:
			w.deadlines[effect.Operation] = false
		case core.Reply:
			w.replies = append(w.replies, effect)
		default:
			w.t.Fatalf("unknown effect: %+v", effect)
		}
		w.check() // Check at the observation, not only at the end of a run.
	}
	w.record(fmt.Sprintf("event=%+v effects=%+v", event, effects))
	w.check()
}

// apply changes model storage. It deliberately does NOT notify the application.
func (w *world) apply(operation uint64) {
	w.t.Helper()
	op, ok := w.ops[operation]
	if !ok || op.outcome != 0 {
		w.t.Fatal("apply requires an unresolved submitted operation")
	}
	w.stored[operation] = op.value
	op.outcome = core.Applied
	w.record(fmt.Sprintf("apply=%d", operation))
	w.check()
}

// fail promises that this operation did not apply and cannot apply later.
func (w *world) fail(operation uint64) {
	w.t.Helper()
	op, ok := w.ops[operation]
	if !ok || op.outcome != 0 {
		w.t.Fatal("fail requires an unresolved submitted operation")
	}
	op.outcome = core.NotApplied
	w.record(fmt.Sprintf("fail=%d", operation))
	w.check()
}

// complete controls when the core OBSERVES the outcome. Calling it twice models
// duplicate delivery; it neither applies a write nor invents a canned success.
func (w *world) complete(operation uint64) {
	w.t.Helper()
	op, ok := w.ops[operation]
	if !ok || op.outcome == 0 {
		w.t.Fatal("completion requires an operation that applied or failed")
	}
	w.deliver(core.Event{
		Kind: core.WriteCompleted, Operation: operation, Outcome: op.outcome,
	})
}

func (w *world) deadline(operation uint64) {
	w.t.Helper()
	if _, ok := w.deadlines[operation]; !ok {
		w.t.Fatal("deadline was never armed")
	}
	w.deadlines[operation] = true
	w.deliver(core.Event{Kind: core.DeadlineReached, Operation: operation})
}

// This oracle uses externally observed replies and model storage, not core
// phases or core helpers. A reply cannot be justified by the core's own belief.
func checkReplies(replies []core.Effect, stored map[uint64]string, requests map[uint64]string, accepted map[uint64]uint64) error {
	seen := make(map[uint64]bool)
	for _, reply := range replies {
		expected, known := requests[reply.Request]
		if !known {
			return fmt.Errorf("reply to unknown request %d", reply.Request)
		}
		if seen[reply.Request] {
			return fmt.Errorf("request %d received two terminal replies", reply.Request)
		}
		seen[reply.Request] = true
		if reply.Outcome == core.Succeeded || reply.Outcome == core.Failed || reply.Outcome == core.Unknown {
			operation, ok := accepted[reply.Request]
			if !ok || reply.Operation != operation {
				return fmt.Errorf("request %d was settled by the wrong operation", reply.Request)
			}
		}
		if reply.Outcome == core.Succeeded {
			value, ok := stored[reply.Operation]
			if !ok || value != expected || reply.Value != expected {
				return fmt.Errorf("success for operation %d is not backed by storage", reply.Operation)
			}
		}
	}
	return nil
}

func (w *world) check() {
	w.t.Helper()
	if err := checkReplies(w.replies, w.stored, w.requests, w.accepted); err != nil {
		w.t.Fatalf("%v\ntrace:\n%s", err, strings.Join(w.trace, "\n"))
	}
}

func (w *world) record(action string) {
	keys := make([]uint64, 0, len(w.stored))
	for operation := range w.stored {
		keys = append(keys, operation)
	}
	sort.Slice(keys, func(i, j int) bool { return keys[i] < keys[j] })
	var storage strings.Builder
	for _, operation := range keys {
		fmt.Fprintf(&storage, "%d=%q;", operation, w.stored[operation])
	}
	w.trace = append(w.trace, fmt.Sprintf(
		"%s state=%+v stored={%s}", action, w.state.Snapshot(), storage.String(),
	))
}

func TestWriteHistories(t *testing.T) {
	cases := []struct {
		name    string
		actions []string
		want    core.ReplyOutcome
		stored  bool
	}{
		{"completion_before_deadline", []string{"apply", "complete", "deadline"}, core.Succeeded, true},
		{"commit_then_timeout_then_late_result", []string{"apply", "deadline", "complete"}, core.Unknown, true},
		{"timeout_before_apply", []string{"deadline", "apply", "complete"}, core.Unknown, true},
		{"definite_failure", []string{"fail", "complete", "deadline"}, core.Failed, false},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			w := newWorld(t)
			operation := w.submit(1, "note revision 4")
			for _, action := range tc.actions {
				switch action {
				case "apply":
					w.apply(operation)
				case "fail":
					w.fail(operation)
				case "complete":
					w.complete(operation)
				case "deadline":
					w.deadline(operation)
				}
			}
			if len(w.replies) != 1 || w.replies[0].Outcome != tc.want {
				t.Fatalf("want one %q reply, got %+v", tc.want, w.replies)
			}
			_, exists := w.stored[operation]
			if exists != tc.stored || w.state.Snapshot().PendingOperation != 0 {
				t.Fatalf("unexpected final storage or unresolved operation: %+v", w.state.Snapshot())
			}
			t.Log(strings.Join(w.trace, "\n"))
		})
	}
}

func TestTimeoutKeepsTheOutstandingOperationBounded(t *testing.T) {
	w := newWorld(t)
	first := w.submit(1, "first")
	w.deadline(first)
	w.submit(2, "rejected while the old write is unresolved")
	if len(w.ops) != 1 || len(w.replies) != 2 || w.replies[1].Outcome != core.Busy {
		t.Fatalf("timeout freed unresolved work prematurely: %+v", w.replies)
	}
	w.apply(first)
	w.complete(first)
	third := w.submit(3, "third")
	w.apply(third)
	w.complete(third)
	if len(w.replies) != 3 || w.replies[0].Outcome != core.Unknown || w.replies[2].Outcome != core.Succeeded {
		t.Fatalf("expected unknown, busy, success; got %+v", w.replies)
	}
}

func TestDuplicateAndStaleCompletions(t *testing.T) {
	w := newWorld(t)
	first := w.submit(1, "first")
	w.apply(first)
	w.complete(first)
	second := w.submit(2, "second")
	w.complete(first) // Old result cannot settle the second request.
	w.deadline(first)
	w.deliver(core.Event{Kind: core.WriteCompleted, Operation: 999, Outcome: core.Applied})
	if w.state.Snapshot().PendingOperation != second || len(w.replies) != 1 {
		t.Fatal("stale event changed the active operation")
	}
	w.apply(second)
	w.complete(second)
	w.complete(second) // Duplicate delivery after success is also harmless.
	if len(w.replies) != 2 || w.replies[1].Request != 2 || w.replies[1].Outcome != core.Succeeded {
		t.Fatalf("expected both requests to succeed once: %+v", w.replies)
	}
}

func TestOracleRejectsPrematureSuccess(t *testing.T) {
	badReply := core.Effect{Kind: core.Reply, Request: 1, Operation: 1, Value: "x", Outcome: core.Succeeded}
	requests := map[uint64]string{1: "x"}
	accepted := map[uint64]uint64{1: 1}
	if err := checkReplies([]core.Effect{badReply}, map[uint64]string{}, requests, accepted); err == nil {
		t.Fatal("oracle accepted success before storage changed")
	}
	unknown := badReply
	unknown.Outcome = core.Unknown
	if err := checkReplies([]core.Effect{unknown, badReply}, map[uint64]string{1: "x"}, requests, accepted); err == nil {
		t.Fatal("oracle accepted success after a terminal Unknown reply")
	}
}

func TestOracleRejectsWrongOperationWithTheSameValue(t *testing.T) {
	wrong := core.Effect{Kind: core.Reply, Request: 1, Operation: 2, Value: "same", Outcome: core.Succeeded}
	requests := map[uint64]string{1: "same", 2: "same"}
	accepted := map[uint64]uint64{1: 1, 2: 2}
	stored := map[uint64]string{1: "same", 2: "same"}
	if err := checkReplies([]core.Effect{wrong}, stored, requests, accepted); err == nil {
		t.Fatal("oracle accepted another operation just because its payload matched")
	}
}

func TestOversizedRequestIsRejected(t *testing.T) {
	w := newWorld(t)
	w.submit(1, strings.Repeat("x", core.MaxValueBytes+1))
	if len(w.ops) != 0 || len(w.replies) != 1 || w.replies[0].Outcome != core.Invalid {
		t.Fatalf("oversized request was not rejected before work: %+v", w.replies)
	}
	if w.state.Snapshot().PendingOperation != 0 {
		t.Fatal("rejected request occupied the write slot")
	}
}

// The input bytes choose among enabled actions in a stable order. An outcome
// cannot be delivered before an apply/fail action establishes that outcome.
func runSchedule(t *testing.T, choices []byte) []string {
	t.Helper()
	w := newWorld(t)
	cursor := 0
	for request := uint64(1); request <= 8; request++ {
		operation := w.submit(request, fmt.Sprintf("value-%d", request))
		steps := 0
		for w.state.Snapshot().PendingOperation != 0 {
			steps++
			if steps > 3 {
				t.Fatal("enabled-action model failed to finish within its bound")
			}
			actions := make([]string, 0, 3)
			if w.ops[operation].outcome == 0 {
				actions = append(actions, "apply", "fail")
			} else {
				actions = append(actions, "complete")
			}
			if !w.deadlines[operation] {
				actions = append(actions, "deadline")
			}
			choice := 0
			if len(choices) > 0 {
				choice = int(choices[cursor%len(choices)]) % len(actions)
			}
			cursor++
			switch actions[choice] {
			case "apply":
				w.apply(operation)
			case "fail":
				w.fail(operation)
			case "complete":
				w.complete(operation)
			case "deadline":
				w.deadline(operation)
			}
		}
		if len(w.replies) != int(request) {
			t.Fatalf("request %d failed to finish with exactly one reply", request)
		}
	}
	return w.trace
}

func TestSeededSchedulesReplayExactly(t *testing.T) {
	distinct := make(map[string]bool)
	for seed := int64(0); seed < 24; seed++ {
		rng := rand.New(rand.NewSource(seed))
		choices := make([]byte, 32)
		if _, err := rng.Read(choices); err != nil {
			t.Fatal(err)
		}
		first := runSchedule(t, choices)
		second := runSchedule(t, choices)
		if !reflect.DeepEqual(first, second) {
			t.Fatalf("same input choices did not replay for seed %d", seed)
		}
		distinct[strings.Join(first, "\n")] = true
	}
	if len(distinct) < 2 {
		t.Fatal("schedule generation did not explore distinct histories")
	}
}

func FuzzSchedule(f *testing.F) {
	f.Add([]byte{0})
	f.Add([]byte{1})
	f.Add([]byte{2, 0, 1})
	f.Fuzz(func(t *testing.T, choices []byte) {
		if len(choices) > 128 {
			choices = choices[:128]
		}
		runSchedule(t, choices)
	})
}
