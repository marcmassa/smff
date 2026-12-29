# smff-panel

The Rust panel requires a manual build and launch. The bootstrap command and exported projects use Python.

The Rust panel serves the SMFF page, its read endpoints, POST /look and up to 22 actions through POST /act. Orders and project creation each require their installed module. See [GAP.md](GAP.md) for the differences.

Confirming an action may run a project’s own bootstrap with your account’s privileges, PATH and Git settings. Command and output may contain secrets. Protect the panel URL. Interrupt once to end orders and wait for a queued command in progress. A second interrupt leaves that supervisor running. Verify again reports startup after three seconds. The check can continue after closing the panel.

Use trusted test projects. Rust skips change detection during creation. Before status, archive and diff it reads the effective
settings, including worktree and included files. Each matching order note can veto a change. The server disables all discovered
filters through Git's environment even if the note is absent. A newly named driver introduced between inspection and spawn can
still escape this check.

    cargo build --offline --locked --release
    target/release/smff-panel [--root FOLDER] [--port N] [--add FOLDER ...] [--remove FOLDER ...] [--find FOLDER | --look FOLDER] [--json]

Use `--look FOLDER` to inspect one folder and `--find FOLDER` to search for projects. Add `--json` for the page’s
records. A JSON search streams progress, candidates and a final snapshot with copies grouped. Use an absolute path
or `~/` with JSON. Plain commands accept relative paths too. Neither command changes the list.

It needs `git` and `python3` in the PATH. For lists, order records, approval ledgers, fleet plans and CLI help, keep the trusted Python
helpers in the checkout where the binary was built. Project folders and `--home` never supply those helpers.
Comparing a project with a framework release also needs `bash` to run the export of the checkout where the panel started.

## Where things are

| Files | What they do |
|---|---|
| `main`, `arguments`, `list` | The command and the list of projects |
| `creation`, `place.py`, `step.py` | Optional GET /place?folder= and /create with an optional project. Only the displayed creation steps, commands and permissions |
| `act`, `queue`, `execute.py` | Preview and revalidation, private codes, shared Python turn locks and process supervision |
| `optional_actions.py`, `order_entry.py`, `follower` | Python order and creation gates, confirmed prompts, CLI checks and order lifetime |
| `actions`, `turns.py` | Secret-protected /data summaries with warnings for incomplete reads and /action?id= details. A peer can supply only a summary |
| `look`, `inspection`, `look.py` | Read-only POST and CLI probes in a separate process group. Rebuild when the build’s Python or Git moves |
| `server`, `http`, `answers`, `pages`, `secret` | Who may ask, what each address answers. An address that acts would go in `answers` |
| `projects` | When each project is read, and what is known while it is |
| `git`, `order_guard`, `process` | Git reads, order snapshots and caller-owned child processes |
| `panel_git`, `refs`, `changes`, `history` | Panel limits, shutdown, branches, worktrees and caches |
| `read`, `raw`, `features`, `specs`, `events`, `log`, `hooks`, `verifications` | One project, as it is in its files |
| `model`, `moments`, `agents`, `swarm`, `timeline`, `measures`, `tests_run` | What is worked out from that |
| `orders`, `ordered`, `cli_help`, `bridge` | Order records, session turns, reports and CLI capabilities |
| `catalogue`, `inventory`, `tar`, `framework`, `release`, `comparisons` | Modules, shared exports and background comparison |
| `decision`, `spec_text`, `approval` | The displayed spec, its digests and approval status |
| `difference`, `no_index` | Bounded comparisons of listed conflicts against the same release |
| `plan`, `wanted`, `plan_digest`, `plan_read` | File and module plans, CLI detection and the digest for confirmation |
| `updates`, `last_update`, `journals`, `conflicts` | Undo history and file choices in `/update` |
| `json`, `text`, `chars`, `clock`, `digest`, `patterns` | What Python has in its library, written as Python writes it |

## Decisions

- No `unsafe`, no async runtime, no JSON or regex crate: the answers have to be those of Python to the byte.
- Four direct dependencies: `getrandom` (the secret), `jiff` (the time zone of the machine), `signal-hook` (a clean end) and `rustix`
  (opening without following links or waiting for a fifo; ending a group of processes). All can be used under MIT.
