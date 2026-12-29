# Design — Create a project from the panel

> Technical decisions to implement FEAT-019. Names, limits and figures were checked against `main` on 2026-12-26. "Tried" means seen
> with a prototype outside the repository, on macOS, with invented agent programs: no real one was used.

## Summary

The page asks for a name, a place and a few words. Commands make the folder and, at the end, set it up; both are those of
`INSTALL.md`. What needs judgement is written by an agent, in two orders that exist already (`order`, `order --resume`).
Between them the person agrees to `PROJECT.md`.

| Step | Who | What | Spends |
|---|---|---|---|
| `folder` | panel | `export --modules factory,insight`, `git init`, the list | no |
| `brief` | agent, order 1 | `PROJECT.md`, by step 4 of `INSTALL.md` | yes |
| `agree` | person | reads it; asks for a change (one more order) or agrees | only a change |
| `rest` | agent, order 2: the same session | `README.md`, `DESIGN.md`, `steering/global-conventions.md`, `feature_list.json`, by step 9 | yes |
| `finish` | panel | looks for what was planted; in a copy, `init --apply`, `add-steering`, `check.sh`, `init --pending`; then puts in the project what the copy has | no |

**Setting up goes last**, and not before the documents as in `INSTALL.md`. Until then the project has no settings of an agent program,
so none of its hooks can run what an order wrote. Tried: `init --apply` then takes 1.5 seconds and says `COMPLETE`, or that only
`steering/implementer-patterns.md` is left, which the panel deletes as `INSTALL.md` says when nobody wrote it.

**A new project has no checks of its own (step 10):** it has no code. As `INSTALL.md` says, the first feature adds them. So no
command that an agent proposes is ever run here.

**Supersedes:** FEAT-014 R3, only in this: a path that the panel did not list may arrive at `/place`, which changes nothing, and `create`
takes only one that `/place` answered. It is what FEAT-018 did for `add`.

## Affected Files

| File | Action | Reason |
|---------|--------|-------|
| `.agents/lib/create.py`, `.agents/lib/create_files.py` | create | the command: the place, the folder, the step, the agreement, the setting up; and apart, because one file would come near 20,000 bytes, what is there and what can be (R1–R4, R6–R11, R13) |
| `.agents/lib/panel_create.py` | create | `Part`, `ACTIONS` and `DATA`, as `panel_orders.py`; `plugged()` of `panel.py` finds it by its name (R1, R2, R5, R7, R8, R10–R12) |
| `.agents/create/create.js`, `.agents/create/text-create.js` | create | the page and its words (R1, R2, R4–R11, R13, R14) |
| `docs/create.md` | create | what each step does, spends and leaves; how to undo it; the terminal (R5, R11, R13) |
| `.agents/schemas/modules.json` | modify | the module `create`, which needs `fleet`, `panel` and `orders` (R14) |
| `.agents/bootstrap.sh` | modify | the command, in the row of `panel` and `order`, and `docs/create.md` in the list of `export`. It is bash: no line of the core's Python. It ends with 19,982 bytes of 20,000, so its help does not name the command (R14) |
| `.agents/panel/{app,add,modules,text-modules}.js`, `docs/panel.md` | modify | the button, a view without a place in the bar, the module in Architecture, four rows of actions: 1,008 bytes, tried (R1, R14) |
| `README.md`, `docs/framework-overview.md`, `docs/telemetry.md`, `.agents/commands/init.md` | modify | one more module; three more actions in the log (R14) |
| `tests/test_create*.py`, `tests/test_panel_create*.py` | create | with the invented agent programs of `orders_support.py` |
| `tests/test_{modules,modules_texts,panel_texts,panel_drawing,panel_page,export_texts,activity_format}.py` | modify | they list the modules, the views, the actions or the files with Spanish; all but `modules_texts` failed with the prototype |

**A button and not a tab:** with a seventh name in the bar, its last button left the screen at 1,100 pixels (tried).

## Signatures and Structures

```
create --look=<folder>                             {folder, warn: icloud | network | null, left}; changes nothing
create --folder=<folder>            < words        makes it, and adds it to the list
create --step=<folder>...                          for each, a line: {root, step, left, faults, strange, page, digest, hidden, order, change, own, mend}
create --agree=<folder> --digest=<d> --by=<name>   writes the agreement in the page with that digest
create --finish=<folder> --clis=<cli>[,<cli>]      sets up; can be repeated
create --own=<folder>                              hands it to the agent of the person, for good
create --mend=<folder>                             puts back the files of SMFF that changed
```

