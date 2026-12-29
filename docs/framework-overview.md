# Framework overview

## The Problem

Without an explicit harness, AI agent interactions follow a recognizable pattern:

```
Human: "Add support for X"
Agent: (writes code without full context)
       (skips steps, assumes non-existent conventions)
       (leaves repo in an indeterminate state)
Human: (reviews, finds errors, asks for corrections)
Agent: (iterates without memory of the previous iteration)
       → Frustration, wasted time, inconsistent code
```

The root cause is not the agent's capability — it is the absence of structure. The agent has no declared source of truth, no explicit workflow to follow, and no persistent memory between sessions.

### The Solution

```
Human: "Add support for X"
Agent (architect-qa):
  1. Runs bootstrap.sh brief → finds a feature with sdd:true, status:pending
  2. Creates specs/FEAT-001-feature-x/requirements.md (EARS: R1, R2, ...)
  3. Creates specs/FEAT-001-feature-x/design.md (files, signatures, alternatives)
  4. Creates specs/FEAT-001-feature-x/tasks.md (checklist T1, T2, ... with R<n>)
  5. Runs spec-check and workflow-transition to spec_ready, then STOPS

⏸ Human: Reads the 3 files in specs/FEAT-001-feature-x/ and says "approved". /approve records it and starts the feature.

Agent (implementer):
  6. Follows tasks.md by phase, marking [x]
  7. Adds tests with R<n> ↔ test traceability
  8. Commits the work and runs ./check.sh at delivery → all green
  9. Another agent, or a person, reviews it
 10. Merges it, closes it with status: done, and logs in progress/progress.md

→ Full traceability. By default, a feature with a spec does not start without a recorded approval, nor end without its proofs.
```

---

## Impact

