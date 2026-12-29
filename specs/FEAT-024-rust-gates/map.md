# Map — SMFF from Python to Rust

> Version 3, corrected on 2026-12-28 with what nine of the ten phases of FEAT-023 really cost. It takes the place of the map of FEAT-023, which stays as it was approved. The Python was measured over `961445d`. **(M)** was measured
> or tried, **(R)** was read in the code, **(S)** is supposed. KB are 1,000 bytes. **A phase** is one part of the plan. **A session** is one agent once: to build it, to review it or to correct it.

## In short

- **The plan was right in phases, and wrong in sessions by three times.** The map said that corrections add a fifth to a third. That is so in lines (29 of each 100, M), but not in agents: each phase needed some 3.4 sessions (an estimate, §0).
- **Left, after FEAT-023: 104 to 148 phases, some 350 to 500 sessions.** If the owner retires `team`, 95 to 135 and 320 to 460. The map said 110 to 190 sessions in all.
- **On the clock** a phase took from 21 minutes to 1 hour 42, a little over an hour as a mean (M), with up to five agents at once. With four, 29 to 44 steps are left. How many hours that is, nobody knows: one night of the easiest units does not say it.
- **Six parts, and not five.** The gates are two, with one switch at the end of the second; what only tells (reports, briefs) is a part of its own.

## 0. What FEAT-023 cost

| | Figure (M) |
|---|---|
| Phases built | 9 of 10, counted as one session each; the first is the frame, `10a45ba`. The plan said 10 to 13 |
| Reviews | 13, as the coordinator counted them: one each, and two for phases 2, 5, 7 and 8. Git does not show them |
| Commits of corrections | 9, each counted as one session. `283c868` and `e30a81f`, which are no corrections of a review, are not in it |
| In all | 31 for nine phases: **3.4 each, an estimate.** It leaves out corrections made before a commit (phases 3, 4 and 9), the work of the coordinator, phase 10 and the closing. So it is more, and not less |
| Lines | 7,645 built in phases 2 to 9, and 2,248 more to correct them: 29 of each 100 |
| Rust, without tests | `kernel` 123.7 KB for 66.8 of Python, 1.9 times; `log`, a hook with limits, 18.8 for 7.1, 2.6 times |
| Rust in a phase | 20 KB, and as much or more of tests. In all, 256 KB of tests in Python and 35 in Rust |
| Python in a phase | some 14 KB in `kernel`, which only reads and writes; 7 in `log` |

So from here a phase takes **14 KB of Python for the low figure and 8 to 10 for the high one**. The gates start processes and hold locks, so they are nearer to the second (S).

## 1. The units

A unit is a set of files that becomes one crate, with one owner at a time. *Needs* are the crates that it uses (M, by its imports; in *italics*, only if the module is installed). All need `kernel`. Every file is in one unit, and only one (M).

| Unit → crate | Files of Python | KB | Commands that it serves | Needs | Phases |
|---|---|---|---|---|---|
| **kernel** | optional, inventory, pending, safe_fs, workflow_store, approval, spec_text, events, spec_paths, impl_log, git_state; and git_candidate, of `team` | 67 | none alone | `base` | built |
| **log** | agent_events, activity; then telemetry, emit | 15 | `on-agent`; then `emit` | | built; `emit`, 1 to 2 |
| **insight** | reports, test_reports, the 4 `digest*`, run_end | 75 | `report`, `digest`, `on-run-end` | log | 6 to 8 |
| **checks** | check_inputs, check_resources, check_run, stacks, quality, continuous | 66 | `check.sh`, `on-edit`, `phase-checks`, `suggest-checks` | *pace* | 6 to 8 |
| **pace** | check_plan, check_pace, check_groups, check_work, affected | 54 | the same, with a plan | checks | 3 to 5 |
| **proofs** | proof_code, proof_places, proof_runs, proofs | 49 | none alone | checks, flow | 3 to 5 |
| **flow** | workflow, and its _check, _cli, _ops, _state | 37 | `workflow-*`, `spec-digest` | proofs, *factory, team* | 3 to 4 |
| **briefs** | session_brief, work_brief, build_loop, spec_check, trace | 64 | `brief`, `next-phase`, `*-brief`, `review-*`, `spec-check`, `approvals`, `trace`, `archive-log` | checks, proofs, *insight* | 5 to 7 |
| **factory** | verify, integrate | 32 | `verify`, `integrate` | proofs, checks | 3 to 4 |
| **team** | the other 14 of the module `team` | 123 | 11 `workflow-*` | flow | 9 to 13, if it is ported (Q1) |
| **gate shell** | token_limit; `checks/*.sh`, `hook-runner.sh`, `sync-skills.sh`, `run-hooks.sh`, `on-spec-created_validate.sh`, `pre-commit`, `check.sh` | 9, and 40 of shell | `check.sh`, pre-commit, hooks | checks, flow, render | 4 to 5 |
| **render** | the 10 of `adapters/_common`, profile_report | 111 | `<cli>`, `--all`, `--check`, `init`, `add-agent`, `prune`, `clean` | checks (one list of files) | 8 to 12 |
| **shell** | `bootstrap.sh`, `bootstrap-*.sh` | 56 of shell | `add-steering`, `add-hook`, `detect`, `profile` | render | 4 to 6 |
| **update** | export, install_record, removal, `update*` (6) | 98 | `export`, `update-*`, `inventory-adopt` | render | 8 to 10 |
| **release** | release, capabilities | 19 | `release-readiness`, `pilot-validate`, `capabilities` | kernel's `candidate` | 2 |
| **orders** | orders, and 8 `order_*` | 81 | `order`; and phases 2 and 3 of FEAT-022, 2 to 4 more | flow, briefs, look, *log, insight* | 6 to 9 |
| **create** | create, create_files | 36 | `create` | orders, look, flow | 3 to 4 |
| **look** | panel_files, panel_list, panel_look | 38 | none alone | | in those of the panel |
| **panel** | the other 21 `panel*`, order_follow | 244 | `panel` | look, orders, create, flow, briefs, *update* | 2 to 3; then 3 to 5 to join |

