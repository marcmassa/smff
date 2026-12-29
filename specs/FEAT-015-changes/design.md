# Design — Changes as a workspace, in the terminal

> Technical decisions to implement FEAT-015. Names, limits and figures were checked against `main` (`8f3875a`) on 2026-12-27. "Tried" means
> seen with a prototype outside the repository, on macOS with Git 2.98: no agent program, server or real project was used.
> The prototype was in Python. What it tried is of Git, and holds; the tests see it again in Rust.

## Summary

One command, `changes`, says what waits, what it changes, what was said of it and what comes next; it keeps remarks and makes one commit. The
review, the merge and the orders are those of today: it prints their commands.

Tried from files that nobody saved to `main`, with a worktree; with one folder, each step, in two runs. In SMFF's own repository, read only, the list takes 1.7 seconds.

## Affected Files

| File | Action | Reason |
|---------|--------|-------|
| `rs/changes/src/`: `aside.rs` (the empty repository), `tree.rs` (files that nobody saved, filters), `save.rs` (`save`, `settle`) | create | what Git says without running anything, and the commit (R3, R8, R9, R12) |
| `rs/changes/src/`: `lib.rs` (the command), `list.rs`, `state.rs` | create | the command, the list and one change (R1, R2, R5, R10) |
| `rs/changes/src/remarks.rs` | create | the remarks and `--ask` (R6, R7) |
| `rs/changes/src/`: `first.rs` (the closed list), `show.rs`, `next.rs` | create | the closed list, what is printed and the next commands (R4, R11, R13) |
| `rs/smff/src/main.rs`, `rs/Cargo.toml` | modify | one more subcommand and crate |
| `docs/changes.md` | create | from a finished agent to the main line; what travels; a server by hand (R7, R11, R13) |
| `.agents/schemas/modules.json` | modify | the module, with `docs/changes.md` and the command; it needs `program`: with `orders` it respects their lock; without `factory` it prints the merge by hand (R14) |
| `.agents/bootstrap.sh` | modify | the command, which calls `run.sh`, and its document in `export`. FEAT-021 leaves it near 11,900 (R14) |
| `README.md`, `docs/{framework-overview,factory}.md`, `.agents/commands/{fix,done}.md` | modify | one more module; where to look before letting in (R11, R14) |
| `tests/test_change*.py` | create | R1–R14: they ask the command, as a person does. The functions are tested in `rs/changes` |
| `tests/test_{modules,modules_texts,export_texts}.py` | modify | they list modules and documents (R14) |

Several files, because each one has at most 20,000 bytes with its tests.

## Signatures and Structures

```
changes                                              what waits, the newest first
changes <name> [--with=<path>]                       one: state, files, remarks, the next commands
changes <name> --diff [--file=<path>] [--with=<path>]   what it changes, whole
changes <name> --say [--file=<path> --line=<n>] [--by=<who>] < text
changes <name> --solve=<id> [--by=<who>]
changes <name> --ask                                 the open remarks, as a request
changes <name> --save=<tree> [--with=<path>] < message
```

`<name>` can be the end of a branch, when only one fits; for one that begins with `-`, `--change=<name>`. It exits 0; 1 when it fails; 3 when what was shown is
another now, or a hook changed what was saved; and 2, from the launcher, when the program is missing or is not the right one (FEAT-021, R3 and R4); nothing was looked at nor changed. `--with` shows a file with the name of a secret too, and gives the tree that has it; `--save` with the same `--with` compares that
tree, so a secret that changed after the look is not saved. `--diff` ends with the tree or the commit that it has shown and its `--save` or `integrate`.

```rust
pub struct Aside { /* the empty repository, deleted at the end */ }
impl Aside {
    pub fn merged(&self, onto: &str, commit: &str) -> Result<(Tree, Vec<Name>), Unknown>; // files in conflict, or why it is not known
    pub fn text(&self, before: &str, after: &str, path: &Name) -> Found<Vec<u8>>;           // the difference, whole
}
pub fn read(aside: &Aside, folder: &Path, head: &str, asked: &[Name], only: &[Name]) -> Found<Seen>; // tree, like a secret, unread, submodules
pub fn moved(folder: &Path, filtered: &[Name]) -> Found<Vec<Name>>;
pub fn save(folder: &Path, head: &str, tree: &str, message: &str, asked: &[Name], only: &[Name]) -> Result<Saved, Refused>; // Refused::Changed: exit 3
pub fn settle(folder: &Path, before: &str, commit: &str) -> Found<()>;
```

