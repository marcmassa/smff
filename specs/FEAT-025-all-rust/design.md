# Design — All of SMFF in Rust, with one switch

> Checked on 2026-12-30 at `c0f8483`. **(M)** measured, **(R)** read in the code, **(S)** supposed. Lines are physical lines.

## Summary

Three stages. **A** makes the rest faster and joins the main line at once: tests by zone, the filter of the tests, bun. **B** makes what is missing from contracts, up to four agents on different files; it joins the main line too, but nothing serves it. **C** is one branch, joined once: everything on, the Python deleted. Until then, to undo it is not to join it.

## What there is

| | Lines today (M) | After |
|---|---|---|
| Python that a project receives | 24,848 | 0 |
| Python inside the panel in Rust | 2,234 | 0 |
| Shell that a project receives | 2,828 | at most 500 (S) |
| Python of the tests, and of the comparisons of the panel | 82,111 and 10,034 | 0; those in bun, by the filter |
| Rust | 26,000 and the panel's 17,000 | 22,000 to 33,000 more (S) |

**In Rust already, not made again:** checks, pace, proofs, states, merges, `changes`, `on-agent`, what all share (`kernel`), and of the panel its pages, readings and server. They are only joined and switched. **Deleted and not made again:** `team` (2,414 lines) and `release` (432).

## The contract of a piece

One page at most: (1) commands, options and exit codes **in use**; (2) files that it reads and writes, with their format; (3) safety rules; (4) what a person can do with it; (5) what changes; and, apart, the table of refusals.

A crate keeps the limit of size that it has today; to pass it is asked to the owner before. The builder designs the Rust from it, with one crate for each piece, and opens the Python only to settle a doubt. Inner structure, exact sentences, order of the output and rare branches are free. Who writes a contract looks for callers in commands, documents, hooks, pages and `help.txt`. A command that nobody calls is asked, not dropped.

**The table of refusals is what protects this way of working.** A rule that is only in the Python and that no contract names is lost, and no test says so. In the pieces to make there are some 430 lines that refuse something (M, by their words): update 92, panel 107, orders 48, entry 43, insight 42, briefs 30, setup 25, create 23, gate sections 16. Each file is read once, and each refusal is a rule of the contract, or goes with a reason. A second agent, who has not written it, reads the Python of update, orders, create, the actions of the panel and the gate sections looking only for what the contract lacks. **What this does not find:** a protection without words, as an order of writes, a lock or a file opened without following links. So the second reader also lists each write, lock, signal and process.

`rs/ported.txt` keeps the digest of each file that was read: if its Python changes later, a test says which contract to look at.

## The pieces

Grouped by what they do, and not as the Python is.

| Piece, crate | What it has | Rules that cannot be lost | Python and shell to replace (M) |
|---|---|---|---|
| **setup** `render` | the six agent CLIs, `--all`, `--check`, `init`, `detect`, `prune`, `clean` | what a person edited is not written over; nothing outside the project; a second render changes nothing; after `init` no example of the template is left, and no command has to be run for it | 2,532, and most of the 1,511 of `bootstrap*.sh` |
| **update** `update` | `export`, `update-*`, `inventory-adopt`, versions | plan before writing, by its digest; all or nothing; undo also old ones; a project without inventory; change of modules; the format of the settings kept | 1,831 |
| **gate sections** `gates` | the sections of `check.sh`, the hook before a commit, the hooks of a project, `sync-skills` | a check that cannot run is a failure; size limit of files | 1,244 |
| **insight** `insight` | `report`, `emit`, `digest`, `on-run-end`, results of tests, measures | nothing private leaves the computer unless it was asked | 1,757 |
| **briefs** `briefs` | `brief`, `approvals`, `next-phase`, `*-brief`, `review-copy`, `spec-check`, `trace`, `archive-log` | no phase is given if the one before fails; a cut record is named | 1,328 |
| **orders** `orders` | `order` | permission, limit, stop, whose an approval is | 1,749 |
| **create** `create` | `create`, repair | a folder in use is not touched; what is signed is what was seen | 702 |
| **panel** `panel` | joins today's panel; look and find, list, queue, buttons | only this computer and its secret; what is confirmed is what was shown | 5,393; some 1,800 are missing |
| **entry** `smff` | who serves what, modules, help, versions | an unknown format stops before writing | with setup |

