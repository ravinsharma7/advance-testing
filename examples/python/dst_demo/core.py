"""One request lifecycle. No clocks, I/O, randomness, or task creation here.

Operation IDs identify business writes across retries. Request IDs identify
individual callers/attempts. A State accepts one submission; a retry gets a new
State and request ID while retaining its operation ID and payload.
"""

from dataclasses import dataclass
from enum import Enum


class Outcome(str, Enum):
    APPLIED = "applied"
    CONFLICT = "conflict"
    UNKNOWN = "unknown"


class Status(str, Enum):
    SUCCESS = "success"
    CONFLICT = "conflict"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Submit:
    request_id: str
    operation_id: str
    key: str
    value: bytes
    timeout_ms: int = 1000


@dataclass(frozen=True)
class WriteCompleted:
    request_id: str
    operation_id: str
    outcome: Outcome


@dataclass(frozen=True)
class DeadlineReached:
    request_id: str


@dataclass(frozen=True)
class Write:
    request_id: str
    operation_id: str
    key: str
    value: bytes


@dataclass(frozen=True)
class ScheduleDeadline:
    request_id: str
    delay_ms: int


@dataclass(frozen=True)
class Reply:
    request_id: str
    operation_id: str
    status: Status


Event = Submit | WriteCompleted | DeadlineReached
Effect = Write | ScheduleDeadline | Reply


@dataclass
class State:
    request: Submit | None = None
    terminal: bool = False


def on_event(state: State, event: Event) -> list[Effect]:
    """Mutate exclusively owned state and return descriptions of external work."""
    if isinstance(event, Submit):
        if state.request is not None:
            raise ValueError("each State accepts exactly one submission")
        if not event.request_id or not event.operation_id or not event.key:
            raise ValueError("request ID, operation ID, and key are required")
        if event.timeout_ms <= 0:
            raise ValueError("timeout_ms must be positive")
        if not isinstance(event.value, bytes) or len(event.value) > 4096:
            raise ValueError("value must be immutable bytes, at most 4096 bytes")
        state.request = event
        return [
            Write(event.request_id, event.operation_id, event.key, event.value),
            ScheduleDeadline(event.request_id, event.timeout_ms),
        ]

    request = state.request
    if request is None or state.terminal or event.request_id != request.request_id:
        return []

    if isinstance(event, WriteCompleted):
        if event.operation_id != request.operation_id:
            return []
        status = {
            Outcome.APPLIED: Status.SUCCESS,
            Outcome.CONFLICT: Status.CONFLICT,
            Outcome.UNKNOWN: Status.UNKNOWN,
        }[event.outcome]
    elif isinstance(event, DeadlineReached):
        # Losing patience is not evidence that a write failed or was rolled back.
        status = Status.UNKNOWN
    else:
        raise TypeError(f"unsupported event: {type(event).__name__}")

    state.terminal = True
    return [Reply(request.request_id, request.operation_id, status)]
