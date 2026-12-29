# Map — SMFF from Python to Rust

> Version 2, after the review of Codex. Measured on 2026-12-27 over `main` (`4702846`). **(M)** was measured or tried, **(R)** was read in the code, **(S)** is supposed. KB are 1,000 bytes. A session is one fresh agent with one phase.
> `measures/units.py` gives the edges, and `measures/sched.py` the steps.

## In short

- **It is big.** 126 files of Python go to each project: 25,401 lines, 1,240 KB (M). There are 95 KB of shell too, 372 lines of it Python inside (M).
- **Between 93 and 148 sessions** as planned; between 110 and 190 with the corrections (S). The first version said 88: it counted 20 KB for a session, and today's gave 13 to 17.
- **The critical path is 24 to 38 sessions**, whatever the number of agents. With four at once it takes 28 to 44 steps.
- **Four at a time is the sensible number.** Six save 4 to 6 steps, and this computer, its one queue of merges and who reviews do not give for more (S).
- **It is cut in five specs.** The first, FEAT-023, brings what all share and switches one hook. It touches no gate.

## 1. The units

A unit is a set of files that becomes one crate, with one owner at a time. *Needs* are the crates that it uses (M, by its imports; in *italics*, only if the module is installed). All need `kernel`. Every file is in one unit, and only one (M).

| Unit → crate | Files of Python | KB | Commands that it serves | Needs | Sessions |
|---|---|---|---|---|---|
| **kernel** | optional, inventory, pending, safe_fs, workflow_store, approval, spec_text, events, spec_paths, impl_log, git_state; and git_candidate, of `team` | 67 | none alone | `base` | 4 to 6 |
| **log** | agent_events, activity; then telemetry, emit | 15 | `on-agent`; then `emit` | | 1; 1 to 2 |
| **insight** | reports, test_reports, the 4 `digest*`, run_end | 75 | `report`, `digest`, `on-run-end` | log | 5 to 8 |
| **checks** | check_inputs, check_resources, check_run, stacks, quality, continuous | 66 | `check.sh`, `on-edit`, `phase-checks`, `suggest-checks` | *pace* | 4 to 7 |
| **pace** | check_plan, check_pace, check_groups, check_work, affected | 54 | the same, with a plan | checks | 4 to 6 |
| **proofs** | proof_code, proof_places, proof_runs, proofs | 49 | none alone | checks, flow | 3 to 5 |
| **flow** | workflow, and its _check, _cli, _ops, _state | 37 | `workflow-*`, `spec-digest` | proofs, *factory, team* | 3 to 4 |
| **briefs** | session_brief, work_brief, build_loop, spec_check, trace | 64 | `brief`, `next-phase`, `*-brief`, `review-*`, `spec-check`, `approvals`, `trace`, `archive-log` | checks, proofs, *insight* | 4 to 7 |
| **factory** | verify, integrate | 32 | `verify`, `integrate` | proofs, checks | 2 to 4 |
| **team** | the other 14 of the module `team` | 123 | 11 `workflow-*` | flow | 8 to 13 |
| **gate shell** | token_limit; `checks/*.sh`, `hook-runner.sh`, `sync-skills.sh`, `run-hooks.sh`, `pre-commit`, `check.sh` | 9, and 34 of shell | `check.sh`, pre-commit, hooks | checks, flow, render | 3 to 5 |
| **render** | the 10 of `adapters/_common`, profile_report | 109 | `<cli>`, `--all`, `--check`, `init`, `add-agent`, `prune`, `clean` | checks (one list of files) | 7 to 11 |
| **shell** | `bootstrap.sh`, `bootstrap-*.sh` | 43 of shell | `add-steering`, `add-hook`, `detect`, `profile` | render | 3 to 5 |
| **update** | export, install_record, removal, `update*` (6) | 93 | `export`, `update-*`, `inventory-adopt` | render | 6 to 10 |
| **release** | release, capabilities | 19 | `release-readiness`, `pilot-validate`, `capabilities` | kernel's `candidate` | 2 |
| **orders** | orders, and 8 `order_*` | 81 | `order`; and phases 2 and 3 of FEAT-022, 2 to 4 more | flow, briefs, panel, *log, insight* | 5 to 9 |
| **create** | create, create_files | 36 | `create` | orders, panel, flow | 3 to 4 |
| **panel** | the 21 `panel*`, order_follow, panel_orders, panel_create, panel_measures | 281 | `panel` | orders, create, flow, briefs, *update* | 6 to 10; then 3 to 5 to join |

To these, the frame, `take`, twins, the update of A and its switch (5 to 6), the three other switches (6 to 10) and the end (3 to 4). `spec-dirs` (30 KB, 2 to 3 sessions) is not counted: it is retired (§5).

**Three knots between units, and how each is cut** (M: they are all there are). No crate of Rust can import in a circle.

