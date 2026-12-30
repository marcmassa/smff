# Panel — refusals of its Python and helpers

Files: `x:12` is `.agents/lib/panel_x.py`; `P` is `panel.py`; `h/` is `panel-rs/src/`. Rules P1 to P12: `panel.md`. **The words in code are read by the page: they do not change.** "There": the rule is in Rust already; the join must not lose it. "Make": it is in Python today.

## 1. Requests (there)

| Where | It refuses | Rule |
|---|---|---|
| P:126, 129, 150, 165, 183 | another `Host` or `Origin`, no secret or a wrong one: 403 | P1 |
| P:142-146, 155, 161, 163, 175 | another method 405; an address that is not there 404 | P1 |
| P:174, 181 | a value that is not valid 400; bodies in pieces | P3 |
| actions:77, 79, 81, 87 | not JSON 415; no length, or two 411; over 64 KB 413; broken 400 | P1 |
| P:55, 58, 61 | an optional part that is a link, broken or of another version: left out, said | P9 |
| P:242-244 | the port is taken; none of 50 is free: 1 | section 1 |
| P:289, 291 | `--json` without look or find; a port that is none: 2 | section 1 |
| P:303 | any other error: 1 | section 1 |

## 2. Confirming (codes there; preparation, make)

| Where | It refuses | Rule |
|---|---|---|
| actions:154, 157 | a list that cannot be read 400; `system` | P8, P9 |
| actions:162, 169, 213 | `request`: another shape, or values that are not text | P3 |
| actions:166 | `action`: not in the table | P3 |
| actions:173, 185, 188 | `value`: missing, empty, NUL, half a character, or not one that the page was given | P3 |
| actions:176 | `other`: more values than needed | P3 |
| actions:177 | `name`: a project that is not listed | P3 |
| actions:217, 313 | `closing` | P11 |
| actions:219 | `code`: not known, used, or over 10 minutes | P2 |
| actions:269 | `gone`: left the list while it waited | P2 |
| actions:305 | `lost`: the one that ran it died without its end | P9 |
| run:46, 84 | `gone`: not there, or another folder with that name | P2 |
| run:91 | `done`: the same ended after this was confirmed | P4 |
| run:96 | `busy`: another action has the turn; `turn`: its file cannot be used | P4, P11 |
| run:206 | `system`; ends `fail`, `limit`, `lost` | P9 |

## 3. Look, find and the list (make)

| Where | It refuses | Rule |
|---|---|---|
| look:26-30, 56-86 | `empty text relative windows gone file closed root home` | P9 |
| look:103, 111 | no Git; its settings too large, too slow, not understood: not trusted | P9 |
| look:139-144 | Git settings in another folder: said | P9 |
| look:220, 234, 381 | a broken manifest; more programs than shown; `--add` says the reason | P9 |
| add:94, 97, 107 | `request`; the reason of the path; `system` | P3 |
| add:100 | `closing`; `stuck`: disks that do not answer; `busy`: another search | P9 |
| add:143, 146 | `done`: in the list already; `gone`: not as it was seen | P2 |
| add:158 | an order runs there: 3, all stay | P5 |
| add:160 | not known whether one runs: said, and it leaves | P9 |
| list:63, 67 | cannot be read; not version 1: nothing is written | P8 |
| list:111 | another program is changing it | P8 |
| list:137, 157 | one has no SMFF; one is not in the list: nothing changes | P8 |

## 4. Decide and verify (make)

| Where | It refuses | Rule |
|---|---|---|
| decide:86, 92, 214 | `list`: the feature is not in the list, or the list is broken | P9 |
| decide:103, 157 | `tool`, `factory`: no SMFF, or without that module | P12 |
| decide:105, 110 | `apart`: the spec is in another folder; `spec`: it cannot be read | P6 |
| decide:118 | `team`: active `team_policy`. The reason is now "retired", without people or command | P12 |
| decide:119, 159 | `old`: its SMFF cannot say which text was read, or lacks the options | P12 |
| decide:164, 172 | `main`: no main line, or it cannot be read | P9 |
| decide:219 | `sign`: a name with something that is not seen | P6 |
| decide:237 | `unanswered`: an answer that is empty or no text. Which questions there are, only the page knows: `{}` passes | P6 |
| decide:243 | `answered`: a report that has its answer | P4 |
| decide:249 | what is open: its table | P5 |
| decide:256, 258 | `order`: one works in that feature; any reason above, but starting goes on with `team` and `old` | P5 |
| decide:260, 263, 266 | `stage`, `unapproved`, `approved` | P6 |
| decide:268 | `unread`: the page does not say `requirements,design`. The server takes its word | P6 |
| decide:271, 273, 279 | `text`, `tasks`: changed since they were read | P2 |
| decide:281, 283, 285 | `tip`: another commit; `queued`; `verified`, `unverified` | P2, P4 |
| decide:297-301 | it ended well but the list does not say it: told as not done | P9 |
| open:37, 56, 116 | an order whose record does not say who runs; any fault: `unknown`, which stops | P5 |