**A remark** is a line of JSON in `progress/changes/<name>-<digest of the name>.jsonl`; lines are only added:

```json
{"id": "81b6e5c6", "at": "…Z", "kind": "remark", "by": "…", "order": null, "commit": "…", "saved": false, "path": "a.txt", "line": 4, "quote": "four", "text": "why?"}
{"id": "0c11ab02", "at": "…Z", "kind": "solved", "of": "81b6e5c6", "by": "…"}
```

**Where the records are.** In the folder that has the main line; when none has it (one folder, `git switch -c`), in the folder of the change. There
`progress/changes/` stays out of the tree that is shown, compared and saved: with a remark written, the tree was the same (tried). It is saved later with
`changes main --save`. A remark makes no review nor check old (`proof_code._is_code`). Its `.gitattributes` has `*.jsonl merge=union`. If Git ignores
`progress/`, `changes` says that remarks stay on this computer and `--ask` is what travels.

## Algorithm / Flow

**Looking (R3, R12).** What is between commits is read in an empty bare repository in a temporary folder, whose `objects/info/alternates` names the
objects of the project. There Git finds no setting, hook, driver, attribute nor replaced object of it. The difference is `diff-tree --text`. While looking,
what `proof_code.received`, `merging` and `waiting` do is not repeated: the first ran a merge driver, and the last a filter of a submodule (tried).

**Files that nobody saved** need their folder. A new index in the temporary folder takes `read-tree`, and then `update-index --stdin` with each name, not
`add -A`: that one took a repository inside the folder as a bare link (tried). The result is a tree, whose identifier is what the person read.
- Every filter that the settings name is turned off by `GIT_CONFIG_COUNT`, `GIT_CONFIG_KEY_<n>` and `GIT_CONFIG_VALUE_<n>`, never by `-c`, where a filter called
  `a=b` is cut and runs (tried). The same goes for `core.fsmonitor` and `core.hooksPath`, in every command that looks (tried).
- **A file with a filter (Git LFS)** is never read. With the filter off, `git status` gave untouched ones as changed (tried). It counts as changed when its size or its times
  (`lstat`, to the nanosecond) are not those of the real index (`ls-files --debug`), or when it is new or prepared. When that cannot be told, it counts as changed. Tried: no false one after
  a commit nor in five new worktrees; one byte changed in the same second, and a time put back, were seen.
- **One rule for what is not looked at,** that file or a repository inside that is no submodule: in the tree it stays as in the last commit, it is named, and the rest is saved. The person commits it by hand.
- Worktrees inside the folder are left out. Submodules are named and not entered.
- The index is always new: a copied one misses a file of the same size changed in the same second (tried). 20,000 files take 2.2 seconds.

**The list (R1, R2).** Branches that neither the main line of here nor that of `origin` contains, and worktrees with any file not saved, by the rules above: `waiting` leaves out new
specs. The worktree of `verify` is never one (`proof_places._worktrees`). `merge-tree` in the empty repository, with `--attr-source=<main line>`, gives the conflicts; if the result is the tree of the main line,
a server squashed it and it is left out. "Not known", with the reason, when a merge driver of the project decides a file, in a clone with part of the history, or with no commit in common.

**What is looked at first (R4).** It helps to read; it is no wall.

