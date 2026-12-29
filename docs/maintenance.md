# Maintenance: versions and the installed inventory

## Versions

`.agents/schemas/versions.json` declares the framework release, the format
version of the manifest, work records, and the inventory, and the range each
one supports. `./.agents/bootstrap.sh version` prints them, plus the state of
the installed files.

An unknown format of the manifest or the inventory is refused, not guessed at: `./check.sh` fails, and commands such as
`export`, `init`, `workflow-transition` and `update-plan` stop, naming the supported versions. Those of daily work, such as `brief`,
`next-phase`, `verify`, `integrate` and `panel`, do not look at it. A manifest with no `version` field predates
versioning and is read as format 1.

## Installed inventory

`./.agents/bootstrap.sh export <dest>` writes `<dest>/.harness/installed.json`:
the framework version installed, the format versions, and for every installed
file a baseline SHA-256 and an owner class.

| Owner class | Meaning | Examples |
|---|---|---|
| `framework` | Maintained by the framework; an update may replace it if you have not changed it | `.agents/lib/`, `.agents/commands/`, `check.sh`, `hooks/run-hooks.sh`, `AGENTS.md` |
| `seed` | Created at install, yours afterwards; an update never replaces it. Only `--modules` writes in one: the modules and their commands, in `.agents/agentic.json` | `feature_list.json`, `.agents/agentic.json`, `DESIGN.md`, `README.md`, `progress/`, `steering/` |

Files the inventory does not list are yours, and an update does not touch them. If a release brings a file to a path where you have
another, that is a conflict, and only your `update-accept` replaces it. Commit
`.harness/installed.json`: a clone without it cannot be updated. The rest of `.harness/` is local and git-ignored. In a project
installed before 2026-12-22 the record is ignored too: `git add -f .harness/installed.json` once.

`bootstrap.sh version` compares each owned file with its baseline and reports
how many are unchanged, modified, missing, or uncertain. It changes nothing.

## Adopting an install that has no inventory

A project installed before inventories existed needs one before it can be updated:

```bash
# in the framework source
./.agents/bootstrap.sh export /tmp/harness-release
# in the project
./.agents/bootstrap.sh inventory-adopt /tmp/harness-release
```

Adoption writes only `.harness/installed.json`, with version `legacy`:

- A file identical to the release is owned, with that baseline.
- A framework file that differs is recorded as **uncertain**. It may be an older
  framework version or your own edit, and the two cannot be told apart, so
  every update treats it as a conflict and leaves it for you to resolve.
- A changed `seed` file stays yours. A file the release does not ship is not recorded.

If the project lacks the current commands, run `./.agents/bootstrap.sh update-adopt <project>`
from the SMFF checkout. It also knows the files of earlier versions, from the history of that checkout, so fewer are uncertain.

## Updating an installed project

