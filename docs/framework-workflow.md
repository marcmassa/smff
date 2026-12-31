# Framework workflow and structure

## What is Harness Engineering?

**Harness Engineering** structures a repository so that AI agents can work on it autonomously, traceably, and verifiably — without requiring a human to re-explain context at the start of every session.

| Pillar | Meaning | Implementation |
|---|---|---|
| **1. The Repo IS the System** | All info an agent needs is in the repo, not in the dev's mind | `AGENTS.md`, `feature_list.json`, `specs/`, `progress/`, `docs/` |
| **2. Spec Driven Development** | For SDD features, no code is written until requirements are specified, designed, and approved by a human | `specs/<ID>-<name>/{requirements,design,tasks}.md` with R<n> ↔ test traceability |
| **3. Operational Memory on Disk** | Session state, decisions, and backlog live in files, not in the chat | `progress/{current,progress,backlog,decisions,handoff}.md` |
| **4. Executable Verification** | A script (`check.sh`) validates builds, tests, spec integrity, and harness rules | `check.sh` — the gateway for declaring a task as `done` |
| **5. Customizable Agent Behavior** | Steering files customize per-role directives; lifecycle hooks automate SDD transition points | `steering[]` and `hooks[]` of `agentic.json` |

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

What `export` writes has only examples of roles, in `_template_subagents_examples[]` of the manifest: two that every project gets and six
that are optional. One command chooses them, once `PROJECT.md` is agreed:

```bash
./.agents/bootstrap.sh init --plan      # proposes the command for this project, and writes nothing
./.agents/bootstrap.sh init --apply --clis claude-code --implementer 'python=**/*.py'
```

- `--implementer <language>=<glob>[,<glob>]` is repeatable and creates `<language>-implementer`; without it there is one `implementer`.
- `--add <role>` adds an optional one, and `--dry-run` shows the plan.
- By default there are two kinds of role: `architect-qa`, which routes work, writes the spec and runs the closing review but never
  implements, and the implementers. Add `harness`, `spec-author` or `reviewer` only when the team wants those duties apart. One role can
  have several duties, as long as the one that reviews is not the one that implements.
- It looks at everything first. If something is not right it writes nothing, and it can be repeated.
- It takes the examples out of the manifest, with the roles that nobody uses, and renders the files of the CLIs. No other command is needed.

It ends with how many places are left to write. The install is complete when `./.agents/bootstrap.sh init --pending` and
`./check.sh` both exit 0; do not declare `/init` done before.

For roles that the command cannot express, write `subagents[]` by hand and take out the keys `_template_*`.
`./.agents/bootstrap.sh init --validate` then says what is wrong in the shape of the manifest: a field that is missing, a mode that is not
`primary` or `subagent`, a role without its file, or something left of the examples. It does not see text still to write.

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
│   ├── bootstrap.sh           #   Finds the program and calls it
│   ├── program/               #   The launcher, and which program this project asks for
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
    └── handoff.md             #   Points to current.md, which is the handoff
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
| `/fix` | With the module `factory`, fix a defect and verify its merge. |
| `/done` | Checks, independent review, merge into the main line, and `done` with those proofs by default. |
| `/check` | Shortcut to `./check.sh`. |

In Cursor their names begin with `harness-`. Codex and Antigravity have no such commands: ask the agent to follow `.agents/commands/<name>.md`.
The SDD commands call the shared gates in [the workflow contract](workflow-contract.md).

---

