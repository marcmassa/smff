# FEAT-029, phase 1: the proof

Three short talks with Claude Code 2.1.358 (Haiku, about 0.015 USD at list price), on 2026-12-31, each approved by the owner, in an empty
folder. What the CLI said, without private text, is in `tests/fixtures/talk/`: `from` is the CLI and `to` is SMFF.

## Seen

| What | Result |
|---|---|
| `PreToolUse` refuses, with a reason | nothing runs, and the agent reads the reason |
| The same with a rule that allows that command, given with `--settings` | refused all the same |
| `permissions.ask` with a rule that allows the same command | it asks |
| `permissions.ask` without any hook | it asks |
| A hook over its time, with `onFailure: "block"` | nothing runs |
| A command of a sub-agent | the same hook, with `agent_id` |
| A question with options | `can_use_tool` with `requires_user_interaction`; the answer goes in `updatedInput.answers`, by the text of each question |
| `can_use_tool` answered with `allow` and `updatedInput` | the command runs |
| `Write` inside the folder, allowed by the hook | it is written without asking |
| `interrupt` in the channel, with a command that runs | it ends in 0.03 s, no process is left, and the talk goes on |
| SIGINT, with a command that runs | the CLI ends in 0.5 s with 0, and no process is left |
| `--resume` | it remembers what was said |

## What changed in the design

With `--permission-prompt-tool stdio`, the CLI asks the `PermissionRequest` hook and the channel at once, and the first answer wins: a no of the channel
won over a yes of the hook. So only the channel answers.

## Not seen

- A rule that allows, or `disableAllHooks`, in the settings of the person: theirs were not touched. The rule was given with `--settings`. The rules of a
  project that is not trusted are ignored by the CLI.
- `--setting-sources user` loads the plugins of the person, and a hook of one ran at the start of the second talk.

## Codex

One talk with codex-cli 0.180.0, `codex app-server`, on the same day, approved too: six messages. What was said is in `codex.jsonl`. **It goes in.**

| What | Result |
|---|---|
| `approvalPolicy: untrusted`, `approvalsReviewer: user`, sandbox | the server answers with the same three, also after `thread/resume` |
| What `untrusted` lets through | nothing of what was tried: it asked for `touch`, `ls -a`, `git status`, `bun --version` and `grep` |
| A patch of a file | `item/fileChange/requestApproval`, without the difference: it is in `item/started`, before |
| `decline` | nothing runs. It has no place for a reason: it was sent with `turn/steer` at once, and the agent read it in the same turn |
| `turn/interrupt`, with a command that runs | it ends in 0.03 s, no process is left |
| `thread/resume` in a new process | it remembers what was said |

- The command comes wrapped: `/bin/zsh -lc '…'`. The page has to show what is inside too.
- The answer to `thread/start` says that the temporary folders can be written; it is each turn that takes them away, with `sandboxPolicy`.
- The configuration of the person starts their MCP servers: one failed for lack of a login, and stopped nothing.
- Not tried: a question with options (`item/tool/requestUserInput`, marked experimental) and a sub-agent.
