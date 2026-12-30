# Create — crate `create`

Begins a project: a person says what they want, an agent writes the page, the person signs it, an agent writes the rest, SMFF sets it up and checks it. Refusals: `create.refusals.md`.

## 1. Commands
0 done; 1 it failed; 2 refused, or bad usage; **3 the page changed**; 130 interrupted. Answers are lines of JSON; errors, `create: <word>: <why>` in stderr. The panel reads both.

| Command | What it does; its answer |
|---|---|
| `--look=<folder>` | whether it can go there: `{folder, why, warn, left}`. `warn`: `icloud`, `network`, null. `left`: folders of creations that were cut |
| `--folder=<folder>` | makes it, with the words of stdin; `{root}`. Hidden `--root`: the project of the panel, which goes first to an empty list |
| `--step=<folder> [<folder>...]` | one line for each: where it is and what can be done |
| `--step=<folder> --order` | of one folder, the text of `order` alone, as it is. Without one: nothing in stdout, why in stderr, 2 |
| `--agree=<folder> --digest=<sha256> --by=<name>` | signs the page; `{root}` |
| `--finish=<folder> --clis=a,b` | sets up, checks, puts it in place; `{root, step: "done"}` |
| `--own=<folder>` | hands it to the person's own agent, for good; `{root, own}` |
| `--mend=<folder>` | puts back the files of SMFF; `{root, mended}` |

`--step` gives `root, why, step, left {what, count, places [[file, line, what]]}, faults [[feature, word]], strange [{what: changed\|gone\|new\|git, path}], page, digest, hidden, signed, old, order, change, own, mend, commit, clis`; `never: true` when there is no creation. `step`: `brief`, `agree`, `rest`, `finish`, `done`; `own` and `ended` once handed over. `order` and `change` are the whole text for an agent, C11.

Callers: the panel, `docs/create.md`, `docs/panel.md`, `INSTALL.md`.

## 2. Files
- **Record** `.git/smff/create.json`: `{version: 1, words, files: {name: mark}, git: [[name, value]]}`, and later `lines` (each signature), `agreed` (sha256 of the signed page), `written {name: mark}`, `clis`, `checked {name: mark}`, `will {name: mark|null}`, `own: true`, `over: true`. A mark is the sha256, with ` x` if it can be executed.
- **The page** `PROJECT.md`. The line `<!-- smff:write Who agreed… -->` becomes `<name> · YYYY-MM-DD`.
- **Documents** an agent may write: `PROJECT.md`; after the signature `README.md`, `DESIGN.md`, `steering/global-conventions.md`, `feature_list.json`, `progress/current.md`, `progress/history.md`. New plain texts and images are accepted.
- **Work** in `.git/smff/`: `again`, `ready`, `put`, and `mended/<time>/`, which keeps what was in the way. While it is made: `.smff-new-*` beside its place.
- The list of the panel gets the project.

## 3. Safety
- **C1** A folder in use is not touched: only a free name, or an empty folder, out of any repository, project or SMFF. It is made beside and appears whole, by one rename; what is cut is taken away or named in `left`.
- **C2** What is signed is what was seen: the digest of the page, or 3. The name is one line of plain text. The record goes before the page. Never from inside an order (`SMFF_ORDER`).
- **C3** The step comes from the files, not from a note. A signed page that changes has to be signed again.
- **C4** What nobody expects stops it: a changed or missing file of SMFF, a new file that a program or an agent would run or obey, and new Git settings or hooks. It names each one. No order is given then.
- **C5** Nothing of the project runs before it was looked at. Set up and checks run in a copy with a clean Git; only if all passes, files go to the project, each one only if it is still what was seen. `steering/implementer-patterns.md` is taken out if nobody wrote it.
- **C6** `--finish` can be cut and repeated anywhere. Once it began, no order is given.
- **C7** One at a time: it takes the turn of the orders of the folder, so no agent writes meanwhile.
- **C8** No link is followed inside the project; only plain files up to 8 MB.
- **C9** Commands run from `/`, without `GIT_*`, without programs of the project in `PATH`, with stdin closed.
- **C10** `--mend` replaces only files of SMFF, with those of the same version, and keeps the old ones.
- **C11** The four texts for an agent are copied word for word (`RULES`, `BRIEF`, `ORDERED`, `CHANGE`, end of `create_files.py`): they say which files it may write, no command, no approval, and that only the person agrees. What the person wrote goes last, as data. The page and the panel compare them.
- **C12** A creation begun with another version is refused by `--finish` and `--mend`, before anything runs, with `version`. The text names the ways that go on: `--own`, or create it again in another folder. It is known by comparing the files with those that this SMFF makes, not only with the record, which an agent can write.

Limits: words 40,000 bytes; name of the folder 100 bytes; signature 200 characters; 50 MB free; `df` 5 s.

## 4. What a person can do
See if a folder serves, and why not. Say what they want. Read the page, ask for a change, sign it. Know at each step what is left, line by line. Choose agent programs. Leave, come back and repeat. Repair SMFF. Go on with their own agent. Get the first commit as a command: nothing is committed.

## 5. What changes
| Change | Why |
|---|---|
| `--finish` calls a function of `setup` that adds a steering file (`global-conventions`, for `*`). It is no command | `add-steering` goes |
| `--step --order` is new, and `docs/create.md` uses it | R2 |
| `--finish` refuses another version too. Today it runs the commands of the folder | C12 |
| `--agree` refuses inside an order, word `order`. Today only the panel in Rust does | C2 |
| A record that an order changed is put back when the order ends; while nobody can say if it was, `create` refuses. It refuses too while an order writes in another worktree (review, 2026-12-30) | C2, C4, C5 |
| Nothing is done about `__pycache__`; one found is a strange file, C4 | no Python |

Exit codes and JSON do not change, nor the format of the record.

Slow today: `--finish` runs the whole check (the panel gives it 5 minutes); `--folder` exports SMFF; `--step` reads each text of the project (the panel gives it 10 s). Sizes that matter: files in the folder.
