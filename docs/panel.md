# The panel: all your projects on one page

The module `panel` is a page on your computer that shows every project where you use SMFF: what is built and by
whom, what is stuck and what waits for you. Looking changes nothing; to act, you confirm a command.

## Start and stop

In your copy of the SMFF repository:

```sh
./.agents/bootstrap.sh panel
```

It prints an address. Open all of it: after `#` is the key, new at each start. Ctrl-C stops it. If port 4747 is taken, it uses
the next one; `--port 5000` asks for that one.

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
| Projects | How is each one, is its SMFF up to date, what waits for me? |
| Line | Where is each feature, and where was it before? |
| Agents | Who works now, on what, and who did in the last 14 days? |
| Measures | With the module `measures`: how long does the work take, and how good are the tests? |
| Orders | With `orders`: what did I ask of an agent, and how did it end? |
| Architecture | What parts does SMFF have, and which are in each project? |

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
- The page uses nothing outside; the agent of an order talks to its provider.
- To show your projects, it writes nothing in them and runs no program of theirs, but for a filter of their Git settings that was there before any order.
- What you confirm, completing a plan too, may run the project's programs, such as hooks, as you, with the variables of the panel's
  terminal, keys included.
- Closing the page stops nothing. Closing the panel stops its orders; another command goes on, to its limit.
- Without a log, a verification with `HARNESS_VERIFY_DIR` is not seen: do not update meanwhile.
- The panel writes its list, `turns/` beside it and, for a day, SMFF's files in `~/.cache/smff/releases/`.
- A link in a report opens only when you click it. Images are not loaded.

## When something is not seen

| What you see | What to do |
|---|---|
| It asks for its key, or refuses it | Open the last address of the terminal whole |
| A project is missing | Add it. SMFF must be installed there |
| "Its folder is not there" | It was moved: add the new one, take off the old |
| No agents | In Agents, "Agents that are not seen here" says why, such as no program, and what to do |
| Agents of another program | It must write the [activity log](telemetry.md) itself |
