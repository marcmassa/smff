# Insight — refusals of its Python

Files in `.agents/lib/`. Rules I1 to I8: `insight.md`.

## `reports.py`

| Line | It refuses | Kept by |
|---|---|---|
| 71-83 | a folder of the reports that is a link | I4 |
| 86 | another program writes, after 2 seconds, 1 | I4 |
| 159, 161 | the text is not UTF-8 (a BOM is taken away); it is empty | I4 |
| 164 | a question over 2,000 characters: the rest goes in the text. Other fields are cut | I6 |
| 170 | over 512 KB with its header | I6 |
| 200 | an ID that is not one: it is never a path | I4 |
| 203, 207 | there is no such report; says where it looked | section 1 |
| 215 | an answer from inside an order (`SMFF_ORDER`) | I5 |
| 217, 220, 222 | the answer is over 512 KB, empty, or not UTF-8 | I6 |
| 225 | the report has no question | I5 |
| 227 | it has an answer already | I5 |
| 247 | no answer yet, time over, or interrupted: 3, with the order to read it later | section 1 |
| 269-273 | `--minutes` is not over 0 and up to 1,440 | section 1, 2 |
| 291 | not exactly one of file, `--answer`, `--read-answer` | section 1, 2 |
| 293 | `--wait` without question, `--minutes` without `--wait` | section 1, 2 |
| 295 | an answer with title, author, feature or question | section 1, 2 |
| 312 | `--wait` inside an order: the report is kept, 3, and says to end with the question | I5 |
| 314 | any other error, 1 | section 1 |

## `emit.py` and `telemetry.py`

| Line | It refuses | Kept by |
|---|---|---|
| emit 58 | a name that is not `[a-z][a-z ]{1,40}`, 2 | section 1 |
| emit 27 | a pair without `=`: left out, silent | stays |
| emit 40 | the log of `check.sh` cannot be read, or is empty: no counts | I3 |
| telemetry 26, 28 | no setting, or not an object; `HARNESS_TELEMETRY=off` | I1 |
| telemetry 31 | no token in the variable | I1 |
| telemetry 53 | no version to say: `unknown` | I3 |
| telemetry 62-72 | keys and values that could carry text, paths or code | I2 |
| telemetry 83 | a `project_label` that is not safe text | I2 |
| telemetry 97, 116, 128 | any error: silent | I3 |
| telemetry 123 | usage, 2 | goes: no command of its own |

The log drops a value that its table does not name (`log`, in Rust).

## `test_reports.py`

| Line | It refuses | Kept by |
|---|---|---|
| 49 | `checks.test_reports` is not a list of paths inside the project | I8; said, 0 |
| 117-125 | a time that is not a number: none | I8 |
| 146 | a tag with no end over 2 MB, or 10,000 different names | I8 |
| 144, 215, 264 | over 5 s to look, or 5 s to read: says what is left out | I8 |
| 153 | a DOCTYPE; a first tag that is not `testsuites` or `testsuite`; over 100 levels; not XML | I8 |
| 211 | a folder that cannot be read: silent | I8 |
| 223-226 | hidden names, `node_modules`, links and what is no plain file | I8 |
| 239 | not of this run: older than its start, or over 2 s in the future | I8 |
| 242, 267 | over 20 MB, also if it grew | I8 |
| 249, 271 | past the first 5,000 files; past 10,000 suites | I8 |
| 269 | the same bytes as another | I8 |
| 284-294 | no `tree` when something is not committed, or the commit is newer than the start | I8: a result is never given to another tree |
| 305 | past 100 suites: first those that failed, then the slowest | I8 |
| 312 | the log is held: stops, says how many | I3 |
| 329 | any other error: one line, 0 | I3 |

## `digest.py` and `run_end.py`

| Line | It refuses | Kept by |
|---|---|---|
| 79 | a member that `context_digest` does not have | stays, 1 (`summariser` and `markers`: read and ignored) |
| 83, 87, 92, 96 | `enabled`, `files` (empty, absolute, `..`), `budget`, `min_source_bytes` of another kind | stays, 1 |
| 106 | a `summariser` with another shape | goes: decided |
| 111, 115 | `markers` with another shape; one that is no pattern | goes: decided |
| 163-183 | the command failed, was empty or late: the own digest, said | goes: decided |
| 139, 152 | the digest or its header cannot be read: as if there were none | I7 |
| 228 | a source that is a link, or is in `progress/digest/` | I7 |
| 238 | the digest, or a folder above, is a link or is outside | I7, 1 |
| 253 | a source that is not a file of the project | I7, 1 |
| 256 | under `min_source_bytes`, only with `--all`: `small` | section 1 |
| 278 | any error at the end of a run: one line, 0 | I3 |
| 309 | no `--source` | goes: decided |
| 324 | neither `--all` nor `--file`, 2 | section 1 |
| 326 | `--all` with it off: says so, 0. `--file` works also then | section 1 |
| 336 | `--check` and one is stale or missing, 1 | section 1 |
| over budget | nothing that a rule keeps is dropped: it is over, and says so | I7 |
| run_end 22, 24 | the manifest cannot be read, or no hook for `on_run_end`: starts nothing | I3 |
| run_end 30 | the hooks cannot start, or failed: their last line, 0 | I3 |

