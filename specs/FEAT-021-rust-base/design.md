# Design — The base for Rust

> Technical decisions to implement FEAT-021, checked against `main` (`c13833b`) on 2026-12-27. **(M)** was measured or tried outside of the repository,
> with a prototype of the whole way: Apple M2 Pro, macOS 27.3, Rust 1.100. **(S)** is supposed. Numbers in brackets, as [8], are the findings of the first review by Codex, and [2.8], of the second.

## Summary

The source stays in `rs/` of the checkout. There, the person runs `./rs/build.sh`, which makes one executable and keeps it in a store of theirs. A module, `program`, gives a project
a launcher and the source digest that it asks for. The first command that uses it is `changes` (FEAT-015); here the way is proved with `program --version`.

## Affected Files

| File | Action | Reason |
|---------|--------|-------|
| `rs/{Cargo.toml,Cargo.lock,crates.txt,inputs,.gitignore,build.sh}`, `rs/smff/`, `rs/base/` | create | the source, and what builds it (R1, R7, R10) |
| `.agents/program/run.sh`, `.gitignore` | create, modify | the launcher (R2, R3, R4). In the checkout Git ignores `source`; `export` takes that line out, as it does with `specs/` |
| `.agents/schemas/modules.json` | modify | the module `program`, with the folder `.agents/program/` and that command (R6) |
| `.agents/bootstrap.sh`, `.agents/lib/bootstrap-common.sh`, `.agents/lib/help.txt` | modify, create | the command; `export` writes `.agents/program/source`; the help goes out (R6) |
| `tests/test_rust.sh`, `tests/test_program.{sh,py}`, `tests/run-suites.sh` | create, modify | R1 to R10 |
| `tests/{test_init_apply,test_install_texts,test_modules,test_modules_texts,test_panel_texts}.py` | modify | they read the help in `bootstrap.sh`, or stop at nine modules, or want a condition for each: the same questions [18, 2.7] |
| `README.md`, `DESIGN.md`, `CONTRIBUTING.md`, `docs/{framework-overview,maintenance}.md`, `.agents/commands/init.md`, `.agents/INSTALL.md` | modify | one more module, the store, the rules. `INSTALL.md` has 2 bytes free of its 17,500: one row more, and other sentences shorter |

## Signatures and Structures

```
./rs/build.sh                in the checkout: this source, as it is in the folder
./rs/build.sh <digest>       in the checkout: the commit of its history that has that source
bootstrap.sh program --version    anywhere: smff <source digest>
```

```
.agents/program/run.sh       in the project        the launcher; with --digest it only reads a source
.agents/program/source       in the project        the source digest; a second line if it had no commit
<store>/<digest>             0500                  a program, named by its own digest
<store>/<source digest>.<target>   0600            the receipt: source, target and digest of the program
```

The store is `$SMFF_PROGRAMS` (a whole path), or `smff/programs` in `$XDG_DATA_HOME` or `~/.local/share`; not the cache, which people empty.

## Trust

**A project already runs what it has inside:** the Python and the shell of SMFF, this launcher too. Who can change them can do anything, as today. What this promises is
smaller: **a project does not make the computer take for good a program that the person did not build** [1]. So:

- **To build is an act of the person** in a folder that they choose, as today they run its Python. `build.sh` is not a command of `bootstrap.sh`, and no command looks for it: neither the
  launcher nor `export` runs anything of `rs/`. A planted one was not run, with `source` or without it, nor in an export from an installation, which passes on its own `source` (M) [2.1].
- `source` is a request, of 64 hexadecimal digits. Without a receipt for it, nothing runs. It can only choose among what the person built.
- `build.sh <digest>` looks only in the history of that checkout and compares before it compiles.
- **The store** is a folder of the person, 0700, no link, outside the project, below folders where nobody else can write. The receipt has to say the same source and target, and the program its
  digest. All is looked at before each run; two receipts exchanged, an open folder, a link and a store inside the project were refused (M) [2, 2.3].
- **The launcher** and `source` have to be those of the inventory, and `bootstrap.sh`, which every update brings, compares them. A file that was already there stays as a conflict, and was not run (M) [2.2].

**Not covered:** another program with the permissions of the person, which can write in the store, or change the file between the check and the run [2]. To close that moment, each run would need its
own copy, and macOS takes 31 to 270 ms to look at each new file (M).

## Algorithm / Flow

**The source digest [8].** The SHA-256 of a list, sorted, with the path and the digest of each file of `rs/` without `target` and of what `rs/inputs` names outside it. A link, or a name with
other characters than letters, digits and `._/-`, is refused.

**Building.**
1. It copies the source to a private temporary folder and works out the digest of the copy, which is what is compiled: an edit meanwhile changes nothing.
2. It runs `cargo build --release --offline --locked` there with an empty environment, but for `PATH` (the folder of `cargo` and those of the system), where Rust is, and a home and a `CARGO_HOME` of its own, which only has a
   link to the crates already downloaded. Cargo also reads the settings of each folder above: if there is one, it refuses and says to change `TMPDIR`. A wrapper of the compiler planted in the variables, the home and the
   checkout ran without this and not with it (M) [17, 2.4].
3. The paths are changed by `--remap-path-prefix`: the same bytes from two folders, with none of the person (M). Another Rust or linker gives others: that is why the receipt exists.
4. It writes the program beside, 0500, and publishes it with `ln`, which never writes over one: macOS killed one of four written over (M). It runs it once, and
   at the end it writes the receipt, by a rename. Two builds at once ended well (M). One in the store with another digest than its name is not touched: it says to delete it.

