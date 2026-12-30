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
  the same adapter output. A second render changes nothing.
- **Traceability**: SDD features go through `spec → approve → implement → done`.
  Lightweight work (`sdd: false`) skips the spec and its approval.
- **Steering System**: agent behavior is directed via steering files in `steering/`
  (global and per-role), declared in `agentic.json#steering[]`. See `docs/framework-map.md §0.5`.
- **Hooks System**: SDD lifecycle transitions trigger hook scripts in `hooks/`
  via `hooks/run-hooks.sh`. See `docs/sdd.md §7`.
- **Backward compatibility**: schema changes to `agentic.json` must be optional
  with safe defaults. Existing projects must not break on framework updates.
- **No pass without its judge**: a gate that cannot look, or that has not its program,
  exits 2. It never takes what it did not see for good.

---

## 3. High-Level Architecture

**What to write here:** the primary architectural pattern and a component
diagram showing how the main pieces relate. Keep it at the conceptual level —
boxes and arrows, not code.

**SMFF example:**

### Pattern

One program in Rust, and a CLI-agnostic canonical manifest. The manifest
drives all adapters; adapters are generated, never primary.

The program serves every command. The shell that a project has only finds it, takes it into the
store of the computer and calls it. Its source stays in the SMFF checkout, in crates: one for each
piece, over two that all share ([the table](docs/framework-map.md#the-parts-of-smff)). A build works
offline and records the digest of its source, the kind of computer and the digest of the program.
Every project names the source that it asks for. The launcher checks all that on each run, and
never builds or downloads. See [the program](docs/framework-overview.md#the-program).

### Component Diagram

```
[agentic.json]  ←── canonical source of truth
      │
      ▼
[smff <cli>]  ─── stack detection ──► [project_detect rules]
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
[progress/]      ─── session state, decisions, proofs
```

---

## 4. Key Components & Responsibilities

**What to write here:** a table of the main components, what each one does,
and which technology or tool implements it.

| Component | Responsibility | Technology |
|-----------|----------------|------------|
| `agentic.json` | Canonical manifest: declares agents, skills, commands, steering, hooks | JSON |
| `smff` | The program: every command, from the render to the panel | Rust |
| `.agents/program/` | The launcher, and the digest of the source that the project asks for | Bash + text |
| `bootstrap.sh`, `check.sh` | Find the program and call it. `check.sh` is the verification gateway | Bash |
| `subagents/<name>/SUBAGENT.md` | Operational instructions for each agent role | Markdown |
| `subagents/<name>/SOUL.md` | Identity, decision principles, and boundaries per agent | Markdown |
| `steering/<name>.md` | Per-role behavior directives (project-level context) | Markdown |
| `hooks/run-hooks.sh` | Runs the lifecycle scripts of the project at SDD transition points | Bash |
| `rs/` | The source of the program, in the SMFF checkout only | Rust + Cargo |
| `specs/<ID>-<name>/` | SDD artifacts: requirements (EARS), design, tasks; ID and name from `feature_list.json` | Markdown |
| `progress/` | Session state, decisions, progress log and proofs | Markdown + JSON |

---

## 5. Data Flow & Integration

**What to write here:** how data flows through the system, how components
communicate, and how external integrations are handled.

**SMFF example:**

A render writes configuration. During a session, commands read and update workflow records.
The optional local panel is a server on this computer that reads projects and runs confirmed actions.

**Build-time (developer runs bootstrap):**
```
Edit agentic.json → bootstrap.sh <cli> → writes CLI-specific adapter files
→ check.sh validates consistency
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
- **One feature `in_progress` at a time**, unless `rules.maxConcurrent` in `feature_list.json` sets
  another limit. A feature whose review is approved or waived does not count.
- **Spec before code**: features with `sdd: true` require human-approved spec
  before implementation begins. No exceptions.
- **What a project needs**: Bash, Git 2.38 or later and the program. No Python, Rust or bun.
- **Rust**: safe code only. Each crate from outside has a reason and the owner's yes.

---

> **Note to AI agents:** Before proposing a feature-specific design in
> `specs/<ID>-<name>/design.md`, read this document to ensure the proposal
> aligns with the principles and constraints defined here. If a feature
> requires violating a constraint, document the justified exception in
> the feature's `design.md` as a discarded alternative section.
