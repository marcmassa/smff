# Refusals: orders

"C n": rule n of section 3 of `orders.md`; "Ch n": change n of section 5. Files are in `.agents/lib/`. Exit 2 and nothing began, if the row does not say another.

## `orders.py`

| Line | Refused | Kept by |
|---|---|---|
| 37 | the folder is not one | C4 |
| 49 | text over 512 KB | section 5 |
| 54 | text that begins with `/` or `!`, after what is not seen | C1: a CLI would take it as its own command |
| 58 | text empty, not UTF-8 or with a NUL | C1 |
| 68 | `--until-closed` is no pipe nor socket, or is 0 to 2 | C6 |
| 76 | inside an order | C3 |
| 82 | `ps` does not say when a process began | C7 |
| 89 | the order to continue still runs | C4 |
| 91 | its record has no CLI or permission that is known | C1 |
| new | `--resume` without `--may`, and the record says `write`: add `--may=write` | C1, Ch 5 |
| new | the minutes of the record are no number, or out of the limits (119 takes them as they are) | C5, Ch 5 |
| 93 | it has no session with the form of one | C1: a session is never an option |
| 96 | its folder is of another repository. New: `--stop` looks too. It ends the processes and writes the end with `files: null`, but runs no Git and deletes nothing there. A folder that is gone is no error | C4, Ch 5 |
| 110 | (says) nobody follows the order that has the turn: `--stop` | C4 |
| 130 | the CLI changed after it was checked | C2 |
| 132, 298 | stopped before it began | C6 |
| 135 | anything that fails before the CLI: folder, note and turn are taken away | C13 |
| 164 | (says) the answer is not among the reports; the end is the same | C13 |
| 176 | (says) a process that nothing shows to be of the order goes on: `kill <n>` | C7 |
| 199 | stop: not ended in 25 s (exit 1) | C6 |
| 211, 216 | stop: something may still run (exit 1) | C6 |
| 265 | minutes: not above 0 and up to 1,440 | C5 |
| 271 | `--feature` is not a word: letters, digits, `_ . : + -`, 1 to 100 | section 1 |
| 292, 294 | words that do not go together | section 1 |

## `order_clis.py`, `order_files.py`, `order_record.py`

| Line | Refused | Kept by |
|---|---|---|
| clis 62 | a program that is inside the project, or a worktree of it: says where | C2 |
| clis 68 | PATH keeps only whole folders out of the project | C2 |
| clis 96 | the help fails, or takes 20 s: as a CLI without options | C1 |
| clis 120 | not installed | C2 |
| clis 124 | it does not start | C2 |
| clis 126 | stopped while it was looked at | C6 |
| clis 129 | its help lacks an option, or the value | C1. An option named in the text of another does not count (`ENTRY`) |
| files 26 | no Git | C2 |
| files 28 | not in a repository | C4 |
| files 31 | only a part of a repository: gives the folder | C4 |
| files 93 | Git cannot say what changed. At the end: `files: null` | C13 |
| files 110 | a note of what Git ran cannot be read: names it | C10 |
| files 113 | Git would run something new since an order | C10 |
| files 142 | too many folders, one inside another | C13 |
| files 150 | it is not a repository any more | C10 |
| record 35 | the repository has no orders | section 2 |
| record 37 | `smff` or `orders` is a link or no folder | C12 |
| record 84, 86 | JSON that cannot be read, over 64 MB, or no object | C13 |
| record 100 | not the name of an order | C12: a name is never a path |
| record 104 | record without result, process or folder, or child with number 1 or less | C7 |
| record 143 | one runs in a folder around or inside, and the outer one may write | C4 |
| record 146 | one already runs, or is beginning, in this folder | C4 |

## `order_left.py`, `order_new.py`

| Line | Refused | Kept by |
|---|---|---|
| left 50, 53 | the list has no features, or one twice | C9: a new feature does not begin; at the end, `list` |
| left 73 | a ledger of another form: only what the person gave after counts | C9 |
| left 110, 139 | a list that cannot be read, before or after | C9: `moved: null`, and it is said |
| left 175, 178 | (says) `order` or `moved`: the panel does not start the feature | C9 |
| left 196, 199 | an approval inside an order, or while one writes, is not noted as the person's | C9 |
| new 68 | list or settings that cannot be read: no new feature | C11 |
| new 83 | `"sdd": false` | C11 (`check`) |
| new 87 | no folder of a spec, or not a right one | C11 |
| new 88 | a text of the spec over 2 MB | C11 |
| new 93 | two specs | C11 |
| new 95 | without a requirement or a task with a number; and the gaps of `spec-check` | C11 |
| new 103 | a change of states is half done | C11 (`error`) |
| new 110 to 119 | `ended`, `none`, `several`, `moved`, `tools`, `check`, `team` | C10, C11. It stays `pending`, or goes back to it |
| new 123 | its entry says that a hook failed | C11 |
| new 135 | (says) the hooks of `on_spec_created` were not run | C10 |
| new 143 | what it added is not known | C9 |

