# FEAT-029 `live-talk`: how it was built

- **Phase 1**, the proof: `progress/impl_live-talk-p1.md`.
- **Phase 2:** `rs/held` has what a talk shares with an order: the turn of the folder, the guard, the end of all processes, the start of a CLI, what
  changed and the record of approvals. The tests of the orders did not change. Inside an order or a talk (`SMFF_ORDER`), nobody approves, waives,
  recovers a hook, or records a review without saying in `--reviewer` that an agent did it. `moved` (now in `rs/talk`) says which features moved between two moments.

## Phase 3 — The follower

`rs/talk`: `begin` (the command), `follow`, `claude` (its format), `told` (what the panel says), `lines` and `end` (what is kept), `files` and
`moved` (what a turn changed). `ask` and `may` are small, for phase 4; another CLI is another `channel::Channel`, for phase 7.

| R | Tests (`tests/bun/rs-talk.test.js`, and in `rs/talk/tests/unit`) |
|---|---|
| R2, R10 | "what the CLI says is seen…", with all that was recorded in phase 1 |
| R3 | "a message waits, is taken back or sent now…", "a CLI that does not hear a stop…" |
| R8 | "one that dies says how and can be continued…", "with the panel ends all that works, also when who follows it was killed" |
| R9 | the first one (0600 and 0700, and the text in no other file), "it rests when nobody writes…", `r9_a_talk_has_at_most_five_megabytes_…` |
| R4 | "a CLI that says that it works without asking is ended", `r4_with_a_permission_that_does_not_ask_it_ends` |
| R6, R12 | "one that writes in each folder; what a turn changed is said…" |

- **The command:** `talk --cli --may [--folder --feature --step --until-closed]`, `--resume=<id>`, `--delete=<id>`. By standard input, a line of JSON for
  each thing: `{do: "say", text, now}`, `take-back` and `now` with `number`, `stop`, `rest`. It says `{id}` once the CLI works. The program does not have
  it yet: `rs/smff` is of phase 5, and the tests use `talk_probe`.
- **States:** `works`; `ended`, its turn, and the CLI waits; `rests`, without a CLI. In the last one a message is `--resume` with another follower. `asks` is of phase 4.
- **In `talk.json`** there is also what an order has (`result`, `pid`, `since`, `child`, `why`), `waits` (messages not sent) and `known` (the CLI has the session).
- **A line with `part`** is a piece of what the agent is saying, every half second; the whole text comes later and the pieces go with the turn.
- **After a stop** what waited is not sent until the person writes. What they write then goes first.
- **One that reads** does not take the turn of its folder. One that writes takes it, and leaves noted what an order does: approvals, the record of a creation, what Git would run.
- **Until the gate:** Claude Code gets only `Read,Grep,Glob`, also under `write` and `checks`, for a rule of the person could allow a command that nobody sees. All
  that asks is refused. If `init` says a permission that is not `default` or `manual`, the CLI is ended.
- **A stop:** `interrupt`, 5 s, SIGINT, 5 s, and the end of the group (10 s, and 4 more).
- **Not seen in a real CLI:** `--permission-mode manual` (its help has it; `init` said `default`), whether the help names `--permission-prompt-tool` (so it is not
  asked for), the size of the context (`modelUsage` is not in what was recorded). The cost goes on after `--resume` (seen later), so it is not added.
- **Sizes:** `orders` and `held` have 181,181 bytes together, 3,181 over the 178,000 that were asked for. What is left is what makes one code serve two kinds of work.

## Phase 4 — The gate

`may` (the permission of each tool), `may_files` (R6), `may_words` (a command read only when no shell changes it), `may_checks`, `ask` (questions and
answers, in memory), `ask_hook` (the settings and the hook), `follow_ask` (what the follower does with them).

