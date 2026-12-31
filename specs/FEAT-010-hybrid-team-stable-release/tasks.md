# Tasks — Hybrid team stable release

> FEAT-010 · Sequential implementation after approval of this spec.
> All implementation boxes are intentionally unchecked. A milestone may be
> complete while the initiative remains incomplete. Existing hook maintenance
> is finished and is regression input, not an unchecked deliverable.

## Approval and execution

- [x] **T1** — Obtain explicit human approval of these three documents; record
  the approved revision and scope before setting FEAT-010 in_progress. Confirm
  FEAT-009 remains separate and that no other feature is in_progress. _(R7, R9)_
- [x] **T2** — Record the existing ./check.sh baseline, fixture versions, and
  implementation report at progress/impl_hybrid-team-stable-release.md. Maintain
  an R -> task -> test/evidence map throughout implementation. _(R4, R16)_

## M1 — Reliable base

- [x] **T3** — Add profile lifecycle regressions; fix undefined manifest/report
  interpolation without changing fresh template state. _(R1)_
- [x] **T4** — Repair the missing json import in detection tests; inject a
  detector failure and assert nonzero instead of silent absence. _(R2)_
- [x] **T5** — Implement required/optional check outcomes and exit propagation;
  replace invalid syntax checking and avoid imposing pytest on unittest-only
  projects. Test missing tools and failing child commands. _(R3, R4)_
- [x] **T6** — Exercise export/init/render/check/clean in disposable Git repos,
  including modified user files and deterministic repeated output. _(R5)_
- [x] **T7** — Add Ubuntu/macOS x Python 3.10/3.13 CI, token-hook regression,
  and a changed-file size gate reusing the hook policy; test invalid diff bases,
  staged/revision attributes, deletion, rename, and unusual filenames. _(R6, R29)_
- [x] **T8** — Run M1 tests and ./check.sh; record real CI results when available.
  Correct README claims that are not yet enforced. _(R1–R6, R28–R29)_

**M1 exit:** lifecycle fixtures pass; required failures block; CI matrix defined
and real execution evidence distinguished from local success.

> What T9 to T11, T13, T14 and T16 to T19 built for `team`, T22 for
> `capabilities` and T25 for `pilot-validate` and `release-readiness` was
> retired by FEAT-025.

## M2 — Human/AI operating contract

- [x] **T9** — Define roles, human authority, review modes, publication boundary,
  lightweight/full classification, exception handling, and source trust labels.
  _(R7–R10, R22)_
- [x] **T10** — Add policy validation and six scenario fixtures; obtain human
  review of their decisions and document the review reference. _(R7–R10, R22)_
- [x] **T11** — Update canonical commands/instructions to use the policy and
  retain human gates; rerender adapters, then run ./check.sh. _(R7–R10, R22, R28)_

**M2 exit (retired):** human reviewer accepts the authority/scenario matrix; automatic
validation rejects absent policy fields and unreviewed exceptions.

## M3 — Verifiable SDD

- [x] **T12** — Implement versioned work/evidence records, deterministic spec
  digest, shared state transition validation, atomic writes, and explicit
  failed-hook recovery. _(R11–R14, R17, R23)_
- [x] **T13** — Implement declared local review and trusted repository review
  modes; verify actual provider documentation and privilege boundaries before
  enabling CI. Add tests for forged metadata, stale revision, changed specs,
  task-only updates, missing reviewer, and unavailable required provider access.
  _(R12–R15)_
- [x] **T14** — Validate requirement identifiers, automated/manual evidence,
  test references, candidate revision, mandatory results, independent review,
  and unfinished tasks at closure. _(R16–R17)_
- [x] **T15** — Integrate validators into canonical approve/implement/done and
  check.sh; run positive and negative state-machine scenarios and ./check.sh.
  _(R9, R11–R17)_

**M3 exit:** stale approval and incomplete evidence prevent completion;
self-declared identity never satisfies required repository authentication
(retired).

## M4 — Shared work and recovery

- [x] **T16** — Add per-feature ownership, branch/worktree, dependency and
  revision records; keep default concurrency 1 with explicit opt-in overrides.
  _(R18–R19, R23)_
- [x] **T17** — Implement local claim conflicts, merge-time conflict detection,
  dependency-cycle checks, and authorized reassignment preserving history.
  Explicitly document cross-clone locking limits. _(R19, R21)_
- [x] **T18** — Add immutable handoffs and old-session migration; exercise two
  independent worktrees and a third participant resuming from recorded state.
  _(R18, R20–R21)_
- [x] **T19** — Validate an external-data instruction scenario, conflicting
  claims, stale handoff revision, abandoned work, and ./check.sh. _(R18–R22)_

**M4 exit (retired):** independent work records do not overwrite one another; conflicts
and reassignment are visible and recoverable.

## M5 — Distribution and maintenance

