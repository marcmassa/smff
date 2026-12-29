# Requirements — Decide and give orders from the panel

> Feature FEAT-014 from `feature_list.json`. The panel (FEAT-013) shows every project of the machine and what waits for a
> person, but to act on it the person goes back to a terminal, one project at a time. With this feature they act where they
> look: they update the framework of one project or of several, change its modules on the drawing, approve a spec after
> reading it, start and verify work, ask for a new feature, send an order to an agent and stop it, and answer what an agent
> asks.
>
> Changes and pull requests are FEAT-015. Each requirement is written in strict EARS and is verifiable by at least one
> specific test.

## Terms

- **Panel, project, checkout, main line, session, report, person's configuration folder:** as in FEAT-013.
- **Action:** a command that changes something and that the person starts from the page.
- **Update plan:** what `update-plan` says that it would do in one project, with its digest.
- **Different file:** one that the plan calls a conflict: the project changed or deleted it, or nobody knows who did.
- **Generated file:** one that the render of an agent CLI writes, as recorded by FEAT-012.
- **Order:** a text that the person sends to an agent CLI of this machine, which works on it without a screen.
- **Folder of an order:** the copy of the repository where it runs: the main one or one of its worktrees.

## Requirements

### R1 — Nothing happens without the person
- **Pattern:** Unwanted
- IF the person has not confirmed an action on a page that shows its project, what it does and the exact text or plan it
  carries, THEN the panel SHALL NOT run it. Each confirmation SHALL serve for one run only.

### R2 — Everything works from the terminal too
- **Pattern:** Ubiquitous
- Each action SHALL be one of the commands of the table of actions of `design.md`, which a person can also run in a terminal
  with the same result. The page SHALL show the whole command of each action.

### R3 — Only this page can act
- **Pattern:** Unwanted
- IF a request for an action lacks the secret of this run, does not say that its origin is the panel, is not JSON of at most
  64 KB, or names a project, a feature, a file, a report or an order that the panel did not list, THEN it SHALL be refused
  with nothing run. The panel SHALL start every command without a shell; a text of the person SHALL reach it only through
  its standard input or as the value of one `--name=value`, and no value SHALL be able to act as an option.

### R4 — Update the framework of one project or of several
- **Pattern:** Event
- WHEN the person asks to update one project, or the ones they chose, the panel SHALL compute the plan of each one against
  what the checkout's main line exports, and show the files that change, are new, are removed or are different, and the
  generated files that somebody edited. WHEN they confirm, it SHALL apply those plans and no others, one project after
  another. A project that fails or that changed since its plan was shown SHALL be left as it was before, and SHALL NOT
  stop the next ones.

### R5 — A finished update leaves the project working
- **Pattern:** Event
- WHEN an update is applied, the panel SHALL render again the agent CLIs that the project already had, and show for each
  project what changed, what stays different and whether the project's own `version` command accepts it. It SHALL say that
  the changes are not committed, and SHALL NOT commit them.

### R6 — An update can be undone
- **Pattern:** Event
- WHEN the person undoes the last update of a project, all the files that it changed, the generated ones and the ones
  accepted afterwards included, SHALL return to what they were; the choices of R7 to keep the project's text SHALL stay.
  IF a file was edited after the update, THEN nothing SHALL change and the file SHALL be named.

### R7 — Different files are decided one by one
- **Pattern:** Optional
- WHERE an applied update left different files, the page SHALL show for each one the difference between the project's text
  and SMFF's, and offer two choices: take SMFF's, with a copy of the project's, or keep the project's for good. A file
  without a choice SHALL stay as it is and appear again in the next plan.

### R8 — Work in progress is respected
- **Pattern:** Unwanted
- IF an order, a full verification or an unfinished update is open in a project, THEN the panel SHALL NOT update it and SHALL
  say which one it waits for. IF a session seems open, or the project keeps no log to know it, THEN it SHALL say so before
  the person confirms.

### R9 — The modules of a factory are changed on its drawing
- **Pattern:** Event
- WHEN the person puts or takes modules on the drawing of one project, or of the ones they chose, nothing SHALL change until
  they confirm. Before that the page SHALL show for each project the files that come and go; IF a setting that is on needs a
  module that leaves, THEN that change SHALL be refused with the name of the setting. A confirmed change SHALL follow
  R4 to R8, and undoing it SHALL also return the project's list of modules.

### R10 — A spec is approved beside its text
- **Pattern:** Event
- WHEN the person approves a feature in `spec_ready`, the panel SHALL record the approval with their name, the date, the
  digest of the text that the page showed and the answers they gave to its open questions. IF its requirements or its design
  are not the ones that the page showed, or the person did not reach the end of both, THEN it SHALL record nothing and
  say why.

