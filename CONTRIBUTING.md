# Contributing

This repository is SMFF. A change here reaches every project on its next update, so each one goes through the same gates that SMFF asks
of its users.

## Set up

You need Bash, Git 2.38 or later, stable Rust with Cargo, rustfmt and Clippy, and bun for the tests. A project that uses SMFF needs
neither Rust nor bun.

```sh
git config --local core.hooksPath .githooks   # refuses a staged file that is too large
cargo fetch --locked --manifest-path=rs/Cargo.toml   # once, and when the lockfile changes; the rest works offline
./rs/build.sh                                 # the program of this source
./.agents/bootstrap.sh <your-cli>             # what your CLI reads (Git ignores it)
./check.sh --quiet                            # must pass before and after your change
```

A file that somebody writes has at most 20,000 bytes; in `feature_list.json` each feature is counted apart. Split it by responsibility, and do
not exempt it ([details](.githooks/README.md)). After a change in `rs/`, run `./rs/build.sh` again.

## The tests

A test that calls commands is in `tests/bun/` and runs with bun. One of the inside of the Rust is in `tests/` of its crate and runs with
Cargo. There is no other language.

| To run | Command |
|---|---|
| One suite | `bash tests/<suite>.sh` |
| The Rust alone: format, Clippy, sizes, crates and unit tests | `bash tests/test_rust_code.sh`; `--fresh` builds all |
| What a change needs, by zones | `SMFF_ZONES=<commit> bash tests/run-suites.sh` |
| Everything | `./check.sh --full` |

- **Zones.** `tests/zones.txt` says which suites each path needs. `integrate` runs those of what the merge touches, and the common ones. A
  file of no zone runs every suite. A result by zones never counts as a whole one: before you publish, run `./.agents/bootstrap.sh verify`.
- **15 minutes** is the most that `./check.sh --full` may take, in four lanes, on the maintainer's computer and with no kept pass.
- **Which tests.** Only about loss of data, permissions, approvals, orders, update or undo, the normal path of a feature, or a fault that
  happened. See each one fail with its rule broken.
- A new suite has a small `.sh` in `tests/`, its name in `tests/run-suites.sh` and its line in `tests/zones.txt`.

## The Rust

[The crates](docs/framework-map.md#the-parts-of-smff) and what each one is for. Keep Rust safe. `tests/bun/rust-check.js` has the limit of
size of each crate and of the program.

Use the standard library first. A dependency needs the owner's approval, an MIT or Apache-2.0 license and a reason in `rs/crates.txt`, also
for the crates that it brings. Add one only for work that would need unsafe code, or for tables that need regular updates.

## Make a change

1. Branch from `main`. At most four features are in progress at a time (`rules.maxConcurrent` in `feature_list.json`); one whose review is
   approved or waived waits for its merge and does not count.
2. For a feature with `"sdd": true`, write the spec and wait for a human to approve it: [docs/sdd.md](docs/sdd.md). A small maintenance
   change is registered in `feature_list.json` with `"sdd": false`.
3. Add its test.
4. Change what a CLI gets in `.agents/agentic.json` or in `.agents/adapters/`, never in a generated file. Render, and see that
   `./.agents/bootstrap.sh --check` reports no drift. If what a CLI gets is another thing now, correct
   [docs/compatibility.md](docs/compatibility.md) by hand.
5. Test it in an exported copy too: a project receives what `./.agents/bootstrap.sh export <dir>` writes.
6. Open a pull request.

How to add a CLI or change the manifest: [customization](docs/framework-customization.md).

## Releases

The maintainer owns releases. Nobody else, human or agent, tags, packages or publishes, and each publication needs their explicit yes.

1. Set `framework_version` in `.agents/schemas/versions.json`. A change to a format adds a format version, and keeps the one of before in
   `supported` until there is a migration.
2. Run `./.agents/bootstrap.sh verify` on the commit. `verify --status` must exit 0: 3 means that it passed by zones only.
3. Update an exported copy of the release of before, and undo it.
4. For a stable version, go through [the list](docs/maintenance.md#before-a-stable-version).
5. Tag and publish.

Security reports: [SECURITY.md](SECURITY.md).
