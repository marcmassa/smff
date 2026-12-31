# Amendment for 1.0 — applied

> FEAT-010 · Written on 2026-12-31 and **applied** the same day to `requirements.md`, `design.md` and `tasks.md`. This page stays as the
> record of what changed and why. The approval of the new text is recorded apart, with `workflow-approve`.

FEAT-010 was written when SMFF was in Python. Since 2026-12-30 all of it is in Rust and the modules `team` and `release` are gone.

**Where each decision is.** "D1" and "the table" are in `specs/FEAT-025-all-rust/requirements.md`, whose recorded approval is of 2026-12-30
(by the owner; an earlier text of it, by delegation). Its part "Decided by the owner" has D1, which retires `team`; "What goes" lists the retired commands; "What FEAT-010 needs" lists the changes of this spec and says that they need their own
approval. The code went in `3009badf` (phase 47: the Python, `trusted-review.yml`) and `cf5b97b3` (phase 48: `team`, `release`), and
reached main in `62a3fcd3`. Lines marked **new** are not in that table: they were found by reading the code for this draft.

## In short

| | Requirements |
|---|---|
| Stay as they are (11) | R2, R3, R4, R5, R11, R12, R13, R14, R24, R25, R29 |
| Change (13) | R6, R9, R10, R16, R17, R22, R23, R26, R27, R28, R30, R31, R32 |
| Retire (8) | R1, R7, R8, R15, R18, R19, R20, R21 |

A retired number is not used again. "Stay" says that the text is true, not that a test shows it: that is in
`releases/1.0.0/requirements.md`.

## Scope

| Now | Proposed |
|---|---|
| "in Bash, standard-library Python and Rust with approved crates. A project needs Bash, Git and Python 3.10 or later; what is written in Rust also needs its program, and without it no gate stops working" | "in Bash and Rust with approved crates. A project needs Bash, Git 2.38 or later and the program of SMFF, which each computer has once. Without the program every command and every check stops with exit 2 and says how to get it" |
| "Preserve five adapter entry points" (**new**: there are six) | "Preserve the six adapter entry points" |
| Context: "Team approval, ownership, and release evidence need explicit contracts" | "Approval, review and release evidence need explicit contracts" |

## Retired

| R | It asked, in a few words | Why it goes | Decision |
|---|---|---|---|
| R1 | `profile` gives a complete report with exit 0 | `profile` answers "was retired". `init` alone says the state of the setup, and `brief` that of the work | "What goes", and the table |
| R7 | A team policy defines who owns and authorizes each thing | An active `team_policy` is refused by the gates and by the update. What only a person decides is in `AGENTS.md` §3 and in `CONTRIBUTING.md`, "Releases" | D1, the table |
| R8 | A lightweight item records scope, risk, evidence and a closing review | There are no light records. A feature with `"sdd": false` has no spec, and ends with the same proofs | D1, the table |
| R15 | A trusted CI result, tied to the revision, where the repository asks for it | `trusted-review.yml` and its code are deleted. A name is declared, not authenticated. Who needs proof uses a rule of the server that asks for an approved pull request | D1, the table |
| R18 | A work record with feature, owner, branch, dependencies, revision and handoff | `progress/work/` is no longer written, and a record there is refused | D1, the table |
| R19 | A claim in conflict is refused | There are no claims. One branch for each feature | D1, the table |
| R20 | A handoff has objective, changes, checks, decisions and next action | `workflow-handoff` was retired. `docs/workflow-contract.md` says to write `progress/current.md` | D1, the table |
| R21 | A reassignment keeps the claim of before | No claims, so nothing to reassign | D1, the table |

## Changed

### R6 — CI baseline (Ubiquitous)
Now: the mandatory suite on Ubuntu and macOS with Python 3.10 and 3.13. The table.

> The CI configuration SHALL execute every registered suite once on Ubuntu and once on macOS, with Rust and bun, including the tests of the
> hook that limits the size of a staged file.

