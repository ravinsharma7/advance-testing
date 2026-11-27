# Advance Testing

Practical examples of deterministic components, stateful test doubles, controlled execution, and production adapter selection in Go and Python.

The central question is: **how can we test the same application decisions under different timing and failure conditions without turning the production application into a testing framework?**

## Start here

1. [Mocks, models, and deterministic simulation](docs/mocks-models-and-dst.md): what is substituted, what stays real, and why controlling data alone is insufficient.
2. [Production builds and indirection](docs/production-builds.md): what can be excluded, selected statically, or optimized, and what must preserve its meaning.
3. [Approach catalog](docs/approaches.md): compare direct testing, interfaces, event/effect boundaries, build selection, replay, and virtualization.
4. [Architecture and contracts](docs/architecture.md): diagrams, operation outcomes, and the limits of these examples.
5. Run the [Go examples](examples/go/README.md) and [Python example](examples/python/README.md).

## What this repository demonstrates

| Example | Technique | What to observe |
| --- | --- | --- |
| [Go component](examples/go/README.md) | Shared synchronous decision core; stateful simulation in test files | Applying a write and delivering its result are independently controlled. |
| [Go build selection](examples/go/README.md) | Complementary production/simulation build constraints | Only one concrete backend is compiled; a per-call mode check is unnecessary. |
| [Python component](examples/python/README.md) | Shared core; concrete SQLite adapter and stateful model | Real storage and modeled storage can implement a deliberately small contract. |
| [Python deployment](examples/python/README.md) | Production composition and explicit artifact contents | Excluding simulation code is different from erasing ordinary Python function calls. |

These are teaching examples with standard-library-only application code. They are not a distributed database, a general-purpose scheduler, or a replacement standard library.

## The distinction that matters

Application-level deterministic simulation commonly uses **test doubles**. It does not need interface inheritance or a mocking framework, but it still has a contract at the substitution boundary.

The useful combination is:

- The actual application decision code.
- An environment model with explicit, limited semantics.
- Control over when operations take effect and when results become visible.
- Reproducible event histories.
- Independent checks of the promised behavior.

An in-memory store is a fake. A fake alone is not a simulator. A mock can also participate in simulation. Names do not establish which failures a test can exercise.

## Quick checks

Requirements: a Go language toolchain supporting Go 1.22 or later, and Python 3.12 or later. No third-party Go modules or Python packages are needed by the examples.

From the repository root:

```sh
cd examples/go
go test ./...
go test -tags simulation ./...
```

From the repository root in another shell:

```sh
cd examples/python
python3 -m unittest discover -s tests -v
```

Each example README contains its demo and artifact-inspection commands. The [CI workflow](.github/workflows/examples.yml) checks both Go configurations and the Python suite.

## What remains in production

The state-transition behavior and the meanings of events/effects remain. The simulator, workload generation, virtual environment, and test history checks can be excluded. Build-time or startup composition can remove repeated backend selection. Compiler optimization may remove particular calls, but that needs inspection and measurement.

Do not create one ownership/retry algorithm for simulation and a different "fast" algorithm for production. That would change what the tests establish.

## Scope and evidence

The examples distinguish success, definite failure, and an unknown outcome. A timeout means that the caller did not learn the final result in time; it does not establish rollback.

Tests assert both safety properties and expected terminal outcomes. Checking only "no successful response without a stored write" would let an implementation that never succeeds pass vacuously.

The Go model does not establish a real database's durability or isolation. The Python SQLite tests exercise the example adapter's bounded contract; they do not establish power-loss safety, distributed consensus, or arbitrary production database semantics. See [architecture and contracts](docs/architecture.md).

The repository demonstrates scripted histories, bounded generated component schedules, and replay. The Go example also exposes a fuzz target. These are small component simulations, not a whole-system DST engine or exhaustive state-space search.

Primary references are linked alongside the claims they support and collected in [sources](docs/sources.md). The design guidance and examples are original adaptations for this repository.