**FEAT-022** will come after. For it, orders reads the output of an agent CLI in one place, line by line, and a fault there never changes how the order ends; its record may have fields that a reader does not know; and the page gives each order its own part.

## How it is built and compared

- **In the dark.** Phase 16 names every command in the program, served only in the build for tests, as the gates today. After it no phase of a piece writes in `rs/smff`.
- **The tests are those of the contract,** in bun, 5 to 15 for each phase, and never more lines than the program. No random cases, no twins, no comparison of texts.
- **The copies.** One tool in `tests/bun/` copies a project whole to a temporary folder, runs a list of commands with the Python in one and the program in another, and shows what each one left: files as data and not as text, states and exit codes. Dates, numbers of process and digests of moments are left out by name. The projects are given on the command line, and are never written in the repository. The tool goes at the switch.
- The last phase of each piece ends with its normal path on the copies.

## Tests by zone

One function in `rs/gates`, *list of paths and changed files → names, or all, and why*, and the command `zones <base>`. The list is `tests/zones.txt`. `run-suites.sh` gets some 10 lines: with `SMFF_ZONES=<base>` it asks the program, and runs all if there is no answer that it knows.

| Zone | Files, today's and those to come | Alone, today (S) |
|---|---|---|
| `orders` | `order*.py`, `.agents/orders/`, `rs/orders/` | 4 min |
| `panel` | the other `panel*.py`, `.agents/{panel,measures}/`, `panel-rs/`, `rs/{panel,look}/` | 6 |
| `gates` | `rs/{checks,pace,proofs,flow,factory}/` | 8 |
| `install` | `update*.py` and its like, `adapters/`, `skeletons/`, `rs/{render,update}/` | 9 |
| `create`; `changes` | those of its name | 11; 6 |
| `texts` | briefs and insight, in both languages | under 4 |
| common, always | `docs/`, `progress/`, `specs/`; format and lint of the Rust | in each |
| **all** | `rs/{kernel,base,smff,gates}/`, the `Cargo` files, `bootstrap*.sh`, `check.sh` and its sections, `modules.json`, `run-suites.sh`, helpers of tests, `zones.txt`, **and any file without a line** | 36 |

A test file goes in the zone of its suite. A moved file counts in both places. A test fails if a file of the last row has a line, or a zone has no suite. A project can have the same with the `paths` of its checks, by `"verification": {"merge": "zones"}`, off if it is not written.

**Can the `integrate` of today, in Python, use them? Yes, and it is recommended,** as the one exception to R5. `SMFF_ZONES` already reaches `run-suites.sh` through it (R), but alone it would be a lie: the result would be kept as a whole one. Some 15 lines are missing (S): `integrate.py` gives the tip; `verify.py` keeps `"result": "zones"`, which every reader of today takes as *not* passed, does not queue that commit again, and takes the variable away in a `verify` of its own; `result.sh` does not say `--full`. The gates in Rust, still dark, learn the same in that phase. Without it, some 40 merges of stage B would wait 15 to 36 minutes each, and not 4 to 11. The program that answers is the one of the folder that asks, so a merge cannot choose its own zones.

`verify --status` gives 0 only for `whole`, and 3 for `zones`. The queue of the hooks does not repeat what passed by zones, and the panel says which it was. To publish asks for `whole`.

## The filter and bun

All the suites are 145 minutes of work and 37 on the clock (M, 144 suites, 2026-12-29). To reach 15, at most 56 may stay.

| Group | Today (M) | At most |
|---|---|---|
| gates in Rust: 68 suites, nearly all comparisons and random cases | 45 | 8 |
| panel | 20 | 10 |
| create, orders, modules, init, telemetry | 23 | 10 |
| program, take, switch, install, update, changes | 39 | 19 |
| the rest | 18 | 9 |

1. A list: each test that goes, with its reason, and each that stays, with its rule of the filter. **Nothing is deleted before the owner has seen it.** 2. What goes is deleted. 3. What stays and calls commands passes to bun, in suites of 4 minutes at most. 4. What stays and calls functions of Python is left as it is, protects the Python in use, and goes with it: its rule is written again for the contract.

