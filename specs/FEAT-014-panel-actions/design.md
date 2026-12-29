# Design — Decide and give orders from the panel

> Technical decisions to implement FEAT-014. Its phase 1 needs only FEAT-012 (the record of generated files). From phase 2 it
> needs FEAT-013 up to phase 10; its phase 6 needs phase 12 of FEAT-013 (the drawing) and its phase 10, phase 11 (the agents).

## Summary

The page does not learn to do anything new: it runs the commands that SMFF already has, one at a time, and shows what
they say. A table in Python says which ones, what each needs and where it runs; a request can only name a row of that table
and things that the panel has listed. What makes an update safe goes into the commands `update-*`, so that the terminal gets
it too. Two things are new: the command `order`, which runs an agent CLI without a screen, and `report --wait`,
which gives an agent in a terminal the answer that the person wrote in the panel.

The update comes first, because it is the action that is repeated once per project.

**Supersedes in FEAT-013:** the server answers `POST` too, only at `/act`; a verification may go on when the panel closes; the
answers are kept beside the reports, and one that waits is not dropped among the newest 50; the module may reach 540 KB
(R21 said 200); the orders are another module, `orders`, of 140 KB at most, and the page of measures another, `measures`, of 60 KB
at most, without which its tab does not appear. Its R4 stays for looking: only a confirmed action writes in a project or runs its commands.

## Affected Files

| File | Action | Reason |
|---------|--------|-------|
| `.agents/lib/update.py`, `update_modules.py` | modify | `fleet`: safe applying, undoing by identifier, `--render`, `--modules` (R4, R5, R6, R7, R9) |
| `.agents/lib/update_journal.py` | create | `fleet`: applying and undoing leave `update.py`, which is near the 20,000 bytes of a file (R4, R5, R6) |
| `.agents/lib/panel_actions.py` | create | the table of actions, its checks, the turn of each project (R1, R2, R3, R12, R19) |
| `.agents/lib/panel_update.py` | create | the export of a commit, plans, differences, what is open (R4, R7, R8, R9) |
| `.agents/lib/orders.py` | create | module `orders`: the command `order`: starts, limits, stops and continues a CLI (R13, R14, R15, R16, R17) |
| `.agents/lib/panel.py` | modify | `POST /act`, `GET /plan`, `GET /difference`, `GET /order`; waits for the running command when it closes (R3, R15) |
| `.agents/lib/panel_read.py` | modify | open orders and sessions (R8, R13) |
| `.agents/lib/reports.py` | modify | `insight`: `--wait`, `--answer`, `--read-answer` (R18) |
| `.agents/lib/workflow_cli.py` | modify | core: `workflow-approve --spec-digest` refuses another text, and the command refuses inside an order (R10, R17) |
| `.agents/lib/events.py`, `.agents/schemas/activity.json` | modify | the event `action finished` (R19) |
| `.agents/panel/act.js` | create | the sheets of confirmation and the plan |
| `.agents/lib/panel_orders.py`, `.agents/orders/` | create | module `orders`: its rows of the table of actions, and its page and words, which the panel serves only when the module is there (R13, R20) |
| `.agents/panel/{projects,read,agents,modules,text}.js`, `style.css`, `index.html` | modify | where each action starts |
| `measures.js`, `text-measures.js`, `chart.css`, `panel_measures.py` | move | module `measures`; what other pages share, `chart.js` and `day.js`, stays in `panel` (R20) |
| `.agents/schemas/modules.json`, `.agents/bootstrap.sh` | modify | the new files, the modules `orders`, with its command `order`, and `measures`, which needs `panel` (R20) |
| `panel_{run,projects,open,lines,decide}.py`, `update_{files,render,text}.py`, `order_*.py`, and the pieces of `act.js` and `decide.js` | create | the same work, in files under 20,000 bytes |
| `docs/panel.md`, `docs/orders.md`, `docs/maintenance.md`, `docs/telemetry.md` | create, modify | the actions, the permissions, the new options, the event |
| `tests/test_update_safe.py`, `tests/test_panel_actions.py`, `tests/test_panel_update.py`, `tests/test_orders.py`, `tests/test_panel.sh`, `tests/test_reports.py`, `tests/run-suites.sh` | create, modify | tests of R1–R20 |