## 5. Update (make; reading of plans, there)

| Where | It refuses | Rule |
|---|---|---|
| update:73 | something is open: its table | P5 |
| update:78, 80, 82 | `release`, `moved`: the main line is another; `ahead`: the project is newer | P2 |
| update:96 | `large`: the plan was cut | P2 |
| update:111-125, 172, 200 | no plan: `checkout folder release origin record ahead plan` | P9 |
| update:178 | `needs`: another module asks for it | P3 |
| update:242, 246, 254 | a file that was not listed; `moved`; cannot be read | P3 |
| update:252, 261, 263 | `blocked` (a link), `large`, `binary`: not shown | P7 |
| exit 3 | `changed`: the project is not that of the plan | P2 |

## 6. Orders and create (make)

| Where | It refuses | Rule |
|---|---|---|
| orders:90, 164 | not there; `over`: nothing to stop | P3 |
| orders:169, 172 | `minutes`; `cli`: the agent program lacks what the permission needs | P3 |
| orders:174 | `session`: it runs, or there is nothing to continue | P4 |
| orders:176, 179 | `order`: one in that folder, or what is left of it; `unfinished`: a cut update, only for one that writes | P5 |
| orders:191 | `closing` | P11 |
| create:46 | `stuck`, `silent`: a disk does not answer | P9 |
| create:99 | `unsure`: it may be a creation | P9 |
| create:101 | `strange`, `begun`: in a creation that is not over, of all actions, only what its step asks for; always `order-stop`, `answer`, `remove`, `add` | P5 |
| create:103, 105 | `changed`: another step or page; an order that is not the last one is continued | P2 |
| create:107 | `unasked`: the text is not that of SMFF | P2 |
| create:118, 122 | `gone`: the place is not as seen; `value`: agent programs | P2, P3 |

## 7. Reading (there)

| Where | It refuses | Rule |
|---|---|---|
| files:104, 115, 122, 131, 155 | a link that leaves; no file; too large; no JSON; over 5,000 entries | P7 |
| files:185-195, 214 | log lines that are not valid: counted; a busy file | P9 |
| git:68-93 | closing; no Git; over 64 MB; over 20 s; it fails | P7 |
| git:111, 177, 180 | no working tree; a false `.git`; a split index | P7 |
| read:189-221 | absent, broken manifest, nested; worktrees left out | P9 |
| framework:78, 105 | over 20 MB; a cache that is not yours | P7 |
| framework:171, 203, 209 | a release that changes; no main line; it failed, again after 60 s | P9 |
| features:37, 184 | no list; specs over 15 s | P9 |
| projects:73, 154; model:323; read:218 | not from a checkout; one is broken; approvals not known | P9 |

## 8. Only in the helpers of the Rust panel (make in Rust)

| Where | It refuses | Rule |
|---|---|---|
| h/act.py:46 | `slow`: over 25 s to prepare | P9 |
| h/act.py:62-90, 199, 278-345, 420, 452; h/execute.py:29, 108, 116, 226 | `changed`, `inputs`: a text, program, setting, hook or folder is another, or too many to look at (50,000 files, 128 MB) | P2 |
| h/act.py:122-133 | `release`, `moved` | P2 |
| h/act.py:172-207 | `gone`, `layout`: worktree or Git folder that do not match | P2 |
| h/act.py:220-249 | `done`, `gone`, `action`, `request` | P3 |
| h/act.py:363-412 | `tool`, `name`, `gone` of a report or a program | P3 |
| h/execute.py:42, 88 | `turn`: a link, another owner, open to others | P11 |
| h/execute.py:49-68; h/turns.py | `damaged`: never reset, names its file | P11 |
| h/execute.py:77, 93, 100, 164, 216 | `gone done busy closing`, again at launch | P2 |
| h/execute.py:169, 174 | `log`: where the output goes is not safe; `system` | P7 |
| h/execute.py:213 | `order`: approve, answer or sign from inside an order | P6 |
| h/optional_actions.py:26-59, 118-130, 235 | `unsure`, `changed` of a creation | P2 |
| h/optional_actions.py:102 | `order-record`: damaged | P5 |
| h/optional_actions.py:161-185; h/cli_help.py | `cli`: a program inside a listed project, or run by one that is | P2 |
| h/optional_actions.py:198-209 | `gone`: the folder of an order is not a worktree of that project | P2 |
| h/optional_actions.py:352-371 | `changed`: before `create-finish`, a program, script or hook of the creation, or of its copy, is not byte for byte that of this SMFF, or its catalogue has `quality_checks` or `hooks` | P2 |
| h/optional_actions.py:235 | `unsure`: too many worktrees to know which programs are of a project. A stop goes on, and looks at each program | P2 |
| h/optional_actions.py:78-87, 144, 316, 381-397 | `name gone changed closing` | P2 |
| h/act.rs `finish_preview` | `changed`: asked again with the same words, the command looks the same and an input is another. The code of before goes | P2 |
| h/order_entry.py | the text or the program changed before the start: nothing runs | P2 |
| h/place.py, h/step.py | too many files or folders; a link; it changed: not known | P9 |