To these, 4 phases before the gates and 2 or 3 after (FEAT-024), 6 to 9 for the update and what asks the gates by a command, 8 to 12 for the four switches, and the end (3 to 4). `spec-dirs` is not counted: it is retired (§5).

**Three knots between units, and how each is cut** (M: they are all there are). No crate of Rust can import in a circle.

| Knot | Because | Cut |
|---|---|---|
| proofs ↔ flow, *factory, team* | `proofs.py:263` asks `workflow` if the whole run is needed; `workflow.py:204,215` asks `verify` and `workflow_managed` | `proofs` receives that answer as a value. `flow` declares two questions, "is it verified?" and "what does the policy say?"; `factory` and `team` answer them, and `rs/smff` joins them |
| checks ↔ *pace* | `quality.py` calls four files of `pace` if they are there, and they import it | `checks` declares "who decides what runs", and has the simple answer. `pace` gives the other |
| orders ↔ create ↔ panel | `order_shown` and `create` read lists and files of the panel; the panel starts both. And those files ask the panel in their turn: `panel_files.py:16`, `panel_list.py:88,149`, `panel_look.py:15`, `panel_git.py:35` | `look` goes below all, and imports none of the three. What cleans and shows a text is in `base` already. What asks the disks, runs an action or opens a file of an order is given to it by who calls. The panel receives the actions of orders and of create |

The knots inside a unit (render, update, briefs, panel) stay with one agent. The first phase of a unit writes its interface; who needs only that can begin then.

**How each unit avoids the shared places**

| Place | From FEAT-023 on |
|---|---|
| Dispatcher, `Cargo.toml`, `Cargo.lock`, list of crates | they are all there, empty. A unit writes only in `rs/<unit>/`. A crate of others that is new is asked to the coordinator, who adds it alone |
| `kernel` | closed when phase 2 of FEAT-024 ends, but for what is installed, which FEAT-025 changes (`optional.rs:349`). What a unit lacks, it writes in itself; what two have is joined at the switch |
| `bootstrap.sh`, `modules.json`, `docs/` | only the phase that **switches**, one at a time. A unit ends in the dark |
| `run-suites.sh` | only the coordinator, who registers the suites, empty, when a feature begins |
| The Python | a unit reads it. Only a switch deletes |
| Tests | a unit has `tests/test_rs_<unit>.py` and its cases |

## 2. Order, and what goes at the same time

```
FEAT-023 ─ interfaces ─ rule, suites, projects ─ checks ─ proofs ─ flow ─┐
                                                 pace, factory ──────────┴ in the dark       (B1, FEAT-024)
           sections of check.sh, update, what asks by command ─ switch of the gates          (B2, FEAT-025)
           insight, emit ─ briefs (after checks and proofs) ─ switch of what tells           (B3, FEAT-026)
           render (after checks) ─ update, shell;  release ─ switch of the fleet             (C)
   now     panel ─ orders (after flow and briefs) ─ create ─ join ─ switch of the panel      (D) ─ end (E)
```

| Agents at once | 1 | 2 | 3 | 4 | 6 or more |
|---|---|---|---|---|---|
| Steps, without `team` | 95 to 135 | 51 to 72 | 36 to 51 | **29 to 41** | 26 to 37 |

With `team`, two or three steps more. A phase can be built on another that waits for its corrections; its own end waits for them.

**Critical path:** interfaces, rule, checks, proofs, flow, the dark set, the update, the switch of the gates, and then the other switches, in line. It changed: before, it went by `briefs` and `orders`.

**The switches go in line: B2, B3, C, D.** Each one is merged alone, and is used some days before the next. The panel imports nearly all, so most of the Python goes only at its switch (some 21,500 of 26,300 lines, M in version 2).
Until then each rule is in two languages, and this is the greatest risk. What answers it: the scope is closed, and Python that was ported is frozen (FEAT-023, R2).

