# Implementation log — all-rust (FEAT-025): setup

The index is `impl_all-rust.md`.

## Phase 17 — Setup: what the six agent CLIs read

- **T20.** `rs/render`: `adapters::plan` gives all that a CLI would get, and writes nothing; `render::render` looks at what is in the way and writes it. `--check`, `clean` and `init --apply` ask the same plan. R3 → `tests/bun/setup.test.js`; zone `setup`.
- Whose a file is: `owned.rs` (record, same bytes, or our header with the source of that file). `.agents/hooks.json` has no header: once changed it is of the person. The Python writes over one that only has the words `on-edit`, and it did in the copy of a project.
- R6: six CLIs, twice, on two exported projects and three clones brought to this version: the same bytes, but for that file. One older clone was compared with the Python of its own version.
- Differences that stay: no hook examples nor `run-hooks.sh` (S10); a missing role card is in the first render, not in the second (S8); an edit of a recorded file, an old `CLAUDE.md` and an old hooks file of Codex are moved aside in a new project (S3); a link is refused in any project (S7); an inventory that cannot be read is refused; without `agent-template` no card is made, and it is said.
- For phases 18 to 20: `disk::lock` waits for itself if the same process has it, so a render inside `init --apply` or update needs a door without the lock. `scaffold::{orphans, prune}` are made, for S6.

## Phase 18 — Setup: what is yours

- **T21.** `check.rs`, `clean.rs`, and `prune` and `--list-orphans` over `scaffold.rs`. R3 → `tests/bun/setup-yours.test.js`; `tests/bun/setup.js` has what both suites use.
- The door: `disk::lock(place)` gives a `Lock`; `render::render(&lock, cli)` and `clean::clean(&lock, words)` ask for one and never take it. `scaffold::prune` needs it held by who calls. `--check` takes none.
- R6: the same exit codes and files on an exported project, new and old, and on a clone of SMFF, but for what follows.
- **Waits for the owner:** `--check` without names looks at `opencode.json` too, which the shell leaves out. A drift found only so is a `WARN`, and the exit code stays that of today; `--check opencode` fails for it.
- Other differences that stay: a link in the way is drift, in any project (S7); a role without its card is `MISSING`; what is left over of a CLI that nothing else shows is drift (S5); `prune` waits for its turn; a changed `.agents/hooks.json` is no drift (S2), and one cut in the middle is taken as changed.
- A missing `hooks/run-hooks.sh` is a warning, and does not change the exit code: the contract has no refusal for it, and `check.sh` fails for it when a hook is declared (G1).

## Phase 19 — Setup: install in a project

- **T22.** `init.rs` (`--plan`, `--pending`, `--validate`), `apply.rs`, `roles.rs`. `init` alone is still "does not serve". R3 → `tests/bun/setup-init.test.js`.
- `--apply` makes all in memory, looks at what is in the way, and writes: cards, `clean`, renders (`clean::of` and `render::adapter` take the manifest that is not on disk yet), `progress/current.md`, hooks out, the manifest. The roles that nobody uses go after it: before it, the same order with other answers would lack the card to copy. A cut there is ended by the next render.
- R6: the same files and exit codes in a new and in an old project, but for the keys of steering and hooks, and the three hooks.
- **Waits for the owner:** a role with the text of `agent-template` (`--add` of one without a card), a role in no list, and the keys of steering and hooks in a manifest are only warnings of `--pending` or `--validate`. To fail for them is 0 → 1.
- A fault of the text, in the Python too: the card of the implementer says "return to `harness`" and "hand off to `reviewer`", roles that a project does not have by default.
- An answer with `specs/` or `feature_list.json` as a glob does not give that permission, and it is said. The date in `current.md` is that of UTC.

## Phase 20 — Setup: the first steps

- **T23.** `first.rs`: `init` alone (the state, the next step), `detect` (`--detect` is the same) and `--all`. The crate has all its commands. R3 → `tests/bun/setup-first.test.js`.
- R6: the same files and exit codes in an exported project, new and old, and in four clones of real projects brought to this version, for each command of the piece but `init --apply`, which phase 19 compared.
- After an `init --apply` in Rust, `check.sh` of the project passes.
- The cards of `implementer`, `reviewer`, `architect-qa` and `harness` say what the others do, and name no role that the project may lack. `/init` still names those that can be added.
- `init` alone gives two lines and says `ADAPTING`, as `brief` does; the examples of steering and hooks that an old manifest keeps do not make it `PARTIAL` (S10). `target_clis` that is not a list of names is refused; the shell took it as not declared, and rendered `opencode`.
- Not done: `specs/README.md` names `spec_author`, `tester-agent` and `reviewer`, and a project receives it. Create needs a door for `add-steering`: `serve` is the only public function.

## Correction after the review of 2026-12-30 — Setup

- A render in an old project moves to `.harness/cleaned/` what it would write over and is not as the record has it (S3): `render.rs`. Test: `s3 an old project loses nothing…` in `tests/bun/setup.test.js`.
- Without a record (a project rendered before it existed) nobody can tell a file of an older version from one with an edit: it is moved once. An update moves nothing.
