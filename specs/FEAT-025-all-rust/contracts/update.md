# Contract: update

Digests: SHA-256, hex. "The Python": SMFF at `gates-python-last`.

## 1. Commands

Run in the SMFF checkout on `<project>`; `inventory-adopt`, in the project.

| Command | Options | Output |
|---|---|---|
| `export <dest>` | `--modules a,b` or `none` | text |
| `update-plan` | `--render --modules --release <folder> --json` | text with `plan digest: <d>`; or `{from, to, actions, modules?, render?, plan_digest, notes?}` |
| `update-apply` | `--plan <d>` and those of its plan | `{applied, changed, conflicts, backup, modules?, rendered?, version?, notes?}` |
| `update-restore` | `--id --through --overwrite-edits` | `{restored, files, accepted?, notes?}` |
| `update-keep <path>…` | | `{project_owned, notes?}` |
| `update-accept <path>…` | `--release --current <d or absent>` | `{accepted, backup, notes?}` |
| `update-remove` | `--plan` | plan, or `{removed, backup, kept}` |
| `update-adopt`, `inventory-adopt <release>` | | `{created, framework_version, matched, earlier_release, uncertain}` |

Exit: 0; 1 refused, also `update-remove` with another digest; 2 bad option; 3 not as it was shown (apply, accept, restore); 130 Ctrl-C. Callers: panel (reads JSON and 3), `create` (`export`), documents.

Action: `{path, action, reason, current, new}`: add, replace, remove, forget, current, keep, conflict. `modules`: `{list, come, leave, commands: {add, take, kept: [{name, reason}]}}`. `render`: `{clis, edited: {path: state}}`. `rendered`: `{clis, changed, replaced}`. `version`: `{accepted, said}`, by the program.

## 2. Files

**`.harness/installed.json`**: `format_version`, `manifest_format`, `work_record_format` (all 1), `framework_version` (`x.y.z` or `legacy`), `files: {path: {sha256 or null, ownership: framework|seed, accepted?}}`; maybe `conflicts`, `unshipped` (those that the release no longer has), `adopted`, `removed`. A conflict keeps its entry of before.

**`.harness/backups/<id>/`**: `<to>-<12 of the plan>`, `accept-<12>`, `remove-<12>`; `-2`… if taken; undone, `.restored-<n>` after. Holds `.gitignore` (`*`), `installed.json` of before, `before/`, `after/` (made text), `generated/`, `incoming/` (conflicts), `edited/`, `journal.json`:

`{id, from, to, state: started|complete|restored, order: int, folders: [made], actions: [{path, action, before, after}], conflicts: [{path, reason}], record, modules?, clis?, snapshot?: {path: state}, generated?: [{path, before, after}], keep?: bool, keep_owners?: bool}`

State of a file: digest, null (absent), `link:<target>`, `not known`. `record`: that of `generated.json` at the end. Old journals lack `order`: they go by the date of their `.gitignore`, else of the folder.

## 3. Rules

1. **Owner.** Replaced or removed only if equal to its baseline (or `accepted`). Else a conflict: it stays. A `seed` is never touched, but the manifest with `--modules`. What a module owns is said by the release's catalogue.
2. **Plan first.** Apply plans again in its turn; another digest writes nothing. Each file is looked at just before it is written.
3. **One at a time:** `flock` on the folder `.harness`, without waiting, before the inventory is read; the Python's same lock. A disk without locks goes on.
4. **All or nothing.** Copies, journal `started`, changes, `complete`. A failure or Ctrl-C gives all back, and says what it could not.
5. **Cut** (`started`) or journal not readable: only `update-restore`, which without `--id` takes the cut one first, else the newest; one not readable is named, to mend by hand. No journal: nothing had changed.
6. **Undo** looks at all before it writes: edits, things in the way, copies, inventory. It is `started` meanwhile and can be run again. Edits stop it; `--overwrite-edits` copies them to `edited/`. A link or folder in the way is never replaced. `--id` takes what was accepted after it, leaves later `update-keep` (without `--id` they are lost: it says so), and refuses if another update is later.
7. **Links** are never followed, nor paths not plain. Files are whole: temporary beside, fsync, rename; the mode goes with the copy.
8. **Export** replaces nothing: if something is in the way, all is named and nothing written. `README.md` stays; `.gitignore` gets the lines it lacks. Never inside the source.
9. **Manifest:** only `modules` and their commands change; every other byte stays.
10. **Versions:** no downgrade, none under the minimum (stays 0.9.0), no unknown format.
11. **Render:** what it may touch is compared and copied before; none through a link, a hard link or outside.
12. **R9**, in the plan and again before writing.
13. **Theirs beside** (the owner, 2026-12-30). A `check.sh` or `.githooks/pre-commit` that `update-accept` named stays as `<name>.yours`, or `.yours-2`… if taken, with its bytes and mode, as an `add` of the plan and its journal. Undoing takes it away; one that somebody changed stays and is said (the Python asks for `--overwrite-edits`).

**Way back.** The program undoes journals of the Python, also cut, and the Python those of the program: names, meanings and lock above do not change; fields can be added. Traps:
- Once the inventory says a version above 0.9.0, the Python refuses `--id`, also from its panel. The plain one works, a step each time (tried). **The texts recommend it:** until `restored` is the update and no `accept-`, not once more (it undoes an older one); then `update-keep` again.
- A journal with `keep: true` makes it refuse too (tried). The program reads `keep`, but **never writes `keep: true`**, nor leaves it in an old one that it goes on with, but `keep_owners`.

## 4. A person can

Install; plan, apply, undo, also an old one; keep theirs or take SMFF's; change modules; adopt; take SMFF away and back.

## 5. Changes

1. **Order of writes.** Today: files, launcher, inventory, catalogue, removals. Now `bootstrap.sh` and `check.sh` first, removals last; undoing, removals, the rest, the inventory, and those two last. Old entries do not look at the journal (R10).
   (review, 2026-12-30) The program goes before the entries and leaves after them, and `.githooks/pre-commit` is one of the entries: else a cut update could not stop an order (D10), and let a commit pass. Limit of R10, only between a version in Python and this one: with the old entries in place (before they are replaced, or once they are back) their gates still answer, as that Python does not look at the journal. All that they use is whole then. From one version in Rust to another there is no such moment.
2. **Its own render** cannot use the project's entries, which refuse while `started`. The program renders by itself; the project's `<cli> --check` and `version` are not run. `update-plan` names a renderer changed by hand: it will not be used.
3. **The set** takes the place of the rule for `on-agent`. `update-accept` of one shows all, by one digest, and writes none: they are noted as `accepted`, and `update-apply` changes them together.
   A project with a `check.sh` or a `pre-commit` of its own can go on, with that yes in it: the texts say where theirs is, how to add its checks to `quality_checks`, and what in it goes (the owner, 2026-12-30).
4. TERM and HUP give back, as Ctrl-C, if not ignored at the start. Today they leave it cut.
5. New refusals, exit 1: R9. New notes: R18, R9 (`python3 .githooks/pre-commit` in CI, hooks with `spec_paths.py`: *gates* 5).
6. `reason` is free, but the panel reads `deleted locally`, `symlink in path`, `parent is not a directory`, `not a regular file`, and `module ` at the start.

**Sizes.** Some 180 files. Slow: the export, 3.4 s of a plan of 3.6; `update-adopt` runs Git for each file.
