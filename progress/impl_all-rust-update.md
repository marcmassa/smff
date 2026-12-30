# Implementation log — all-rust (FEAT-025): update, phases 21 to 24

## Phase 21 — Update: export and plan

- **T24.** `rs/update`: a release is a value in memory (`release.rs`), made from the checkout (`build.rs`) or read from a folder; `place.rs` writes it in a destination, and `plan.rs` compares it with a project. `update-plan` makes no folder of a release. R9, R18 → `tests/bun/update.test.js`; zone `update`.
- R6: the same files, modes and inventory for an export with every module, with none and with some; the same actions and the same plan digest for two exported projects of older commits with files changed by hand, also with a list of modules.
- For phase 22: `plan::plan` again in the turn, `begin::refusals` before the first write, and the bytes and mode of `Release.files`, never the folder again. `journal::journals` checks a journal whole and gives only its stage: the rest of its fields are still to be given. `signals.rs` notes a stop, and leaves ignored what was ignored.
- The set: `begin::TOGETHER` when the update changes them, and every file of SMFF that goes. It does not count one of a module that was left out, nor one in `unshipped`. For a file that goes, `update-keep` is enough.
- Differences that stay: the notes (R9, R18, and what of the project calls something that goes); a file of a release that is not as it lists is refused in the plan, and not only when applied; a link in the source of an export is refused, not copied; the inventory is the last file of an export; the times of files are those of the export.
- A list that names a module that this version does not have, and the project's own catalogue has, is read, and said (`team`).
- `--render` (phase 23) and `--modules` (phase 24) of `update-plan` are refused with exit 2. When a release has no `help.txt`, the commands that went are the list `calls::RETIRED`: who retires another adds it there.

## Phase 22 — Update: apply and undo

- **T25.** `rs/update`: `apply.rs` (`look`, `Work::run`: copies, journal, changes, give back), `undo.rs` (`undo`, `restore`), `journal.rs` (a journal whole), `write.rs` (each write, without links), `turn.rs` (the lock). R9, R10, R11 → `rs/update/tests/unit/write.rs` (killed with SIGKILL, a file edited, a folder made a link, at each write, both ways) and `tests/bun/update-undo.test.js`.
- R6: the same files and journals as the Python in a made project of before. Each one undoes the other's update, whole and cut; the program also undoes an accept, `--render` (whole and killed), `--modules` and `update-remove` of the Python. Only `keep` is another: `keep_owners`.
- Safer than the Python: a file is looked at again between its temporary copy and the rename; a second edit never replaces the copy of the first (`edited/<path>.2`); the oldest journal is `started` first; one cut when only its folder had to change its name is ended, and no older one is undone. `update-restore` that gets a signal ends, and does not stop.
- TERM gives 143 and HUP 129, after giving back. A plan with refusals ends with 1.
- For phases 23 and 24: `Work` with its release, actions and inventory is all that `run` needs, in a `Turn`. The files made in the project (the manifest) go in `Release.files`, with their digest in the action. `turn` puts the entries first also when they go. `undo.rs` has 19 KB: a new part goes in another file.
- **Open (R10):** `rs/render` (a CLI, `init`, `clean`) works in a project whose update was cut. Only the gates ask the kernel, and `judge::whole` is private. Closed in phase 23.

## Phase 23 — Update: generated files, and to take SMFF away

- **T26.** `rerender.rs` (`Chosen` in the plan and its digest; `Render`, the last step of `Work`) and `removal.rs`. The door is `render::door`: `lock`, `would` (all that a render writes or takes away, without writing) and `render`. R10, R11 → `tests/bun/update-render.test.js`.
- R10: a CLI, `--all`, `init --apply`, `clean` and `prune` ask `judge::whole` in their turn, and say the same as the gates, exit 2. What only reads goes on. Apply, restore and remove hold the turn of the renders too.
- R6: the same files, journals, digests and output as the Python in a made project with three CLIs, for `--render` and `update-remove`, and each one undoes those of the other. Only `folders` differs: the Python notes `steering` in case it is made.
- Safer than the Python: a render that would be refused stops the plan, and not the update half way; what each render writes is known, so a failure leaves nothing "not known" (a killed one can, for a role card).
- The note of the renderer that is not used names only `.agents/adapters/_common/`: a template that a person changed is used.
- After undoing, the record of the renders is that of before: files of a CLI that somebody rendered since stay, without a record, and a note says so with the order.
- For phase 24: `Last` has what goes after the files; `Plan::body` takes `modules` between `from` and `render`. `undo.rs` has 19.2 KB.

