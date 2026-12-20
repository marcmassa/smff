# /done

Run the reviewer on the feature currently in `in_progress` and mark it `done` if all checks pass.

## Steps

1. Run `./.agents/bootstrap.sh brief` and take the feature it lists as `active` (status `in_progress`). Do not read `feature_list.json` in full.
2. If `.agents/agentic.json#hooks[]` declares `on_review_start`, run `./.agents/bootstrap.sh workflow-run-hook --feature-id "<feature_id>" --event on_review_start`; a failed required hook blocks closure until `workflow-recover`.
3. Run `./.agents/bootstrap.sh trace --feature-id "<feature_id>" --write` (plus `--workdir <worktree>`), before
   merging: it writes the `R<n> ↔ test` table into `progress/impl_<feature>.md` from the names of the tests the
   feature's commits touched (`r<n>_…`, `test_r<n>_…`, titles starting `R<n>`). For each requirement it lists
   without a test, find the test that defends it (the phase notes name it) and write it in that row by hand;
   `trace` keeps hand-written rows. After the merge, pass `--base <main before the merge>`: the merge brings the
   feature's files. It refuses (exit 2) to replace a table with one that names far fewer tests; check `--base`
   before reaching for `--force`.
4. Inspect `git status` and `git diff` — only files declared in `specs/<ID>-<name>/design.md` "Affected Files" should be touched.
5. Look for: debug `print()`s, TODO comments without context, hardcoded secrets, stray files.
6. The review is not the implementer's: give `./.agents/bootstrap.sh review-brief --feature-id "<feature_id>" --workdir "<copy>"`
   to a sub-agent that did not build the feature, working in a copy (`./.agents/bootstrap.sh review-copy --feature-id <id>`, plus
   `--from <worktree>` when the feature was built in a git worktree),
   and resolve what it finds. Add the lenses the change calls for with `--lens`
   (`review-brief --lenses` lists them and when each applies; a project adds its own in `.agents/reviews/`).
   If `.agents/agentic.json` declares `team_policy`, commit the candidate and record its closure evidence and review
   (`workflow-evidence`, `workflow-evidence-remove`, `workflow-run-checks`, `workflow-review`) as `docs/workflow-contract.md` ("Commands under a team policy") describes.
   Once the review's findings are known, run `./.agents/bootstrap.sh emit "review recorded" --feature-id "<feature_id>" --prop round=<n> --prop majors=<n> --prop minors=<n>` (a no-op when telemetry is off; counts only, never the findings).
7. Run `./check.sh --quiet`. It must pass with no errors; on failure it prints only the failing sections.
8. If `.agents/agentic.json#hooks[]` declares `on_review_complete`, run `./.agents/bootstrap.sh workflow-run-hook --feature-id "<feature_id>" --event on_review_complete`.
9. On success, mark each task of the `Closure` phase `[x]` as you complete it (the build loop leaves them to
   you, and the transition refuses unfinished tasks), then run `./.agents/bootstrap.sh workflow-transition --feature-id "<feature_id>" --target done`. It enforces the closing gate, updates `feature_list.json`, and runs the `on_feature_done` hooks. Then append a summary entry to `progress/progress.md` (format: `{date} | {type} | {title} | {files} | {next}`).
10. On failure: report the defects and leave the feature in `in_progress`.

## Guardrails

- Do not mark `done` if `./check.sh` or the transition fails, and do not edit `feature_list.json` by hand to get past the gate.
- Do not mark `done` if any R<n> is missing a test or reviewed manual evidence.
- Do not mark `done` if the diff touches files outside the declared scope.
- An agent or the implementer cannot supply the full-SDD closing review. Never invent reviewer names or results.
