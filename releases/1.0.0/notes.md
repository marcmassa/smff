# SMFF 1.0.0

> Draft of 2026-12-31. Not published. To do: add FEAT-030 and FEAT-032, look again at each limit, take out this block.

SMFF is a small software factory for people and AI agents that work on the same project, built from modules that you take or leave, with
nothing hosted. By default a feature with a spec does not start until somebody records who approved it, and no feature ends until its checks
passed, somebody who did not build it reviewed it (or a person waived that review) and the main line has it.

## What it does

- **One way of working:** spec, approval, building by phases, review, merge. The records are files of your repository.
- **Six agent CLIs from one manifest:** OpenCode, Gemini CLI, Claude Code, Cursor, Codex and Antigravity.
- **Checks:** those of your project, light ones while you edit and all of them at delivery. With `factory`, a full verification of each
  merge before it enters the main line.
- **The panel:** an optional page on your computer, with all your projects, what the agents do and what waits for you. From it you can
  approve, update, send orders to Claude Code or Codex, and talk with them.
- **Safe updates:** a plan before any change, your files left alone, and a way back.

## Begin

Open your agent in the folder of your project and say:

> Read .agents/INSTALL.md of <the folder or the URL of SMFF> and install SMFF in this project.

It asks about your project, writes a page for you to agree to, and does the rest.

## What it needs

- Bash and Git 2.38 or later.
- The program of SMFF, once for each computer: build it with Rust (`./rs/build.sh`), or take it from another computer without Rust.
- For the panel, a browser from mid-2024 on. For orders and talks, Claude Code or Codex with your account: they spend its quota.

Your projects need neither Rust, Python nor bun.

## Known limits

**What nobody tried**

- A team: several people, with one agent CLI or with several.
- One project on two computers or more.
- Windows.
- A Mac with an Intel processor. The program was run on a Mac with Apple silicon, and on Linux of both kinds (ARM and x86-64).

**What it does not prove**

- Who somebody is. Names in approvals and reviews are declared. If you need proof, use a rule of your Git server that asks for an approved
  pull request.
- That a test or a review is good. It proves that they are recorded, and of which code.
- Whoever can edit the files can write a false record. Git shows it; nothing prevents it.

**Agent CLIs**

- What each one is given differs, and most of the rules are instructions that an agent could ignore:
  [the table](../../docs/compatibility.md). The tests look at the files that SMFF writes, not at whether a CLI obeys them.
- With Codex and Antigravity there are no slash commands: ask the agent to follow the file of `.agents/commands/`.
- An order or a talk that writes runs in your account, and the hooks of the project run as you. Use them only where you trust the files.

**The pilot:** one person with agents, in one application. Its figures are in `docs/pilots/`.

## Update from 0.9.0

From your copy of SMFF, on this version:

```sh
./rs/build.sh
./.agents/bootstrap.sh update-plan ../my-project --render
./.agents/bootstrap.sh update-apply ../my-project --plan <digest> --render
```

Or in the panel: Projects, **Update…**. Nothing is committed.

- Files that you changed stay, and are named as conflicts for you to decide.
- If your 0.9.0 was in Python, some commands went, and the plan tells you what you will notice.
- **A project with an active `team_policy` does not update.** It can stay on its version, or
  [leave the policy first](../../docs/maintenance.md#from-a-version-in-python).

## Go back

Stop your orders first. Then, in the folder where you updated:

```sh
./.agents/bootstrap.sh update-restore ../my-project
```

It brings back the files of before, and stops if you edited one since. Features, approvals and merges stay as they are. A version in Python
needs `python3` again. [More](../../docs/maintenance.md#going-back).
