# Primary sources

These references support the terminology and platform mechanics. The runnable examples and design recommendations are original adaptations, with their own documented limits.

| Source | Relevant topic |
| --- | --- |
| [Martin Fowler: Mocks Aren't Stubs](https://martinfowler.com/articles/mocksArentStubs.html) | Test-double terminology; state and interaction verification. |
| [Unmesh Joshi: Deterministic Simulation Testing, on martinfowler.com](https://martinfowler.com/articles/deterministic-simulation-testing.html) | Architectural boundaries, controlled execution, and coverage tradeoffs. |
| [Celld engineering article](https://celld.dev/docs/engineering/deterministic-simulation-testing/) | Production handlers with controlled event selection; storage effect versus result delivery; simulator availability. |
| [Celld decision core](https://github.com/denoland/celld/blob/8702f6d186c77698dbfb30cf29e3b1922a88f008/crates/logic/lib.rs) | Public `on_event` implementation inspected for this discussion. |
| [Celld execution facade selection](https://github.com/denoland/celld/blob/8702f6d186c77698dbfb30cf29e3b1922a88f008/crates/celld/lib.rs) | Build-selected runtime boundary. |
| [TigerStyle](https://tigerstyle.dev/) | Explicit limits, invariants, and logical interfaces. |
| [Effective Go: interface checks](https://go.dev/doc/effective_go#interface_checks) | Interface satisfaction without inheritance declarations. |
| [Go build command](https://pkg.go.dev/cmd/go#hdr-Compile_packages_and_dependencies) | Exclusion of `_test.go` from normal builds. |
| [Go build constraints](https://pkg.go.dev/cmd/go#hdr-Build_constraints) | Source selection using build tags. |
| [Go PGO article](https://go.dev/blog/pgo) | Inlining, escape analysis, and devirtualization. |
| [Go linker](https://pkg.go.dev/cmd/link) | Symbol/debug stripping flags. |
| [Python typing](https://docs.python.org/3/library/typing.html#typing.Protocol) | Structural protocols and type annotations. |
| [Python import system](https://docs.python.org/3/reference/import.html) | Module loading and name binding. |
| [Python command line](https://docs.python.org/3/using/cmdline.html#cmdoption-O) | What optimization mode removes. |
| [Python sqlite3](https://docs.python.org/3/library/sqlite3.html) | Standard-library SQLite adapter. |
| [Antithesis DST overview](https://antithesis.com/docs/resources/deterministic_simulation_testing/) | Application-level versus virtualization-based approaches. |

The pinned Celld links identify a particular inspected source revision. They are not a claim that this repository contains Celld's internal simulator or that every later upstream revision has the same structure.