Updates are driven from the framework source against a project directory. The
release is a fresh export of the source as it is in its folder, with what you have not committed there; `--release <folder>`
gives one that is already exported. You can also do it [from the panel](#from-the-panel).

```bash
./.agents/bootstrap.sh update-plan ../my-project                  # changes nothing
./.agents/bootstrap.sh update-apply ../my-project --plan <digest> # the digest the plan printed
./.agents/bootstrap.sh update-restore ../my-project               # undo the last one
```

With `--json`, `update-plan` prints the whole plan for a program.

The plan compares three things per path: the installed baseline, the file as
it is now, and the new release.

| Plan action | When | What apply does |
|---|---|---|
| `replace` | The file still equals its installed baseline | Replaces it |
| `add` | The release ships a new file and nothing occupies the path | Creates it |
| `remove` | The release no longer ships it and you did not change it | Deletes it |
| `forget` | A framework file is gone both locally and from the release | Drops its inventory entry |
| `current` | It already equals the release | Records the new baseline |
| `keep` | The path is project-owned (`seed`) and needs no module change | Nothing |
| `conflict` | Changed or deleted locally, uncertain baseline, a file of yours at a new path, or a symlink on the way | Nothing. The incoming version is saved under `.harness/backups/<id>/incoming/` for a manual merge |

`update-plan` and `update-apply` refuse a source with a lower version number than the project. With the same number they compare
files, not ages: they do not notice a project that is **newer** than your source, and put the older files. Before you update a project that somebody installed from
another branch or checkout, bring that line to your source. The [panel](panel.md) refuses it
when a file has a text that the main line never had, if the source has its whole history. A newer project of the same number whose changes only took files out is not noticed.

`update-apply` takes the digest of the plan you reviewed. If the project or
the release changed since then, it exits 3 and writes nothing. Before changing
any file it copies the current versions and the inventory to
`.harness/backups/<id>/` and records a journal there.

An update is applied whole or not at all. If something fails halfway, `update-apply`, `update-accept` and `update-remove`
return the project to what it was and say so. A file that somebody edited meanwhile, or may have edited, stays and is named. If
the process is killed, or returning the files fails too, `update-plan`, `update-keep` and `update-remove` refuse to run until
`update-restore` has put the project back.

One command at a time changes a project: each one takes its turn (a lock on `.harness/`) before it reads the inventory, and a second
one is refused at once. A `journal.json` that is empty or damaged stops them all and names its folder, because its update may be
half done. The copies of the files are there: put back by hand what is missing, its `installed.json` in
`.harness/` included, and then move that folder out of `.harness/backups/`. Git ignores each folder of a backup.

`update-restore` undoes the newest update or `update-accept`, and returns the inventory of then, without later `update-keep`. With `--id <update>`, the name of its folder in
`.harness/backups/`, it undoes that update and everything accepted after it, and the paths of `update-keep` stay the
project's. It refuses while a later update exists. If a file was edited after the update, nothing changes and the file is
named; `--overwrite-edits` replaces it and leaves a copy in `edited/`, in the folder of that update. A link, or a folder, in the
place of a file is never replaced, not even with that option: it is named, and undoing waits until you move it. The folder of an
undone update stays, with `.restored-1` after its name. With `--through <update>`, the last one that you know of, it undoes nothing and
exits 3 if something was accepted or updated after it. If the agents' files were rendered by hand since that update, it does not
return them: its `notes` say so, with the command to run, as `check.sh` may fail until then.

A conflict stays a conflict on every later update until you resolve it. Merge
it by hand so that it equals the release, or declare the file yours:

```bash
./.agents/bootstrap.sh update-keep ../my-project check.sh AGENTS.md
```

`update-keep` marks the paths project-owned; updates never propose them again. It also takes a file of yours at a path
where the release has a new one.

`update-accept ../my-project <path>...` does the opposite: it installs the
release version of the named conflicts, after backing up yours, and
`update-restore` can undo it. Use it for framework internals of a legacy
install that you never customized. With `--current <digest>`, the SHA-256 of your file when you compared it (or `absent`), it
takes that one file only if it is still the same, and else exits 3 and changes nothing.

Older installations may have a filled-in `shared-context.md`. SMFF no longer ships it, so each update
reports a conflict until you decide who owns it. To keep your text and stop that conflict, run this once
from the SMFF checkout.

```bash
./.agents/bootstrap.sh update-keep ../my-project .agents/harness/context/shared-context.md
```

The project owns `.gitignore`, so updates leave it alone. If you use Cursor and want Git to ignore the
generated rules and commands, add any missing lines to the project's `.gitignore`.

```gitignore
/.cursor/rules/harness-*.mdc
/.cursor/commands/harness-*.md
```

Specs in the folders of before, `specs/<name>/`, stay where they are and are still read. The last commit of SMFF with `spec-dirs`, which renames them, is `5edc474aa7f2efa3102854c985f8b631821af35f`. In the SMFF checkout, `git worktree add --detach ../smff-old 5edc474aa7f2efa3102854c985f8b631821af35f`, and then `../smff-old/.agents/bootstrap.sh spec-dirs --root ../my-project` shows what it would do; with `--migrate`, it does it.

For a project installed before inventories existed, run
`./.agents/bootstrap.sh update-adopt ../my-project` first. It only writes the
inventory, as described above.

### An update that brings the proofs

From the version that has `.agents/lib/proofs.py`, by default a feature with a spec starts only with a recorded approval, and every feature ends only with its proofs
([the rule](workflow-contract.md#closing-with-evidence)). In a project without a team policy that already had SMFF:

- **The update itself.** Do it on the main line, commit it there, and bring that line into each open branch (`git merge <main line>`). Done in the
  branch of a feature, its files are code that the review of that feature has to look at.
- **What is `done`** is not looked at again.
- **What is in progress**: `brief` says that its start was not noted. If it has a spec, ask once who approved it and record it with `workflow-approve`. Then run
  `workflow-transition --feature-id <ID> --target in_progress` again. A blocked one does it when it comes back. It ends with the same proofs.
- **With several candidates for the main line** (`main` and `develop`, here or in `origin`), set `"proofs": {"main_line": "<branch>"}` in
  `.agents/agentic.json`, or set `HARNESS_MAIN_BRANCH`, before anything starts, ends or is integrated.

### With the generated files

`--render` renders again, after the update, each agent CLI that the project already had:

```bash
./.agents/bootstrap.sh update-plan ../my-project --render
./.agents/bootstrap.sh update-apply ../my-project --plan <digest> --render
```

The plan also names the generated files that somebody edited: the render replaces them, and its digest is only
for `--render`. A project without `.harness/generated.json` is asked with its own `<cli> --check`, which cannot tell an edit from a
manifest changed since the last render. The output of `update-apply` lists the generated files that changed, in `replaced` the
ones that held somebody's text, and in `version` whether the project's own `version` command accepts the result. The previous ones are in `generated/`, in the folder of the update, and `update-restore` returns them. A
render that fails is an update that fails, and one that you interrupt is stopped before the project is returned.

Just before each CLI, the project's own `<cli> --check` says which files its render would change. Each one is compared with the plan
and copied, and nothing else is. A CLI is refused, and the way out is to update without `--render`, when that check cannot
end, or when the render would write outside the project, through a link or into a file with another name (a hard link). The roles,
steering files and hooks that a render creates count too.

What can still be lost: an edit saved while a CLI renders, in a file that this same render writes after the copy; and what a renderer
changed by the project writes without telling its `--check`.

### Changing the modules

`--modules` changes the modules of a project (names in `docs/framework-overview.md`), with a comma between them, or `none` for the core alone:

```bash
./.agents/bootstrap.sh update-plan ../my-project --modules factory,insight --render
./.agents/bootstrap.sh update-apply ../my-project --plan <digest> --modules factory,insight --render
```

The list is the whole selection, not what is added to it. It is an update as any other, to the release of the source, and
it is undone with `update-restore`, which returns the manifest too. The plan says which modules come and leave, and its digest is only
for that list: `update-apply` needs the same `--modules`, in any order.

- **Files.** Those of a module that comes are added. Of one that leaves, only the files of SMFF that nobody changed are deleted; a
  changed one is a `conflict`, is named and stays.
- **The manifest.** In `.agents/agentic.json` only `modules` and the commands of those modules change (`factory` has `/fix`); the rest of its
  text stays as you wrote it. A command that you changed stays and is named, and so does one of yours with the name of one that comes. The list keeps
  your order.
- **A module that is needed.** When a setting that is on, or a check, needs a module that would leave, the plan is refused and names them.
  Set the setting to `false`, or change the check, and plan again.
- **No list.** A project without `modules` has every module. Asking for all of them there writes no list, so it will also get
  those of later versions; any other selection writes one, which stays when you return every module.
- An unknown or repeated name is refused, and so is `measures` without `panel`, which it needs. A manifest that is not valid JSON, that is a
  link or that has `modules` or `commands` twice is refused too.
- **What needs your eyes.** The plan and the output of `update-apply` have `notes`: a kept file of a module that leaves; a check or a hook that
  runs something of it, which is not refused; a file without which a module that stays is not complete, with the command that brings it; and,
  without `--modules`, a module that comes without its command, and one that leaves because the list does not have it, as when a release makes
  a module of files that you had: the note says what goes and the `--modules` that keeps it.

Without `--render`, the generated files of the agent CLIs stay as they were. If the update changes what they are made of, as when `factory`
(`/fix`) or `insight` (hooks) comes or leaves, or a command has a new text, they are no longer what a render writes and **`check.sh` fails**
until you render them. A note says it, in any update and in `update-accept`, with the command: `cd <project> && ./.agents/bootstrap.sh <cli>`,
once for each CLI that is rendered there.

With `--render`, a CLI that the project had stays had while its module is out: Codex has only `.codex/hooks.json`, which leaves with
`insight` and returns with it. One that you took out of `target_clis`, or that `clean` emptied, is not rendered; if `target_clis` still names it,
a note says so.

### From the panel

If the source has the module `panel`, its page (`docs/panel.md`) does the same with buttons, in one project or in several. It
runs the commands of this page and shows each one whole. What is different there:

- **The release is the last commit of the main line of the source**, never what is not committed. It is kept in
  `~/.cache/smff/releases/<commit>/release`, or in `$XDG_CACHE_HOME`, and its commands name it with `--release`. One that nobody used in a
  day is deleted, so a command that you copied may need a new plan.
- **It always uses `--render`.** Where an agent CLI was rendered, the plan first needs "Complete the plan", which runs the project's own
  `<cli> --check` and changes nothing.
- **It refuses while something is open:** an order or a full verification that runs in the project, or an unfinished update, which it lets you
  undo. It says which one. A session of an agent that seems open is only a warning. In a terminal, the commands refuse only
  for the unfinished update: look yourself for the rest.
- **Several projects go one after another.** One that fails, or that changed after its plan, stays as it was, and the next ones go on.
- **Different files**, which are the conflicts, are decided after the update, one by one, beside their difference: `update-accept` with
  `--current`, or `update-keep`. One without a choice stays as it is and is in the next plan again.
- **Undoing** uses `--id` and `--through`, so it undoes what the page showed or nothing. It never uses `--overwrite-edits`: that is for you, in a
  terminal.

### When a command goes to Rust

`on-agent` is in Rust. After an update a project with `insight` may ask for another program; if this computer has not that one, the `notes` of the plan say
the [two ways to have it](framework-overview.md#commands-in-rust). The update can go first: until then that hook writes nothing, and all else works.
Going back, with `update-restore` or to the commit before the update, returns the hook in Python, which needs no program and no Rust.
If Git ignores `.harness/installed.json` and not `.agents`, a clone or another worktree has no record and its hook writes nothing: `git add -f .harness/installed.json`, as the plan says.

"nothing was changed: ... their files change together or not at all" means that this version changes them, and you changed or kept
`.agents/bootstrap.sh`, a file of `.agents/program/`, `.agents/schemas/modules.json` or a Python that leaves. The message has the whole
command for each: `update-accept` takes the one of SMFF and leaves a copy of yours in `.harness/backups/`; `update-keep` leaves in
the project a Python that SMFF no longer runs. Then plan again. A reason "changed after it was accepted" asks for `update-accept` once more.

To take back a file that you kept, run `update-accept` with its path.

## Removing the framework from a project

```bash
./.agents/bootstrap.sh clean --all                                # in the project: generated adapters
./.agents/bootstrap.sh update-remove ../my-project                # from the source: the plan, changes nothing
./.agents/bootstrap.sh update-remove ../my-project --plan <digest>
```

Removal works from the inventory. It deletes framework-owned files that still
equal their installed baseline, the interpreter caches beside them, and the
directories that leaves empty. It keeps, and lists, every file you changed.
Project-owned files (`feature_list.json`, `.agents/agentic.json`, `DESIGN.md`,
`progress/`, your role cards) and anything the inventory does not list stay.
Removed files are backed up, and `update-restore` puts them back. A removal that fails removes nothing.

It does not unset `core.hooksPath`, change Git or branch configuration, or
delete `.harness/`.

Limits: the update does not merge file contents, does not touch Git, hooks
configuration, or, without `--render`, generated adapters, nor the manifest without `--modules`, and the backup is local to the machine
that applied it. Review `git diff` in the project before committing.
