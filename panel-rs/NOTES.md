# Panel implementation notes

See [GAP.md](GAP.md) for the status and parity checks.

## Reuse

`tests/shared.rs` compiles these `src/` files alone (Unix rustix). Panel adapter panel_git.rs passes Commands and note directory. Caches and records stay outside.

- git.rs reads and disables drivers. order_guard.rs checks gitdir, commondir, worktrees and order snapshots. process.rs bounds children and supports caller-owned cancellation.
- chars.rs Unicode 17 marks/printability. text.rs 07 and system bytes. json.rs ordered Python JSON, depth 1000, lone surrogates (tests in json_tests.rs).
- error.rs I/O errors. files.rs plain_path, blocked, bounded reads, Unix NOFOLLOW/NONBLOCK. Parent races remain. digest.rs SHA-256/CRC32.

## Orders and creation

- The panel keeps the Python preview, including its equivalent bootstrap command. For orders, the trusted interpreter enters `orders.main` directly with the arguments that bootstrap would pass. The first line on stdin carries private checks for the folder identity, program stamp, previous record and generated brief. Only the original input remains for `orders._text`. This avoids a second, unchecked generation of the new-feature prompt. The CLI receives a pipe containing verified prompt bytes. Python ordinarily passes it the saved text file. Rust checks that file against the preview and never exposes the mutable file as stdin. The CLI, permissions, order guard, process tracking, time limit and stop decisions belong to Python.
- The seal sorts JSON keys recursively. Commands, prompts and the order of lists still matter. The Rust page can send the same request fields in either order. A previous confirmation of those fields still detects changed inputs. The /look mark and the prior order record keep their original serialization for comparison with the other reader.
- For PATH exclusion, a listed folder without its own .git excludes only itself. When a listed worktree belongs to a dotfiles repository, the readers exclude the worktree without excluding the home or its ancestors. Explicitly listed roots stay excluded. The page and action readers inspect the selected CLI’s first line before help. They filter links to its interpreter and refuse env options they cannot identify safely. The panel names an excluded PATH folder only if the program or interpreter failed the safety check.
- Stop binds the listed project, common directory, order directory and record. Of the build it seals only `.agents/lib`, which contains the stop code. If `panel.json` is torn, only stop can use a project already read by this panel. The cached folders still restrict PATH. A valid list always takes precedence. The entry point gives those locations to Python’s stop routine directly, avoiding another Git lookup. A failed refresh can recover the location from an ordinary .git directory or a reciprocal worktree pointer. Stop keeps the exclusions discovered through 5000 registrations and checks candidate PATH directories for additional worktrees of that repository. Starting a new order still refuses an incomplete scan.
- The build supplies the code. For orders and creation, PATH excludes listed folders, their worktrees and links to the relevant programs before any help, shell or setup command. The order seal includes project CLI settings and the feature list. Orders have a separate folder lock. Python checks the full list for changes to approvals or new features, so the single-entry seal for starts does not apply to orders. A successful help call also loses its process group. Closing the panel or killing it closes the order’s lifetime pipe. An explicit stop uses the shared order record. The action result says whether the order began. Read the order record for its end and anything left. A stop request can still run while a queued command waits.
- Creation uses the Python list and project turns plus the creation command’s folder lock. Confirmation covers the destination parent, setup inputs and an interrupted setup. Before setup, Rust compares scripts and executables to the trusted build and refuses active project checks or hooks in the new manifest. This can reject an older export. The checks cannot exclude a concurrent writer between a last check and a path open. Use trusted projects and tools.
- A filtered file can look dirty when clean or clean when dirty without conversion. Rust asks Git for attributes on index and unignored paths with drivers disabled. A matching driver suppresses the count even for a clean file. No driver is run to decide.

## Python faults left open

- Both views may offer approval for a trailing space in spec_ready or an internal link to the feature list. Rust also rejects the link at preview. The command refuses both.
- Both panels check the integrity of a cached release against its seal. The seal cannot prove which commit supplied the release. Someone who can replace both can make different contents pass the check.
- In Python a CLI can return success from its help command and leave a child process running after the command exits.
- panel_modules.py:45 can leave a scandir iterator open after a nonempty directory, triggering a ResourceWarning. Rust drops the iterator immediately.
- panel_modules.py:82-86 accepts a list or string for record.files and tests membership even in a string. Rust matches for the drawing only.
- panel_framework.py:242-261 keys history by tip and existence of shallow. Deepening without removing shallow can leave stale answers in both panels.
- git_state.py:27 ignores config failure. panel_git.py:62-70 checks before spawn, leaving a race. order_run.py:54-60 can strand notes on missing folders.
- panel_decide.py:229-234 validates supplied values only. Empty answers pass even with questions.
- panel_orders.py:40 previews a brief that orders.py:99 regenerates later. Its contents can drift.

Offline checks use invented CLI help programs and race independent panels for one export. No live sockets.
