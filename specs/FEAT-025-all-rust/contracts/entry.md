# Entry — crate `smff`

Who serves each command, help, versions, modules, and the shell that finds the program. Refusals: `entry.refusals.md`.

## 1. Commands
| Command | Exit | What it gives |
|---|---|---|
| `bootstrap.sh`, `help`, `-h`, `--help` | 0 | the commands of the program that runs, one line each |
| `bootstrap.sh version` | 0; 1 if a format is unknown | section 2 |
| `bootstrap.sh program --version` | 0; 2 no program | `smff <64 hex>` and nothing else: the panel and update read it |
| `bootstrap.sh program --take= --source= --target= --digest=` | 0; 2 not taken | takes a program from a file; stays in shell |
| `bootstrap.sh program <command> …` | that of the command | any command, straight. The panel and tests use it |
| an unknown word | 1 | says that it is no CLI, and which there are (setup) |
| a command of a module that is not here | 2 | which module, and both remedies |

Callers: every page and command of `.agents/`, `check.sh`, hooks of the CLIs, Git hooks of `verify`, panel, orders, create, update.

## 2. Files
- **`.agents/program/source`**: line 1, 64 hex, the digest of the source; line 2, optional, `uncommitted`.
- **Store:** `$SMFF_PROGRAMS`, or `$XDG_DATA_HOME/smff/programs`, or `~/.local/share/smff/programs`. The program is `<its SHA-256>`; its receipt `<source>.<target>`: three lines, source, target, digest. Target: `aarch64-darwin`, `x86_64-linux`…
- **`.agents/schemas/versions.json`**: `framework_version` `X.Y.Z`; `formats.{manifest,work_record,inventory}.{current,supported}`; `update_from.minimum`.
- **`.harness/installed.json`**: `format_version`, `framework_version` (`X.Y.Z` or `legacy`), `manifest_format`, `work_record_format`, `files: {path: {sha256: hex|null, ownership: framework|seed}}`. Update can add `accepted`.
- **Manifest:** `version` (not there: 1), `modules` (not there: all).
- **`.agents/schemas/modules.json`**: `format_version` 1, `on_by_default`, `modules.<name>`: `purpose, paths, settings, commands, listeners, needs`. A path with `/` at the end is a folder.
- **`version` prints** `framework X`; `<kind> format N (supported: …)` three times; `updates from X or later; …`; `installed: X — n unchanged, n modified, n missing, n uncertain`, or `installed: no .harness/installed.json (…)`.

## 3. Safety
- **E1** Only a program of this source, whole and yours, runs. If not: nothing runs, exit 2, and the message ends with the order that solves it.
- **E2** The launcher and `source` must be those of the inventory. Only a checkout of SMFF, which has no inventory, is free of it.
- **E3** A gate exits 2 without its program, and before it uses a result that was kept (R7). `brief` and the panel say the same order (D6).
- **E4** A hook never bothers. `on-agent`: silent, 0, at most 2 seconds, then all that it started is stopped. `on-run-end`: 0. `on-edit --reply-json`: `{}` and 0 (R8).
- **E5** If the end of a failed check cannot be written, because no program can run, the shell takes away the pass that was kept (`checks.json`), never through a link.
- **E6** A format that is not known stops before anything is written. Commands that only read go on.
- **E7** A module is here only if all its paths are. What the manifest asks of one that is not here is a failure, never silence.
- **E8** While an update is cut, only `update-restore`, `help`, `version`, `program` and `order --stop` work (R10, D10).
- **E9** Each name has one unit that serves it. A name with none exits 2; it never falls to another.
- **E10** `ROOT_DIR` of the environment moves `bootstrap.sh` to that project, as today; not `check.sh`, nor the runner of hooks (*gates*, G10).
- **E11** `--take` keeps the checks that it has today: the digest of the order, and those of the table. No signature.

## 4. What a person can do
See what there is, know which version is here and what was changed, have the program from `rs/build.sh` or from another computer, install with fewer modules.

## 5. What changes
| Change | Why |
|---|---|
| Python is not looked for: "SMFF needs Python 3.10" goes | R1 |
| Without the program all commands exit 2, also those that need none today. `help` too: a short text of the shell, with the order that solves it. **Exit 0 → 2** | the text is inside the program |
| While an update is cut, all but those of E8 exit 2; hooks, as E4. Today only update and the states look. **0 → 2** | R10 |
| A command that went says so in one line, and what to do: **exit 1** | it is not a word that nobody knows |
| An unknown format: **1 → 2** for `check.sh`, `verify`, `integrate`, `workflow-*`, `phase-checks` | R7: could not look |
| A module is known by its pages, tables and commands, not by Python files. Its catalogue stays with format 1 | the files go |
| `team`, `pilot-validate`, `release-readiness`, `capabilities`, and those of setup go. A manifest with `team` in `modules` is read, and said, until update takes it out | decided |
| The seven `source` of `bootstrap.sh`, `tell_agent` and `optional.py` go. At most 500 lines of shell | R1 |