| R | Tests (`tests/bun/rs-talk-ask.test.js`, and in `rs/talk/tests/unit/{may,may_words,ask,claude}.rs`) |
|---|---|
| R4 | "a rule of the person that allows…", "an answer of another question…", "nobody answers in time…", "a known command…", "the hook refuses without its follower…", "a command that ran without its question…", `r4_…` |
| R5 | "with `checks` those of the beginning run…", "one that reads gets no tool…", `r5_…` |
| R6 | "what takes the mark away, a proof and what cannot be seen…", `r5_r6_…` |
| R10 | `r10_the_cost_goes_on_after_a_resume_…` |

- **The hook** is `talk --step=gate <may> <folder> <pid> <since>`, of the same program: no entry in `rs/smff`, phase 5 only adds `talk`. It refuses
  without its follower, out of the folder of the talk, and with a mode that does not ask.
- **The rules ask for `Edit` and `Read` too**, which the design does not name: with a rule of the person that allows one of them, what the hook leaves to the
  person would pass unseen. So the follower answers at once what the permission covers, and also the checks and what was allowed for the talk.
- **`sandbox.autoAllowBashIfSandboxed: false`** is given too: the documentation says that with it no rule for all of `Bash` asks.
- **`{do: "answer", digest, yes, text, answers, talk}`** is the answer. In `talk.json`, `question` is the one that is shown, with `digest`; `state` is `asks`.
  `talk` in it: it can be allowed for the rest of the talk, which is that same text and no other. Several wait in a line, and the 30 minutes of each begin
  when it is shown. If what is shown changed before the answer, it is shown again.
- **Only a text that can be shown whole is asked**: over 100,000 characters it is refused.
- **`tasks.md` of an approved spec is asked each time too**, also for a mark: R6 says the whole spec. `progress/work/` is asked, for it has approvals.
- **A tool that ended well without a yes from here ends the talk.** A `PermissionRequest` hook of the person can answer before the page: it is seen only after.
- **Changed in `rs-talk.test.js`** (phase 3): the help has `--settings`, what was recorded as allowed ends badly, and one answer less, for the question with options is asked now.
- **Not here:** the instructions of the project in the first lines, and `on-edit` under `checks`. **Not seen in a real CLI:** that `Edit` and `Read` ask
  after a hook that allows, `args` of the hook, `CLAUDE_BASH_MAINTAIN_PROJECT_WORKING_DIR` and `control_cancel_request`: they are from its documentation, or its SDK.

### What the real CLI said of the gate (Claude Code 2.1.358, 2026-12-31, seven messages)

- **`Write` was not asked with a rule for all of `Edit`**, when the hook lets it pass: the talk ended by mistake. Now each tool is in the rules by its name,
  and what the permission covers can pass without a question. Seen after it: a `Write` that the permission covers
  goes on, and one of `feature_list.json` asks, with a rule of the person that allows it.
- Seen to work, with rules of the person that allow: `Read`, `Edit` and `Bash` ask; a no gives its reason; after an allowed `cd` the next command runs in the
  folder of the talk; a stop while it asks refuses and the talk goes on. `control_cancel_request` was not seen.

## Phase 5 — The server

`rs/talk/src/panel.rs` (`Held`) starts who follows each talk, holds its pipe and reads what is kept. `rs/panel/src/talks.rs` only says for which project,
folder and programs. The program has `talk`, and the module `talk` has a page that is still empty.

| R | Tests (`tests/bun/rs-panel-talk.test.js`, and in `rs/panel/tests/unit/act.rs`) |
|---|---|
| R1, R4, R7, R12 | "what it begins with is seen before; what waits is said, and only who has the secret answers" |
| R2, R7 | "a wait holds up nothing, is cut without harm, and two pages at once hear the same" |
| R3, R8, R9 | "with the panel ends each agent; the talk goes on in another panel, is closed and is deleted" |
| R5 | "the checks of an edit run only with `checks`, and not once they changed" |
| R13 | `r13_without_talk_there_are_no_data_or_actions`, and what each CLI lacks in the first one |