| Knot | Because | Cut |
|---|---|---|
| proofs ↔ flow, *factory, team* | `proofs.py:263` asks `workflow` if the whole run is needed; `workflow.py:204,215` asks `verify` and `workflow_managed` | `proofs` receives that answer as a value. `flow` declares two questions, "is it verified?" and "what does the policy say?"; `factory` and `team` answer them, and `rs/smff` joins them |
| checks ↔ *pace* | `quality.py` calls four files of `pace` if they are there, and they import it | `checks` declares "who decides what runs", and has the simple answer. `pace` gives the other |
| orders ↔ create ↔ panel | `order_shown` and `create` read lists and files of the panel; the panel starts both | what they read (`panel_files`, `_list`, `_look`, and the table of actions) goes to a crate below, `look`, cut out of today's `panel-rs`. The panel receives the actions of orders and of create |

The knots inside a unit (render, update, briefs, panel) stay with one agent. The first phase of a unit writes its interface; who needs only that can begin then.

**How each unit avoids the shared places**

| Place | From FEAT-023 on |
|---|---|
| Dispatcher, `Cargo.toml`, `Cargo.lock`, list of crates | its first phase makes **all** the crates, empty. A unit writes only in `rs/<unit>/`. A crate of others that is new is asked to the coordinator, who adds it alone |
| `kernel` | closed when A ends. What a unit lacks, it writes in itself; what two have is joined at the switch |
| `bootstrap.sh`, `modules.json`, `docs/`, `run-suites.sh` | only the phase that **switches**, one at a time. A unit ends in the dark |
| The Python | a unit reads it. Only a switch deletes |
| Tests | a unit has `tests/test_rs_<unit>.py` and its cases |

## 2. Order, and what goes at the same time

```
FEAT-021 ─ frame ─ kernel, take, twins, update, log ─ switch: on-agent                  (A, FEAT-023)
   then    checks ─ proofs ─ flow ─ team                                         ┐
           pace, factory, insight, emit ─ briefs ─ shell of the gates            ┴ switch gates (B)
           render ─ update, shell;  release                                      ─ switch fleet (C)
   now     panel ─┐
   then    orders (after flow and briefs) ─ create ─ join                        ─ switch panel (D) ─ end (E)
```

| Agents at once | 1 | 2 | 3 | 4 | 6 or more |
|---|---|---|---|---|---|
| Steps, of one session each | 93 to 148 | 49 to 78 | 35 to 55 | **28 to 44** | 24 to 38 |

The panel goes on today, while A is built. The figures count it only from the beginning of A.

**Critical path:** frame, kernel, checks, briefs, orders, create, join, switch of the panel, end. So `checks` is the first of B, and `team`, the largest, is not urgent: without it, 26 to 41 steps, only 2 or 3 fewer.

**The switches go in line: B, C, D.** Each one waits for the one before, is merged alone, and is used some days before the next. D is the last to be ready in any order, so this one loses no step. It has a price: the panel imports nearly all, so most of the Python goes only at its switch. In lines (M, `c13833b`):

| Order | 1st | 2nd | 3rd | 4th |
|---|---|---|---|---|
| hooks and reports, gates, fleet, panel | 493 | 2,257 | 1,068 | **21,534** |
| hooks and reports, panel, fleet, gates | 493 | 8,148 | 5,288 | 11,423 |

Until then each rule is in two languages, and this is the greatest risk. What answers it: the scope is closed, and Python that was ported is frozen (FEAT-023, R2). Since December 24, 11 commits changed `panel_look.py` and 9 `proof_code.py` (M): with that pace, it does not work.

**Who gives the work.** One coordinator gives each agent a phase by its number, and joins. The loop of today is not changed: it gives always the first open phase, and `implement.md` says two features at most (R).

**`maxConcurrent` has to be 4.** FEAT-010 holds a place, and B, C and D the other three. A feature whose review is recorded holds none (R). It is 3 today. The owner approves two things: that number in `feature_list.json`, and that here a coordinator may have four agents at once and not the two of `implement.md`.
FEAT-021, FEAT-015 and phase 1 of FEAT-022 have to be reviewed before B, C and D are all open.

**The two features that are on their way**

| Feature | Where it goes |
|---|---|
| FEAT-015, `changes` | in Rust after FEAT-021, with its own crate. If it comes after the frame, it fills the one that is there. Five of its rules are also in units of B. **One owner in Rust for each rule:** what `changes` wrote passes to `kernel` or `proofs` when that unit is ported, and until then a test compares both |
| FEAT-022, version 3 | phase 1, now: cases, page and texts; it needs no Rust and nothing is lost. Phases 2 and 3 go in D, after `orders`: they need its stream and its records in Rust |

## 3. What is behind the size

