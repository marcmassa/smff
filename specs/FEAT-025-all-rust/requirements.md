# Requirements — All of SMFF in Rust, with one switch

> Feature FEAT-025 `all-rust`. `resumen.md` is for the owner, in Spanish.
> FEAT-024 has built the gates in Rust, and some two thirds of the panel are in Rust too: **they are not made again.** What is missing is **made again from a contract, not ported from the Python**. Everything is switched on once, at the end.
> Its code begins when FEAT-024 is closed; the contracts (phases 13 to 15) can be written before. FEAT-026 is given up.

## Terms

- **Program, store, launcher, gate, hook:** as in FEAT-021, FEAT-023 and FEAT-024.
- **Piece:** a part that one contract describes: setup, update, gate sections, insight, briefs, orders, create, panel, entry.
- **Contract:** at most one page, `contracts/<piece>.md`. `design.md` says what it holds.
- **The Python:** all of it in SMFF: what a project receives, the helpers inside the panel in Rust, and the tests.
- **The set:** the files that this update changes together: those deleted, `bootstrap.sh`, `check.sh`, the launcher, the hooks and the catalogue of modules.
- **The version of before:** the last one in Python. Its tag is `gates-python-last`.

## Requirements

### R1 — The program serves everything
- **Pattern:** Ubiquitous
- After the switch, every command of SMFF SHALL be served by the program. The shell that stays SHALL only find the program, take it into the store, and call it.

### R2 — No Python is left
- **Pattern:** Ubiquitous
- After the switch, SMFF SHALL have no Python of its own: neither in what a project receives, nor in the panel, nor in its tests (a sample project is data). Nothing that stays SHALL start or name a file that was deleted.

### R3 — What must stay the same
- **Pattern:** Ubiquitous
- These SHALL stay: the names of the commands that people, agents, hooks and projects call; the formats of the files that projects have (states, approvals, proofs, inventory, backups, orders, reports, settings); the rules on permissions, approvals, orders, update and undo; and every function of the factory and of the panel. Only what "What goes" lists goes.

### R4 — A contract before the code
- **Pattern:** Event
- WHEN a piece begins to be built, its contract SHALL exist, and SHALL say of each refusal of its Python whether it stays as a rule or goes, and why. A change of an exit code, or of an output that a program reads, SHALL be in its list of changes. What goes and is not here SHALL be asked to the owner first.

### R5 — The Python in use is left alone
- **Pattern:** State
- WHILE the switch is not joined, SMFF and its projects SHALL go on with the Python, unchanged but for a serious fault and for phase 2. A fault corrected there SHALL be written in the contract too.

### R6 — Compared once, by what it leaves
- **Pattern:** Event
- WHEN a piece is built, its normal path SHALL be run on copies of two or three real projects, and the files, states and exit codes that it leaves SHALL mean the same as those that the Python leaves, or the difference SHALL be corrected or in the list of changes. After the switch no comparison with Python SHALL stay.

### R7 — No pass without its judge
- **Pattern:** Unwanted
- IF the program is missing, is another one, or an update was cut, THEN every gate SHALL exit 2 before it uses a kept result, runs a check or changes a state, and SHALL print the order that solves it. IF a check failed and its end could not be written, THEN the pass of before SHALL be taken away.

### R8 — A hook never bothers
- **Pattern:** Event
- WHEN a hook of an agent or of Git runs, also without a program, it SHALL not stop the person: `on-edit --reply-json` answers `{}` and 0, and those that only record are silent. Only the hook before a commit SHALL refuse, for a file that is too large or because it cannot look, and SHALL say why.

### R9 — An update begins only if it can end
- **Pattern:** Unwanted
- IF the program of the new version is not in the store, the project has an active `team_policy`, Git is older than 2.38, or a person changed or kept a file of the set, THEN `update-apply` SHALL write nothing, and SHALL say which one and what to do. `update-plan` SHALL say it too, and which hooks, checks, workflows and instructions of the project call a file or a command that goes, or that it cannot know.

### R10 — An update that was cut
- **Pattern:** State
- WHILE an update or its undoing is not finished, only the command that recovers it SHALL work, whichever file was the last one written. `order --stop` SHALL work too (D10).

### R11 — A project can go back
- **Pattern:** Event
- WHEN a person runs `update-restore`, the project SHALL have its files and gates in Python again, without network and without the tools of Rust; and also with no program, from the checkout of the version of before. States, approvals, proofs and merges made meanwhile SHALL stay and be read. What the person changed SHALL not be lost.

### R12 — Orders keep their limits
- **Pattern:** Ubiquitous
- An order SHALL keep its permission, time limit and stop. It SHALL neither approve a spec nor waive a review. WHEN it ends, nothing that it started SHALL go on, and a verification that others started SHALL. Nothing here SHALL make FEAT-022 harder: what the agent CLI says is read in one place, line by line.

