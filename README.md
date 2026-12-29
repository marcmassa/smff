# SMFF — Small Modular Factory Framework

SMFF (formerly Harness SDD) takes its name from the small modular reactors of nuclear energy: a
software factory small enough to couple to any team, built from standard modules a team takes
or leaves (staged checks, package selectors, throwaway service stacks, full verification on the
machine, a local merge queue), with nothing hosted. By default, a feature with a spec does not start
until somebody records who approved it, and no feature ends until its checks passed, somebody else reviewed it (or a person waived
that review) and the main line has it.

A local-first, CLI-agnostic framework for human/AI collaboration. A canonical
manifest generates native adapters; specifications and session records provide
persistent project context. Human review remains necessary. Supported adapter
entry points: opencode, gemini-cli, claude-code, cursor, codex, and antigravity.

## Install

Open your coding agent in your project's folder, empty or with code already, and say:

> Read .agents/INSTALL.md of <the folder or the URL of SMFF> and install SMFF in this project.

The agent asks you a few questions about the project, in your language, writes a one-page brief for you to
agree to, and does the rest: [the page it follows](.agents/INSTALL.md) has every step, from an empty folder or a
repository with code to a project where `./check.sh` passes. You need Python 3.10 or later, Bash and Git. Nothing of yours is
deleted or replaced: a file in the way is moved only after you say yes.

**Modules.** SMFF is a core plus eleven modules: `team`, `factory`, `pace`, `insight`, `fleet`, `panel`, `measures`, `orders`,
`create`, `program` and `changes`. The four from panel through create work across projects. From your copy of this repository you can
open a local page to see how work is going, confirm actions, send orders to an agent CLI and create projects. The agent chooses the others
from your answers, usually the core and `factory`, and tells you why. See [modules and how to choose them](docs/framework-overview.md#modules)
and [changing them later](docs/framework-customization.md#choosing-and-changing-modules).

The hook that notes the sessions of your agents is written in Rust: [build it once in your SMFF checkout, or take it from
another computer](docs/framework-overview.md#commands-in-rust). Projects of the same version share it.
Without it the sessions are not noted, and all else works. Going back to a version from before returns the hook in Python, which needs no program.

**By hand.** Follow the same page yourself. `export` installs from this checkout; never copy it with `cp -r`, which
takes this repository's own specs and progress log. In the project, `./.agents/bootstrap.sh detect --clis` shows which
CLIs it already uses; the choice is kept in `target_clis` in `.agents/agentic.json`, and
`./.agents/bootstrap.sh clean` removes the generated files of a CLI the project no longer uses. For a layout the page cannot
express, see [Template Installation Lifecycle](docs/framework-workflow.md#template-installation-lifecycle).

---

## Contributor checks

Checking SMFF itself requires Python 3.10 or later, Bash, Git and stable Rust with Cargo, rustfmt and Clippy.
Fetch the locked crates once and again when the lockfile changes. The CI target matrix is Ubuntu/macOS with Python
3.10 and 3.13. Local tests alone do not establish remote matrix compatibility.

```sh
git config --local core.hooksPath .githooks
cargo fetch --locked --manifest-path=rs/Cargo.toml
./check.sh
```

The [pre-commit hook](.githooks/README.md) checks staged authored text against
20,000 bytes (5,000 tokens using bytes/4), with explicit generated-file exclusions.
It counts each feature in `feature_list.json` separately.
The [quality gateway](docs/quality-checks.md) distinguishes required failures
from optional checks and does not require pytest merely because tests/ exists.

## Documentation

- [Problem, benefits, and current guarantees](docs/framework-overview.md)
- [Workflow, scaffold lifecycle, structure, and commands](docs/framework-workflow.md)
- [Customization and troubleshooting](docs/framework-customization.md)
- [The workflow contract](docs/workflow-contract.md)
- If the project declares `check_plan`: light checks first, several at once (`docs/check-plan.md`)
- If the project declares `team_policy`: the human/AI team policy (`docs/team-policy.md`) and trusted
  repository review (`docs/trusted-review.md`)
- If `.agents/lib/update.py` exists: versions, updates and rollback (`docs/maintenance.md`) and what each
  CLI adapter enforces (`docs/compatibility.md`)
- If `.agents/lib/panel.py` exists: the page that shows all your projects, and how to use it (`docs/panel.md`)
- If `.agents/lib/orders.py` exists: an agent CLI that works without a screen (`docs/orders.md`)
- If `.agents/lib/create.py` exists: a new project from a name and a few words (`docs/create.md`)
- If `docs/changes.md` exists: from work that waits to the main line, step by step (`docs/changes.md`)
- If `.agents/lib/reports.py` exists: the local activity log, which any program can write, and opt-in telemetry
  (`docs/telemetry.md`)
- Contributing and releases: `CONTRIBUTING.md`, in the framework source only
- [SDD process](docs/sdd.md)
- [Global architecture](DESIGN.md)
- [Agent navigation and mandatory gates](AGENTS.md)
- [Framework map: setup, adapters and the manifest](docs/framework-map.md)
- [Unknown CLI bootstrap](.agents/BOOTSTRAP.md)
- [Security policy](SECURITY.md)

FEAT-010 is in progress. SMFF ships approval and evidence checks, team ownership and handoffs,
versioned updates with rollback, and the adapter capability matrix. The stable release still needs a reviewed small-team pilot.
Packaging as a plugin of a CLI is retired: [the install guide](.agents/INSTALL.md) works with any CLI.

## Support

[Support my work on SMFF through GitHub Sponsors](https://github.com/sponsors/marcmassa).

## License and authority

See [LICENSE](LICENSE). Maintainer provenance is recorded separately in the
framework source repository.