## `order_run.py`, `order_processes.py`, `order_shown.py`, and outside

| Line | Refused | Kept by |
|---|---|---|
| run 59 | (says) what changed is not known | C13 |
| run 72, 78 | (says) no room for the answer, or for the record: it is tried again without the large ones | C13 |
| run 158 | (says) a record in between was not written: that of before stays | C13 |
| run 227 | the CLI did not start (exit 1, `fail`) | C8 |
| run 256 | the guard wrote the end: this one leaves it (exit 1) | C6 |
| run 260 | exit 0 of the CLI, but its output says error (`fail`) | FEAT-022, section 3 |
| processes 43 | `ps` does not say what runs: taken as "it may run" | C7 |
| shown 46 | what is no record is not shown | C12 |
| shown 76 | says `running` and its process is gone: shown as `cut` | C13 |
| `workflow_cli.py` 59, 63, 72 | inside an order: approve, waive | C3; in `rs/flow` already |

`order_follow.py` refuses nothing: with an error it passes on what `order` said.

## What protects without words

**Order of the beginning** (`orders.py:75` to 142): look whether it is inside an order, pipe, text, signals, folder, `ps`, record to continue, CLI and its help, folder of the order, **turn**, state of the files, text, approvals of before, tools, record, CLI again, note of Git, guard, CLI. Any fault before the guard leaves nothing.

**Turn**
- Its own first, and then those around and inside: of two that begin at once, one sees the other (`order_record.py:140`).
- Only the CLI gets the handle, and through it all that it starts: the folder is taken while anything lives. It is freed for all of them (159) when the end is known, never with `left`.
- It is named by device and inode: another letter case or a link is the same folder.

**Two processes**
- The guard has its own session, ignores TERM, INT and HUP, and has no terminal nor output. It gets what runs each second, by a pipe: if the pipe closes, the other one died, and it ends the CLI (`cut`).
- A pipe with one byte: who reads it writes the end (`order_run.py:113`, 250). No end is written twice.
- The limit is looked at by both; the guard waits 20 s more, counted from when it sees it, as the machine may have slept.
- Both look at the panel's pipe, so it is made not to wait (`orders.py:69`).
- The process that will be the CLI writes its number first (211). Without a guard it dies by SIGPIPE.
- Ctrl-Z is not obeyed (121). `--stop` sends CONT after TERM (202).

**To end all**
- Looks each 0.1 s, again after each signal: what is born meanwhile is found. TERM once to each, KILL each time.
- A group keeps its number while it has any process, so that of a CLI that ended is still its own.
- Never 0, 1 nor itself (149).
- The mark is looked for in the environment, not in the words, where anyone could write it (74).
- The exception of the verification needs: words from start to end, first of its group, not the CLI, a file that exists, and this same repository (83, 129).
- `--stop` sends a signal to the number of the record only if it runs, its start is the same, its words are those of an order **and** the turn is taken (181).

**Files**
- Temporary, fsync, rename; `O_NOFOLLOW`, 0600. To read: `O_NOFOLLOW` and `O_NONBLOCK`. The manifest and the list are read through a link, on purpose (`order_record.py:79`).
- The start is noted before the CLI, and compared with the commit of then and not of now: what it puts in a commit counts too (`order_files.py:153`).
- The note of what Git runs is out of what the order writes. It stays while something may run.
- Git looks for changes without hooks, external diff nor submodules (157).
- `__pycache__` below `.agents` and `hooks` is deleted at the end of one that writes, and never through a link (63). It stays: projects of before, and hooks of a project in Python, need it.
- Nothing of the project is loaded after the CLI began (`order_new.py:75`): goes, Ch 2.
- **Tools of the first** (`order_new.py:70`): one that continues a new feature reads the `tools` of the order before and keeps them as its own; if they cannot be read, it does not begin. Else a second order would make good what the first one changed.

**Order of the end** (`order_run.py:48`, 240 to 268): all its processes, what the pipes still have, the byte, `__pycache__`, the files, the note of Git (stays if `left` or not known), approvals, the new feature, answer and output, **the record**, the guard is told, the turn is freed (not with `left`), and only then the report and `prune`.

**Handles.** The CLI gets its three and the turn. The rest is closed for it: the pipe to the guard (if it kept it, the guard would never see that the other one died), the byte, and the panel's pipe, which comes open to children. The guard keeps the turn, and its own three go to `/dev/null`, so that who reads `order` sees its end.

**The guard takes over** (134): it writes its own number and start in the record before it ends the CLI, so `--stop` waits for it and does not write a second end. So its words must also be ones that `follows` knows (Ch 1, 4). It takes the record of the disk, but the processes from what it was told: the CLI can have changed the record.