- **The actions act at once**, without the `codes` of the others: the answer to a question has its own digest. An error is 409 with `why`, in English.
- **`talk-begin`** (`cli may folder feature step from text`) first gives `{shown, given, hidden, folder, may}` and begins nothing. The same with `shown`
  begins it. If what is given changed, it is shown again. `talk-say` that gives more than to read to one that could only read does the same.
- **`talk-say`** (`id text now`, or `number` to send now one that waits) also goes on with one that rests. **`talk-stop`** with `close: true` ends the
  agent, or takes one that rests out of what waits. The rest: `talk-take-back` (`id number`), `talk-answer` (`id digest yes text answers talk`), `talk-delete` (`id`).
- **`/talks`**: `{talks, clis}`. In `clis`, `talk` is what the CLI lacks: empty when it can. **`/talk`** (`project id after mark`): `mark` is what the page has, and
  without it nothing waits. With `more`, there are more lines: ask again. At most 48 answers wait at once, for a page that went away is not known.
- **In `waiting` of `/data`** a talk is of the kind `ask`, which the page knows, with its title, and its name in `branch`. Without `id`, for the page would open
  it as a report. Its text says "An agent asks you" also when a turn ended: phase 6 gives it its own.
- **It waits for the person** (`person`) when it asks, when its turn ended, and when it rests for another reason than its closing or the end of the panel.
- **The first lines** are in the field `given` of the line of the person, and `title` in `talk.json` has 100 characters of the message.
- **`on-edit`** is a `PostToolUse` hook, only under `checks`. It runs the SMFF of the project, which can be of another version than the panel, while the
  declared checks, their files and `.agents/bootstrap.sh` are those of the beginning. Not seen in a real CLI: `args` in that hook, and what the agent reads of it.
- **What is said while a talk closes** waits in its record, and goes with its next message.
- **Which tasks a turn marked (R11)** came with phase 7: `marked: [{spec, task}]` in the note that ends a turn that could write, beside `files` and `moved`. `spec` is the
  name of its folder, as `FEAT-029-live-talk`, and `task` as `T13`. Null when it is not known, and `unknown` says why. Only of the folder of the talk, not of copies inside it.
- **Not done:** the command to go on in a terminal (R8). The page has `folder`, `session` and `known` to write it.
- **Sizes:** `talk` 126,337 of 146,000, so 19,663 are left for phase 7. `panel` 550,896: 3,970 more than main, of the 4,000.

## Phase 6 — The page

A view "Talks" in the bar: the list, the talk that is open, and the form. `talk.js` follows and joins them, `talk-lines.js` draws what was said,
`talk-ask.js` the question, and `talk-begin.js` where one begins. The rest of the page has only its buttons ("Talk to an agent"), the place of
what waits, and `page.heard`, which gives a module each new `/data`.

| R | Tests (`tests/bun/rs-page-talk.test.js`, with an invented CLI in `rs-page-talk.js`) |
|---|---|
| R1–R5, R7, R10, R11, R14 | "a talk begins from a feature, asks, hears a no and a yes, and is corrected, stopped and closed" |
| R4 | "by keyboard: a yes never has the focus, a letter in a text is a letter, and what is written stays with new data" |
| R2, R4, R14 | "what an agent says is text, a talk that waits closes from Agents, all fits at 360 px in both themes, and it is in Spanish too" (contrast 4.5, 360 and 1440) |
| R1 | "with no CLI that can hold a talk the page says so, and nothing begins" |

- **A yes counts** 700 ms after the question is there and once its end was in sight. The focus goes to its title, never to the yes. Y or S is yes,
  T is for this talk, N goes to the reason, and a number chooses. They act only with the focus in the question, and not in a text.
