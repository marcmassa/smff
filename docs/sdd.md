# Spec Driven Development (SDD) — Complete Documentation

> This document describes in detail the SDD process implemented in the project.
> It is the complete reference for spec_authors, implementers, and reviewers.

---

## 1. Philosophy

SDD (Spec Driven Development) is a process where **requirements, design, and tasks are written and approved before writing a single line of code**. This contrasts with approaches like:

- **Code-first:** the agent writes code directly and then it is reviewed.
- **Chat-driven:** requirements exist only in the conversation, not on disk.

SDD prioritizes **traceability** and **early human approval** over code writing speed. The result is higher quality code, fewer iterations, and a permanent record of why everything was done.

## 2. The SDD Cycle in Detail

### 2.1 pending → spec_ready

**Input:** A feature in `feature_list.json` with `status: "pending"` and `"sdd": true`.

**Who:** `architect-qa` by default, or the optional `spec-author`.

**What it produces:**
- `specs/<ID>-<name>/requirements.md` — requirements in EARS.
- `specs/<ID>-<name>/design.md` — technical decisions.
- `specs/<ID>-<name>/tasks.md` — executable checklist.

**Rules:**
- The spec_author does NOT write code. Only specs.
- The spec_author reads the root `DESIGN.md` to ensure the feature aligns with the global architecture.
- The spec_author reads `specs/templates/` and `docs/sdd.md` before starting.
- The folder in `specs/` is named `<ID>-<name>` from the feature's `id` and `name` in `feature_list.json`
  (`specs/FEAT-010-web-foundation/`), so a spec is found by either. A project created before this rule
  may still hold `specs/<name>/`; the tools read it while the new folder does not exist.
- Each file follows the templates in `specs/templates/`.
- After `spec-check`, run `./.agents/bootstrap.sh workflow-transition --feature-id <ID> --target spec_ready`.

### 2.2 spec_ready → ⏸ Human

**Input:** Feature with `status: "spec_ready"` and files in `specs/<ID>-<name>/`.

**Who:** A human (tech lead, SRE, architect).

**What to review:**
- `requirements.md`: Do the requirements cover all cases? Are they verifiable? Do they use EARS correctly?
- `design.md`: Is the architecture correct? Do the discarded alternatives make sense? Are risks covered?
- `tasks.md`: Are tasks in logical order? Does each R<n> have a test?

**Result:**
- **Approve** → `/approve` records who approved (`workflow-approve`) and moves the feature to `in_progress`. By default, the transition refuses a feature without that record.
- **Request changes** → the spec_author fixes and re-submits.

### 2.3 in_progress → done

**Input:** Feature with `status: "in_progress"`.

**Who:** An implementer and an independent reviewer.

