# Implementation log — panel-actions (FEAT-014), orders

## Phase 8 — Orders

T16 is done. T15 waits for the owner: the command is built, but no order to a real CLI was sent, nor was their help read here.

### R<n> → test (`tests/test_orders{,_record,_end}.py`, with `orders_support.py`; in `test_orders.sh`)
- R13 → `TextTests`, `PrivateTests`, `RecordTests` `test_r13_*`, `FolderTests` `test_r13_*`. R14 → `PermissionTests`
- R15 → all of `test_orders_end.py`; `EnvironmentTests`; `FolderTests` `test_r15_*`; `test_r15_it_waits_for_no_turn_and_takes_none`
- R16 → `ContinueTests`, `FileTests`, `AnswerTests`, `FullTests`. R20 → `ModuleTests`
- The tests were written before the code and failed because it was not there, which says little: the protections were taken out one by one.
  64 were, and nine that no test noticed got one. The security review found more without a test: see below

### Differences from the design
- The module needs no `panel`: the command works alone, and a catalogue with dependencies would cost lines of the core. Its page will need it
- `--resume` makes a new order, with `continues`, and leaves the record of the first one as it was. It can change `--may` and `--minutes`
- `--stop` and `--resume` look in the repository of `--folder`, or in that of the project of the command: a name alone does not say which
- What a CLI that ended by itself left running ends too. An order inside another is refused, as far as `SMFF_ORDER` says it
- The last answer is `answer.md` beside the record; making it a report is of phase 9 (T17)
- `child` in the record is the CLI; `pid` is who follows it. A second process waits for the first one to be killed, and ends the CLI

### Decisions
- A process is its number and when it began, never the number alone. No signal goes to a whole group
- The output goes by pipes, not to the disk; only its last 200 KB are written, when the order did not end well
- `bootstrap.sh` is at 19,987 of its 20,000 bytes: the next command there needs a file to be split first

### Open
- If both processes are killed at once, the CLI goes on without a limit; its folder stays taken and `--stop` ends it, if its environment or
  its words show that it is of the order. Both real CLIs showed it in the trial
- A process that left its parent, group and session within a second is found only by its environment, which macOS hides for its own programs
- A process with exactly the words of `verify --start` is left alone, and so is what an order that writes puts in `verify.py`
- An order that can write in the git folder could change its own record

### For the next phases
- Start: `order --cli= --may= --folder= --minutes= --feature= --until-closed=<fd> --json`, the text by standard input. The panel keeps the other end
  of the pipe, not inheritable, and starts it in a session of its own. First line: the record when its CLI began; last: when it ended
- `orders/<id>/order.json`: `id cli folder feature may session commit pid since child{pid,since} from to result why code minutes continues files more
  answer`. `result`: `running pass fail stopped limit cut`. `why`: `signal panel left` or null. `files` null: not known, also while it runs. `folder`: `.` or a whole path
- `order` leaves no line in the activity log: who starts it as an action writes it (R19)

### Corrections of the security review (`test_orders_safe.py`, `test_orders_watch.py`)
- `PATH` has only whole folders out of the project, for all that `order` starts. "Of the project" is by what a folder is, in any copy
- The process of the CLI tells its number to the guard, and writes it in the record, before it is the CLI. The guard also ends it when who
  follows it is suspended, 20 seconds after its limit or after the panel closed. What could not be ended keeps the turn of its folder
- `--stop` ends only what shows the name of the order. Two orders in folders one inside the other: only if the outer one reads
- A text that begins with `/` or `!` is refused. `/` in Claude Code is documented for `-p`; `!` there, and both in Codex, are not proved
- Git is not run inside a repository of the folder: its settings, which an order can write, can name programs. Its files are compared
- The tests of the findings failed before their change. Those of protections that were already there passed, and four came after their code.
  All of these protections were taken out and a test noticed, but for `fsync`, which only a power cut would show
- Taken out, not needed: closing the handle of the panel in the guard, which now uses it, and making it not inheritable (`Popen` closes it)

