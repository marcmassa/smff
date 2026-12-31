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


## Modules

The core is what every project needs: the workflow from `pending` to `done` with its approval and its proofs,
`./check.sh` and the staged checks, the adapters for each CLI, specs and the `/spec`, `/approve`,
`/implement` and `/done` commands. Ten modules add the rest. A project takes the core and the modules it
lists. With no list it takes all ten.

| Module | What it adds | Who needs it |
|---|---|---|
| `factory` | Full verification of commits in the background, merges that must pass it, and a command for defects | Any project with a slow full suite or several branches at once |
| `pace` | A plan for the project checks, off until the project turns it on: light ones first, then heavy ones. Cargo checks for only the packages a change reaches | Projects with several checks and a slow delivery, or with a large Cargo workspace |
| `insight` | A local log of what happens, with its agents and tests; reports for the person; opt-in telemetry and digests of the progress logs | Projects that a panel shows, that measure the flow or that have long logs |
| `fleet` | Installing SMFF in other projects, updates, removal and what each CLI enforces | Whoever maintains several installed projects |
| `panel` | A local page that shows every project, its features, agents and reports, and runs in them what the person confirms, as an update or an approval | No project, as it opens from the copy of SMFF, unless the person asks |
| `measures` | One more view in the page of the panel, which it needs: how long the work takes, how often it goes back and how good its tests are | Whoever has the panel and wants to see how the work goes |
| `orders` | The command that sends an order to Claude Code or Codex, with a permission and a limit of time, and stops or continues it. With the panel, also a view of its page | No project, as it is used from the copy of SMFF, unless the person asks |
| `create` | The command that makes a new project from a name and a few words, and sets it up once its documents are written, with `fleet`, `panel` and `orders` | No project, as it is used from the copy of SMFF, unless the person asks |
| `program` | Nothing: every project has [what runs the program](#the-program). The name stays for the lists that have it | Nobody has to choose it |
| `changes` | The command that lists what waits outside the main line, shows what each change has and how it is, keeps remarks, saves it and gives the next command to let it in | Whoever says yes to the work of agents |

One panel is enough for all the projects of a computer: open it from the copy of SMFF, and do not install it in them.
The program has the code of all the modules. One that a project does not list is not there for it: its commands say which module is missing,
exit 2, and its page of `docs/` is not installed.

How to choose and change them: [customization](framework-customization.md#choosing-and-changing-modules).

**The module `team` was retired**: work records with an owner, handoffs, evidence for each requirement and review by GitHub. What is left is in
[the workflow contract](workflow-contract.md): who approved, who reviewed, and the checks. A project with an active `team_policy` cannot
update ([what it can do](maintenance.md#from-a-version-in-python)).

## The program

All the commands of SMFF are in one program, written in Rust. A computer has it once for each version, for all its projects.
A project has no source nor program: only a launcher, and the digest of the source that it asks for. It needs no Python, Rust or bun.

To see if this computer has it, run this in the project. It prints `smff` and the digest.

```sh
./.agents/bootstrap.sh program --version
```

**Without it** every command and every check exits 2 and prints the order that brings it. The hooks of an agent do not
stop it, so editing goes on, but nothing is recorded. The hook before a commit refuses, as it cannot look.

### With Rust: build it

In a checkout of SMFF that you trust, with Rust and Cargo:

```sh
./rs/build.sh                    # the source of this checkout
./rs/build.sh <source-digest>    # the one that a project asks for: it prints this whole line
```

The second takes the source from the history of Git. If that source was never in a commit, build it in the checkout that has it.
The build is offline. If crates are missing, run the `cargo fetch` line that it prints, once, with network. Only crates.io is supported.

### Without Rust: take it from another computer

On a computer with Rust, in a checkout of the same version, `./rs/build.sh --pack` makes a file for computers of its own kind,
`--pack=<target>,<target>` one for each kind named, and prints the whole order. It offers only
the kinds where the program was run, in `rs/targets.txt`. Send both by a way that you trust,
and run the order in the SMFF checkout or in a project of this version. It needs neither Rust nor network.

```sh
./.agents/bootstrap.sh program --take=<file> --source=<source> --target=<target> --digest=<sha256>
```

It takes the file only if the order, the computer and the program agree. If not, it says why and changes nothing.

### Where it is, and other refusals

It is in a private folder out of your projects: `$XDG_DATA_HOME/smff/programs`, or `~/.local/share/smff/programs`. To choose another,
set `SMFF_PROGRAMS` to the same absolute path for the build and for the commands. Others must not be able to write in it, nor in the
folders above: mode 700.

The launcher looks at all this each time, and with any doubt runs nothing and exits 2. If the program or its receipt changed, look at the file
that it names, delete it and build or take it again. If a file of `.agents/program/` is not as it was installed, solve that
first with `update-plan`: to build again does not repair them.

### Keeping old programs

A normal build can reclaim unused programs after it installs the new one. By default it keeps everything.
If the panel lists **every project sharing this store**, the owner can declare that for one build
with `SMFF_PANEL_COMPLETE=1 bash rs/build.sh`. Leave it unset if any installation might be missing.
The panel cannot discover separate projects that were never registered.

The builder includes this checkout and discovers linked worktrees and local branch tips from Git.
It reads the program sources on disk and in those tips, including copies an update can restore.
A confirmed absence of a source file does not prevent checking backups. Unreadable records, a
missing panel list, an unfinished update, a concurrent installation, Git errors or an inconclusive
`lsof` check stop cleanup. Only a verified executable for this platform and its matching receipts, all over 14 days
old and unused, can go. A program with no receipt stays. Packing and building a historical digest
never run cleanup.

The builder moves the candidates to `.retiring` inside the store and checks the inventory and open
files again. If something changed it puts them back without replacing newer files. If a build was
interrupted and this folder remains, cleanup stops. Inspect it with all builds stopped. Copy missing
files back under the same names without overwriting existing ones, executables first, then receipts.
Keep conflicting copies aside until you have checked which one is needed.
