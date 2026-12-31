# FEAT-028, phase 1: the crate `chain`

`chain::chain(&Project, &Feature) -> Chain`; `Chain: base::json::Json`, so `.to_json()` is the whole answer of `/chain`. No clock, process or file. The same `Project` serves every feature.

| `Project` | Phase 3 takes it from (`raw: &Raw`, `named: Named`) |
|---|---|
| `main` | `raw.main.as_deref()` |
| `events: &[Event { event, at, feature, fields }]` | `raw.events`: `feature: named.key(one.feature.as_deref())`, `fields: &one.fields` |
| `commits: &[Commit { id, parents, at, on, merge }]`, `merges: &[Merge { commit, at, tip, branch, names }]`, `branches: &[Branch { name, tip, feature }]` | the fields of the same name of `raw.commits`, `raw.merges`, `raw.branches` |
| `sides`, `checks` | `&raw.sides`; `quality_checks` of `agentic.json` (`Option<&Value>`) |
| `running: &[&str]`, `queued: &[&str]` | `run` of `verifications.open` whose `alive` is not `Some(false)`; commits of `queued` and names of `merging` |

| `Feature` | From |
|---|---|
| `key, id, name, status, sdd` | `raw::Feature` |
| `approved`, `approved_at` | its approval is there and not `stale`; `approval.at` |
| `spec_at`, `tasks: &str`, `marks: &HashMap<String, Option<i64>>` | the oldest commit of `Maps::times`; `text` and `times` of `Spec` in `given.rs` |
| `agents: &[(usize, i64)]` | phase and `span.from` of each agent of the feature, by `phase()` of `given.rs`, only when it is said (`true`) |
| `pieces: &dyn Fn(&str) -> Vec<(String, String)>` | title -> `id, name`: `Spec::owns` + `graph.owned` |

- Shape: that of `design.md`, and: `n` is null in `spec`, `approval`, `main` and a lone `verify`; ids `phase-2`, `review-1`, `fix-1`, `verify` or `verify-2`; `inside: [steps]` only in `phase-all`, `review-all`, `verify-all` (above 60). `seconds: null` is a wait that goes on, from the `to` of `after` (`spec`: a person; else a turn). `do`: spec, approve, start, build, repair, review, correct, verify, merge, finish, unblock.
- R1: `r1_r3_a_feature_whole…`, `r1_the_answer…`, `r1_without_a_log…`, `r1_a_verification…`, `r1_above_sixty…`. R2: `r2_a_phase_never…`, `r2_phases_at_the_same_time…`, `r2_a_phase_that_was_opened_again…`, `r1_r2_phases_by_hand…`. R3: `r3_a_wait…`, `r3_nobody…`. R4: `r4_…` (two). R6: `r6_what_comes_next…`. All in `rs/chain/tests/chains.rs`.
- Beyond `design.md`, because FEAT-027 has almost no `build`: a phase by hand begins, deduced, when its branch `…-p<n>` was cut; rounds written down within a minute give no time to each other, and their corrections end, deduced, with what was joined; a mark made after the review began does not lengthen a phase; an order for a phase already at work is not its beginning.
- The approval is drawn as a step and as a wait for a person; its time counts in `waited`, not in `work`. A branch named for another feature is never of this one, even if it was joined. Without `spec started`, the spec begins at its first commit or first `spec checked`, deduced.
- `phase checked` counts phases by their place in `tasks.md`; the closure is no step. Without any verification in the log, a feature under way has no step `verify`.

## Corrections of the review

- `unknown` beside `work` and `waited`: the three are all the time from the first record to the last (each case of the tests asks for it, in `Story::chain`). What was at the same time counts once, as work first; a step that goes on counts up to the last record. An approval counts in `waited` only where no step was at work.
- A wait begins at the latest end of all the earlier steps; between phases, only if the end of each earlier one is known. One that ends with a recorded approval is for a person.
- The entry in the main line is the last merge of its work, by its commit: neither the merge of a spec nor an event that names the feature is enough. `integrate` gives no feature to `spec/`.
- What the panel keeps depends on the titles and the map too (`Maps::same`, without asking Git), against what the notes of phase 3 say. No `next` for a status that is not known.
