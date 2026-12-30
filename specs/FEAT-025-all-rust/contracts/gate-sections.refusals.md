# Gate sections — refusals of their Python and shell

`C/x` = `.agents/lib/checks/x.sh`, `T` = `.githooks/token_limit.py`, `H` = `hooks/run-hooks.sh` (same bytes as `.agents/lib/hook-runner.sh`), `K` = `.agents/skills/sync-skills.sh`. Rules G1 to G9: `gate-sections.md`. "fail": exit 1 at the end. "warn": said, 0.

## `check.sh` and its options

| Where | It refuses | Kept by |
|---|---|---|
| check.sh:9 | its folder cannot be entered, 2 | G4 |
| check.sh:13-16 | no Python 3.10, 2 | goes: R1 |
| check.sh:27-33, 39 | a section is missing, empty or is not valid bash, 2 | goes: they are in the program; G4 keeps the rule |
| C/options:50 | an unknown option, 2 | section 1 |
| C/options:33-37, 54 | `--group` without a name, or with an option after it, 2 | section 1 |
| C/options:58 | `--group` with `--*-only`, 2 | section 1 |
| C/options:69 | `--quiet` cannot keep the output, 2 | G1 |
| C/options:39-49 | not a refusal: two of `--*-only` together: the last of py, ts, go, spec counts | stays: no proof |
| C/options:109-114 | `--*-only`, or a beginning that says nothing: this run is no proof. With `--*-only --quiet` the last line still says `PASS`, after that warning | G5 |
| C/result:8-10 | the run does not count as a proof: says why, warn | G3 |
| C/result:15-28 | the event or the reports failed: silent | G3 |

## Sections

| Where | It refuses | Kept by |
|---|---|---|
| C/modules:5 | a setting asks for a module that is not here, or `modules` is wrong: fail | G1, E7 of entry |
| C/modules:8-10 | a module with part of its files: warn. If the look itself fails, silent | G1: changes |
| C/project:10 | the project checks failed: fail | G1 |
| C/project:13 | `--group`: warn, and nothing else runs | G5 |
| C/adapters:10 | no adapter here: warn (they are not in Git: a new clone has none). Looks only at opencode, gemini, claude, and codex with hooks of SMFF | changes: section 5 |
| C/adapters:18 | drift: fail | G1 |
| C/adapters:22, 56 | no `bootstrap.sh`; no manifest: warn | goes: G4. Infrastructure says the manifest: fail |
| C/adapters:33 | no `target_clis`: nothing is stray, said | stays |
| C/adapters:43-50 | files of a CLI that is not in `target_clis`: warn, with `clean`. Not when `clean` left its place to the team | stays: warn |
| C/adapters:54 | the look crashed and it says PASS | goes: G1 |
| C/workflow:4-8 | `feature_list.json` is not JSON: fail | G1 |
| C/workflow:20-22 | a status that is not `pending`, `spec_ready`, `in_progress`, `done`, `blocked`: fail | G1 |
| C/workflow:27-31 | a feature with `sdd` in `spec_ready`, `in_progress` or `done` without one of its three files: fail, names it. **`blocked` is free.** The old folder `specs/<name>` counts only if the new one is not there | G1 |
| C/workflow:52 | no `feature_list.json`: warn. Only `team_policy` made it a failure, and it goes. A broken link or a folder with that name counts as none today | stays; the last, G1: changes |
| C/workflow:57-64 | `workflow-check` says no: fail, with all its text | states |
| C/workflow:67-72 | an unknown format: fail | E6 of entry; **1 → 2** there |
| C/progress:3-7 | one of its five files of progress is missing: warn | stays |
| C/agents:18-22 | a declared role without `SUBAGENT.md`: warn | stays |
| C/agents:25 | no role at all: warn | stays |
| C/agents:36-46 | a declared role without `SOUL.md`: fail. `agent-template` is free | G1 |
| C/agents:61 | `bootstrap.sh` without its executable bit: orphans, `init --validate` and what is left to write are **not looked at, silent** | goes: G1, changes |
| C/agents:63-71 | canonical roles in no list: warn, with `prune` | stays; if it cannot look, G1 |
| C/agents:82-91 | the manifest is not shaped: fail with each error. `FRESH` and `EMPTY`: only told, 0, also in a project that lost its roles | G1; the last stays |
| C/agents:87 | the validation did not answer (`?`): fail | G1 |
| C/agents:107-110 | a new project with something left to write: fail, with file and line | G1 |
| C/infrastructure:6, 13 | no `DESIGN.md`, or another of its pages: warn | stays |
| C/infrastructure:22, 25 | the manifest is not JSON, or is missing: fail | G1 |
| C/infrastructure:31, 37 | no `bootstrap.sh`, no `BOOTSTRAP.md`: warn | the first goes, by G4: **0 → 2** |
| C/hooks:18, 20 | `hooks/run-hooks.sh` is missing or not executable: fail | G1 |
| C/hooks:26-31 | the script of a hook is missing, empty or not executable: fail | G1. **Adds:** outside the project fails here too, as G7 says when it runs: **0 → 1** |
| C/hooks:32 | an event that is not one of the eleven: warn | stays |
| C/steering:14 | a declared file is missing: fail | G1 |
| C/steering:19-21 | it still has `<!-- TODO` or `<!-- smff:write`: fail | G1 |
| C/steering:22 | a line of a list that is only `{words}`: fail | G1 |
| C/steering:24-33 | no `---` at the start, no `name:` or no `description:`: warn | stays |
| C/steering:44-53 | a file in `steering/` that nobody declares: warn. Free if it is an example with its marks | the exception goes with the examples; in a project of before with `_template_steering_examples` it stays |
| C/steering:73 | no manifest: warn | goes: infrastructure fails |
| C/suites:3-4 | `tests/run-suites.sh` failed: fail, also with `--*-only`. It runs **wherever that file is**, also one of a project's own | stays |
| C/suites:7 | that file is not there: said, 0, **also in the checkout of SMFF** | stays in a project; in SMFF, G1: changes |