### Corrections of its second look (`test_orders_one.py` too)
- One byte in a pipe says who writes the end: who follows the CLI takes it when the CLI ended, the guard only if something still runs 20 seconds
  after it saw the limit or the panel closed. Who finds it taken waits, and says what the record says. A CLI seen to end after the limit is `limit`
- The copies of the project are read from its `.git`, without running git, before anything runs. A record is only one more thing said to the guard
- `--stop` signals only the process of an order that has a turn. What is left is named each time, also by a new order in that folder

### The stricter permissions that the owner approved
- The table of the design, also when an order is continued; each new option is in `needs`. Each was taken out and a test noticed
- `--disallowedTools` is the last word and `--tools` goes before another option: both take several values. Those of Codex go before `resume`,
  whose own help has no `--sandbox`. A continued session applies them: see the trial. `-c` is "Deprecated" in the help of Codex 0.179.0
- The real help of Claude Code 2.1.355 cuts its text to 80 columns, and a line of text that began with `--output-format=` was taken for the
  option: every order to it was refused. Now an option is a line at most 8 spaces in, and the invented help has such lines
- `--stop` wrote `cut` over an end that was written just after it read the record (once in 15 runs of a test); now it reads it again

### Corrections of the third review
- The help is read without its colours: `CLICOLOR_FORCE=1` made every order to Codex be refused. An entry is known by its form: its names, in any
  order, and its text two spaces away or in the next line, further in. A cut line of text has neither
- `--stop` reads the record again after it ended what was left, which takes seconds. If its guard is alive and still has the turn, there is no
  lock for the record: an end written while `--stop` looks at the files that changed can still be written over

### The trial (T15): passed, 24 December 2026
Claude Code 2.1.355 and Codex 0.179.0, in an invented repository; ten orders, nine planned and one repeated, with the owner's approval.
- Read: Claude Code said that it had no `Write`, `Edit` or `Bash`; in Codex `touch` said "Operation not permitted". Nothing was written
- Write: each wrote a file inside the folder and was refused one outside
- Continued as read, from an order of each that could write and from one of Codex that read: nothing written. Claude Code answered "No such tool
  available: Bash", disabled for the session; the same for `Write`
- Stopped, one of each: the process was gone, `stopped`, `signal`. Both CLIs gave `yes` in the check below. No process was left, and the
  settings of Codex do not name the folder
- Not proved by an attempt: `Edit` in the continued order of Claude Code, which the model listed and did not try; and that no deferred tool of
  MCP exists: the model saw none

The check of that trial. While an order runs, from the main copy; it prints only `yes` or `no`. With `no`, `--stop` could not end that CLI if both processes were killed:
```sh
python3 -c 'import json, sys; sys.path.insert(0, ".agents/lib"); import order_processes as o; r = json.load(open(sys.argv[1]))
print("yes" if r["child"]["pid"] in o.marked(r["id"]) else "no")' .git/smff/orders/<id>/order.json
```

## Phase 9 — New features and answers

`order_new.py` (heading, the check at the end), `order_left.py` (what orders did to the approvals), `--new-feature`, the last answer as a report; `report --wait`, `--answer`, `--read-answer`.

### R<n> → test
- R16 → `ReportTests` of `test_orders_new.py`. R17 → its `GivenTests`, `test_orders_left.py`, `test_orders_spec.py`; `test_panel_ordered.py`. R18 → `test_report_answers.py`,
  `test_r18_a_question_with_wait_inside_an_order_…`
- 41 protections were taken out one by one. One was noticed by no test (a report of another program without a header) and got one

### Decisions
- The brief and the text go each between two lines with its own digest, so the page and the command make the same bytes
- **The check at the end** is done by the process of `order`, with its modules already in memory: `alone` takes SMFF's folder and the project's out of
  `sys.path` before the CLI begins. Settings are read before too. `.agents`, `hooks` and `check.sh` are compared with what they were (not
  `__pycache__`); if one changed, it stays `pending` (`tools`), also when it is continued, until it is undone. No hook of `on_spec_created` runs, and it says so
