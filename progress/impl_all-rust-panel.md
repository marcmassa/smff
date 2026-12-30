# Implementation log — all-rust (FEAT-025): panel, phases 39 to 43

## Phase 39 — Panel: into the program

- **T42.** `rs/panel` is the crate of `panel-rs/`, and `smff panel` serves it in the build for tests. R1, R3 → `tests/bun/rs-panel.test.js`, `rs/panel/tests/`; zone `rs-panel`. `panel-rs/` keeps only the comparisons with the Python and their notes; `parity/panel.sh` is the program that they ask.
- The crate has 529,482 bytes without tests (it had 627,956; the twins of `base` and `kernel` are gone). The owner raised its limit from 537,000 to 600,000 on 2026-12-30: some 90,000 are left to make, and some 35,000 of bridges to the Python go.
- The helpers in Python (`checkout.rs`): of the checkout where the program was compiled, while it is in it; or else of the folder that starts it, `--root`. Never of `--home`. Without them it refuses, exit 1. Python and Git: the first of `PATH` when it starts that is no script, outside the projects of the list, their worktrees and the folder that is asked for; before, those of the build.
- `rs/inputs` names what `build.rs` reads outside `rs/`: the pages, and the Python files of measures, orders and create, whose digests are in the program. An edit of one of them is another source. A file that one of those modules gets has to be added there, or its view is left out.
- `jiff` and `getrandom` did not come: `zone.rs` reads the zone of the machine (599 zones, the same as `jiff` from 1890 to 2128), and the secret comes from `/dev/urandom`.
- Unit tests are in `rs/panel/tests/unit`. The three tests that start the program passed from Rust to bun, because they need the helpers.

## Phase 40 — Panel: look at folders and find projects

- **T43.** R2, R3 → `tests/bun/rs-look.test.js` (the same JSON as the Python on 13 folders and in a search), `rs/look/tests/unit/`; suite and zone `rs-look`. The probe is `rs/look/tests/probe.rs`, an example of the crate.
- In the panel, `look::looks::Looks` takes the place of `src/look.rs` (`answer` for POST /look, `command` for `--look` and `--find`), `look::workers::{Workers, Kind}` that of `src/inspection.rs`, and `look::worker::work` that of `src/look.py` and `panel_look.py`. `look::list::listed` reads the list.
- `Looks::new(Program { exe, words, smff })`: `words` is a hidden name of this program, that gives what follows it to `worker::work`. The panel registers INT, TERM and HUP in `looks.workers.closing()`; `Workers::listen` is not here. An `Err` of `command` is `[FAIL] panel: ...` and 1.
- The worker leads a group. It is killed at 5 or 25 s, and kills its own group 1 s later or when who started it is gone. Its `git` is the first of `PATH` that is of no project.
- Differences from `panel_look.py`: secrets are masked as in `look.py`; a listed project that does not answer is said in `why` and hides no other; a list that is a pipe is refused at once; a search that is cut ends with the whole and `end: silent`, also with `--json`.
- For phase 41: `list.rs` has `listed`, `same`, `add` and the turn; the mark of what was seen (`folder, place, programs, hooks, why`) is not made here. The crate has 76,200 of its 83,000 bytes.
- `test_rs_create` has two tests that fail also without this phase: `r3 c1 a project appears whole` and `r6`.

## Phase 41 — Panel: the list, add and take away

- **T44.** R3 → `tests/bun/rs-look-list.test.js`, 7 tests: the same as the Python in eleven steps, a list that cannot be read, twenty at once, a cut write, an order that runs or begins, one that is not known, a project that changed since it was seen.
- `look::leave::command(add, folders, started, runs, out, beyond)` is `--add` and `--remove`: 0, or 3 with an order; an `Err` is `[FAIL] panel: ...` and 1. `list::add_all` and `leave::remove` are its parts. `list::add` stays for `create`.
- `Runs` says the name of an order that runs in a folder, or an error when it is not known. The panel makes it with `orders`, which uses this crate. It has 5 s.
- `Looks::answer` keeps the mark of each folder that can be added, `looked` names them, and `check` looks again: `done` or `gone`. It takes the place of `book.looked` and `mark` in `panel-rs/src/act.rs`.
- The turn and the write are those of `kernel::safe_fs`: a disk without locks is refused now, where the Python goes on.
- A list that another program replaces while it is read is read again: twenty at once found it.
- The name of who signs and where the entries lead are in `rs/panel/src/list.rs`. The crate has 82,973 of its 83,000 bytes: they do not fit.