- Up to eight Git commands run at once. One worktree is scanned at a time. Four projects can start their first three reads
  together. Later reads use one slot, with a separate slot for slow projects. A stalled read releases its slot after three
  seconds on the first three reads and after one second thereafter.
- Framework comparisons use `git rev-list --objects` and `git hash-object --no-filters` in the checkout. The tip and the
  shallow flag determine when the history is read again.
- Python and Rust share `$XDG_CACHE_HOME/smff/releases/<commit>/release`, falling back to `~/.cache` for a missing or relative cache home.
  Rust validates the same seal over names, modes, file contents and link targets. Only the trusted starting checkout supplies the export.
  A failed export waits one minute. Cleanup skips locked actions and removes unused releases after a day.
- `/spec` hashes the bytes used for display. A missing or unreadable artifact leaves both digests null.
  A decision requires the workflow to select the same directory. The ledger lookup only reads order records.
- `/difference` opens each component without following links and checks the file again after comparison.
  Git sees two private copies, up to 200,000 bytes each. The displayed difference is limited to 200,000 characters.
  Links and non-files are blocked. A read error or a change during comparison returns the reason in `why`.
  If the file grew beyond the 20 MB inventory limit, its kind is large and its hash is null.
- `/plan` runs the trusted fleet reader with rendering disabled. Rust seals the current actions with the render record.
  A project with generated CLI files gets null for the digest and edited files until a confirmed render is available.
  A confirmed plan action supplies it. Reuse requires the same release, project state, CLIs and matching digest
  within ten minutes. A module request preserves the ordinary conflict choices for that release.
- The orders view asks only for CLI help. The page waits up to three seconds for it. Each help lookup has a 20-second limit.
  The readers import Python from the build checkout and run outside the project. Git and the helpers exclude listed projects and their
  worktrees from PATH, including when resolving the project list. Linked order directories are skipped.
  Each project checks the approval ledger once per data request, even if its order records could not be read.
- `build.rs` embeds the core page with the action warning and the measures, orders and create assets. Rebuild after changing them.
  The server selects views once at startup from the installation catalogue, in its declared order.
  Without a catalogue it serves just the core page.

## Comparison with the Python panel

From `panel-rs`, run `python3 -B parity/check_offline.py` for formatting, Clippy, Rust tests and the offline comparisons.
It limits each process group and skips the two Rust tests that open sockets. The archive fixture uses a Git tree without a commit.
The probe accepts a path or a JSON array with the path followed by its query values, one request per line.

Individual commands from `parity/` follow. HTTP tests require loopback access. The live inspection suite uses the
debug binary from the offline checks. The other HTTP comparisons default to a release build.