A Python error in a section (a manifest with another shape) gives fail by its exit code in workflow, agents, hooks and steering; by G1 in all. Some of these, and the suites, fail without a `[FAIL]` line of their own: with `--quiet`, if another section has one, only that one is printed. **Each section that fails has to write its line.**

## Size limit

| Where | It refuses | Kept by |
|---|---|---|
| T:38, 154 | a revision that is no commit; two with no common commit | G6: 1 |
| T:155, 163 | only added, copied, modified and renamed files: a **change of type** (a link or a submodule that becomes a file, `T`) is not looked at, 0. Tried: 30,000 bytes pass | G1: changes, it is looked at |
| T:42-56 | it counts `.harness/installed.json`, in any folder, unless it is exactly as the installer writes it: 2 spaces, keys in order, newline at the end; each entry only `sha256` (64 hex or null) and `ownership` (`framework`, `seed`), names under 1,000; the rest under 1,000 characters | G6 |
| T:59-100 | it counts `feature_list.json`, only that of the root, whole, unless each feature has `id`, `name`, `status`, no key or id is repeated, and each one, and the rest, has at most 20,000 bytes | G6 |
| T:101-131 | not counted: what "What is not counted" lists | G6 |
| T:142, 147 | `--candidate ""`, alone or with `--base ""`: **it looks at the index, which in CI is empty, and says PASS, 0** (tried) | goes: an empty value is 2. Changes |
| T:142, 144 | `--candidate` alone, both `--base` and `--initial`, `--direct` without `--base`, 2 | section 1 |
| T:168-188 | a file over 20,000 bytes, 1: names it, its size, how to split it, and says not to call it generated | G6 |
| T:194 | Git or the disk failed: "commit blocked", 1, with what Git said | G1, R8 |

## Hook runner

| Where | It refuses | Kept by |
|---|---|---|
| H:25 | an unknown word: left out, silent | stays |
| H:28, 51 | no event; an event that is not a plain name, 1 | G8 |
| H:54 | no manifest: said, 0. A broken link or a folder too (tried) | stays; the last, G1: 1, changes |
| H:60, 62 | the manifest cannot be read; `hooks` is not a list of objects, 1 | G1 |
| H:72 | the digest failed: silent, the hooks go on | R8 |
| H:75 | no hook for this event: said, 0 | stays |
| H:82 | no script declared | G7 |
| H:84 | an absolute path, or with `..` | G7 |
| H:87 | a link that goes outside | G7 |
| H:89, 91 | not there; not executable | G7 |
| H:97-104 | a limit that is not a number over 0: the next one counts. Infinite is no limit today: it goes too | G7 |
| H:111 | over its time: all its group stopped, 124 | G7 |
| H:134-138 | failed with `ignore`: goes on, 0. With `warn`: goes on, 1 at the end | section 1 |
| H:139 | failed with `error`, or with a policy that nobody knows: stops there, with its code; 1 if a signal ended it | section 1 |

## `sync-skills`, all 1

| Where | It refuses | Kept by |
|---|---|---|
| K:24 | the manifest cannot be read | G9 |
| K:34 | no registry in the manifest nor in `SKILLS_REGISTRY_URL` | G9 |
| K:29 | a `url` or `ref` that is not text counts as not there: **a pin written wrong installs the newest**, with a warning, 0 | G9: 1, changes. An empty `ref` is no pin, as today |
| K:36 | the ref is not a commit of 40 digits: a branch or a tag can move | G9 |
| K:53, 59 | the registry does not answer | G9 |
| K:55, 63 | it has not that commit, or gave another | G9 |
| K:68, 69 | no folder `skills/`, or a link, or empty. With only hidden names it passes this, deletes the skills and then fails | G9: looked at before |
| K:70 | a link inside | G9 |
| K:76, 80 | not looked at: `.agents/skills` that is a link (it would write outside) | G9: 1 |
| K:84 | no ref: does it, and warns to pin it | stays |

