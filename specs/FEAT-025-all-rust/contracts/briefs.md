# Briefs — crate `briefs`

Tells an agent where the work is and gives one phase at a time. It changes no feature. Refusals: `briefs.refusals.md`.

## 1. Commands
0 done; 1 with `[FAIL] <name>: <why>` in stderr; 2 bad usage. Without the program: the order that solves it, and 2.

| Command | What it does; what others read |
|---|---|
| `brief` | the state (section 4). `/done` and `/approve` read its line `to finish:` |
| `archive-log progress/<file>.md` | moves a long log to `progress/archive/`; prints `archived to …` |
| `next-phase [--feature-id X] [--workdir W] [--json] [--no-brief] [--no-checks]` | checks what is built, then gives the next phase. **0 also when a check failed** |
| `phase-brief [--feature-id X] [--phase N\|title] [--workdir W]` | the text of one phase; by default the first that is open |
| `review-brief [--feature-id X] [--workdir W] [--lens a,b] [--lenses]` | the text for a reviewer; `--lenses` lists them |
| `review-copy [--to D] [--from W] [--feature-id X]` | a copy to review; prints `<folder> (<n> files)` |
| `spec-check --feature-id X` | questions, answers and gaps of a spec |
| `approvals [--feature-id X]... [--questions]` | what waits for the person; none is 0 |
| `trace [--feature-id X] [--workdir W] [--base C] [--all] [--write] [--force]` | tests of each `R<n>`. 1: one has no test. 2: `--write` refused |

`X` is an id or a name; without it, the only one `in_progress`.

`next-phase` text begins `next: build`, `next: fix` or `next: done`. JSON, read by the Claude workflow `implement-phases.js`: `state, feature, name, agent, phases, workdir, advice[]`; build adds `phase, title, light, open_tasks, brief`; fix adds `phase, title, findings, failed_checks, brief`; done adds `closure[]`.

Callers: commands, roles, `AGENTS.md`, adapters, `docs/`.

## 2. Files
- **Reads** `feature_list.json`; the spec, in `specs/<ID>-<name>/`, `.kiro/specs/<ID>-<name>/` or either base with only `<name>`: the first with `tasks.md`; `progress/`, `steering/`, `.agents/reviews/*.md` (front matter `name`, `use_when`), `agentic.json` (`context_budget`), the proofs, `checks.json` and `verified.json`.
- **A task:** a bullet (`- * +` or `1.`), also quoted by `>`, `[ ]` or `[x]`, perhaps bold, `T1` or `T1.2`, then `:`, `—`, `–` or `-`. A phase is a heading with tasks below. `(light)` in its title is told. Headings `Closure`, `Delivery`, `Cierre`, `Entrega`, and tasks that run `./check.sh`, the transition, the review or the traceability belong to `/done`.
- **Of the closing by its text** is only what is written as the templates do: `Document traceability … R<n>` or `progress/impl_…`, `Hand over to the independent review`, an order to run `./check.sh`, `bootstrap.sh workflow-transition` or `bootstrap.sh review-brief`, and the summary in `progress/progress.md`; also in Spanish. To name those words is work of a phase. (review, 2026-12-30)
- **An open checkbox without `T<n>`** is a gap for `spec-check` and `approvals`. While one that is not of the closing is open, `next-phase` does not say `done`: 1, with its line. (review, 2026-12-30)
- **Cited:** `R3`, `R1–R5` (up to 200). A question is the row `| Q1 | question | proposal |`; an answer, `| A1 |` in the design.
- **A test names its requirement:** a function with `r3_`, or `it/test("R3 …")`, also `.each`, `.only`. None is one with `.skip`, `.todo`, `#[ignore]` or `@skip` without a condition, one in a line that is all a comment, nor anything in a Markdown file. (review, 2026-12-30)
- **Writes** only: the archive `progress/archive/<name>-YYYYMMDD[-n].md` and the short log that points to it; the section `## Traceability R<n> ↔ test` of `progress/impl_<name>.md`, rows ``| R1 | `file::test`<br>… |``, `—` when empty; `.harness/review-copy.json` in a copy, a JSON text with the original folder, which the panel reads; the log digest; events `phase checked`, `review started`, `spec checked`.

