# Design — The gates in Rust, built and not switched

> Checked against `feat/rust-complete` (`961445d`) on 2026-12-28. **(M)** was measured or tried, on an Apple M2 Pro with a load of 7 to 9; **(R)** was read; **(S)** is supposed. [n] is the finding of the review of FEAT-023.

## Summary

Five crates are filled: `checks`, `pace`, `proofs`, `flow` and `factory`, 22 files and 237 KB of Python (M). Nobody can call them from a project: `bootstrap.sh` and `check.sh` stay as they are, and the program that is built does not serve them. Before them go their interfaces, the two rules that last night taught, a short check of Rust, and the projects that the comparisons lack. At the end, all runs in copies as if it were switched.

## Why two specs, and where the cut is

**Two, with one switch at the end of the second.** The first cannot break anything, and what it costs is measured before anybody approves the one that can.

| | FEAT-024, this one | FEAT-025, the switch |
|---|---|---|
| Content | the five units, in the dark | `check.sh` and its sections, the update, `bootstrap.sh`, `order` and the rest of the Python that asks the gates, and the switch of all at once |
| Phases | 24 to 33 | 13 to 18 |

**What left B.** `insight`, `emit` and `briefs` (147 KB) only tell: they become FEAT-026. Until then `next-phase` asks the gates by the command `phase-checks`. `team` is Q1.

One spec with all would have 37 to 51 phases, and nobody can approve that knowing what it says.

## Affected Files

| File | Action | Reason |
|---------|--------|-------|
| `rs/{checks,pace,proofs,flow,factory}/` | fill | R2 to R9 |
| `rs/kernel/src/{look,judge}.rs` | create | R4, R5 |
| `rs/smff/`, `rs/base/src/lib.rs` | modify | what is served only in tests; the table of classes; the source digest passes from `base` to `smff` (R1, R10, R11) |
| `rs/<unit>/clippy.toml` | create | what a unit may not call (R3, R4) |
| `tests/test_rust*`, `tests/rust_check.py` | modify, create | two suites (R10) |
| `tests/unseen.py`, `tests/twins/` | create, modify | R2, R3, R4 |

## Signatures and Structures

```rust
// kernel::look: the only way in which a unit asks if something is there. None: it does not exist. Err: it could not be known.
pub fn seen(place: &Path) -> Found<Option<Metadata>>;
pub fn read(place: &Path, limit: u64) -> Found<Option<Vec<u8>>>;
// kernel::judge: the first line of every gate, and of each way in to a kept result
pub fn of(root: &Path, running: &str) -> Found<Judge>;             // R5. What uses a kept result takes a &Judge, so it cannot be forgotten
// base::process: it ended, and is not collected
pub fn ended(child: &Child) -> io::Result<bool>;
// checks::limits: what stacks and `verify` use of the turns: the folder of the locks, and how long each one waits
pub fn lock_folder() -> Found<PathBuf>;
// kernel::git_state: whose environment Git gets. All: without any GIT_*. Place: only without where the repository is. Keep: as it is
pub enum Env { All, Place, Keep }
// checks: who decides what runs. `pace` gives the other answer, and `smff` joins them
pub trait Decides {
    fn wrong(&self, checks: &[Check]) -> Found<Option<String>>;                    // the plan cannot work
    fn select(&self, check: &Check, changed: Option<&[Name]>) -> Found<Selected>;  // {affected:…}: what of it runs
    fn supervise(&self, run: Command, limits: &Limits) -> Found<u8>;               // who starts, measures and stops
    fn run(&self, judge: &Judge, asked: &Asked) -> Found<Vec<Outcome>>;            // delivery, full, a phase or a group; each with its id
}
// flow: the two questions that others answer
pub trait Verified { fn passed(&self, judge: &Judge, revision: &str) -> Found<(bool, String)>; }
pub trait Policy { fn validate(&self, judge: &Judge, asked: &Transition) -> Found<()>; }
// smff: class (gate, hook, other) and group of each command, written apart from what serves it
pub const CLASSES: &[(&str, Class, Group)];
```

## The two rules

**1. A project is read with its own meaning.** `kernel::git_state::git` keeps the filters, attributes and settings of the project. `base::git` takes them away, and is only for the panel, which looks at projects that nobody trusted yet.
The Python gives Git three environments, and each unit keeps its own: `git_state.py` takes away every `GIT_*`; `verify.py:57` and `integrate.py:37` only where the repository is; `quality.py:43`, `check_inputs.py:49` and `continuous.py:216` nothing. The kernel has only the first (R).
**2. Not seen is not absent.** Only "it does not exist" is absence. A right that is missing, a file over its limit, a pipe, an answer that was cut or a Git that was killed is an error, with the name of what it was.

