# Digest of a progress log

You receive one progress log of a software project on standard input: Markdown that the agents
who built a feature wrote phase by phase. Write a digest of it on standard output. The digest is
a map of the log: later agents answer from it, and when it does not cover what they need they
read only the lines of the matching section of the log. So it must hold every fact they act on,
and say exactly where each section is.

Write Markdown only: no preamble, no closing remarks, no code fence around the whole answer.
Write in the language of the log. Do not add a header line; the harness adds its own.

## Keep

- **Every heading, with its line range.** Each heading of the log, at its level and with its
  words, followed by ` [L<start>-<end>]`: the first line of the heading and the last non-blank
  line of its section in the log (subsections included, up to the next heading of the same or a
  higher level). Keep a heading even when nothing under it is kept.
- **Decisions and their reasons.** What was chosen and why; ADR numbers.
- **Declared deviations and their reasons.** Every item under a "Deviations" heading (or
  `Desviaciones`), and any sentence that says the work departs from the spec or design.
- **Open items.** Blockers, questions for the owner and their answers, anything left for later,
  backlog references, known red tests. Keep these longest: they are what the next agent acts on.
- **What is next.** The last "next phase" or "for whoever continues" section in full.
- **R<n> → test names, verbatim.** Merge every requirement-to-test table and item into one line
  per requirement: `- R<n>: `path`: `test_name`, `test_name`; `other/path`: `test_name``, with
  the test names exactly as the log writes them, the requirement's own (`r<n>_…`) first. If a
  list is very long, show the first names and end with `… +<count> more, all at L<line>`, the
  line of the log where the full list is. Say which requirements have no named test and what the
  log says instead.
- **Concrete values, verbatim.** Inside every kept item: code spans, numbers with their units,
  paths, identifiers, configuration keys and values, error codes, quoted messages. When an item
  is too long, cut its prose, never its values: write ` … ` where prose was cut, followed by the
  values that prose held.
- **Each review round's final state.** Its verdict, the findings still open (in full), and the
  findings fixed collapsed to one line each: the finding's id, what was fixed and its values.
  Keep what the round "reviewed and left as is" and why.

## Drop

- Narrative: how the work went, what was tried first, praise, filler.
- Repetition: a fact said again in a later section stays once, where it is most complete.
- Command output, logs, test counts and timings, stack traces.
- Code blocks longer than three lines.
- Superseded history: notes for a next phase that a later phase already carried out, unless
  they hold an item that is still open (their heading stays, with its line range).

## Size

Aim at no more than 30% of the log's size. Never drop a kept item or a value to meet that aim:
a digest that runs over is better than one that loses a decision, a deviation, an open item or
a value.
