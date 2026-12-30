# Setup — refusals of its Python and shell

Files: `R`=`.agents/adapters/_common/render`, so `R_core:61` is `render_core.py` line 61 and `R.py` is `render.py`; `B`=`.agents/lib/bootstrap-`, so `B-render:4` is `bootstrap-render.sh`. Rules S1 to S11: `setup.md`. "E": exit 1 with the reason, as section 1 says.
`render_export.py` and `render_install.py` serve `export`: their refusals are in `update.refusals.md`.

## Refusals that stay

| Where | It refuses | Rule |
|---|---|---|
| R.py:183 | the project folder is not there | E |
| R.py:272, 276; B-render:4 | no CLI, or one without an adapter; says which there are, and `BOOTSTRAP.md` | E |
| R.py:286 | a render with files of the team in the way; all listed | S1 |
| R.py:303 | `--check` found drift | S8 |
| R.py:261 | a plan of `init --apply` that is not valid | S9 |
| R.py:270 | the manifest is not complete | `--validate`, 1 |
| R_core:36 | `default_agent` that is no active role: left out, silent | S8 |
| R_core:62-70 | a condition of the stack with an unknown key: it does not match | S9 |
| R_core:159 | a role or command file missing or empty: a pointer goes in its place | section 2 |
| R_core:221 | a command of a module that is not installed: left out, and said | section 2 |
| R_core:229 | a command text with `'''` in TOML: the pointer goes | section 2 |
| R_core:307 | a file that cannot be written: error, not replaced | S11 |
| R_core:337, 341 | `MISSING`, `DRIFT` | S8 |
| R_adapters:78, 85, 188, 257 | a template is missing: said, the rest goes on, 0 | S8 |
| R_adapters:112 | `CLAUDE.md` of an old render: taken away; drift with `--check` | S5 |
| R_adapters:119 | `CLAUDE.md` of the team without `@AGENTS.md`: said, not touched | S2 |
| R_adapters:225 | hooks of Codex without `insight`: ours is taken away, drift with `--check` | S5 |
| R_adapters:233 | hooks of Codex that are the project's, or a link: not touched; says which events lack | S2 |
| R_adapters:260 | hooks of Antigravity that are the project's: not touched | S2 |
| R_record:64-73 | a record with another format, a path that is not plain, one outside the places of its CLI, a digest that is not one: the whole record is not believed | section 2 |
| R_record:90 | the record cannot be written: said, the render goes on | S11 |
| R_record:126 | a generated file that this computer did not write and the render changes: moved aside, said | S3 |
| R_record:141 | an inventory that nobody can read: the project counts as not new. **Doubt 1** | S1 |
| R_record:184-189 | not pruned: in `kept`, a link, not a file, no header, or the header of another source. A copy such as `spec 2.md` is | S5 |
| R_record:191 | a file left over: drift with `--check` | S5 |
| R_record:200 | a file left over that cannot be moved: said, and the render fails | S5 |
| R_record:216-225 | in the way: a link; a file where a folder goes; a folder where a file goes; a file in `kept`, or not generated | S1 |
| R_record:242-253 | `--check` of all: a CLI whose places have only files of the team, or that `clean` emptied, is not looked at | S8 |
| R_record:280 | `clean` finds a link: named, not touched | S4 |
| R_record:282 | `clean` cannot read a file: stays, named, still in the record | S4 |
| R_record:286 | `clean` finds a file without record and without header, or left to the team: stays, named | S4 |
| R_record:289 | `clean` finds one that was changed: stays, named, goes to `kept` | S4 |
| R_record:293 | generated, not in the record, not what a render writes now: moved aside | S3 |
| R_record:297 | cannot be deleted: stays, named, in the record with its digest | S4 |
| R_init:38-67 | `--validate`: `EMPTY`, `FRESH` | `--validate` |
| R_init:69-86 | `PARTIAL`, or `_template_lifecycle` left. Its advice, `remove-examples`, changes: take the keys out by hand | S12 |
| R_init:90 | a role without `name`, `mode`, `description`, `role_file` or `permission` | `--validate` |
| R_init:95 | a role with `_lifecycle`, `_intent` or `category` | `--validate` |
| R_init:101 | `mode` is not `primary` or `subagent` | `--validate` |
| R_init:106 | the role file is not there | `--validate` |
| R_init:111 | `permission` without `edit` | `--validate` |
| R_init:116 | nothing said of `specs/**`: a warning, not an error | `--validate` |
| R_init_apply:68 | `--implementer` is not `<name>=<glob>[,…]`; the name is `[a-z][a-z0-9-]{0,39}` | S9 |
| R_init_apply:94 | a role file that is there already: not written over | S1 |
| R_init_apply:112 | the brief is missing, empty or has places to write; says each. Only in a new project | S9 |
| R_init_apply:147 | there are roles already, also in a `PARTIAL` | S9, S12 |
| R_init_apply:150, 152 | no `--clis`, or an unknown one | S9 |
| R_init_apply:156 | the manifest lacks the examples `architect-qa` or `implementer` | S9 |
| R_init_apply:160 | `--add` of what is no optional role | S9 |
| R_init_apply:169 | two roles with one name | S9 |
| R_init_apply:173 | what its renders will write is in the way, asked before anything is written | S1, S9 |
| R_scaffold:39-45 | a folder without `SUBAGENT.md`, `agent-template`, or a name that is not of SMFF is no orphan. Names of SMFF: `architect-qa, harness, spec-author, implementer, reviewer` | S6 |
| R_scaffold:58 | `prune`: a file that is not in the inventory, is a link or was changed stays, and is named | S6 |
| R_scaffold:67 | `prune`: a folder that is a link, or below one | S6 |
| R_scaffold:131, 167 | role card or `SOUL.md` that is there: not written over | S1 |
| pending.py:62-66 | `feature_list.json` is not JSON, or not an object | `--pending`, 1 |
| pending.py:89 | a file that was asked for is missing or empty | S9 |
| pending.py:101 | a file cannot be read | `--pending`, 1 |
| pending.py:108 | places left | `--pending`, 1 |
| B-configuration:167 | an unknown option of `clean` | E |
| B-configuration:180 | `clean` without names and without `target_clis`: refuses, so that it does not delete all | S4 |
| B-lifecycle:21, 80, 141 | an unknown option of `init` | E |
| B-lifecycle:25, 30, 38 | a step of `init --apply` failed: says which, and its output | S9 |
| B-lifecycle:70 | no manifest | E |
| B-render:45 | one of `--all` failed: the rest goes on, 1 at the end | section 1 |
| B-render:51, 55 | a name of `target_clis` without an adapter: said, 0 | section 1 |
| B-render:142-152 | `--check` leaves out a CLI that is not here | S8 |

