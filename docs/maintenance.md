# Maintenance: versions, updates and the way back

## Versions

`.agents/schemas/versions.json` declares the version of SMFF, the format of the manifest, of the work records and of the inventory, and
those that it reads. `./.agents/bootstrap.sh version` prints them, with the state of the installed files, and changes nothing.

An unknown format is refused, not guessed at: every command that writes and every gate stops with exit 2, and names the formats that it
knows. A manifest with no `version` is read as format 1.

## The inventory

`./.agents/bootstrap.sh export <dest>` writes `<dest>/.harness/installed.json`: the version, the formats and, for every installed
file, a baseline SHA-256 and an owner.

| Owner | Meaning | Examples |
|---|---|---|
| `framework` | SMFF maintains it; an update may replace it if you have not changed it | `.agents/commands/`, `check.sh`, `hooks/run-hooks.sh`, `AGENTS.md` |
| `seed` | Made at the install, yours afterwards; an update never replaces it. Only `--modules` writes in one: the modules and their commands, in `.agents/agentic.json` | `feature_list.json`, `.agents/agentic.json`, `DESIGN.md`, `README.md`, `progress/`, `steering/` |

A file that is not in the inventory is yours, and an update does not touch it. Commit `.harness/installed.json`: a clone without it has no
record, and cannot be updated. The rest of `.harness/` is local and git-ignored. In a project
installed before 2026-12-22 the record is ignored too: `git add -f .harness/installed.json` once.

**An install without inventory** needs one before an update. From the SMFF checkout:

```bash
./.agents/bootstrap.sh update-adopt ../my-project
```

It writes only the inventory, with version `legacy`. A file like one of this version, or of an earlier one in the history of that checkout, is
owned. One of SMFF that differs is **uncertain**: it can be an older version or your edit, so every update leaves it for you as a conflict. In
the project, `inventory-adopt <an exported release>` does the same with that release alone.

## Updating an installed project

