# Framework workflow and structure

## What is Harness Engineering?

**Harness Engineering** structures a repository so that AI agents can work on it autonomously, traceably, and verifiably — without requiring a human to re-explain context at the start of every session.

| Pillar | Meaning | Implementation |
|---|---|---|
| **1. The Repo IS the System** | All info an agent needs is in the repo, not in the dev's mind | `AGENTS.md`, `feature_list.json`, `specs/`, `progress/`, `docs/` |
| **2. Spec Driven Development** | For SDD features, no code is written until requirements are specified, designed, and approved by a human | `specs/<ID>-<name>/{requirements,design,tasks}.md` with R<n> ↔ test traceability |
| **3. Operational Memory on Disk** | Session state, decisions, and backlog live in files, not in the chat | `progress/{current,progress,backlog,decisions,handoff}.md` |
| **4. Executable Verification** | A script (`check.sh`) validates builds, tests, spec integrity, and harness rules | `check.sh` — the gateway for declaring a task as `done` |
| **5. Customizable Agent Behavior** | Steering files customize per-role directives; lifecycle hooks automate SDD transition points | `agentic.json#steering[]` and `#hooks[]`, managed via `bootstrap.sh add-steering` / `add-hook` |

---

## Complete SDD Workflow

Once the framework is installed, the day-to-day workflow follows the SDD state machine:

```
                      ┌──────────────────────────────────────────┐
                      │           feature_list.json              │
                      │  (SDD feature, sdd:true)                 │
                      └──────────────────────────────────────────┘
                                        │
                                        ▼
                               ┌─────────────────┐
                               │    pending       │
                               │  (no spec yet)   │
                               └────────┬─────────┘
                                        │ architect-qa
                                        │ creates specs/<ID>-<name>/{requirements,design,tasks}.md
                                        ▼
                               ┌─────────────────┐
                               │   spec_ready     │
                               │  (⏸ waiting)     │◄──────────────────┐
                               └────────┬─────────┘                   │
                                        │                             │
                               ┌────────▼────────┐                   │
                               │  HUMAN          │── No → fix ───────┘
                               │  APPROVAL       │
                               └────────┬─────────┘
                                        │ Yes
                                        ▼
                               ┌─────────────────┐
                               │  in_progress     │
                               │  (implementing)  │
                               └────────┬─────────┘
                                        │ implementer follows tasks.md
                                        │ check.sh passes
                                        │ reviewer validates R<n>↔test traceability
                                        │ default gates require review and merge in Git
                                        ▼
                               ┌─────────────────┐
                               │     done         │
                               │  (closed)        │
                               └─────────────────┘
```

---

## Template Installation Lifecycle

An agent installs SMFF by following [`.agents/INSTALL.md`](../.agents/INSTALL.md): from the questions for the
person to `./check.sh` in green, in an empty folder or in a repository with code. This section explains the step
of that page that shapes the sub-agents.

On a fresh manifest the short path is one command, which performs the three
stages below for the sub-agents, runs the gate and says how much text is left
to write. If the project has a `PROJECT.md`, agree on it first:

```bash
./.agents/bootstrap.sh init --apply --clis claude-code --implementer 'python=**/*.py'
```

`./.agents/bootstrap.sh init --plan` prints that command for the project at
hand (detected stack and CLIs) without writing anything.
`--implementer <language>=<glob>[,<glob>]` is repeatable and creates
`<language>-implementer`; without it there is one generic `implementer`.
`--add <scaffold>` activates an optional role, and `--dry-run` prints the
plan without writing. It refuses a manifest that already has sub-agents.
By default it installs two kinds of role: `architect-qa`, which routes work,
writes the spec and runs the closing review but never implements, and the
implementers. Add `harness`, `spec-author` or `reviewer` with `--add` only
when the team wants those duties split out; one role can cover several
duties (front-end developer and designer, architect and QA) as long as the
role that reviews is not the one that implements. The default roles ship with
a finished `SOUL.md`; tailoring them to the project is optional. The stages remain available by hand:

When you copy this framework into a project, the sub-agents ship as **scaffolds** — patterns to use as a starting point, never installed by default. The lifecycle has 3 stages:

```
                      ┌──────────────────────────────────────────────────┐
                      │   Copy the framework into your project           │
                      │   (preserves _template_subagents_examples[])     │
                      └────────────────────────┬─────────────────────────┘
                                               │
                                               ▼
   ┌─────────────────────────────────────────────────────────────────────┐
   │  STAGE 1 — SCAFFOLD                                                  │
   │  $ ./.agents/bootstrap.sh profile                                   │
   │                                                                     │
    │  Read the entries in _template_*_examples[] to see the                │
    │  patterns the framework provides.                                     │
    │  8 sub-agent scaffolds (2 defaults + 6 optional) +                    │
    │  2 steering + 3 hooks. Each carries _lifecycle: "scaffold".          │
   └────────────────────────────────────┬────────────────────────────────┘
                                        │
                                        ▼
   ┌─────────────────────────────────────────────────────────────────────┐
    │  STAGE 2 — IMPLEMENT                                                 │
    │  For each sub-agent / steering file / hook your project needs,       │
    │  copy a scaffold into the corresponding active array:                │
    │  subagents[], steering[], hooks[].                                   │
    │                                                                     │
    │  Quick try:    ./.agents/bootstrap.sh add-agent <name> --yes        │
    │                ./.agents/bootstrap.sh add-steering <name> --yes     │
    │                ./.agents/bootstrap.sh add-hook --event ... --script  │
    │  Customize:    copy + edit .agents/agentic.json by hand             │
   │                 (e.g. implementer -> python-implementer)            │
   │                                                                     │
   │  The renderer auto-scaffolds the SUBAGENT.md from                   │
   │  .agents/subagents/agent-template/ if it is missing.                │
   └────────────────────────────────────┬────────────────────────────────┘
                                        │
                                        ▼
   ┌─────────────────────────────────────────────────────────────────────┐
   │  STAGE 3 — REMOVE                                                    │
   │  $ ./.agents/bootstrap.sh remove-examples --yes                     │
   │                                                                     │
    │  Drops _template_subagents_examples[] and _template_lifecycle from   │
    │  .agents/agentic.json. Entries already promoted to subagents[],     │
    │  steering[], hooks[] stay. Re-renders the selected adapters.        │
    └────────────────────────────────────┬────────────────────────────────┘
                                        │
                                        ▼
    ┌─────────────────────────────────────────────────────────────────────┐
    │  FINAL — project-only manifest                                      │
    │                                                                     │
    │  subagents[] / steering[] / hooks[] = the project's definitions.    │
    │  Steering and hook examples stay in the manifest.                   │
   │  Only active entries are rendered.                                  │
   └─────────────────────────────────────────────────────────────────────┘
```

