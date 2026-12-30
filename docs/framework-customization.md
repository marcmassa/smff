# Framework customization and troubleshooting

## How to Customize for Your Stack

### Add your checks

Declare them in `.agents/agentic.json` under `quality_checks`, and not in `check.sh`: an update replaces it. Put complex commands
in a script of the project and name it there. See [quality checks](quality-checks.md) for stages, inputs and required tools.

### Adapt the canonical manifest

Edit `.agents/agentic.json` directly:

- `subagents[]`, `steering[]` and `hooks[]`: [the next section](#add-a-role-a-steering-file-or-a-hook).
- `project_detect[]`: rules that set permissions and skills for your languages and tools.

After every change, re-render the CLI adapters:

```bash
./.agents/bootstrap.sh <cli>          # Render for one CLI
./.agents/bootstrap.sh clean          # Remove generated adapters of CLIs not in target_clis
./.agents/bootstrap.sh --check        # Drift check (CI-friendly)
```

`clean` deletes only the generated files that nobody changed; it keeps one that somebody changed and names it.
It knows them by `.harness/generated.json`, which each render writes and which stays on this machine.

### Add a role, a steering file or a hook

No command does it: write the entry in `.agents/agentic.json`, and its file. To take one out, delete both. Then render, and run `./check.sh`.

```json
"subagents": [{"name": "data-engineer", "mode": "subagent", "description": "Moves and checks the data.",
               "role_file": ".agents/subagents/data-engineer/SUBAGENT.md",
               "permission": {"edit": {"specs/**": "deny", "data/**": "allow", "*": "ask"}}}],
"steering": [{"name": "api-rules", "file": "steering/api-rules.md", "applies_to": ["*"]}],
"hooks": [{"event": "on_feature_done", "script": "hooks/tell.sh", "on_failure": "warn"}]
```

- **A role** needs its folder: copy `.agents/subagents/agent-template/` to `.agents/subagents/<name>/` and write both files
  ([how](#writing-a-role-card)).
- **A steering file** goes to all the roles with `"*"`, or to those that `applies_to` names.
- **A hook** is an executable file of the project. Events and failures: [sdd.md §7](sdd.md#7-lifecycle-hooks).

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
`export` also drops from the copy the settings that need a module left out (`telemetry`, `check_plan.enabled`,
`verification.require_full_before_done`), and prints them.

To change the choice later, run in the SMFF checkout `update-plan <project>
--modules <list>`, then `update-apply` with the same list and the digest it printed (see `docs/maintenance.md`). It
changes `modules` and the commands of those modules in `.agents/agentic.json`. A module added brings its files; a module
removed takes them away. A removed file that you changed is not deleted: the plan lists it as a conflict and you decide.
You can also edit `modules` yourself and run both without `--modules`.

- No list means every module.
- If you added `factory` later by editing the list, the `/fix` entry is still missing:
  without `--modules` an update never changes the manifest. Add this entry to `commands[]` and run `./.agents/bootstrap.sh <cli>`:
  `{"name": "fix", "description": "Fix one defect or small backlog item without a spec, up to a verified merge", "body_file": ".agents/commands/fix.md"}`.
- To undo a change of modules, use `update-restore`. The same selection can be chosen again afterwards.

### Turn a proof off, or name the main line

A feature with a spec starts with a recorded approval, and every feature is `done` with checks that passed, a review (or a
person's waiver of it) and its work in the main line. `"proofs"` in `.agents/agentic.json` turns each one off or names the main line; an unknown name is refused. The settings and what each one loses
are in [the workflow contract](workflow-contract.md#settings).

### Adapt EARS templates

The templates in `specs/templates/` use generic examples. Replace them with examples relevant to your specific domain and language so that the spec-author agent produces specs that match your codebase style.

### Add a new CLI

In a project, an agent writes the files of that CLI from the manifest: [`.agents/BOOTSTRAP.md`](../.agents/BOOTSTRAP.md). To have it for every project, add it to SMFF: its templates in `.agents/adapters/<your-cli>/` and its code in the crate `render` ([how](../.agents/adapters/_generic/README.md)).

---

## FAQ and Troubleshooting

**Q: My CLI is not in the list of supported adapters.**
A: Read [`.agents/BOOTSTRAP.md`](../.agents/BOOTSTRAP.md): an agent translates the manifest to the format of your CLI.

**Q: A command says that it was retired.**
A: Do it in `.agents/agentic.json`. For `add-agent`, `add-steering`, `add-hook` and those that removed them, see [above](#add-a-role-a-steering-file-or-a-hook); the `--list-…` ones are the lists of that file. `init` says what `profile` said, and `init --apply` takes the examples out by itself, as `remove-examples` did. For the commands of `team`, see [what happened to it](framework-overview.md#modules).

**Q: `bootstrap.sh --check` reports DRIFT.**
A: The canonical manifest and the on-disk adapter have diverged. Re-run `./.agents/bootstrap.sh <cli>` to regenerate.

**Q: `check.sh` says a canonical sub-agent is "orphaned".**
A: Its folder is there and it is not in `.agents/agentic.json`. Restore the entry, or run `./.agents/bootstrap.sh prune`: it removes only what SMFF installed and nobody changed, so a role of yours stays until you move it.

**Q: I want to share my project's sub-agents with other teams.**
A: Give them the folder of the role and its entry of `subagents[]`.

**Q: I want the agent to do the project setup, not me. How?**
A: Tell the agent *"Read .agents/INSTALL.md of <the folder or the URL of SMFF> and install SMFF in this project"*. [That page](../.agents/INSTALL.md) has it ask you about the project, show you one page to agree to, and do the rest. In a project that already has SMFF's files, `/init` sends it to the same page. This is the recommended path — it works the same way across opencode, gemini-cli, claude-code, and any other agentic CLI that supports slash commands.

**Q: The agent ran `/init` but the result is wrong — scaffolds still there, scaffold metadata leaked into `subagents[]`, required fields missing. What now?**
A: Run `bootstrap.sh init --validate`, which is designed to catch exactly this: it returns 0 (ok) or 1 (with specific errors). It looks at the structure, so it does not see a description that was copied word for word. Text still to write is listed by `bootstrap.sh init --pending`. The errors tell you exactly what is wrong. If the agent skipped the validation, run it yourself and feed the errors back to the agent.

**Q: What are steering files and how do I use them?**
A: Steering files (in `steering/`) are Markdown files that customize agent behavior globally or per role. [Declare each one](#add-a-role-a-steering-file-or-a-hook) in `steering[]`, or no agent is told to read it.

**Q: What are lifecycle hooks and when do they fire?**
A: Hooks (`hooks/`) are shell scripts of the project that run at SDD transition points: spec created, approved, implementation start and end, review, feature done, check pass. See [sdd.md §7](sdd.md#7-lifecycle-hooks).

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