**Goes:** decide:118 in part (roles, people, command) and "no Python 3.10" of `bootstrap.sh`.

## What is open, and what it stops

Asked when it is confirmed and again at its turn. "Warns": shown, and it goes on.

| Action | An order that runs | A verification | A cut update | Not known |
|---|---|---|---|---|
| plans | warns | warns | warns | warns |
| `update modules take keep` | stops | stops | stops | stops |
| `undo` | stops | stops | it repairs it | stops |
| `approve start` | stops if it is of that feature | goes on | stops | stops |
| `verify` | goes on | goes on; `queued` if of that commit | stops | stops |
| `verify-again` | goes on | stops | stops | stops |
| `order order-new order-more` | stops in that folder | goes on | stops if it writes | goes on, **and says nothing** |
| `remove` | stops, 3 | goes on | goes on | said, goes on |
| `answer order-stop add` | goes on | goes on | goes on | goes on |

A session of an agent, and a log that cannot be known, only warn.

## What protects without words

- **Approval, in order:** the texts are looked at; the command compares the digest under its own lock; the list is read again (`recorded`: true, false, `tasks` if the tasks changed after the confirmation, null); then the orders are told that it is of the person (`person` of `.approvals`), and the name is kept. Its evidence: `panel, <date>: requirements and design read to the end; Q1: as proposed; Q2: <answer>`. If the tasks are not those that were read, the confirmation shows it. One without a name counts for none.
- **Taking off the list:** orders are looked for before, and again once it is out: if one began, it comes back to its place.
- **An update whose time ended** but said its result is good. A plan serves 10 minutes, and until something else is done there.
- **Taking SMFF's file** is tied to the digest of the text that was shown.
- **What commands get:** the variables of the panel, but `ROOT_DIR`, `HARNESS_VERIFY_DIR` and those that lead Git elsewhere, and `HARNESS_AGENT=panel`. They never go in arguments, turns or answers. The text goes by stdin.
- **`repeat.log`:** the old one is deleted, not written over, as another may write in it; new, 0600. That verification has 3 s to say that it cannot, frees the turn and goes on alone.
- **Closing** (INT, TERM, HUP): nothing new is taken, what waits is refused, it waits for the command that runs. A second signal leaves that one running alone.

- **Turn:** a lock on a file for each folder, by what it is and not by its name; the child keeps it. In the list, `panel.lock`, and it is read again with the lock.
- **Order:** the turn, all is looked at again, the seal, then the command. The end is written before the turn is free.
- **List:** new file and rename; a link is followed to its target.
- **Release:** made apart, sealed, renamed; one panel at a time; 0700; read again if it changed.
- **Processes:** each action in its own group; at its limit it is interrupted, after 120 s killed. What it leaves running is killed at the end (Rust; Python lets it live), but not a verification, which goes on by itself. An order hangs from a pipe: if the panel dies, it stops.
- **Limits:** action 15 min (plan, decision and verify 2, finish 5, add 1); output 200,000 bytes shown, 8 MB on disk; look 5 s, search 20 s and 100,000 folders; 128 requests, 8 Git, 4 looks, 1 search, 4 confirmations; 10 s for a body; an order has 90 s to begin and, at closing, 45 s to end; 100 codes at once, 100 ended actions and the last 1,000 looked folders kept.
- **Git:** no hooks, monitor, downloads, questions nor filters; no `GIT_*`; settings of orders can stop a read.
- **`PATH`** for agent programs and for `create` leaves out projects of the list and their worktrees, also through a link, and the interpreter that a program names.
- **Files:** opened without links from the folder above; no pipe is waited for; it is the same file after reading.
- **Page:** strict policy of contents, no caches; text never as HTML; a yes counts only once the confirmation was drawn and still for 1 s; a double press, or a new size of the window, begins the wait again. Before it sends, it asks again and compares command, text, what is open, reason and tasks: if one is another, it is shown again.

## Doubts
1. Sections 1, 5 and 7 are told "there" by the list of gaps of `panel-rs`; no test was run.
2. The JavaScript was read in part: its texts and what can be pressed.