Three things hold them:
- **The compiler's check refuses it.** `clippy.toml` in the folder of a crate names what may not be called: `Path::{exists,is_file,is_dir}`, `base::git::run`. It refuses in that crate and not in the others (M). An exception has its reason beside it. `base`, `kernel` and `log` have 42 lines that answer in that way (M): phase 2 looks at each one.
- **One test that all share,** `tests/unseen.py`. A project that passes proves little: with a file less it can pass too. So each list has cases that **fail**, and each one names the file that decides it. The test makes that file unseen: without rights, in a folder without rights, over the limit, a pipe. The gate still does not pass, and no proof is written nor state changed.
  Then it does the same with every other file of that project and of the one that passes: it never passes where the whole project would not.
- **A project with filters** is in every list that asks Git.

Where absent is the safe answer (a kept result that is broken: the check runs again), it is told so, with its reason. **One thing gets stricter:** today an input that cannot be read has always the same digest, so a pass of before counts (`check_inputs.py:44`). In Rust it does not.

## Not reachable before its switch

`bootstrap.sh program` hands any words to the program (R), so a gate that nobody approved would be one order away. The five units are served only with `--features unswitched`, which the tests use, in a store of their own, and `build.sh` never does. Without it, the program says "does not serve", exit 2, as for an unknown word. FEAT-025 takes it away in its switch.

## The entries of the gates

All that `CLASSES` has. A test looks again at `bootstrap.sh`, `check.sh` and its sections, and at what each unit serves, and fails if something is not here. `--version` is answered before the table is looked at, and is not in it.

| Group | Entry today | Command | Class |
|---|---|---|---|
| checks | `check.sh:16` → `check_resources.py`; `project.sh:8` → `quality.py` | `check-turn`; `project-checks` | gate |
| checks | `phase-checks`; `suggest-checks`; `on-edit` | the same | gate; other; hook |
| proof | `options.sh:107` → `proof_runs.py begin`, `end` | `proof-run` | gate |
| states | `spec-digest`; `workflow-{validate,transition,approve,review,run-hook,recover}`; `workflow.sh:57` | the same; `workflow-check` | gate |
| merges | `verify`, `integrate`, with their queues | the same | gate |
| log | `on-agent`, switched in FEAT-023 | the same | hook |

A switch may not split the first four: they share what they keep. `log` is apart. The other `workflow-*` are `team`.

## Protections that the lists must have

R2 covers them all. This says which ones may not be missing: for each, a case that fails without it. *Line:* in `.agents/lib/`.

| Unit | Protection | Line |
|---|---|---|
| checks | a tool that is not there fails, if the check is required. A selector without its module fails also if it is optional; so do a bad declaration and an id that is twice | `check_run.py:82-97`, `quality.py:246` |
| | a pass of before counts only with the same command and inputs, also with `--full` when there is no plan; there, a failure takes it away | `check_run.py:98`, `quality.py:271` |
| | one delivery at a time; over its time, memory or processor, all its group is stopped. Without `ps` it warns once, and only the time is left | `check_resources.py:60-88,117-138,169-195` |
| pace | what needs one that failed does not run, and fails if it is required; a light one that is **required** and fails stops the heavy ones, and an optional one does not; one without a result did not pass | `check_plan.py:212-252` |
| | with a plan, `--full` uses no pass of before | `check_pace.py:118-120` |
| | one that breaks never passes; a full failure takes the kept pass away; what it signals is of its session | `check_pace.py:156-168`, `check_groups.py:252-275` |
| proofs | a run counts if all is committed and seen by Git at both ends, on the same commit; a failure takes the pass away | `proof_runs.py:45-70` |
| | no proof from a group, nor with `--py-only` and its like | `options.sh:106-114` |
| | the review is of the code that the main line received, and nothing of it is lost | `proofs.py:195-236` |
| flow | the approval is of these texts and these tasks, and `done` needs all the tasks | `workflow.py:130-170` |
| | an order neither approves nor waives a review | `workflow_cli.py:57-73` |
| | a state is written only over the one that was read; one half done is refused | `workflow_store.py:55-62` |
| | before a hook runs, outside of the lock, its mark is written; if it is cut, a person decides, and it is not run again | `workflow_ops.py:127-149,171-177`, `workflow_state.py:75-88` |
| factory | a merge is not verified again only with both: its tree verified, and a whole run of its code that is still kept. Without the second, all runs again | `integrate.py:137-144` |
| | if the main line moved, the merge is made and judged again; it moves only from the tip that was judged | `integrate.py:87,149` |
| | what is not saved and is in the way stops it before any check | `integrate.py:132` |

