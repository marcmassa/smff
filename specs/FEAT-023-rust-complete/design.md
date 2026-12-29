# Design — All of SMFF in Rust: the frame and the first switch

> Checked against `main` (`4702846`), `feat/rust-base` and `feat/panel-rust-3` on 2026-12-27. **(M)** was measured or tried, on an Apple M2 Pro with other work running; **(R)** was read; **(S)** is supposed.

## Summary

All the crates are made at once, empty, and each one is filled by one agent, in the dark. A phase that owns the shared places **switches** the commands whose twins agree. This feature makes that frame, the way for a computer without Rust
and what is common (`kernel`), and switches one hook, `on-agent`. **No gate is switched here:** what a gate needs is below, as conditions with their proof.

## Affected Files

| File | Action | Reason |
|---------|--------|-------|
| `rs/kernel/`, `rs/log/`, and an empty crate for each other unit of the map | create | the frame; the first two are filled here (R1, R3) |
| `rs/ported.txt`, `rs/targets.txt` | create | the ledger; the targets that were run, where and when (R1, R2, R4) |
| `rs/build.sh`, `.agents/program/run.sh` | modify | `--pack` and `--take` (R4, R5) |
| `.agents/bootstrap.sh` | modify | `program` is looked at before Python is; `on-agent` calls the launcher (R5, R8) |
| `.agents/lib/{update,update_modules}.py` | modify | the note and the refusal: some 30 lines (S) in `fleet`, none in the core (R6, R7) |
| `.agents/lib/agent_events.py`, `modules.json` | delete, modify | nobody imports it (R10) |
| `.agents/lib/panel_hooks.py`, `panel-rs/src/hooks.rs` | modify | they look for that file to say that a project records (R10) |
| the tests that `tasks.md` names | create | R1 to R11 |

## Signatures and Structures

```
./rs/build.sh --pack[=<target>,…]      in the checkout; it prints, for each file, the whole order:
bootstrap.sh program --take=<file> --source=<64 digits> --target=<target> --digest=<64 digits>       anywhere
```
```
rs/ported.txt         <python|ported> <digest or -> <crate> <path>
```
```rust
// kernel, declared whole in phase 1: a unit is written against this before phases 3 to 6 fill it
pub fn installed(root: &Path, module: &str) -> Found<bool>;                     // optional
pub fn emit(root: &Path, event: &str, log: &Fields, listeners: &[&dyn Listener]); // events
pub fn replace(root: &Path, relative: &Name, bytes: &[u8]) -> Found<()>;          // safe_fs
pub fn locked<T>(root: &Path, work: impl FnOnce() -> Found<T>) -> Found<T>;        // workflow_store
```

## Algorithm / Flow

**`on-agent`.** Its line in `bootstrap.sh` calls `run.sh`, throws away what is said and exits 0. To start a program of 2.2 MB, with its digest, took 13 ms, against 81 of `on-agent` in Python: medians of 40 runs in pairs (M), without the looks at the
rights of the store. The program reads its input for 1 second at most and waits for the lock with what is left of 2: today each has its own limit, and together they fill the 3 seconds that Codex gives (R). It sends nothing: today neither, for the
telemetry gets no properties (R). So `emit` and HTTPS wait for the second feature. On a disk that hangs, only the limit of the CLI serves, as today.

**There is no list of switched commands**, which could call `verify` a hook. The switch is the line of `bootstrap.sh`, which looks at the catalogue, as the panel does: `insight` no longer names `agent_events.py`, and `run.sh` is there. `program --version` says whether it can run.

**Where the launcher lives.** With this switch, its files pass from the module `program` to the core. The name stays in the catalogue, without files, and counts as installed (M). This changes FEAT-021: R6, for a project whose list left it out
receives some 5 KB; and R9, where "one language" is now said of each command.

**Taking a file.** This changes R2 of FEAT-021: the store has what the person built **or took by an order that they were given**. What is trusted is who gave the order: a message, a call. One that comes with the project or the file proves nothing.
1. The target has to be this one; every Linux of one processor has one name. The file is opened without following a link, is a regular one of at most 16 MB, and is copied to a private folder of the store. The digest is of the copy.
2. Only then the copy runs, with `--version`, an empty environment and 5 seconds. It has to say the source of the order.
3. It is published as `build.sh` does: `ln`, and the receipt at the end. It does not matter which version the project asks for now, so it can be taken **before** the update.

- **Apple.** The linker signs the program by itself, without an account (`adhoc`). One with the mark of a download is `rejected` by the system (M). SMFF does not take the mark away: it refuses, and prints the order with which the person does it, `xattr -d com.apple.quarantine <file>`.
- **Linux.** Small programs without libraries were built from this Mac, for x86-64 and ARM (M). **Not run.** `targets.txt` begins with the Mac with Apple silicon.
- **A new clone, or a CI,** builds with Rust, or takes the file with the order in its own settings.
- **FEAT-009** is replaced: `INSTALL.md` and this file put SMFF on another computer, for any CLI (Q2).

**The ledger.** A test exports, looks for Python in each file, and compares. What is deleted leaves the ledger; Git remembers it. **To correct a `ported` file**: a case that fails in both languages, both corrections and the new digest, in one commit, and the
reviewer looks at the three. If that is not possible, the line goes back to `python` and the unit does not switch.

