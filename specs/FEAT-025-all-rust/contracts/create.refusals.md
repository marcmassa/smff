# Create — refusals of its Python and shell

Files of `.agents/lib/`: `C`=`create.py`, `F`=`create_files.py`, `K`=`panel_look.py`. Rules C1 to C10: `create.md`. The word is what the panel reads: **words do not change**. "E": exit 1 with the reason; the rest are 2, but `changed`, 3.

## Refusals that stay

| Where | Word | It refuses | Rule |
|---|---|---|---|
| K:56, 73 | `text` | a path that is not valid text | C1 |
| K:26-30 | `empty`, `relative`, `windows` | no path; not from `/` or `~/`; a Windows path | C1 |
| F:71 | `source` | this SMFF is not the copy that makes projects | C1 |
| F:74 | `name` | over 100 bytes; not seen; `/ \ : * ? " < > \|`; begins with `.`, `-`, `~`; ends in a dot or a space; a device name of Windows | C1 |
| F:80, 93 | `gone` | the folder that would hold it is not there, or its disk fails | C1 |
| F:82, 92 | `closed` | no permission to read, write or enter | C1 |
| F:84 | `begun` | a creation is there already | C1 |
| F:87 | `inside` | in a repository, a project or SMFF, at any level above | C1 |
| F:89 | `taken` | a link, a file or a folder with something | C1 |
| F:90 | `full` | less than 50 MB free | limits |
| C:76 | the same | `--folder` looks again, and does not trust `--look` | C1 |
| C:80 | `words` | none, over 40,000 bytes, a NUL, or not UTF-8 | limits |
| C:64 | E | a command failed: its text, with what is not seen by number | C9 |
| C:93 | E | `git init` failed: nothing is left | C1 |
| C:100 | `taken` | somebody took the place meanwhile | C1 |
| F:140 | E | it was not begun with `create`, or its record is damaged. Told as one: say which | C3 |
| C:162-167 | — | `--step` of one that fails: `why` in its line, the others go on; `never` only if there is no record | section 1 |
| C:150 | `begins` | the set up began: no order | C6 |
| C:186 | `own`, `over` | it was handed over; it is ready already | C3 |
| C:197 | `by` | a name that is empty, long, not seen, in several lines, with `< >`, or that begins with no letter or digit | C2 |
| C:200 | `strange` | something nobody expects | C4 |
| C:200 | `signed` | the page has a signature that is not of `--agree` | C2 |
| C:200 | `step` | it is not time to sign | C3 |
| C:204 | `changed` | the page is not the one that was read: **3** | C2 |
| C:240 | `version` | this SMFF does not make the same files. Now `--finish` too, also when the set up began; its text names `--own` and to create again | C10, C12 |
| new | `order` | `--agree` inside an order | C2 |
| new | usage; 2 | `--order` without `--step`, or with several folders; there is no order now | section 1 |
| C:254 | `strange` | something appeared during the set up | C4 |
| C:256 | `moved` | a file changed during the set up | C5 |
| C:263 | `moved`, `strange` | a file is another when it is copied | C5 |
| C:273 | `lost` | the copy is a link | C8 |
| C:277 | `lost` | the copy is not what was noted | C6 |
| C:296 | E | `git init` in the copy failed | C5 |
| C:298-303 | E | set up, `check.sh` or `init --pending` fails: the project is as it was | C5 |
| C:308 | E | the set up took out files of SMFF or changed a document | C5 |
| C:320 | `strange`, `step` | it is not time to finish | C3, C4 |
| C:322 | `clis` | it began with other agent programs | C6 |
| C:329 | `moved` | a file changed before its turn: not written over | C5 |
| C:331 | E | something that is no plain file is in the place of a new one | C5 |
| C:337 | `moved`, `strange` | at the end the project is not what it has to be: not `over` | C5 |
| C:366 | usage | two commands, or options of another | section 1 |
| C:373-377 | E, 130 | any other error; an interruption | section 1 |
| F:160-169 | none | a link in the path, a pipe, a device, over 8 MB: as if it had no content, so it is strange or `moved` | C8 |
| F:196-213 | `strange` | `changed`, `gone`, `new`, `git`: hidden files, `hooks/`, executables, `AGENTS.md`, `CLAUDE.md` and such at any level, any kind that is not a plain text or image | C4 |
| F:269-284 | `faults` | the feature list: `json`, `rules`, `project`, `features`, or of a feature `id`, `name`, `status` (not pending), `approval` (it has one), `agent` | C3 |
| `bootstrap.sh` | E | the module `create` is not installed, or files of SMFF are not those of its inventory | entry |

