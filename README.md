# SMFF — Small Modular Factory Framework

SMFF takes its name from the small modular reactors of nuclear energy: a software factory small enough for any team, built from
standard modules that a team takes or leaves, with nothing hosted. It helps people and AI agents work on the same project. By default, a
feature with a spec does not start until somebody records who approved it, and no feature ends until its checks passed, somebody else
reviewed it (or a person waived that review) and the main line has it.

It works with any agent CLI. One manifest generates what each one reads: opencode, gemini-cli, claude-code, cursor, codex and
antigravity. Specs and session records keep the context of the project. Human review remains necessary.

## Install

Open your coding agent in your project's folder, empty or with code already, and say:

> Read .agents/INSTALL.md of <the folder or the URL of SMFF> and install SMFF in this project.

The agent asks you a few questions about the project, in your language, writes a one-page brief for you to
agree to, and does the rest: [the page it follows](.agents/INSTALL.md) has every step, to a project where `./check.sh` passes. Nothing of
yours is deleted or replaced: a file in the way is moved only after you say yes.

**What you need.** Bash, Git 2.38 or later, and the program of SMFF: all its commands are in it. Each computer has it once for all its
projects. Build it in your copy of SMFF with Rust, or take it from another computer without Rust
([how](docs/framework-overview.md#the-program)):

```sh
./rs/build.sh
```

**Modules.** SMFF is a core plus ten modules: `factory`, `pace`, `insight`, `fleet`, `panel`, `measures`, `orders`, `create`, `program` and
`changes`. The four from panel through create work across projects: from your copy of this repository you open a local page to see how work
is going, confirm actions, send orders to an agent CLI and create projects. The agent chooses the others from your answers, usually the core
and `factory`, and tells you why. See [the modules](docs/framework-overview.md#modules)
and [changing them later](docs/framework-customization.md#choosing-and-changing-modules).

**By hand.** Follow the same page yourself. `export` installs from this checkout; never copy it with `cp -r`, which
takes this repository's own specs and progress log.

**Update.** [Maintenance](docs/maintenance.md#updating-an-installed-project) has the update, how to go back, and
[what you notice](docs/maintenance.md#from-a-version-in-python) when you come from a version in Python.

## The panel

One page on your computer to see all your projects, what the agents do and what waits for you, and to act from there. It is optional:
nothing starts it but you, only your computer can open it, and SMFF works the same without it.

- **macOS:** double-click `panel.command` in your copy of SMFF.
- **Any system:** run `./panel.command` there.

The first time it builds SMFF, which needs [Rust](https://rustup.rs), and it opens your browser. To stop it, press Ctrl-C or close its window. Then add your
projects in Projects. [More](docs/panel.md).

## Documentation

- [Problem, benefits, modules and the program](docs/framework-overview.md)
- [Workflow, installation, structure and commands](docs/framework-workflow.md)
- [Customization and troubleshooting](docs/framework-customization.md)
- [The workflow contract](docs/workflow-contract.md), [the SDD process](docs/sdd.md) and [quality checks](docs/quality-checks.md)
- [Framework map: setup, adapters and the parts of SMFF](docs/framework-map.md)
- [Agent navigation and rules](AGENTS.md), [architecture](DESIGN.md), [an unknown CLI](.agents/BOOTSTRAP.md), [security](SECURITY.md)
- [Contributing, tests and releases](CONTRIBUTING.md), in the source of SMFF only

A module brings its own page: full verification and merges (`docs/factory.md`), light checks first (`docs/check-plan.md`), the
activity log and telemetry (`docs/telemetry.md`), updates and rollback (`docs/maintenance.md`), what each CLI enforces
(`docs/compatibility.md`), the panel (`docs/panel.md`), orders (`docs/orders.md`), new projects (`docs/create.md`) and what waits to enter
the main line (`docs/changes.md`).

There is no stable version yet: [what it still needs](docs/maintenance.md#before-a-stable-version).

## License and authority

See [LICENSE](LICENSE). Maintainer provenance is recorded separately in the
framework source repository.
