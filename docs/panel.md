# The panel: all your projects on one page

The module `panel` is a page on your computer that shows every project where you use SMFF: what each one is made of, what is
built and by whom, what is stuck and what waits for you. Looking changes nothing; to act, you confirm a command.

## Start and stop

In your copy of the SMFF repository, double-click `panel.command` on macOS, or run it in a terminal:

```sh
./panel.command
```

It builds SMFF if this version is not built, starts the panel and opens your browser. Ctrl-C, or closing that window, stops it. Nothing
else starts it: who does not want it does nothing.

`./.agents/bootstrap.sh panel` only starts it, and prints an address. Open all of it: after `#` is the key, new at each start. The page then takes it out of the address, so a view
opened in another tab asks for it. If port 4747
is taken, both use the next one; `--port 5000` asks for that one.

It needs a browser from mid-2024 on; each project, `insight`, to record its work. It works with projects of this version and with those
of the last one in Python, which need `python3` until you update them.

## Choose the projects

In Projects, "Add projects": paste a path, or search inside a folder. "Take off the list" is inside each project; it deletes nothing,
and refuses while an order runs there. In a terminal:

```sh
./.agents/bootstrap.sh panel --look ~/code/shop    # says what a folder is
./.agents/bootstrap.sh panel --find ~/code         # prints the projects under it
./.agents/bootstrap.sh panel --add ~/code/shop     # adds one or more
./.agents/bootstrap.sh panel --remove ~/code/shop  # takes them out
```

A project with an active `team_policy` is shown, and nothing is approved there: team policy was retired.

To look or search changes nothing. **To add a project is to trust it**: the panel and your orders may then run the programs that it
names. The page shows those of its Git settings and hooks before you confirm.

"Create a project", with the module `create`, makes a new one with your agent: `docs/create.md`.

An old project, without a record of its installation, needs `update-adopt` once before it can be updated: the page gives the command.

Without the list, `~/.config/smff/panel.json`, it shows its own project.

## The views

