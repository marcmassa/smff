# Shared Rust commands

The source commit is in `src/lib.rs`. The workspace builds independently of the panel.
Run `bash tests/test_rs_base.sh` from the checkout to compare both implementations
and exercise the Git safeguards in disposable repositories.

## Reading a project

Pass absolute, resolved project folders to `files::inside` and the file readers.
On Unix, the readers open each directory relative to its parent without following
links. Linux uses `O_PATH` and macOS uses `O_SEARCH` to cross directories without
listing them. Rustix 1.1.7 has no named `O_SEARCH` flag. The macOS implementation
uses its safe flag constructor with the bits from Darwin's `sys/fcntl.h`.

Use `git::run` with the worktree root, `order_guard::notes()?` and the command's
own `process::Commands`. Pass fixed arguments. End revisions with `--` in commands
such as `git log HEAD --` because the project can contain a file called `HEAD`.
Review each new argument form before extending the allowlist. A requested commit
is a separate operation. Use `text::visible(name, false)` for names and
`text::shown` for shell arguments. `clean` is for prose and can leave invisible
characters in place.

The reader refuses a symbolic link at `.git`, `config` or `HEAD`, including a link to a valid target.
A regular `.git` pointer file in a linked worktree is supported. Budget for three
Git processes per repository read. They inspect settings including includes,
confirm the worktree root and execute the query. Git must support environment
settings. Diagnostics during inspection cause refusal. A FIFO used as the index
or under `info/*` can block Git until the 20-second process deadline.

Filters stay disabled even without an order note. A fresh clone with filters can
show unchanged files as changed. Replacing a filtered file with its raw blob can
also hide a change. Panel gap 05a needs `check-attr` added to the allowlist to
identify affected paths before reporting a count.

## Orders and concurrent changes

An order note can veto a read when settings changed. Treat a torn note as an
order that may still write. `order_guard::pending` stays true, so skip cached
answers. `order_guard::check` and `git::run` return the warning as a refusal.
The caller decides when to display it and can retry once the order has ended.
If the caller has decided to proceed, `git::run_with_torn` takes a callback for
each torn note. Return `Err(warning)` to stop or `Ok(())` to continue this read.
Other notes still apply and filters remain disabled.

**Limit (review finding 6).** Inspection and the Git read are separate processes.
A concurrent writer can change configuration between them, including introducing
a new driver name after the overrides were prepared. Read a stable repository.
For an interactive decision, refuse first and start a fresh read after the decision.
The file helpers cannot control how Git opens its own files.

## JSON

Give the thread at least 2 MB of stack for JSON at depth 1000.
Handle the result of `json::pretty`. It can append up to 8,000,000 bytes per call.
Excessive output or depth returns an error and leaves the original text intact.

## Stopping children

Each command must catch interrupt and termination signals and arrange for a
normal thread to call `Commands::stop()` before exit. Calling it directly from a
signal handler can deadlock. Child groups do not receive the terminal's Ctrl-C.
A caller killed before it can forward cancellation can leave children running.
Timeouts, cancellation and normal exits clean up the child's Unix process group.
A grandchild that starts its own session can survive a normal exit. Avoid
commands that detach or arrange separate supervision for them.