| Action (`ACTIONS`) | Command | Turn, limit |
|---|---|---|
| `create` | `create --folder={project}`, words by standard input; `names='place'`, `logged=False` | the list's, 2 minutes |
| `create-agree` | `create --agree={project} --digest={digest} --by={by}` | the project's, 1 minute |
| `create-finish` | `create --finish={project} --clis={clis}`; `runs=True` | the project's, 5 minutes: `check.sh` can wait 2 for its turn in the machine |
| `create-own` | `create --own={project}` | the project's, 1 minute |

The orders are the actions `order` and `order-more`, with `--may=write` and 20 minutes. `orders` gets no byte: it has
488 left. Their confirmation shows the whole text, the permission, the limit and the cost. `--step` gives the text: fixed
instructions, and after them the words of the person. A change goes on with the same session, after fixed words too (`change`): alone, one that
begins with `/` or `!` would be refused after the yes. The fixed words of all of them say which files to write and no others, and not to do the start
nor the closing of session of `AGENTS.md`. If the session was lost, a new order has the instructions and the change.

`DATA`: `/create`, the creations, and `/place?folder=`, which runs `--look`. Both run the command through `panel_add.apart` with 10 seconds, and
with three processes that do not end no other begins. `--step` has a thread for each project and says each one when it knows it: one whose
disk does not answer is `silent`, holds no other and refuses its actions. With three projects `/create` took 66 ms (tried).

**The record** is `smff/create.json` in the Git folder, beside the orders: the words of the person, the digest of each file that SMFF
put (path, content, whether it can be run), what Git would run then, the page that was agreed and its line, what the setting up will leave, and
whether it is over. It has 20 KB, and 38 at the end. It goes nowhere with Git. The sandbox of Codex does not write in the Git folder
(`docs/orders.md`); that Claude Code does not either is to be seen in T15. It is no wall against another program of the
person, as in FEAT-014.

**The step is known by the files:** places left in `PROJECT.md` → `brief`; its digest is not the agreed one →
`agree`; places left elsewhere, or a list of features that does not serve → `rest`; nothing → `finish`. So nothing has to be noted when an
order ends, also when the panel was closed then. When it is over the page shows the command of the first commit, until there is one.

## Algorithm / Flow

**The folder (R3).** It is made in `.smff-new-<random>/<name>`, beside its place, and `os.rename` puts it there: the system does it whole,
over nothing or over an empty folder, and refuses any other. Tried: of two at once, one is made and the other is told
`taken`; killed at four moments, the place was empty or whole. After a power cut that hidden folder can stay:
`left` names it the next time that something is created there, and nothing deletes it. If the cut comes before the list, `--look` says
`begun`: add it to the list, as FEAT-018 does, and go on.

| Places that are refused (R2) | What the page says |
|---|---|
| a project was begun there | add it to the list, and go on |
| it is there and is not empty, or is a file or a link | another name; to put SMFF in what exists, "Add projects" gives the sentence for an agent |
| inside a repository, a project or the copy of SMFF | choose a folder out of it |
| the folder that would hold it is not there, is closed or does not answer in 10 seconds | make it, give permission, or connect its disk |
| the path is not whole | begin with `/` or `~/` |
| the name begins with `.`, `-` or `~`, ends with a dot or a space, has a control character or one of `/ \ : * ? " < > \|`, is reserved in Windows, or has more than 100 bytes | which names serve |
| less than 50 MB are free (a project has 1.3 MB) | the disk is full |
| the panel was not opened from the copy of SMFF | open it from there |

Quotes, `$`, spaces and accents serve: a whole creation in `Fleca $HOME l'àvia` passed (tried). What made them fail in the draft
is mended in `main`.

**iCloud and network (R4).** On a Mac, a folder above it has the attribute `com.apple.icloud.desktop` (seen on a Mac that copies
Documents and Desktop) or is `Mobile Documents`; anywhere, `df -l` does not take it as a disk of this computer. Another
service that copies folders is not known, and `docs/create.md` says so.

