# Framework customization and troubleshooting

## How to Customize for Your Stack

### Adapt `check.sh`

The standard `check.sh` loads an ordered list of framework modules from `.agents/lib/checks/`.
Register project checks in `.agents/agentic.json` under `quality_checks`. Put complex commands
in a project script and reference it from the manifest. See [quality checks](quality-checks.md)
for stages, cache inputs and required tools. A project with its own launcher keeps its
local modules and conventions.

### Adapt the canonical manifest

Edit `.agents/agentic.json` directly:

- Add or remove entries in `subagents[]` (the active set).
- Add `_lifecycle: "scaffold"` entries to `_template_subagents_examples[]` to publish project-specific sub-agent patterns for your team.
- Add or extend `project_detect[]` rules to set stack-aware permission overrides and skills for your languages and tools.

After every change, re-render the CLI adapters:

```bash
./.agents/bootstrap.sh <cli>          # Render for one CLI
./.agents/bootstrap.sh clean          # Remove generated adapters of CLIs not in target_clis
./.agents/bootstrap.sh --check        # Drift check (CI-friendly)
```

`clean` deletes only the generated files that nobody changed; it keeps one that somebody changed and names it.
It knows them by `.harness/generated.json`, which each render writes and which stays on this machine.

### Choosing and changing modules

The core is always installed. Pick the modules when you export (names in `docs/framework-overview.md`):

```bash
./.agents/bootstrap.sh export ../my-project --modules factory,insight   # the core and these two
./.agents/bootstrap.sh export ../my-project --modules none              # the core alone
```

The choice is written to `modules` in `.agents/agentic.json`, a list of names. With no `modules` list, a
project has every module. A name that is unknown or repeated is refused, and the answer lists the valid ones; so is a module
without another that it needs, as the measures without the panel.
Without `--modules`, `export` copies every module and no list, whatever the list of its source says; it is refused
where the source lacks a module.
`export` also drops from the copy the settings that need a module left out (`team_policy`, `telemetry`, `check_plan.enabled`,
`verification.require_full_before_done`), and prints them.

To change the choice later, if `.agents/lib/update.py` exists, as in the SMFF checkout: run `update-plan <project>
--modules <list>`, then `update-apply` with the same list and the digest it printed (see `docs/maintenance.md`). It
changes `modules` and the commands of those modules in `.agents/agentic.json`. A module added brings its files; a module
removed takes them away. A removed file that you changed is not deleted: the plan lists it as a conflict and you decide.
You can also edit `modules` yourself and run both without `--modules`.

- No list means every module.
- If `.agents/lib/verify.py` exists because you added `factory` later by editing the list, the `/fix` entry is still missing:
  without `--modules` an update never changes the manifest. Add this entry to `commands[]` and run `./.agents/bootstrap.sh <cli>`:
  `{"name": "fix", "description": "Fix one defect or small backlog item without a spec, up to a verified merge", "body_file": ".agents/commands/fix.md"}`.
- To undo a change of modules, if `.agents/lib/update.py` exists, use `update-restore`. The same selection can be
  chosen again afterwards.

### Turn a proof off, or name the main line