- [x] **T20** — Define framework/format versions, compatibility ranges, inventory
  adoption for legacy consumers, and unknown-version rejection. _(R23, R26)_
- [x] **T21** — Implement non-mutating update plans and safe apply/restore with
  three-way comparisons, backups, journal, digest rechecks, and narrow ownership.
  Test traversal, symlinks, interruption, changed files, and foreign configuration.
  _(R24–R26)_
- [x] **T22** — Publish the adapter capability matrix with evidence links;
  document native plugin packaging as optional pending FEAT-009 approval.
  _(R26–R27)_
- [x] **T23** — Split touched oversized authored files; shorten AGENTS.md to
  navigation; document contribution, hook install, team policy, migration,
  update/rollback, and release ownership. Validate links and claims. _(R28–R29)_
- [x] **T24** — Exercise legacy upgrade, clean install, rollback, removal, all
  five adapter entry points, and ./check.sh. Record supported versus skipped
  native-tool checks without claiming skips are validation. _(R23–R29)_

**M5 exit:** a release candidate installs and updates without overwriting user
files; documentation states actual capabilities and compatibility.

## M6 — Real pilot and stable evidence

- [x] **T25** — Prepare pilot/report and readiness formats, test missing/invalid
  reports, and identify consenting human pilot owners. Synthetic test fixtures
  must be labeled and cannot count as a real pilot. _(R30–R31)_
- [ ] **T26** — Execute the small-team pilot: baseline metrics, installation,
  approved change, technical review, handoff, update, and recovery; obtain a
  human-reviewed report. The sitting is `releases/1.0.0/last-sitting.md`; the
  version number is 1.0.0 before it, for the report has to say 1.0.0; the
  handoff is a commit of `progress/current.md` and a new session that goes on
  from it. _(R30)_
- [ ] **T27** — Record, in totals only, what two agent CLIs directed by one person
  did in the repository of SMFF; compare it with T26, record unresolved defects
  and dispositions, and list the contexts not tried. It is not a team pilot.
  What is left: compare it with T26, list the open defects, and take out two
  sentences on a "readiness command". _(R30)_
- [ ] **T28** — Resolve release blockers, rerun affected checks and the suites on
  macOS and Linux for that commit, review the compatibility matrix, and write in
  `releases/1.0.0/` who checked each line of the list, the commit, the day and
  what they saw. Missing
  real evidence leaves this task unchecked and the release not-ready. _(R31)_
- [ ] **T29** — Present the exact commit, `releases/1.0.0/notes.md` and the limits
  for maintainer release review; leave public tag/package/marketplace publication
  pending explicit authorization. _(R31–R32)_

**M6 exit:** the real small-team pilot reviewed, the contexts not tried listed,
mandatory CI green, no unresolved blocker, readiness accepted. Publication is a
separate authorized operation.

## Closure

- [ ] **T30** — Review the 24 R identifiers that stay or change against actual
  test/manual evidence; distinguish local checks from hosted CI and real pilot
  records. The reviewer built none of it. _(R1–R32)_
- [ ] **T31** — Run `./.agents/bootstrap.sh verify <commit>`;
  `verify --status <commit>` exits 0 (3 is a pass by zones, and does not serve). Run
  `.githooks/pre-commit --base <commit of before> --candidate <commit>`.
  Record both. _(R3–R6, R17, R29, R31)_
- [ ] **T32** — Only after all required evidence and human reviews exist, mark
  FEAT-010 done; append the completed session summary to progress/history.md
  and restore progress/current.md to its template, as `AGENTS.md` §5 says. The
  review is recorded with `workflow-review --revision main`, for the work is in
  main and the branch with the name of this feature is old. _(R17, R28, R30–R32)_

## Requirement -> primary tasks

| Requirement | Tasks | Requirement | Tasks |
|---|---|---|---|
| R1 | retired | R17 | T12, T14, T15 |
| R2 | T4, T8 | R18 | retired |
| R3 | T5, T8 | R19 | retired |
| R4 | T2, T5, T8 | R20 | retired |
| R5 | T6, T8 | R21 | retired |
| R6 | T7, T8 | R22 | T9, T10, T11, T19 |
| R7 | retired | R23 | T12, T16, T20, T24 |
| R8 | retired | R24 | T21, T24 |
| R9 | T1, T9, T10, T11, T15 | R25 | T21, T24 |
| R10 | T9, T10, T11 | R26 | T20, T21, T22, T24 |
| R11 | T12, T15 | R27 | T22, T24 |
| R12 | T12, T13, T15 | R28 | T8, T11, T23, T24 |
| R13 | T12, T13, T15 | R29 | T7, T8, T23, T24 |
| R14 | T12, T13, T15 | R30 | T25, T26, T27 |
| R15 | retired | R31 | T25, T28, T29 |
| R16 | T2, T14, T15 | R32 | T29 |