**The three proofs of a unit**. Of 2,859 tests, 437 only call commands, and 1,289 only functions of Python (M, by reading):
1. **Each call to both.** The tests of today run, and each function also asks the program, as `parity/shadow.py` does for the panel, in a build with `probe` that nobody installs.
2. **Twins.** The command in two copies of a project, its Git and its home, one with each language. 29 of 30 commands gave the same bytes twice (M). Only times and the folder are made equal, by a rule that is written. At the switch, what Python gave is kept as the answer of the case, for then there is no Python to ask.
3. **The tests that call commands**, unchanged.

**An update.** `update-plan` only tells. `update-apply` looks first at the five kinds of file of R7. If one was changed: `update-accept` takes the new one, that file and no other, and the update is asked for again. The catalogue is the exception: its yes is written down, and `update-apply` changes it with
the rest and keeps a copy of theirs, for the new one alone would leave `on-agent` without a line until then. A Python that leaves is kept with
`update-keep`, and nobody calls it. A new `bootstrap.sh` alone is harmless: without the new catalogue it calls Python. `update-accept` learns to take back one that was kept. In one that was cut, each mixture of old and new gives the line of Python, that of the program, or none.

## Conditions of the first gate

The feature that switches the first gate, B in the map, has to show all of it. [n] is the finding of the review.

| Condition | Proof that it asks for |
|---|---|
| **The candidate's program** [1]. `integrate` and `verify` ask for the exact program of the tree that they judge **before** they look at any proof, also when the merge changes `rs/`. The `source` copied from the caller does not count. They do not compile: they stop, and print the order | a merge that changes `rs/`, with a pass that was kept for its tree: exit 2, and `main` does not move |
| **Classes apart from the dispatch** [2]. Which command is a gate, a hook or neither, and which go together, is in a table of its own. What is missing, twice, in another class or half a group is refused before anything runs | each of the four, with `verify` as a hook among them |
| **Every way in** [3]. The same look before a result that was kept is used, or a state is changed, inside `proofs`, `check_run`, `build_loop`, `order_new` and `check.sh --group`; a Python that is still there goes by the command | the program deleted, with a result of before, in the real path of each one |
| **An update that was cut** [4]. While one is not finished, going or coming back, `bootstrap.sh` and `check.sh` run nothing but what recovers it. The inventory is written before the end, so it is not the sign | the updater killed after each write, in both directions |
| **To accept shows all** [5]. If a conflict of the set has to replace other files, all of them are shown and sealed by a digest that the person confirms; the launcher cannot be kept; the program is looked for again before | a digest of before, and a file that changed meanwhile |
| **The program before the files** [7]. `update-apply` with a gate and without its program writes nothing | the same, and then taken, without the network, from a release whose checkout is gone |
| **Two switches back** [8]. The commit of before may need the program of before: its file, or the order that builds it, is kept with the version | two switches, an empty store, another clone without Rust |
| **Orders and the verifier** [12]. `order` knows both verifiers by what they are, not by a line of Python, before either is switched; an approval in a terminal still reaches `order_left` | an order that ends while each of the two verifies |
| **What is installed** [13]. Modules say what they can do by a version, not by a file `.py`, for `optional`, the panel and the hooks | modules whole, in part, left out, and of today |
| **`on-edit`** [21] keeps its answer in JSON, its exit code by hand and the hooks of the project | the two forms, with each failure |
| **What a project calls by itself** [23]. A plan names the hooks, workflows and checks that call a Python that leaves, also by a variable, and says when it cannot know | `hooks/on-spec-created_validate.sh` and `trusted-review.yml`, which do (R); a variable; one that is not solved |

**From FEAT-021** also wait, for D: `rs/inputs` with each page, and the panel's helper in Python until its actions are the same. Its other conditions are here.

## Limits: what those that count Python become

| Today | While there is Python | At the end |
|---|---|---|
| Core: 5,900 lines | it goes down with each switch | 0. The crates that a gate needs: 610 KB, 2.2 times the 277 of today |
| Each module, in bytes | the same, for what is left of it | each crate, without tests: 2.2 times the Python that it replaces. One that passes it stops and asks |
| The program: 4 MB, of FEAT-021 | **it will not hold:** the panel alone is 2.2 MB (M). 12 MB, and each feature says what it added | what it weighs, and a tenth more |

**Crates of others:** those of the panel (`rustix`, `getrandom`, `jiff`, `signal-hook`), when a unit needs them, and `unicode-normalization`, with `create`. To approve this spec is the yes that FEAT-021 asks for. None for expressions nor XML, by hand; HTTPS, by `curl`.

## Error Handling

| Condition | Response |
|-----------|-----------|
| The file, the target or the source is not that of the order | exit 2, what it is and what was asked, nothing in the store |

## Discarded Alternatives

- **The gates' protections now.** Their proof needs real gates.
- **To fall back to Python without the program.** The Python would have to stay, and hide that a gate is of another version.

## Risks

- **Two languages for long.** The freeze needs a closed scope.
- **FEAT-010** is approved with "standard-library Python plus Bash" and CI in Python 3.10 and 3.13. It has to be amended before the last feature.