## The actions

"Whose" says which copy of SMFF runs the command: the panel's, with the project as an argument, or the project's own.

| Action | Command | Whose |
|---|---|---|
| Update | `update-apply <project> --release=<export> --plan=<digest> --render` | panel's |
| Change the modules | the same with `--modules=<list>` | panel's |
| See a plan | `update-plan <project> --release=<export> --render --json`, with `--modules=<list>` for the modules | panel's |
| Undo it | `update-restore <project> --id=<update> --through=<last thing accepted>` | panel's |
| Take SMFF's file, keep the project's | `update-accept <project> --release=<export> --current=<digest seen> -- <file>`, `update-keep <project> -- <file>` | panel's |
| Approve | `workflow-approve --feature-id= --reviewer= --evidence-ref= --spec-digest=` | the folder of the spec |
| Start | `workflow-transition --feature-id= --target=in_progress` | the same |
| Verify, repeat it | `verify --queue --start <commit>`, `verify --fresh <commit>` | project's |
| Order, new feature | `order --cli= --folder= --may=read\|write --minutes= [--new-feature]`, text by standard input | panel's |
| Answer an order, stop it | `order --resume=<id>`, `order --stop=<id>` | panel's |
| Answer a report | `report --answer=<id> --project=<project>`, text by standard input | panel's |

```python
# .agents/lib/panel_actions.py
ACTIONS = {name: Action(needs, command, whose)}   # the table above; no command is made in any other place
def confirm(name, request, listed) -> dict        # what the page shows, with a one-use code
def run(code) -> dict                             # an identifier, at once; `/action` gives its result. Refuses a used or unknown code
```

`confirm` checks each name against what the panel listed and keeps the command, whole, in memory for 10 minutes. `run` gets the
code, and the secret as every request, so what runs is what the page showed. Before sending it the page asks for the confirmation
again, and if it is not the one the person read, it shows the new one and sends nothing. Values travel as `--name=value` or after
`--`. The turn of a project is a file lock in the person's configuration folder, so two panels respect each other. Actions
of several projects run one after another. Commands run in a session of their own: closing the panel does not
cut one in the middle, the panel waits for it. Repeating a verification runs detached, with its log, and frees the turn. Only the last commit of the main line is verified.
An order takes only the lock of its folder, never the turn, and stopping it waits for nothing; it is the one command that ends
when the panel closes.

A project with an older SMFF may lack a command or an option (`--spec-digest`, `verify`): the page says "update the framework
first" and never runs the command without it. Every command loses `ROOT_DIR` and `HARNESS_VERIFY_DIR` from its environment.

**What R3 does not stop:** a program of the same person. It can already run these commands, and it could read the address of the
panel in the terminal, in the browser or, if an agent opened the panel, in its session. `docs/panel.md` says so.

## Updating

**The release** is an export of the checkout's main line, one folder for each commit, given with `--release`: files that are not
committed never travel. `run` compares main with the commit of the plan first; if main moved, the page asks for the new plan. A project whose SMFF is
newer than that main line is not updated.

**In the commands `update-*`**, for the terminal too:

- `update-apply` that fails halfway restores at once, and says so. Today it leaves a mixture and a journal in `started`.
- `--render` renders, after applying, each CLI that the project has generated, with the project's own `bootstrap.sh`, already
  updated. Before that it copies all the generated files to the journal, and `update-plan --render` names the ones that somebody
  edited: they are replaced, and undoing returns them. In a project without the record of FEAT-012, the edited ones are
  those that its own `<cli> --check` reports before the update. The journal keeps, before and after, every file that the render
  writes or removes; undoing deletes the ones it created. A render that fails counts as an update that fails.
- `update-restore --id` returns that update and what was accepted after it, and keeps the paths of `update-keep`. If a later
  update exists, it refuses. Without `--id` it takes the newest, as today, and returns the generated files too.
- An identifier that exists gets a suffix, so the same change can be done again after changing it back; a folder without a journal,
  left by a cut before the first change, is discarded.
- `--modules` computes the plan as if the manifest had that list. The list enters the digest and the manifest becomes an
  action of the plan, with its text before and after: `modules`, and the commands that a module adds to it, as `export` does.
  A module that a setting needs is refused, not only noted, because `check.sh` would fail.

