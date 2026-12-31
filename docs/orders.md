# Orders: an agent CLI that works without a screen

You send a text, with a permission and a limit of time, and it works in one folder. It needs Claude Code or
Codex with your account, no panel. To see it work and answer what it asks, begin a [talk](talk.md) in the panel: an order asks nothing.

**An order spends the quota of your account.** Only you or its time stop it.

## Send, stop and continue

The text is standard input; in a terminal, end it with Ctrl-D.

```sh
./.agents/bootstrap.sh order --cli=claude --may=read < question.md
./.agents/bootstrap.sh order --cli=codex --may=write --minutes=20 --folder=../shop-side < work.md
./.agents/bootstrap.sh order --resume=<id> --may=write < answer.md    # the same session and folder
./.agents/bootstrap.sh order --stop=<id>
```

- `--folder`: the main copy or a worktree; by default, this project. One order at a time in each; one that writes is alone also in
  the worktrees inside.
- `--minutes`: 60 by default, 1,440 at most. `--resume` keeps it. To continue one that wrote, say `--may=write` again: it is refused without.
- `--feature=<ID>` notes its feature. `--json` prints its record at start and end.
- `--until-closed=<fd>`: a pipe that ends the order when it closes.

It exits 0 when the CLI ended well, 1 if not, 2 if nothing began. A text that begins with `/` or `!`, which a CLI can take as a
command, is refused; `@file` and `$skill` are not.

## What each permission allows

| | `read` | `write` |
|---|---|---|
| Claude Code | Its tools to read and search, in plan mode. No MCP server, nor the project's settings | To change files of its folder. SMFF allows it no command; it lets through by itself some that read or change files there. No MCP server |
| Codex | Its commands run in a sandbox that cannot write. It never asks to leave it | The same, but the sandbox writes in its folder and temporary ones such as `/tmp`; not in the Git folder |

No option that skips a CLI's permissions, its sandbox or its trust of hooks is used. A CLI whose help lacks a needed one is
refused. Tried with Claude Code 2.1.355 and Codex 0.179.0: neither wrote with `read`, also continued from `write`;
with `write`, only in its folder.

**A permission is about what the agent does, not what the project makes its CLI run.** By their documentation:

- **Claude Code with `read`, or for a new feature**, loads nothing of the project by itself: no settings, hooks, `env`, helpers, skills or `CLAUDE.md`. So
  **it does not know the project's instructions**: a new feature says to read them; else, begin with "Read AGENTS.md first".
- **Claude Code with any other `write`** loads them without asking if you trust the folder: the project's hooks, the `env` of its settings,
  helpers such as `apiKeyHelper`, and the hooks and allowed tools of its skills run as you, with your variables. **The agent can change what those hooks run**,
  as SMFF's `on-edit` after each edit: any command, unasked.
- **Codex** ignores the rules that let a command run out of the sandbox, yours and the project's, and nobody is asked: what
  the sandbox stops, fails. If you trusted the project, its settings, hooks and MCP servers are used, the last two perhaps out of the sandbox.
- Your own settings and hooks count always; your MCP servers, only in Codex.

So send orders only in projects whose files you would run. No program of the project in `PATH` is used: install the CLI out of it.

## A new feature: `--new-feature`, with `--may=write`

Your text goes after fixed instructions and what `brief` says: add the feature, write its spec, leave it `pending`.
When the CLI ends well, `order` checks the spec with the SMFF of before and moves it to `spec_ready`, or `spec` says
why not; `--resume` corrects it. No `on_spec_created` hook runs.

Inside an order nobody approves a spec or waives a review, but **that is no wall**: what changes files can write both. So any order that writes says
at its end which features got one, or a later state, while it ran, there or in a worktree inside: by you too (`moved`; a terminal names 50), or
that it is not known. The panel starts none until you approve it, there or in a terminal while no order writes.

After a power cut, `--stop=<id>` before you pull, or the approvals that come are asked for again.

## How it ends

The CLI and all it started end within 15 seconds, at most 40, when you stop it or press Ctrl-C, its time is over, or what started it closes.
So does what it left running, but for a full verification in the queue. Changed files stay. `--stop` works also while an update is not
finished.

Not covered:

- A process that left its parent, group and session, and whose environment is hidden; and one with the exact words of the verification.
- If both watchers of an order are killed, its CLI goes on without a limit until `--stop=<id>`; if both are suspended, until they
  wake. `--stop` names, and leaves, a process that nothing shows to be of the order: if it is, `kill <number>`. Until then nothing begins there.
- A Git filter or hook from before, if an order edits its script: it runs at the end, as any file you would run.
- A repository inside the order's folder: do not add it to the panel.

## What is kept

In `smff/orders/<id>/` of the Git folder, private to you, for the newest 50 that ended: `order.json`, the text, the last answer (a report too, with
`insight`), the folder's state at its start and, if it ended badly, the end of what it printed. The text is in no argument or log.

| `result` | Meaning |
|---|---|
| `running` | It works, or was cut if process `pid`, begun at `since`, is gone |
| `pass`, `fail` | The CLI ended well, or not |
| `stopped`, `limit` | You stopped it, or what started it closed; its time was over |
| `cut` | The process that followed it was killed |

`why` is `left` when something may still run. `files` changed since it began, also by you; `null`: not known. Of what
Git ignores, only `feature_list.json`, `specs/` and `progress/` are looked at. If a Git setting names a new program,
`order` and the panel do not ask it, and say so.
