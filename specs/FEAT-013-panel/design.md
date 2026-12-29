# Design — A panel over every project

> Technical decisions to implement FEAT-013. It needs FEAT-011 (modules), and from phase 8 on also FEAT-012 (agent-led
> installation), whose `INSTALL.md` names the modules: phases 1 to 7 can be built beside it.

## Summary

Two pieces that can live apart. `insight` gains an **activity log**: one line per event in a file of the repository.
The new module `panel` is a small local server and a page that read what the projects of this machine already leave
plus that log. One panel, usually in the checkout, is enough for every project; the others only need `insight`.

All the reasoning is in Python, where it is tested: the page receives stages, moments and measures already worked
out and only draws them. The log is a public format, so a project that builds with its own driver appears like the
rest. The panel changes nothing: FEAT-014 adds the actions on the same server and the same log.

**Supersedes in FEAT-011:** the core keeps the call `emit`, and the command runs `emit.py` of `insight`, still silent and
with exit 0 when it is missing; there is a fifth module; `insight` gains two settings. Its other requirements stay.

## Affected Files

| File | Action | Reason |
|---------|--------|-------|
| `.agents/lib/events.py` | create | core: tells an event to the modules that listen, and holds the table of known events (R10, R11) |
| `.agents/lib/emit.py` | create | `insight`: the command `emit` and what `check.sh` tells (R10, R12) |
| `.agents/lib/affected.py`, `.agents/lib/check_run.py` | modify | from the core to `pace`, so that the core stays within its limit; without it a check with a selector is refused |
| `.agents/lib/activity.py`, `.agents/schemas/activity.json` | create | `insight`: writes the two files of the log; its format (R10, R11) |
| `.agents/lib/agent_events.py` | create | `insight`: turns a CLI's hook event into a line (R13) |
| `.agents/lib/test_reports.py` | create | `insight`: reads JUnit files into lines (R17) |
| `.agents/lib/reports.py` | create | `insight`: keeps and lists the reports; the command `report` (R22) |
| `.agents/lib/telemetry.py` | modify | `insight`: receives from `events`; what it sends does not change (R12) |
| `.agents/lib/{workflow_cli,build_loop,spec_check,work_brief,verify,integrate}.py`, `.agents/lib/checks/result.sh` | modify | one call each to `events` (R10) |
| `.agents/lib/git_state.py` | modify | core: a worktree's repository, its verification place, the mark of the verification tree (today in `verify.py`, which keeps the names) and the start time of a process (R4, R15) |
| `.agents/adapters/{claude-code,codex}/`, `.agents/adapters/_common/render_adapters.py` | modify | hooks of sessions and sub-agents (R13) |
| `.agents/schemas/capabilities.json`, `.agents/lib/capabilities.py`, `docs/compatibility.md` | modify | the new aspect, with a level for the six adapters (R13) |
| `.agents/lib/bootstrap-render.sh`, `.agents/lib/checks/adapters.sh`, `.agents/adapters/_common/project-detect.py`, `.gitignore` | modify | Codex has a generated file for the first time: drift, detection, `clean` (R13) |
| `.agents/lib/panel.py` | create | the command, the list, the server (R1, R2, R3, R19) |
| `.agents/lib/panel_read.py`, `panel_framework.py` | create | reads one project; compares its framework (R4, R5, R7, R15) |
| `.agents/lib/panel_model.py`, `panel_measures.py` | create | stages, moments, what waits, the swarm; the measures (R6, R8, R9, R14, R16, R17) |
| `.agents/panel/` | create | the page: `index.html`, `style.css`, `app.js`, `draw.js`, `projects.js`, `read.js`, `line.js`, `agents.js`, `measures.js`, `modules.js`, `text.js` |
| `.agents/schemas/modules.json`, `.agents/bootstrap.sh` | modify | the module, its command and `on-agent` (R21) |
| `.agents/commands/{spec,done,init}.md`, `.agents/INSTALL.md` | modify | two `emit` lines without a condition; the closing report; when to choose the module |
| `docs/telemetry.md`, `docs/panel.md`, `docs/framework-overview.md`, `README.md` | create, modify | the format; the use |
| `tests/test_events.py`, `tests/test_activity*.py`, `tests/test_panel_*.py`, `tests/test_panel.sh`, `tests/run-suites.sh` | create, modify | tests of R1–R23 |
| `tests/test_telemetry.py`, `tests/test_modules*.py`, `tests/test_capability_matrix.py`, `tests/test_plugin_adapters.*` | modify | the owner of `emit`, the fifth module, the new capability, the file of Codex; what they protect stays |

## The activity log

