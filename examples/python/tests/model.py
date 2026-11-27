"""Test-only model and driver. Applying a write does not deliver its result."""

from collections import Counter
import random

from dst_demo.core import (
    DeadlineReached,
    Outcome,
    Reply,
    ScheduleDeadline,
    State,
    Status,
    Submit,
    Write,
    WriteCompleted,
    on_event,
)


class ModelStore:
    def __init__(self):
        self.operations: dict[str, tuple[str, bytes]] = {}
        self.items: dict[str, bytes] = {}

    def apply(self, write: Write) -> Outcome:
        payload = (write.key, write.value)
        if write.operation_id in self.operations:
            return Outcome.APPLIED if self.operations[write.operation_id] == payload else Outcome.CONFLICT
        self.operations[write.operation_id] = payload
        self.items[write.key] = write.value
        return Outcome.APPLIED

    def operation(self, operation_id: str) -> tuple[str, bytes] | None:
        return self.operations.get(operation_id)

    def get(self, key: str) -> bytes | None:
        return self.items.get(key)


class World:
    def __init__(self, store: ModelStore | None = None):
        self.store = store if store is not None else ModelStore()
        self.state = State()
        self.request: Submit | None = None
        self.write: Write | None = None
        self.due_ms: int | None = None
        self.now_ms = 0
        self.outcome: Outcome | None = None
        self.replies: list[Reply] = []
        self.trace: list[tuple] = []

    def _deliver(self, event) -> None:
        for effect in on_event(self.state, event):
            if isinstance(effect, Write):
                self.write = effect
            elif isinstance(effect, ScheduleDeadline):
                self.due_ms = self.now_ms + effect.delay_ms
            elif isinstance(effect, Reply):
                self.replies.append(effect)
            else:
                raise AssertionError(f"unknown effect: {effect!r}")

    def check(self) -> None:
        counts = Counter(reply.request_id for reply in self.replies)
        if any(count > 1 for count in counts.values()):
            raise AssertionError("multiple terminal replies for one request")
        for reply in self.replies:
            request = self.request
            if request is None or (reply.request_id, reply.operation_id) != (request.request_id, request.operation_id):
                raise AssertionError("reply does not belong to the submitted request")
            if reply.status is Status.SUCCESS:
                # Check independent world state, not the core's terminal flag.
                if self.store.operation(reply.operation_id) != (request.key, request.value):
                    raise AssertionError("successful reply without a matching committed operation")

    def _record(self, action: str) -> None:
        self.check()
        self.trace.append((
            action,
            self.now_ms,
            repr(self.state),
            tuple(sorted(self.store.operations.items())),
            tuple(sorted(self.store.items.items())),
            tuple(self.replies),
        ))

    def start(self, request: Submit) -> None:
        self.request = request
        self._deliver(request)
        self._record("submit")

    def apply(self) -> None:
        if self.write is None or self.outcome is not None:
            raise ValueError("one submitted, unapplied write is required")
        self.outcome = self.store.apply(self.write)
        self._record("apply")

    def complete(self) -> None:
        if self.write is None or self.outcome is None:
            raise ValueError("a result cannot be delivered before the operation is applied")
        self._deliver(WriteCompleted(self.write.request_id, self.write.operation_id, self.outcome))
        self._record("complete")

    def unknown(self) -> None:
        if self.write is None:
            raise ValueError("no submitted write")
        self._deliver(WriteCompleted(self.write.request_id, self.write.operation_id, Outcome.UNKNOWN))
        self._record("unknown")

    def advance(self, to_ms: int) -> None:
        if to_ms < self.now_ms:
            raise ValueError("monotonic model time cannot go backwards")
        self.now_ms = to_ms
        self._record("advance")

    def deadline(self) -> None:
        if self.request is None or self.due_ms is None or self.now_ms < self.due_ms:
            raise ValueError("deadline is not enabled")
        self._deliver(DeadlineReached(self.request.request_id))
        self._record("deadline")

    def stale_completion(self) -> None:
        self._deliver(WriteCompleted("old-request", "old-operation", Outcome.APPLIED))
        self._record("stale")


def seeded_run(seed: int) -> World:
    """Small bounded schedule sampler, not exhaustive or coverage-guided search."""
    rng = random.Random(seed)
    world = World()
    world.start(Submit("request-1", "operation-1", "note", b"hello", timeout_ms=10))
    completed = False
    deadline_delivered = False
    # There are exactly four progressive actions. Keep candidate order stable.
    for _ in range(4):
        actions = []
        if world.outcome is None:
            actions.append("apply")
        if world.now_ms < 10:
            actions.append("advance")
        if world.outcome is not None and not completed:
            actions.append("complete")
        if world.now_ms >= 10 and not deadline_delivered:
            actions.append("deadline")
        action = rng.choice(actions)
        if action == "apply":
            world.apply()
        elif action == "advance":
            world.advance(10)
        elif action == "complete":
            world.complete()
            completed = True
        else:
            world.deadline()
            deadline_delivered = True
    if not completed or not deadline_delivered or len(world.replies) != 1:
        raise AssertionError("bounded scenario did not finish")
    return world
