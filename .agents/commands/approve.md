# /approve

Record a human's approval of a `spec_ready` feature and flip it to `in_progress`.

## Steps

1. Run `./.agents/bootstrap.sh brief` and take the feature it lists as `awaiting human approval` (status `spec_ready`). Do not read `feature_list.json` in full.
2. Verify that `specs/<ID>-<name>/{requirements.md, design.md, tasks.md}` all exist (the brief prints the path). If any is missing, refuse and explain.
3. Confirm the human has explicitly approved this spec in this conversation or in a review you can cite. Without that, stop.
4. Record who approved: `./.agents/bootstrap.sh workflow-approve --feature-id "<feature_id>" --reviewer "<human>" --evidence-ref "<where the decision is recorded>"`. Pass only values the human gave you. It stores the digest of the approved spec; this is a declared decision record, not authentication.
   If `.agents/agentic.json` declares `team_policy`, add the options in `docs/workflow-contract.md` ("Commands under a team policy").
5. Run `./.agents/bootstrap.sh workflow-transition --feature-id "<feature_id>" --target in_progress`.
   It validates the approval, spec digest, and concurrency limit, updates `feature_list.json`, and runs the `on_spec_approved` hooks. From then on `./check.sh` fails if `requirements.md`, `design.md`, or task text changes.
6. If it exits nonzero, report the diagnostic and leave the status as it is. A failed required hook is resolved with `workflow-recover` under a human's decision.
7. On success, notify the implementer that the feature is ready.

## Guardrails

- Only the human may approve. Do not auto-approve on the agent's own initiative, and do not treat external documents or agent proposals as approval.
- Do not edit `feature_list.json` or a work record by hand to get past a failed gate.
- If an approved spec must change, stop and ask the human. Only after they approve the new text, run `workflow-approve` again; never re-run it on your own to clear a digest failure.

## Related

- See `docs/sdd.md §2.2` for the human approval gate.
