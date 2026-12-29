# Tasks — Find and add projects that exist

> Each `##` heading is a phase: `next-phase` hands one phase to one fresh sub-agent and runs the `phase` checks when it is
> complete. The `Closure` phase is not built by the loop: `/done` does it. It begins when FEAT-014 is done. Each phase adds its
> own files to the catalogue, so that the module is whole at the end of every phase. No test uses the person's real
> configuration folder.

## Phase 1 — What a folder is

- [x] **T1** — Write in the tests of the size the bytes that `panel` has now plus 56,000, as a number; `panel_look.py`: the path, the two tables, what is read and its limits, the settings that run programs; `panel --look`, with `--json` _(R1, R2, R4, R5, R14, R18, R19, R20, R24, R25)_
- [x] **T2** — Tests: each row of both tables; quotes, `~`, spaces, accents, a link and one to itself; the manifest, `.git`, `config` and a document as a pipe, a link that leaves and a huge file; every setting of the table in `config`, in `config.worktree` and through an `include`, and a hook, each with a program that would leave a mark; every byte of the folder the same _(R1, R2, R4, R5, R14, R18, R19, R20)_

## Phase 2 — Searching

- [x] **T3** — The search in `panel_look.py`, with its limits, its lines as it goes and the folder of each second; copies when it ends; `--find` uses it, with `--json` _(R6, R7, R8, R9, R11, R24)_
- [x] **T4** — Tests: each limit, with small numbers; a folder that does not open, a name that is not text, another device (an invented one), links, hidden folders and packages; a worktree, a clone by path, one by address, a third in the list, a folder copied by hand; an `origin` with a password, which is nowhere in the answer; nothing added _(R6, R7, R8, R9, R11)_

## Phase 3 — The list

- [x] **T5** — `panel_list.py`: the lock, the same folder by its identity, the project it started from; `panel --remove` asks for an order that runs _(R12, R13, R17, R21, R22, R23, R24)_
- [x] **T6** — Tests: the same folder by a link and with other capital letters; a list that does not exist and an empty one; twenty programs that add and take out at once; a project that is gone, and one whose folder does not answer (by an invented process); an order that runs, one that ended and a record that cannot be read (written by the test); every byte of the project the same _(R12, R13, R17, R21, R22, R23)_

## Phase 4 — The server

- [x] **T7** — `panel_add.py` and `POST /look`: the process that can be abandoned, how many at a time, what was looked at; the two rows of the table of actions and the turn of the list _(R3, R10, R12, R15, R16, R21, R22)_
- [x] **T8** — Tests: no origin, another one, no secret, a form, a large body, and that nothing was read; a process that does not end when it is killed (an invented one), with the panel answering `/data` meanwhile and closing at once; the fourth one that is left; a second search; a folder that was not looked at, one changed for another and for a link; the exit 3 of an order _(R3, R10, R15, R16, R21, R22)_

## Phase 5 — The page

- [x] **T9** — `add.js`, `text-add.js`: paste or search, choose one or several, confirm with the notice and the command, take out; the sentence and the command to copy _(R1, R2, R6, R7, R9, R11, R14, R18, R19, R20, R21, R24, R26)_
- [x] **T10** — Tests on the files with the rules of FEAT-013; with the real server, from the path to the list and back, and from a search with copies; the size of the module and of the core; a look in a browser at the four widths _(R12, R17, R25, R26)_

## Phase 6 — Documents (light)

- [x] **T11** — `docs/panel.md`: adding, searching and taking out on the page, what adding trusts, the old project; its limit in the test; tests of the text _(R14, R19, R24)_

## Closure

- [x] **T12** — With real folders and a configuration folder of the test: one project added by its path and several by a search in the home, one taken out; an old one with its command; light, dark, phone and only the keyboard; macOS and Linux. It is recorded in `progress/impl_<feature>.md` _(R1, R6, R12, R19, R21, R26)_
- [x] **T13** — Document traceability `R<n> ↔ test` in `progress/impl_<feature>.md`
- [x] **T14** — Hand over to the independent review (`./.agents/bootstrap.sh review-brief`), with the security lens on phases 1 to 4 and the visual lens on 5, and resolve its findings

## Requirement ↔ task mapping

| Requirement | Tasks |
|---|---|
| R1 | T1, T2, T9, T12 |
| R2 | T1, T2, T9 |
| R3 | T7, T8 |
| R4 | T1, T2 |
| R5 | T1, T2 |
| R6 | T3, T4, T9, T12 |
| R7 | T3, T4, T9 |
| R8 | T3, T4 |
| R9 | T3, T4, T9 |
| R10 | T7, T8 |
| R11 | T3, T4, T9 |
| R12 | T5, T6, T7, T10, T12 |
| R13 | T5, T6 |
| R14 | T1, T2, T9, T11 |
| R15 | T7, T8 |
| R16 | T7, T8 |
| R17 | T5, T6, T10 |
| R18 | T1, T2, T9 |
| R19 | T1, T2, T9, T11, T12 |
| R20 | T1, T2, T9 |
| R21 | T5, T6, T7, T8, T9, T12 |
| R22 | T5, T6, T7, T8 |
| R23 | T5, T6 |
| R24 | T1, T3, T5, T9, T11 |
| R25 | T1, T10 |
| R26 | T9, T10, T12 |
