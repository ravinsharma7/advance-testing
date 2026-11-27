# Python: a real core, controlled observations, production-only packaging

Requires Python 3.12+ and its standard library. Run these commands from this
directory (`examples/python`). No package installation is needed.

```sh
python3 -m unittest discover -s tests -v
python3 -m dst_demo --db demo.sqlite3
python3 build_prod.py production.pyz
python3 production.pyz --db packaged-demo.sqlite3
python3 -m zipfile -l production.pyz
```

The command prints a terminal status: `success`, `conflict`, or `unknown`.
Use a fresh `--operation` ID for a different business write. A retry retains the
operation ID **and the same key/value**, and uses a new `--request` ID. Reusing
an operation ID for a different payload produces `conflict`.

## The selected boundary

| File | Responsibility |
| --- | --- |
| `dst_demo/core.py` | Shared synchronous state transition and event/effect values. |
| `dst_demo/sqlite_store.py` | Concrete SQLite implementation of the write contract. |
| `dst_demo/runtime.py` | Normal asyncio execution with a worker-thread SQLite call. |
| `dst_demo/__main__.py` | Production composition: bind `store.apply` once. |
| `tests/model.py` | Stateful in-memory store and manually/seed-driven test world. |
| `tests/test_example.py` | Histories, independent checks, adapter contract tests, packaging checks. |
| `build_prod.py` | Export only the production package as a zipapp. |

There is no required ABC, inherited interface, generic event bus, or per-call
`if simulation` flag. `run_request(request, store.apply)` receives an ordinary
callable. Production imports only the real adapter. Tests call the **same**
`on_event` function directly while interpreting its effects in a controlled
world.

## State, storage, and observations are different

The core owns one request lifecycle. On submission it returns a `Write` effect
and a `ScheduleDeadline` effect. It accepts a matching completion or deadline
event, emits one terminal `Reply`, and ignores late/duplicate/stale completions.

The model exposes separate steps:

```python
world.start(Submit("r1", "op1", "note", b"hello", timeout_ms=10))
world.apply()       # Storage changes; the core still has no result.
world.advance(10)   # Make the deadline eligible for delivery.
world.deadline()    # The caller receives UNKNOWN.
world.complete()    # A late success cannot create a second terminal reply.
```

The storage result is calculated from model state. It is not a canned success.
The model rejects success delivery before application and deadline delivery
before the deadline becomes eligible. After each world action, an oracle checks
terminal replies and operation history independently of the core's state flags.
Negative tests prove that the oracle rejects a success without a stored
operation and a duplicate terminal reply.

The model and SQLite adapter both implement this contract:

1. An unseen operation ID journals its key/value and updates the key atomically.
2. Retrying the same ID and payload succeeds without applying the mutation again.
3. Reusing an ID with a different payload conflicts without changing storage.
4. Retrying an old write after a newer write does not roll back the newer value.

A shared contract test exercises both adapters. Another test closes and reopens
the actual SQLite database to check persisted operation identity.

## A timeout means uncertainty

`unknown` means the caller cannot infer whether the write took effect. It is
never interpreted as rollback. Tests cover both a committed write followed by
a timeout and a timeout followed by a later write. A retry can use the stable
operation ID to resolve the uncertainty without duplicating the write.

`asyncio.wait_for` cancels waiting, but it cannot stop an SQLite call already
executing in a worker thread. The underlying operation may still complete.
Also, `asyncio.run` drains its executor during shutdown: the demonstration CLI's
process exit can wait for outstanding work even after the request times out.
The example does not promise immediate process termination or hard real-time
deadlines.

## What is excluded from production

`build_prod.py` copies only `dst_demo/` to a zipapp. The artifact test inspects the
archive's exact file list and executes it against a real temporary SQLite file.
The simulator, oracle, tests, and builder are absent from the archive.

That is **artifact exclusion**, not optimizer erasure. Python function calls,
objects, and adapter execution still exist. The decision core is the same source
in production and testing. `python -O` is not used; it would not erase these
boundaries and can remove checks written as `assert`.

## What this example establishes, and what it does not

- Fixed histories cover acknowledgement loss, delayed completion, timeout,
  duplicate/stale completion, and idempotent retry.
- A small seeded scheduler samples the four enabled actions `apply`, `advance`,
  `complete`, and `deadline`. Tests rerun 64 seeds, compare traces, require a
  terminal reply, and require both success and unknown outcomes to occur.
- Seed replay assumes the same code and model. It is not a cross-version trace
  format, coverage-guided fuzzer, exhaustive search, or proof of correctness.
- The model does not simulate SQLite internals, transaction isolation under
  arbitrary concurrent SQL, disk corruption, OS crashes, or power loss.
- The production runtime is tested against actual SQLite, but its task scheduler
  is not replaced. This is component simulation, not whole-runtime DST.
- One `State` accepts one submission. Use a fresh state/request identity for a
  retry, retaining the operation ID and payload. Persisted operation journals
  grow in this teaching adapter; a real service needs retention/admission policy.
- A success is checked against committed operation history, not merely the
  current value of a key that a later legitimate write may have changed.

The useful comparison is the controlled dependency contract and observation
order. Neither inventing new class names nor avoiding interface inheritance
makes a test deterministic by itself.
