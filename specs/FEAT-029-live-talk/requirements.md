# Requirements — To work with an agent from the panel, live

> Feature FEAT-029 from `feature_list.json`; this spec lives in `specs/FEAT-029-live-talk/`. The owner asked for it on 2026-12-30: the
> panel has to be where the work is done, instead of a CLI in an IDE. It stands on the orders of FEAT-014 and on the chain of
> FEAT-028. An order stays what it is: a text, a limit and an end. A talk is a session that the person follows and answers.

## Requirements

### R1 — A talk begins where the work is
- **Pattern:** Event
- WHEN the person begins a talk, from a project, a feature, a step of its chain or a piece of the map, it SHALL begin in that folder
  and SHALL carry what it was begun from as its first lines, shown before they are sent. They SHALL choose the agent CLI and what it may do.

### R2 — It is seen as it happens
- **Pattern:** State
- WHILE the agent works, the talk SHALL show within 1 second what it says, each tool that it uses with what it was given, how each command
  ended, the files that it changes and its sub-agents. What is long SHALL be folded. All of it SHALL reach the page as text.

### R3 — The person answers, corrects and stops
- **Pattern:** Event
- The person SHALL be able to write at any moment: a message sent while the agent works SHALL wait until its turn ends, say that it waits, and be able
  to be taken back or sent now, which interrupts the turn. WHEN the agent asks something with options, the talk SHALL show them and send the choice.
- WHEN they stop it, the agent SHALL end within 15 seconds, at most 40, its changes SHALL stay, and the talk SHALL go on with the next message.

### R4 — It asks before it does
- **Pattern:** Event
- WHEN the agent wants to use a tool that its permission does not cover, the talk SHALL stop and show exactly what: the whole command, never folded,
  with what cannot be seen made visible, and its folder; or the file and its difference. The person SHALL be able to allow it once or to refuse it with a reason
  that the agent reads. IF nobody answers in 30 minutes, THEN it SHALL be refused. IF what asks does not work, THEN nothing SHALL be allowed.
- Only a command whose program is outside the folder and in a short list of known ones that change nothing SHALL be able to be allowed for the rest of the talk.
- There SHALL be no way to allow everything, and no option that skips the permissions of a CLI SHALL be used.

### R5 — What it may do without asking
- **Pattern:** Ubiquitous
- A talk SHALL have one of three permissions: to read; to change files of its folder; or that and to run the checks that the project declares in
  `quality_checks`. No setting, hook or server of the project SHALL be loaded by the CLI. The checks SHALL be those declared when the talk began; IF their
  declaration or a file that they name changed since, THEN it SHALL be asked again, with the difference.
- Before a talk begins, the panel SHALL say what each permission means with that CLI, what SMFF cannot stop, and, with the third one, that **the agent can run
  any code, by writing it in a test**.

### R6 — What it may never do unseen
- **Pattern:** Unwanted
- IF an agent runs the command that approves a spec, that waives a review or that records one with the name of a person, THEN SMFF SHALL refuse it. A change to
  `feature_list.json`, `progress/proofs/`, an approved spec, `.agents/`, `.claude/`, `.codex/` or what is of Git SHALL be asked each time.
- WHEN a turn ends, the talk SHALL say which features changed state or got an approval in it, and the panel SHALL start none of them until the person approves it.
- The page SHALL say that a command that was allowed runs as the person, and that nothing stops what it does then.

### R7 — Nothing waits unseen
- **Pattern:** State
- WHILE a talk waits for an answer or has ended its turn, it SHALL be in "Waiting for you" and in the title of the page, in every view. WHERE the person
  allows it, the browser SHALL notify them, without any text of the talk.

### R8 — It can be left and taken up
- **Pattern:** Event
- WHEN the page is closed, the talk SHALL go on while the panel runs. WHEN the panel ends, its agents SHALL end, and each talk SHALL be able to be continued
  later from where it was. WHILE it rests, the page
  SHALL give the command to go on with it in a terminal, and SHALL say that what asks (R4) is not there.

### R9 — What is kept, and where
- **Pattern:** Ubiquitous
- The text of a talk SHALL be kept only in this machine, in the Git folder of the project, readable only by the account of the person, for the newest
  50 and at most 5 MB each. The person SHALL be able to delete one; the page SHALL say that
  the CLI keeps its own copy, and that a talk can have secrets that the agent read. Neither the activity log nor telemetry SHALL have any of it.

### R10 — What it costs
- **Pattern:** Optional
- WHERE the CLI says it, the talk SHALL show how much it has used, and how full its context is. It SHALL say that it spends the quota of the person's account.

### R11 — It leaves work, not only words
- **Pattern:** Event
- WHEN a turn ends, the talk SHALL say which files changed since it began and which tasks were marked, and SHALL offer what comes next in
  the chain: its button where the panel can do it, or its command.

### R12 — One hand on each folder
- **Pattern:** Unwanted
- IF another talk or order that writes is open in a folder, or a verification or an update needs it, THEN a talk that writes SHALL NOT begin there, and SHALL say which one it waits for.

### R13 — Its size, and what it needs
- **Pattern:** Ubiquitous
- It SHALL be a module, `talk`: a crate of at most 160,000 bytes and a folder of the page of at most 70,000; `panel` SHALL grow by at most 4,000, within its 580,000. Without it, the rest SHALL work as today. No library
  SHALL be added. IF a CLI lacks something that a talk needs, THEN the panel SHALL say what and offer an order in its place.

### R14 — The talks that wait, in Agents
- **Pattern:** State
- WHILE talks wait for the person, the view Agents SHALL list them, with how long each one waits, and SHALL let the person open, answer or close each one.
  WHEN one is closed, its agent SHALL end and its text SHALL be kept, so that it can be continued (R8). (Added on 2026-12-30, with the owner's approval.)

## Traceability with Acceptance Criteria

| Acceptance Criterion | Covered by |
|----------------------|--------------|
| The work is done from the panel, instead of a CLI in an IDE | R1, R2, R3, R8, R11 |
| An agent can run commands, with the person's permission | R4, R5, R6 |
| The person knows when they are needed | R7, R14 |
| Nothing leaves the machine and nothing is put at risk | R4, R6, R9, R12 |
| SMFF stays small and without a lock-in to a CLI | R10, R13 |

## Open questions

| # | Question and options | Recommended |
|---|---|---|
| Q1 | Which CLIs first? (a) Claude Code, and Codex after it in the same feature; (b) only Claude Code | (a): what Codex offers for this is marked experimental, so it goes in its own phase and can be left out without stopping the rest |
| Q2 | Sessions that began in a terminal? (a) only those that began in the panel; (b) those too | (a): (b) needs to read the private files of each CLI, which SMFF does not do |
| Q3 | The permission that is proposed? (a) to change files, asking for each command; (b) that and the checks of the project | (a): with (b) the agent can run any code that it writes in a test. Who trusts the task chooses (b), knowing it |
| Q4 | What else of a CLI? (a) to choose the model now; its own commands, images and compacting, later; (b) all now | (a): each one goes another way in each CLI |
| Q5 | Is the rest built if the proof of phase 1 fails? (a) no: the owner is told, and the spec changes; (b) with less | (a): without a gate that asks for sure, there is no talk that writes |
