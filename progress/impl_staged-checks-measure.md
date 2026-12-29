# FEAT-016: a real project measured (T10)

A copy of a real project (Rust and TypeScript, 14 checks, one stack of three services), on a machine of 12 cores where a run may use 4 cores and 3072 MiB.
`./check.sh --full` with everything built and every check run (`--fresh` without the plan, because there `--full` accepts what passed before).
Seconds of the whole command; other work was going on in the machine, with a load of 2 to 4.

| How | Each run | Against in order |
|---|---|---|
| In order, without the plan | 233, 232 | |
| Plan, the checks of Cargo never together (`uses`) | 172, 169 | -27 % |
| Plan, the checks of Cargo together, 2 cores each | 141, 139 | -40 % |
| Plan, and `cargo-test` with 1 core, so that the three long ones fit | 123, 122 | -47 % |

| Check | In 4 cores | Most memory |
|---|---|---|
| `cargo-test` | 76 s with 2 cores, 117 s with 1 | 320 MiB |
| `infra-tests`, with the stack | 87 s | 315 MiB |
| `web-test` | 58 to 60 s | 578 MiB |
| the nine light ones | 3 s in all | 612 MiB, the types of the web |

- What remains is the longest check: the next step for that project is to split `cargo-test` with `parts`.
- A warning for who measures: without the plan, a second `--full` took 90 s because it ran one check of fourteen. The first comparison was wrong for that.
- Nothing was left after any run: no process, no container, and the project was not touched.