It is done from the SMFF checkout, on the folder of a project. What it installs is the source as it is in its folder, with what you
have not committed there; `--release <folder>` gives one that is already exported. You can also do it [from the panel](#from-the-panel).

```bash
./rs/build.sh                                                     # the program of this version, once for each computer
./.agents/bootstrap.sh update-plan ../my-project                  # changes nothing
./.agents/bootstrap.sh update-apply ../my-project --plan <digest> # the digest the plan printed
./.agents/bootstrap.sh update-restore ../my-project               # undo the last one
```

**It begins only if it can end.** It writes nothing, and the plan already says so, if this computer has not the program of the new version
([two ways to have it](framework-overview.md#the-program)), if Git is older than 2.38, if the project has an active `team_policy`, or if you
changed or kept a file of those that change together ([below](#the-files-that-change-together)).

| Plan action | When | What apply does |
|---|---|---|
| `replace` | The file still equals its installed baseline | Replaces it |
| `add` | The release has a new file and nothing is there | Creates it |
| `remove` | The release no longer has it and you did not change it | Deletes it |
| `forget` | A file of SMFF is gone both here and from the release | Drops it from the inventory |
| `current` | It already equals the release | Records the new baseline |
| `keep` | It is the project's (`seed`) | Nothing |
| `conflict` | Changed or deleted here, uncertain, a file of yours at a new path, or a link on the way | Nothing. The new version is in `.harness/backups/<id>/incoming/`, to merge by hand |

The `notes` of the plan say what needs your eyes: what you will notice, and which hooks, checks, workflows and instructions of the project call
something that goes, or that this is not known. `--json` prints the whole plan.

A source with a lower version number than the project is refused. With the same number it compares files, not ages, and does not notice a
**newer** project: before you update one that somebody installed from another branch, bring that line to your source.

If the project or the release changed since the plan, `update-apply` exits 3 and writes nothing. It is applied whole or not at all: if it
fails, or you stop it, the project returns to what it was. A file that somebody edited meanwhile stays and is named. Nothing is committed:
look at `git diff`, and do the update on the main line, not in the branch of a feature.

**If it was cut**, as by a power failure, only `update-restore`, `help`, `version`, `program` and `order --stop` work in that project, until
`update-restore` ends. If a `journal.json` is damaged, its folder is named: put back by hand what is missing from the copies there, its
`installed.json` in `.harness/` too, and move that folder out of `.harness/backups/`.

### Conflicts

A conflict stays in every update until you merge it by hand so that it equals the release, or choose:

```bash
./.agents/bootstrap.sh update-keep ../my-project <path>...      # it is yours: no update proposes it again
./.agents/bootstrap.sh update-accept ../my-project <path>...    # that of SMFF, with a copy of yours
```

With `--current <digest>`, the SHA-256 of your file when you compared it (or `absent`), `update-accept` takes that one file only if it is still
the same, and else exits 3. To take back a file that you kept, use `update-accept`.

### The files that change together

`.agents/bootstrap.sh`, `check.sh`, `.agents/program/`, the catalogue of modules, `.githooks/pre-commit`, `hooks/run-hooks.sh` and the files that
go change all at once or not at all. If one of them is not as SMFF left it, the refusal has the whole `update-accept` command. That is your
yes: it changes nothing yet, and the next `update-plan` and `update-apply` replace them all together.

**Your own `check.sh` or pre-commit** is replaced only with that yes, and stays beside, as `check.sh.yours` or
`pre-commit.yours`. So that your checks go on, declare them in `quality_checks` of `.agents/agentic.json`, one by one or all of it:
`{"id": "mine", "command": ["bash", "check.sh.yours"]}`. It must call no Python of SMFF, nor `./check.sh`.

### From a version in Python

SMFF was in Python before. The first update to the version all in Rust is made as any other, and the plan tells you this:

- SMFF needs no Python. Each command needs its program, once for each computer. In a new clone the checks stop with exit 2 and say how to get
  it; editing goes on.
- Some commands went: those of team policy, `release-readiness`, `pilot-validate`, `capabilities`, `profile`, `remove-examples` and those
  that added or removed agents, steering files and hooks. Now it is [written in the manifest](framework-customization.md#add-a-role-a-steering-file-or-a-hook).
- A check that cannot look at something exits 2. One that ends and leaves something running has it stopped: declare that as a stack.
- Your hooks get no input and no terminal. One that calls `spec_paths.py` uses `specs/$FEATURE_ID-$FEATURE_NAME`, and a CI file with
  `python3 .githooks/pre-commit` runs `.githooks/pre-commit`.
- To stop `verify` or `integrate` stops the merge. To leave a verification at work, use `verify --start`.

**A project with an active `team_policy` does not update.** It can stay on its version. Or, on that version, finish what is in progress, take
`team_policy` and `team_policy_scenarios` out of `.agents/agentic.json` and move the records of `progress/work/` out of the project (Git has
them): with a record there, `check.sh` fails. Take out a copied `trusted-review.yml` too. What is still in progress needs its approval
recorded again. [What to do in place of each command](workflow-contract.md#if-the-project-had-a-team-policy).

### Going back

```bash
./.agents/bootstrap.sh update-restore ../my-project
```

It returns the files and the gates of before, those in Python too (which need `python3` again), from the copy inside the project: without network and without Rust.
Features, approvals, proofs and merges stay as they are now.

- **Stop your orders first.** The Python cannot stop one that this version began. If one goes on, in the SMFF checkout:
  `./.agents/bootstrap.sh program order --root ../my-project --stop=<order>`.
- **Only in the folder where the update was made.** Git does not have the copies: in another clone, go back with `git revert` of its commit.
- **One step each time.** It undoes the newest `update-apply` or `update-accept`. Its answer says which in `restored`: go on until it is
  the update, and not an `accept-…`. Not once more: that undoes an older one. Then repeat your `update-keep`, if you had any.
- **An older one**: `--id <update>`, the name of its folder in `.harness/backups/`, undoes it and all that was accepted after it. It refuses
  while a later update is there. `--through <update>`, the last that you know of, exits 3 if there is something later.
- **A file edited after the update** stops it, and is named. `--overwrite-edits` replaces it and keeps a copy in `edited/`, in the folder of
  the update. A link or a folder in the place of a file is never replaced.
- **If the program does not run**, the last version in Python undoes it too, with Python 3.10 or later:

```bash
git worktree add --detach ../smff-old gates-python-last
../smff-old/.agents/bootstrap.sh update-restore ../my-project
```

### With the generated files

With `--render`, in the plan and in the apply, the update also renders each agent CLI that the project had. The plan names the
generated files that somebody edited, which the render replaces; the ones of before are in `generated/`, in the folder of the update, and
`update-restore` returns them. A render that fails is an update that fails. It is refused if it would write outside the project, or through a
link. An edit saved while a CLI renders can be lost. The plan is made with the templates of today and the update renders with the new ones, so
more generated files can change than the plan names: all are copied first, and one that no render is known to have made stops it.

Without it those files stay as they were. If the update changes what they are made of, **`check.sh` fails** until you render them, and a note
gives the command: `cd <project> && ./.agents/bootstrap.sh <cli>`, once for each CLI.

### Changing the modules

```bash
./.agents/bootstrap.sh update-plan ../my-project --modules factory,insight --render
./.agents/bootstrap.sh update-apply ../my-project --plan <digest> --modules factory,insight --render
```

The list is the whole selection, not what is added to it; `none` is the core alone. It is an update as any other, and is undone as one.

- **Files.** Those of a module that comes are added. Of one that leaves, only those that nobody changed are deleted.
- **The manifest.** Only `modules` and the commands of those modules change; the rest of its text stays as you wrote it. A command that you
  changed stays and is named.
- **A module that is needed** by a setting or a check cannot leave: the plan is refused and names them.
- **No list.** A project without `modules` has every module, also those of later versions. Asking for all of them there writes no list.

### From the panel

The page (`docs/panel.md`) does the same with buttons, in one project or in several, one after another. What is different there:

- **It installs the last commit of the main line of the source**, never what is not committed. It is kept in
  `~/.cache/smff/releases/<commit>/release`, or in `$XDG_CACHE_HOME`, and deleted after a day without use.
- **It always uses `--render`.**
- **It refuses while something is open**: an order or a full verification in the project, or an unfinished update, which it lets you
  undo. In a terminal only the last one stops you: look yourself for the rest.
- **Conflicts** are decided after the update, one by one, beside their difference.
- **Undoing** undoes what the page showed or nothing. It never uses `--overwrite-edits`.

### Older projects

- **From before the proofs** (no `progress/proofs/`): what is `done` is not looked at again. For what is in progress, `brief` says that its
  start was not noted: record who approved its spec with `workflow-approve`, and run `workflow-transition` to `in_progress` again. With
  several candidates for the main line, set `"proofs": {"main_line": "<branch>"}` in `.agents/agentic.json` first.
- **`shared-context.md`** is no longer shipped. If you wrote in it, `update-keep` stops its conflict.
- **`.gitignore`** is yours. If you use Cursor, add `/.cursor/rules/harness-*.mdc` and `/.cursor/commands/harness-*.md`.
- **Specs in `specs/<name>/`** are still read where they are.

## Removing SMFF from a project

```bash
./.agents/bootstrap.sh clean --all                                # in the project: the generated files
./.agents/bootstrap.sh update-remove ../my-project                # from the source: the plan, changes nothing
./.agents/bootstrap.sh update-remove ../my-project --plan <digest>
```

It deletes the files of SMFF that nobody changed, and the folders that this leaves empty. It keeps and lists the changed ones, what is the
project's and all that is not in the inventory. `update-restore` puts them back. It does not touch `core.hooksPath`, Git or `.harness/`.

## Before a stable version

A list that the owner of SMFF goes through by hand, on one commit: the one that will have the tag. No command says that it is ready.
Who checks each line writes the commit, the day, their name and what they saw in `releases/<version>/`. If the commit changes, what
is of the code is checked again.

| What | How it is checked | By whom |
|---|---|---|
| Everything was tested whole | `verify <commit>`, and then `verify --status <commit>` exits 0. 3 is a pass by zones, and does not serve | who prepares it |
| macOS and Linux | the whole suites on both, for that commit | who prepares it |
| The program is there for each kind of computer that is offered | it was run on each one, and is in `rs/targets.txt` | who prepares it |
| Install, update and way back | on an export of the version of before: update, `./check.sh`, `update-restore`, `./check.sh` | who prepares it |
| The matrix of [compatibility](compatibility.md) is true | read against what each render writes | who prepares it |
| Each requirement has its test or its reason | the table of `trace` of each feature that enters | a reviewer who did not build it |
| A real pilot of a small team | its report, read: install, one approved change, review, handoff, update and recovery | the owner |
| What nobody tried | a published list, as a team of several people or Windows | the owner |
| No open defect that stops it | `releases/<version>/defects.json` | the owner |
| The version number and its text | `framework_version` in `.agents/schemas/versions.json` | the owner |

Then the owner says yes to that commit, in writing. Only after that is the tag made, and each publication asks again.