| | Figure | From |
|---|---|---|
| Rust in one session | 28 to 34 KB | four sessions of Codex today in the panel added 19, 57, 25 and 34 KB (M); 21 of the 57 were tables of Unicode |
| Python in one session | **17 KB, for the low figure; 10, for the high** | those, by the factor, are 13 to 17. A gate with its hostile cases gives less (S) |
| Factor | 1.6 to 2.2 of Rust for each of Python | the panel is 398 KB without its tests (M), and 112 of them are what Python has in its library |
| The panel | 6 to 10 sessions | 18 of 35 gaps are closed and 17 open: 4 large, 13 medium (M). The four sessions closed 5, 2, 5 and 6. At that pace, 4; but the actions, updates and orders are among the open ones |
| Corrections | a fifth to a third more (S) | every feature of these weeks had one or two reviews with findings |
| Rust at the end | 2.2 to 2.7 MB, without tests (S) | |
| The program | 8 to 12 MB (S) | today 2.2 MB, 0.4 of them pages (M). **The limit of 4 MB of FEAT-021 will not hold** |

**It is measured again at the end of A.** If its phases cost more than 13 sessions, the figures of B, C and D are corrected before they are approved.

**What makes it smaller:** tables of events and commands are generated, not written; `panel-rs` has already approvals and journals to use again; a test that calls commands is not translated.

**The tests are the hidden part.** They are 2,577 KB of Python, twice the product. Of 2,859, by reading what each one reaches (M, approximate):

| What the test calls | Tests | When the command is in Rust |
|---|---|---|
| Only commands | 437 | it serves as it is |
| Commands, and functions of Python | 877 | it serves while Python is there; then its functions are changed for commands |
| Only functions of Python | 1,289 | **it proves nothing of Rust**: each call is asked to both languages, and the cases pass to Rust before Python goes |
| Neither: pages, documents, texts | 256 | it serves |

## 4. What complete means

| Where Python is today | At the end | What is lost |
|---|---|---|
| The 126 files, and Python inside the shell | none | reading and changing SMFF in place, in a project |
| Hooks and shell: `run-hooks.sh`, `pre-commit`, `bootstrap.sh`, `check.sh` | thin shell that calls the program | Bash is still needed, as today |
| Renderers | Rust; the templates stay as files | nothing |
| Pages of the panel (425 KB of JavaScript) | inside the program | a project cannot change its panel |
| Tests of SMFF | those that call commands stay in Python and **never go to a project** | who changes SMFF, and its CI, needs Python (Q1 of FEAT-023) |

**At the end a project needs** Bash, Git and the program. Not Rust, not Python. Only the optional telemetry, and the review in GitHub, need `curl`.

**Three places of a project where Python leaves and an update does not arrive** (R): `hooks/on-spec-created_validate.sh`, which without `spec_paths.py` takes a wrong folder in silence; `trusted-review.yml`, which a team copies, and runs `trusted_verify.py` where there is no program; and `quality_checks` that name `.agents/lib/*.py`.

**Python that has no equal in Rust:** `evidence.py` reads tests with `ast`; `test_reports.py` reads XML; 189 expressions, some with look-around. They are written by hand.

## 5. What can be deleted and not ported

"No use" is inside the repository: the projects of the owner were not looked at. **Recommended: the first three. `team` stays** until the owner says otherwise.

| What | Proof | Saves | Lost |
|---|---|---|---|
| `spec-dirs`: 3 files, 30 KB | it renames old folders; here all have the new name | 2 to 3 sessions, 85 KB of tests | a very old project goes first through the last version in Python, which the document has to name |
| `harness.sh` and its `context/`: 6 KB | `progress/backlog.md:20`: "nothing uses the script" | little | nothing |
| FEAT-009, `plugin-packaging` | never approved; no file of it exists | a feature | installing from the market of Claude Code |
| `team`: 14 files, 123 KB | SMFF has no `team-policy.json`; the pilot is "Not started" | 8 to 13 sessions | owners, handoffs and authenticated review for two or more. FEAT-010 has them approved: it has to be amended first |

## 6. The five specs

| | Feature | Content | Sessions | Can begin |
|---|---|---|---|---|
| A | FEAT-023 `rust-complete` | frame, take, kernel, twins, update of a hook, `on-agent` | 10 to 13 | after phase 6 of FEAT-021 |
| B | gates | emit, insight, checks, pace, proofs, flow, briefs, factory, team, shell of the gates | 39 to 65 | after A. **It meets the conditions of the first gate**, in the design of FEAT-023 |
| C | fleet | render, shell, update, release | 20 to 31 | after A; one list of files comes from `checks` |
| D | panel | panel, `look`, orders, FEAT-022, create, join | 21 to 35 | the panel, now, with its `GAP.md`; `orders`, after flow and briefs |
| E | end | what is left of Python, limits, documents, CI, FEAT-010 | 3 to 4 | after D |

**The gates change together.** `integrate` imports `verify`, and `check.sh`, the proofs and `next-phase` share what they keep. With one in Rust and another in Python, a result of one would be used without looking at the program of the other. B will be the largest, so its spec may be cut in two, with one switch at the end.