## What is not counted

- An attribute `linguist-generated`, `generated` or `token-limit-ignore` that is set, `true` or `1`. Git also reads `info/attributes` and the attributes file of the person, which no commit has (tried): stays, as in CI there are none.
- By name: `package-lock.json, npm-shrinkwrap.json, yarn.lock, pnpm-lock.yaml, bun.lock, bun.lockb, Cargo.lock, Gemfile.lock, Pipfile.lock, poetry.lock, uv.lock, composer.lock, packages.lock.json, go.sum, .terraform.lock.hcl, flake.lock`, `*.lock`; `*.min.js, *.min.css, *.js.map, *.css.map, *.pb.go, *_pb2.py, *_pb2.pyi`; `progress/archive/**.md`.
- Submodules; a NUL anywhere; in the first 8,192 bytes, any case, a **line that begins** (after spaces and one of `// # /* * <!-- -- ;`) with `@generated`, `<auto-generated`, `code generated … do not edit`, or `[this file [is|was]] auto-generated | autogenerated | automatically generated | generated by | generated from`. A wider list lets authored files pass.

## The example hook
`hooks/on-spec-created_validate.sh` only warns, 0. It calls `spec_paths.py`, which goes. In a new project it goes with the examples (setup). A project that registered it **calls a file that is not there**: `update-plan` names the hook and what to write: `specs/$FEATURE_ID-$FEATURE_NAME`, and `specs/$FEATURE_NAME` if that is not there. This one hides the error and says 0; one with `on_failure: error` would stop.

## What protects without words
- **Turn and limits** (Rust, `checks`): one run at a time in the computer, memory and CPU, a signal stops all. `check.sh` starts itself inside the turn: `HARNESS_CHECK_SESSION`.
- **`--quiet`:** output goes to a temporary file of the person, deleted at the end, also by a signal. A failure is printed only for its sections.
- **`HARNESS_CHECK_LOG_DIR`** is taken out of the environment: a check that runs `check.sh` inside must not write there.
- **Proof:** begins before the first check with the commit, and ends after the last with the exit code. **Today a run stopped for memory or CPU (125), killed, or that broke never gets to that end, and the pass of before stays;** also when the end cannot be written. G3: the first failure takes it away, and who watches the run does it for 125 and a crash. A signal from the person before any failure leaves it. A part that fails (`--group`, `--*-only`) leaves it, as today.
- **Colours** only in a terminal. A reader of the output that went away does not end the run.
- **Index of the commit:** `git commit <file>` and `-a` give the hook another index in `GIT_INDEX_FILE` (tried). The Git runner of `kernel` takes the `GIT_*` away: here it must not, or it looks at another index and passes.
- **Size limit:** reads from the index or the commit, never from the disk; names by NUL, so any name is safe; attributes by a temporary index in the revision modes.
- **Hooks:** in the order of the manifest, one after another, in their own session, in the folder of who calls. What is not given (`FEATURE_ID`…) passes as the environment has it; `ROOT_DIR` and `HOOK_EVENT` are always written again. Output not kept, passed as it comes. A hook that ends well and leaves something running: today it stays; D2 stops it.
- **`sync-skills`:** `core.hooksPath=/dev/null`; clones in a temporary folder, deleted at the end; keeps `README.md` and itself, also against those of the registry; hidden names of `skills/` are not copied. The address goes after `--`: it is never an option. No lock: two at once mix; one at a time.
- **Order in `check.sh`:** options, then proof and the hour of the start, then the checks, then the end of the proof, the event, the reports. The last two are never waited for as a result.

## Sizes and time (read, not measured)
- The size limit starts two Git processes for each file: a commit of 1,000 files, 2,000 processes. `git cat-file --batch` and one `check-attr` do it with two. **`cat-file --batch` says `missing` and ends with 0** (tried): that is "cannot look". Names with a line break need its `-z` (Git 2.38). It keeps each file whole in memory.
- `check.sh` starts Python some twelve times, besides the project checks. With `--quiet` it starts itself twice.
- The adapters section renders all CLIs again (setup).

## Doubts
1. A CI file that is not in the project, or calls the hook through another script: `update-plan` cannot see it, and says so.
2. Hooks that need a terminal (D4) were not looked for in any project.
3. Who calls the runner: `phase-checks` takes a missing `hooks/run-hooks.sh` as a pass, though a hook is declared (`continuous.py:209`), and the states take an unknown policy as `warn`, not `error` (`workflow_ops.py:52`). They are of other pieces, in Rust already.