## 3. Safety
- **B1** No phase is given while a check of what is built fails, is cut, or gives no answer. A failed check gives `fix` of the last complete phase; one that could not run is exit 1. Only `--no-checks` skips this.
- **B10** `next-phase` refuses, 1 and before any check, a feature that is `pending` or `spec_ready`, and one whose `spec_approval` has a digest that is not that of its text: `[x]` marks are free. Not with `"sdd": false`; an approval without digests is not refused. `brief` says the changed text in a line `approval:`. (review, 2026-12-30)
- **B2** A record that is cut or damaged (`checks.json`, `verified.json`, a proof, the feature list) is named with what to do. It never counts as good or as empty.
- **B3** With several features at work, none is chosen: it asks for `--feature-id`. A blocked one is not built.
- **B4** The archive takes a plain file directly in `progress/`, through no link, and replaces nothing. The text is in the archive before the short log takes its place.
- **B5** A review copy goes outside the project and the worktree, to an empty folder. No links nor special files. It has what Git tracks, new files not ignored, and the spec, log and steering of the main folder.
- **B6** `trace --write` keeps what a person wrote by hand, and refuses to make a table that names less than half; `--force` is the person's yes. The file is written whole. A row `file::test` with the number of its requirement in the name of the test is as `trace` writes it: it stays, but counts only if that test is in its file and runs; when others are found, it goes if it is not. Any other text is of a person: it stays and counts. (review, 2026-12-30)
- **B7** Only tests that this feature added count: since it left the main line, with what is not committed. `--all` counts all.
- **B8** What is cut to fit says so, and where the rest is.
- **B9** A requirement or spec that is not there is said in the brief: the agent stops.

Limits: 2,000 characters of `current.md`, 8 approvals, 3 pending; requirement 900, affected files 3,000, 20 pointers to the log; files over 2 MB are not searched for tests. Budgets: `AGENTS.md` 8,000 bytes, `current.md` 3,000, histories 20,000, a role 3,000.

## 4. What a person can do
See features by state, the active one with its next task and what it lacks to finish, what waits or is blocked, the next, the steering to read, a failed hook, a setup not finished, texts over their budget. Read open questions. Give an agent one phase, or a review by lenses. Get a clean copy. See requirements without a test. Shorten a log.

## 5. What changes
| Change | Why |
|---|---|
| Without the program `brief` prints the order that solves it, exit 2. Today 0 or 1 | D6 |
| A cut `checks.json` or `verified.json` is named. Today it can count as empty | B2 |
| The line `owner · handoff` and the exception for `team_policy` go. With it active: "`team` was retired" | `team` goes |
| The archive is copied first and the log changed after. Today a cut between leaves no log | B4 |
| The traceability is written beside and renamed. | B6 |
| `next-phase` refuses what nobody approved or was changed after it. Today it gives the phase. **0 → 1** (review, 2026-12-30) | B10 |
| A row of `trace` whose test was deleted or is off, and a test in a comment or in Markdown, do not count. Today they do. **0 → 1** (review, 2026-12-30) | B6 |
| A task that only names the traceability, a transition or the review is given to who builds. Today to nobody (review, 2026-12-30) | section 2 |
| An open checkbox without `T<n>` is told. Today it is not seen, and all is `done`. **0 → 1** (review, 2026-12-30) | section 2 |
| Git has a time limit of 60 s | today it can wait for ever |

Slow today: `trace`, `next-phase` (runs the checks), `review-copy`. Sizes that matter: features, tasks, files, commits since the main line.

Decided: `next-phase --no-checks`, `trace --all` and `phase-brief` stay, though no caller was found for the first two.