**Running.** `bootstrap.sh program …` and, later, `changes …` call `run.sh`: receipt, digest, run. The digest is worked out by `sha256sum`, `openssl` or `shasum`; with none, it refuses. An answer took 123 ms before the
looks of the second review, and 235 with them on a very busy computer (M).

**`export`** writes `source` after the modules are chosen and only if `program` is there. From an installation, it copies the one it has. An archive without Git serves too (M) [7]. It builds nothing [10]. If `rs/` has changes
without a commit, the second line says so, and the message of the launcher too: another clone cannot build it (M) [2.5]. In the checkout, `source` is that of the last `build.sh`: after an edit, or a `git pull`, it is built again.

**Projects without a list of modules** receive these two files too, of less than 4 KB, before any command uses them [2.6]. To leave them out would take some 15 lines in
`fleet` (S), none in the core, and only until `changes` comes: those projects will receive it, and it needs `program`. So it is said and not done.

**Going back** to another commit of a project asks for its version of then, still in the store or built with `build.sh <digest>` (M) [9].

## The workspace

`smff` has the subcommands and nothing else; `base`, what is common. Later, one crate for each module, `changes` first, which use `base` and not each other.

**`base`, once and from one place [13, 2.10].** Codex owns that code in `feat/panel-rust-3` until gaps 04 and 07 of its `GAP.md` are closed, and gives one commit, named in `rs/base/src/lib.rs`.
- **Phase 5 takes it as it is:** `git`, `json`, `text`, `chars`, `digest`, `sync`, `files` and, of `trouble`, only the error, for the rest is of the panel. From then on `base` is the owner: `panel-rs` uses it, and deletes its copies when
  its comparison with Python passes.
- **Phase 6 gives the guarantee, which is of this feature:** gap 04 only tells what of Git would run a program. Reading runs nothing: settings go by `GIT_CONFIG_COUNT`, because `-c` cuts a filter called `a=b`; if the settings of a repository cannot be
  read, it refuses. The order to stop Git becomes a value of who calls, not of the process.

**Rules**, each with a test that sees it fail:
- **Crates.** The standard library first. Another enters only for what it cannot do without `unsafe`, or for tables that age; MIT or Apache-2.0; with its reason in `rs/crates.txt`, which agrees with `Cargo.lock`, and the yes of
  the owner. Phases 1 to 4 have none; phase 5 brings `rustix`, with 8 more behind. For Python, "standard library only" stays.
- **`unsafe`** is forbidden in the workspace.
- **Size.** 20,000 bytes for each `.rs` with its tests, as any file. A module says its limit in bytes of Rust without tests; `base`, 80,000 (some 60,000 today). The program, 4 MB.
- **One language.** A module that needs `program` has no Python; its tests can (R9).

## Checks

`test_rust.sh`: format, `clippy -D warnings`, tests and the rules, `--offline --locked`, from a copy and in an environment as above, with `--target-dir rs/target`, which wins over the one that `verify` sets [17]. For the whole panel in Rust they took 13.4 seconds (M). `isolated.sh` hides the home, so the suite passes on where Rust and its crates are. In `ci.yml`, the images bring Rust (S); a step before the checks downloads the crates of `Cargo.lock`.

**Room.** The help of `bootstrap.sh` goes to `.agents/lib/help.txt`: from 19,982 bytes to 12,734, with the new command and its looks (M). The core stays in 5,898 lines of Python.

## Later: the conditions of the first switch

Nothing of today passes to Rust here. The order, by time saved (M): `on-agent` (77 to 80 ms; a prototype, 11), `on-edit` (103, at each edit and shell command), `on-run-end` (64, at the end of a turn), the panel (22.2 s with 40
projects; 3.0), and the gates, the renderers and `update` at the end. The feature that switches the first one has to show:

| Condition | Codex |
|---|---|
| A computer without Rust gets the program: `--take=<file>`, with a digest from a checkout of the person or typed by them, never only from the project; run before on each target offered; Apple's signature decided | 1, 7, 21, Q4 |
| A wrong program never runs, in silence either; a hook always exits 0 without a word, also when its child fails | 3 |
| A gate looks at the program before it uses a result that was kept: `check_run`, `build_loop`, `integrate`, `check.sh --group` | 4 |
| The launcher, the catalogue, the digest and the Python that goes change together, also with a conflict or a cut | 5, 12 |
| The way back, in the computer of a colleague too, and without Rust | 9 |
| Notices of `update` go in its JSON; the need is looked at before writing, not in `export` | 6 |
| The panel says that a project records only when it can; it gets its checkout by an explicit path; `rs/inputs` names each page inside the program; its helper in Python stays until all the actions are the same | 11, 14, 2.10 |
| The hooks of the project and the two forms of answer of `on-edit` stay | 16 |
| The lines of Python (22,705 today) go down by those deleted; 40 runs in pairs, each with its line in the log, at half the time or less | 19, 20 |

## Error Handling

Without `cargo`, or with a crate that is not here, `build.sh` says which. For a crate it gives `cargo fetch --locked --manifest-path=` with the one of that version, which it leaves in a folder for that.

## Discarded Alternatives

- **The program or its source in each project.** Megabytes in Git, or Rust everywhere.
- **A commit in `source`.** Every project would seem out of date after each merge of SMFF.

## Risks and Edge Cases

- Compiling runs code of the crates of `Cargo.lock`.
- Linux and WSL were not tried.
