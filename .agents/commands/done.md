# /done

Close the feature in `in_progress` with evidence: its checks passed, somebody who did not build it reviewed it, and the main line
received it. The transition to `done` asks for each proof, and a refusal names everything that is missing, each with its way out. The rule:
`docs/workflow-contract.md` ("Closing with evidence").

- `<main>` is the main line: `main_line` in `"proofs"` of `.agents/agentic.json` or, without it, the branch that exists of `main`, `master`,
  `trunk` and `develop`. `<branch>` is the branch of the feature, `feat/<name>`.
- When the feature has its own git worktree: run `./check.sh` and the `git` of the code there, and the commands of SMFF in the main
  folder, where the records are (`feature_list.json`, `progress/`, `specs/`). Commit each thing in its folder.

## Steps

Follow them in order. Do not run the transition before step 8.

1. Run `./.agents/bootstrap.sh brief` and take the feature it lists as `active`; when there are several, the one that the human names. Do not
   read `feature_list.json` in full. If its line `to finish:` says that its start was not noted, do steps 3 to 5 of
   `.agents/commands/approve.md` with it first.
   If `.agents/agentic.json#hooks[]` declares `on_review_start`, run `./.agents/bootstrap.sh workflow-run-hook --feature-id "<feature_id>" --event on_review_start`; a failed required hook blocks closure until `workflow-recover`.
2. Run `./.agents/bootstrap.sh trace --feature-id "<feature_id>" --write` (plus `--workdir <worktree>`), before merging: it
   writes the `R<n> ↔ test` table into `progress/impl_<feature>.md` from the names of the tests the
   feature's commits touched (`r<n>_…`, `test_r<n>_…`, titles starting `R<n>`). For each requirement it lists
   without a test, find the test that defends it (the phase notes name it) and write it in that row by hand;
   `trace` keeps hand-written rows. It refuses (exit 2) to replace a table with one that names far fewer tests: check
   `--base <the commit the feature started from>` before reaching for `--force`.
3. **The checks, before the review.** Look at `git status` and `git diff <main>...<branch>`: only files declared in
   `design.md` "Affected Files", in the folder of the spec that the brief prints, should be touched, with no debug `print()`s, TODO comments without context, hardcoded
   secrets or stray files. Commit everything on `<branch>`, the new files too, and run `./check.sh --quiet`. It must pass; on failure
   it prints only the failing sections: fix them, commit and run it again. If it says `this run does not count as a proof`, solve
   what it names and run it again.
4. **The review.** It is not the implementer's: run `./.agents/bootstrap.sh review-copy --feature-id "<feature_id>"` (plus
   `--from <worktree>`), give what `./.agents/bootstrap.sh review-brief --feature-id "<feature_id>" --workdir "<copy>"` prints
   to a sub-agent that did not build the feature, working in that copy, and keep its report. Add the lenses the change calls for with
   `--lens` (`review-brief --lenses` lists them and when each applies; a project adds its own in `.agents/reviews/`).
   Without sub-agents, ask the human for a new session, or for a person, that does it.
   If it asks for changes, record that: `./.agents/bootstrap.sh workflow-review --feature-id "<feature_id>" --decision changes_requested --reviewer "<who reviewed it>" --evidence-ref "<where their answer is>"`.
   Fix them, run the tests of what you changed, commit, and give the reviewer only `git diff <revision> <branch>`, with the
   `revision` that the command printed. Repeat until it approves.
   After each round run `./.agents/bootstrap.sh emit "review recorded" --feature-id "<feature_id>" --prop round=<n> --prop majors=<n> --prop minors=<n> --log result=<approve|changes>` (counts only, never the findings).
5. If code changed after step 3, run `./check.sh --quiet` again on `<branch>`. Then, with everything committed, record the approval once, of the last commit:
   `./.agents/bootstrap.sh workflow-review --feature-id "<feature_id>" --decision approved --reviewer "<who reviewed it>" --evidence-ref "<where their answer is>"`.
   Add `--revision <branch or commit>` when no branch has the name of the feature, and `--only-records` when the work changes no code.
   If it prints `left_out`, a merge left out what those files had of the work: give them to the reviewer, and record their answer again.
   If `.agents/agentic.json#hooks[]` declares `on_review_complete`, run `./.agents/bootstrap.sh workflow-run-hook --feature-id "<feature_id>" --event on_review_complete`.
