# Implementation log — agent-led-install (FEAT-012), independent review (T18)

An agent that had not built it reviewed 0f5d309, with a security lens on phases 4 and 5: 34 suites passed, 12 of 14 mutations
were caught, no blocker, three major findings and seven minor ones. All ten are corrected; each has a test unless it says "page".

| Finding | Correction | Test |
|---|---|---|
| M1 A render refused generated files that Git brought from another machine | our header makes a file generated, also with a record; if the render would change it, it goes first to `.harness/cleaned/` and the render says so | `test_r9_a_generated_file_that_another_machine_…` |
| M2 After `clean` on a branch, the drift of another was not found | an emptied place is skipped only when the CLI is not a target and nothing generated is there | `test_r9_r11_after_clean_on_a_branch_…` |
| M3 `steering/`: a link to nowhere failed the check, and installed projects got a new warning | only regular files are read, and the warning is for new projects | `test_r11_a_strange_or_unregistered_file_…` |
| m1 The page promised a way back that did not exist | section "The person says no", run by the test on a real repository | `test_r1_the_way_back_of_the_page_…` |
| m2 `init --apply` hid what was moved or left | it prints those lines and the warnings | `test_r9_init_apply_says_…` |
| m3 The ignore rules can hide new files of the team | page | — |
| m4 `add-agent` saved the manifest and then refused | it asks first | `test_r9_add_agent_changes_nothing_…` |
| m5 The record could name any file of the project | each path must be in a place of its CLI | `test_r9_a_record_that_is_broken_…` |
| m6 `/spec` is `/harness-spec` in Cursor and Codex | page | — |
| m7 The record outlived a removal | `update-remove` deletes it | `test_m5_e2e.py` |

A suspicion was true and is corrected: a line with thousands of spaces after a marker took seconds (`test_r6_a_long_line_…`).

## Second round, on 50b426e

The ten were closed, and the corrections had brought two major findings and four minor ones. Corrected, each with its test:
- `clean` did not know the generated files that Git brought back, as the render already did: it uses the same rule now.
- The way back told to delete `.agents/`, which can be of the team, and committed files moved with `mv`: it now uses
  `update-remove`, which takes out only unchanged files of SMFF, and moves those files back before the commit. The test runs the
  page on a repository with its own `.agents/`, ignored files and a hook that refuses the commit.
- A file that `clean` left to the team is theirs while it is there, whatever they write in it later.
- `init --apply` says nothing new in an installed project; a commit that fails stops the way back; `add-agent --all-matched`
  asks for all the roles before it saves any.

Changed and not asked: `add-agent` with a name that does not exist exits 1, where it said ERROR and exited 0.

## Third round, on e24746a: approved

No blocker or major. Corrected: a test that Git's own maintenance made fail at random, the way back from a commit without a
branch, and the words about what is left. Left as they are: a path that `clean` left to the team stays theirs if Git puts the
generated file back (the render says so, and moving it away is the way out); `render.py --add-agent a,b`, called directly, saves
`a` when `b` does not exist.

## Deviations, for the owner
- `export` refuses more than R8 asks: links, names that differ in case, repositories inside the project and missing permissions.
- `clean`, without a record, moves to `.harness/cleaned/` a generated file that may hold an edit, where the design deletes it by
  its header; a render does the same since this review. Nothing is lost, and the folder is not versioned.
- The check of drift passes over the place of a CLI that holds only files of the team.

## Known and left
- After `SIGKILL` in the middle of the copy, "Already installed" can send the agent to `brief` in a half install.
- On a disk that ignores case, a file `gemini.md` is listed as `GEMINI.md`.
- Not examined: a disk that really fills up, Linux, and any real agent CLI.
