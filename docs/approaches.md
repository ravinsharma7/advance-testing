# Approach catalog

The choices below are independent axes: how the application is structured, where the environment is substituted, how execution is controlled, and how correctness is checked.

| Approach | Boundary | Need to implement an interface? | Production overhead / exclusion | Main limitation |
| --- | --- | --- | --- | --- |
| Pure function | Function arguments and return value | No | Ordinary computation and calls | No external interaction is exercised. |
| Explicit dependency injection | Existing or application-owned collaborator API | Optional; Go structural interfaces or Python callables can suffice | Calls may be direct or indirect; test implementation can be absent | A fake clock/store alone does not control other scheduling. |
| Event/effect core | Typed observations and requested work | No adapter interface is necessary inside the core | Message values and dispatch remain; test driver can be absent | Application must express pending work and completion semantics. |
| Static backend selection | Same API, different build-selected files | No | Unselected files excluded; no repeated mode check | Build configurations can drift unless both are checked. |
| Startup composition | Bind concrete modules/functions once | No | No repeated selection; ordinary Python/Go call costs remain | Hidden global dependencies can still escape control. |
| Stateful component simulation | Store/clock/transport contracts plus enabled actions | Depends on implementation | Usually test-only environment code | Model accuracy limits conclusions. |
| Record/replay | Recorded observations or scheduling decisions | Depends on capture boundary | Recording can have production cost if enabled | A recording represents an observed history; branching requires more state/model support. |
| Real-dependency integration tests | Actual API/database/service | No substitute required for that dependency | Test setup cost | Timing is not automatically reproducible. |
| Deterministic virtualization | Operating-system or virtual-machine environment | Often fewer application API changes | Application can remain largely ordinary | Supported environment, tooling cost, and external dependencies constrain scope. |

## What the runnable examples cover

The [Go examples](../examples/go/README.md) demonstrate an event/effect core, test-only stateful simulation, and separate build-selected backends. The [Python example](../examples/python/README.md) demonstrates concrete composition, a stateful model, a real SQLite adapter, and deployment separation.

They deliberately avoid a mocking framework, universal event bus, generic dependency-injection container, or replacement standard library. Their small boundaries make the contracts visible.

The examples include bounded generated histories and a Go fuzz target. They do not implement arbitrary goroutine/task scheduling, network packet simulation, a deterministic hypervisor, or an exhaustive model checker.

## Choosing scope

Start with the failure you need to expose. Examples include a stale search result overwriting a newer one, a timed-out write that actually committed, duplicate work after restart, and cleanup from an old generation deleting a current resource.

For a calculation, direct tests or property-based inputs may be enough. For an ordering-sensitive workflow, manually drive the same core through several legal histories. Add generated schedules after those histories and their oracle are trustworthy. Expand the environment only when a relevant failure lies below the current boundary.

This applies to components in web backends, browser applications, PWAs, Android apps, and desktop apps. It does not imply simulating their entire renderer, operating system, or framework. Those integrations retain their own tests.

## Performance discipline

The controllable boundary should usually surround meaningful operations: a job, request, document revision, or batch. Avoid sending each pixel, byte, or arithmetic step through a general dispatcher unless that granularity is required by the property being tested.

No extra queue, thread, JSON encoding, or full-state copy is implied by a diagram arrow. Prefer simple direct calls and explicit ownership. Keep event payloads stable after delivery.

Measure equivalent behavior: a version that omits retries or durability checks is not a fair performance baseline for one that implements those guarantees. Examine transition costs and allocations, then end-to-end throughput, tail latency, or UI responsiveness.

## Relationship to TigerStyle

Useful transferable practices include explicit limits, narrow logical interfaces, bounded work, and invariants. [TigerStyle](https://tigerstyle.dev/) states these principles in the context of TigerBeetle's engineering methodology. This repository adapts selected ideas; it does not claim full adherence to TigerBeetle's allocation or implementation rules in Go or Python.