## Conditions of the first gate

What lives in the program is proved here, in copies of projects. FEAT-025 proves all of them again by the real entries, and may not switch while one is missing. Its parts, each with one owner: **entries** (`bootstrap.sh`, `check.sh` and `next-phase`), **update**, **orders**, **installed**.

| Condition | Here, and its proof | In FEAT-025: part, and its proof |
|---|---|---|
| The candidate's program [1] | R6, phases 20 to 22: a merge that changes the source, with a pass kept for its tree: exit 2, and `main` stays | entries: the same |
| Classes apart [2] | R11, phase 23: missing, twice, another class (`verify` as a hook), half a group | entries: what is switched is compared with it |
| Every way in [3] | `Judge`, phase 2: in each gate, another program and a result of before: exit 2 | entries: the program deleted, in each entry of the table and in `next-phase`, which keeps its worktree and the names of what failed. Orders: `order` judges what an agent did with the program of before the order |
| An update that was cut [4] | `Judge`: each command, in a project whose update is `started` | entries: all stop but the recovery. Update: killed after each write, both ways |
| To accept shows all [5] | — | update: the whole set, sealed by a digest; one of before is refused; the program is looked for again just before writing; the launcher cannot be kept |
| The program before the files [7] | — | update: without the program nothing is written; then it is taken without the network |
| Two switches back [8] | — | update: two switches, an empty store, another clone without Rust or network |
| Orders and the verifier [12] | the words of its process, phase 21 | orders: it ends while each verifier works, and none is killed; an approval in a terminal reaches it |
| What is installed [13] | — | installed: a version in the place of file names, in the kernel (`optional.rs:349`), the panel and the hooks; modules whole, in part, left out and of today |
| `on-edit` [21] | R9, phase 10: the two forms with each failure, and refused by `Judge` | entries: also when the launcher refuses |
| What a project calls [23] | — | update: the two files that do; a variable; a script that calls another; one that is not solved |

**The Python of a project has 3 lines left** (M), so [4], [5], [7], [8] and [23] are not here. In FEAT-025 the switch deletes more than they add (S).
**`run.sh` has 6 bytes left** (M), and needs none.

## How each part works

**The candidate.** Where Git follows SMFF, all that says which program it is, or starts it, comes from its commit. That is the *start*: `check.sh`, `.agents/bootstrap.sh`, the `.sh` of `.agents/lib/` and `lib/checks/`, `program/run.sh`, `program/source` and `.harness/installed.json`; in the checkout of SMFF, `rs/` and what `rs/inputs` names, and neither `source` nor inventory.

1. The objects of Git with those names are written as they are, without filters, to a private folder that is new each time. In the checkout, `source` is what the `run.sh` of the commit answers there to `--digest`. In a project it is the whole file, with its line `uncommitted`.
2. The `bootstrap.sh` of that folder, without `ROOT_DIR` nor `BASH_ENV`, runs `program --version`: so the inventory is looked at too. It has to answer `smff <digest>`, exactly.
3. Only then a result is read, for each commit: also in the filter of the queue, `--status` and `passed` (`verify.py:288,353,365`).
4. Before a run, the verification tree gets the same bytes, and each one is compared. None of the start is copied from the caller, and one that the commit does not have is deleted, the inventory of before too: `.harness/` is not cleaned today (`verify.py:50`).

| The commit | |
|---|---|
| has the start of a project, with each `.sh` that its inventory names, or that of the checkout | its program runs the checks. The one that was called only directs |
| has nothing of it, and Git ignores it all in the folder that asks | the installation of that folder judges, as today, with the program that its `source` names. In 1 and 4 its files take the place of the objects of Git, with its inventory, which today is not copied |
| anything else: a part of it, nothing and Git does not ignore it, both starts, or one of before the program | exit 2, and why: a mistake to correct |

**Judged by the installation** (the first project is so, R): the output says "judged by the installation of this computer, not by the commit", and `verified.json` and `checks.json` keep `judge` and the program. A result counts only for its own kind; one of Python, without `judge`, is of the kind of its commit. *The risk that stays, as today:* if that installation is old or was changed, the result is of it, and nothing in the commit shows it.
Nor is this a defence from who changes Git's objects or the store on purpose.
The order that is printed is, in a project, the two ways of FEAT-023; in the checkout, `./rs/build.sh` in a worktree of that commit, which for a merge is the verification tree. *Its price:* in SMFF, each merge that mixes two lines and changes `rs/` asks once for it.