### R9 — Full SDD protection (State)
Now: "WHILE a work item is classified as full SDD". **New**: there are no classes, and the gate can be turned off
(`"proofs": {"approval": false}`), which `workflow-check` names each time.

> WHILE a feature does not have `"sdd": false` and the gate `approval` is on, as it is by default, the workflow SHALL require the recorded
> approval of its requirements and design by a person before implementation.

### R10 — A waived review is accountable (Event)
Now: each exception or change of scope records its reason, authorizer, controls and reapproval. The table. A change of the text of a spec
needs its approval again (R13).

> WHEN a person waives a review, the workflow SHALL record who waived it, the reason and where they said it.

### R16 — A requirement without a test is named (Event)
Now: an evidence validator requires a test or reviewed evidence for each requirement. The table: "the gate goes". **It stops nothing**, and
whoever reads the text has to know it.

> WHEN `trace` runs for a feature, it SHALL name each declared requirement without a test found by name or a reference written by hand.

### R17 — Closing gate (Event)
Now: completion is refused with unfinished tasks, failed checks, stale evidence or no review. **New**: the evidence of R16 went, the merge
is asked for, a review can be waived, and each gate can be turned off.

> WHEN completion is requested, the workflow SHALL refuse a feature with an unfinished task or without the proof of any gate that is on: a
> whole run of the checks that passed on the code of the main line, a review approved or waived for the code that was delivered, and the
> main line having received it.

### R22 — Who is believed (Ubiquitous)
Now: "the team instructions". The table: it stays, in `workflow-contract.md`. Only the subject changes.

> The workflow contract SHALL distinguish the policy of the project, approved specs, data from outside and proposals of agents.

### R23 — Versioned formats (Ubiquitous)
Now: it includes the format of the work record. The table.

> The framework SHALL declare its release version, the format versions of the manifest and of the inventory, and the ranges that it supports.

`versions.json` still declares `work_record`, and the program still reads it from the inventory. It does no harm; to take it out touches
`rs/kernel` and `rs/update`, so it is proposed for after 1.0.0.

### R26 — Narrow ownership (Ubiquitous)
Now: it includes "protection". **New**: SMFF has no rule that protects files of a tool folder by path
(`docs/compatibility.md`: the `deny` list of Claude Code is empty).

> Generation, update, cleanup and removal SHALL target the files that SMFF recorded as its own rather than treating complete tool
> configuration directories as framework-owned.

### R27 — Honest adapter capabilities (Ubiquitous)
Now: the matrix also gives "validation evidence for each adapter". The table: a page kept by hand.

> The compatibility page SHALL state for each adapter its instructions, commands, enforcement level, unsupported behavior, and what was not
> tried with the CLI itself.

### R28 — Maintainable documentation (Ubiquitous)
Now: it includes a "human/AI policy". The table.

> The documentation SHALL provide a short navigation entry, contributor setup, the workflow contract, maintenance instructions, the
> procedures to update and go back, and who owns a release, without claiming unverified guarantees.

### R30 — Real pilot evidence (State)
Now: the same, with a handoff that was a record of `team`. The table: looked at by hand.

> WHILE a stable version is prepared, the list of `docs/maintenance.md` SHALL require a report, reviewed by a person who took part, of one real
> small-team pilot, covering installation, one approved change, review, a handoff written in `progress/current.md`, update and recovery, with
> its measures and open issues, and a published list of the contexts that no real pilot covered.

### R31 — Stable readiness (Event)
Now: a release validator refuses readiness. The table: "a written list that the owner goes through". **No command refuses anything.**

> WHEN version 1.0 is proposed, the maintenance page SHALL give the list that the owner goes through by hand on one commit: whole
> verification, macOS and Linux, the program for each kind of computer, install, update and way back, the compatibility page, the tests of
> each requirement, the pilot, what nobody tried, and no open defect that stops the release.