`<git common dir>/smff/activity.jsonl`, folder 0700 and file 0600: the same for every worktree, never versioned,
untouched by `clean`. Without git, `.harness/activity.jsonl`. On when `insight` is installed; `"activity":
{"enabled": false}` turns it off. `tests finished` goes to `tests.jsonl` beside it, same format, because a large suite would
push the rest out. Each line is one write under a lock; past 2 MB the writer keeps the newest half. From the verification
tree only `tests finished` is written; the run that owns that tree writes its other events.

```json
{"v": 1, "at": "2026-12-21T17:05:12Z", "event": "phase checked", "feature": "FEAT-013", "agent": "codex",
 "worktree": "FEAT-013", "phase": 2, "phases": 13, "result": "build"}
```

`v`, `at`, `event`, `feature` (or null) and `agent` (the CLI, or the name of the program) are always there.

| Event | Written by | Own fields |
|---|---|---|
| `spec started` | `/spec`, with `emit` | |
| `spec checked` | `spec-check` | |
| `approval recorded` | `workflow-approve` | |
| `feature transitioned` | `workflow-transition` | `from`, `to` |
| `phase checked` | `next-phase` | `phase`, `phases`, `result`: `build` (handed out), `checks_failed`, `done`; `failed_checks` |
| `work stopped` | another program | `reason`: `person`, `budget`, `dependency`, `capacity`, `conflict`, `failed`, `other` |
| `review started` | `review-brief` | the panel counts the rounds |
| `review recorded` | `/done`, with `emit` | `round`, `result`: `approve`, `changes`; `majors`, `minors` |
| `session started`, `session finished` | hook, `on-agent` | `session` |
| `agent started`, `agent finished` | hook, `on-agent` | `session`, `id`, `type` |
| `checks finished` | `check.sh` | `result`: `pass`, `fail`; `seconds`, `passed`, `failed` |
| `tests finished` | `check.sh`, one per suite | `suite`, `tree` (null with uncommitted changes), `tests`, `failed`, `skipped`, `seconds`, `slowest` (10 pairs of name and time), `failures` (up to 50 names) |
| `faults finished` | any mutation tool | `tree`, `caught`, `missed` |
| `verification started`, `verification finished` | `verify` | `run`, `commit`, `pid`, `since` (start of that process); `run`, `commit`, `result`: `pass`, `fail`, `unknown`; `seconds` |
| `merge finished` | `integrate` | `commit`, `result`: `merged`, `refused` |

```python
# .agents/lib/events.py — core
def emit(root, event, properties=None, log=None)     # to each installed listener; never raises, returns nothing
KNOWN = {...}                                        # event -> fields; the schema is tested against it
# each file in "listeners" of a module of the catalogue
def receive(root, event, properties, log)
```

`properties` are today's, with today's names, and only telemetry reads them; `None` means that nothing is sent. `log` holds
the fields of the table and only `activity.py` reads them. In the command, `--feature-id`, `--prop` and the options of
`check.sh` fill both, `--log k=v` only the log, and `--log-only` sends nothing. A value that is not what the table says is
left out. `verify` writes its `finished` in a `finally`; `run` identifies each one, because one process can verify several
commits.

**Sub-agents.** `on-agent --hook-input` reads the event a CLI gives: `SessionStart`, `SessionEnd`, `SubagentStart` and
`SubagentStop`. It keeps the event, the type and the first 12 characters of a hash of each identifier, and drops the rest.
It answers nothing and always exits 0, also without `insight`: in Claude Code another exit status would keep a sub-agent
working. Its hooks are rendered only when `insight` is installed, each as a second entry after the present ones. A repeated
start of the same session (it was resumed or compacted) opens nothing.

The first task of the phase reads the documents of both CLIs again: the notes of the Codex adapter, of October, say that it has
no such hooks. If its documents confirm them, SMFF renders `.codex/hooks.json`, which the person must trust before it runs: the
adapter says so, and its level is `manual-setup`. If they do not, nothing is rendered and Codex stays `none`. A file that
SMFF did not write is treated as FEAT-012 R9 says in a new project, and elsewhere is left alone with a warning.

**Turns.** `UserPromptSubmit`, `Stop`, `Interrupt` and, only in Claude Code, `StopFailure` run the same `on-agent`, which writes
`turn started` or `turn finished` with the session alone: the prompt and the answer that those events carry are dropped like
the rest. The hook costs each prompt about 65 ms. A turn is closed by its end, by the end of the session or after 12 hours. A CLI
that gives no turns keeps R14 as it is.