## Refusals that go

| Where | Why |
|---|---|
| R.py:233, 239; R_scaffold:340, 343, 380; R_record:229 | `add-agent` and `remove-examples` go |
| B-common:45, 52, 59, 89, 96; B-configuration:3, 16, 23, 40, 61, 69, 91 | the same |
| B-extensions:14, 29, 37, 45, 107, 113, 155, 173, 178, 185, 196, 242, 256, 261, 268 | `add-*` and `remove-*` of steering and hooks go. Lost: the event is a plain name, which `check.sh` still says as a warning |
| profile_report.py:38 | `profile` goes |
| project-detect.py:52, 57 | nobody calls the file; `detect` is in the program |
| B-render:78-94 | the question of `--all` goes |
| B-content:72 | a render makes no hook examples. B-content:7, 17 stay, for the two of steering: S10 |
| B-configuration:110, 187; B-lifecycle:3, 50; B-render:16 | "Renderer not found": it is inside the program |
| B-lifecycle:118 | "cannot read the report": no text passes between two programs |

## What protects without words
- **Order of a render** (R.py:282-311, R_record:118): plan in memory, look at what is in the way, lock, move aside, write the record with the old and new names, write the files, write the record with what is there, also when it failed. A kill leaves no generated file without a name.
- **Lock** (R_record:95): `flock` on the root folder itself. `export` takes the same one on its destination (R_install:219), and the Python of before too. It waits with no limit; a disk without locks goes on.
- **Write** (R_core:294): temporary file `.render-<16 hex>.tmp` beside, made with `O_EXCL`; keeps the mode; a file with several hard links is written in place. Update cleans those names after a cut: **keep the name**. A link is followed (changes: S7).
- **Without links:** the record, `cleaned/` and the deletes of `clean` go through `safe_fs`, folder by folder. `prune_generated` and `_publish` do not.
- **`clean`** deletes the folders that become empty, and stops at the first with something. A manifest that cannot be rendered does not stop it: it goes by the record.
- **`SMFF_UPDATE_HAS_COPIES`** in the environment: an update has copies, so nothing is moved aside. Update sets it; the render and update have to agree.
- **Header:** `AUTOGENERATED from`, any case, in the first lines, also inside `_comment` or `description`. Files of before are known by it.
- **Update uses** the record, the places of each CLI, what a render would write and create, and the orphans. This crate has to give them. `HARNESS_` and `ROOT_DIR`: update takes `ROOT_DIR` away before it calls a render.
- **No signal is handled.** A stopped render leaves some files new and some old; the next one ends it.
- `agent-template/` is no example: a role added by hand gets its card from it at the next render.

## Sizes and time (read, not measured)
- The manifest is 13 KB; 8 commands and 5 roles make 8 to 20 files for each CLI, all in memory. There is no limit of size.
- Slow today: `project_detect` walks the whole project with `**` for each rule, `node_modules` too, in each render. `init --plan` looks only at the files of the project. Each CLI starts Python again, and `init --apply` starts `bootstrap.sh` three times and renders twice.

## Doubts
1. An inventory that cannot be read turns S1 off. `bootstrap.sh` refuses that inventory first (entry), so it is reached only by a direct call. In Rust: refuse.
2. The same bytes (S8) were not tried: it needs a project of each kind, in phase 17.
3. `clean --all <cli>` keeps that CLI today, against its name. It stays so: to refuse would be 0 → 1, and nobody has decided it.
