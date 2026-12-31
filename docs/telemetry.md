# The activity log and flow telemetry

This page belongs to the module `insight`. It has two separate things. The
[activity log](#the-activity-log) stays on this machine, is on with the module, and any program can write it.
[Flow telemetry](#flow-telemetry-opt-in) sends a few events to PostHog, and only when you turn it on.

## The activity log

A file where each step of the work leaves one line: a phase handed out, a review, an agent that starts, the result of
the tests. It is never sent anywhere. The panel of SMFF reads it, and shows the lines of every writer in the same way.
The exact definition for programs is `.agents/schemas/activity.json`; this section says the same.

### Where it is

In the folder `smff/` of the git folder that all the worktrees of a repository share:
`$(git rev-parse --git-common-dir)/smff/`, made with mode 0700. In a project without git, in `.harness/` of the project. Write nothing in it when it is a link.

| File, mode 0600 | What it has |
|---|---|
| `activity.jsonl` | every event but `tests finished` |
| `tests.jsonl` | `tests finished` only: a large suite would push the rest out |
| `titles.jsonl` | no events: the [titles of sub-agents](#titles-of-sub-agents) |
| `processes.jsonl` | the [process of each session](#session-processes) when the hook can identify it |

### A line

```json
{"v": 1, "at": "2026-12-21T17:05:12Z", "event": "phase checked", "feature": "FEAT-013", "agent": "my-driver", "phase": 2, "phases": 13, "result": "build"}
```

| Field | In every line | What it is |
|---|---|---|
| `v` | yes | 1, the version of this format |
| `at` | yes | moment: when it happened |
| `event` | yes | a name of the table of events |
| `feature` | yes | word: the identifier of the feature, or null when it is about none or is not known |
| `agent` | yes | word: the agent CLI that ran the command (`claude-code`, `codex`), or the name of the program that writes; `unknown` when it cannot be told |
| `worktree` | no | name: the folder of the worktree where it happened, without its path |

The values are of these kinds:

| Kind | What it is |
|---|---|
| `count` | an integer from 0, under 10^15 |
| `seconds` | a number from 0, under 10^9 |
| `word` | 1 to 100 letters, digits or `_` `.` `:` `+` `-` |
| `name` | 1 to 200 printable characters |
| `names` | a list of up to 50 names |
| `times` | a list of up to 10 pairs `[name, seconds]` |
| `moment` | a time in UTC, `2026-12-21T17:05:12Z` |
| `commit` | a full git object id, 40 or 64 hexadecimal digits |
| `tree` | the same, or null for a working tree with changes that are not committed |

### The events

A field that is not known is left out. Where a field shows words in place of a kind, it has one of them.

| Event | When | Its own fields |
|---|---|---|
| `spec started` | the spec of the feature begins to be written | |
| `spec checked` | the order to check the spec is given | |
| `approval recorded` | the decision of a person is recorded | |
| `feature transitioned` | the status of the feature changes | `from` (word), `to` (word) |
| `phase checked` | a phase is handed out (`build`), its checks fail or pass (`pass`, once; not with `--no-checks` nor without a check for a phase), or no phase is left (`done`); `phase` counts from 1 | `phase` (count), `phases` (count), `result` (`build`, `checks_failed`, `done`, `pass`), `failed_checks` (names) |
| `work stopped` | a program that builds without a person stops, and why; SMFF does not write it | `reason` (`person`, `budget`, `dependency`, `capacity`, `conflict`, `failed`, `other`) |
| `review started` | the order to review is given; one for each round | |
| `review recorded` | the findings of a round are known | `round` (count), `result` (`approve`, `changes`), `majors` (count), `minors` (count) |
| `session started` | a session of an agent CLI starts or is resumed | `session` (word) |
| `session finished` | that session ends | `session` (word) |
| `turn started` | a person gives work to a session | `session` (word) |
| `turn finished` | the session has answered, failed or was interrupted; the last end counts | `session` (word) |
| `agent started` | a session starts a sub-agent, or gives it more work; `type` is its role | `session` (word), `id` (word), `type` (word) |
| `agent finished` | that sub-agent ends; the last end counts | `session` (word), `id` (word), `type` (word) |
| `checks finished` | `check.sh` ends in a working tree; `passed` and `failed` count checks, and only `--quiet` gives them | `result` (`pass`, `fail`), `seconds` (seconds), `passed` (count), `failed` (count) |
| `tests finished` | a run of the tests ends, one line for each suite; `tests` counts them all, `failed` counts each test once, by its last try | `suite` (name), `tree` (tree), `tests` (count), `failed` (count), `skipped` (count), `seconds` (seconds), `slowest` (times), `failures` (names) |
| `faults finished` | a tool has broken the code on purpose to see which faults the tests catch; SMFF does not write it | `tree` (tree), `caught` (count), `missed` (count) |
| `verification started` | the full verification of a commit starts; `pid` is its process and `since` the start of that process | `run` (word), `commit` (commit), `pid` (count), `since` (moment) |
| `verification finished` | that verification ends, with the same `run`; `unknown` when it was interrupted or could not run | `run` (word), `commit` (commit), `result` (`pass`, `fail`, `unknown`), `seconds` (seconds) |
| `merge finished` | the main line moves to a merge, or the merge is refused; `feature` is that whose name ends the name of the branch, and none for `fix/` | `commit` (commit), `result` (`merged`, `refused`) |
| `action finished` | a command that a person confirmed on the panel ends, also when the panel is no longer there; `action` is its name there, and `agent` is `panel`. One that passed its limit of time, or an order that you stopped, is `fail` | `action` (word), `result` (`pass`, `fail`), `seconds` (seconds) |

The names of `action`: `update`, `modules`, `undo`, `take` and `keep` (a file), `approve`, `start`, `verify`, `verify-again`, `answer` (a report)
and, with the module `orders`, `order`, `order-new`, `order-more` (it continues one) and `order-stop`; with `create`, `create-agree`, `create-finish` and
`create-own`. To complete a plan leaves no line: it changes nothing. To add a project, to take one off the list and to create its folder leave none either. `verify` and `verify-again` end when the verification is asked for, not when it has a result; an order, when its agent
ends. The same command in a terminal leaves no `action finished`; what it does can leave its own line, as `approval recorded`.

### Orders

An order (`docs/orders.md`, with the module `orders`) keeps its text and its record in `orders/`, beside the log, and not in it. Its agent
may leave no `session started` or `turn started`: with "only read", Claude Code does not run the hooks that write them. The panel
then takes the order from its record, and shows it among the agents all the same.

### Writing it from another program

1. Make the folder and the file if they are not there, with the modes above. Open the file to append.
2. Take an exclusive `flock` on it, if your language has it.
3. If with your line the file would reach 2,000,000 bytes, keep the newest half first, in the same file and without a
   line cut in two. A file never passes that size.
4. Add the line, in UTF-8 and ended by a newline, with one write.

Without the lock, only append. A line written while another program cuts the file can then be lost.

A program that starts agents writes `session started`, `turn started` and `agent started`, and later the three ends, with the
same `session` and `id`. A session counts as working only while one of its turns is open; without turns, the panel
says that it is not known. Put `feature` in `agent started` when you know it: without it, the panel can only deduce it.
Make the identifiers yourself, or write a short hash of the real ones, as SMFF does. This is also the way in a copy
without git or in another clone, whose log is another.

In a project with this module there is a shorter way, for the events whose fields are not lists:

```sh
HARNESS_AGENT=my-driver ./.agents/bootstrap.sh emit "work stopped" --feature-id FEAT-013 --log reason=budget --log-only
```

`--log` gives a field to the log alone, `--prop` gives it also to telemetry, and `--log-only` sends nothing. A value that is
not what the table says is left out.

### Sessions from another CLI

With `insight` installed, pass each event as JSON on standard input to
`./.agents/bootstrap.sh on-agent --hook-input --agent my-cli`. Use a stable CLI name and
the same `session_id` for the parent session and its sub-agent events. An explicit
`HARNESS_AGENT` takes precedence over `--agent`.

| What the CLI reports | `hook_event_name` | Other fields besides `session_id` |
|---|---|---|
| Session opens or ends | `SessionStart`, `SessionEnd` | |
| Turn starts or ends | `UserPromptSubmit`, `Stop`, `StopFailure`, `Interrupt` | |
| Sub-agent starts or stops | `SubagentStart`, `SubagentStop` | `agent_id`, `agent_type` (role) |
| Optional sub-agent title | `PostToolUse` | `tool_name` (`Agent` or `Task`), `tool_response.agentId`, `tool_input.description` |

Send only the fields above. The hook hashes the identifiers locally. The Agents view groups
sessions by project, CLI and session identifier. Each CLI needs to send its own events.
SMFF does not start a CLI or read its conversation history to find missing work.

### Reading it

Take a shared `flock` if your language has it, because a file that reaches its limit is cut in place. Skip and count the
lines that are not JSON, and the events and the versions that you do not know. Ignore a field that is not in the tables.

### What is never written

In the log SMFF writes only identifiers, counts, states, times, names of checks and tests, and the name of the folder of the worktree. Never code,
paths, prompts, answers, titles or names of people. A program of yours must keep to the same, because the format cannot tell a name from
private text. Reports, answers, orders and the titles of sub-agents do have texts: they are files apart, beside the log, that only you can open.

### Titles of sub-agents

When a CLI supplies a short title for a sub-agent, SMFF keeps it in `titles.jsonl` for the agent's card and the map.
Each title belongs to one CLI, session and sub-agent. Records without `agent` belong to Claude Code.

```json
{"at": "2026-12-30T17:05:12Z", "agent": "my-cli", "session": "0a1b2c3d4e5f", "id": "5f4e3d2c1b0a", "title": "Review the invoices"}
```

- A hook after the tool `Agent` (`PostToolUse`) gives it. It was checked with a sub-agent of a real session, in the
  background, on 2026-12-30.
- `session` and `id` are those of its `agent started`. The title is one line of at most 120 characters.
- The instructions and the answer are never kept. A title goes neither to the log nor to telemetry, and never leaves the machine.
- One is kept for 14 days: older ones are not shown, and the next title that is written deletes them. The file never reaches 2,000,000 bytes.
- The title of a sub-agent in the background is there at once; that of one that its session waits for, when it ends.

A title can say something private. `"activity": {"titles": false}` in `.agents/agentic.json` keeps no more and hides those that are there;
delete the file to remove them. With the log off there are none either. A project from before needs `./.agents/bootstrap.sh claude-code`
once, and a new session. Other CLIs can supply titles through the optional hook above.

### Session processes

When a CLI starts or resumes a session, the hook can record which process runs it. It adds one line to
`processes.jsonl` beside the activity log. A sub-agent shares its session's process.

```json
{"at": "2026-12-30T17:05:12Z", "agent": "codex", "session": "0a1b2c3d4e5f", "pid": 3241, "started": "Wed Dec 30 17:00:00 2026"}
```

- `agent`, `at` and `session` must match a single start. Older records without `agent` need a unique match on time and session.
- The executable must match the CLI name (`claude` for `claude-code`). A shell or a shared runtime such as Node cannot identify the CLI.
- The hook asks `ps` once and follows its parent through any shells to the CLI. If it cannot identify that process in time,
  it writes no process line. Two sessions can run in the same folder.
- Use the record for the latest start or resume. A process number (`pid`) can be reused. Check that its start time still
  matches `started`, the value of `LC_ALL=C TZ=UTC ps -o lstart=` with spaces trimmed at the ends. Without a match, the process is unknown.
- SMFF keeps these records locally for 14 days in a file readable and writable only by its owner (0600).
  The next write removes expired records and keeps the file under 2,000,000 bytes.
  The process details stay out of the activity log and telemetry. The file contains no command arguments or paths.

### Settings

In `.agents/agentic.json`, `"activity": {"enabled": false}` turns off the log, titles and session process records.
`"activity": {"titles": false}` turns off only the titles. `"checks": {"test_reports":
["build/junit/*.xml"]}` says where your tests leave their JUnit reports; each `check.sh`, but one with `--group`, then writes `tests finished` for
the suites that ran in it.

### Reports

`./.agents/bootstrap.sh report <file.md>` keeps a copy of a text for the person beside the log, in `reports/`: the newest 50. The panel
shows them. The setting `activity` does not turn this off. `--title`, `--by` and `--feature` say what it is, and `--ask "<question>"` asks the
person something. There are two ways to get the answer:

```sh
./.agents/bootstrap.sh report result.md --ask "Shall I go on?" --wait --minutes 60   # waits, and prints the answer
./.agents/bootstrap.sh report --read-answer=<id>                                     # prints it later
```

- `--wait` needs `--ask`. It waits 30 minutes unless `--minutes` says another time, 1,440 at most. The report is not deleted meanwhile.
- `<id>` is the name of the file of the report without `.md`; `report` prints its path.
- It exits 0 with the answer, 1 when something failed, 2 with wrong options and 3 when there is no answer yet.
- Inside an order, `--wait` does not wait: it exits 3 at once. The agent ends with its question, and the person answers by continuing the order.

The person answers in the panel or in a terminal, with the text by standard input. `--project` is only needed from another folder:

```sh
./.agents/bootstrap.sh report --answer=<id> --project=../shop < answer.md
```

Only a report with a question takes an answer, only once, and it cannot be changed. **An answer approves no spec**, whatever it says. The
last answer of an order is kept as a report too, without a question.

Another program can leave a report there: a file `<milliseconds since 1970>-<title>.md`, with 13 digits and a title of up to 60
characters of `a-z`, `0-9` and `-`, of at most 512 KB. It begins with a line `---`, then `title:`, `by:`, `feature:`, `ask:` (a question for the
person) and `order:` (the order that left it), each in one line and only those it has, then another `---` and the text. Its answer is
`<id>.answer.md`, beside it, and is the text of the person as it was written.

## Flow telemetry (opt-in)

The harness can send small events to PostHog so a team can see where its spec → build → review → delivery
flow loses time. It is **off by default**, never slows or fails a command, and SMFF puts in its events no code, paths, prompts,
feature titles, or people's names or emails.

### Enable

1. Add the key to `.agents/agentic.json` (all inner fields optional):

   ```json
   "telemetry": {"posthog": {"host": "https://eu.i.posthog.com", "token_env": "POSTHOG_API_KEY", "project_label": "my-project"}}
   ```

2. Export the project API key in the variable named by `token_env` (default `POSTHOG_API_KEY`).

Telemetry is on only when the `telemetry.posthog` key exists, that variable is non-empty, and
`HARNESS_TELEMETRY` is not `off`. Host: `host`, else `POSTHOG_HOST`, else `https://us.i.posthog.com`.
Events go to `POST {host}/i/v0/e/` with `curl` and a 3 s timeout, from a detached process; errors are swallowed, and without `curl` nothing is
sent. The key goes by standard input, never in an argument or a file.
`HARNESS_TELEMETRY_SYNC=1` sends inline (used by tests).

### Events that are sent

| Event | Where | Properties |
|---|---|---|
| `harness feature transitioned` | `workflow-transition`, on success | `feature_id`, `from_status`, `to_status` |
| `harness phase checked` | each `next-phase` | `feature_id`, `phase` (1-based), `phases`, `verdict` (`build`, `checks_failed`, `done`), `failed_checks` (check ids only) |
| `harness checks finished` | a real `check.sh` run (once, also under `--quiet`) | `result`, `exit_code`, `duration_s`, `mode` (`full`, `spec_only`, `py_only`, `ts_only`, `go_only`), `fresh`, and under `--quiet` `passed`, `failed` |
| `harness review recorded` | `./.agents/bootstrap.sh emit "review recorded" ...` from `/done` | `feature_id`, `round`, `majors`, `minors` |

Any other name works with `./.agents/bootstrap.sh emit <name> [--feature-id ID] [--prop k=v ...]` (name
`^[a-z][a-z ]{1,40}$`, sent as `harness <name>`; an invalid name exits 2).

Every event also carries `harness_agent`, `harness_version`, `harness_project` (only if `project_label` is
set), `$lib: "harness-sdd"` and person properties `$set: {"tooling": "agent-factory", "agent": <agent>,
"$internal_or_test_user": true}`.

### Never sent

By SMFF: code, file paths, prompts, command output, feature titles or names, people's names or emails.
Property guard: keys match `^[a-z][a-z0-9_]{0,40}$`; values are int, float, bool, or a string of at most
64 characters matching `^[A-Za-z0-9_.:+ -]*$` (no `/`, so no paths), or a list of at most 20 such strings.
Anything else is dropped silently. The guard cannot tell a person's name or a file name from another short text, so keep them out of
what you send with `emit --prop`, of `project_label`, and of `HARNESS_AGENT` and `HARNESS_TELEMETRY_DISTINCT_ID`, which are sent as they are.

### Several agents in one PostHog project

- `harness_agent`: `HARNESS_AGENT`, else `claude-code` (`CLAUDECODE`), `codex` (any `CODEX_*`), `gemini`
  (`GEMINI_CLI`), else `unknown`.
- `distinct_id`: `HARNESS_TELEMETRY_DISTINCT_ID`, else `<agent>-factory`.
- Person property `tooling = agent-factory`, plus `$internal_or_test_user = true`, which PostHog's default
  "Internal / Test users" cohort keys on, so "filter test accounts" hides agent tooling from product
  analytics. If your project's cohort is custom, add the criterion `tooling = agent-factory` to it.

### Pairing with PostHog's Claude Code session-capture plugin

Set `POSTHOG_LLMA_CC_ENABLED=true`, `POSTHOG_LLMA_PRIVACY_MODE=true` (mandatory: no code or prompts leave),
`POSTHOG_LLMA_DISTINCT_ID=claude-code-factory` (the same person as the harness events), and `POSTHOG_HOST`
for the EU cloud.