## What protects without words
- **Reports:** folder opened by handles, each without links, and locked with `flock`; temporary file `.writing`, `O_EXCL`, 0600, `fsync`, then renamed; one left by a kill is deleted first. Two in the same millisecond get two IDs.
- **Who waits** holds a `flock` on its report since before it can be seen. A kill frees it. The panel knows by it that somebody waits. It looks each second, and its time does not count while the computer sleeps.
- **Telemetry:** a process apart, in its own session, with no output; the event by standard input. `HARNESS_TELEMETRY_SYNC=1` waits, for tests. Address: `<host>/i/v0/e/`; host of the setting, or `POSTHOG_HOST`, or `https://us.i.posthog.com`. Body: `api_key, event` (`harness <name>`), `distinct_id` (`HARNESS_TELEMETRY_DISTINCT_ID` or `<agent>-factory`), `timestamp, properties`; always `harness_agent, harness_version, $lib` = `harness-sdd`, `$set` = `{tooling: agent-factory, agent, $internal_or_test_user: true}`; `harness_project` with a label.
- **The agent:** `HARNESS_AGENT`; or `CLAUDECODE`: `claude-code`; `CODEX_*`: `codex`; `GEMINI_CLI`: `gemini`; or `unknown`.
- **Digest:** temporary beside, then renamed. `next-phase` refreshes it without a word.
- **`on-run-end`:** takes what the CLI sends for 0.2 s at most, and does not read it. Digest first, then the hooks, told by `HARNESS_RUN_END_DIGESTED=1` not to do it twice.
- **Tests:** a suite inside another counts in the outer one; numbers come from the tests, not from the attributes; the error that a test gives when it ends is of that test; names over 200 characters are cut to 187, `~` and 12 digits of their SHA-256; `<class>::<name>` unless the name has it. 10 slowest and 50 failures for each suite.

## The words of the digest
Each group is one pattern, any case. `{W}` is `(?<![\w-])`, and ` | ` parts the words. Not looked for inside code spans. `docs/context-digest.md` says what each one does. The Python of the extractor, `digest_extract.py`, `digest_md.py`, `digest_trace.py`, has no refusals.
```
trace: trace | trazab | cobertura | coverage | {W}R(?:<n>)?\s*(?:↔|<->|→|->)\s*(?:tests?|pruebas?)
review: {W}review(?:s|er|ers)?(?![\w-]) | {W}revisi[oó]n | \bround\s*\d | \bronda | finding | hallazgo | \baudit
deviation: deviat | desvia | departure | diverge
decision: {W}decision | decisi[oó]n | \bADR\b | trade-?off | \bchose | \bdecid | \beleg
open: {W}open(?![\w-]) | blocker | blocked | question | \bQ\d+\b | \bowner | unresolved | \bTODO\b | left for later | backlog | abiert | bloque | pregunta | sin resolver | por decidir | \bdue(?:ñ|n)o
next: \bnext\b | \bpending | remaining | for whoever | continues | hand-?off | later phases | siguiente | pr[oó]xim | pendiente | \bqueda | \bfalta
verdict: \bverdict\s*[:—-] | veredicto\s*[:—-] | \bAPPROVED?\b | CHANGES[ _]REQUIRED | \baprobad[oa]\b | \brechazad[oa]\b
reason: because | \bsince\b | so that | to avoid | instead of | rather than | otherwise | \bwhy\b | porque | ya que | para que | en lugar de | en vez de | debido | por eso
unfixed: not changed | left (?:as is|for later|open) | won'?t fix | deferred | not fixed | still open | not addressed | no se cambi | sin cambio | se deja | aplazad | sin corregir | no corregid
answer: ^\W*(?:A|Answer|Respuesta)\s*[:—-] | \b(?:owner|user|human|maintainer)s?\s+(?:answered|chose|decided) | \brespuesta del | \brespondi[oó] | →\s*(?:default|decided)
```

## Sizes and time (read, not measured)
- Logs that get a digest: 70 to 155 KB, by its page. The extractor tries seven sizes, the whole text each time.
- `emit` starts Python for each event, and one more when it sends. `--wait` holds a process up to a day.
- Results of tests: up to 5,000 files of 20 MB; the 5 s are what stops it.
- `**` leaves out only `node_modules` and hidden names; `target/` is walked.

## Doubts
1. The design gives "measures" to this piece. They are in Rust in `panel-rs/src/measures.rs`: nothing was found to make here.
2. The digest is the hardest to say in a page. No example of its output was compared; the texts of `tests/` with real logs are the way to know that it is as good.
3. No request was sent: that `curl` gives the same is not tried. Python follows a redirect of a POST as a GET; `curl` alone does not follow it.
