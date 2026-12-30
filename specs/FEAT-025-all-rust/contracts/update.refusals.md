# Refusals: update

"C n": rule n of section 3 of `update.md`; "Ch n": change n of section 5. Files are in `.agents/lib/`, but `render_*.py` in `.agents/adapters/_common/`. Each row ends with exit 1, if it does not say another. `update.py:307` prints them.

## `update.py`

| Line | Refused | Kept by |
|---|---|---|
| 77, 164 | the project has no inventory | C2: says `update-adopt` |
| 80 | the release has none | C2 |
| 85 | lower version than the project's | C10 |
| 87 | older than the minimum | C10 |
| 88, 165 | an update is not finished | C5 |
| 97 | a file of the release is a link or no file | C7 |
| 137 | another digest (exit 3) | C2 |
| 140 | a file of those that change together was changed or kept | C12, Ch 3 |
| 169 | keep: neither in the inventory nor a conflict | C1 |
| 185 | `--current` with several files | C2 |
| 194 | accept: not a conflict nor a kept file of SMFF, or the release lacks it | C1 |
| 196 | accept: not as shown (exit 3) | C2 |
| 198 | accept: link, folder or below one | C7 |
| 201 | accept without a path | C2 |
| 238 | the export failed: its last 500 characters | C8 |
| 260, 262, 264 | an option of another command | section 1 |
| 268 | no such folder | section 1 |
| 273 | undoing failed on the disk: some files are back, run it again | C6 |
| 299 | apply without `--plan` | C2 |
| 315, 326 | Ctrl-C: gives back, 130; not once it is whole | C4, Ch 4 |

## `update_journal.py`

| Line | Refused | Kept by |
|---|---|---|
| 39, 47, 50 | journal below a link, not JSON, with a path not plain, or a state or order that no update writes | C5: says how to mend by hand |
| 59 | a file changed while it was copied | C2 |
| 66 | changed since the plan | C2 |
| 70 | the release's file has not the digest that its inventory says | C2: also in the program |
| 88 | no `.harness` | C2 |
| 90 | `.harness` is a link or no folder | C7 |
| 95 | another update runs | C3 |
| 129 | not finished | C5 |
| 150 | `.harness/backups` is or has a link | C7 |
| 193 | something failed; what was given back | C4 |
| 202 | giving back failed too, or was stopped: where the copies are | C4, C5 |
| 213, 220 | nothing to undo | C6 |
| 218 | no such update | C6 |
| 222 | something is later than `--through` (exit 3) | C6 |
| 228 | a later update that is not an accept | C6 |
| 290 | the copy of an edit cannot be written | C6: before any change |
| 292 | a link or folder in the way | C6 |
| 294 | edited afterwards | C6 |
| 298 | a copy is gone or changed | C6 |
| 306 | changed while undoing | C6 |
| 341, 345, 347 | the inventory of before cannot be used, or has an unknown owner | C6 |

## `update_modules.py`, `optional.py`, `update_text.py`

| Line | Refused | Kept by |
|---|---|---|
| modules 31 | the release lacks files of a module that the project selects | C1: an absence is not an order to delete |
| modules 139 | manifest below a link or no file | C7, C9 |
| modules 141 | no manifest | C9 |
| modules 157 | a setting that is on, or a check, needs a module that would leave | C9 |
| modules 202 | `modules` or `commands` twice | C9 |
| modules 220 | `commands` is not a list | C9 |
| optional 37, 39 | catalogue missing or of another format | C10 |
| optional 63, 65, 68 | manifest nested too deep, not JSON, with a BOM, or no object | C9 |
| optional 85 | list: unknown, repeated or without what it needs | C1 |
| optional 203 | (exit 2) command of a module that is not here | entry |
| text 98 | the ones that change together: which, why, and an order for each | C12, Ch 3: the text for `on-agent` goes, as there is no half Python |

## `update_render.py`

| Line | Refused | Kept by |
|---|---|---|
| 61 | the project's bootstrap prints over 8 MB | goes: it is not run (Ch 2) |
| 96, 150 | a path outside the project | C11 |
| 156 | a link, below one, or a hard link: says to update without `--render` | C11 |
| 254 | `--check` could not end | goes: not run. A manifest that cannot be rendered is refused before any change |
| 260 | a generated file changed after the plan | C2, C11 |
| 278 | a render failed | C4 |