| What you get | How the framework enforces it |
|---|---|
| **Human approval and review** | By default, a feature with a spec does not start without a recorded approval, and no feature ends without checks that passed, a review (or a person's waiver of it) and its work in the main line ([the rule](workflow-contract.md#closing-with-evidence)). Names are declared, not authenticated |
| **Requirement traceability** | `trace` lists the test of each requirement from the names of the tests; the reviewer looks for the ones it does not find |
| **Persistent session context** | `AGENTS.md` + `feature_list.json` + `progress/current.md` give a new agent full project state |
| **Portable configuration** | One manifest drives six supported adapter entry points; capabilities differ by CLI |
| **Any stack, any language** | The framework itself is technology-agnostic. `project_detect[]` adds skills and permissions for the stack, and `check.sh` runs the usual checks of the common ones and those the project declares |
| **Customizable agent behavior** | Steering files tune per-role directives; lifecycle hooks automate SDD transitions |
| **Repeatable process** | Every feature with a spec, every sprint, every team member follows the same spec→approve→implement→done flow |

---

---

## Modules

The core is what every project needs: the workflow from `pending` to `done` with its approval and its proofs,
`./check.sh` and the staged checks, the adapters for each CLI, specs and the `/spec`, `/approve`,
`/implement` and `/done` commands. Eleven modules add the rest. A project takes the core and the modules it
lists. With no list it takes all eleven.

| Module | What it adds | Who needs it |
|---|---|---|
| `team` | Work records with an owner, evidence, handoffs and reviews a provider can authenticate | Teams that must show who approved and who reviewed |
| `factory` | Full verification of commits in the background, merges that must pass it, and a command for defects | Any project with a slow full suite or several branches at once |
| `pace` | A plan for the project checks, off until the project turns it on: light ones first, then heavy ones. Cargo checks for only the packages a change reaches | Projects with several checks and a slow delivery, or with a large Cargo workspace |
| `insight` | A local log of what happens, with its agents and tests; reports for the person; opt-in telemetry and digests of the progress logs | Projects that a panel shows, that measure the flow or that have long logs |
| `fleet` | Updates, removal, releases (with `team` too), pilots and the adapter capability matrix | Whoever maintains several installed projects |
| `panel` | A local page that shows every project, its features, agents and reports, and runs in them what the person confirms, as an update or an approval | No project, as it opens from the copy of SMFF, unless the person asks |
| `measures` | One more view in the page of the panel, which it needs: how long the work takes, how often it goes back and how good its tests are | Whoever has the panel and wants to see how the work goes |
| `orders` | The command that sends an order to Claude Code or Codex, with a permission and a limit of time, and stops or continues it. With the panel, also a view of its page | No project, as it is used from the copy of SMFF, unless the person asks |
| `create` | The command that makes a new project from a name and a few words, and sets it up once its documents are written, with `fleet`, `panel` and `orders` | No project, as it is used from the copy of SMFF, unless the person asks |
| `program` | Nothing: every project has [what runs the commands in Rust](#commands-in-rust). The name stays for the lists that have it | Nobody has to choose it |
| `changes` | The command that lists what waits outside the main line, shows what each change has and how it is, keeps remarks, saves it and gives the next command to let it in, with [a program](#commands-in-rust) | Whoever says yes to the work of agents |

One panel is enough for all the projects of a computer: open it from the copy of SMFF, and do not install it in them. If `.agents/lib/panel.py`
exists, `docs/panel.md` says how to use it. If `.agents/lib/orders.py` exists, `docs/orders.md` says how to send an order; it works without the panel.
If `.agents/lib/create.py` exists, `docs/create.md` says how to create a project, on the page or in a terminal.
If `docs/changes.md` exists, it says how to look at what waits, save it and let it in.

Sizes of an export (sum of file sizes, with its inventory; 1 KB is 1,000 bytes; the template's own tests and specs are not exported):

| Modules | Size | Files |
|---|---|---|
| none (core only) | 815 KB | 158 |
| `factory` | 857 KB | 162 |
| `factory`, `insight` | 981 KB | 176 |
| all eleven | 2,231 KB | 305 |

The panel is the largest module, and never more than 580 KB.

How to choose and change them: [customization](framework-customization.md#choosing-and-changing-modules).

## Commands in Rust

Two commands are written in Rust: `on-agent`, the hook that notes the sessions, turns and sub-agents of an agent CLI in the
local log, only for projects with the module `insight`; and `changes`, for whoever says yes to the work of agents.

- **An update** from a version with that hook in Python takes the Python away, and the program does its work.
- **Without the program** on this computer, also after an update that asks for another one, the hook writes nothing and says
  nothing. The plan of the update, `program --version` and the panel say it. All else works, with its lines in the log.
- **Going back**, to the version of before or to the commit before the update, returns the hook in Python. It needs no
  program and no Rust. The programs that you have stay where they are.

Every project has two files for this, a launcher and the fingerprint of the source it needs, and no Rust source or executable.

To try it, run this in the project.

```sh
./.agents/bootstrap.sh program --version
```

**If the requested version has not been built on this machine**, the command exits with code 2 and prints `./rs/build.sh <source-digest>`.
Run the exact line it prints in a trusted SMFF checkout with Rust and Cargo installed.
The 64-character fingerprint selects the source from Git history. If the source had no commit,
use the original checkout while it still has that source.

To build the current source, run this in the SMFF checkout.

```sh
./rs/build.sh
```

The build is offline. If crates are missing, run the printed `cargo fetch` line when online,
then repeat the build. Use the path it gives you for an older version. For the current checkout, run

```sh
cargo fetch --locked --manifest-path=rs/Cargo.toml
```

Only crates.io is supported for now. A mirror puts the downloads where the build cannot find them.
Retry the version command in the project. It should print `smff` and the source fingerprint.

**A computer without Rust** takes the program from one that has it. There, `./rs/build.sh --pack` makes a file for
computers of its own kind, `--pack=<target>,<target>` one for each kind named, and prints the whole order. It offers only
the kinds where the program was run, in `rs/targets.txt`. Send both by a way you trust,
and run the order in the SMFF checkout or in a project that has this version. It needs neither Rust nor network.

```sh
./.agents/bootstrap.sh program --take=<file> --source=<source> --target=<target> --digest=<sha256>
```

It takes the file only if the order, the computer and the program agree. If not, it says why and changes nothing.

**Where it lives.** Versions share a private store outside your projects, under
`$XDG_DATA_HOME/smff/programs` or `~/.local/share/smff/programs`. To choose another,
set `SMFF_PROGRAMS` to the same absolute path for the build and the command.

**Other refusals** also exit with code 2. Nothing ran. If the store is shared, use a private
directory (mode 700) under folders only you can write. If a receipt or executable changed,
check the named file before removing it and rebuilding. If the launcher or source fingerprint
changed, resolve the installation conflict first. Rebuilding cannot repair those two files.

