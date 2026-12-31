# FEAT-027, phase 1: the reader of maps (`rs/map`)

- R1 → `rs/map/tests/maps.rs`: `rust_with_a_workspace`, `python_and_go`, `several_languages_with_what_is_deduced`, `above_24_the_folders_join_them`, `nothing_outside_the_list_is_asked`; units of `toml`, `compose`, `columns`, `shape`.
- R2 → `a_broken_file_is_named_and_the_rest_is_drawn`, `several_languages_with_what_is_deduced`, `it_says_when_there_is_more_than_it_understands`. R3 (pieces of a path) → `a_path_says_its_piece`.
- R4 → `what_the_project_says_wins`, `a_project_that_declares_nothing_can_say_it`. R9 → `five_thousand_files_in_two_seconds`. R10 → `limits` of `rust-check.js`: 87,861 of 90,000.

**For phase 3**
- `map::graph(&Project { name: &str, files: &[String], commits: &[Commit { at: i64, text: &str, files: Vec<&str> }], read: &dyn Fn(&str) -> Result<Vec<u8>, Unread::{Big, Closed}>, map: Option<&Value>, today: i64 }) -> Graph`. `at` in seconds; `today` in whole UTC days since 1970 (seconds / 86,400): use the same day in the cache key. `map::FILE` is the limit of `read` in bytes, which must follow no link; `map::DAYS` is 21. `last` is the newest commit of those that are given: give older ones too, or a quiet piece has none.
- `map::declares(&[String]) -> impl Iterator<Item = &str>`: the files of the cache key. The code of Go is also read, by `HEAD` and the index.
- `Graph::answer() -> &Value`; `piece(path) -> Option<&str>`; `pieces(paths) -> BTreeSet<&str>` for changed files; `owned(patterns) -> BTreeSet<&str>` for *Owns* (`{a,b}`, `*`, and `folder/`, which also takes the pieces below). They give ids. Keep the `Graph`, not only its answer.

**The answer** is that of `design.md`, and also `column` in each piece (0 to 5; `pieces` is in the order of each column) and an optional `what` in a problem.
- `id` is the folder (`.` is the whole project), or `store:<name>`, `service:<name>`, `group:<name>`. `path` and `last` can be null. `last.at` is in seconds. `days[20]` is today.
- `why` is a word that the page translates: `broken`, `big`, `closed` (not opened), `more` (a compose file uses more than is understood), `value` (`what` says where: `map.kinds.api`), `many` (above a limit, `file` is empty; `what` can be `*.go`).
- A connection can be inside one column when more than six were compressed.

**Deviations, small and on purpose**
- Rust: a library that only `dev-dependencies` use is of the tests, and is no piece. Python: one that another has as a local dependency is a module. JavaScript: `vite`, or a folder called `web`, `frontend`..., is also an interface; one that serves HTTP or has `bin` is an application; a root package takes its page folder.
- Above 24, a folder that only has loose libraries, some of them shared, becomes one shared piece before the last step. Above 120 that no folder joins, the largest 120 are drawn and `many` says it.
- A name or a kind on a folder of several pieces makes them one; on a folder without pieces, it is a new one. What `map` names is not joined with others.
- A second service that builds the same code is a piece of its own; its files are those of the first. `go.work` is not opened: each `go.mod` already says its module.
- `rs/map/` is of no zone in `tests/zones.txt` (not of this phase): a change in it runs every suite.