## Phase 24 — Update: conflicts and modules

- **T27.** `answers.rs` (keep, accept), `adopt.rs`, `modules.rs` (`Selected`: what `--modules` does), `manifest.rs` (writes only the list and its commands). R6, R9 → `tests/bun/update-answers.test.js`, `rs/update/tests/unit/manifest.rs`.
- The set: `update-accept` of one of its files only notes it, of those that were named; the notes name the whole set, what still stops it and the digest of the plan. `update-apply` changes all. One that was deleted loses its line, and comes as a new file.
- R9 and `update-keep`: a changed file that goes is left there with `update-keep`, or is deleted, and the update goes on. One that the new version has, kept, stops it: `update-accept` is the way.
- A project that keeps a `check.sh` or a `pre-commit` of its own cannot update without giving it up. One of the two real copies is so. The Python updates it. **The owner decided (2026-12-30)** what is below, "Theirs beside".
- Adoption is refused if no file of SMFF is as published (the Python only if none is there), and names what nobody knows.
- R6, two clones of real projects and made ones: the same plans, digests, files and inventories, and each undoes the other. Stays: with a file of the set accepted, the copy, the count and the digest are of `update-apply` and not of the accept; notes; `keep`. `rewritten` gave the same in 4,000 made manifests. One fault of phase 21 was found: without a catalogue of its own, a project was not told which modules leave.
- The crate has 202.9 of its 203 KB, after taking out what was repeated, twice: `data.rs` is what every part uses. There is no room for more.

## Theirs beside (the owner, 2026-12-30)

- `beside.rs`: a `check.sh` or `.githooks/pre-commit` that `update-accept` named stays as `<name>.yours` (`.yours-2`… if taken). It is an `add` of the plan, so its digest, the journal and the undoing of both languages have it. `tests/bun/update-beside.test.js`; killed at each write, `rs/update/tests/unit/write.rs`.
- With such a file accepted, the plan and its digest are no longer those of the Python. When the person changed the copy, `update-restore` of the program leaves it and says so; the Python stops and asks for `--overwrite-edits`.

## Phase 46 — Going, cut and back

- **T49.** `tests/test_rs_going.sh`: 6 tests, 85 s, with a project of `a72e98a`. Without that commit it fails: `git fetch --unshallow`.
- Order of writes: the program before the entries, and after them when undoing; `update.md` 5.1 needs that line. The hook before a commit is an entry.
- T50 keeps `orders.py` in `follows` of `orders`: an order of before is stopped by it.
- Not solved: with the entries of before in place, a cut update lets their gates answer.

## Phase 50 — The rehearsal of the switch

- **T54.** By hand, in copies, with `c6e21c6` over `a72e98a`; no fault that needed a correction, so no new test. R3 to R13.
- The merge that crosses: the Python of main makes it, and the `check.sh` of the candidate judges it, with its program and its suites: 364 s, no suite in Python. Main moved, and what Git does not follow stayed.
- **It needs two steps before**: `./rs/build.sh` in the checkout of the branch, and its `.agents/program/source` copied to the folder of main. Without them it stops in 1 s, exit 1, and main stays. After it, `./rs/build.sh` in main and a render of its CLIs. Back: `git reset --keep a72e98a` and the `source` of before.
- With the new gates: a small change in `rs/look`, 94 s; one with a broken test, 38 s, main as it was; Ctrl-C leaves nothing running, in both.
- A project where Git ignores SMFF went, came back and went again, with a feature done each time. An order of each invented CLI ran the generated hooks. With the new gates no `python3` was called.
- Not serious, left: `update-restore` after `--render` says that `generated.json` was perhaps edited, and nobody did; `on-run-end` says that `context_digest.summariser`, of the manifest we ship, is ignored; `look` has 10 bytes free of its 83,000.
