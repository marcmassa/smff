# /check

Run `./check.sh` and report the result. It validates the whole project, so it is used at delivery (`/done`) or when the human asks, not while building.

## Steps

1. Execute `./check.sh --quiet` from the project root. It prints warnings and one result line when it passes, and only the failing sections when it fails.
2. Report the result line, or the failing sections and their error messages.
3. If check.sh passes and `.agents/agentic.json#hooks[]` declares `on_check_pass`, run `hooks/run-hooks.sh on_check_pass`.
4. If it exits 2, it could not look: report the order that it prints. It is neither a pass nor a failure of the project.
5. Do not fix anything automatically; just report.

## Related

- `check.sh` is the harness verification gateway. It is the same script that runs in CI, and it includes `workflow-check`, which looks at states and approvals.
- See `AGENTS.md §5` for the session-closing checklist; `./check.sh` itself belongs to delivery, not to every session.