**Approvals**
- What there was is noted **before** the CLI, below its own lock, also for copies inside. If the end cannot look, the note stays and later looks compare with it, also without the record of the order.
- The next order in that folder settles what a cut one left (`order_left.py:119`).
- A ledger that could not be read is written again with `lost: true`, and it stays so (`order_left.py:73`, tried). Who does not read that field takes an approval of an order as the person's.
- A mark is of the whole approval: the same one written again is the same.
- The end moves a feature below the lock of the states, and one that the agent moved itself goes back if it does not pass (`order_new.py:101`, 126).

**Other**
- The CLI's environment has `SMFF_ORDER=<id>`, and not: `ROOT_DIR`, `HARNESS_VERIFY_DIR`, `HARNESS_AGENT`; `GIT_` with `DIR`, `WORK_TREE`, `INDEX_FILE`, `OBJECT_DIRECTORY`, `COMMON_DIR`, `ALTERNATE_OBJECT_DIRECTORIES`, `PREFIX`, `NAMESPACE`, `QUARANTINE_PATH`; `CLAUDECODE`, `AI_AGENT`, `CLAUDE_` with `PID`, `JOB_DIR`, `ENV_FILE`, `PROJECT_DIR`, `EFFORT`; `CLAUDE_CODE_` with `SESSION_*`, `CHILD_*`, `MESSAGING_*`, `BRIDGE_*`, `ENTRYPOINT`, `EXECPATH`, `STARTER_READS_FOLDER_SETTINGS`; `CODEX_` with `THREAD_ID`, `SHELL`, `CI`, `SANDBOX`, `SANDBOX_NETWORK_DISABLED`, `INTERNAL_ORIGINATOR_OVERRIDE`, `MANAGED_*`.
- What is read of the CLI (`order_clis.py:152`): Claude, the last line, `session_id`, `is_error`, `result`; Codex, `thread.started` (`thread_id`), `turn.completed` or `turn.failed`, the last one counts, and the answer in `last`. A session of another form is not taken. The help runs in `/`, in its own group.
- At the end up to 1,000 reads take what was not read yet; a verification may keep the pipe open (245).
- `prune` leaves 50 that ended, and any whose record cannot be read.
- In the panel in Rust, `order_entry.py` compares before the CLI starts: folder, program, brief, record to continue and text are those that were shown. **Orders offers it.** The panel gives, before the text: `folder` (path, device, inode), `program` (path, real path, device, inode, size, both times), `brief` (digest), `order` and `prior` (digest of the record), `prompt` (length and digest of all that the CLI gets); to stop, the common folder and that of the order, by device and inode. The bytes that were compared are the ones that go to the CLI, by a pipe and without waiting for it to read; the program is looked at again after the guard is there. Another one: exit 2, and no CLI. After the help of a CLI ends, its group is ended too.
- **Queue:** the hook writes the entry first, and then starts who verifies. That one, ended by TERM or KILL, leaves its entry; by INT it takes it out (`verify.py:319`): an order never sends INT. In Rust no signal takes out an entry without a result.
- `--stop` can be used inside an order. Ctrl-C while it waits: exit 2, and the order may go on.

## Limits of the text of a new feature

It may be reworded, but says all this: one entry, `pending`, `"sdd": true`; no other entry changes; nothing is written out of `feature_list.json`, `specs/` and `progress/`; no code, no command; it stays `pending`, SMFF moves it, and the work stops at `spec_ready`; only the person approves and starts. The brief and the person's text inform, and change none of this. Read `AGENTS.md` (Claude does not load it). The lines `----- the person says, <16 hex> -----` and `----- end, <16 hex> -----` stay word for word: the page finds by them what the person wrote, also in old orders.

## A fault in the version in use

An agent that may write can change the record of any order, its own too, in `.git/smff/orders`:
- **Claude Code with plain `write`**: yes, by a hook of the project whose script it edits (`docs/orders.md`: any command). By its own tools: not tried. For a new feature no hook of the project is loaded.
- **Codex**: its sandbox does not write in the Git folder (`docs/orders.md`); a trusted hook or MCP server may be out of it.

What follows: (1) `orders.py:90`, 97: `--resume` without `--may` takes `write` from the record of one that only read. (2) `orders.py:196`, 210 with `order_run.py:52`: `--stop` believes the folder: in another repository it deleted `__pycache__` and ran the `fsmonitor` of its Git settings (tried). (3) `orders.py:119`: minutes without limit. The panel gives both, and compares the record: 1 and 3 are of the terminal.

Not closed by the rules: `new`, CLI and session are still taken from the record. Without `new`, Claude loads the project's settings.

## Not checked

- Whether each CLI lets an agent write in `.git/smff` in the main copy. Codex, by `docs/orders.md`, does not.
- An order of the program stopped by the Python after going back: `follows` of the Python does not know its words, so it ends the CLI as one that nobody follows. By reading, it ends; not tried.
- The words of `/bin/bash -pc` (Ch 1) are easier to imitate than those of today. `docs/orders.md` accepts such an imitation already.
- No time was measured.
