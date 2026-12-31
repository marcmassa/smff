# FEAT-029: what the independent review found, and its corrections

## After the independent review: the gate

| R | Test |
|---|---|
| R6 | "a program that a talk leaves for Git is not run by SMFF…" (`rs-talk-later.test.js`), `r6_what_runs_or_decides_by_another_name_is_asked` |
| R5 | "a check that changed is asked with its difference also after the talk rested…", `r5_it_reads_its_folder_and_no_more_without_asking` |
| R4, R7 | "what the CLI does after its turn ended is a turn…", "a question that is open when the turn ends still waits…" |
| R4 | "a command that failed and was not asked here ends the talk too" |
| R9 | "of those that rest, the fifty that ended last stay…" |

- **What Git would run:** the notes of the talks veto too (`order_guard`), and a talk that goes on is compared with its old note before it writes another.
- **By another name** (`rs/flow/src/named.rs`): it is asked for where the links of `.agents`, `.claude`, `specs`, `hooks`… and of the hooks of Git lead; for the folder and
  the files of the settings of Git, and each path that a setting names; and for the scripts of `hooks` in the manifest. By name also `hooks/*.sh`, `check.sh`, `.harness` and `.mcp.json`.
- **The checks of the beginning** are kept in `~/.cache/harness-verify/runs/c-<talk>`, out of the folder, from the start of every talk. One that goes on, or that gets `checks`
  later, is compared with them, and a check that changed is asked with its difference. Without that file every check asks. It goes with the talk.
- **After the end of a turn**, a line of work or a question of the CLI begins a turn, which can be stopped and says what changed.
- **Stays:** what a program that is named runs in its turn (`package.json`, a file that a hook reads), for it is not known; and a `Glob` with `*/` or `**/` and an end can give names of the folder of Git, not what is in them.

## With the real CLIs (2026-12-31)

Two talks in an invented project, with the owner's yes: Codex 0.180.0 (five messages) and Claude Code 2.1.358 (three).

- **Codex did not begin:** it refuses `features.config_tools` as `-c`. It is off by default, so it is no longer given, and a talk ends if Codex says that it is on.
- **`@file` in `AGENTS.md`:** Claude Code read those files with no question, also one outside the project. What SMFF adds to the first message has `@ ` now, and with it Claude Code knew nothing of them.
- **To go on:** Codex said that the whole history is no longer to be asked; `thread/resume` has `excludeTurns`.
- **Seen to work with Codex:** it asks before a command and before a change of `feature_list.json`; a no gets there with its reason; Stop while a
  command runs and while it asks, with no process left; the talk goes on with what was said. The rules and the login of the person did not change.
- **Not seen:** `codex resume` in a terminal, and the login steps of `docs/talk.md`.

## The review

By a fresh agent that built nothing of it, in a copy of its own, in five looks: `96554b27` (changes: 2 blockers, 4 important), `72eaba4f`
(changes: 4 important), `e9839c31` (approved), `2aaf6896` (approved, after the real talks) and `af5b4a45` (approved, with main joined). What is left, all minor:

- A question open at the end of a turn that is then answered, with no more said by the CLI, leaves the talk as working: Stop ends it.
- A command stopped by the person while it ran, that a hook of theirs had allowed, is shown as refused.
- Changes made between two turns are not said. Links more than five levels deep are not looked at.
- Hooks that a repository inside the project keeps outside itself (`core.hooksPath = ../../common/hooks`) are not named, so a change of them is
  not asked for that reason.
- A later Codex that turned `config_tools` on by default without saying so would pass.
- `rs/talk` has 1 byte left, and `rs/base` 12: a change there makes room first.