| View | The question |
|---|---|
| Projects | How is each one, is its SMFF up to date, what waits for me? Each row has a small map of its project |
| Line | Where is each feature, and where was it before? Press one to see how it is made. [More](#the-chain-of-a-feature) |
| Agents | Who works now, with which tasks, and who did in the last 14 days? [More](#the-agents) |
| Measures | With the module `measures`: how long does the work take, and how good are the tests? |
| Orders | With `orders`: what did I ask of an agent, and how did it end? |
| Talks | With `talk`: work with an agent now, and answer what it asks. [How](talk.md) |
| Architecture | What is one project made of, what uses what, and which parts of SMFF does it have? [More](#the-map) |

## The map

Architecture shows one project at a time: its pieces, in columns from what a person touches to where the data is, with a line from
each piece to each one that it uses. The kinds are interface, application, module, shared code and data store. Press a piece to see
what it uses and what uses it, what it has inside, its last commit, its commits of the last 21 days and who works in it now.

Below the map: how many features are in each stage; the modules of SMFF, in two lists, to put, take or complete with a button or by
dragging; and, folded, the five moments that show how SMFF works.

### Where it comes from

Only from what Git tracks in the project: its files, its commits and what some files declare. Nothing of the project is run.

| Read from | Piece | Declared use |
|---|---|---|
| `Cargo.toml` | Each package: an application if it has a binary, else a module. A library that only tests use is none | Dependencies by `path`, its own or of the workspace |
| `package.json` | Each package: an interface with React, Vue, Svelte, Angular or Next; else an application if it serves HTTP or has `bin`; an interface if it uses `vite` or is in a folder such as `web`; else a module | Dependencies on another package of the project |
| `pyproject.toml`, `requirements.txt` | An application; a module if another has it as a local dependency and it serves no HTTP | Local dependencies |
| `go.mod` | Each module: an application if it has `package main` | `replace` to a folder, and imports of another module. `go.work` is not opened |
| Compose files, but those for tests | A service with `build` is an application; a known image of data (PostgreSQL, Redis and others) is a store | `depends_on` |

- A solid line is a use that a file declares. A broken one is **deduced**: from a piece with the client library of a store to that
  store, and from an interface that asks no application to those that serve HTTP.
- A library that pieces of three or more folders use, and that uses none of them, is shared code.
- Folders of tests, examples, vendored code and those that begin with a dot do not count.
- Above 24 pieces, those in the same folder become one. A line that a longer way already explains is not drawn; the piece lists it.
- A file that cannot be read or understood, is above 1 MB, or a value of `map` that is not valid, is named under the map, and the
  rest is drawn.
- The map is read again only when the last commit, the index of Git, a file that declares pieces, `agentic.json` or the day changes.
  A file that Git does not track yet does not count.

### `map`: correct it

`map` in `.agents/agentic.json` wins over what was read. Every key is optional:

```json
"map": {
  "names": {"src": "Server"},
  "kinds": {"src": "app", "web": "ui"},
  "groups": {"Importers": ["import/csv", "import/xml"]},
  "uses": [["web", "src"], ["src", "store:db"]],
  "hide": ["tools"]
}
```

| Key | What it does |
|---|---|
| `names` | Calls the piece of a folder something else |
| `kinds` | Gives it a kind: `ui`, `app`, `module`, `shared` or `store` |
| `groups` | Makes one piece, with that name, of several folders |
| `uses` | Adds a line from the first to the second. It counts as declared |
| `hide` | Takes a piece out, and those below its folder |

A piece is named by its folder, `.` for the whole project; one that comes only from a compose file, by `store:<service>` or
`service:<service>`. A folder in `names`, `kinds` or `groups` where nothing declares a piece becomes one, so a project in any
language can write its map.

## The chain of a feature

In Line, press a feature: its chain takes the place of the stations, from its spec to the main line. Press a step to see it from near;
Escape leaves the step, and then the chain. The bar of time shows the chain as it was at another moment, by its records.

- **What comes next** is above: the step, who does it, and how. To approve and to start there is a button; for the rest, the
  order to copy, to your agent when it begins with `/`, or to a terminal. The panel verifies only the last commit of the main
  line, so the verification of a branch is an order too.
- **A phase** says its pieces, its agents, its tasks and how its checks ended. When the project declares no check for a phase, it says
  that, and not that they passed. Phases of the same time go side by side.
- **A wait** is a line of dots, longer the more it lasted, up to 8 hours. It says for whom, when a record tells it: a person, a turn to verify, or
  nobody at work. Beside the title is all the time from the first record: that of work, that of waits and, drawn as an empty dotted
  piece, that which is **not recorded**. What goes on counts up to now, and phases at the same time count once.
- **How it is known:** a step with a broken edge is deduced from other facts, as the commits; one with a dotted edge is **not recorded**.

From a phase, **See in Architecture** lights its pieces in the map, and its agents open in Agents, those of that phase alone, on the day when it
began. One that was asked to go on is one agent, in several stretches. To leave that view by the bar shows all of them again. A piece
of the map names the features in progress that change it, with the state of each phase and the way to their chain. The branches of a feature are in its chain, and
not among the other changes.

## The agents

A session has a card for each of its sub-agents. While one works, its card says:

- **Its tasks:** those of its phase in `tasks.md`, each one done, in progress or to do by its mark. The one in progress is the
  first without a mark: that is **deduced**, as is which phase it was given. A review has no tasks.
- **Its ring:** the part of those tasks that is done, never the time.
- **Its pieces:** those of the files that the line *Owns* of its phase names; without that line, those that the branch of its
  feature changed, called deduced. Press one to open the map on it.
- **Its title:** what the session called the work, where the CLI tells it (`docs/telemetry.md`, "Titles of sub-agents").

A sub-agent without a feature and without a title is shown as **its task is not recorded**: nothing is made up. In a past moment a
mark has the time of the commit that made it; one without a commit is grey, "not recorded", and does not count as done.

Choose a state to see just the sub-agents working, finished or without a recorded end at the selected time. The counts
exclude the sessions themselves. With several sessions, each also shows its own counts. **All** brings the other
cards back. Following a phase from **Line** clears the state filter.

With the `room` module, go to **Now** and choose a project under **Resources**, or choose **Show session resources**
in the details of an active session or sub-agent. CPU, memory, process count and working copies belong to the whole
session. Sub-agents share its reading. Two CLIs can use the same session identifier and still have separate readings.
On Linux, CPU usage is the average since each process started.
The panel marks shared processes and says when it cannot identify one. It shows a reading for up to ten seconds.
**No recent reading** means the last sample has expired. A session shows its location. **Stop** is available here
only for an order that this panel started and asks for confirmation.

The working copies appear as they are measured. Choose **Whole copies** or **Build files only**, select the copies and
review the proposed removals. Check all ignored files before consenting. The panel reports the space freed for each
copy, including partial results. See [what stays and why](room.md). Close Resources by pressing the project again.

## Movement

A view comes from the side where its link is, in under half a second; the small map of a project grows into the large one; what
appears, moves or leaves does it from where it was. A press or a key ends the movement and is obeyed. With "reduce motion" in your
system, or a browser without view transitions, every change is immediate. When nothing changes and no agent works, nothing moves.

## What you can do

You see what will change and the whole command, and confirm. If that changed meanwhile, nothing is done. Changes, at the top, says
how. Nothing is committed: look with `git diff`; what Git ignores is only in the list of the last change. In a terminal, after `./.agents/bootstrap.sh`:

| On the page | Command |
|---|---|
| Complete the plan | `update-plan` |
| Update | `update-apply` |
| Change the modules (Architecture) | `update-apply --modules` |
| Undo the last change | `update-restore` |
| Use SMFF's file | `update-accept` |
| Keep the project's | `update-keep` |
| Approve the spec | `workflow-approve` |
| Start (a feature) | `workflow-transition` |
| Ask for the full verification | `verify --queue --start` |
| Repeat the verification | `verify --fresh` |
| Answer | `report --answer` |
| Send the order | `order` |
| Ask for the feature | `order --new-feature` |
| Continue the order | `order --resume` |
| Stop the order | `order --stop` |
| Remove a working copy | `room --free` |
| Remove build files | `room --builds` |
| Add to the list | `panel --add` |
| Take off the list | `panel --remove` |
| Create the project | `create --folder` |
| Agree to the page | `create --agree` |
| Set up and check | `create --finish` |
| Go on with my own agent | `create --own` |

Updates: `docs/maintenance.md`. A file that you changed stays until you choose SMFF's. A project "from another version" has files
that the main line of your SMFF never had: update that line first.

## Orders

An order gives work to Claude Code or Codex, with your quota. "Only read": the agent changes nothing. "Change files": in its folder,
and Codex in `/tmp` too. **The project's hooks and settings, if loaded, run as you, with your variables, and the agent can change what
they run: any command.** Send orders only where you trust the files. Read `docs/orders.md` first.

## Talks

In a talk you follow Claude Code or Codex as it works, answer it, correct it and stop it. What it does with your permission is not
in the table above: its buttons act at once. A talk that waits for you is in Projects and in Agents, where you can answer or close it. Read `docs/talk.md` first.

## Reports and answers

Reports, at the top, has the specs and what agents leave with:

```sh
./.agents/bootstrap.sh report result.md --feature FEAT-001 --ask "Shall I go on?"
```

A question waits in Projects until you answer it or, only in your browser, mark it as answered. The agent gets your answer at once with
`--wait`, or later with `report --read-answer`; from an order, when you continue it. An answer approves no spec and stays. A report has at most 512 KB; each repository keeps the newest 50.

## Privacy and safety

- Only this computer can open the page, with the key. Never share it.
- **The key does not stop your own programs**: one that reads the address can approve in your name, send an order. The name
  proves nothing.
- The page uses nothing outside; the agent of an order or a talk talks to its provider.
- To show your projects, it writes nothing in them and runs no program of theirs, but for a filter of their Git settings that was there before any order.
- What you confirm, completing a plan too, may run the project's programs, such as hooks, as you, with the variables of the panel's
  terminal, keys included.
- Leaving Resources stops measurement within five seconds. Closing the page leaves confirmed actions running.
  Closing the panel stops its orders and its talks. Other commands run until they finish or reach their limit.
- Without a log, a verification with `HARNESS_VERIFY_DIR` is not seen: do not update meanwhile.
- The panel writes its list, `turns/` beside it and, for a day, SMFF's files in `~/.cache/smff/releases/`.
- A link in a report opens only when you click it. Images are not loaded.

## When something is not seen

| What you see | What to do |
|---|---|
| It asks for its key, or refuses it | Open the last address of the terminal whole |
| A project is missing | Add it. SMFF must be installed there |
| The map is poor or wrong | Read what it says below it, and write [`map`](#map-correct-it) |
| "Its task is not recorded" | It has no feature or title: `insight`, and the adapter rendered again, record them |
| "Its folder is not there" | It was moved: add the new one, take off the old |
| No agents | In Agents, "Agents that are not seen here" says why, such as no program, and what to do |
| Agents of another program | It must write the [activity log](telemetry.md) itself |