**Order of the page:** plan, confirm, apply, and then the different files one by one; a choice made before applying would
change the digest. A difference is read without following links, up to 200 KB; a binary file is only named; control and
direction characters are shown as signs. Nothing is committed: some projects do not keep the framework in git, and in the
others the person decides when.

**"Open" in R8:** an order that runs; a commit that is being verified; a journal in `started`; a session without an end in the last
12 hours. The last one may be a crash, so it is a warning and not a refusal. A project without `insight`, as in its first
update, has no log: the page says that it cannot know. Undoing waits for the same things, except the unfinished update, which it is there to repair.

## Approving

The page sends the digest of the requirements and the design that it drew, and which of them it showed to the end. The command
compares that digest under its own lock, so a text that changed in between is refused. The tasks are recorded as they are at
that moment, as today; if they changed since the page drew them, the confirmation says it. The person's name is asked the first time, proposed from `git config
user.name`, and kept in `panel.json`. The evidence says: "panel, <date>: requirements and design read to the end; Q1:
<answer>...". Its assurance is `declared`, as from a terminal.

A feature stays in `spec_ready` after its approval, and waits for the person again if its text changes. The page offers the next step, to start it, and then to send the order that
builds it. If the project moves the feature and its hook fails, the page says exactly that: started, and its hook failed.

## Orders

```json
{"id": "o-…", "cli": "codex", "folder": ".", "feature": "FEAT-014", "may": "write", "session": "…", "commit": "…",
 "pid": 4242, "since": "…", "from": "2026-12-21T19:05:12Z", "to": null, "result": "running", "minutes": 60}
