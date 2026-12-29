# /spec

Create the spec for the first pending feature with `sdd: true`.

## Steps

1. Run `./.agents/bootstrap.sh brief` and take the first feature under `next pending`; confirm it has `"sdd": true`.
2. If none exists, report and stop. Otherwise tell that its spec starts:
   `./.agents/bootstrap.sh emit "spec started" --feature-id "<feature_id>" --log-only`.
3. Read `DESIGN.md`, `specs/templates/`, and `docs/sdd.md` (EARS section).
4. Load any skill in `.agents/skills/` whose frontmatter description matches the feature.
5. Create `specs/<ID>-<name>/requirements.md` (strict EARS, R1, R2, ...): the directory is named from the
   feature's `id` and `name` in `feature_list.json`, e.g. `specs/FEAT-010-web-foundation/`.
6. Create `specs/<ID>-<name>/design.md` (architecture, alternatives, signatures, risks, **at least one discarded alternative**).
7. Create `specs/<ID>-<name>/tasks.md` (T1, T2, ... each referencing R<n>), in phases sized for one
   fresh worker (`specs/templates/tasks.md`). Put every choice the human must make in the open
   questions, with a proposed default: a question found mid-implementation stops the build.
8. Check the spec before a human reads it: give the output of
   `./.agents/bootstrap.sh spec-check --feature-id "<feature_id>"` to a fresh sub-agent (a cheaper model
   will do) as its whole brief, or do the pass yourself without sub-agents. Fix what it reports, in the
   spec and in the specs it shares contracts with, if those are not yet approved.
9. If `.agents/agentic.json` declares `team_policy`, create the work record first with `workflow-init` (`docs/workflow-contract.md`, "Commands under a team policy").
10. Run `./.agents/bootstrap.sh workflow-transition --feature-id "<feature_id>" --target spec_ready`.
    It validates the artifacts, updates `feature_list.json`, and runs the `on_spec_created` hooks.
    If it exits nonzero, report the failure to the user and do NOT proceed.
11. **Stop.** Notify the human to review the spec. When several specs await approval, show them
    `./.agents/bootstrap.sh approvals --questions` (counts, gaps and open questions, read from the
    files) instead of reading every spec to write a summary.

## Guardrails

- Never write code outside `specs/`, `progress/`, and `feature_list.json`.
- Use `SHALL` / `SHALL NOT` only. No soft verbs.
- Include the R<n> ↔ task mapping in `tasks.md`.
