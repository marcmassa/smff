# Framework map

The harness's own map: setting it up, adapting it and keeping it current.
`AGENTS.md` carries only what developing the project needs and links here.

## §0 — In a new clone

Two things do not travel with Git: the program, once for each computer, and the files of the CLIs.

- **The program.** If a command says `No program was run`, run the order that it prints
  ([how to get it](framework-overview.md#the-program)). Until then the checks and the other commands exit 2, and editing goes on.
- **Your CLI's files.** If they are here, go on.

| CLI | Its files in the root |
|---|---|
| opencode | `opencode.json` |
| gemini-cli | `GEMINI.md`, `.gemini/commands/` |
| claude-code | `.claude/` (`AGENTS.md` is the entry; no `CLAUDE.md`) |
| cursor | `.cursor/rules/harness-sdd.mdc`, `.cursor/commands/harness-*.md` |
| codex, antigravity | `AGENTS.md` (native entry); codex also `.codex/hooks.json` when it records sub-agents, antigravity also `.agents/hooks.json` |

If they are missing and `brief` reports `init: FRESH`, go to §0.5: `/init` renders
them. Otherwise run `./.agents/bootstrap.sh <your-cli>` and tell the user to
restart the CLI. For a CLI that is not in the table, follow `.agents/BOOTSTRAP.md`.

## §0.5 — Shaping the project (once per project)

If `./.agents/bootstrap.sh brief` reports `init: FRESH`, `init: PARTIAL` or `init: ADAPTING`, run
`/init` (body: `.agents/commands/init.md`). It is complete only when `./.agents/bootstrap.sh init --pending` and
`./check.sh` exit 0. Later, add a role, a steering file or a hook in `.agents/agentic.json`
([how](framework-customization.md#add-a-role-a-steering-file-or-a-hook)).

## Adapting the harness

| Path | Read it when |
|---|---|
| `.agents/agentic.json`, `.agents/adapters/<cli>/` | Changing agents, skills, commands, or adapters |
| `steering/`, `hooks/` | Changing agent directives or lifecycle automation |
| `docs/framework-customization.md` | Adding a role, a CLI, or reshaping the manifest |
| `docs/quality-checks.md` | Declaring the checks of the project and their stages |

These come with a module, if the project has it:

| Path | What it has |
|---|---|
| `docs/factory.md` | Full verification and the merge queue |
| `docs/check-plan.md` | Light checks first, several at once |
| `docs/telemetry.md`, `docs/context-digest.md` | The log of activity and its format, reports, opt-in telemetry; digests of progress logs |
| `docs/maintenance.md`, `docs/compatibility.md` | Versions, updates and the way back; what each CLI enforces |
| `docs/panel.md` | The local page that shows your projects, and what you can do from it |
| `docs/orders.md`, `docs/create.md` | Orders to an agent CLI without a screen; a new project from a few words |
| `docs/changes.md` | What waits to enter the main line |

- `.agents/agentic.json` is the single source of truth. `./.agents/bootstrap.sh <cli>`
  renders it into each CLI's native files, which are generated and git-ignored: never edit them.
  `./.agents/bootstrap.sh --check` detects drift.
- `subagents[]` there has the active roles. A role of SMFF that is in no list loses its files on the next render; yours stay.

## The parts of SMFF

One program, `smff`, serves every command. Its source is in `rs/`, only in the checkout of SMFF, in one crate for each part:

| Crate | What it is for |
|---|---|
| `smff` | Who serves each command |
| `shell` | Help, `version`, the modules, and what stops a command before it begins |
| `base` | What all share: files without following links, Git, JSON, processes, text |
| `kernel` | What the parts of SMFF share: the inventory, the modules, the records, the events |
| `render` | What each CLI reads; `init`, `detect`, `clean`, `prune` |
| `update` | `export`, `update-*`, `inventory-adopt` |
| `gates` | `check.sh`, the size limit before a commit, the runner of hooks, `sync-skills`, the zones of the tests |
| `checks`, `pace` | The checks of the project, their turn and limits; the check plan and the Cargo selectors |
| `proofs`, `flow` | What closes a feature; the states, approvals and reviews |
| `factory` | `verify` and `integrate` |
| `briefs` | `brief`, `next-phase`, `spec-check`, `trace` and what an agent reads to begin |
| `insight`, `log` | Reports, digests, test results and telemetry; the activity log and `on-agent` |
| `changes` | What waits outside the main line |
| `orders`, `create` | Orders to an agent CLI; new projects |
| `panel`, `past`, `desk`, `look` | The page and its server (the page is in `.agents/panel/`); what git says of a project; what it asks of orders and creations; what a folder is |

A project has of all this `.agents/program/` (the launcher, and the digest of the source that it asks for), `.agents/bootstrap.sh`,
`check.sh`, `hooks/run-hooks.sh` and `.githooks/pre-commit`, which find the program and call it.
