# Implementation log — panel (FEAT-013), phases 5 and 6

The later phases are in `progress/impl_panel.md`.

## Phase 5 — Reading the projects

### R<n> → test (`tests/test_panel_read.py`, `…_history.py`, `…_safe.py`, `…_framework.py`; in `test_telemetry.sh`)
- R4 → `NothingChangesTests`: folder, `.git` and cache unchanged by `read`, `look`, `stamp`; 13 traps (hooks, fsmonitor,
  textconv, gpg…) never run; split index; no lazy fetch. `HostileTests`: lists broken, of other shapes or too large, links
  out, pipes, huge lines, odd names, a git that hangs, a folder gone; log locked and never made; framework not trusted
- R5 → `VersionTests`, `WorktreeTests`, `HistoryTests` (merges, open branch, approvals, main or master, shallow clone),
  `test_r5_the_verifications_and_the_queues`, `test_r5_a_log_larger_than_its_limit…`. R11 → `LogTests.test_r11_*`
- R7 → `StateTests`, `ReleaseTests`: equal after an export that rewrites a file, behind, changed, both, not known, no record,
  the origin, one export per commit, a module left out
- R15 → `ChangeTests` (stamp; history again only when a branch moves), `LogTests` and `VerificationTests` `test_r15_*`

### Deviations
- Five files, not two: `panel_git.py` (git, read only), `panel_files.py` (files with limits, the log), `panel_features.py`
  (lists, specs), each under 20,000 bytes. A third function, `look(raw)`, for each poll.
- The module `panel` is in the catalogue with its five files, no command and no setting: in the core they are 6,723 lines.
  `NAMES` and the valid modules in `test_modules.py` and `test_modules_install.py` gain it.
- `git_state.repository` and `verification_place` take the git folder when it is known (0 lines more; core 5,729).

### Decisions
- Times are whole seconds since 1970 or None. Project text loses controls, bidi and zero-width marks; names are one line.
- A feature is of the worktree whose branch names it (last part: name, id or both; or has the id); a merged branch with a
  committed list older than the main line's yields. Keys are unique; `elsewhere` lists the other statuses.
- Not known, never guessed: uncommitted files under a split index (`git status` touches it); the history of a project in
  another repository (`nested`); when a branch began, in a shallow clone (`cut`). Links are followed only inside it.
- Limits: list 8 MB and 5,000 entries; text 1 MB, lines cut at 600; last 4 MB of a log; git 20 s and 64 MB; 20,000 commits;
  5,000 uncommitted names. A log busy 2 s or a git that hangs sets `retry`. Approval: oldest commit that adds its digest.
- A verification is alive while its pid has the same start (±2 s); None when the system cannot say; the last 5 are checked.
- `origin(checkout)`: a repository with a main line, every module and no record. Behind: add, replace, remove; changed: a
  conflict; unknown: a conflict without a digest. `state` is behind, else not known, else current.

### Measures (300 features, 2,101 commits, 5 worktrees, logs of 9,711 and 3,221 lines, machine load 6–7)
- `stamp` 38 ms; `read` first 534 ms, no branch moved 138, a log line more 140; `look` 87 (5 `git status`). JSON 4.6 MB,
  3.6 of it logs. Framework: first export 627 ms, then 7; 8 projects 251 ms, then 5.

### For the next phases
- Phase 8: `stamp` each poll; `read` when it changes or `retry`, else `look(raw)`; never change `raw` (parts are cached).
  `Origin.release()` once a round, then `state(root)` per project, from one thread. `tests/test_panel.sh` is not made.
- Phase 6: `phases` by position, `closing` counted apart; an event has every field of its kind, None when absent; `first` is
  None without a main line or with `cut`. A project's modules (R18) are not read yet; README still says "four modules".

## Phase 6 — Where each thing is

### R<n> → test (`tests/test_panel_model.py`, `test_panel_swarm.py`, `test_agent_turns.py`; in `test_telemetry.sh`)
- R6 → `test_r6_*`: the first view, what waits, an approved spec that has not begun does not wait
- R8 → `test_r8_each_row_of_the_table_of_stages`, `…each_source_and_their_order…`, `…an_amendment_after_closing…`,
  `…the_log_takes_a_feature_back…`, `…a_verification_places_its_feature…`, `…work_without_a_spec…`, `…the_path_ends_where…`
- R9 → `test_r9_a_gap_stays_not_recorded…`, `…without_a_time_places_nothing`, `…begin_after_its_merge…`, `…two_hand_outs…`
- R14 → `AgentTests.test_r14_*`. R15 → `test_r15_an_interrupted_verification…`. R24 → `test_r24_the_project_says_how_many…`
- R25 → `TurnTests`, and `test_agent_turns.py`: what is written, the hooks of both CLIs, the CLIs not recorded and why

### Deviations
- Two more files in the module `panel`: `panel_swarm.py` (the swarm) and `panel_hooks.py` (the CLIs not recorded).
- `present`, `where`, `timeline` and `overview` beside the functions of the design: the views need them worked out.
- `read` gives also `clis`, and `blocked_from` in each feature. A project from before the log has the reason `version`.
- Tests of phase 3 changed where they counted four hooks. The warning of Codex names only the events that are missing.

### Decisions
- `to` is the start of the next stage; a stage without its end is `deduced` after its start. A date of an approval's reference
  is a day in UTC. What contradicts the merge (an approval or a beginning after it) is not used.
- A feature at work is not in `main` because a merge names it. Amendment: every feature it names was closed and merged before.
- A failed verification waits while it is the last of a branch that is not merged. `spec_ready` with an approval does not wait.
- Two hand-outs in 5 minutes join nobody, and are both spent. An end that arrives late replaces a deduced one.
- A session is one entry from each start to its end; `working` is None when its CLI had given no turn before it began.

### Tried
- 78,656 random projects: nothing raised, no path goes back in time, each ends in the present stage, `raw` is unchanged.
- Seven real projects, only read: 0 to 10 ms each for the whole model.

### For the next phases
- Phase 8: `/agents?day=` is `swarm(raw, day)`; `/data` needs `overview`, `waiting`, `moments`, `timeline` and `clis`, not the raw logs.
- Phase 11: a sub-agent can have a session that has no entry (its start and turns were not recorded): draw its centre all the same.
- An older framework that has `on-agent` without turns says `missing`; no release did that. `.claude/settings.json` of a team is
  told apart from ours only with the record of FEAT-012 (`.harness/generated.json`).
