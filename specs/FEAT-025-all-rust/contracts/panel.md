# Panel — crates `panel` and `look`

A page of this computer to see all the projects and press SMFF's buttons. Its functions, one by one: `panel.functions.md`; none is lost but the card of `team`. Refusals: `panel.refusals.md`.

## 1. Commands
`panel [--port N | --look <folder> | --find <folder> | --add <folder>... | --remove <folder>...] [--json]`; hidden `--root`.
0 done, also Ctrl-C of the page; 1 `[FAIL] panel: …`; 2 usage; **3 not taken out: an order runs there**; 130 Ctrl-C while it looks.
It prints `panel: http://127.0.0.1:<port>/#<secret>`: 4747, or the next free of 50. `--look --json` is one line (`folder, shown, is, of, why, left, programs, hooks, command, can, place`). `--find --json` is many: `{to: found|copies|closed, one}`, `{last, seen}`, and the whole.

**Addresses.** GET `/`, its files, `/data`, `/line`, `/agents?day`, `/modules`, `/measures`, `/report?id`, `/spec`, `/tip`, `/plan`, `/update`, `/difference`, `/action?id`, `/orders`, `/order`, `/create`, `/place`. POST `/act` (`{action, project, …}` gives a code; `{codes}` runs it) and `/look`. The page is kept as it is, so they and their fields are too.

**Actions**, all other commands of SMFF: `plan update modules-plan modules undo take keep`, `approve start verify verify-again answer`, `add remove`, `order order-new order-more order-stop`, `create create-agree create-finish create-own`.

Callers: `docs/panel.md`, `INSTALL.md`, `README.md`, `help.txt`.

## 2. Files
- **List** `~/.config/smff/panel.json` (or `$XDG_CONFIG_HOME`): `{version: 1, projects: ["~/a", "/b"], name?}`, up to 1 MB. Lock: `panel.lock`.
- **Turns** `turns/<dev>-<ino>`: `{running: {…}|null, ended: {what: time}}`, 0600.
  What a crash cut keeps its row there with `state: lost` and `cut: time`: it is told for 10 minutes, and what was asked for before is refused as `cut` (review, 2026-12-30).
- **Releases** `~/.cache/smff/releases/<commit>/{release,seal}`; deleted after a day without use.
- **Writes in a project**, besides what its commands do: the line `action finished` of the log (`action, result, seconds`, feature), but for plans, the list and `create`; and `repeat.log` of a repeated verification.
- **Browser:** theme, and what was read and answered (3,000 marks).
- **Reads** of a project: `feature_list.json`, specs, `activity.jsonl` and `tests.jsonl`, `reports/*.md`, `orders/*/order.json`, results of verifications, `installed.json`, journals of updates, `review-copy.json`. It accepts fields it does not know.

## 3. Safety
- **P1** Only this computer: `127.0.0.1`, exact `Host`, own `Origin` (a GET can have none), a new secret each time, in `X-Panel-Secret`; only the page and its files go without it. No file of a project is served.
- **P2** What runs is what was shown: a code of one use, valid 10 minutes, tied to the exact command, its input, the folder, the texts, the plan, and the settings and programs that act. All is looked at again when yes is pressed and at its turn: a change that is not seen is refused too.
- **P3** Only values that the page was given can be asked for. The page never writes a command.
- **P4** One action at a time in a project, also between panels; a panel runs its own one by one. Orders and their stop wait for none: each folder has its turn. What was done after the confirmation is not repeated.
- **P5** What is open stops what could spoil it: the table "What is open" of the refusals, exactly. No more: approving goes on during a verification. What only warns is shown.
- **P6** Approving needs both texts read to the end, all questions answered and a name. It is never done from inside an order. What was done is read in the list of the project, not in what the command said. One that an order left does not count until the person approves.
- **P7** To look runs nothing of a project: no hooks, filters nor downloads of Git; no link leaves it.
- **P8** The list is never written over when it cannot be read: then only stopping an order works. Adding is all or none; an empty list gets first the project of the panel.
- **P9** What is not known is said, never taken for good. A slow or broken project hides no other.
- **P10** Text of a project is only text; what is not seen is shown by number; secrets in addresses are hidden.
- **P11** An order stops if the panel dies; a verification and any other action go on, to their limit. What an action leaves running is ended. A damaged turn stops actions and names its file.
- **P12** A project of this version (`"gates": 1` in its catalogue) and one of the version of before are both read and served. One with active `team_policy` approves nothing here, and it says why.

## 4. What is there, and what is missing
**There** (`panel-rs`): server, page, all readings, history, releases, the queue and its codes. **Missing**, in Python: look and find (`panel_look`, `look.py`); changing the list; preparing, sealing and running an action (`act.py`, `execute.py`, `turns.py`); decisions; update; orders and create (`optional_actions`, `order_*`, `cli_help`, `step`, `place`).

**Size (bytes).** `look`: 19,500 there and some 61,000 to make; limit 83,000. `panel`: 493,000 there and some 136,000 to make; **its limit is 600,000** (the owner, 2026-12-30, after phase 39: 529,482 bytes). With the orders it had 602,400, and create was missing: what reads orders and creation goes to a crate of its own, `desk`, with a limit of 60,000, and **the limit of `panel` is now 580,000** (the owner, 2026-12-30). To make is a supposition: 1.75 for each byte of Python. Unit tests go to `tests/` of the crate, or they count. It is measured after phase 39, and more is asked to the owner then. What could make it smaller: the readers of orders and create in their own crates (some 42,000), and what repeats `base` and `kernel` (some 102,000).

## 5. What changes
| Change | Why |
|---|---|
| The card of `team` goes, with `team` in the drawing. Reason `team` says it was retired | decided |
| A project is known by its catalogue, not by its Python files; those of before, as today | P12 |
| Optional parts (orders, create, measures) are known by the modules, not by `panel_*.py` | R2 |
| A verification says `zones` or `whole` | R15 |
| Python is not needed; without the program: the order that solves it, 2 | D6 |
| Texts that name Python change | R2 |

Slow today: first history of a project, making a release (up to 300 s), search (20 s), plans. Sizes that matter: projects, commits, worktrees, log lines.

**Decided after the second reading:** the server looks for the questions of the spec by itself, and refuses an approval that leaves one without answer, whatever the page says. An order that writes begins with a warning when what is open cannot be known.