**A CLI that is not recorded.** For each CLI in `target_clis`, `panel_read.py` looks for the command `on-agent` in the file of its
hooks. The page says beside the project which CLI is not recorded and why: `insight` is not installed, its adapter gives no such
hooks, or the file is the project's own, with the lines to add. When the command is there and the log has no line of that CLI, it
says to open it once and, in Codex, to trust the hooks with `/hooks`. A copy without git, or a clone somewhere else, has another log
or none: the program that starts agents there writes their lines itself.

**Tests.** `"checks": {"test_reports": ["target/nextest/*/junit.xml"]}`, a setting of `insight` too. After `check.sh`, the
files newer than its start are read, up to 20 MB each; a file that is not JUnit is counted and skipped.

## Reading a project

```python
# .agents/lib/panel_read.py
def stamp(root) -> tuple        # refs, and the times of the feature lists, specs, verifications and log
def read(root) -> dict          # everything below; called only when the stamp changes
# .agents/lib/panel_model.py and panel_measures.py — no file and no git: only what `read` returned
def moments(raw) -> dict        # per feature [{from, to, stage, source}], source: log | git | deduced
def waiting(raw) -> list
def swarm(raw, day) -> list     # [{session, id, type, from, to, feature, source}]
def measures(raw) -> list       # {id, value, rows, record, since}
```

Git runs only to read, with `GIT_OPTIONAL_LOCKS=0`, `core.fsmonitor=false`, `core.hooksPath=/dev/null` and
`log.showSignature=false`. Features and tasks are read in every worktree: for each feature the one on its own branch wins,
and the page names it. Uncommitted files are looked at on each poll, and the newest time among them is the last edit.
`HARNESS_VERIFY_DIR` and `HARNESS_MAIN_BRANCH` are ignored: they would apply to every project.

| Present stage | When |
|---|---|
| pending / spec | status `pending`, without or with a spec folder |
| approval | `spec_ready` |
| building | `in_progress` with a build task open, or without tasks |
| review | `in_progress` with only `Closure` tasks open |
| verification | the same, with its commit queued or running |
| `main` | `done`, or merged |

Where a past stage comes from, the first that exists: the log; git (first commit of its branch, the merge that names it,
the commit that added `spec_approval`); the text of a commit that mentions a review, or a date inside an approval's
reference, marked as deduced.

**Framework.** Once for each commit of its main line, the checkout exports it from `git archive` to a temporary folder, because
an export changes files and its list is code. Each project is compared with that release's inventory by the rules of
`update-plan`: a file to add, replace or remove is behind; a conflict is changed by the project; one without a digest is
not known. The checkout itself shows as the origin.

**Sub-agent and feature.** Another program can write `feature` in the event. Otherwise, if exactly one phase or review was
handed out in that project in the 5 minutes before and no other sub-agent took it, they are joined as deduced. The folder of
the session does not say which feature or project a sub-agent works on, and is never used for that.

| Measure | Formula | Record |
|---|---|---|
| From first commit to main | merge minus first commit of its branch | git |
| Wait for approval | `approval recorded` minus `feature transitioned` to `spec_ready` | log |
| Rounds and repeated phases | `review recorded` and `checks_failed` per feature | log |
| Full verification | length and result of each; share right the first time | verifications |
| Merges by kind | fix: its branch starts with `fix/`; amendment: it names a feature already closed; feature: it names one; other | git |
| Rhythm | commits by hour | git |
| Work of the agents | sub-agents per day, most at once, time by type | log |
| Time of the tests | per suite and run; the ten slowest and their share | log |
| Unstable tests | failed in one run and not in another of the same suite and tree; a run without tree does not count | log |
| Requirements with a test | requirements of the closed features whose log names a test, over all of them | `specs/`, `progress/` |
| Escaped defects | merges of kind fix after the first closed feature, over the closed features | git |
| Seeded faults caught | caught over caught and missed, last run | log |

## The server

- `GET /` and the files of `.agents/panel/`, from a fixed table: no path comes from the request. `GET /data` gives every
  project, `GET /agents?day=` the swarm of a day, `GET /reports` and `GET /report?id=` the reports, and
  `GET /spec?project=&feature=` the texts of a feature; all need the secret.
- The secret is made at each start with `secrets`, goes in the fragment of the printed address and travels in a header; it
  is not written anywhere. `Host` and, when present, `Origin` must be the panel's own. The policy of the page allows
  only its own files, with no inline code; the page builds everything with `createElement` and `textContent`.
- The list: `$XDG_CONFIG_HOME/smff/panel.json` (default `~/.config/smff/`), `{"version": 1, "projects": ["~/…"]}`.

