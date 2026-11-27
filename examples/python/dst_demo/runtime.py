"""Ordinary production I/O execution; dependency selection happens once.

This driver is not a deterministic scheduler. Its timeouts and work scheduling
use asyncio. The simulator tests core.py directly and controls observations.
"""

import asyncio
from collections.abc import Callable

from .core import (
    DeadlineReached,
    Outcome,
    Reply,
    ScheduleDeadline,
    State,
    Submit,
    Write,
    WriteCompleted,
    on_event,
)


async def run_request(request: Submit, apply: Callable[[Write], Outcome]) -> Reply:
    state = State()
    effects = on_event(state, request)
    write = next(effect for effect in effects if isinstance(effect, Write))
    timer = next(effect for effect in effects if isinstance(effect, ScheduleDeadline))
    try:
        outcome = await asyncio.wait_for(
            asyncio.to_thread(apply, write), timeout=timer.delay_ms / 1000
        )
        event = WriteCompleted(write.request_id, write.operation_id, outcome)
    except TimeoutError:
        # Cancelling the waiter cannot undo an SQLite write running in a thread.
        event = DeadlineReached(timer.request_id)
    replies = on_event(state, event)
    if len(replies) != 1 or not isinstance(replies[0], Reply):
        raise RuntimeError("one submitted request must produce one terminal reply")
    return replies[0]