### R32 — Publication authority (Event)
Now: "WHEN release readiness succeeds, the workflow SHALL leave…". **New**: no command says that a release is ready, and none publishes.

> WHEN the owner has gone through the list, the public tag, any package and any announcement SHALL wait for their explicit yes to the
> exact commit.

### Acceptance and verification map
It names tests in Python that were deleted. Proposed: one sentence, "The tests of each requirement are in
`releases/1.0.0/requirements.md`", in place of the table.

## Tasks

The marks of T1 to T25 stay: they say what was done then. A note goes above M2: "What T9 to T11, T13, T14 and T16 to T19 built for `team`,
T22 for `capabilities` and T25 for `pilot-validate` and `release-readiness` was retired by FEAT-025". The exits of M2 and M4, and the
sentence on repository authentication in the exit of M3, get "(retired)".

| Task | What changes |
|---|---|
| T26 | Add: the sitting is `releases/1.0.0/last-sitting.md`; the version number is 1.0.0 before it, for the report has to say 1.0.0; the handoff is a commit of `progress/current.md` and a new session that goes on from it |
| T27 | The text is true. What is left: compare with T26, list the open defects, and take out two sentences on a "readiness command" |
| T28 | "generate 1.0 readiness evidence" → "write in `releases/1.0.0/` who checked each line of the list, the commit, the day and what they saw". "mandatory CI" → "the suites on macOS and Linux for that commit" |
| T29 | "candidate artifacts" → "the exact commit, `releases/1.0.0/notes.md` and the limits". The rest stays |
| T30 | "all 32 R identifiers" → "the 24 that stay or change". "trusted CI" → "hosted CI". The reviewer built none of it |
| T31 | There is no "release readiness validation". New text: "Run `./.agents/bootstrap.sh verify <commit>`; `verify --status <commit>` exits 0 (3 is a pass by zones, and does not serve). Run `.githooks/pre-commit --base <commit of before> --candidate <commit>`. Record both" |
| T32 | Add: a review recorded with `workflow-review --revision main`, for the work is in main and the branch with the name of this feature is old. `progress/current.md` is reset as `AGENTS.md` §5 says |

In the table "Requirement → primary tasks", the eight retired rows say "retired".

## Design

`design.md` is part of what is approved, so it changes too. Smallest change: a note at its top, "The parts on `team` and on `release` were
retired by FEAT-025; where this text and the requirements differ, the requirements count", and these corrections:

| Part | Change |
|---|---|
| Summary, "standard-library workflow layer"; Baseline, "Existing Python minimum" | Rust and the program; the line on Python goes |
| Components | The rows of `.agents/lib/`, `render.py`, `team-policy`, `work-record`, `release-evidence`, `progress/work/`, `progress/handoffs/`, `docs/team-policy.md`, `readiness.json` and `validation.md` go |
| M2; M3 from "Example work record" to "Evidence records"; M4 | Retired. The digest of the approval, in M3, stays |
| M6, "the module `team` was not tried by several people" | "no team of several people tried SMFF" |
| M6, "Release readiness is an offline command" | "is a list that the owner goes through by hand" |
| M6, "the four combinations of R6"; "`ci.json` names where" | "both systems of R6"; "the note of that line names where" |
| Rollout, "strict repository mode" | Goes |

## Which commit has the tag

Not decided anywhere, and it needs an answer (**new**). The report of the pilot and the notes of each line are files of this repository, and
for the proofs of SMFF `docs/` and `releases/` count as code. So they are written after the commit that they talk about, and that commit
cannot have the tag with them inside.

Proposed: (1) the number 1.0.0 and all code are in main: the candidate; (2) the sitting is done with it; (3) one commit more, with files of
`docs/pilots/` and `releases/` only; (4) `git diff --name-only <candidate> <that commit>` shows nothing else, and that commit is verified
whole; (5) the tag goes on it. What a project receives is the same in both: `export` takes nothing from those two folders.