## `install_record.py`, `inventory.py`, `removal.py`

| Line | Refused | Kept by |
|---|---|---|
| record 47 | `.harness` or its inventory is a link | C7 |
| record 56, 76 | there is one already | C1: written once |
| record 79 | the folder is no release | C2 |
| record 82 | `legacy_adoption` is off | stays: `versions.json` says it |
| record 100 | no file is as in the release: not a project of SMFF | C1 |
| inventory 29, 35 | version not `x.y.z` | C10 |
| inventory 43 | unknown format | C10 |
| inventory 59, 61 | manifest not JSON or no object | C9, C10 |
| inventory 70 | path absolute, with `..`, `\`, `./` or `//` | C7 |
| inventory 97 | a link | C7 |
| inventory 103, 105, 116, 122 | not JSON, not an object, an entry with a wrong digest or owner | C10 |
| inventory 111 | written by a newer version | C10; see "Way back" |
| removal 26 | no inventory | C2 |
| removal 27 | not finished | C5 |
| removal 53 | another digest: stays exit 1, not 3 | C2 |

## `export`

| Line | Refused | Kept by |
|---|---|---|
| bootstrap.sh 185 | bad words: usage (exit 1) | section 1 |
| bootstrap.sh 122 | the checkout's own manifest or inventory has a format that is not known | C10 |
| bootstrap.sh 134, 167 | no project, or no release: usage (exit 1) | section 1 |
| bootstrap.sh 223 | the digest of `rs/` cannot be worked out | stays: a project must ask for a known program |
| export 25 | a module is not whole in this checkout | C1, C8 |
| export 40 | not a copy that export has just made | goes as a check: it is one program, with no step to call alone |
| render_export 85 | the place of the build is not empty | goes: same |
| render_export 106 | the source lacks files: names them | C8 |
| render_export 129 | a copy failed | C8 |
| render_install 30 | inside the source, compared as folders and not by name | C8 |
| render_install 32, 34 | no parent, or not a folder | C8 |
| render_install 79, 81, 84, 86 | `.gitignore`: link, not readable, not text, not writable | C8 |
| render_install 95, 99, 101, 122 | in the way: folder for file and the reverse, the same name in other case, another repository or submodule | C8 |
| render_install 113 | no permission in a folder | C8 |
| render_install 162, 186, 230 | stopped by a signal, or no room | C8: takes away what it made |
| render_install 222 | what is in the way, all of it | C8 |
| render_install 239 | what could not be taken away | C8 |

## What protects without words

