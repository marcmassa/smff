# System Design & Architecture

> **This file is a template.** Every section below is a guideline for
> what to document when you adopt SMFF in your project.
> The content you see here describes the framework itself as an example.
> When you start a new project, replace this content with your project's
> actual architecture. Do not leave this file as a copy of the template.
>
> This document serves as the primary "macro" source of truth for all
> developers and AI agents. Agents read it before proposing feature designs.

---

## 1. System Overview

**What to write here:** 2-4 sentences describing what the system does, the
problem it solves, and who uses it. Enough for an agent or new developer to
understand the domain without reading the code.

**SMFF (this template) example:**

SMFF (Small Modular Factory Framework) is a CLI-agnostic framework for running AI agent workflows on
software projects. It solves the context and consistency problem: agents
working without a structured environment hallucinate, lose context between
sessions, and produce inconsistent results. The framework wraps any project
with a canonical manifest (`agentic.json`), a Specification-Driven Development
workflow, and a set of steering, hooks, and sub-agent definitions that give
any AI agent a stable operating context from the first session.

Target users: engineering teams adopting agentic AI workflows who want
repeatability and traceability without modifying the underlying model.

---

## 2. Architectural Principles

**What to write here:** 3-6 principles that constrain every architectural
decision in this project. These are the non-negotiable properties of the system.

**SMFF example:**

- **CLI-agnostic**: the canonical manifest (`agentic.json`) is the single
  source of truth. CLI-specific files (`opencode.json`, `GEMINI.md`, `.claude/`)
  are generated artifacts — never edited by hand.
- **Determinism**: the same manifest, templates, role files and project inputs produce
  the same adapter output. The parity tests in `tests/` check this.
- **Traceability**: SDD features go through `spec → approve → implement → done`.
  Lightweight work (`sdd: false`) skips the spec and its approval.
- **Steering System**: agent behavior is directed via steering files in `steering/`
  (global and per-role), declared in `agentic.json#steering[]`. See `docs/framework-map.md §0.5`.
- **Hooks System**: SDD lifecycle transitions trigger hook scripts in `hooks/`
  via `hooks/run-hooks.sh`. See `docs/sdd.md §7`.
- **Backward compatibility**: schema changes to `agentic.json` must be optional
  with safe defaults. Existing projects must not break on framework updates.

---

## 3. High-Level Architecture

**What to write here:** the primary architectural pattern and a component
diagram showing how the main pieces relate. Keep it at the conceptual level —
boxes and arrows, not code.

**SMFF example:**

### Pattern

Multi-adapter renderer with a CLI-agnostic canonical manifest. The manifest
drives all adapters; adapters are generated, never primary.

The Rust workspace stays in the SMFF checkout. The `smff` crate dispatches commands and `base`
holds shared code. An explicit offline build copies the source and records its digest, target
and executable digest in a private store. Every project has the launcher and the
source digest that it asks for, both of the core; `on-agent` is the only command that uses them. The launcher
checks the receipt and hashes the executable on each run. It never builds or downloads code. See [commands in Rust](docs/framework-overview.md#commands-in-rust).

### Component Diagram

```
[agentic.json]  ←── canonical source of truth
      │
      ▼
[render.py]  ─── stack detection ──► [project_detect rules]
      │
      ├──► [opencode.json]       ← OpenCode adapter
      ├──► [GEMINI.md]           ← Gemini CLI adapter
      ├──► [.claude/]            ← Claude Code adapter (AGENTS.md is its entry file)
      ├──► [.cursor/]            ← Cursor adapter
      ├──► [.codex/hooks.json]   ← Codex adapter with agent logging
      └──► [.agents/hooks.json]  ← Antigravity adapter

[subagents/]     ─── SUBAGENT.md (instructions) + SOUL.md (identity)
[steering/]      ─── per-role behavior directives
[hooks/]         ─── lifecycle automation (on_spec_created, on_feature_done, …)
[specs/<ID>-<name>/] ─ requirements.md + design.md + tasks.md (SDD artifacts)
[progress/]      ─── session state, decisions, handoffs
```

---

## 4. Key Components & Responsibilities

**What to write here:** a table of the main components, what each one does,
and which technology or tool implements it.

| Component | Responsibility | Technology |
|-----------|----------------|------------|
| `agentic.json` | Canonical manifest: declares agents, skills, commands, steering, hooks | JSON |
| `render.py` | Reads manifest, generates CLI adapters deterministically | Python 3.10+ |
| `bootstrap.sh` | CLI for render.py: render, validate, scaffold lifecycle management | Bash |
| `check.sh` | Verification gateway: JSON validity, adapter parity, SDD integrity | Bash + Python |
| `subagents/<name>/SUBAGENT.md` | Operational instructions for each agent role | Markdown |
| `subagents/<name>/SOUL.md` | Identity, decision principles, and boundaries per agent | Markdown |
| `steering/<name>.md` | Per-role behavior directives (project-level context) | Markdown |
| `hooks/run-hooks.sh` | Executes lifecycle scripts at SDD transition points | Bash + Python |
| `rs/` | Builds the `smff` command and shared `base` library for the `program` module | Rust + Cargo |
| `specs/<ID>-<name>/` | SDD artifacts: requirements (EARS), design, tasks; ID and name from `feature_list.json` | Markdown |
| `progress/` | Session state, decisions, progress log, handoffs and proofs | Markdown + JSON |

---

## 5. Data Flow & Integration

**What to write here:** how data flows through the system, how components
communicate, and how external integrations are handled.

**SMFF example:**

Bootstrap renders configuration. During a session, commands read and update workflow records.
The optional local panel runs a Python server that reads project state and runs confirmed actions.

**Build-time (developer runs bootstrap):**
```
Edit agentic.json → bootstrap.sh <cli> → render.py reads manifest
→ writes CLI-specific adapter files → check.sh validates consistency
```

**Session-time (agent reads context):**
```
Agent starts → reads AGENTS.md (navigation) → reads GEMINI.md where the CLI needs one (instructions)
→ runs bootstrap.sh brief (active feature and session state)
→ reads specs/<ID>-<name>/tasks.md (what to do) → executes → check.sh validates
```

**Lifecycle hooks (SDD transitions):**
```
/spec → hooks/run-hooks.sh on_spec_created → custom scripts in hooks/
/approve → on_spec_approved → ...
/implement → on_implementation_start / on_implementation_complete → ...
/done → on_review_complete / on_feature_done → ...
```

---

## 6. Global Constraints

**What to write here:** hard technical constraints that every agent and
developer must respect. Things that cannot be negotiated at the feature level.

**SMFF example:**

- **No hand-editing generated files**: `opencode.json`, `GEMINI.md`,
  `.claude/`, `.gemini/` are generated. Edit `agentic.json` and re-render.
- **check.sh is the gateway**: by default, no feature is `done` until a whole run has passed.
- **One feature `in_progress` at a time**, unless `rules.maxConcurrent` in `feature_list.json` or `max_concurrent`
  in a team policy sets another limit. Without a team policy, a feature whose review is approved or waived does not count.
- **Spec before code**: features with `sdd: true` require human-approved spec
  before implementation begins. No exceptions.
- **Python 3.10+**: `bootstrap.sh` and `check.sh` refuse an older one. No external
  dependencies beyond the standard library.

---

> **Note to AI agents:** Before proposing a feature-specific design in
> `specs/<ID>-<name>/design.md`, read this document to ensure the proposal
> aligns with the principles and constraints defined here. If a feature
> requires violating a constraint, document the justified exception in
> the feature's `design.md` as a discarded alternative section.