**The words of the person** have at most 40,000 bytes, and the request 64 KB, as today: `long()` of `act-parts.js` measures it before it is
sent. Under the field are the questions of step 2 of `INSTALL.md` in one sentence. What they do not say, the agent proposes, with
its reason; it asks at most three questions in its last answer, which the page shows beside `PROJECT.md`. An answer is a change.

**The agreement (R6, R7).** `--step` gives the page and its digest from one read, with `readable` and `unseen` of `panel_files.py`, as `/spec` does: its
comments are shown as text, and the page says how many characters are not seen. `--agree` replaces the line under `## Agreement` with `<name> · <date>`, only if the page has the digest that
was shown. Any edit after that, by anyone, asks for it again; if the four documents of `rest` are written by then, they stay, and after the new agreement the page says
that they are of the page of before, and offers that order again or to go on. If somebody else wrote that line, the page says so: the
person asks for a change that puts it back, or goes on with their own agent.

**What can be there (R8).** A new project has no code, so the rule says what is right and not what is wrong. Everything in the folder must be one of these:
- a file of SMFF, as the record says;
- a document of the orders, a regular file that cannot be run: `PROJECT.md` always, and the four of `rest` from the first agreement on, which the
  record keeps, whatever the step is now;
- `progress/current.md` and `progress/history.md`, regular files that cannot be run: `AGENTS.md`, which Codex reads by itself, tells each agent to
  write them when it ends. They stay as they are;
- a plain document: `.md`, `.txt`, `.csv`, `.pdf`, an image or a document of an office, a regular file that cannot be run, in no hidden folder nor
  in `hooks/`, and whose name does not begin with `CLAUDE`, `GEMINI` or `AGENTS`, in any case, when it ends in `.md`;
- `.DS_Store`, and `__pycache__`, which is left out of the look and never copied, so nothing of it is run.

Of Git, only what runs a program counts: hooks, and the settings of `panel_look.RUNS` and `SHELL`, when they are not those of the start. A
name or a remote stops nothing. Tried: `json.py`, `lib.so`, `tests/run-suites.sh`, `CLAUDE.md`, `docs/AGENTS.md`, `.vscode/tasks.json`,
`core.fsmonitor`, a changed `check.sh` and roles written in the manifest were named; notes, a photo, `user.name` and a remote were not.

For each name the page says what to do, and has a button to look again:

| It is | What to do |
|---|---|
| new | delete it, or take it out of the folder until the project is ready. Also `.idea/` and `.vscode/`: Git ignores them here, so nobody else would see one that an order planted |
| of SMFF, and changed | the whole command of `create --mend`, which makes the files again and puts back those that are the same as the record says, never a document that is accepted here; with another version of SMFF it refuses, and the way is to create again |
| of Git | take that setting or hook out |

**The setting up (R9, R10).** The project runs nothing until it is ready. `--finish` holds the lock of the orders of that folder (`order_record.lock`), which its
commands inherit, looks, and copies what it looked at to `smff/ready` in the Git folder. It compares the copy, runs there the four commands, and notes
the digest of all that the copy has (`will`). Only then it puts each file in the project, whole, one after another. So:
- if a check fails, or `check.sh` finds no free turn, the project is as it was;
- if it is cut before `will`, it begins again; after it, it goes on, and accepts only files as they were before or as `will` says;
- a file planted after the look is never run: it is in no copy.

Tried: 47 cuts with `SIGKILL`, of which 4 fell while the files were being put; going on gave each time the same files as without a cut, but
for caches. A `json.py` planted after two of those 4 was named, and not run. It takes 4 seconds.

The person chooses there the programs that they will use in the project, among the six that `init` knows, with that of the orders marked: they
are not the names of the orders (`claude` is `claude-code`). The list of features needs one or more, each `pending`, without
approval, for `implementer`, with its own `id`. `steering/implementer-patterns.md` goes if nobody wrote it.

**The own agent (R11).** Only the action `create-own`, or that command, hands a creation over: the record keeps it, and it cannot be taken back. Roles
that appear without it are a change of R8. The text is "Read .agents/INSTALL.md in <folder> and finish the installation of SMFF that is
begun there: see "Already installed"", and the words of the person. That guide does all the rest, the agreement too. The page shows what is
left, by the rule of `panel_look._left`: roles, then examples, then places to write (`pending.py` alone does not see that the roles are missing: tried).
When none of the three is, it says that the agent finished and that the panel did not check it, with `./check.sh`; never "ready".

