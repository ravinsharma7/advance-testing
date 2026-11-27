# Go: controlled effects and production build selection

Requires the Go language toolchain, version 1.22 or newer. These examples use
only its standard library. Run the commands below from `examples/go`.

## 1. A stateful environment model around real decision code

[`core/core.go`](core/core.go) is an ordinary library, compiled unchanged in
production and in tests. Its `OnEvent` function owns state and returns effects.
There is no mock framework, interface inheritance, clock call, or simulation
branch in that function.

[`core/simulation_test.go`](core/simulation_test.go) supplies the test driver,
storage model, scheduling choices, replay trace, and oracle. `go build` excludes
this entire file because it ends in `_test.go`.

The important distinction is between these two test-driver operations:

```go
world.apply(operation)    // The modeled write takes effect.
world.complete(operation) // Its outcome becomes visible to OnEvent.
```

The driver can deliver a deadline between those operations. It cannot invent a
successful completion before an operation has applied. It can also choose a
definite failure, which promises that the operation never applied.

### Contract and scope

- One unresolved write is admitted at a time. Additional submissions get `busy`.
- The driver supplies unique, nonzero request IDs within one run. They identify
  callers; they are not user-supplied idempotency keys.
- A timely observed success produces `success`; a definite non-application
  produces `failed`.
- A deadline produces `unknown`, because the operation might already have
  applied or might apply later. A timeout is **not** a rollback guarantee.
- After a deadline, the unresolved write retains its slot until completion.
  This bounds outstanding writes; a late completion frees the slot but does not
  send a second terminal reply.
- Duplicate completions and old operation deadlines cannot settle newer work.
- Payloads are bounded at 4096 bytes. Production drivers must also bound inboxes.

The independent oracle observes replies, driver-owned request/operation bindings,
and model storage. It checks that a request receives at most one terminal reply,
that the right operation settles it, and that every successful reply is backed
by the requested stored value. Checks run during the history, not just at
the end. Scripted tests also require the expected outcome, and generated runs
must finish each planned request, so silently replying to nobody cannot pass.

```sh
go test ./...
go test -v ./core
go test -run='^TestSeededSchedulesReplayExactly$' ./core
go test -run='^$' -fuzz='^FuzzSchedule$' -fuzztime=10s ./core
```

The fuzzer's bytes choose among a stable list of **enabled** actions. A storage
outcome cannot be delivered before an apply/fail action establishes it. Each run
contains eight requests and at most three scheduled actions per request. Seeded
tests replay the same choices and compare complete traces, with sorted storage
keys to avoid dependence on Go map iteration order.

The `deadline` action abstracts advancing until an armed timer is due and then
delivering it. This model explores ordering around timeouts, without implementing
explicit clock ticks, early-fire detection, or clock skew. The clock-selection
demo below is a separate example; it is not silently part of this scheduler.

This is a component simulator, not a replacement database. The model assumes
atomic, write-once records indexed by operation ID. Real adapters must implement
and be tested against the same contract. The example is a core library and test
harness; it does not claim to supply a deployment-ready storage adapter.

Deliberate omissions:

- There is no process restart, replication, automatic retry, or durable request
  deduplication. Operation IDs are local to one state lifetime; restart support
  would need durable identities or generations and corresponding storage rules.
- If the adapter never completes, the core remains busy after the timeout.
  Reconciliation or cancellation acknowledgement would be a separate protocol.
- The completion contract is `Applied` or `NotApplied`. An adapter that can only
  report an ambiguous final result needs an explicit reconciliation extension;
  it must not mislabel an arbitrary I/O error as `NotApplied`.
- A stale successful resource creation can require compensation in other
  systems. Ignoring duplicate write-result notifications here is appropriate
  for this example's narrow storage contract, not a universal cleanup rule.
- The simulator does not exercise real goroutine interleavings or actual storage
  durability. Keep integration tests and, where applicable, the race detector.

## 2. Compile-time selection, without a per-call backend branch

[`buildselection`](buildselection) demonstrates a separate mechanism:

| File | Included when | Implementation |
|---|---|---|
| `clock_real.go` | Default build (`!simulation`) | Real monotonic elapsed time |
| `clock_simulation.go` | `-tags simulation` | Explicitly advanced elapsed time |
| `policy.go` | Both | The identical deadline decision |

Both backends expose the same concrete `Clock`, `NewClock`, and `Now` API. The
simulation build additionally exposes `Advance` for its driver. No interface,
inheritance, runtime mode test, or mutable global clock is needed. The compiler
selects one backend's source file before compiling the package.

```sh
go run ./cmd/build-selection
go run -tags simulation ./cmd/build-selection
go test -tags simulation ./...
go build ./cmd/build-selection
```

Inspect the selected source files:

```sh
go list -f '{{.GoFiles}}' ./buildselection
go list -tags simulation -f '{{.GoFiles}}' ./buildselection
go list -f '{{.GoFiles}} / tests: {{.XTestGoFiles}}' ./core
```

The first list includes `clock_real.go`; the second includes
`clock_simulation.go`. Both include `policy.go`. The core's simulation harness
appears only in its test file list.

This clock demonstration shows **source selection**, not full deterministic
simulation. Replacing a clock does not by itself control asynchronous scheduling.
The first example demonstrates controlled completion ordering separately.

### What is actually removed?

The default build excludes the simulation clock and the component test harness.
It does not erase the application contract or guarantee that every wrapper call
vanishes. Go may inline or devirtualize eligible calls; inspect the actual build:

```sh
go build -gcflags=-m=2 ./cmd/build-selection
```

`-ldflags='-s -w'` strips symbol/debug information. It is not an adapter-removal
switch. Keep the same decision code in both builds and test both selections.

## Primary references

- [Go build and test-file selection](https://pkg.go.dev/cmd/go#hdr-Compile_packages_and_dependencies)
- [Go build constraints](https://pkg.go.dev/cmd/go#hdr-Build_constraints)
- [Compiler inlining, escape analysis, and devirtualization](https://go.dev/blog/pgo)
- [Go linker flags](https://pkg.go.dev/cmd/link)
