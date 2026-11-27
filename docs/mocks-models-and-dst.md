# Mocks, models, and deterministic simulation

## Is this still mocking system boundaries?

In the broad everyday use of "mocking," often yes: an application-level simulation substitutes selected environmental behavior. It is clearer to call the substitutes **test doubles**, then describe exactly what each does.

| Term | Working meaning |
| --- | --- |
| Test double | A substitute for a collaborator used by a test. |
| Stub | Supplies configured answers. |
| Fake | A simplified working implementation, such as an in-memory store. |
| Mock | Verifies expected interactions, often with configured responses. |
| Simulator | Controls a modeled execution environment; it may contain several kinds of test doubles. |

This terminology follows the distinctions presented in [Martin Fowler's Mocks Aren't Stubs](https://martinfowler.com/articles/mocksArentStubs.html). A mock need not be stateless or simplistic, and a simulator can use a simple stub when the omitted behavior is irrelevant to the property being checked.

## What stays real?

The decision code that determines ownership, retries, cancellation, stale-result handling, and responses should be the same source used by the real application.

The simulated environment supplies facts. It must not secretly make the correct application decision on the core's behalf. For example, a model store may decide whether a conditional write applied; the application must still decide how to respond to a conflict or an unknown outcome.

The [Celld write-up](https://celld.dev/docs/engineering/deterministic-simulation-testing/) describes sharing production event handlers while controlling selection, asynchronous progress, time, and storage outcomes. Its complete simulator is not public. This repository illustrates those architectural ideas independently; it does not contain or reproduce Celld's private harness.

## Simulatable data is only part of the contract

Supplying an event object makes an observation explicit. The harness also needs to decide which observations can legally occur and in which order.

Consider a conditional update:

```python
# Illustrative model, independent of the runnable examples.
def apply_write(operation):
    if store.version != operation.expected_version:
        result = CONFLICT
    else:
        store.value = operation.value
        store.version += 1
        result = APPLIED

    pending_results[operation.id] = result

def deliver_result(operation_id):
    driver.deliver(WriteCompleted(
        operation_id,
        pending_results[operation_id],
    ))
```

The model computes an outcome from state. Applying the write and delivering the result are separate actions. A legal history can therefore contain:

1. A write is submitted.
2. Storage applies it.
3. Its result is delayed or lost.
4. The application observes a timeout.
5. Later work must tolerate the unknown outcome.

By contrast, `write.return_value = SUCCESS` does not establish that anything was stored. A useful oracle must be able to detect an acknowledgement with no corresponding stored value.

The model should encode the contract of the dependency at the chosen boundary, not all implementation details. A transactional key-value model does not test SQL query construction. A message-level transport model does not test framing partial socket reads. Those omitted behaviors require real-adapter tests or a lower simulation boundary.

## Interfaces, inheritance, and APIs

An interface declaration is one way to express a contract. Other ways include a function signature, event/effect data types, a module API, or an existing socket/file boundary.

- **Go:** types satisfy interfaces by providing the required methods. An explicit inheritance declaration is unnecessary. Existing interfaces can be reused; a core returning effects may need no adapter interface at all. See [Effective Go](https://go.dev/doc/effective_go#interface_checks).
- **Python:** ordinary callables and duck typing are sufficient for small examples. `Protocol` can describe a structural contract without requiring implementations to inherit from it. See [Python typing](https://docs.python.org/3/library/typing.html#typing.Protocol).
- **Both:** own application messages where they express application meaning. Keep built-in and standard-library value types where appropriate. Wrap the capabilities needed for control; do not automatically wrap every library function.

The API is real design work. Its value comes from clarifying what the application may assume about time, completion, failure, and persistence.

## Is there a more mockless alternative?

There are several meanings of that request:

| Goal | Approach | Limit |
| --- | --- | --- |
| Test a calculation without substituting collaborators | Pure-function tests | Does not exercise asynchronous interaction. |
| Use the actual database or service | Integration tests | Ordinary execution order may remain nondeterministic. |
| Reproduce previously observed external inputs | Record/replay | Replaying a recording alone does not generate alternate legal histories. |
| Run real binaries under controlled scheduling and faults | Deterministic virtualization | Moves control below application APIs; the supported environment and external dependencies still matter. |

[Antithesis](https://antithesis.com/docs/resources/deterministic_simulation_testing/) describes the virtualization approach. It reduces the need for application-level substitutions by controlling the execution environment. That is not a claim that every external service, operating system, or device can be reproduced without modeling.

## Keep the model honest

The model is an executable assumption. Test its intended contract against the real adapter where feasible. Keep fault choices separate from the oracle. Check the history after relevant actions, not merely the final state.

For the examples here, success must correspond to a stored write, and a request must have at most one terminal reply. Each scenario also asserts which reply and final storage state it expects. This prevents an implementation that returns nothing from passing all safety checks.

Progress properties require assumptions. A scheduler that can delay every completion forever cannot promise every request eventually succeeds. Bound the scenario and state its completion conditions.