**Meanwhile (R12).** `Part.check` refuses with `begun` every action of the project but `order-stop`, `answer`, `remove`, `add` and those of the step. `order` passes in
`brief` and `rest`, `order-more` also in `agree`, and none with something named by R8; so does an order written in the view Orders. An order takes no turn and its
confirmation serves 10 minutes, so `create` puts its own function in `apart` for both, which asks again and then calls that of `orders`. Tried: one confirmed before
a file was planted was refused when it was sent, and one sent in a terminal during `--finish` found the folder taken.

**Undoing (R13)** has no command: the folder is new. Take it off the list, which exists, and delete the folder. The confirmation says it.

## Error Handling

| Condition | Response |
|-----------|-----------|
| `export` or `git init` fails, or the disk fills | what they said; the folder that was being made goes away and the place is as it was |
| The order fails, is stopped or runs out of time | what it wrote stays; the step is the same or the next one, by the files; asking again is one more yes |
| Another order runs there | the page shows it, with its button; `orders` lets one run in each folder |
| The page changed while it was read | `changed`: read it again |
| `--finish` fails | what it printed; the project is as it was; repeat it, or hand it over |

## Decisions taken

| # | Decision | Reason |
|---|---|---|
| D1 | Modules `factory` and `insight`, not asked | the table of `INSTALL.md`: without `insight` the panel does not show its agents. `team` is left out, because nobody was asked who approves: the end of the creation says that whoever needs it adds it in Architecture |
| D2 | Two orders, with the agreement between them | one would pay for a whole project when the page was misunderstood |
| D3 | The page offers the first agent program that can take an order, and the person can choose the other | there are at most two |
| D4 | The place proposed is beside the last project of the list | it is where the person keeps them |
| D5 | No command to take out a creation | the folder is new and theirs. A remover would need rules for what each one wrote |
| D6 | Repositories with code are not for this | something of the team can be in the way, and that needs a conversation. "Add projects" gives the sentence |

## Measured cost

| Part | Bytes of the prototype |
|---|---|
| `create.py` | 18,369 |
| `panel_create.py` | 5,445 |
| `create.js` | 11,659 |
| `text-create.js`, in two languages | 10,268 |
| **module `create`, without its document** | **45,741** |
| `panel` | 1,008 more: 577,704 of 579,836; `docs/panel.md`, 5,888 of 6,000 |
| `orders`, core | 0 |

The prototype made a project from the form to the end, in a real browser with an invented agent program. It lacks the document,
about 4,000 bytes, and the finish of the page. The code that was built is larger: with phases 1 to 4
done the module has 44,980 bytes, and with the page and its document it will be near 67,000. The 75,000 of Q1 leave room for the reviews.
Nothing has to leave to make room. If the owner prefers (b) of Q1, no part of `panel` of that size can leave without losing a view.

## Discarded Alternative

- **One order that follows all of `INSTALL.md`.** It needs permission for commands, some of files that it can change, and it would agree
  to the page by itself.
- **Only the folder and a text for the own agent, without orders.** It would cost clearly less (not measured), and it is what R11 gives. But the person would
  leave the panel at the second step, which is what the owner asked to avoid. It is what remains if the size does not convince.
- **`update-plan` to know what was planted.** It believes the record of the project, and does not see files that were added.
- **A new kind of order, as `--new-feature`.** `orders` has no room, and the ones that exist are enough.

## Risks and Edge Cases

- **No real agent program was tried.** T15 makes one small creation with each, which spends quota: only with the yes of the owner. If one of them does not
  obey the two texts, they change before the review.
- **A poor page passes every check.** That is why the person reads it before the second order.
- **Codex can run commands in its sandbox,** and Claude Code some that change files: the confirmation of the order says it today.
  That text also speaks of the hooks of the project, which here has none yet.
- **The files of SMFF are those of its copy as it is,** as with `export` today: from a branch, the panel can say later that the project
  is from another version.
- **A plain document that an agent added stays:** it stops nothing, nothing runs it, and the first commit shows it.
- **A project that needs a file of code from the first day** waits: it is put there when the project is ready.
- Out of scope: repositories with code, cloning, templates of projects, remote repositories, Windows without WSL.
