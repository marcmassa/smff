# FEAT-028 — Phase 2: what is recorded

- R2 -> tests/bun/rs-briefs-phases.test.js: "r1 r2 a phase that passes is recorded once, and none passes without a check or without
  running them"; "r2 a phase that was built beside another one gets its pass too"
- R1 -> tests/bun/rs-integrate.test.js: a_merge_has_the_feature_of_its_branch_and_that_of_a_fix_has_none
- `{"v":1,"at":…,"event":"phase checked","feature":"F-1"|null,"agent":…,"worktree":…,"phase":2,"phases":3,"result":"pass"}`
  (`result`: `build`, `checks_failed`, `done`, `pass`; `failed_checks` only with `checks_failed`; `phase` from 1)
- `{"v":1,"at":…,"event":"merge finished","feature":"F-1"|null,"agent":…,"worktree":…,"commit":"<oid>","result":"merged"|"refused"}`
- `pass`: written by `next-phase` before the `build`/`done` of the same call; only for the log, never telemetry. Phases that get it:
  the one the checks are of, and the last one handed out if built too; none whose last build/checks_failed/pass is `pass`.
  A phase reopened or failed afterwards gets a second `pass`: take the last one.
- A phase that was built by hand beside others, and never handed out, has no `pass`: deduced by its marks.
- Feature of a merge: last part of the branch = `name` of one feature of `feature_list.json` of the project (rule of the gates);
  null for `fix/`, `hotfix/`, a commit id, or a list that cannot be read. `feat/<ID>-…` by identifier is not matched.
- Fixture tests/bun/rs-story.json has the two new `pass` lines.
- Phase 4: `.agents/panel/text-now.js` needs 'event.phase checked.pass'; until then the feed says "A phase is checked".
- Limits: kernel 149,949/150,000, briefs 134,473/140,000, factory 130,141/140,000.