**Is any of it unreasonable? No, with two limits.** Of 4,501 tests, only some 1,580 are in files that import nothing of the product (M): the others cannot be converted, only written again. And converting a test that already works protects nothing more: it is paid only to have no Python, so it is done after the filter and never before. Tests with a terminal or groups of processes that bun cannot handle are written in Rust, with Cargo. To see a project of before work after coming back asks for `python3`: it is tried once, in phase 50, and the test that stays looks only at the files.

## The switch

**Entries.** As the rehearsal of FEAT-024 (`tests/test_rs_story.switch.py`), and further: `bootstrap.sh` and `check.sh` find the program and call it. In shell stay the launcher, `program --take`, which is for who has no program, and one line for each hook. `on-edit` gives `{}` and 0 if the launcher refuses. If a failed check cannot be written, the shell deletes `checks.json`.

**Modules.** The catalogue recognises them by Python files that go. After, by their documents, schemas and commands; and it says `"gates": 1`. Without that, the panel takes a project as one of before, and works through its own `bootstrap.sh`.

**The update is made by the new program,** from the SMFF checkout, also on a project of before: so the update in Python is not changed.

1. `update-plan` looks at R9, and prints what will be noticed and what the project calls by itself. Three places are not reached by an update: a hook of the project that calls `spec_paths.py`, a copied `trusted-review.yml`, and checks that name `.agents/lib/*.py`.
2. `update-apply` looks at R9 again just before writing. Accepting a file of the set shows the whole set, sealed by one digest.
3. If it is cut, the journal says `started`, and by it the entries and the program refuse all but `update-restore`.

**The way back**

| Where | How |
|---|---|
| A project | `update-restore <project>`, in the SMFF checkout. The files come from the copy inside the project |
| The same, if the program does not run | the same command in a checkout of `gates-python-last`: it is Python, reads the same journal (R), and is made with Git alone, without network |
| SMFF | before the merge, nothing to do. After, the merge is reverted as **a new version with a higher number** |

Merges stay made. Formats do not change, so each language reads the records of the other.

**The merge that crosses.** The `integrate` of today copies ignored files of the folder that asks, also `program/source`, which would name the program of before (R). So this merge is made by the program of the branch, from its worktree, and tried in a copy first.

**Without Rust in the computer** the program is downloaded, or taken from another one with `--take`, once per version. The suites run it on Mac with ARM and, in GitHub Actions, on Linux with x86-64: phase 51 looks at what is offered for download for each one.

## What the first draft protected, and where it is now

Its phases that adapted Python that will be deleted go, with `project_read.py` and some 250 lines of new or moved Python. Their rules do not:

| Phase of the draft | What it protected | Now |
|---|---|---|
| 2, 4 `to-finish`, `project_read`, briefs, init | no phase after a failed check; a cut `checks.json` or `verified.json` is named; one reader of features | contract of briefs; 30, 31 |
| 5 order, create, panel | a new spec by an order; an approval from the panel, in a project of now and of before | 36, 38, 43 |
| 6 `order_processes` | the end of an order does not kill a verification of either language; hooks inside an order | 35 |
| 7 catalogue | modules whole, in part, left out; a project of before | 24, 44 |
| 9, 10 the update in Python | R9, the set, the lines for the person; killed after each write, both ways | 21 to 24, 46 |
| `team` out of the panel | functions counted one by one; agents whole | 48 |

## Error Handling

| Condition | Response |
|---|---|
| No program | exit 2 and the order that solves it; hooks as in R8 |
| `team_policy` active | nothing is written: "`team` was retired: stay on this version, or take `team_policy` out" |

## Discarded Alternatives

- **To port file by file, with twins.** It cost 5 sessions for each phase of the gates.
- **Two switches.** Some of the Python would be changed only to be deleted later.
- **A tool that finds the zones by itself.** Nobody would see its mistakes.

## Risks

1. **A rule lost because no contract names it.** The table of refusals and the second reader. The Python stays at the tag, to look.
2. **Everything changes on one day,** so a fault is harder to place. Each piece is compared alone before; the switch is tried whole in copies; the way back has two doors.
3. **A long time in the dark:** faults of use are seen only after the switch.
4. **A fault across zones** is seen when publishing, not at the merge.
5. **15 minutes is supposed.** It is measured at the end of A, and again at the end.