6. Mark each task of the `Closure` phase `[x]` once it is done (the build loop leaves them to you, and the transition refuses unfinished
   tasks) and commit the records. A record never makes a review or a run old; a line of code does.
7. **The main line**, in the main folder, in one of these ways. Do not delete the branch yet.
   If `docs/changes.md` exists, run `./.agents/bootstrap.sh changes <branch>` first, and solve what it names as `IN THE WAY`.
   - If `.agents/lib/verify.py` exists: `./.agents/bootstrap.sh integrate <branch>`, which runs the full verification of the merge, and then
     `git switch <main>`.
   - Without that file: `git switch <main>`, and `git merge --no-ff <branch>`.
   - When `<main>` only takes pull requests: with the human's yes, `git push -u origin <branch>` and open the pull request, and
     stop here: the feature waits, stays `in_progress` and holds no place. The next one can start, from this same branch and not from
     `<main>`, where this one still looks `pending`. When the server has merged it, go on: `git switch <main>` and `git pull --ff-only`. If the
     next one has its branch already, commit what is there before that, and then `git switch <next branch>` and `git merge <main>`.

   If it does not merge cleanly: `git merge --abort` if a merge is open, `git switch <branch>`, `git merge <main>`, solve the conflict,
   commit, and go back to step 3: what is solved by hand needs its checks and its review.
8. On `<main>`, or on that next branch if there is one, run `./.agents/bootstrap.sh workflow-transition --feature-id "<feature_id>" --target done`. If it says
   `no whole run of the checks passed on <main>`, that line had moved: run the command it gives, come back to the branch where you were, and run the transition again. For
   anything else that it names, follow its way out. It updates `feature_list.json` and `progress/proofs/`, and runs the `on_feature_done` hooks.
9. `git check-ignore progress/proofs/<name>.json` must print nothing. If it prints that file, the rules of the project keep it out of Git, and
   `./check.sh` would fail in every other clone: with the human's yes, `git add -f progress/proofs/<name>.json`, once for each feature.
   Append a summary entry to `progress/progress.md` (format: `{date} | {type} | {title} | {files} | {next}`) and commit the records
   where you are. When `<main>` only takes pull requests and you are on it, do not commit: they go in the first commit of the next branch. Only now delete the branch:
   `git worktree remove <worktree>` if it has one, and `git branch -d <branch>` (`-D` when a server squashed or rebased it: the
   transition has checked that its work is in `<main>`).
10. If `.agents/lib/reports.py` exists, leave the person a closing report: write it in a temporary Markdown file, in their
    language, with a heading, what changes for them, what was not checked and what comes next; no secrets in it. Then run
    `./.agents/bootstrap.sh report <file.md> --feature "<feature_id>"` and delete the file. Add `--ask "<question>"` only for
    a decision that is theirs. It stays on this machine, and the panel shows it.
11. On failure: report the defects and leave the feature in `in_progress`.

## Under a team policy

If `.agents/agentic.json` declares `team_policy`, its rules replace steps 5 to 9: after the review, record the closure evidence, the observed
checks and the review of a human (`workflow-evidence`, `workflow-evidence-remove`, `workflow-run-checks`, `workflow-review`) and finish in the order
of `docs/workflow-contract.md` ("Commands under a team policy").

## Guardrails

- Only the human can waive the review. Do not ask for it, nor propose it to go faster. When they say it, record their own words, with step 5 and
  `--decision waived --reviewer "<human>" --reason "<why, in their words>" --evidence-ref "<where they said it>"`.
- Do not mark `done` if `./check.sh` or the transition fails, and do not edit `feature_list.json`, `progress/proofs/` or `"proofs"` by
  hand to get past the gate.
- Do not mark `done` if any R<n> is missing a test or reviewed manual evidence.
- Do not mark `done` if the diff touches files outside the declared scope.
- Never invent reviewer names or results, and never record as a review what the implementer says of its own work.
- Never push without the human's yes.