- **Turn:** `flock` on the descriptor of `.harness`, opened without following a link (`update_journal.py:86`), freed for all that inherited it (101). `export` locks its destination, and waits (`render_install.py:219`).
- **Order in apply:** `.gitignore` of the copy, inventory, `before`, `after`, `incoming`, journal; only then the project (161 to 173). A folder without a journal is deleted when its name is needed (137). Then `rank` (`update_files.py:14`; changes, Ch 1), the renders, `complete`.
- **Order in undo:** all checks, all the journals as `started`, files, cut temporaries, folders that it made and are empty, the inventory, and last each journal as `restored` with its new name, newest first (301 to 331). The record of the renders is the last file (276): it says what a render wrote.
- **Which one is undone** (223): without `--id`, the oldest `started`, also if others are newer; then all from it on, if only `accept-` follow.
- **`keep`** is written in the journal of the oldest one that is undone, before the first change, so that running it again goes on the same way (299). The program does it with `keep_owners`, and takes `keep` out of each journal that it writes again. If the Python ends that undo, later `update-keep` are lost, and no file is.
- **Undo skips** what is already as before (279): that is why it can be run again.
- **The order number** goes into old journals before they are undone (229), as their dates change.
- **What was copied is compared** with what was seen (58).
- **Render:** the snapshot is in the journal before each CLI (267). A file that nobody can explain is `not known`: undo leaves it and names it (324). An edit of a file already generated is copied to `generated/`. `clean_cut` deletes only `.render-<16 hex>.tmp`.
- **Inventory after apply** (`update_files.py:26`): new entries only for what was written or is the same; a conflict or a kept one keeps its own, never the new digest; the manifest stays the project's. `update-accept` does not change `framework_version`.
- **`accepted`** (`update.py:209`): entry with `sha256: null` and the digest that the person's file had. `update-apply` replaces it, with a copy, only if it still has it. Today it is only for the catalogue; now for each file of the set, or an accept would leave half of it (Ch 3).
- **Signals:** one ignored at the start stays ignored (`update.py:319`, `render_install.py:232`). After `complete` none changes the end: 0, and what was done is said.
- **Files:** temporary `<name>.harness-update`, made with `x`; one that a killed process left is deleted first, never through a link (`update_files.py:88`). fsync of the file before the rename; none of the folder.
- **Names with a line break** or controls are escaped in the plan (`shown`, 40), so that no line is false.
- **Export:** each file is made with `O_EXCL` and `O_NOFOLLOW`, from descriptors of its folders (132 to 172); free room is looked at first; signals are only noted while it cleans; it writes `.gitignore` in one append, or cuts it back.
- **Export, content:** `uncommitted` goes after the source digest if `rs/` has changes; synced skills, `specs/` of the source and its progress do not travel; the lines `/specs/` and `/.agents/program/source` leave `.gitignore`.
- **Git** runs without `GIT_*` and without fsmonitor (`update_text.py:78`).
- **Removal, order:** `bootstrap.sh` and `check.sh` go first here too, and come back last. It deletes the folders that it left empty, with a `__pycache__` alone in them, never through a link.
- **Removal** deletes the record of renders too, so that a later install does not take the team's files for generated (`removal.py:56`), and never `.harness`. The journal says `to: removed`.
- **Adoption and export** write the inventory straight, without turn (`install_record.py:54`): in the program, whole and in its turn. A README or `.gitignore` that stays leaves the inventory (`render_install.py:224`).
- **Adoption** knows earlier texts by Git's history of the checkout; if that cannot be read, it knows none, and more is uncertain (`update.py:228`).
- **Processes:** the project's bootstrap ran in its own group, killed whole on a stop, 5 seconds at most; nothing on its input. Goes with Ch 2. Question to the launcher: 10 s.
- **Sizes:** 8 MB of output, 1 MB of a file where a mark is looked for. The inventory, journals and files have **no** limit today.

## Notes that stay

They stop nothing, are not in the digest of the plan, and each says what to run. Without them a person loses something unseen:
- Git ignores the inventory and not `.agents`: a clone has no record of the install (`update_text.py:77`).
- A module leaves because the list has not got it, and how to keep it; a setting, check or hook of the manifest that uses it, or a file or command that goes; modules that arrive because there is no list; a command that only `--modules` adds (`update_modules.py:51`).
- A module is not complete: a file deleted here, or kept and not here (also after accept).
- A file kept by `update-keep` stays though its module leaves; one that is kept and is not here comes with no update (`update.py:175`).
- The generated files are not rendered again: `check.sh` would fail (`update_render.py:210`); a CLI that `clean` emptied is not rendered.
- After undoing: somebody rendered since (`update_journal.py:240`).

## Decided

1. The project's `<cli> --check` and `version` are not run. `update-plan` names each file of `.agents/adapters/` that is not as SMFF left it, and says that it will not be used.
2. `update-remove` with another digest: exit 1.
3. `unrecorded` and `recorded_by` (`update_text.py`), why `on-agent` writes nothing, stay: the panel calls them. They run the launcher of this SMFF, 5 s at most, never the project's.
4. `release-readiness`, `pilot-validate` and `capabilities` go with `fleet`; `workflow_updates.py` is of `team`.

## To ask

- A Python file that goes and that a person changed is of the set, and there is nothing to accept. Today `update-keep` leaves it there, unused, and the update goes on. By the words of R9 a kept file stops it: then there would be no way out. This contract supposes that for a file that goes, `update-keep` is enough.

## Not checked

- Undoing by the old Python a journal left by a program that does not exist yet: only a journal of the Python, with the version of the inventory raised by hand, was tried.
- While the **old** Python undoes and is cut, `bootstrap.sh` is back before other files, and it does not look at the journal. That small time stays open; running it again ends it.
- A change of mode alone is not seen by any plan: only the content counts.
