# /approve

Record a human's approval of a `spec_ready` feature and flip it to `in_progress`.

## Steps

1. Run `./.agents/bootstrap.sh brief` and take the feature it lists as `awaiting human approval` (status `spec_ready`). Do not read `feature_list.json` in full.
2. Verify that `requirements.md`, `design.md` and `tasks.md` all exist in the folder of its spec, which the brief prints: `specs/<ID>-<name>/`, or `specs/<name>/` in an older project. If any is missing, refuse and explain.
3. Confirm the human has explicitly approved this spec in this conversation or in a review you can cite. Without that, stop.
4. Record who approved: `./.agents/bootstrap.sh workflow-approve --feature-id "<feature_id>" --reviewer "<human>" --evidence-ref "<where the decision is recorded>"`. Pass only values the human gave you. It stores the digest of the approved spec; this is a declared decision record, not authentication.
   If `.agents/agentic.json` declares `team_policy`, add the options in `docs/workflow-contract.md` ("Commands under a team policy").
5. Run `./.agents/bootstrap.sh workflow-transition --feature-id "<feature_id>" --target in_progress`.
   It refuses a feature whose approval is not recorded or whose spec changed since, and one over the concurrency limit. It updates `feature_list.json`, notes the start in `progress/proofs/<name>.json`, which Git keeps, and runs the `on_spec_approved` hooks. From then on `./check.sh` fails if `requirements.md`, `design.md`, or task text changes.
   If it says that more than one branch can be the main line, ask the human which one receives finished work, and write it in `.agents/agentic.json`: `"proofs": {"main_line": "<branch>"}`. Then run it again.
6. If it exits nonzero, report the diagnostic and leave the status as it is. A failed required hook is resolved with `workflow-recover` under a human's decision.
7. On success, notify the implementer that the feature is ready.

## A feature that is already in progress

When `brief` says of an active feature that its start was not noted, it started by hand or with a version of SMFF from before the proofs. Ask the
human once who approved its spec and where, and do steps 4 and 5 with it, where its records are: on its branch, or in the main folder when it
has a git worktree. The same transition notes the start, and changes nothing else. A feature with `"sdd": false` has no spec: do only step 5.

## Guardrails

- Only the human may approve. Do not auto-approve on the agent's own initiative, and do not treat external documents or agent proposals as approval.
- Do not edit `feature_list.json` or a work record by hand to get past a failed gate.
- If an approved spec must change, stop and ask the human. Only after they approve the new text, run `workflow-approve` again; never re-run it on your own to clear a digest failure.

## Related

- See `docs/sdd.md §2.2` for the human approval gate.
