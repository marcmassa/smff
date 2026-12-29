# Contributing

This repository is SMFF. A change here reaches every
project on its next update, so each one goes through the same gates the
framework asks of its users.

## Set up

Requires Bash, Git, Python 3.10 or later and stable Rust with Cargo, rustfmt and Clippy.
Python uses only the standard library. Fetch Rust dependencies from crates.io before checking offline.

```sh
git config --local core.hooksPath .githooks   # enables the staged-file size hook
./.agents/bootstrap.sh <your-cli>             # generates your CLI's adapter (git-ignored)
cargo fetch --locked --manifest-path=rs/Cargo.toml
./check.sh --quiet                            # must pass before and after your change
```

The hook rejects staged authored text above 20,000 bytes. In `feature_list.json` it counts each feature apart. Split the file by
responsibility; do not exempt it. Details: [.githooks/README.md](.githooks/README.md).

Run `bash tests/test_rust_code.sh` for the workspace alone. It checks a copy, using only cached crates, and builds again only
what changed; `--fresh` builds all.
Keep Rust safe. A command is in one language: its switch to Rust deletes its Python,
and Python that `rs/ported.txt` calls `ported` changes only together with its crate. Put Rust tests in
the crate's `tests/` directory. Each Rust file counts in full toward the file limit.
`tests/rust_check.py` sets source limits per module (excluding tests) and the release executable limit.

Use the standard library first. A dependency needs owner approval, an MIT or Apache-2.0 license
and a reason in `rs/crates.txt` for every added crate, including indirect dependencies.
Only add one for work that would require unsafe code or for tables that need regular updates.
See [how to build and run](docs/framework-overview.md#commands-in-rust).

## Make a change

1. Branch from `main`. At most four features are in progress at a time (`rules.maxConcurrent` in
   `feature_list.json`); one whose review is approved or waived waits for its merge and does not count.
2. For a feature with `"sdd": true`, write the spec and wait for a human to
   approve it before implementing: [docs/sdd.md](docs/sdd.md). A small
   maintenance change is registered in `feature_list.json` with `"sdd": false`.
3. Add a regression test under `tests/`. A new suite gets a small `.sh`
   launcher and is registered in `tests/run-suites.sh`.
4. Change capabilities in `.agents/agentic.json` or the templates, never in a
   generated adapter. Re-render and confirm `./.agents/bootstrap.sh --check`
   reports no drift.
5. If the change alters what an adapter delivers, edit
   `.agents/schemas/capabilities.json` and run
   `./.agents/bootstrap.sh capabilities --write`.
6. Open a pull request. CI runs `./check.sh` and the changed-file size gate on
   Ubuntu and macOS with Python 3.10 and 3.13.

Where things are: [docs/framework-workflow.md](docs/framework-workflow.md).
How to extend the manifest, `check.sh`, or add a CLI:
[docs/framework-customization.md](docs/framework-customization.md).

## What a consumer receives

A release is what `./.agents/bootstrap.sh export <dir>` writes. Test a change
against an exported copy, not only against this repository. Files are owned by
the framework or by the project, as recorded in the installed inventory:
[docs/maintenance.md](docs/maintenance.md).

| Topic | Document |
|---|---|
| Versions, inventory, updating a project, rollback, adopting a legacy install | [docs/maintenance.md](docs/maintenance.md) |
| Roles, human authority, review modes, exceptions | [docs/team-policy.md](docs/team-policy.md) |
| Gates behind `/spec`, `/approve`, `/implement`, `/done` | [docs/workflow-contract.md](docs/workflow-contract.md) |
| Trusted repository review and its deployment | [docs/trusted-review.md](docs/trusted-review.md) |
| What each CLI adapter enforces | [docs/compatibility.md](docs/compatibility.md) |
| Quality gateway and context budget | [docs/quality-checks.md](docs/quality-checks.md) |

## Releases

The maintainer of this repository owns releases. Nobody else, human or agent,
tags, packages, or publishes.

1. Set `framework_version` in `.agents/schemas/versions.json`. A change to the
   manifest, work-record, or inventory format adds a format version and keeps
   the previous one in `supported` until a migration exists.
2. Run `./check.sh` and confirm that it passes for the candidate on Ubuntu and macOS, each with Python 3.10 and 3.13,
   in hosted CI or on the maintainer's machines. Record the four results in `releases/<version>/ci.json` and run `./.agents/bootstrap.sh release-readiness <version>`:
   it lists the evidence still missing ([docs/pilots/README.md](docs/pilots/README.md)).
3. Exercise an update from the previous release with
   `./.agents/bootstrap.sh update-plan <project>` on an exported copy of that release.
4. Tag and publish. Publication is a separate step that requires the
   maintainer's explicit authorization each time.

Security reports: [SECURITY.md](SECURITY.md).
