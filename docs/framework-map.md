# Framework map

The harness's own map: setting it up, adapting it and keeping it current.
`AGENTS.md` carries only what developing the project needs and links here.

## §0 — Framework bootstrap (once per clone)

If your CLI's adapter exists, skip this section.

| CLI | Adapter in the repository root |
|---|---|
| opencode | `opencode.json` |
| gemini-cli | `GEMINI.md`, `.gemini/commands/` |
| claude-code | `.claude/` (`AGENTS.md` is the entry; no `CLAUDE.md`) |
| cursor | `.cursor/rules/harness-sdd.mdc`, `.cursor/commands/harness-*.md` |
| codex, antigravity | `AGENTS.md` (native entry); codex also `.codex/hooks.json` when it records sub-agents, antigravity also `.agents/hooks.json` |

If it is missing and `brief` reports `init: FRESH`, go to §0.5: `/init` renders
it. Otherwise run `./.agents/bootstrap.sh <your-cli>` and tell the user to
restart the CLI. Without a prebuilt adapter, follow `.agents/BOOTSTRAP.md`.

## §0.5 — Project profiling (once per project)

If `./.agents/bootstrap.sh brief` reports `init: FRESH`, `init: PARTIAL` or `init: ADAPTING`, run
`/init` (body: `.agents/commands/init.md`). With `FRESH` it is one `init --apply` command; `PARTIAL` is finished
by hand, and with `ADAPTING` what is left is the text that `init --pending` lists. It is complete only when `./.agents/bootstrap.sh init --pending` and `./check.sh` exit 0.
Later additions go in `subagents[]`, or use `add-steering` and `add-hook`; details are in
`docs/framework-workflow.md` ("Template Installation Lifecycle").

## Adapting the harness

| Path | Read it when |
|---|---|
| `.agents/agentic.json`, `.agents/adapters/<cli>/` | Changing agents, skills, commands, or adapters |
| `steering/`, `hooks/` | Changing agent directives or lifecycle automation |
| `docs/framework-customization.md` | Adding a role, a CLI, or reshaping the manifest |
| `docs/quality-checks.md` | Adapting `check.sh` and its stages |
| `docs/check-plan.md` | If the project declares `check_plan`: light checks first, several at once |
| `docs/telemetry.md`, `docs/context-digest.md` | If the project declares `telemetry` or `context_digest`, or keeps its log of activity: opt-in flow telemetry and the format of the log; digests of progress logs |
| `docs/panel.md` | If `.agents/lib/panel.py` exists: the local page that shows your projects, and what you can do from it |
| `docs/orders.md` | If `.agents/lib/orders.py` exists: orders to an agent CLI without a screen |
| `docs/create.md` | If `.agents/lib/create.py` exists: a new project from a name and a few words, from the panel or a terminal |
| `docs/compatibility.md`, `docs/maintenance.md` | If `.agents/lib/update.py` exists: what your CLI enforces; versions and framework updates |

- `.agents/agentic.json` is the single source of truth. `./.agents/bootstrap.sh <cli>`
  renders it into each CLI's native files, which are generated and git-ignored;
  `./.agents/bootstrap.sh --check` detects drift. To add a CLI, see
  `docs/framework-customization.md`.
- Never edit generated adapters (`opencode.json`, `GEMINI.md`, `.claude/`,
  `.gemini/`, `.cursor/`, `.codex/hooks.json`). Edit `.agents/agentic.json` and re-render.
- `.agents/agentic.json#subagents[]` is the source of truth for active sub-agents;
  removing a canonical one prunes the files SMFF installed for it on the next render; yours stay. Copy
  `.agents/subagents/agent-template/` to create another role.