```

`<git common dir>/smff/orders/<id>/`, 0700: that record, the text, the state of the folder at its start and the last answer; the
newest 50. The state is what `git status` lists, with the digest of each file, and `feature_list.json`, `specs/` and
`progress/` when git ignores them. The lock of a folder is a file there. `since` is when the process started: a record that says
`running` and whose process is gone is shown as cut, and blocks nothing.

| CLI | Start | Only to read | To change files | Continue |
|---|---|---|---|---|
| Claude Code | `claude -p --session-id <uuid> --output-format json` | `--permission-mode plan --tools "Read,Grep,Glob" --strict-mcp-config --setting-sources user --disallowedTools "mcp__*"` | `--permission-mode acceptEdits --strict-mcp-config --disallowedTools "mcp__*"` | `claude -p --resume <id>` with the same options |
| Codex | `codex exec --json -o <file> --sandbox <mode> -` | `read-only`, `--ignore-rules -c approval_policy="never"` | `workspace-write`, `--ignore-rules -c approval_policy="never"` | `codex exec --json -o <file> --sandbox <mode>` with the same options, then `resume <id> -` |

The text goes by standard input, and one that begins with `/` or `!` is refused. The table was checked against the help of both CLIs; when it is built it is proved with a small real
order of each kind, the continued ones too, because a permission that is accepted and not applied is worse than none. A CLI
whose help lacks one of these options is shown as not available.

The page says what each permission leaves out. Only to read means that the tools of the CLI cannot write; the hooks of the
project do not run in Claude Code, and in Codex they do if the person trusted the project, and they may. With `acceptEdits`, Claude Code denies the commands that the project's settings do
not allow, but for some that it lets through by itself; and as the agent can change those settings and the hooks, which run as the person, it can end up running any. With `workspace-write`, Codex may not write in the git folder of a worktree. So an order does not commit: its
changes wait in the folder, and the page lists them.

**A new feature** is an order with a fixed heading before the person's text: add an entry to `feature_list.json`, follow
`.agents/commands/spec.md` with it, leave it `pending`, and ask in the last answer what is not clear. It adds no permission for
any command. In Claude Code it also has `--setting-sources user`, so no setting or hook of the project runs, nor those that the project has for a new spec, and the heading says which
instructions of the project to read first. What `brief` prints goes in the heading, and when the CLI ends, `order` itself checks the spec and moves the feature
to `spec_ready`, with the code that SMFF had before the order. A spec that does not pass stays `pending`, and the page says why.
`workflow-approve` refuses inside any order. That is not a wall: an order that changes files can write `feature_list.json`,
where approvals live. So, when any order that can write ends, the page says which features
were moved past `spec_ready` or approved.

**The end.** `order` starts the CLI in its own process group. The panel gives it a second descriptor, apart from the text: when that
one closes, because the panel ended or was killed, it stops the CLI. From a terminal there is none, and it ends with its
terminal. Stopping lists the descendants by their parent, sends `SIGTERM` to the group and to
them, and `SIGKILL` after 10 seconds. A verification started with `verify --start` is the exception. The CLI gets the
person's environment without the secret of the panel and without the marks that a session leaves in its children: `CLAUDECODE`,
`CLAUDE_PID`, `CLAUDE_CODE_{SESSION,CHILD,MESSAGING}_*`, `CLAUDE_CODE_ENTRYPOINT`, `CLAUDE_CODE_EXECPATH` and those of Codex. The person's own settings, such as `CODEX_HOME`, stay. Files already changed stay, and the page offers to continue the session:
that is another order, which names the first one.

## Answers

`report <file> --ask "…" --wait [--minutes N]` leaves the report, prints its identifier and waits; the page writes
`<id>.answer.md` beside it, and the command prints it. An agent CLI that runs commands in the background gets the answer as the
output of a command. `report --read-answer=<id>` prints it later. Inside an order, which it knows by `SMFF_ORDER`, `--wait` does
not wait, because the answer comes by continuing its session: it exits 3 and says so. The page says that an answer is not an approval, and a report about a
feature in `spec_ready` has a link to its spec.

## Error Handling

| Condition | Response |
|-----------|-----------|
| The project changed after its plan | its row says so, with "see the new plan"; the others go on |
| The panel was not started from a checkout | no update is offered, and it says how to open one that does |
| The project has no record of its installation | the page gives the command `update-adopt`; it does not run it |
| The project's version lacks the command | "update the framework first", with its button |
| The project has no git | orders and reports are not offered |
| The CLI is not installed, or asks to log in | the order ends as failed, with what the CLI printed |
| The person closes the page | what was confirmed goes on; the page shows it when it opens again |
| Two pages or two panels | the second confirmation of the same thing finds the project busy or the code used |

## Discarded Alternative

- **A terminal inside the page.** It can do everything, so nothing would be checked nor shown before, and it needs a library.
- **Sending keys to a session that is open in a terminal.** Each program would need its own trick and a message could land in
  the middle of a question. `report --wait` lets the agent ask when it can listen.
- **Orders that outlive the panel.** A process that nobody sees and that spends money. They can be continued instead.
- **Agent CLIs as pieces of the drawing.** Taking one deletes settings that people edit by hand. An order or a terminal does it.
- **A queue of orders, with rules and schedules.** One order per folder is enough today; the factory already has its loop.
- **Committing the update.** It would mix with the person's work in projects with changes that are not committed.

## Risks and Edge Cases

- **An order spends the person's quota.** The time limit is the guard that works for both CLIs.
- **`-p` skips the question of trust of Claude Code:** an order runs the hooks of the project. The page says it the first time in
  each project, which the person had to add to the list by hand.
- **An order that is stopped halfway** leaves its changes. The page shows them against the state at its start; it undoes nothing.
- Out of scope: pull requests, other machines, notifications, plans with several agents.

## Open questions

| # | Question | Proposed default |
|---|---|---|
| Q1 | What is built first? | The update of one project or of several; then the modules, approving, and orders |
| Q2 | Does an order end when the panel closes? | Yes, and it can be continued later from where it was |
| Q3 | Which permission does the page propose for an order? | To change files of its folder; only to read is one click away |
| Q4 | Is an update committed? | No: the page says what changed and the person commits |
| Q5 | Which CLIs can receive orders in this version? | Claude Code and Codex, the two installed here that were checked |
| Q6 | What can be changed on the drawing? | The modules. Agent CLIs and roles are asked for with an order |
| Q7 | Can the panel approve specs? | Yes, only after reaching the end of both texts, and never with a team policy |
| Q8 | May the order of a new feature run commands without asking? | No: `order` runs `brief` before and checks the spec after, so the agent needs none |
