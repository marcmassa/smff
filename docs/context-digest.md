# Context digests

Implementation logs (`progress/impl_<feature>.md`) grow with every phase and review round;
in real projects they reach 70–155 KB, and every reviewer or phase agent that reads one pays
for all of it. A context digest, written to `progress/digest/<same name>.md`, is a **map** of
such a log: it answers most questions itself and says where everything else is, so an agent
answers from the digest and otherwise reads only the lines of one section of the log, never
the whole file. It is not a substitute for the log.

## How a digest stays honest

- Its first line names the source and the source's SHA-256:
  `<!-- harness-digest v2 source=progress/impl_x.md sha256=… generator=deterministic config=… -->`.
  A consumer uses the digest only when that hash matches the log byte for byte; otherwise it
  sends the agent to the log itself. A stale digest is never shown as current.
- Its header tells the reader how to use it, in words any CLI's agent can follow: answer from
  the digest first; when it does not cover what you need, read only the matching section's
  line range from the log; read the whole log only if no section matches.
- It is generated, git-ignored (`progress/digest/` in `.gitignore`) and never edited by hand.

## What is kept and dropped

The deterministic extractor (`.agents/lib/digest_extract.py`, with `digest_md.py` and
`digest_trace.py`; standard library only) reads the Markdown structure, not the prose, and
classifies each block by its section heading, a label paragraph ending in `:` ("Deviations and
notes:") and marker words:

| Kept | How |
|---|---|
| Section index | Every heading of the log, at its level, followed by `[L<start>-<end>]`: its first line and the last non-blank line of its section (subsections included). Headings whose content is all dropped stay, so every section can be located and read with a ranged read |
| Decisions, deviations and their reasons | Items under such headings or with such markers; compacted to the first sentence plus the sentences that carry a reason, a deviation or an open point |
| Concrete values | Inside every kept item, code spans, numbers with units, short quoted strings and paths are kept verbatim. Compaction cuts prose only: each cut is ` … ` followed by the values the cut prose held (those the section has not shown already) |
| Open items, owner questions and answers, blockers, "left for later" | Kept longest (1.5 × the item cap) |
| What is next | The last "next phase" section; earlier ones are superseded (their headings stay), except an item still open |
| R<n> → test names | Every requirement-to-test table and item merged into one line per requirement, naming its tests verbatim by file (the fullest path the log gives), its own tests (`r<n>_…`) first, then in the log's order. A test of a row shared by several requirements goes to those its name starts with (`r5_r6_…`), or to all of them. A list longer than the cap (6 names at the largest item cap, 2 at the smallest) ends with `… +<count> more, all at L<line>`, the lines of the log where it is whole. Requirements with no named test keep the log's note and line |
| Paths and identifiers | Sentences that name a path survive in narrative paragraphs |
| Review rounds | Verdicts and unfixed findings in full; each fixed finding collapsed to one line (its id, what was fixed, its values); "reviewed and left as is" |

Dropped: narrative, repeated lines, command output and code blocks over three lines, test
counts, and the text of superseded next-phase notes. Markers are English and Spanish by default
(`MARKERS` in `.agents/lib/digest.py`); a project adds its own per group in
`context_digest.markers`. A marker inside a code span does not count.

Budget: 30% of the source or 12,000 bytes, whichever is larger. Logs under 40,000 bytes get no digest unless you
ask for one with `--file` (`min_source_bytes`: reading them whole costs little more than a digest plus a section).
The extractor tries item caps from 520 down to 160 characters of prose and keeps the first
digest that fits. It never drops a keep-line or a value to fit: if the smallest cap is still
over, the digest says "Over budget" in its header and the refresh reports it. Logs dense in code
spans run over, because their values are kept.

## Configuration

`context_digest` in `.agents/agentic.json`, described in `.agents/schemas/context-digest.json`. Absent, or
`"enabled": false` as the template ships it: nothing makes digests by itself, and only `digest --file PATH`
writes one. A project opts in with `"enabled": true`, which is also what an object without `enabled` means, and
`progress/digest/` in its `.gitignore`.

```json
"context_digest": {
  "enabled": false,
  "files": ["progress/impl_*.md"],
  "budget": {"ratio": 0.3, "bytes": 12000},
  "min_source_bytes": 40000,
  "summariser": {"kind": "deterministic"}
}
```

`summariser` may instead be `{"kind": "command", "command": [...], "timeout_seconds": 120}`:
the command gets the source on standard input and writes the digest body on standard output,
following `.agents/prompts/digest.md`, which states the same rules (section index, verbatim
names and values) (`{prompt_file}`, `{prompt}` and `{source}` in an argument are replaced). A
failing, empty or timed-out command falls back to the deterministic digest, and the refresh
says so.
## When digests are refreshed

| Trigger | What runs |
|---|---|
| End of an agent or sub-agent run (`on_run_end`) | `./.agents/bootstrap.sh on-run-end [--hook-input]`: rewrites only digests whose source hash or configuration changed, then runs the project's own `on_run_end` hooks. Always exits 0; silent unless something is worth one line (a fallback, an over-budget digest, a failure); a no-op takes well under a second |
| `next-phase` | Refreshes before handing out the next phase brief |
| By hand | `./.agents/bootstrap.sh digest --all`, `digest --file PATH`, `digest --all --check` (exit 1 when one is missing or stale) |

`hooks/run-hooks.sh on_run_end` also refreshes the digests before the project's hooks.

Native mapping of the end of a run, by the evidence rule of `docs/compatibility.md`:
Claude Code runs `on-run-end` on `Stop` and `SubagentStop` (`.claude/settings.json`; verified
against code.claude.com/docs/en/hooks on 2026-12-14: exit 0 lets the agent stop, nothing is
written on standard output, so the hook never keeps it working). No other adapter runs
`on-run-end` by itself; there `next-phase` refreshes digests, and a run can end with
`./.agents/bootstrap.sh on-run-end`.

## Consumers

Every consumer says the same thing: the digest is the map; answer from it, then read only the
line range of the matching section; the whole log only if no section matches.

- With or without a digest, `phase-brief` and `review-brief` name the sections of the log the
  task needs, each with its `[L<start>-<end>]` range, computed from the log's headings when the
  brief is built (`.agents/lib/impl_log.py`; no digest file). See [sdd.md §4.1](sdd.md).
- `review-brief` also lists a fresh digest under "Read first"; `review-copy` copies it into the
  reviewer's copy.
- `phase-brief` also points at a fresh digest. Writers (`phase-brief`'s append rule,
  `trace --write`) always use the log.
- `brief` shows the active feature's log, its size and whether its digest is fresh, once the log is large enough for one.
- The `reviewer` and `implementer` roles (`SUBAGENT.md`) read the log the same way.

## One file by hand

```sh
python3 .agents/lib/digest.py --source path/to/log.md --out path/to/digest.md \
    [--budget-bytes 12000] [--ratio 0.3] [--use-config --root .]
```

Without `--out` the digest goes to standard output; the size line goes to standard error.

## Measurement (2026-12-14)

Held-out set: three real implementation logs (71, 116 and 154 KB), 60 questions with known
answers (decision, deviation, trace, fact, open, review, and 6 traps whose answer is "not in
the log"). Fresh agents (same model) answered from the full log, the deterministic digest or a
Haiku digest made with `.agents/prompts/digest.md`; one grader scored all 180 answers blind.

| Context | Bytes read | Answer tokens | Summarising tokens | Score /60 | Wrong |
|---|---|---|---|---|---|
| Full log | 341,525 | 249,096 | 0 | 60.0 | 0 |
| Deterministic digest | 79,729 (23%) | 155,091 (−38%) | 0 | 33.0 (55%) | 0 |
| Haiku digest | 114,029 (33%) | 169,046 (−32%) | 383,330 (Haiku) | 54.5 (91%) | 0 |

- No arm invented anything: the digests lose information (answered NOT STATED) rather than
  mislead. All 18 trap answers were NOT STATED.
- The deterministic digest loses most on `fact` (3/9) and `trace` (2.5/9): exact values,
  paths and test names. The trace map compacts test names into file ranges.
- Answer tokens fall less than bytes read because each agent's fixed overhead (system prompt,
  tools, turns) is about 35–45k tokens.
- The Haiku digest costs its tokens again every time the log changes, and two runs do not give
  the same digest.

Conclusion: neither digest replaces the log yet. `context_digest` stays off by default.

### Second round (2026-12-15): the digest as a map

A new blind set of 60 questions (no fact repeated from the first) on the same three logs.
The v2 digest keeps exact test names, values inside kept items and a `[L<start>-<end>]` range
per heading. A fourth arm read the digest and then only the sections it pointed to.

| Context | Answer tokens | Score /60 | Wrong |
|---|---|---|---|
| Full log | 274,384 | 60.0 | 0 |
| v2 digest alone (49% of the bytes) | 193,726 (−29%) | 40.0 (67%) | 0 |
| Haiku digest (first-round digest, 33% of the bytes) | 168,153 (−39%) | 49.0 (82%) | 0 |
| v2 digest + section reads | 260,998 (−5%) | 58.0 (97%) | 1 |

- The map restores precision but not the saving. To answer questions spread across the whole
  log, the agents read 76%, 39% and 65% of its lines on top of the digest.
- The v2 digest alone improved on v1 (55% → 67%), mostly on `trace` (2.5 → 7.5 of 9), but it is
  twice as large and still misses half of the `open` and `deviation` answers.
- These questions span whole logs on purpose. A real task (one phase, one review) needs fewer
  sections, so the saving of map + section reads on real work is untested.

Conclusion: no variant cuts tokens meaningfully at near-full precision on this test.
`context_digest` stays off by default.

What came of it: the part that worked, the section index, no longer needs a digest. The phase
and review briefs compute it from the log's headings and name only the sections the task needs
(see Consumers), and each phase writes one section within a line budget (`impl_log` in
`.agents/agentic.json`), so the sections stay small.
