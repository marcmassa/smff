# Harness SDD — Usage Convention

Any agent (AI or human) working in this repository follows `AGENTS.md`. This file
restates the rules that keep the harness consistent; `AGENTS.md` wins on any doubt.

## Rules

1. **Read the context, cheaply.** Run `./.agents/bootstrap.sh brief` first; it replaces reading `feature_list.json` and `progress/` in full. Then load only what the task needs (`AGENTS.md §2`).
2. **Harness first.** The Harness SDD is the single operating framework. Work that bypasses the traceability of `feature_list.json`, `specs/` and `progress/` is not allowed.
3. **Do not skip the spec.** `sdd: true` features go spec → human approval → implementation → review → done, through `/spec`, `/approve`, `/implement` and `/done`.
4. **Status changes go through the gate.** Only `./.agents/bootstrap.sh workflow-transition` changes a feature's status. One feature is `in_progress` at a time unless a team policy raises the limit.
5. **`check.sh` is the delivery gate.** It runs once per feature, at `/done`; no feature is `done` unless it passes. While building, the tests of what changed must pass.
6. **Skills.** Project skills live in `.agents/skills/`. If the project declares a registry (`skills.registry` in `.agents/agentic.json`), sync it with `./.agents/skills/sync-skills.sh` before technical work.
7. **Routing.** When the optional `harness` role is declared, it classifies requests with `ROUTING.md`; otherwise `architect-qa` routes.
8. **Document on disk.** Keep `progress/current.md` as the live state only (replace, do not append); when a task finishes, a short summary goes in `progress/history.md`.

Steering, hooks, adapters and the manifest are covered in `docs/framework-map.md`.
