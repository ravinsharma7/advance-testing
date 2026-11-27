# Architecture and contracts

## Two executions of the same decision code

The paths below are alternatives. A production run and a simulation run each have their own state instance.

```mermaid
flowchart TB
    P["Production driver"] -->|"Event"| C["Shared on_event"]
    T["Simulation driver"] -->|"Event"| C
    C <-->|"Read and update"| S["Owned state"]
    C -->|"Effect"| A["Real adapter"]
    C -->|"Effect"| B["Modeled environment"]
    A -->|"Completion event"| P
    B -->|"Completion event"| T
    T -->|"History"| O["Oracle"]
    B -->|"Stored state"| O
```

The driver chooses or receives the next event. The core performs a synchronous transition. The adapter interprets effects. The oracle observes state and history without deciding the application's next action.

These roles can be functions and ordinary data structures in one process. A diagram arrow does not require a new queue, task, network request, or serialization step.

## The two moments in a storage operation

```mermaid
sequenceDiagram
    participant D as Driver
    participant C as Core
    participant A as Adapter
    participant S as Store
    D->>C: Submit request
    C-->>D: Write effect with operation ID
    D->>A: Submit effect
    A->>S: Apply write
    S->>S: Stored state changes
    Note over A,S: Result delivery can be delayed separately
    S-->>A: Outcome
    A-->>D: Completion event
    D->>C: Deliver completion
    C-->>D: Reply effect if the request is still pending
```

An event is an observation. An effect is requested work. The core can update exclusively owned memory; determinism does not require copying the entire state on each call.

## Outcome contract

| Outcome | Meaning |
| --- | --- |
| Success | The adapter reports that the defined storage operation applied. |
| Definite failure | The adapter knows the operation did not apply. |
| Unknown | The caller cannot determine whether it applied. |

A timeout produces an unknown outcome in the write examples. It does not cancel an already committed write, and it does not imply that queued work could never apply later. The small examples choose one terminal caller reply; a late completion cannot produce a second terminal reply.

Correlation and durable deduplication are different responsibilities. The examples make different, explicit identity choices:

| Example | Request identity | Operation identity |
| --- | --- | --- |
| Go | Unique caller/request ID within one run | Core-generated local attempt ID for completion correlation; not durable across restarts |
| Python | Unique caller/attempt ID | Caller-supplied durable business/idempotency key, retained for an identical retry |

In Python, the operation ID is intentionally both the store's idempotency key and part of completion correlation; the request ID distinguishes callers. Do not infer cross-restart deduplication from Go's in-memory sequence counter.

## What the oracle checks

- A successful reply has corresponding stored state under the modeled contract.
- A request receives at most one terminal reply.
- A stale or duplicate completion cannot settle another request.
- A configured scenario reaches its expected response and storage outcome.
- Replaying the same explicitly controlled history gives the same observation trace.

The last two conditions matter. An implementation that never returns success could satisfy the first condition vacuously, yet be broken.

## Model limits

The models represent small stores and explicit operation histories. They do not reproduce every database's isolation level, durability, locking, query engine, filesystem, or crash behavior.

The Python real adapter uses SQLite to make contract tests concrete. Successful tests establish only the exercised adapter behavior and the stated scenario assumptions. They do not prove storage survives arbitrary power loss or that a distributed deployment provides the same guarantees.

The Go component's stateful test store is an environment model, not evidence about a real storage adapter. Its separate build-selection example establishes source selection, not full asynchronous simulation.

The examples use scripted histories and small bounded generators. Go also includes a fuzz target whose bytes select from enabled actions. This provides component simulation and reproducible traces, not exhaustive schedule exploration or control of the entire language runtime. The Go deadline action abstracts time progressing until the timer can fire; its core simulator does not model clock drift or timestamp arithmetic.

## Production/test equivalence

Test-only code may be excluded and adapters may be selected statically. The same decision core and the meanings of its inputs/outputs must remain. Test real adapter behavior at the chosen boundary as well as modeled histories above it.
