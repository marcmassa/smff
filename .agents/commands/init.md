# /init

Install SMFF in this project, or finish installing it. Read `.agents/INSTALL.md` whole and follow it: it has the
questions for the person, the brief they agree to, each command, what it prints when it worked and what to do
when it did not. SMFF is already in this folder, so the export is done. Start at the step that
`./.agents/bootstrap.sh brief` shows (`INSTALL.md`, "Already installed"):

- `init: FRESH` and `PROJECT.md` still holds lines that start with `<!-- smff:write`: ask the questions (step 2),
  then write the brief (step 4).
- `init: FRESH` and `PROJECT.md` written and agreed, or no `PROJECT.md` (installed before briefs): step 8.
- `init: ADAPTING`: step 9. `init: PARTIAL`: the manual path below.

`init: ADAPTING` after `init --apply` is a success with places left to write, not a failure. `init: COMPLETE` is
not printed later: `/init` is done only when `./.agents/bootstrap.sh init --pending` prints
`init: nothing left to write` and `./check.sh --quiet` passes. Never report success otherwise, and do not rely on
`init --validate`, which can say COMPLETE with places left. Then the person restarts the CLI, so that it loads
what the render wrote.

## Choices for `init --apply`

- `--clis`: only CLIs the human confirmed; the list is written to `target_clis`.
  `./.agents/bootstrap.sh detect --clis` shows the raw detection, and `init --plan` proposes a command. A CLI
  without an adapter: `.agents/BOOTSTRAP.md`.
- `--implementer <language>=<glob>[,<glob>]`: one per language, never per file or feature. It becomes
  `<language>-implementer` with edit access to those globs. Omit it for a single generic `implementer`.
- The default is two kinds of role: `architect-qa` (routes, writes the spec, runs the closing review, never
  codes) and the implementers.
- `--add <scaffold>`: an optional role only if the project has that work: `frontend-specialist` (front-end
  developer and designer), `cloud-architect`, `data-engineer`, or `harness` / `spec-author` / `reviewer` to split
  those duties out of `architect-qa`. Prefer fewer roles; adding one later is easy.
- `--dry-run` previews the plan without writing. `init --apply` runs only on a fresh manifest and changes nothing
  if the plan is invalid; in a project with `PROJECT.md` it also needs the brief agreed first.
- A "placeholders to replace" line names role files made from the template: fill them (role card: mission, tasks,
  rules; `SOUL.md`: Identity, Decision Principles, Boundaries, Tone & Style), then run
  `./.agents/bootstrap.sh --all --yes`.

## Modules

The module choice belongs to `export`, before this command (`export <dest> --modules a,b`, or `none`). If it
was not made, say so: with no `modules` list the project has all of them. One line each:

- `team`: records with owner, evidence and handoffs, for teams that must prove who approved.
- `factory`: full verification of each commit, merges that must pass it, and a command for defects.
- `pace`: a plan for the project checks, off until the project turns it on: light ones first, then heavy ones. Also for a
  Cargo workspace: its checks run for only the packages a change reaches.
- `insight`: a log of what happens, kept on this computer, which a panel can show; opt-in telemetry and digests of the progress logs.
  To note the sessions of the agents it needs a program on each computer: "Commands in Rust" in `docs/framework-overview.md`.
- `fleet`: updates, removal and releases of installed projects.
- For whoever says yes to the work of agents, `changes` lists what waits outside the main line. It needs that program too.
- `program`: nothing to choose, as what it had is in every project; the name stays for the lists that have it.

Four more are opened from the copy of SMFF, for every project of the computer (`docs/panel.md` there), and enter a project only if
the person asks: `panel`, a local page with all the projects, `measures`, its view of how the work goes, `orders`, which sends work
to an agent CLI without opening it, and `create`, which makes new projects.

The answers of the person decide them (`.agents/INSTALL.md`, "How the answers decide"): the core plus `factory`,
unless they call for more. Changing the choice later: `docs/framework-customization.md`.

## Optional tailoring

The generated roles work as they are. If the human wants them specific to the
project, edit a `description` in `.agents/agentic.json` (160 characters at
most), a role card, or a `SOUL.md`, then run `./.agents/bootstrap.sh --all --yes`.
Do this only when asked: it is the expensive part of setup.

## Manual path

For a layout `init --apply` cannot express, edit `subagents[]` by hand. Each
entry needs `name`, `mode` (`primary` for the orchestrator, else `subagent`),
`description`, `role_file` (`.agents/subagents/<name>/SUBAGENT.md`), and
`permission` (always with `"specs/**": "deny"` unless the role writes specs;
when unsure use `"ask"`). Never copy the scaffold-only fields `_lifecycle`,
`_intent`, `category`. Then run
`./.agents/bootstrap.sh remove-examples --yes` and
`./.agents/bootstrap.sh init --validate` until it exits 0, then finish as
above: `init --pending` with nothing left and `./check.sh --quiet`.

Later additions use `add-agent`, `add-steering`, `add-hook`; see
`docs/framework-workflow.md` ("Template Installation Lifecycle").