Without a team policy, a feature with a spec starts with a recorded approval, and every feature is `done` with checks that passed, a review (or a
person's waiver of it) and its work in the main line. `"proofs"` in `.agents/agentic.json` turns each one off or names the main line; an unknown name is refused. The settings and what each one loses
are in [the workflow contract](workflow-contract.md#settings).

### Adapt EARS templates

The templates in `specs/templates/` use generic examples. Replace them with examples relevant to your specific domain and language so that the spec-author agent produces specs that match your codebase style.

### Add a new CLI

Copy `.agents/adapters/_generic/` to `.agents/adapters/<your-cli>/` and write the adapter. Register it in `RENDERERS` in `.agents/adapters/_common/render_adapters.py`. See [`.agents/BOOTSTRAP.md`](../.agents/BOOTSTRAP.md) for the LLM fallback when no prebuilt renderer exists.

---

## FAQ and Troubleshooting

**Q: My CLI is not in the list of supported adapters.**
A: Read [`.agents/BOOTSTRAP.md`](../.agents/BOOTSTRAP.md) — it explains how to translate the canonical manifest to your CLI's native format by hand, or how to add a prebuilt adapter.

**Q: `bootstrap.sh --check` reports DRIFT.**
A: The canonical manifest and the on-disk adapter have diverged. Re-run `./.agents/bootstrap.sh <cli>` to regenerate.

**Q: `check.sh` says a canonical sub-agent is "orphaned".**
A: The canonical directory exists on disk but is not in `.agents/agentic.json` (neither in `subagents[]` nor in `_template_subagents_examples[]`). Either restore the entry, run `./.agents/bootstrap.sh prune` to clean up (it removes only what SMFF installed and nobody changed, so a role of yours stays until you move it), or move the canonical into `_template_subagents_examples[]` if you want to keep it as a scaffold.

**Q: I want to add a sub-agent that's not a scaffold — a permanent part of my project.**
A: Add it directly to `subagents[]` in `.agents/agentic.json`. You don't need to use `add-agent`; that's only for borrowing scaffolds.

**Q: I want to share my project's sub-agents with other teams.**
A: Move them from `subagents[]` to `_template_subagents_examples[]` (with a `_lifecycle: "scaffold"` and an `_intent` hint) and ship the manifest. Other projects can then use `add-agent` to borrow them.

**Q: `add-agent` prompts even when I pass `--yes`. What's happening?**
A: `--yes` only skips the confirmation. If `target_clis` is empty, the render that follows waits for you to say which CLIs to use, and its question is not shown: name them in `target_clis` of `.agents/agentic.json` first. If the name is not in `_template_subagents_examples[]`, the command reports the error and exits 1.

**Q: I want the agent to do the project setup, not me. How?**
A: Tell the agent *"Read .agents/INSTALL.md of <the folder or the URL of SMFF> and install SMFF in this project"*. [That page](../.agents/INSTALL.md) has it ask you about the project, show you one page to agree to, and do the rest. In a project that already has SMFF's files, `/init` sends it to the same page. This is the recommended path — it works the same way across opencode, gemini-cli, claude-code, and any other agentic CLI that supports slash commands.

**Q: The agent ran `/init` but the result is wrong — scaffolds still there, scaffold metadata leaked into `subagents[]`, required fields missing. What now?**
A: Run `bootstrap.sh init --validate`, which is designed to catch exactly this: it returns 0 (ok) or 1 (with specific errors). It looks at the structure, so it does not see a description that was copied word for word. Text still to write is listed by `bootstrap.sh init --pending`. The errors tell you exactly what is wrong. If the agent skipped the validation, run it yourself and feed the errors back to the agent.

**Q: What are steering files and how do I use them?**
A: Steering files (in `steering/`) are Markdown files with YAML frontmatter that customize agent behavior globally or per role. Declare them in `agentic.json#steering[]` and manage them with `bootstrap.sh add-steering` / `remove-steering`. The framework ships with 2 scaffold examples.

**Q: What are lifecycle hooks and when do they fire?**
A: Hooks (`hooks/`) are shell scripts that execute automatically at SDD transition points — spec created, approved, implementation start/complete, review, feature done, check pass. The runner is `hooks/run-hooks.sh`. See `docs/sdd.md §7` for the full reference. Managed via `bootstrap.sh add-hook` / `remove-hook`.

**Q: Is this a framework or a template?**
A: Both. You start by copying it (template), but once in place it defines the rules, enforces the lifecycle, and provides the tooling — that's a framework. The distinction that matters: projects work *within* the harness, not just starting from it.

**Q: Does this work only for infrastructure projects?**
A: No. The framework is stack-agnostic. It works for any software project — backend APIs, frontend applications, data pipelines, CLI tools, platform services. `project_detect[]` in the manifest adds skills and permissions for the stack it finds. `check.sh` looks for the stack too and runs its usual checks; some are required, and a missing tool then fails ([quality checks](quality-checks.md)).

---

> **Based on:** Real-world implementations in multiple production projects.

## Writing a role card

A role card is `.agents/subagents/<name>/SUBAGENT.md`. It is loaded every time
the role acts, and its `description` is listed in every session, so both stay
short. Start from `.agents/subagents/agent-template/`.

| Part | Content | Budget |
|---|---|---|
| `description` (frontmatter and manifest) | One sentence: what the role does and when to use it | 160 characters |
| `## Mission` | The problem the role owns, in one or two sentences | |
| `## Does` / `## Does not` | Responsibilities as actions; what it hands over, and to which role | |
| `## Rules` | Constraints the role must always follow | |
| `## Workflow` | Only the steps that differ from other roles | |
| `## Skills` | Which skill to load, and in which situation | |
| `## Done when` | Observable results that close the work | |
| Whole file | | 3 KB |

`./.agents/bootstrap.sh brief` warns when a role card or a description exceeds
its budget.

Keep the card usable by any agent CLI: plain Markdown, repository-relative
paths, and no tool or model names of one vendor. Three kinds of content do not
belong in it:

- Who the role is and how it decides under ambiguity: `SOUL.md`.
- Conventions that apply to several roles: `steering/`.
- Long procedures and reference material: a skill or a file under `docs/`,
  linked from the card.