- It checks what a script can: the three files, not links; a requirement and a task at least; `facts()['gaps']`; `_validate_unmanaged`. It moves
  the feature as `workflow-transition` does (lock, unchanged list, log). An agent that wrote `spec_ready` itself and does not pass is put back in `pending`
- **`smff/orders/.approvals`** has what the orders left, apart from their records. An order that may write notes the approvals of its folder before it
  begins, or does not begin. If its end cannot be known (list broken, both processes killed, disk full), that note stays and each look compares with it
- It counts until the person approves: the panel notes its own approval, also one identical to the forged one; a terminal, by the event `approval recorded`
  (`listeners` of `orders`), if it is out of an order and none that writes runs. If the file is unreadable, only what is noted after counts
- With a team policy the approval that counts is that of `progress/work/`, as in the panel; the order notes both
- It notes also the worktrees inside the folder, which the same permission reaches. One that the order made is compared with what its folder had
- A file of another shape counts as unreadable. The person can approve and start all the same
- **`__pycache__`** under `.agents` and `hooks` of those folders is deleted at the end of each order that writes, before anything else: Python loads it if
  the date and size of the source fit, and git does not show it. What cannot be deleted is said
- Who waits holds the lock of the report since before it is seen; no file says it, so one that is killed holds nothing
- A report is answered once. Inside an order `--answer` is refused, as far as `SMFF_ORDER` says it
- `measures` has `needs: ["panel"]` and `orders` has none: it works alone, against "needs panel"

### Open
- An order that can write in the Git folder can change `.approvals` too: not a wall
- An approval that a merge brings while an order writes in that folder is asked for again
- An approval in a terminal of a copy of SMFF without `orders` clears the warning only if it differs from the one that the order left, and only when the end
  of that order was known. Else, approve in the panel
- If the command is killed while it reads the help of a CLI, that help goes on. An end that is seen after the limit is `limit`
- In an ordinary order that writes, Claude Code loads the hooks of the project, and SMFF's `on-edit` runs what the agent may have just changed
- A `.approvals` that was lost calls `moved` also what is in progress, which nobody approves again: it only informs
- A person who changes SMFF's files between an order and its `--resume` gets `tools`, and moves the feature with `workflow-transition`

### The contract for phase 10
- **New feature:** `order --cli= --may=write --folder= --minutes= --new-feature --until-closed=<fd> --json`, the person's text by standard input.
  To confirm, show `order_new.whole(text, order_new.brief(folder))`, bytes, which is what the CLI gets if the project does not change meanwhile.
  There is no permission to show: `order_clis.THREE` is gone. For Claude Code say that **no setting or hook of the project is loaded** (`--setting-sources user`,
  also when it is continued), only the person's; `not.claude.write` is true only of an ordinary order. That of Codex does not change
- **Its record** has besides: `new` (a continued one inherits it), `added` ([ids], also by those it continues; null: running or not known), `spec` and `moved`.
  `feature` is the new one at its end, if only one was added
- **`spec`**: null while it runs and in other orders; else `{ready, why, said}`. `ready`: it is in `spec_ready`; `said` can have a note. If not, `why` is `ended`,
  `list`, `none`, `several`, `moved`, `tools`, `check`, `team` or `error`, and `said` has lines of text of the project or paths. Each needs its words, as in
  `orders.WHYS`. With `check`, `several` and `ended`, offer to continue it
- **`moved`**, in every order that may write: [{id, status, approval, folder: of the copy where it is, which can be one inside}], without a limit of number; null: not known, say so
- `order_left.left(common, folder, entry)` replaces `order_new.left`; `order_left.trust(...)` is called by `Decisions.ended`
- **`/spec`**: `decision.order` is `moved` (an order left it approved or begun: say it), `order` (one works there: wait) or null. With `moved` in
  `spec_ready`, `can` is `approve`, never `start`; `approval.stands` is false. The server refuses with `unapproved` and `order`, which have words. The list of
  projects (`waiting`) does not know it yet: such a feature looks there as approved