**Who gives the work.** One coordinator gives each agent a phase by its number, and joins. The loop of today is not changed: it gives always the first open phase, and `implement.md` says two features at most (R).

**`maxConcurrent` is enough at 4.** FEAT-010 holds a place. The other three are for B1 or B2, and two among B3, C and D. A feature whose review is recorded holds none (R).

**The two features that are on their way**

| Feature | Where it goes |
|---|---|
| FEAT-015, `changes` | in Rust after FEAT-021, with its own crate. If it comes after the frame, it fills the one that is there. Five of its rules are also in units of B. **One owner in Rust for each rule:** what `changes` wrote passes to `kernel` or `proofs` when that unit is ported, and until then a test compares both |
| FEAT-022, version 3 | phase 1, now: cases, page and texts; it needs no Rust and nothing is lost. Phases 2 and 3 go in D, after `orders`: they need its stream and its records in Rust |

## 3. What is behind the size

| | Figure | From |
|---|---|---|
| Rust in a phase | 20 KB, without tests | `kernel` and `log` (M). The panel gave 28 to 34, with fewer limits and hostile cases |
| Factor | 1.9 to 2.6 of Rust for each of Python | the same (M) |
| The panel | 2 to 3 phases | 29 of 35 gaps are closed; 6 are open, one large, all of actions, orders and create (M). Since version 2, five commits closed 11 |
| Sessions in a phase | 3.4 | §0 |
| Rust at the end | 2.4 to 3 MB, without tests (S) | the factor |
| The program | 8 to 12 MB (S) | today 2.2 MB, 0.4 of them pages (M). The limit is 12 MB since FEAT-023 |

**It is measured again** at the ninth phase of FEAT-024 and at its end, before FEAT-025 is approved.

**What would make it cheaper,** and is tried in FEAT-024: the two rules and the projects that failed last night are code before the first unit begins. Of the nine corrections, two were the filters of Git and two were "not seen" taken for "not there" (R).

**What makes it smaller:** tables of events and commands are generated, not written; `panel-rs` has already approvals and journals to use again; a test that calls commands is not translated; the projects, the probes and `unseen.py` are shared by all the units; `base::process` has half of the wait that `pace` needs. No review nor protection is taken away for it.

**The tests are the hidden part.** Today there are some 3,200 in Python (M). Of the 2,859 of December 27, by reading what each one reaches (M, approximate):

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

"No use" is inside the repository; for `team`, also in the settings of the projects in the owner's folder. The first three are retired already. `team` is **not** deleted: it is ported in FEAT-025 (Q1 of FEAT-024).

| What | Proof | Saves | Lost |
|---|---|---|---|
| `spec-dirs`: 3 files, 30 KB | it renames old folders; here all have the new name | 2 to 4 phases, 85 KB of tests | a very old project goes first through the last version in Python, which the document has to name |
| `harness.sh` and its `context/`: 6 KB | `progress/backlog.md:20`: "nothing uses the script" | little | nothing |
| FEAT-009, `plugin-packaging` | never approved; no file of it exists | a feature | installing from the market of Claude Code |
| `team`: 14 files, 123 KB | neither SMFF nor any project in the owner's folder has `team_policy` in its settings (M); the pilot is "Not started" | 9 to 13 phases, 30 to 45 sessions | owners, handoffs and authenticated review for two or more. FEAT-010 has them approved: it has to be amended first |

## 6. The parts

| | Feature | Content | Phases | Sessions | Can begin |
|---|---|---|---|---|---|
| A | FEAT-023 | frame, take, kernel, twins, update of a hook, `on-agent` | 10, one left | 31 until now | — |
| B1 | FEAT-024 `rust-gates` | interfaces, the rule, the suites, the projects; checks, pace, proofs, flow, factory, in the dark | 24 to 33 | 80 to 110 | after A |
| B2 | FEAT-025 | sections of `check.sh`, what is installed, the update, what asks by command, the switch of the gates. With `team`, 9 to 13 phases more | 13 to 18 | 45 to 60 | after B1. **It ends the conditions of the first gate** |
| B3 | FEAT-026 | emit, insight, briefs, their switch | 13 to 19 | 45 to 65 | `insight`, after phase 2 of B1; its switch, after B2 |
| C | fleet | render, shell, update, release | 24 to 33 | 80 to 110 | after phase 5 of B1 |
| D | panel | panel, `look`, orders, FEAT-022, create, join | 18 to 28 | 60 to 95 | the panel, now; `orders`, after flow and briefs |
| E | end | what is left of Python, limits, documents, CI, FEAT-010 | 3 to 4 | 10 to 15 | after D |

**The gates change together.** `integrate` imports `verify`, and `check.sh`, the proofs and `next-phase` share what they keep. With one in Rust and another in Python, a result of one would be used without looking at the program of the other. So B1 switches nothing, and B2 switches all of them at once.