- **The question has no scroll of its own**, and while it is there what is written below does not stay over it. Its step is not drawn twice.
- **The secret is in `history.state`**, not in the address. A link of the bar in a new tab has no secret, so the panel does not open there.
- **A notice of the system** never has text of the talk, and is asked for only with "Notify me".
- **The end of a turn** has the next step of the chain of its feature, with the button that the chain already had.
- **Changed tests:** `rs-page.test.js` has one more view, and lets the view ask what an agent would get (`talk-begin` without `shown`, which begins
  nothing); `rs-page-room.js` looks for the secret in the state, and `faint` went to `rs-page.js`.
- **The server lacks:** in `/data`, whether a talk that waits asks or ended: the page asks `/talks` for it. One field in `waiting` would do.

## Phase 7 — Codex

`talk` has 154,993 bytes of its 160,000: the person gave it 10,000 more. To leave 5,000 free, what was said twice in the crate was joined, with no protection less.

`codex` (its format and its start), `may_codex` (what its commands and patches may do), `codex_home` (its folder without rules). Read in the source of 0.180.0 where phase 1 did not see it.

| R | Tests (`tests/bun/rs-talk-codex.test.js`, and in `rs/talk/tests/unit/{codex,may_codex}.rs`) |
|---|---|
| R2, R4, R5, R10 | "it asks for each command and for what decides…", "one that reads runs only what reads its folder…", `r5_…` |
| R3, R8 | "a stop ends the turn and all that ran…", "when who follows it is killed, its session stays…" |
| R4 | "a command that ran without its question ends the talk…", `r4_…` |
| R4 | "with rules of the person Codex has a folder without them, a new login reaches theirs…", and in `rs/talk/tests/unit/codex_home.rs` |
| R4, R13 | "with rules of the computer, another policy or an older version, nothing is said to the agent" |
| R11 | "one that writes in each folder; what a turn changed is said…" (`rs-talk.test.js`) |

- **The three permissions are offered.** Codex has no tool to read, only commands: under `read` a command passes alone when it is `ls`, `cat`, `head`, `tail`, `wc`,
  `grep`, `rg` or `sed -n`, with known options, on files of the folder; any other is refused. The sandbox is `read-only` there, and `workspace-write` without network in the others.
- **Rules of the person** (`~/.codex/rules/*.rules`, or those of the computer) let commands run without asking and out of the sandbox, and `app-server` has no
  `--ignore-rules`. Codex writes one at each "do not ask again", so many people will have one. Only with one of theirs, Codex starts with a `CODEX_HOME` of SMFF:
  `~/.config/smff/codex-<digest of theirs>`, 0700, with links to `auth.json`, `auth.lock`, `config.toml`, `.env`, `AGENTS.md`, `sessions`, `archived_sessions` and
  `thread-writer-locks`. A new login goes through the link to their file. The terminal can go on with the talk, for the sessions are theirs; names and memories are not shared.
- **It does not begin, and says why:** with rules of the computer (`/etc/codex/rules`) or of a trusted project; without `auth.json` in their folder (the login can be in the keyring,
  whose name depends on the folder); without `sessions` or `thread-writer-locks`, which Codex cannot make through a link and SMFF does not make in their folder; when something in ours is
  not as SMFF makes it, which stays as it is; and when ours is inside the folder of the talk, where Codex could write.
- **`/talks` has `stops`**: `{}`, or `{codex: "why"}` when no talk with Codex can begin now, whatever its version. It is looked at each time.
- **The project is given as not trusted**, with `-c projects=`. Without it, Codex writes in the configuration of the person that it is trusted, and loads its `.codex`.
- **Turned off:** hooks (one can answer before the person), servers, plugins, apps, other agents, the search, images, and `unified_exec_tty`, by which a program that was
  allowed takes more input without asking. `config/read` has to say that all is off before there is a thread. A tool of those that is seen ends the talk.
