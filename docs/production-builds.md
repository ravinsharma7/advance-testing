# Production builds and indirection

"Remove the indirection" can mean excluding test code, selecting a backend statically, eliminating a call, or changing the behavior. These are different operations.

## What can disappear?

| Layer | Production treatment |
| --- | --- |
| Simulator, model storage, virtual clock, fault generator | Can be excluded from the artifact. |
| Replay tooling and expensive history checks | Can remain test-only. |
| Repeated `if simulation` selection | Can be avoided through build-time or startup composition. |
| Interface or wrapper call | Sometimes optimized or replaced by a direct call; verify the particular build. |
| State, event ordering, operation identity, timeout semantics | Preserve their behavior in the code actually deployed. |

The aim is to specialize the environment while keeping the application decisions identical.

## Go: test-only simulation

The Go command excludes `_test.go` files from normal builds. A test can therefore contain a stateful simulated environment and call the real core directly without shipping that environment in the executable. See the [Go build documentation](https://pkg.go.dev/cmd/go#hdr-Compile_packages_and_dependencies).

The Go component example uses this route. Production packages do not need to import a test driver.

## Go: complementary build constraints

Use two files that implement the same concrete module API:

```go
// backend_real.go
//go:build !simulation

package backend

func Sample() Observation {
    return sampleRealEnvironment()
}
```

```go
// backend_sim.go
//go:build simulation

package backend

func Sample() Observation {
    return sampleControlledEnvironment()
}
```

These snippets demonstrate selection mechanics. A fixed observation alone is a stub, not a full simulation. For asynchronous work, preserve the submission/completion contract so the simulation can control when a result is delivered.

Only one source file belongs to a given build. No per-call mode branch or interface dispatch is required. [Build constraints](https://pkg.go.dev/cmd/go#hdr-Build_constraints) choose source files; they do not prove the resulting code is faster.

The runnable [Go selection example](../examples/go/README.md) includes commands to inspect the selected files and exercise both configurations.

## Go: concrete composition and compiler optimization

A production entry point can construct a concrete real adapter. Tests can construct a controlled driver around the same core. An interface is useful when callers need that abstraction, but it is not mandatory everywhere.

Go performs inlining, escape analysis, and devirtualization in applicable cases. [The Go PGO article](https://go.dev/blog/pgo) explains these mechanisms. Neither interfaces nor generics imply a universal zero-overhead guarantee.

Inspect the relevant package with compiler diagnostics such as:

```sh
go build -gcflags=-m=2 ./cmd/build-selection
```

Use the actual command path from the example README. Inspect allocations and end-to-end behavior as well as whether a call inlined. Source exclusion, machine-code optimization, and workload performance are separate claims.

### Linker stripping is different

The linker flags `-s` and `-w` remove symbol/debug information. They are not a command to erase an architectural layer. See [Go linker flags](https://pkg.go.dev/cmd/link).

## Python: choose the concrete dependency once

Composition can select a real function or adapter when the program starts:

```python
from real_adapter import submit

app = Application(submit=submit)
```

A test can compose a different implementation:

```python
world = SimulatedWorld()
app = Application(submit=world.submit)
```

These are schematic examples. The [runnable Python example](../examples/python/README.md) uses a concrete SQLite adapter and a shared decision core.

Startup composition avoids a repeated mode check. It does not generally erase Python calls, attribute lookups, or object allocation. A direct name binding can avoid an unnecessary forwarding wrapper, but it is not a promise that the interpreter will inline the selected function.

### Excluding modules is an artifact decision

Only production modules need to be included in a deployment package. Inspect the actual archive or installation contents to establish that tests, simulation support, and recordings are absent.

"Not imported" is weaker than "not shipped." Likewise, successful packaging does not establish that ordinary function-call overhead disappeared.

### `-O` does not strip adapter indirection

Python's `-O` removes `assert` statements and code conditional on `__debug__`. It does not generally flatten adapter calls. Do not use it as a mechanism for excluding simulation code, especially if you intend production invariants to remain active. See [Python command-line options](https://docs.python.org/3/using/cmdline.html#cmdoption-O).

## Avoid production/test drift

Keep these properties across configurations:

1. The decision core is the same source.
2. Events and effects retain the same meaning.
3. Real and simulated dependencies implement compatible contracts.
4. Both source selections are built and tested.
5. The real adapter has integration tests where feasible.

Selecting a real clock instead of a virtual clock is a suitable build difference. Granting ownership immediately in the simulation while using an untested acquisition algorithm in production is not.

An optimizer may remove a call while preserving observable behavior. Removing operation identity or asynchronous completion handling changes the behavior, so it changes what the simulation can establish.
