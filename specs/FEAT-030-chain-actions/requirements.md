# Requirements — Do each step from the feature chain

FEAT-030 · First release. The person works in Line (FEAT-028) and Talks (FEAT-029) up to local
integration. Line then guides the person through the remaining commands. Defaults await the owner.

## Requirements

### R1 — One next action
- **Pattern:** Event
- WHEN the person opens a live chain or returns from a talk, Line SHALL show the same next action, responsible actor, blockers and links to the existing detail views on the relevant step.

### R2 — Safe fallback
- **Pattern:** Unwanted
- IF a step lacks a compatible program, module, permission, CLI or reliable evidence, THEN Line SHALL explain the missing part and offer the project's command or recovery instructions while keeping independent actions available.

### R3 — Human decisions
- **Pattern:** Ubiquitous
- SMFF SHALL require explicit human decisions to approve a spec, start work, send a phase, mark tasks, save, confirm or waive a review and integrate, rejecting requests identified as coming from an agent, talk or order at those entry points.

### R4 — Confirm the current work
- **Pattern:** Unwanted
- IF a request is unauthorised, foreign, repeated, from playback or inconsistent with the confirmed preview, THEN the panel SHALL refuse a new effect and show the authorised person the known result or the need for a fresh preview.

### R5 — Start or resume
- **Pattern:** Event
- WHEN the person confirms the approved feature, base commit, branch and working folder, the panel SHALL start or resume it through the project workflow with one matching Git worktree, preserving existing work on any conflict or partial failure.

### R6 — One phase at a time
- **Pattern:** Event
- WHEN the person confirms the buildable phase, CLI, permission and input, Line SHALL start one fresh talk in the feature worktree with the `next-phase` brief and FEAT-029 permission rules, proposing `write` and waiting for a new decision before any other phase.

### R7 — Check before marking
- **Pattern:** Event
- WHEN the person requests completion of a phase, the panel SHALL check the actual work with separate consent for execution, then offer one confirmation of the displayed task marks and phase note only on success or an explicit indication that no checks are declared.

### R8 — Correct in context
- **Pattern:** Unwanted
- IF checks fail, THEN Line SHALL leave unfinished marks untouched, block advancement and offer the failed checks and correction brief for the same talk, explaining any loss of that session and requiring consent to replace it.

### R9 — Inspect changes
- **Pattern:** Event
- WHEN the person inspects a change, Line SHALL show saved and unsaved differences against the main line as text, prioritising sensitive files and identifying conflicts, exclusions, unavailable differences and the exact content eligible for saving.

### R10 — Save a reviewed change
- **Pattern:** Event
- WHEN the person confirms a nonblank message and unchanged content in the feature worktree, the panel SHALL save exactly that preview through `changes` and report the resulting commit or actual refusal, interruption or discrepancy.

### R11 — Verify independently
- **Pattern:** Event
- WHEN the person requests verification of any local branch at any stage, Line SHALL verify its displayed commit and show excluded unsaved edits, queue position or activity, check results, logs and whether the result still applies.

### R12 — An independent reader
- **Pattern:** Event
- WHEN the person confirms a revision ready for review under `done.md`, the panel SHALL start a fresh non-builder talk in read mode in a clean detached Git worktree pinned to that revision, giving it the read-only review brief, diff and check results and preferring another eligible CLI.

### R13 — Confirm each review round
- **Pattern:** Event
- WHEN the person confirms the verdict, actual reviewer, durable evidence and revision, the panel SHALL record the round through `workflow-review` and route requested changes through correction, checks and independent review of the delta.

### R14 — Integrate locally
- **Pattern:** Event
- WHEN the person confirms a reviewed revision for the resolved local main line, Line SHALL use `integrate` to show the candidate, progress, checks and actual result without pushing, publishing or opening a pull request.

### R15 — Explain what remains
- **Pattern:** Event
- WHEN integration stops or finishes, Line SHALL show the observed main-line state, any refusal, missing evidence and remaining commands from `done.md` in order, preserving work, distinguishing receipt from closure and linking to Resources for eligible copies.

### R16 — Recover without replay
- **Pattern:** State
- WHILE a talk or action has unfinished work, the panel SHALL respect existing locks and recover observed state after navigation, disconnection or restart without automatically repeating work, spending quota again or losing unsaved edits.

### R17 — Accessible and private
- **Pattern:** Ubiquitous
- Controls SHALL support keyboard navigation, Spanish and English, light and dark themes and widths from 360 px, keeping talk text, diffs, phase notes and commit messages out of activity events and telemetry.

### R18 — Small optional extension
- **Pattern:** Ubiquitous
- The optional `steps` module SHALL fit 60,000 non-test Rust bytes and 25,000 shipped page bytes with net growth of at most 3,000 bytes in `rs/panel` and 900 in `.agents/panel`, within every existing size limit and without changing `talk` or adding external libraries.

## Traceability with Acceptance Criteria

| Acceptance criterion | Requirements |
|---|---|
| Act from the chain only when permitted | R1–R5, R16 |
| Work through one phase and correct it safely | R6–R8 |
| Inspect, save and verify the actual work | R9–R11 |
| Confirm independent review, integrate locally and see what remains | R12–R15 |
| Keep the extension accessible, private and optional | R2, R17, R18 |

## Open questions

| # | Question and options | Recommended |
|---|---|---|
| Q1 | Default phase permission? (a) Change files, (b) Change and check | (a). Ask for commands unless already allowed. A new test can run arbitrary code. |
| Q2 | Another CLI for review? (a) Prefer, (b) require, (c) no preference | (a). Always require a fresh independent session, even with one CLI. |
| Q3 | GitHub pull requests? (a) After 1.0.0, (b) separately before 1.0.0 | (a). Keep the first delivery local. |
| Q4 | Confirm marks and the phase note (a) together after checks, (b) individually | (a). Show the complete patch once. Leave tasks open if declined. |
