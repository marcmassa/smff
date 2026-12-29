# codex adapter

Codex (OpenAI) adopts SMFF through files it already
reads natively. This adapter is deliberately thin: it renders one file, the hooks
that record sessions and sub-agents, and only in a project with the module `insight`.

## How it is rendered

`./.agents/bootstrap.sh codex` reads `.agents/agentic.json`, applies
`project_detect` rules, writes `.codex/hooks.json` (next section) and prints the
integration summary. No LLM is involved.

## Sessions and sub-agents (`.codex/hooks.json`)

Verified 2026-12-21 against learn.chatgpt.com/docs/hooks, and the schemas and the source of
the hooks in the Codex repository at 0.178.0, the installed version. The hooks `SessionStart`,
`SessionEnd`, `SubagentStart` and `SubagentStop`, and those of a turn, `UserPromptSubmit`, `Stop` and `Interrupt`, run
`./.agents/bootstrap.sh on-agent`, which adds one line to the local activity log: the event, the type of the sub-agent and a
short hash of each identifier. It keeps no text, neither what was asked nor what was answered,
answers nothing and exits 0, so it changes nothing of how the agents work.

- **You must trust it.** Codex runs the hooks of a project only when the project is trusted and
  you have reviewed them: open `/hooks` in Codex. It asks again when the file changes.
- A `.codex/hooks.json` that SMFF did not write is left as it is, with a warning that
  gives the events it lacks and the command to add by hand. Each of those events, inside `hooks`, gets this entry after
  the ones it has (`timeout` is 3 for `SessionEnd` and `Interrupt`); then trust the file again. In JSON, a quote of
  the command is written `\"`:

  ```json
  {"hooks": [{"type": "command", "command": "<the command of the warning>", "timeout": 5}]}
  ```

- A program that starts Codex in a copy without git, or in another clone, writes its own lines in the log of the project:
  if `.agents/lib/reports.py` exists, `docs/telemetry.md` has the format.
- Codex also reads hooks from `[hooks]` in `.codex/config.toml`; with both it loads both, and
  says so when it starts.
- The file is generated and git-ignored: `--check` finds its drift, `clean` removes it, and
  a render without `insight` takes it away. In a linked worktree Codex can use the one of the
  main checkout.
- `SessionEnd` and `Interrupt` have at most 3 seconds, and `SessionEnd` does not run for a session that was killed. A
  sub-agent that gets another message ends again without a new start.

## Native contract (verified 2026-10-22 against learn.chatgpt.com/codex docs)

| Harness element | Codex native mechanism | Action |
|---|---|---|
| Entry instructions | `AGENTS.md` (read automatically by Codex CLI) | **Never rendered, never overwritten, never deleted** — it is versioned source |
| Skills | `$REPO_ROOT/.agents/skills` — Codex scans `.agents/skills` from CWD to repo root (REPO scope) | Read natively; no copy, no symlink |
| Commands | Custom prompts are **deprecated** and live in `~/.codex/prompts` (user-level, "not shared through your repository"); the official recommendation is skills | **Not emitted** |
| Lifecycle hooks | `.codex/hooks.json` has no event equivalent to the SDD transition points | Bridge via `AGENTS.md` workflow steps + `hooks/run-hooks.sh` invocations already documented in the workflow bodies |
| Permissions | Codex has no project file-ACL concept | `permission.edit` from the manifest is documentation, not enforcement |
| Run end | `Stop` and `SubagentStop` | Rendered only to record the end of a turn or a sub-agent; they do not run `on-run-end`: `next-phase` refreshes context digests; run `./.agents/bootstrap.sh on-run-end` at the end of a run |

## Why no command is generated

`.codex/prompts/harness-*.md` was considered (R6) and rejected on evidence:
the custom-prompts mechanism is deprecated in favor of skills, and was never
project-level. Emitting deprecated user-level files would put framework
content outside the repository, breaking the "the repo IS the system"
principle. If Codex ships project-level prompts in the future, this adapter
gains those outputs.

## What a Codex user actually gets

1. Codex launches in the repo and reads `AGENTS.md` — the SDD contract,
   workflow commands, and role model are in context.
2. Skills in `.agents/skills/*/SKILL.md` appear in the `$` skill picker and
   match implicitly by description (cross-CLI SKILL.md standard).
3. Running a workflow means asking Codex to follow one of the commands
   documented in `AGENTS.md` — e.g. "run the /spec workflow" → Codex reads
   `.agents/commands/spec.md` and executes it, including the
   `hooks/run-hooks.sh` transition points.

## Caveats and limitations

- No slash-command parity with Claude Code/Cursor: Codex custom prompts are
  user-level and deprecated. Workflows are invoked by instruction, not by
  native slash commands.
- Skills discovery depends on launching Codex inside the repository
  (REPO scope) — launching from a parent directory requires CWD inside the
  repo.
