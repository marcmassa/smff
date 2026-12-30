# Implementation log — all-rust (FEAT-025): orders

The index is `impl_all-rust.md`.

## Phase 33 — Orders: the record and whose an approval is

- **T36.** `rs/orders`: `place` (folder, names, files, list, `prune`), `record`, `turn`, `copies`, `ledger` (the form of `.approvals`) and `left` (begin, end, `left`, `trust`, `Approvals`). R12 → `tests/test_rs_orders.sh` (both languages on the same files) and `rs/orders/tests/unit`. `order` is still not served.
- What a record says of permission, minutes and folder is asked with `permission`, `minutes` and `root`, never read with `get`.
- Stricter than the Python: the record of a work that cannot be read, or the list of a copy that is gone while its folder is there, is "not known" and not "nothing"; `left` gives an error, not None, for a link in the place of the orders.
- To connect, in `rs/smff/src/gates.rs`: `orders::left::Approvals` among the listeners. Without it an approval of a terminal is asked again.
- Not covered, also in the Python: a waiver or a `done` that an order writes by hand, without the command, is not in the ledger.

## Phase 34 — Orders: agent CLIs and permissions

- **T37.** `rs/orders`: `cli` (the words and needs of each permission), `help` (what a help has), `program` (`Programs`: `PATH`, trust, environment; `Checked`: the only one that gives the command of a CLI) and `heard` (`Heard`). R12 → `tests/bun/rs-orders-clis.test.js` (both languages, with a stand-in) and `rs/orders/tests/unit/heard.rs`. `order` is still not served.
- The words are the same as those of the Python for each CLI and permission.
- Stricter than the Python: a link that only passes through the project is refused too, for a program and for a folder of `PATH`; one of `PATH` that is not there, or that cannot be looked at, is left out.
- A process cannot change its own `PATH` in Rust without `unsafe`, and the kernel finds Git and `ps` by it. So `order` asks `Programs::again` before any Git or `ps`, and is replaced (`exec`) by what it gives. The CLI is looked for before that, or "installed inside the project" becomes "not installed".

## Phase 35 — Orders: watch and stop

- **T38.** `rs/orders`: `follow` (`Order::run`: the CLI, its output through `Heard`, the limit), `guard` (the second process), `processes` (`Tree`: what an order started, and its end), `words` (who verifies and who follows, in both languages), `stop`, `end` (the record of the end) and `steps`. R12 → `tests/bun/rs-orders-follow.test.js`, `rs/orders/tests/unit/words.rs`.
- `serve` answers only `order --step=guard` and `order --step=cli`: without `unsafe` there is no `fork`, so both are this program again. The CLI step waits until the guard and the record have its number; then it gets the text by the same pipe, and becomes the CLI. A shell closes for it the handles that this process was given.
- Before a signal, what `ps` says is looked at again: number and start. The guard takes only the session from the record in the disk, and writes the end over one that the CLI invented, when who follows had not begun it.
- For phase 36: `end::finish` leaves `files: null`; `__pycache__`, the files, the note of Git and the new feature go there. `steps::listen` before the text is read. A refusal inside an order must not reach the steps. `stop` gives `Trouble::Late` for exit 1.
- The pipe of the panel comes as a number: `/dev/fd/<n>` opens it without `unsafe`, but on Linux not if it is a socket.
- Not in the contract: `check-worker setsid` starts that shell. It counts as a verification once it has its session; for an instant before, a stop can end it.

## Phase 36 — Orders: the whole command

- **T39.** `rs/orders`: `args`, `command` (begin, `--resume`, `--stop`), `changed` (files, `__pycache__`, the note of Git), `new` (a new feature: text, check of the spec, `spec_ready`), `said`, `shown` (what the panel showed). R12 → `tests/bun/rs-orders-command.test.js`, with a stand-in. `orders::left::Approvals` is among the listeners of `rs/smff/src/gates.rs`.
- To connect: `new::Pieces` (`brief`, `spec-check`, the report of an answer) goes in `orders::serve_with`. Until then the program refuses `--new-feature`, and says that an answer is not kept as a report. The tests give the Python of those three.
- **Open:** the Python does not stop an order that the program follows: it does not know its words, says "nothing shows that the process is of" it, and writes `cut`/`left` while it runs. One line in `follows` of `order_processes.py` mends it: `said = said or re.match(r'(?s)(/.*/[0-9a-f]{64}) order(?: |$)', _words(pid))`. Tried, not kept.
- `--shown`: the first line of the input is JSON; its fields are at the top of `shown.rs`. The contract asks for the check and gives no form.
- Stricter than the Python: `--feature` with `--resume` or `--stop` is refused. `--stop` of a record in another repository looks at nothing there, and its end is written.
- Not covered: a waiver or a `done` that an order writes by hand. The ledger keeps the status of each feature, but not its proofs.
- The crate has 177,899 of its 178,000 bytes: more code here needs another limit or another crate.

## Review — Orders: what it found

- A look that is not whole ends what it knows, says why and leaves `left`. A verification whose folder is gone goes on; the others end.
- `verify --start` gives its checks `SMFF_ORDER` with a space before: not the mark of the order, still inside one, and both `report` read the name.
- What an order begins and leaves with `"sdd": false` waits if it needed a spec: approve it with `"sdd": true`. The Python does not hold it.
- `left::end` looks also at HEAD, if it is not the `commit` of the record. Not covered: other branches, older commits, HEAD of inner copies.
- Open: what a check leaves at work ends with the order if a look saw it below the verification, before its parent ended.

## Fix — An order could write what `create` believes

- `rs/flow/src/creation.rs` keeps `.git/smff/create.json` before each order that writes, beside the notes of Git (`<cache>/harness-verify/runs/creation-…`). Its digest is in the record that who follows and the guard have in memory (`creation`). The end puts it back and names it in `files`; what the order left goes to `<order>/creation`. It is in `flow` because `rs/orders` has no room and `rs/create` is above it.
- If nobody ended the order, `create` refuses until `--stop`. If what was kept is another or gone, the record is taken away. Tests: `tests/bun/rs-create-orders.test.js`.
- An order that the Python began, stopped by the program, kept nothing: a record there is moved to `<order>/creation`, and it is said.

## Fix — An order could hide from its stop, or end another

- Who follows an order is found by the words of its guard, `order --step=guard <order>`, and not by the record. That of the record counts only without a guard (the Python), and never if it has the guard of another order.
- Every second who follows it compares the record and writes it again if it is another, missing or broken, unless the guard already took the end. A stop pins only the folder, the Git folder and the folder of the order.
- While somebody follows it, or it has the turn, it has not ended: for `--stop`, the panel and the page. With the panel gone during the help of the CLI, the CLI does not start.
- `order-more` asks Git by the worker; `create --look` and `--folder` leave the projects of the list out of `PATH`, by their names.
- On macOS a process that starts while another thread makes a pipe holds it (3 of 300 in the test): `base::process::start` starts one at a time.
- Tests: `tests/bun/rs-orders-stop.test.js`, and new ones in those of the panel, `create` and `base`. The crate `orders` has 177,999 of 178,000 bytes.