| Reason | Files |
|---|---|
| decides what is checked | `check.sh`, `conftest.py`, `.pre-commit-config.yaml`, `.gitattributes`, `.gitignore`, `.agents/`, `.github/`, and what `quality_checks` names |
| can run by itself | `.gitmodules`, `.mcp.json`, `Makefile`, `package.json`, `pyproject.toml`, `build.rs`, `.envrc`, `.npmrc`, `.githooks/`, `hooks/`, `.husky/`, `.vscode/`, `.claude/`, `.codex/` |
| tells the agents what to do | `AGENTS.md`, `CLAUDE.md`, `GEMINI.md` |
| is a record that proves something | `feature_list.json`, `progress/proofs/`, `progress/work/`, `progress/changes/`, `specs/` |
| has the name of a secret | `.env`, `.env.*`, `.envrc`, `.npmrc`, `.netrc`, `.pypirc`, `*.pem`, `*.key`, `*.p12`, `*.pfx`, `*.keystore`, `id_rsa*`, `id_ed25519*`, `id_ecdsa*`, `id_dsa*`, `credentials`, `credentials.json`; not those that end in `.example`, `.sample`, `.template` or `.pub` |

**State (R5).** Checks: `proof_runs.runs` by `proof_code.code` of the commit, the same rule, read by `state.rs` (see below). The feature has the name of the end of the branch. Its review is recorded where
the feature is `in_progress`, because `workflow-review` refuses in another folder: that of the main line or that of the change. The second is
"recorded in this change", which could have written it.

**Asking (R7).** Fixed words, and each open remark with its file, line, commit and old text. They say to look for the text, to correct only that, and
neither to merge nor to mark a remark as solved. It can go to `order` or anywhere.

**Saving (R8, R9, R10).**
1. It refuses inside an order; when the tree is another; with `MERGE_HEAD`, `CHERRY_PICK_HEAD`, `REVERT_HEAD`, a rebase, a bisect or a file without merging;
   without a branch.
2. With `orders`, it takes the same lock of that folder that `order_record.lock` takes: no order begins meanwhile, and one that runs, or left something there, makes it refuse.
3. It makes the tree again in an index of its own, `smff-index` in the Git folder of that worktree, and runs `git commit -F -` with it and the hooks of the project, with
   300 seconds. It is not the Git of `base`, which reads and runs nothing: it is the commit that the person asked for, with the hooks, the signature and the filters of the project. A hook or a signature that fails leaves the real index byte for byte (tried). As in any commit, the filters of the project can run here.
4. After the commit, only the entries of its files change in the real index, by `update-index --index-info`, which takes Git's own lock; every other entry stays as it was. Tried
   with others half prepared, removed, of `add -N` and of `--assume-unchanged`: all the same afterwards.
5. If the tree of the commit is not the one that was shown, a hook changed it: exit 3.

A file of the change that is prepared otherwise than it is now is named before. A file that is not text is saved, and named with its size beside `--save` and `integrate`. If the process is
killed or Git's lock is taken, `smff-index` stays, and the next `changes` says so. If its tree is that of `HEAD` the commit was made, and it gives `git reset` for only the files of that commit
(tried: another half prepared stayed); if not, only the removal of `smff-index`. The temporary folder stays until the system empties it.

In the main line only `progress/proofs/` and `progress/changes/` are saved. For `feature_list.json` and `specs/`, which `workflow-transition` and `/spec` leave there, it gives
`git add` and `git commit` with those names, as `docs/factory.md` asks; for the rest, `git switch -c feat/<name>`.

**Letting in (R11).** `integrate` gets the commit that was shown. A file that is not saved in the folder of the main line and is also in the change stops it, only after
all the checks (tried with a review and with `feature_list.json`): `changes` names each one before. Records saved first with `changes main --save` went in (tried).
Without a review, it gives `workflow-review --decision=approved`, and `--decision=waived --reason=` for the owner, and `integrate` all the same. Under a team policy, which
refuses `--revision`, it says who reviews and gives the command with `--role=` for the folder of the work. A file left out must be ignored or saved first: `workflow-review` wants a folder with nothing left (tried).

**Afterwards (R13)** it says that it is in the main line, asked in the empty repository: by ancestry, since which commit; when a server squashed it, only that it is in (tried). It gives `git worktree remove` and names the ignored files of that folder: Git deletes them without asking, a `.env` too (tried).

## Rules of today that Rust reads