The intent is documented **inside the manifest itself** at `agentic.json#_template_lifecycle` — the lifecycle is part of the project's source of truth, not external documentation that can drift.

`bootstrap.sh init --validate` checks the shape of the manifest and catches the common agent mistakes observed during real-world testing:
- Scaffold metadata leaked into `subagents[]` (`_lifecycle`, `_intent`, `category`)
- Invalid role mode (must be `primary` or `subagent`)
- Scaffolds not dropped (`_template_subagents_examples[]` still present)
- `role_file` pointing to a non-existent file
- Required fields missing (`name`, `mode`, `description`, `role_file`, `permission`)

It does not see text still to write. The install is complete when `./.agents/bootstrap.sh init --pending` and
`./check.sh` both exit 0; do not declare `/init` done before.

---

## Structure of a Project

```
<your project>/
├── AGENTS.md                  # Navigation map for agents (read this first)
├── PROJECT.md                 # The agreed project brief
├── README.md                  # What the project is
├── DESIGN.md                  # High-level architecture (fill in for your project)
├── check.sh                   # Verification gateway (lint, test, spec integrity, ...)
├── feature_list.json          # Features and rules.maxConcurrent (default 1)
│
├── .agents/                   # Framework internals
│   ├── agentic.json           #   Canonical manifest (source of truth)
│   ├── INSTALL.md             #   How an agent installs SMFF in a project
│   ├── BOOTSTRAP.md           #   LLM fallback for unknown CLIs
│   ├── bootstrap.sh           #   Renderer dispatcher
│   ├── adapters/              #   CLI adapter templates (opencode, gemini-cli, claude-code, cursor, codex, ...)
│   ├── subagents/             #   Sub-agent role files
│   │   ├── agent-template/    #     Scaffold source for new sub-agents
│   │   ├── architect-qa/      #     Default: routing, spec, closing review
│   │   ├── implementer/       #     Default: code
│   │   ├── harness/           #     Optional: routing only
│   │   ├── spec-author/       #     Optional: spec only
│   │   └── reviewer/          #     Optional: review only
│   ├── skills/                #   Specialized skills (sync'd from the registry)
│   ├── commands/              #   Slash-command bodies (/spec, /implement, ...)
│   └── harness/               #   Operational docs (CONVENTION, ROUTING, ...)
│
├── steering/                  #   Steering files (per-role agent behavior directives)
├── hooks/                     #   Lifecycle hook scripts + run-hooks.sh runner
│
├── specs/                     # Spec Driven Development artifacts
│   ├── README.md              #   How to write a spec
│   └── templates/             #   EARS templates (requirements, design, tasks)
│
└── progress/                  # Operational memory on disk
    ├── current.md             #   Live session state
    ├── progress.md            #   Append-only history
    ├── backlog.md             #   Deferred items
    ├── decisions.md           #   Architecture Decision Records
    └── handoff.md             #   Hand-off notes between sessions
```

The canonical source of truth is `.agents/agentic.json`. Every CLI-specific config
(`opencode.json`, `GEMINI.md`, `.claude/`, etc.) is generated from it by
`./.agents/bootstrap.sh <cli>` and is **gitignored** — each developer regenerates
their own after cloning.

---

## Slash Commands Available

| Slash command | Purpose |
|---|---|
| `/init` | Set up the project (one-time scaffold lifecycle). The agent does it. |
| `/status` | Show project state (active feature, specs pending, last progress). |
| `/spec` | Create the spec for the first `pending` feature with `"sdd": true`. |
| `/approve` | Approve a `spec_ready` feature and flip it to `in_progress`. |
| `/implement` | Execute `tasks.md` for the feature in `in_progress`. |
| `/fix` | If `.agents/lib/verify.py` exists, fix a defect and verify its merge. |
| `/done` | Checks, independent review, merge into the main line, and `done` with those proofs by default. |
| `/check` | Shortcut to `./check.sh`. |

In Cursor their names begin with `harness-`. Codex and Antigravity have no such commands: ask the agent to follow `.agents/commands/<name>.md`.
The SDD commands call the shared gates in [the workflow contract](workflow-contract.md), including optional team-policy enforcement.

---