## Phase 42 — Panel: the queue of actions

- **T45.** R3 → `tests/bun/rs-panel-queue.test.js` (4 tests), `rs/panel/tests/unit/{turns,seal,supervise}.rs`, `panel-rs/parity`. The copies of `rs/look`, `execute`'s supervisor and `turns.py` are gone.
- `queue.rs` takes the turn (`turns.rs`), prepares and seals again, and gives the turn and the order to `panel --worker act` (`supervise.rs`), which goes on if the panel dies. The words of `itself.rs` are for nobody else.
- `prepare.rs` prepares `add`, `remove` and `keep` with `seal.rs`. `None` is an action that `act.py` prepares: its ticket has the same fields. In phase 43 each one passes to `prepare.rs`, with what it seals in `inputs`.
- The helper has three modes: a preview, `turn` (the same in its turn) and `ended` (`recorded`, a plan). Orders still go through `follower.rs` and `follow`. If the panel dies during an approval, `ended` is not run: it was the same before.
- `keep` in a project that is being created is still of `act.py`.
- A record of an order needs its `folder`, as `rs/orders` asks: without it the order is "not known" and takes nothing off the list; the words for a list that cannot be read are those of `rs/look`.

## Phase 43 — Panel: the buttons (first part, T46 open)

- R3 → `tests/bun/rs-panel-{decide,update}.test.js` (6 tests, what they share is in `rs-panel.js`), `rs/panel/tests/unit/{decide,change}.rs`.
- `decide.rs`: `approve start verify verify-again answer`, and `recorded` with `orders::left::trust`. `change.rs`: `plan update modules-plan modules undo take keep`. A project that is being created still goes by `act.py` for all of them, so no line of `act.py` can go before the second part.
- Bytes of `rs/panel/src/*.rs`: 558,348 → 583,336. In: `decide.rs` 14,397, `change.rs` 7,525, `prepare.rs` 2,851, `list.rs` 1,621, the rest 3,275. Out in `.rs`: nothing but moves. Out in Python: `decision_order.py`, whose bytes do not count.
- Estimate, not measured: orders +11,000; create +12,000; then out `act.rs` −6,500, `cli_help.rs` −1,700, `bridge.rs` and `checkout.rs` −5,000. Near 593,000. To cut, if needed: the card `team` 1,700; then `inventory.rs`, `conflicts.rs` and `wanted.rs` (17,400), which do again what `rs/update` does, if it opens `apply::look`.
- Orders are not begun. `--shown` is only in the `order` of the program: until the switch the copy that starts them has the one of the Python, so both ways are needed or this waits for the switch. The panel has to make `folder program brief order prior prompt` as `rs/orders/src/shown.rs`, which is private; `briefs::brief` gives the text of a new feature.
- `update-keep` and `update-accept` of the program refuse `--`, which those of the Python take: `change.rs` leaves it out when this copy is of the program.
- The seal no longer has the whole `.git`: a line of the log changed it, and a second action that waited was refused for nothing.
- The count of open questions in the server is coarser than that of the page. If the panel dies during an approval, the orders are not told: it is asked for again.

## Review of the queue (2026-12-30)

- `sync::within(place, seconds, work)` asks a disk in a thread; a place that did not answer is not waited for again until it does. By it go the turn, the preview, the folders out of PATH, `/data`, `/orders`, `/modules`, `/agents`, the comparison and Ctrl-C. `files::responds` asks before a project is read. Tests: `rs-panel-dead.test.js`, with `dead-disk.c`.
- A dead project leaves the list by its name. What a crash cut is `lost` with `why: cut`, and the first retry runs. `update-keep` and `update-accept` take `--`.
- An address about a project whose disk is dead answers `slow`: `/plan` kept a lock that the queue needs. Without a limit yet: the start of a command, and any read that began, when the disk dies in that instant.

## Phase 43 — Panel: the buttons (orders, T46 open)

