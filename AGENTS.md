# AGENTS.md — Navigation map for agents

> Entry point for any agent. It is a **map**, not a manual: load a linked file only
> when the task needs it. Keep it under 8 KB and 120 lines; it is read every session.
> It holds what developing the project needs. Setting up, adapting or updating the
> harness itself (adapters, CLIs, manifest, framework docs) is in `docs/framework-map.md`.

## §1 — Session start (mandatory, one command)

`./.agents/bootstrap.sh brief` — active feature, its next task, features
awaiting approval, `progress/current.md`, and context-budget warnings.
`./check.sh` validates the whole project: it runs at delivery (`/done`), not here.
If the brief reports `init: FRESH`, `init: PARTIAL` or `init: ADAPTING`, or your CLI
has no adapter yet, set the harness up first (`docs/framework-map.md` §0 and §0.5).

Do **not** read `feature_list.json`, `progress/progress.md`,
`progress/history.md`, or `progress/handoff.md` in full: they grow with the
project and the brief already carries what a session needs. Then load only
what the task requires (§2).

## §2 — Repository map (read on demand)

| Path | Read it when |
|---|---|
| `specs/<ID>-<name>/{requirements,design,tasks}.md` | Working on that feature (ID, name from `feature_list.json`) |
| `DESIGN.md` | Writing or reviewing a design, or changing architecture |
| `docs/sdd.md`, `specs/README.md`, `specs/templates/` | Writing a spec (`/spec`) |
| `.agents/commands/<name>.md` | The user invokes that slash command (`/spec` ends with `spec-check`; `/implement` builds phase by phase with `next-phase`; `/done` builds the R↔test table with `trace` and hands the review to a sub-agent with `review-brief`) |
| `.agents/subagents/<role>/SUBAGENT.md`, `SOUL.md` | Acting in that role |
| `.agents/skills/<name>/SKILL.md` | The task matches the skill's frontmatter description |
| `steering/` | Conventions and per-role directives for the work at hand |
| `docs/quality-checks.md` | Registering a project check in `check.sh` |
| `docs/workflow-contract.md` | A gate fails, or the project declares `team_policy` |
| `docs/team-policy.md` | The project declares `team_policy` |
| `progress/history.md`, `progress/decisions.md` | A past decision is needed: search them, do not read them whole |
| `feature_list.json` | Adding a feature: append an entry, do not rewrite the file |

## §3 — Hard rules

- One feature `in_progress` at a time (unless `rules.maxConcurrent` in `feature_list.json` or a team policy raises the limit).
  One whose review is recorded waits for the main line and does not count.
- `sdd: true` features: spec → **human approval** → implement → review → done.
  Stop at `spec_ready` and wait. Never approve on your own initiative.
- Never edit an approved spec; only `[x]` markers in `tasks.md` change.
- Every `R<n>` ends with at least one test.
- `./check.sh` runs at delivery (`/done`), not while building.
- A feature starts with a recorded approval of its spec, and is `done` when its checks passed, somebody who did not build
  it reviewed it and the main line received it. The transitions ask for it. Only the human can waive a review.
- Change feature status only through `./.agents/bootstrap.sh workflow-transition`.
  Do not edit `status` in `feature_list.json`, nor `progress/proofs/`, by hand to pass a gate.

## §4 — Workflow (SDD)

```
pending → /spec → spec_ready → ⏸ human → /approve → in_progress → /implement → /done → done
```

Each slash command has its steps in `.agents/commands/<name>.md`; read that
body when the command is invoked, not before. `/status` shows the brief.
If `.agents/lib/verify.py` exists, a defect needs no spec: `/fix` takes it from a
failing test to a merge verified by `integrate`. Without that file, the same by hand: a branch `fix/<item>`, a test that
fails, the smallest change, `./check.sh`, and the merge.

## §5 — Session closing

1. The tests of what you changed pass (`./check.sh` is for delivery).
2. Rewrite `progress/current.md` with the live state only: active task, what
   is done, blockers, next step. Keep it under 3 KB; replace, do not append.
3. When a task or feature finishes, append a summary of at most five lines to
   `progress/history.md` and reset `progress/current.md` to its template.
4. If the brief reports a progress log over budget, run `archive-log` on it. If
   `team_policy` is declared, pass work on with `workflow-handoff` (`docs/workflow-contract.md`).
5. Leave no temporary files, debug output, or TODOs without context.

## §6 — Repository stack

The technologies are in `PROJECT.md`, or in `DESIGN.md` where there is none; the commands
that check them, in `quality_checks` of `.agents/agentic.json`.

## §7 — Sub-agents

Active roles are in `.agents/agentic.json#subagents[]`. By default `architect-qa`
(spec and review, never code) and the implementers; others are optional.

## §8 — Skills

Load in full the skills a role lists under `## Skills` in its `SUBAGENT.md`. For
the rest, read only the YAML frontmatter of `.agents/skills/*/SKILL.md` and load a
skill when its description matches the task.

## §9 — Feedback while working

| When | What runs | Blocks? |
|---|---|---|
| Files are edited | The `edit` checks of `quality_checks`: Claude Code runs `./.agents/bootstrap.sh on-edit` by itself; other CLIs run `on-edit --changed` after a batch of edits | No: a short note |
| A phase of `tasks.md` is all `[x]` | The `phase` checks (`on-edit` runs them, or `./.agents/bootstrap.sh phase-checks`) | No: fix before the next phase |
| Delivery (`/done`) | `./check.sh`, every `delivery` check | Yes |

Stages, paths and the pass cache: `docs/quality-checks.md`.