- **It needs 0.180.0:** an older one does not know these settings and would not say so.
- **Refused:** a request with a field that is not known, of another turn, folder or computer, or for the network. A no goes with `turn/steer`; after a stop nothing is sent.
- **Not here:** questions with options (Codex has them only in its plan mode, so it asks in its text), what it thinks, and `on-edit` under `checks`.
- **Changed elsewhere:** `lacks` names what the help of Codex does not have, and `rs-panel-talk.test.js` expects it.
- **Not seen in a real CLI:** all of the start but `thread/start` (`-c`, `config/read`, `userAgent`), that a patch is still asked under `read-only`, `allow_login_shell`, a rule, and all of the folder without rules (its links are names that a version of Codex can change).

## Phase 8 — In the browser, and documents

- **Codex in the page:** `Shell` has the words of `Bash`, with its shell, what the agent says of why, and that a yes can take it out of the sandbox. `Patch`
  shows each file of `change.files` with its difference; a line of a patch that is not understood is shown as it came. `stops` is said in the form, with what to do.
- **`marked`** is used in place of what the page deduced. **Going on in a terminal** is also for Codex: `codex resume <session>`.
- **Found by the tests, and corrected:** from a change without a feature the button gave no branch, so the talk worked in the folder of the project; and a talk
  that went on from its rest gave no notice when the page was hidden at once.
- **After its turn ended a talk can work or ask again** without a message: the page shows it as any other. Its test invents only that answer of the server.
- **The invented Codex** is in `rs-talk-codex-cli.js`, for its own tests and for those of the page.
- **Left as it was:** the field of `waiting` that says whether a talk asks or ended.

## Requirements and tests

In `tests/bun/`: **talk** `rs-talk.test.js`, **ask** `rs-talk-ask.test.js`, **codex** `rs-talk-codex.test.js`, **panel** `rs-panel-talk.test.js`, **page**
`rs-page-talk.test.js`. The rest is in `rs/*/tests/unit`. The number is that of the test in its file.

| R | Tests | Without a test |
|---|---|---|
| R1 | panel 1; page 1 (feature), 6 (change and its folder), 4 and 7 (none can) | Beginning from a step or a piece of the map |
| R2 | talk 1, 4; panel 2; codex 1; page 1, 3, 7 | That it is seen within 1 second |
| R3 | talk 2, 3, 7, 8; ask 6; codex 3; page 1, 2 (options), 5 (sent now) | |
| R4 | talk 5; ask 1–4, 6–9; codex 1, 2, 4–6; panel 1; page 1, 2, 6, 7; `r4_…` | |
| R5 | ask 4, 9; codex 1, 2; panel 4; page 1, 5, 6; `r5_…` | |
| R6 | talk 6; ask 5; page 1 (`feature_list.json` is asked), 6 (what moved is said); `r5_r6_…`, `r6_…` | |
| R7 | panel 1; page 1, 5 (notice, and title of a hidden page) | |
| R8 | talk 2, 4, 7; codex 3, 7; panel 3; page 1, 7 (the command) | Its button to copy; and the command in a real terminal |
| R9 | talk 1, 8; panel 3; page 5 (deleted, with what stays in the CLI); `r9_…` | |
| R10 | talk 1; codex 1; page 1; `r10_…` | |
| R11 | talk 6; page 1 (what comes next), 6 (tasks marked) | |
| R12 | talk 6; panel 1; those of `rs/held` and of the orders | |
| R13 | `rust-check.js` and `panel-functions.test.js` (sizes); `r13_…`; codex 6; page 4 (an order in its place) | |
| R14 | page 1 (opened and answered), 3 (closed) | |

No real CLI was used in phases 6 and 8: what is not seen in one is in phases 4, 5 and 7.

The corrections of the review: `progress/impl_live-talk-review.md`.

After the second look: each repository or worktree that holds the file has its settings of Git looked at; an open question is never hidden; for Codex only
`turn/started` or a question begins a turn; `non_execution_kind` says that a command did not run; the veto of the notes says the setting and the file to delete.