| Command | What it asks |
|---|---|
| `python3 -B post.py`, `look.py`, `search.py`, `errors.py` | In-memory POSTs, folder and search commands, link and program traps, timeouts, module and list errors |
| `python3 -B review.py`, `python3 -B reader_safety.py` | Copy identity, displayed commands, credential masking, output limits, tool changes, blocked reads and link swaps |
| `python3 -B reconnect.py` | Compare admission under 130, 200 and 300 returning idle readers over pipes. Add `--live` for 200 serial page requests to each server on loopback with the debug build |
| `python3 -B places.py`, `creations.py`, `creation_guards.py`, `guard_cases.py`, `action_views.py` | Creation checks, Git isolation, locked peers, local output samples and authenticated in-memory requests |
| `python3 -B act.py`, `action_env.py`, `act_fleet.py`, `queue_checks.py`, `supervision.py` | Preview parity, temporary installations, shared turns, stale codes and group cleanup |
| `python3 -B rechecks.py`, `seal_checks.py` | Batch additions and starts, linked inputs, replay history, turn locks, action timeouts and input changes |
| `python3 -B layouts.py`, `order_checks.py`, `order_review.py`, `entry_checks.py` | Git layouts, isolated PATH, stop, cache links, creation inputs and prompt, CLI and folder checks at launch |
| `python3 -B long_actions.py` | Separate wall-clock test with a 150-second verification and a 125-second fake order whose detached child inherits a lock descriptor |
| `python3 -B act_live.py` | Live Python and Rust panels on loopback over one temporary project. Includes both interrupts |
| `python3 -B look_live.py` | Both servers on loopback, including cut and slow bodies, deadlines, /look and /modules. Rust also checks admission under load and shutdown during a blocked lookup |
| `python3 -B compare.py --only views` | Public assets, retired addresses, measures and marks on a temporary project, using port zero |
| `python3 -B optional_actions.py`, `python3 -B create_actions.py` | Optional actions against Python with recording CLIs and temporary homes. Add `--system-ps` to `optional_actions.py` for real process discovery |
| `python3 -B filters.py` | Filtered local checkouts, raw blobs and unaffected repositories |
| `python3 -B guards.py` | What an order planted in Git, against the notes of the orders. The same build as `reads.py` |
| `python3 -B recording.py` | Compare both hook generations and open log warnings with Python. Check that launcher probes exclude listed projects |
| `python3 -B reads.py` | Socket-free comparisons of names, pages, marks, Git settings and creation records. First build the debug probe with `cargo build --offline --locked --example probe --features probe` |
| `compare.py --checkout FOLDER` | Each address, odd requests and commands, over normal, broken and hostile projects, byte by byte |
| `python3 -B lists.py`, `python3 -B modules.py`, `python3 -B newer.py` | List commands, data fields, module choices and framework history. Build with `cargo build --offline --locked -j 4 --features probe --example probe --bin smff-panel` from `panel-rs` |
| `python3 -B order_views.py`, `python3 -B ordered.py` | Orders and details, stub CLI help, session history, report links and approval ledgers |
| `python3 -B decide.py`, `python3 -B difference.py`, `python3 -B plan.py` | Spec decisions, both sides of listed conflicts, fleet plans and stale render results |
| `python3 -B releases.py`, `python3 -B updates.py` | Shared exports, seals, locking, cleanup and complete update answers including conflicts and undo history |
| `python3 -B patience.py --readers` | Reader limits, reuse, slow answers and module lists via the debug probe. Use `--readers-live` for the same checks on port zero with the release build |
| `patience.py` | Slow projects, connections that never end, many at once, an interruption |
| `served.py` | The Python tests that speak HTTP, unchanged, against this program |
| `shadow.py test_panel_model ...` | Each call that other Python tests make, asked to both (`cargo build --example probe --features probe`) |
| `bench.py NAME=COMMAND ...` | Times, processes and memory |

## Known differences

- For a team policy, Rust requires an array in `authority.spec_approval`. A string or object leaves the roles and reviewers
  empty and the suggested command uses `--role=ROLE`. Python treats each character or object key as a role.
- Rust skips `order.json` files larger than 8,000,000 bytes. Oversized records and failed order reads appear in the affected
  project's `problems` in `/orders`, `/data` and `/agents`. A failed approval check adds a problem to `/data` and marks the
  candidates as moved until a fresh check succeeds.
- The server checks module Python files against the build's SHA-256 digests without importing them. Even a compatible edit can disable a view until rebuild.
- `git::runs` refuses config failures, diagnostics and missing confirmation of environment support. Python can accept partial output.
- Python allows pre-order filters. Rust blanks clean, smudge and process commands and disables required filtering.
  When a candidate path uses one, the count is unknown and the reason names the driver. Archives can contain raw bytes. Invalid or incompatible notes refuse the read and identify the note.
- JSON deeper than 1000 levels is refused to bound stack usage.
- At 128 busy workers the next connection waits for a free worker or until the oldest unfinished request is at least 100 ms old. Only then can that request be closed.
- `/modules` uses the build checkout when there is no runtime checkout. The page still enables optional assets only from the selected installation.
- POST requires exactly one secret. Folder probes use tools pinned at build time and a 64 MiB output limit. See [GAP.md](GAP.md) for link checks and deadlines.
- The export of the framework is ended after 300 seconds.
- List, catalogue and inventory parser positions follow Python 3.15. Older versions can use different messages.
  Ordinary panel document reads use the generic error from `panel_files.load`.
- A request of HTTP/0.9 is closed without an answer in both; Python also prints an error.
- A fault inside answers 500; Python closes the connection. The reason of a project that could not be read has no name of an exception.
- `~user` in `core.excludesFile` is not looked up.
- Names use Unicode 17.0 printability and marks. Older Python tables may differ. Decimal zeros use Unicode 15.1.
  System names and JSON internally escape a literal U+10F7FF to distinguish private characters from lone surrogates.