**Reports.** `<git common dir>/smff/reports/<time>-<title>.md`, folder 0700 and files 0600: a header with `title`, `by`, `feature`
and `ask`, and the text as it was sent. Another program may write one in the same way. `/done` sends the closing report of a
feature. The server gives them by identifier, from its own listing, never by a path of the request, and still answers only
`GET`: the marks of read and answered stay in the browser. The page draws the Markdown with `createElement` and
`textContent`; HTML in the text is shown as text. Answering, and approving a spec beside its text, belong to FEAT-014.

## The page

Five views on one bar, and a tray beside them that opens the reports and the specs (`read.js`): **Projects**, **Line** (stations from idea to main, features moving between them, the history to
play below), **Agents** (each session in the centre of its sub-agents; one is born with a spring, turns grey with a
mark when it finishes and leaves; the day below, in lanes), **Measures** and **Architecture**.

Above the swarm there is one button for each project with agents in the last 14 days, with the number of those that work
now; choosing several adds them. An agent belongs to the project of the feature that a record joins to it, or else to the
project of its session, so it is never counted twice. The list beside the swarm gives, for each one at work, its feature, the
phase it builds and its tasks done of all.

| Rule | Value |
|---|---|
| Type | the system's: `-apple-system`, `system-ui`; title 32/650, text 14, never below 11.5 |
| Surfaces | page `#f5f5f7`, panel `#ffffff`; dark `#0f0f11`, `#1c1c1e`; no border and shadow together |
| Text | `#1d1d1f` and `#6a6a70`; dark `#f5f5f7` and `#a1a1a8`; words never wear the colours below |
| Kinds of work, marks only | feature `#257de0`, amendment `#f47230`, fix `#00b894`, other gray; dark `#338ced`, `#e76624`, `#00a888` |
| State, marks only | good `#0aac23`, bad `#dc3c3d` (dark `#eb6263`), always with an icon and a word |
| Shape | panels 16 px, controls 8 to 10, stations and agents round; the bar is translucent because content passes below it |
| Movement | a short spring when something changes place or is born; nothing moves by itself except what is running |
| Charts | one axis, bars up to 24 px, thin lines, a legend from two series on, the value on hover and with the keyboard |

## Error Handling

| Condition | Response |
|-----------|-----------|
| A project was moved, or its JSON is broken | its row says so; the rest stay |
| The port (4747) is taken | the next free one; `--port` fixed and taken: exit 1 |
| No git, no commits, no specs | what there is, and "not recorded" |
| A line of the log is broken, unknown or from a later version | skipped; the project says how many |
| A verification started and its process no longer exists, by `pid` and `since` | shown as interrupted |
| Several people on the machine | another user has no secret: 403 |

## Discarded Alternative

- **Growing an editor extension.** It works on the repository that is open; this looks at all of them.
- **A hosted board or a metrics server.** Sends the state of the projects outside, or asks to keep a service running.
- **A framework for the page.** Hundreds of packages and a build for a module that must stay small.
- **Reading the sessions that each CLI keeps on disk.** The prototype did, and it works, but they are private formats that
  hold whole conversations; the hooks give only what is needed.
- **Reading the private state of other drivers.** One public line is easier to agree on.
- **The log inside the working tree.** Each worktree would have its own, and they are deleted when the work ends.

## Risks and Edge Cases

- **History before the log is poor.** It is said on the page; no past event is written into the log.
- **A hook runs on each sub-agent:** it must cost under 150 ms, so it skips the inventory check, and never fail a session.
- **Large repositories:** 520 merges and 8 projects took 1.3 s the first time and 20 ms per project afterwards, in the prototype.
- **Projects without a `modules` list** receive `panel` with their next update, as every module; they may leave it out.
- Out of scope: any action, orders to agents, pull requests, other machines, notifications.

## Open questions

| # | Question | Proposed default |
|---|---|---|
| Q1 | One feature or several? | Decided on 2026-12-21: three. This one shows; FEAT-014 decides, creates features and gives orders; FEAT-015 changes and pull requests |
| Q2 | Is the activity log on by default with `insight`? | Yes: it stays in the machine and holds no text; one setting turns it off |
| Q3 | Who writes the log in a project with its own way of building? | That project, with the public format |
| Q4 | Which CLIs record sub-agents in this version? | Claude Code, and Codex if its documents confirm the event; the rest when they do |
| Q5 | Does it look like the prototype of 2026-12-21? | Yes: the table of rules is taken from it |
| Q6 | Is it built beside FEAT-012? | Yes, phases 1 to 7, each feature in its own worktree: `maxConcurrent` goes from 2 to 3 in this repository, because FEAT-010 waits for people |
