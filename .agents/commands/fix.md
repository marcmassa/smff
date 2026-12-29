# /fix

Fix one defect or one small backlog item, without a spec, up to a verified merge.

## Steps

1. Take the item the human names, or its entry in `progress/backlog.md` (search it; do not read the file whole).
2. Decide whether it is a fix. Stop and propose `/spec` when it adds behaviour, changes a requirement of an
   approved spec, changes a public contract, or needs a design decision: a fix restores what was already agreed.
3. Create the branch `fix/<item>` from the main branch, in a git worktree when another change is being built here.
4. Reproduce it first: write a test that fails because of the defect, and run it to see it fail for that reason.
   If the item cannot fail a test (text, configuration), say in the report what you checked instead.
5. Make the smallest change that turns the test green. Anything else you notice goes to `progress/backlog.md`,
   not into this branch.
6. Run the tests of what changed, not `./check.sh`: the full verification comes with the merge. Remove the item
   from `progress/backlog.md`, add one line to `progress/progress.md` (format:
   `{date} | {type} | {title} | {files} | {next}`) and commit, so the record travels with the fix.
7. When the change touches security, data, concurrency or a gate, give the diff to a sub-agent that did not
   write it, working in a copy, and resolve what it finds.
8. If `docs/changes.md` exists, run `./.agents/bootstrap.sh changes fix/<item>` first, and solve what it names as `IN THE WAY`.
   Run `./.agents/bootstrap.sh integrate fix/<item>`. It verifies the merge with `./check.sh --full` and moves the
   main branch only if it passes. On failure, fix the branch and run it again.
9. Report the defect, the test that now defends it, and the merge commit.

## Guardrails

- Never merge by hand after `integrate` fails, and never weaken or skip a check to make it pass.
- Never edit an approved spec from here.
- Never push: that is the human's decision.
- A failure you cannot reproduce is reported as such, not closed with a guess.
