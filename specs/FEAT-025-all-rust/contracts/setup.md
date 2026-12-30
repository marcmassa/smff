# Setup — crate `render`

Reads `.agents/agentic.json` and writes what each agent CLI reads. `export` is of *update*. Refusals: `setup.refusals.md`.

## 1. Commands
All: 0 done, 1 not.

| Command | What it does; what others read |
|---|---|
| `<cli>` | one render: `opencode`, `gemini-cli`, `claude-code`, `cursor`, `codex`, `antigravity` |
| `<cli> --check`, `--check [cli...]` | writes nothing; 1 with `DRIFT:` or `MISSING:`. Bare: only CLIs that are here (S8) |
| `--all [--yes]` | those of `target_clis`, all even if one fails. Not declared: `opencode` |
| `init` | the state and the next step |
| `init --plan` | a proposed order; writes nothing |
| `init --apply --clis a,b [--implementer lang=glob,glob]... [--add role]... [--dry-run]` | S9. Prints `init --apply: sub-agents: … \| CLIs: …`, then `init: ADAPTING, <n> places to write` or `init: COMPLETE`; both are 0 |
| `init --validate` | the shape of the manifest; 1 with its errors |
| `init --pending` | `file:line: what`, last `init: <n> places to write` (1) or `init: nothing left to write` (0) |
| `detect`, `detect --clis` | the stack; JSON `{cli: {generated_paths, state: present\|absent}, host_hints}` |
| `clean [cli...]`, `clean --all` | takes away what other CLIs have; without names, keeps `target_clis` |
| `prune`, `--list-orphans` | roles of SMFF that are in no list; one name in each line, or nothing |

Callers: `INSTALL.md`, `BOOTSTRAP.md`, `/init`, `check.sh`, create, update, projects' checks.

## 2. Files
- **Manifest:** JSON, 2 spaces, UTF-8 not escaped, order of keys kept, newline at the end. Used: `subagents[]` (`name, mode, description, role_file, permission.edit`, `soul`, `default`, `applies_when`), `commands[]` (`name, description, body_file`), `steering[]` (`file, applies_to`), `instructions`, `skills.paths`, `default_agent`, `target_clis`, `project_detect[]` (`label`, `when.file_exists|file_glob`, `apply`). Unknown keys stay.
- **Templates:** `.agents/adapters/<cli>/`, `{{ a.b }}`, `{{ LOOP:key }}…{{ ENDLOOP }}`; not there or null is empty, a list or an object is JSON. `opencode.json` has no template.
- **Written:** `opencode.json`; `GEMINI.md`, `.gemini/commands/`; `.claude/{agents,commands,workflows}/`, `.claude/settings.json`; `.cursor/rules/harness-sdd.mdc`, `.cursor/commands/harness-*.md`; `.codex/hooks.json` and the session hooks of Claude Code (only with `insight`); `.agents/hooks.json`. Role and command text goes inside; a missing one leaves a pointer.
- **Record:** `.harness/generated.json`, `{"format_version": 1, "clis": {cli: {path: sha256}}, "kept": {path: sha256}}`. `{}` for a CLI: `clean` emptied it. `kept`: left to the team. Wrong anywhere: believed nowhere, and said. With it, `.harness/.gitignore` if missing.
- **Moved aside:** `.harness/cleaned/<path>[.n]`.

## 3. Safety
- **S1** In a new project (has `PROJECT.md`, or its inventory lists it) a render replaces nothing that SMFF did not write: it lists all in the way, and writes nothing.
- **S2** In any project, the project's own `.codex/hooks.json`, `.agents/hooks.json` and `CLAUDE.md` stay; it says what to add.
- **S3** Generated is: in the record; or same bytes; or our header naming the source of that file. A generated file that this computer did not write and would change is moved aside first. So is, in an old project, any file that a render writes over and that is not as the record has it, also one that `clean` left in `kept`. An update moves nothing: it has copies. (review, 2026-12-30)
- **S4** `clean` deletes only what is as recorded, or the cut beginning of it. Changed: stays, named, in `kept`. Never through a link.
- **S5** A command or role that left the manifest loses its generated file, by S3.
- **S6** `prune`, also after each render, deletes only files with the digest of the inventory. Without an inventory, nothing.
- **S7** Nothing is read or written outside the project, by a link or by a path or name of the manifest.
- **S8** Same input, same bytes: a second render changes nothing. The bytes are **those of today**, or each updated project fails `check.sh` for drift. Looked at in phase 17, on copies of projects.
- **S9** `init --apply` looks at everything first: the brief written and agreed, no roles yet, CLIs, roles and globs known, nothing in the way (S1). If not, nothing is written. The manifest is written once, last.
- **S10** After `init --apply` nothing of the examples is left, and no command has to be run for it. But `steering/global-conventions.md` and `implementer-patterns.md` stay where a project has them, and are written as today: by `export`, and by a render if `steering[]` is empty, their key is in the manifest and there is no `PROJECT.md`.
- **S12** `init --apply` on a half-shaped manifest (`PARTIAL`) does what it does today: it refuses, 1, and writes nothing. `--validate` says which keys `_template_*` to take out by hand.
- **S11** Each file is written whole beside and renamed; the record names it before and after. One render or `clean` at a time in a project.

## 4. What a person can do
Choose CLIs, make a role for each language, add optional roles, see what is left to write, change the manifest and render, take a CLI out, move to another computer and render again.

## 5. What changes
| Change | Why |
|---|---|
| `init` takes out the four keys `_template_*`, unused roles and unregistered `hooks/on-*.sh`, if unchanged. Today the keys of steering and hooks, and the hooks, stay | S10 |
| A render makes no hook example again. In projects of before that key stays and means nothing | S10 |
| `init --apply` cut in the middle can be repeated. Today it says "not empty" | one write |
| `--all` never asks | decided |
| In an old project too, a render moves aside what it would write over and did not write. Today it is lost (review, 2026-12-30) | S3 |
| S7 also for an old project and for names with `..`. Today a link is followed. **0 → 1** | the rule of `design.md` |
| `add-*`, `remove-*`, `profile`, `--list-examples`, `--list-renderers`, `--list-steering`, `--list-hooks`, `--list-adapters` go: **→ 1**, with the line of entry. `INSTALL.md`, `init.md`, `sdd.md` (it calls `--list-hooks`) and `framework-*.md` say to edit or read the manifest | decided |
| `project-detect.py` goes: `detect` is in the program. Nobody calls the file by its name; only a comment of `render.py` says it | decided |
| Create calls `add-steering global-conventions`: it has to use a function of this crate | it would break |