### R11 — What a team policy asks is not skipped
- **Pattern:** Optional
- WHERE a project has a team policy, the panel SHALL NOT approve in it: it SHALL say who can approve and with which command.

### R12 — Start and verify
- **Pattern:** Event
- WHEN the person starts an approved feature, the panel SHALL move it to `in_progress`, or show why the project refuses. WHEN
  they ask to verify the main line of one project or of several that have `factory`, it SHALL queue each one; IF that commit
  already has a result, THEN it SHALL show that result and offer to repeat it.

### R13 — An order goes to an agent of this machine
- **Pattern:** Event
- WHEN the person sends an order, the panel SHALL start the CLI that they chose, among the installed ones that `design.md`
  names, in the folder that they chose, with the text as they wrote it. The page SHALL show the order from its start to
  its end, with its session among the agents.

### R14 — An order has the permissions that the person gives it
- **Pattern:** Ubiquitous
- Each order SHALL run, also when it is continued, with one of two permissions chosen by the person: only to read, or to
  change files of its folder. The panel SHALL NOT use any option of a CLI that skips its permissions, its sandbox or its
  trust of hooks. The page SHALL say what the chosen permission lets that CLI do, and any command that it adds to it.

### R15 — An order has limits and can be stopped
- **Pattern:** State
- WHILE an order runs, no other order SHALL start in the same folder, and the person SHALL be able to stop it: the CLI and
  everything it started SHALL end within 15 seconds, except a full verification that it left in the queue. An order SHALL
  end in the same way when its time runs out, 60 minutes unless the person says otherwise, and when the panel closes or is
  killed. The panel SHALL NOT end any process that it did not start.

### R16 — An order that ends says how it ended
- **Pattern:** Event
- WHEN an order ends, the panel SHALL say whether it finished, failed, was stopped or ran out of time, show the files that
  changed in its folder since it started, and keep its last answer, if there is one, as a report. WHILE its CLI keeps the
  session, the person SHALL be able to answer it, and the answer SHALL continue that same session.

### R17 — A new feature from the person's words
- **Pattern:** Event
- WHEN the person describes a new feature, the panel SHALL send an order that adds it to the project's list and writes its
  spec with `/spec`. The order SHALL carry the instruction to stop at `spec_ready` and SHALL NOT be given the
  command that approves; the feature SHALL then wait for the person as any other spec. IF, when the order ends, the feature
  has an approval or a state after `spec_ready`, THEN the page SHALL say so and SHALL NOT offer to start it.

### R18 — An answer reaches who asked
- **Pattern:** Event
- WHEN the person answers a report that has a question, the panel SHALL keep the answer beside the report. WHERE the report
  was sent with `report --wait`, that command SHALL print the answer and exit 0 within 5 seconds; IF nobody answers in
  30 minutes, or in the time it was given, THEN it SHALL exit 3 and say how to read the answer later. Inside an
  order it SHALL exit 3 at once and say that the answer comes by continuing the order. An answer SHALL NOT
  count as the approval of a spec.

### R19 — What was done is recorded
- **Pattern:** Optional
- WHERE a project keeps the activity log, each action SHALL leave one line in it with its name, its result and its time,
  without any text of the person, and SHALL be seen in the project's history. In every project, IF a command fails, THEN the
  page SHALL show what it printed, and SHALL NOT show the action as done.

### R20 — Still small, and orders apart
- **Pattern:** Ubiquitous
- The actions SHALL belong to the module `panel`, which SHALL stay under 540 KB, but for the orders to agents (R13 to R17), which
  SHALL be another optional module, `orders`, under 140 KB, and the page of measures, which SHALL be another, `measures`, under
  60 KB; without either the panel SHALL work and not offer it, and with both nothing SHALL change for the person. The core SHALL
  gain at most 15 lines. The page SHALL keep the rules of FEAT-013 for languages, sizes, keyboard, contrast and movement.

## Traceability with Acceptance Criteria

| Acceptance Criterion | Covered by |
|----------------------|--------------|
| A button updates the framework of one project or of the chosen ones | R4, R5, R6, R7, R8 |
| The architecture of a factory is changed on its drawing | R9 |
| A person decides without leaving the panel | R10, R11, R12, R18 |
| Features are created and orders sent from it | R13, R16, R17 |
| Agents never get more than the person gives them | R1, R14, R15 |
| It works from the terminal too | R2 |
| Nobody else can act through it | R3 |
| What happened can be known later | R19 |
| SMFF stays small | R20 |