**Default workflow** (for a team policy, see [the team steps](workflow-contract.md#commands-under-a-team-policy)).
1. The implementer follows `tasks.md` by phase, marking `[x]`. `/done` handles the `Closure` phase.
2. For each implementation task: write code, configuration, or infrastructure.
3. For each test task: write tests that verify the referenced R<n>.
4. Document traceability `R<n> ↔ test` in `progress/impl_<feature>.md`.
5. Commit. `/done` then runs `./check.sh`, before the review: it must pass clean.
6. The **reviewer** (a person, or an agent that did not build it) verifies:
   - All implementation tasks are marked `[x]`.
   - Each R<n> has at least one test.
   - `check.sh` passes.
   - No undocumented side effects.
7. If approved, record it with `workflow-review`, finish the closure tasks and merge into the main line.
8. `workflow-transition --feature-id <ID> --target done` asks for the three proofs (checks, review, merge) and closes the feature. The rule, and how a
   person waives a review: [Closing with evidence](workflow-contract.md#closing-with-evidence). Then record it in `progress/progress.md`.

## 3. EARS — Easy Approach to Requirements Syntax

### 3.1 The 5 Patterns

| Pattern | When | Syntax | Example |
|--------|--------|----------|-----------------|
| **Ubiquitous** | The condition is always true | `SHALL <action>` | `The system SHALL use AES-256 encryption` |
| **Event** | Triggered by an event | `WHEN <event> SHALL <action>` | `WHEN the user clicks submit SHALL save data` |
| **State** | Depends on a continuous state | `WHILE <state> SHALL <action>` | `WHILE in maintenance mode SHALL return 503` |
| **Optional** | Varies by configuration | `WHERE <option> SHALL <action>` | `WHERE region is EU SHALL comply with GDPR` |
| **Unwanted** | Response to failures | `IF <condition> THEN SHALL <action>` | `IF connection fails THEN SHALL retry 3 times` |

### 3.2 EARS Hard Rules

1. **Each requirement has a unique, stable ID:** `R1`, `R2`, ...
2. **Each requirement is verifiable by at least one test.**
3. **One requirement = one SHALL.** Do not mix multiple SHALLs in the same sentence.
4. **Only SHALL / SHALL NOT.** Do not use "could", "can", "supports", "should".
5. **Order matters:** R1 before R2 if there is a logical dependency.

## 4. Traceability

### 4.1 The implementation log and the R<n> → test map

`progress/impl_<feature>.md` holds one section per phase and, at delivery, the traceability table:

```markdown
## Phase 2 — Worker

- R3 → `tests/test_worker.py::test_r3_analyses_stored_files`
- Deviation: the queue is polled, not pushed, because the broker has no push API.
- Decision: retries stop at 3; design.md left the number open.
- Open: Q2 for the owner, keep failed files 7 or 30 days?
- Next phase: `Worker.run` takes a stop flag; the shutdown hook must set it.

## Traceability R<n> ↔ test

| R | Tests |
|---|---|
| R1 | `tests/test_security.py::test_r1_encryption_is_aes256` |
| R2 | `tests/test_api.py::test_r2_save_on_submit` |
```

- Each phase appends one section, headed as its phase brief says (`## Phase <n> — <title>`), of at
  most `impl_log.phase_section_lines` lines (`.agents/agentic.json`, default 40): `R<n>` → test lines,
  deviations with their reason, decisions, open items and what the next phase must know. No
  narrative, command output or code. `next-phase` and the phase checks report a phase section over
  that budget in one line; it never blocks.
- At delivery `trace --write` fills the table from the names of the tests the feature wrote
  (`r<n>_…`, `test_r<n>_…`, titles starting `R<n>`, in `it`/`test` calls and their `.each`, `.only`
  and `.skip` forms) and keeps rows written by hand. A test counts only where the feature's own
  commits or uncommitted work added the line that names it, so another feature's tests in a file
  this one edited stay out (`--all` reads every line). When the log already holds a requirement table
  under another heading, `--write` refuses to add a second one unless `--force`.
- Briefs never send an agent to read the log whole. They name the sections a task needs, each with
  its line range `[L<start>-<end>]`, computed from the headings when the brief is built: the phase
  brief the previous phase, deviations, open items and the latest review round; the review brief the
  deviations and the traceability.

### 4.2 Reviewer Verification

The reviewer checks:

1. **Completeness:** Each R<n> has at least one test in the table.
2. **Coverage:** Each listed test actually exists and passes.
3. **Suitability:** The test verifies exactly what the requirement says.
4. **check.sh:** The script passes clean.

## 5. Anti-patterns

### ❌ Ignoring Global Design
If a `specs/<ID>-<name>/design.md` proposes a solution that contradicts the principles in the root `DESIGN.md` without a justified ADR, it is an anti-pattern.

### ❌ Spec without discarded alternatives
`design.md` must include **at least one discarded alternative**. If it doesn't, the spec_author hasn't thought through enough options.

### ❌ Non-verifiable requirements
`R1: The system SHALL be fast` is not verifiable. What does "fast" mean? < 1s? < 100ms? Under what load?

### ❌ Tasks without R<n> references
Every task should reference at least one R<n>. If a task covers no requirement, why does it exist?

### ❌ Mixing features in the same spec
One spec covers ONE feature. If two features are related but can be implemented separately, create separate specs and manage dependencies in `progress/backlog.md`.

### ❌ Implementing without approval
If the spec is in `spec_ready` but the human hasn't approved, NO code is written. The spec_author waits. By default, the transition to `in_progress` is refused until the approval is recorded.

## 6. FAQ

### Can I have specs for features that are not sdd:true?
Without a team policy, yes: nothing validates or requires them. Under a team policy, a feature with a spec cannot be lightweight work. For complex features, use `sdd: true`.

### What if a feature changes during implementation?
Stop and ask the human. Changed requirements or design need a new approval of the exact text (`workflow-approve`); changed task text needs a new human approval too; if `team_policy` is declared, it needs a human-authorized `workflow-scope-change` instead. Only the `[x]` markers in `tasks.md` change without one.

### What if the reviewer is an AI agent?
The AI reviewer verifies traceability and task completeness. Without a team policy its review counts to close a feature, if it did not build it and `workflow-review` records it. The human approval of the spec is always required. If `team_policy` is declared, a human also gives the closing review of a feature with a spec.

### When do I use sdd: false?
For small, low-risk changes: typos, name changes, dependency updates, purely mechanical refactors. It has no spec to approve, and ends with the same proofs; under a team policy, with those of lightweight work (`docs/team-policy.md`). If in doubt, use `sdd: true`.

### Where do defects go?
If `.agents/lib/verify.py` exists, defects go through `/fix`, with no entry in `feature_list.json`: a failing test first, the smallest change, and a merge through `integrate`, which moves the main branch only when the full verification of that merge passes. Without that file, the same by hand: a branch, a test that fails, the smallest change, `./check.sh` and the merge. A fix restores agreed behaviour; anything that adds or changes behaviour is a feature and starts with `/spec`.

## 7. Lifecycle Hooks

The SDD workflow supports **lifecycle hooks** — shell scripts that execute
automatically at specific transition points. Hooks are declared in
`agentic.json#hooks[]` and live in the `hooks/` directory.

### 7.1 Hook Events

| Event | When it fires | Triggered by |
|-------|--------------|-------------|
| `on_spec_created` | After the transition to `spec_ready` | `/spec` |
| `on_spec_approved` | After the transition to `in_progress` | `/approve` |
| `on_implementation_start` | Before implementer begins executing `tasks.md` | `/implement` |
| `on_implementation_complete` | When `next-phase` reports `done`, before closure tasks | `/implement` |
| `on_review_start` | Before reviewer verifies traceability | `/done` |
| `on_review_complete` | After passing checks and recording the review | `/done` |
| `on_feature_done` | After feature is marked `done` in `feature_list.json` | `/done` |
| `on_check_pass` | After `check.sh` exits successfully | `/check` |
| `on_code_edit` | After an agent edits a code file (advisory) | `on-edit` (native edit hook where the CLI has one) |
| `on_phase_complete` | When a phase of `tasks.md` is all `[x]` | `next-phase`, `phase-checks` |
| `on_run_end` | When an agent or sub-agent run ends; if the project declares `context_digest`, stale digests are refreshed first (`docs/context-digest.md`) | `on-run-end` (Claude Code `Stop`/`SubagentStop`); elsewhere `hooks/run-hooks.sh on_run_end` |

### 7.2 Hook Scripts

Each hook is a shell script in `hooks/`. They receive context via environment
variables: the first two always, the others when the command knows them.

- `HOOK_EVENT` — the lifecycle event name
- `ROOT_DIR` — project root
- `FEATURE_ID` — feature ID (e.g., `FEAT-003`)
- `FEATURE_NAME` — feature name
- `AGENT_NAME` — agent that triggered the hook

### 7.3 Hook Runner

Execute all hooks for an event with:

```bash
hooks/run-hooks.sh on_spec_created --feature-id "FEAT-003" --feature-name "book-a-room"
```

The runner executes hooks in declaration order. Each hook's `on_failure` policy
controls the behavior on failure:

| Policy | Behavior |
|--------|----------|
| `warn` | Show a warning and continue; the runner exits 1 at the end (default) |
| `error` | Stop at once. A transition already written stands, and the feature waits for `workflow-recover` |
| `ignore` | Continue; the failure is only printed |

The runner fails closed: a manifest that cannot be read stops with an error (without one there are no hooks to run). A script
that is missing, not executable, or outside the repository (absolute path,
`..`, or a symlink leading out) counts as a failed hook and follows the same
policy; an unknown policy is treated as `error`. Each hook has a time limit:
its optional `timeout_seconds`, else `$HOOK_TIMEOUT_SECONDS`, else 300 seconds.

`hooks/run-hooks.sh` is a copy of `.agents/lib/hook-runner.sh`; change the
canonical file and copy it, never the installed one.

### 7.4 Managing Hooks

```bash
./.agents/bootstrap.sh add-hook --event on_spec_created --script hooks/my-hook.sh --on-failure warn
./.agents/bootstrap.sh remove-hook --event on_spec_created --script hooks/my-hook.sh
./.agents/bootstrap.sh --list-hooks
```

`./.agents/bootstrap.sh --help` lists the commands; some say more with `<command> --help`.
