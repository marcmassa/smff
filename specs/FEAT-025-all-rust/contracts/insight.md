# Insight — crate `insight`

Reports for the person, events, digests of long logs, results of tests. The activity log itself and `on-agent` are in Rust (`log`). The measures are of the panel, and in Rust. Refusals, and the words of the digest: `insight.refusals.md`.

## 1. Commands
| Command | Exit |
|---|---|
| `report <file> [--title T] [--by WHO] [--feature ID] [--ask Q [--wait [--minutes N]]]` | 0; 1 not done; 2 wrong options; 3 no answer: time over, interrupted, or `--wait` inside an order |
| `report --read-answer=ID` | 0 and the answer; 3 none yet |
| `report --answer=ID [--project F] < text` | 0; 1. Only outside an order |
| `emit <name> [--feature-id ID] [--prop k=v]... [--log k=v]... [--log-only]` | 0, also without the module; 2 a wrong name |
| `digest --all \| --file P... [--check]` | 0; 1 one is stale (`--check`) or an error; 2 options |
| `on-run-end [--hook-input] [--no-hooks]` | always 0; at most one line of 240 characters, on standard error |

- `report` prints `report: <path>`; `digest`, for each file, `written\|fresh\|stale\|small <source> → <digest>; <notes>`.
- `check.sh` calls, inside: `checks finished` (`result, seconds, passed, failed`, mode, fresh) and the test results: `suites recorded: N; left out: …`.
- Callers: `/spec`, `/done`, `/implement`, `check.sh`, states, orders (keeps its report), panel, brief, the `Stop` and `SubagentStop` hooks of Claude Code.

## 2. Files
- **Reports:** `<common folder of Git>/smff/reports/`, or `.harness/reports/` without Git. Folders 0700, files 0600. Name: `<13 digits, ms>-<a-z0-9-, up to 60>.md`; the ID is the name without `.md`. Content: `---`, lines `title: by: feature: ask: order:` (only those with text; at most 200, 100, 100, 2,000, 100 characters), `---`, the text as it came. Answer: `<ID>.answer.md`, one. The panel reads them.
- **Digest:** `progress/digest/<path without progress/>`. First line: `<!-- harness-digest v2 source=<path, space is %20> sha256=<source> generator=deterministic config=<12 hex> -->`. A reader believes it only if the digest of the source is the same. Rules: `docs/context-digest.md`.
- **`context_digest`:** `enabled` (an object without it: on), `files` (`progress/impl_*.md`), `budget.ratio` 0.3, `budget.bytes` 12000 (the larger counts), `min_source_bytes` 40000.
- **`telemetry.posthog`:** `token_env` (`POSTHOG_API_KEY`), `host`, `project_label`. **`checks.test_reports`:** paths with `*` and `**`, inside the project. JUnit XML.

## 3. Safety
- **I1** Nothing leaves this computer unless the project has `telemetry.posthog`, the variable of the token has text, and `HARNESS_TELEMETRY` is not `off`.
- **I2** What leaves: names `[a-z][a-z0-9_]{0,40}`; numbers; true and false; text of at most 64 characters of `A-Za-z0-9_.:+ -`; lists of 20. Anything else is dropped. Never `--log`, a path, code or a report. It is sent with `curl`: address by argument, body **with the token by standard input**, never the token in arguments, a file or an output; it does not read the person's `.curlrc`. Without `curl` nothing is sent, silent.
- **I3** Nothing here fails or delays the work: an event waits for no network (3 s, in a process apart), `on-run-end` is 0, results of tests do not change those of the check.
- **I4** A report is private: only this user reads it, no link is followed, it is whole or it is not.
- **I5** An answer comes from the person: never from inside an order. It approves no spec, and says so. It is written once.
- **I6** At most 512 KB each, and the 50 newest; one that somebody waits for is not deleted.
- **I7** A digest is never shown as good when its source changed. It is written only in `progress/digest/`, never through a link.
- **I8** Files of tests are not trusted: a small reader of our own, for JUnit only; size, number, depth and time have limits; no DOCTYPE, no entity but the five of XML and numbers, no link; names lose the home and the project folders.
- **Reports, by the review of 2026-12-30:** the source and the project may be reached through a link (`/tmp` in macOS); the source itself is none. A text is refused for a key only if it gives one: not for its name, `...`, `<…>`, `$NAME` or a sentence, nor for a value of the environment with less than 8 characters.

## 4. What a person can do
Read what an agent left, answer its question while it waits or later, know how checks and tests go, send figures to their own PostHog, or nothing.

## 5. What changes
| Change | Why |
|---|---|
| `summariser` with a command goes. The setting is read, a line says it is ignored, and the digest is the own one. One with a wrong shape: **1 → 0** | decided |
| Words of one's own (`markers`) go the same way. A wrong one: **1 → 0** | decided |
| `config` of the header can change: each digest is written once more | the settings that it has are fewer |
| `.agents/prompts/digest.md` goes | only the command used it |
| `telemetry.py --send` goes; the program starts `curl` | no Python |
| `digest.py --source F --out G` goes, also from `context-digest.md` | only that page named it |
| `on-run-end` has a limit of time, 100 s | today only the 120 s of the CLI stop it, and a hook could stay |
