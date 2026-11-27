// Package core contains the same decision code in ordinary and simulated builds.
// It has no clock, I/O, goroutines, interface dependencies, or simulation flag.
package core

// MaxValueBytes bounds one operation's payload. A driver must also bound its inbox.
const MaxValueBytes = 4096

type EventKind uint8

const (
	Submit EventKind = iota + 1
	WriteCompleted
	DeadlineReached
)

// WriteOutcome describes an operation that has finished at the adapter boundary.
// NotApplied is a guarantee that it did not apply, not an arbitrary I/O error.
type WriteOutcome uint8

const (
	Applied WriteOutcome = iota + 1
	NotApplied
)

type Event struct {
	Kind      EventKind
	Request   uint64 // Submit only; assigned uniquely by the caller for this run.
	Operation uint64 // Completion and deadline correlation, not a durable idempotency key.
	Value     string // Submit only; immutable value data.
	Outcome   WriteOutcome
}

type EffectKind uint8

const (
	StoreWrite EffectKind = iota + 1
	ArmDeadline
	Reply
)

type ReplyOutcome string

const (
	Succeeded ReplyOutcome = "success"
	Failed    ReplyOutcome = "failed"
	Unknown   ReplyOutcome = "unknown"
	Busy      ReplyOutcome = "busy"
	Invalid   ReplyOutcome = "invalid"
)

type Effect struct {
	Kind      EffectKind
	Operation uint64
	Request   uint64
	Value     string
	Outcome   ReplyOutcome
}

type pendingWrite struct {
	operation uint64
	request   uint64
	value     string
	replied   bool
}

// State admits at most one unresolved write. Its zero value is ready to use.
// A deadline replies Unknown but retains the slot until the adapter completes:
// stopping a caller's wait does not cancel, roll back, or finish a storage write.
type State struct {
	nextOperation uint64
	pending       *pendingWrite
}

// View is a value snapshot for diagnostics and test traces, not a restore format.
type View struct {
	LastOperation    uint64
	PendingOperation uint64
	PendingRequest   uint64
	PendingValue     string
	ReplySent        bool
}

func (s *State) Snapshot() View {
	v := View{LastOperation: s.nextOperation}
	if s.pending != nil {
		v.PendingOperation = s.pending.operation
		v.PendingRequest = s.pending.request
		v.PendingValue = s.pending.value
		v.ReplySent = s.pending.replied
	}
	return v
}

// OnEvent advances exclusively owned state without performing the returned work.
// Request IDs must be unique and nonzero within this State's lifetime. A driver
// creates these IDs; replaying a user's business command is a different concern.
// Unknown/duplicate operation completions and stale deadlines are harmless.
func OnEvent(s *State, e Event) []Effect {
	switch e.Kind {
	case Submit:
		if e.Request == 0 || len(e.Value) > MaxValueBytes {
			return []Effect{{Kind: Reply, Request: e.Request, Outcome: Invalid}}
		}
		if s.pending != nil {
			return []Effect{{Kind: Reply, Request: e.Request, Outcome: Busy}}
		}
		if s.nextOperation == ^uint64(0) {
			panic("operation ID exhausted")
		}
		s.nextOperation++
		s.pending = &pendingWrite{
			operation: s.nextOperation,
			request:   e.Request,
			value:     e.Value,
		}
		return []Effect{
			{Kind: StoreWrite, Operation: s.nextOperation, Value: e.Value},
			{Kind: ArmDeadline, Operation: s.nextOperation},
		}

	case DeadlineReached:
		p := s.pending
		if p == nil || e.Operation != p.operation || p.replied {
			return nil
		}
		p.replied = true
		return []Effect{{
			Kind: Reply, Operation: p.operation, Request: p.request,
			Value: p.value, Outcome: Unknown,
		}}

	case WriteCompleted:
		p := s.pending
		if p == nil || e.Operation != p.operation {
			return nil
		}
		if e.Outcome != Applied && e.Outcome != NotApplied {
			panic("adapter completion must be Applied or NotApplied")
		}
		s.pending = nil
		if p.replied {
			return nil // A late result cannot produce a second terminal response.
		}
		outcome := Failed
		if e.Outcome == Applied {
			outcome = Succeeded
		}
		return []Effect{{
			Kind: Reply, Operation: p.operation, Request: p.request,
			Value: p.value, Outcome: outcome,
		}}
	default:
		panic("unknown internal event kind")
	}
}