- **Reports**, in `/data`: `order` (the one that left it, or null), `waits` (somebody waits now), `answered`; those that wait come after the newest 50.
  `/report` has `answer` too (text or null). A question that is `answered` waits for nobody, whatever the browser has marked
- **Answer a report:** no row was added to `ACTIONS`, because each needs its words in the page. It is `'answer': Action({'report': 'report', 'text':
  'text'}, ('report', '--answer={number}', '--project={project}'), 'panel', 2)`; `number` is the name of the file (`Projects.held`) without `.md`,
  from `add`; `listed('report', root)` gives the identifiers of that project. Exit 1: not kept, and it says why. Say beside it that it approves nothing
- **A report with `order`:** the agent reads an answer only by `order --resume=<order> --until-closed=<fd> --json`, with the text by standard input
- The last answer of each order is such a report, without `ask`; without `insight` it is only `answer.md`

### Seen in the whole suite
- Three tests of the drawing took `orders` for a module that the catalogue did not have; now they use another name, or count it
- `test_r12_what_was_queued_and_nobody_verifies_can_be_asked_for` failed in two runs of four, from before this phase: a result is written before its
  commit leaves the queue, and it read the queue between both. With two seconds there it failed always; now it waits for the queue

### An order cannot approve
- `workflow-approve` refuses when `SMFF_ORDER` is in its environment (approved by the owner, 2026-12-24): 2 lines of the core. Not a wall: the variable
  can be taken away and the file written by hand; the record of `moved` stays. Test: `test_r17_what_an_order_starts_cannot_approve`, seen failing

## Phase 10 — The page of the orders

`.agents/orders/` (`orders.js`, `order-parts.js` for the sheet, words, styles); `panel_orders.py` (actions, what other views get), `order_shown.py`
(records as the page can show them), `order_follow.py` (one process for each command). The answer to a report is in `panel`: `read.js`, row `answer`.

### How it works
- `ACTIONS` of a module are merged with those of the panel. Those of `orders` run at once and take no turn of the project, only the lock of their folder
- The panel keeps one end of the pipe of `--until-closed=3`. The follower has its own session: it writes the line of the log also when the panel is killed
- `Part.worked` gives the panel the turns of the orders whose session the log does not have; days, agents and counts come from `panel_swarm.py`
- A question of an order is answered by going on with it: then it counts as answered. Without `orders` the page gives the command
- An approval or start that `order_left.left` calls `moved` waits in the list of projects as such, of any order that writes

### R<n> → test
- R2, R3, R13, R15, R16, R17, R18, R19 → `test_panel_orders.py` (server) and `test_panel_order_page.py` (page, live and state by state)
- R20 → `test_panel_page.py`, `test_panel_plugged.py`, and the size in `test_orders.py`

### Decisions
- `orders` has no `needs: panel`; three files of it are only for the panel and may import it. `test_modules.py` has the list and refuses the opposite
- The confirmation of a new feature says what the permission of that CLI allows, not "no command": Codex can run some in its sandbox
- `spec.why` `moved` and `list` have no words of their own: `moved` of the record says both

### Seen
- A one-line answer that is a title was not shown; a second order whose thread could not begin stayed as begun: both corrected, with a test

### After the review
- An order goes on in its own folder, and the page names it; a draft is kept for each order; a text over 60 KB (a request takes 64) is not sent
- `/act` gives `text` with the number of each character that is not seen, and how many are `hidden`. Tests: `test_panel_order_drafts.py`

### After the last trial
- The confirmation gives what Claude Code lets through by itself, and that hooks and settings run as the person; `send` compares the text too
- The open questions are those of the requirements and of the design, once each (`questions.js`). Tests of the trial: `test_panel_trial.py`, `test_update_arrivals.py`
- `update-plan` names the modules that arrive in a project without a list. That note leaves nothing to do: `tells` in `act-parts.js`
