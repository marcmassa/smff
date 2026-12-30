# Entry — refusals of its shell and Python

`B` = `.agents/bootstrap.sh`, `run` = `.agents/program/run.sh`, `take` = `.agents/lib/bootstrap-program.sh`, `opt` = `.agents/lib/optional.py`, `inv` = `.agents/lib/inventory.py`. Rules E1 to E9: `entry.md`. The shell that finds and takes the program stays in shell, with these refusals.

## `bootstrap.sh`

| Where | It refuses | Kept by |
|---|---|---|
| B:42-45 | no SHA-256 can be worked out for the launcher: names the three tools, 2 | E1 |
| B:46-49 | the launcher, `source` or the take script is not that of the inventory: `update-plan`, 2 | E2 |
| B:51-53 | in a checkout, the source is newer than its build: a warning, and it goes on | stays: it is work of who changes SMFF |
| B:54-58 | the take script is missing or broken, 2 | E1 |
| B:64-69 | the hook in Python of before is used while an update is cut | goes: E8. **After the switch** no project has it |
| B:73-101 | `on-agent` over 2 seconds is stopped with all its group | E4 |
| B:106-110 | Python is not there or is older than 3.10, 2 (`on-edit`: said, 0) | goes: R1 |
| B:116-118 | a command of a module that is not here, 2 | E7 |
| B:121-124 | an unknown format, before any command that writes | E6 |
| B:133-137, 164-169 | `update-*`, `inventory-adopt` without a folder: usage, 1 | update |
| B:141-155 | `pilot-validate`, `release-readiness` without words | goes with them |
| B:184-191, 222-230 | `export` | update |
| B:240-243 | `spec-digest` without a folder: usage, 1 | states |
| B:310-313 | `archive-log` without a file: usage, 1 | briefs |

## `run.sh`: "No program was run", all 2

| Where | It refuses | Kept by |
|---|---|---|
| run:26 | the store is not an absolute path | E1 |
| run:37 | the store is inside the project, also by a link of any folder above | E1: a project would bring its own program |
| run:56 | the store is not a folder, or is a link | E1 |
| run:59-62 | others can write in the store, in a folder above, in the program or in the project: owner, mode 700, sticky folders, and ACL of macOS, which the mode does not show | E1 |
| run:76 | `source` has no digest | E1 |
| run:84-87 | not a refusal: with `uncommitted` it says that only that checkout can build it | E1 |
| run:92 | this version is not built here | E1 |
| run:94 | the receipt is another's, or its lines do not agree: delete it | E1 |
| run:95 | the program is missing | E1 |
| run:97 | the program is a link, of another owner, with an ACL, or cannot be read | E1 |
| run:98 | the program was changed: delete it | E1 |

## `program --take`: "No program was taken", all 2

| Where | It refuses |
|---|---|
| take:14, 17 | an unknown word; one of the four is missing, twice, or without 64 digits. Says the whole order |
| take:21 | the order is for another kind of computer |
| take:24, 25 | no file; or a link, a folder, or one that cannot be read |
| take:35, 39, 55, 70, 81 | the store cannot be written: permissions or disk |
| take:42, 43 | not copied in 60 seconds; it changed while it was copied |
| take:44 | over 16 MB |
| take:45, 46 | no SHA-256; or another digest than that of the order |
| take:49, 50 | the file went away; or macOS marked it as a download: gives the order that takes the mark away, it does not do it |
| take:56 | the program does not answer in 5 seconds |
| take:57 | the disk of the store runs no program |
| take:60, 63 | it fails here; or answers another source |
| take:69 | the receipt is not a plain file of yours |
| take:76, 79, 84 | no hard links; the program that is there was changed; it was taken away meanwhile |

All stay, by E1.

## Modules: `optional.py` (in Rust in `kernel`)

| Where | It refuses | Kept by |
|---|---|---|
| opt:37, 39 | no catalogue; one of another format | E6 |
| opt:52 | no such module: says the valid ones | E7 |
| opt:63, 65, 68 | the manifest is nested too deep, not JSON (with its line; a BOM has its own words), not an object | E6 |
| opt:71-85 | `modules` is not a list, names one that is not there, repeats, or lacks one that another needs: says the valid ones | E7. Changes: `team` is said and not refused, until the update |
| opt:120 | a module asked for a Python file of another | goes: no files to load |
| opt:131, 203 | the command is of a module that is not here, 2: `export --modules`, or `update-apply --modules` | E7 |
| opt:196 | a setting is on and its module is not here, 1. `{}` inside an object counts as on; `false`, `null`, empty do not | E7: section "modules" of `check.sh` |
| opt:211 | usage | goes: no command line of its own |
| opt:222 | not a refusal: a module with part of its files is said to be not installed | E7 |

## Versions: `inventory.py` (in Rust in `kernel`)

| Where | It refuses | Kept by |
|---|---|---|
| inv:29, 35 | not `X.Y.Z` | E6 |
| inv:43 | a format that this version does not know: says which it knows | E6 |
| inv:59, 61 | the manifest is not JSON, or not an object | E6 |
| inv:70 | a path of the inventory is absolute, or has `..`, `.` or `//` | E6; nothing outside |
| inv:97 | the inventory is a link | E6 |
| inv:103, 105 | it is not JSON, or not an object | E6 |
| inv:111 | it was written by a newer SMFF: use that one | E6 |
| inv:116, 122 | `files` is not an object; one of its entries is not whole | E6 |
| inv:179 | all of them, `[FAIL] versions:`, 1 | exit changes in gates: section 5 |

## What protects without words
- **The checkout and the project:** `rs/smff/Cargo.toml` is there and the inventory is not: it is a checkout. With an inventory, it is always a project.
- **Order of the look:** folders and permissions first, then the digest, then `exec` by its name: between the two only the owner of the store can change it.
- **`on-agent`:** its own process group; standard input from nothing if it is closed or a terminal; all output closed before the first line; a signal to the shell stops the group.
- **`--take`:** only its copy counts, not the file; `umask 077`; the trial runs with an empty environment; the receipt is written last; `ln` never writes over; if refused, all that it made goes, also folders; signals wait in the last step; what a killed take left goes after a day; two takes at once do not break each other.
- **Paths:** names that end in a line break; `CDPATH`; `POSIXLY_CORRECT`; the `MACHTYPE` of the environment is not believed.
- **`main.rs`:** two units cannot serve one name; `entries.rs` gives each its class (`Gate`, `Hook`, `Other`), and a list that is not whole stops with 2.
- **Before the program:** `on-edit --reply-json` gives `{}` and 0 when the launcher refuses, and a failed `proof-run end` takes `checks.json` away. Rehearsed in `tests/test_rs_story.switch.py`; it is not in the shell yet.

## Sizes and time (read, not measured)
- The program has at most 16 MB. Its digest is worked out **in each call**, and so are those of the launcher. `on-agent` and `on-edit` pay it at each edit and turn.
- The inventory is read whole by a pattern of bash in each call: some hundreds of files, tens of KB.
- `version` reads every file of the inventory.
- Today each command starts Python two or three times before its own work. That goes.

## Doubts
1. E8 is not in `bootstrap.sh` today: update and the states look at it. In which place it goes, once for all, is of the builder of this piece.
2. Which commands count as "only read" (B:122) has 24 names, `verify` and `integrate` too, which write but look for themselves.