`changes` needs five things that Python owns: which files are code and their digest (`proof_code.code`), the runs of the checks (`proof_runs.runs`), the worktree of `verify`
(`proof_places._worktrees`), the review recorded in the feature, and the lock of the orders (`order_record.lock`). It reads them by itself and writes none, except that it holds the lock. For each one, a test in Python makes the same repository, asks the Python of the checkout and
the Rust, and compares: with records, specs, a project in a folder of a larger repository, a run of an older commit, and an order that holds the lock while each side asks. *Lost:* until the proofs are in Rust, a change
of those rules has to be made in two places; that test fails when only one is changed. *Discarded:* to call Python from Rust, which would add an entrance to the core, that has 2 lines free.

## Error Handling

| Condition | Response |
|-----------|-----------|
| Several main lines, or a name that fits several changes | their names |
| Git without `merge-tree --write-tree` or `--attr-source` | the conflicts are "not known"; the rest is shown |
| Git takes more than 20 seconds | it fails, and says in which command |
| Inside an order | `--save` and `--solve` refuse, as `workflow-approve` does. `--say` works, and notes the order. It is no wall |
| `progress/changes` is a link | refused as `safe_fs` does: `remarks.rs` opens each folder from the one above, without following a link, and writes there |
| A remark that cannot be read | left out; the others are shown |

## Security

A branch can be called `x;id` or `-rf` (tried). Names are resolved to commits, go without a shell and are quoted in each printed command. `by` is what somebody declares, and proves
no more. The hooks run only when saving: to skip them would skip the
guards of a team.

## Decisions taken

| # | Decision | Reason |
|---|---|---|
| D1 | A remark follows no line | it could point to another equal one; an agent finds the text |
| D2 | The remarks go with the main line when a folder has it | removing the worktree loses nothing |
| D3 | A feature without a review enters as today, and it is said | another rule only here would be avoided with `integrate` |
| D4 | A secret is left out; it does not refuse | a `.env` not ignored would stop each change |

## Measured cost

| | Bytes | From |
|---|---|---|
| Limit of today, Python and document | 74,000 | approved |
| Expected today, code and document | 67,400 | the prototype, 41,100, times the 1.64 that `create` grew |
| Of it, the document | 6,000 | supposed |
| The code in Rust, without its tests | 135,000 | 61,400 times 2.2, measured in the reading of the panel (one case) |
| **New limit, code without tests** | **200,000** | 150,000, 170,000 and then 190,000 until 2026-12-28, the last 10,000 only for the corrections of phase 5: phases 1 to 3 took 139,360 with the corrections of two reviews; phases 4 and 5 are 32,000, and their corrections up to 10,000 |
| **New limit, document** | **8,000** | apart, for it does not depend on the language |

The figure is weak: one case, and the factor counts what Python has in its library, part of which `base` gives now. In the other direction, the first real file in Python was already larger than its prototype (17,443 bytes without
the saving; 13,761 with it). So **phase 1 ends by weighing it**: if `rs/changes` has more than 50,000 bytes then, the work stops and the owner is asked. The size in a project goes down: there it is only the document, for the code is in the program.

## The page, another feature (Q1)

A prototype of it was used in a browser: 26,338 bytes, so about 43 KB finished. It will need the answer kept between two questions, and a limit for each project; a form of `changes` for programs; a log for each commit that is let in, and whether `integrate` waits for its turn; in each
confirmation, every file not shown whole; `panel_create._allow` to know the new actions; its rows in `docs/changes.md`, for `docs/panel.md` is full; and the name «Trabajo por entrar», for «Cambios» is taken.

## The server (Q2)

A module `changes-github`, that needs this one and uses the program `gh`: SMFF keeps no key. `gh` takes `pr list --json`, `pr create --body-file=-` and
`pr merge --match-head-commit=<commit>` (read in its help, never run).

## Discarded Alternative

- **`git notes` for the remarks.** Git does not bring them in a clone unless it is told.

## Risks and Edge Cases

- **Whoever does not program does not read code.** The closed list, the checks and the review help; `changes` never says that a change is good.
- **Work inside a submodule** is not seen, nor its new commit: `changes` only names it.
- **A squashed branch that went on** shows its old part too: bring the main line into it.
- A computer without the program prints how to build it instead of the list. One without Rust cannot use `changes` yet (Q1 of FEAT-021).
- Out of scope: solving conflicts, editing files, sparse folders, a project in a folder of a larger repository.
