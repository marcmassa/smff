# Tasks — Changes as a workspace, in the terminal

> Each `##` heading is a phase: `next-phase` hands one phase to one fresh sub-agent and runs the `phase` checks when it is
> complete. The `Closure` phase is not built by the loop: `/done` does it. No test uses a real agent program, a server, the person's
> configuration, their cache or their check locks: `orders_support.py` and `isolated.sh` serve. Each phase ends with `bash tests/test_rust.sh` too. An `origin` is a folder of the test.

## Phase 1 — Looking without running anything

- [x] **T1** — `aside.rs` and `tree.rs`: the empty repository, settings off by the environment, the new index, trees, differences, conflicts. It ends by weighing the crate: over 50,000 bytes, stop and ask _(R3, R12)_
- [x] **T2** — Tests that nothing runs, each planted and seen to run without the protection: `fsmonitor`, hook, `textconv`, external difference, merge driver, `clean` and `process`, a filter called `a=b`, one in the settings of a submodule; the merge driver also on a change that is already in _(R12)_
- [x] **T3** — Tests of what is shown: `* -diff`, `assume-unchanged`, a replaced commit, the same size in the same second, not text, with its size; a file with a filter, untouched, just checked out, changed, with its time put back, new and prepared; a repository and a worktree inside; `merge=union`, "not known" by a driver and by part of the history; the Git folder with the same bytes before and after _(R3, R5, R13)_

## Phase 2 — What waits, and how it is

- [x] **T4** — `lib.rs`, `list.rs`, `state.rs`, `first.rs` and `show.rs`: the list, a name or its end, one change with its state, the closed list, `--diff` _(R1, R2, R3, R4, R5)_
- [x] **T5** — The module in `modules.json` and `bootstrap.sh`, its limit, and the lists of modules in the tests, and the need of `program` _(R14)_
- [x] **T6** — Tests: a branch here, one only in `origin`, one with two versions; files not saved with and without a branch; a folder with only a new spec; the worktree of `verify`, never listed; merged, squashed and copied work that is not listed, here and in `origin`; `origin` ahead; a check and a review of that commit and of an older one; a review inside the change; every row of the closed list, and `id_generator.py` out of it; names with `;`, `$(`, `-` and marks of direction; the five rules of today, asked to Python and to Rust _(R1, R2, R4, R5, R12)_

## Phase 3 — What is said of it

- [x] **T7** — `remarks.rs`: `--say`, `--solve`, `--ask`, the place of the records, the notice of those not saved or ignored by Git, and the writing without links _(R6, R7)_
- [x] **T8** — Tests: about all and about a line that later goes; one folder, where a remark leaves the tree as it was; two copies that join; a broken line; a link in the way: the file, its folder and the one above, also one that stays inside; an old branch with the same name; an order that writes one and cannot solve; a review and a check that stand after it _(R6, R7)_

## Phase 4 — Saving

- [x] **T9** — `save` and `settle`, in `save.rs`, `--save` and `--with`; the main line, with the commands for its other files; the lock of the orders _(R8, R9, R10)_
- [x] **T10** — Tests: the same files and one that changed; a hook that fails and one that adds a file; killed before and after the commit, and the command that it gives; Git's lock taken; another file half prepared, with a secret left out and in the main line; a signature without a terminal; merge, rebase and cherry-pick half done; an order that runs and one that left something; no branch; a secret with and without `--with`, and one that changes after the look (exit 3, nothing saved); a file with a filter and a repository inside, left out while the rest is saved; one that is not text, saved; modes, links, renames and names with accents; the index with the same bytes after each refusal _(R8, R9, R10)_

## Phase 5 — The next step

- [x] **T11** — The next commands, in `next.rs`, what is in the way, and what comes after the merge _(R11, R13)_
- [x] **T12** — Tests, running the printed commands as they are, from files not saved to the main line: started in the main line, started in the worktree, and with one folder; approved and then let in, also when the branch touched the record; without a review; waived; a team policy, with its own command; `feature_list.json` not saved in the main line and also in the change; a file that is not text, named beside `integrate`; a tag with the name of the branch; without `factory`; the folder to remove with an ignored `.env` _(R5, R10, R11, R13)_

## Phase 6 — Documents (light)

- [x] **T13** — `docs/changes.md`, `README.md`, `docs/{framework-overview,factory}.md`, `.agents/commands/{fix,done}.md`; tests of the texts, of their commands and of the size, with the two limits; the document says how the program is built _(R7, R11, R13, R14)_

## Closure

- [x] **T14** — Only with the yes of the owner, because it spends quota: in a project of the test, Claude Code and Codex each make a small change by an order, get one remark by `--ask` and correct it, and it is let in. Its cost and time go in `progress/impl_<feature>.md` _(R7, R8, R11)_
- [x] **T15** — Only with the yes of the owner, because it asks a server: `git fetch` in a repository of theirs with a pull request open from a branch, which has to appear as a change _(R2)_
- [x] **T16** — Document traceability `R<n> ↔ test` in `progress/impl_<feature>.md`
- [x] **T17** — Hand over to the independent review (`./.agents/bootstrap.sh review-brief`), with the security lens on phases 1, 3, 4 and 5, and resolve its findings

## Requirement ↔ task mapping

| Requirement | Tasks |
|---|---|
| R1 | T4, T6 |
| R2 | T4, T6, T15 |
| R3 | T1, T3, T4 |
| R4 | T4, T6 |
| R5 | T3, T4, T6, T12 |
| R6 | T7, T8 |
| R7 | T7, T8, T13, T14 |
| R8 | T9, T10, T14 |
| R9 | T9, T10 |
| R10 | T9, T10, T12 |
| R11 | T11, T12, T13, T14 |
| R12 | T1, T2, T6 |
| R13 | T3, T11, T12, T13 |
| R14 | T5, T13 |