`home`, `root` and `file` of K are never given by `create`: it calls only `written` of K (F:69), not `place`. They are of the panel.

## Refusals that go

| Where | Why |
|---|---|
| `bootstrap.sh`, no Python 3.10 | no Python is left |
| `order_files.py:63-82`, called by C:336: compiled Python that cannot be deleted stops `--finish` | nothing compiles Python; one that is found is strange, C4 |

## What protects without words

- **Signals** INT, TERM and HUP wait while the folder beside is made, until it can be taken away; then they end the command and it is deleted.
- **Lock** on the folder beside while it is made: that is how `left` knows which ones nobody has. A disk without locks: goes on.
- **Turn** of the orders (`.git/smff/orders/.turn-…`), with the name `create`, for agree, own, mend and finish. Its handle goes to the children: a check that outlives the command keeps it. It is freed at the end.
- **Order of writes, `--folder`:** export, `git init`, record, sync of the disk, rename, list. If the list fails, the project is there and `begun` says how to go on.
- **Order, `--agree`:** the record with the digest of the new page, then the page. A cut leaves a page that can be signed again.
- **Order, `--finish`:** the record with `will` before the first file; each file whole, by `.git/smff/put` and a rename; all is looked at again; then `over`; then the copy is deleted. Repeating skips what is done.
- **Order, `--mend`:** SMFF is made again and all digests looked at before the first change; the old file is moved aside before the new one goes in.
- **Two reads:** the digest of the page is taken again with the turn held, and the page that is written is made from those bytes.
- **Opened without links**, each folder from the one above; no pipe is waited for; names from the record cannot leave the project.
- **A clean Git** in the copy: `git init` with an empty template; a `.git` at any level of the copy is deleted before, so no settings nor hooks of the project act.
- **Git settings and hooks** of the project are compared with those of the day it was made.
- **`PATH`** without folders of the project, also through a link, and without relative ones.
- **Children:** from `/`, stdin closed, no `GIT_*`, none of the variables of a check that is running. No time limit of its own: the panel puts it.
- **Permissions:** folders of work 0700; record 0600.
- **`--step`** uses one thread for each folder: a disk that does not answer does not stop the lines of the others, but the command waits for it.
- **Signature:** the end of the line (`\r`) stays; the digest of what was `written` goes to the record, so that `old` tells that the rest was written for the page of before.
- **Text shown** has what is not seen by number; `hidden` counts it in the page.

- **What is not read:** a new file that is no `.md` is known only by name and mode: it can be large. It has no mark, so it is not copied to be checked, and its change is not told. `.DS_Store` is let be.
- **Names:** on a disk that ignores capitals, `--mend` gives a file its own name back. The mode of a file that is written is kept.
- **`written`** is noted only if nothing was left to write when it was signed.
- **After the set up** the list of files is compared: if one of SMFF went (but unused roles and `implementer-patterns.md`) or a document changed, nothing is put.
- **`--own`** can be asked again, also when the set up was cut; after it `--agree`, `--finish` and `--mend` refuse.

## Lists for C4

A new file is accepted only if it cannot be executed, is a regular file, and:
- its name ends in `.md .txt .csv .pdf .png .jpg .jpeg .gif .webp .heic .tif .tiff .bmp .svg .doc .docx .xls .xlsx .ppt .pptx .odt .ods .odp .rtf .pages .numbers .key`;
- no folder of it begins with `.`, and the first is not `hooks`;
- it is no `.md` whose name begins with `claude`, `gemini` or `agents`.

Names are compared without capitals, decomposed (NFD) and without format characters (Cf). `README.md`, `DESIGN.md`, the conventions and `feature_list.json` can change only after the signature.

## Doubts
1. From `K` only what `create` uses was followed.
2. What `init --apply` does inside is of `setup.md` (S9, S10).
3. `check.sh` in the copy needs the program. From where a new project gets it is of the entry; it was not looked at.