### R13 — To stop a merge
- **Pattern:** Event
- WHEN `verify` or `integrate` gets a signal to stop, by the number of the process that the person started, it SHALL stop with its checks. The main line SHALL be at the commit of before or at the whole merge.

### R14 — A merge runs the tests of its zones
- **Pattern:** Event
- WHEN `integrate` judges a merge of SMFF, it SHALL run the common suites and those of each zone that the merge touches against the tip of the main line. The zones SHALL be a fixed list of paths that a person can read. IF a changed file has no zone, is one that all use, or is the list itself, or the list or the change cannot be read whole, THEN every suite SHALL run, and the output SHALL name the file.

### R15 — A proof says what it proves
- **Pattern:** Ubiquitous
- Each kept result SHALL say `zones` or `whole`. Publishing, closing a release, and closing a feature where a project asks for the full verification, SHALL ask for `whole` of that commit, and SHALL refuse `zones`, one that does not say it was full, and none. A result of `zones` SHALL never stand for a whole one.

### R16 — The verification is short
- **Pattern:** Ubiquitous
- `./check.sh --full` of SMFF SHALL take at most 15 minutes, in four lanes, on the owner's computer, with no kept pass. A test SHALL stay only if it is about loss of data, permissions, approvals, orders, update or undo, the normal path of a feature, or a fault that happened. The owner SHALL see the list before any test is deleted.

### R17 — Tests run with bun
- **Pattern:** Ubiquitous
- Every test that calls commands SHALL run with `bun test`, from `tests/bun/`; those of the inside of the Rust, with Cargo. A project that uses SMFF SHALL never need bun.

### R18 — The person knows, and other projects are read
- **Pattern:** Event
- WHEN `update-plan` brings this version, it SHALL say in plain words what the person will notice, in at most ten lines. The panel SHALL read and work with projects of this version and of the version of before; in one with an active `team_policy` it SHALL approve nothing, and say why.

## Traceability with Acceptance Criteria

| Acceptance Criterion | Covered by |
|---|---|
| Everything is Rust, and no Python is left | R1, R2, R17 |
| Nothing that people or projects use is lost unseen | R3, R4, R5, R6, R18 |
| A gate never passes for lack of its program | R7, R8, R10 |
| Nobody is left half way, and there is a way back | R9, R10, R11 |
| Agents and merges stay within their limits | R12, R13 |
| A merge waits for little; what is published was tested whole | R14, R15, R16 |

## Decided by the owner

| # | Decision |
|---|---|
| D1 | `team` is retired, not made again. Its code stays in the history |
| D2 | A check that ends well and leaves something running: it is stopped. What has to live is declared as a stack |
| D3 | A commit with only a part of SMFF's files, or of before the program: exit 2, and why |
| D4 | The hooks of a project get no input and no terminal |
| D5 | The oldest Git is 2.38 |
| D6 | Without the program an update does not begin; in a new clone the gates stop with exit 2 and the order that solves it, and editing goes on. **As no Python is left, `brief` and the panel need the program too:** they print that same order |
| D7 | A signal to `integrate` or `verify` stops the merge. To leave it at work there is `verify --start` |
| D8 | Tests by zone at a merge; all of them once before publishing |
| D9 | One switch at the end. Pieces made from contracts. Tests in bun |
| D10 | An order can always be stopped, also while an update is cut (2026-12-30) |
| D11 | No test of the Python, nor a comparison with it, is run, mended or moved any more: they go with it at the switch. What only they protected and is serious gets a test of the Rust. It limits R6 and R16 (2026-12-30) |

## What goes

`team` with its commands and its card in the panel; the commands `add-steering`, `remove-steering`, `add-hook`, `remove-hook`, `profile`, `add-agent`, `remove-examples`, `--list-examples` and `--list-renderers` (`--list-orphans` stays: checks of projects call it); the question of `--all` in a terminal; digests written by another program, and words of one's own in them; `release-readiness`, `pilot-validate` and `capabilities`. Nothing of the panel but the card.

## What FEAT-010 needs

Amended apart, with its own approval.

| Requirement | Change |
|---|---|
| Scope | a project needs Bash, Git and the program; not Python. Without the program the gates stop |
| R1 | goes, with `profile` |
| R6 | Ubuntu and macOS, with Rust and bun, without the versions of Python |
| R7, R8, R15, R18 to R21 | go: policy of who may do what, light records, authenticated review, owners and handoffs |
| R10 | the change of scope goes. A waived review keeps its reason and who waives it |
| R16 | the gate goes. `trace` still says which requirement has no test, and the reviewer looks at it |
| R22 | stays, in `workflow-contract.md` |
| R23, R28, R30 | lose the work record, the policy page and the contexts of a team; the pilot is looked at by hand |
| R27, R31 | the matrix is a page kept by hand, and readiness a written list that the owner goes through |
| The rest | stays; the tests that they name change |