- Bytes, estimated before the work (`rs/panel/src/*.rs`, 583,336). Out: `follower.rs` 3,545, `cli_help.rs` 3,530, the card `team` 1,700, `act.rs` 900, bridges of `orders.rs`, `ordered.rs` and `bridge.rs` 1,600, readers of records in `open.rs` and `list.rs` 2,500. In: what an order runs and its seal 7,000, the worker that reads the records 5,000, who follows an order 2,500, the help of the CLIs 2,000. It is 2,700 too many, to find in what is repeated.
- R3, R12, R13 → `tests/bun/rs-panel-orders.test.js` (10 tests), `rs/panel/tests/unit/{act,follower,clock}.rs`. Each guarantee was seen to fail with its rule broken: permission, yes to write, changed inputs, a CLI that changes, text as an option, stop, death of the panel, held feature.
- `orders_made.rs` says what an order runs and holds it with `orders::shown`; `records.rs` reads its state in a worker; `follower.rs` starts this same program (`order …`). The page shows the command without `--shown --json --until-closed`.
- Real bytes: panel 583,336 → 594,698, so 11,698 over the 583,000 asked. New 10,635 + 3,562 + 3,095 (`follower`), `cli_help.rs` +2,411. Out: `act.rs`, `decision.rs`, `inventory.rs`, `spec_text.rs` and the forms of dates that only Python had (4,300). `rs/orders` 177,929 of 178,000.
- To get it back: the readers of orders and create in a crate of their own (contract *panel*, some 42,000), or `rs/update` opens its inventory and journals (17,400), which has 43 bytes free.
- `order --stop` asked Git where the order is, and did not stop when Git fails: now it reads the files of the repository (`copies::shared`).
- Python that stays: `act.py`, `optional_actions.py`, `cli_help.py` for create and as the gate of a project that is being created; `order_read.py` for the rows of /orders and /order (its Rust needs some 9,000 bytes).
- The card `team` says `retired`. A record of an order that cannot be read is `order-record`, before `changed`.
- By decision of the owner (2026-12-30) the comparisons with the Python are not kept: those of `panel-rs/parity` on orders, `team` and dates fail now, and were not touched.
- A project without `.agents/schemas/modules.json` begins an order and its CLI step ends in `fail`: the frame looks at the modules of the folder where the step runs. Not corrected.

## The crate `rs/desk` (2026-12-30)

- What reads orders and creation left the panel: `orders`, `records`, `follower`, `help` (it was `cli_help`), `creation`, `output`, and what they need: `bridge`, `checkout`, `files`, `sync`, `trouble`, `values`, `record`, `process`, `secret`, `order_guard`, with their unit tests and `helper.py`, `step.py`, `place.py`, `order_read.py`. `panel` depends on `desk`.
- Bytes: panel 602,400 → 547,392 (limit 580,000); desk 54,540 (limit 60,000).
- What hangs from `Answers` stays in the panel: `orders.rs` (also `creations`), `ordered.rs`, `orders_made.rs`. `Projects::excluded` says which folders are out of PATH.
- Gone: the probe of the comparisons with the Python (`panel_probe`, `panel_query`, feature `probe`), so `panel-rs/parity` no longer runs; `git::run` and `runs` without a PATH; `record!` and `told!` are one; four copies of `text`.
- `desk::records::entry` is almost `flow::rules::find_feature`, which takes a name that ends in a line break: they were not joined.

- **T46, last part.** Create, its gate, `GET /plan` and the rows of orders are in Rust: no `.py` is left in `rs/panel` nor `rs/desk`. R3, R12, R13 → `tests/bun/rs-panel-create.test.js` (10 tests), `rs/desk/tests/unit/rows.rs`.
- `create_made.rs` has the gate of a project that is being created and what the four buttons run: this program, `create ...`. Its answer of the gate is sealed. `desk::rows` tells the orders, in a worker.
- Finishing runs scripts of the project, and an agent can write them and the record: each one has to be equal to that of this SMFF.
- `GET /plan` runs `update-plan` of this program. `help.rs` is in the panel again: `desk` did not fit in its limit.
- Two equal orders in one request are `request`; the others with the same content are `code` once one is accepted.
- Until the switch, the update buttons and the decisions run `.agents/bootstrap.sh`, which is Python.