**What is kept.** `check-cache.json`, `checks.json`, `verified.json`, the queues, the proofs and the feature list keep their places, their locks and, but for `judge`, their format.

**Processes.** Those that a check starts have their group, a time, and limits of memory and processor, measured by `ps`. No `unsafe`: `base::process::exited` looks without collecting, but then kills and collects at once (R): phase 2 takes the look apart, so that `pace` first cleans its session and then collects. The drain of `verify --start` lives on by itself, on purpose.

**The syntax of Python.** `quality.py` compiles the `.py` files of the project inside itself. The program asks the `python3` of the project for the same `compile(bytes, path, 'exec')`, which runs nothing; to parse is not enough, for it takes a `return` outside of a function. If there are such files and no `python3`, the check fails and says it. An accepted difference.

## The projects that the comparisons lack

Made once in phase 4:

| For | Projects |
|---|---|
| Git | a filter as that of LFS, `required`, and the same with its program missing; ends of line by attributes; `skip-worktree`; a short clone; a submodule with changes; no Git |
| SMFF in it | followed by Git; ignored, whole or in part; an update cut half way; a store without its program, or with another |
| Checks | several that pass and one that fails; one that hangs, leaves a process, writes 50 MB, needs a stack, has parts and groups; a tool that is not there; checks that are badly written; none |
| States | a feature in each state, and the mark of a hook that was cut; a spec edited after its approval; a review of another code; a hook that fails |
| Work received | merged, by fast-forward, squashed, rebased, with a conflict solved by hand; two main lines; a branch in another worktree |
| Machine | the turn, the lock and the verification tree held by the other language; a queue with old commits; a main line that moves meanwhile |

The runner gives 5 seconds and does not see a process that leaves its group: these lists ask for more, and what must end (R8) has its own tests, which look for a mark in all the processes.

## The check of Rust

Today it takes 46 seconds (M): 21 of format, `clippy`, tests and build; 24 of the faults and the installation. **The 21 are always from nothing.** For Cargo, the new folder of each time is another crate, so `rs/target` is never used.

| Change | Measured |
|---|---|
| The copy goes to one folder, always the same, outside of the checkout. A file is written only if its bytes are others, and one that left is deleted. Private, with a lock, no links | nothing changed: 4.5 s. `kernel` changed: 13.1 |
| The digest of the source passes from `base`, which all use, to `smff`. Today it changes with each line, and all is built again | one unit changed: 7.4 s; with the digest where it is, 15.3 |
| Two suites. `test_rust`: the faults and the installation. `test_rust_code`: the code itself | 24 s, which do not grow with the units; and the figures above |

With the five units there are three times as many bytes: from nothing, some 65 to 80 seconds (S), so its limit is 180. **Nothing is proved less:** each time, the folder is compared with the source file by file, the home and settings of Cargo are new, the crates are checked with their sums, and language, sizes, lints and licences are looked at. The same four commands run over all the crates, with every test; only what is identical is not compiled again. It begins from nothing with `--fresh`, at the end of each feature, and in a new clone.
Each fault of today is tried from nothing and after a good run, also with an old date.
This changes R8 of FEAT-021, which gives 60 seconds to all.

## Error Handling

| Condition | Response |
|-----------|-----------|
| The program is not that of the tree, or an update was cut | nothing is read, run nor written. A gate: exit 2, which one it asks for, and the order that solves it. `on-edit`: `{}` and 0 with `--reply-json`; by hand, why, and 1 |
| A gate is killed | what it judged has no result; at the next one, its stacks are stopped first, as today |

## Discarded Alternatives

- **To switch unit by unit.** They use what the others keep: a result would count without anybody looking at the program that gave it.
- **To switch first a small gate.** All of [4], [5], [7] and [8] would have to be written for it, in Python, with 3 lines left.
- **That `integrate` builds what is missing.** In FEAT-021, nothing compiles by itself.

## Risks

- **Two languages for longer.** The Python of the five units is frozen when each one is joined (FEAT-023, R2). A fix costs both languages and a case.
- **`pace` is the hardest:** a phase of it that does not fit is cut in two; it is in the high figure.
- **Linux was never run** in FEAT-023. Here groups, `ps` and locks differ from macOS: before the switch, a computer with Linux has to run the suites.
