#!/usr/bin/env python3
"""The implementation log of a feature, `progress/impl_<name>.md`; standard library only.

A log grows with every phase and review round, so no brief sends an agent to read it whole.
`index` finds the line range of each section from the log's headings when a brief is built
(no digest file is involved), so a brief can name the sections a task needs and the agent
reads only those lines. `over_budget` reports each phase section longer than the write
budget of a phase: `impl_log.phase_section_lines` in .agents/agentic.json, default 40.
"""
import json
from pathlib import Path
import re

HEADING = re.compile(r'^(#{1,6})\s+(.*?)\s*#*\s*$')
FENCE = re.compile(r'^\s*(?:```|~~~)')
PHASE = re.compile(r'^\W*(?:phase|fase)\s*(\d+)(?!\d)', re.I)
# Headings, in English and Spanish, of the sections a phase or a review needs.
DEVIATION = re.compile(r'deviat|desvia|departure|diverge', re.I)
OPEN = re.compile(r'(?<![\w-])open(?![\w-])|question|pregunta|(?<!\w)Q\d+(?!\w)|owner\W+(?:decision|answer)|'
                  r'due[ñn]o|blocker|bloque|unresolved|sin resolver|left for later|pending|pendiente|por decidir|'
                  r'abiert', re.I)
REVIEW = re.compile(r'(?<![\w-])reviews?(?![\w-])|revisi[oó]n|(?<!\w)round\s*\d|(?<!\w)ronda', re.I)
TABLE = re.compile(r'traceab|trazab', re.I)
TRACE = re.compile(r'(?<!\w)R(?:<n>)?\s*(?:↔|<->|→|->)\s*(?:tests?|pruebas?)', re.I)
BUDGET = 40
LISTED = 20


def path(feature):
    return 'progress/impl_{}.md'.format(feature.get('name'))


def index(text):
    """[(start, end, title)] for each heading outside code blocks; lines count from 1.

    A section runs to the last non-blank line before the next heading of its level or above,
    subsections included. A `#` heading counts as `##`: logs collect pasted reports, and the
    title of one would otherwise swallow every section after it.
    """
    lines, heads, fenced = text.splitlines(), [], False
    for number, line in enumerate(lines, 1):
        if FENCE.match(line):
            fenced = not fenced
            continue
        match = None if fenced else HEADING.match(line)
        if match and match.group(2):
            heads.append((number, max(len(match.group(1)), 2), match.group(2)))
    found = []
    for position, (start, level, title) in enumerate(heads):
        end = next((line - 1 for line, other, _ in heads[position + 1:] if other <= level), len(lines))
        while end > start and not lines[end - 1].strip():
            end -= 1
        found.append((start, end, title))
    return found


def phase_number(position, title):
    """The number of a phase of tasks.md: the one its title gives, else its position from 1."""
    match = PHASE.match(title)
    return int(match.group(1)) if match else position + 1


def phase_heading(position, title):
    """The heading a phase's section of the log takes, so the next phase's brief can find it."""
    return '## ' + title if PHASE.match(title) else '## Phase {} — {}'.format(position + 1, title)


def _choose(wanted):
    """[(entry, [reasons])] in log order, once each; a section inside one already chosen is left out."""
    reasons = {}
    for entry, reason in wanted:
        reasons.setdefault(entry, [])
        if reason not in reasons[entry]:
            reasons[entry].append(reason)
    chosen = []
    for entry in sorted(reasons):
        if not any(start <= entry[0] and entry[1] <= end for (start, end, _), _ in chosen):
            chosen.append((entry, reasons[entry]))
    return chosen


def for_phase(entries, previous=None):
    """The sections a phase needs: the previous phase's, deviations, open items, the latest review round."""
    wanted = []
    if previous:
        wanted += [(entry, 'the previous phase: what this phase must know') for entry in entries
                   if PHASE.match(entry[2]) and int(PHASE.match(entry[2]).group(1)) == previous]
    wanted += [(entry, 'deviations') for entry in entries if DEVIATION.search(entry[2])]
    wanted += [(entry, 'open items, owner questions') for entry in entries if OPEN.search(entry[2])]
    reviews = [entry for entry in entries if REVIEW.search(entry[2]) and not PHASE.match(entry[2])]
    if reviews:
        wanted.append((reviews[-1], 'the latest review round'))
    return _choose(wanted)


def for_review(entries):
    """The sections a review needs: the declared deviations and the R↔test traceability (the table
    `trace --write` keeps, or else the phases' own R → test lists)."""
    tables = [entry for entry in entries if TABLE.search(entry[2])]
    wanted = [(entry, 'R↔test traceability') for entry in tables or [e for e in entries if TRACE.search(e[2])]]
    wanted += [(entry, 'declared deviation') for entry in entries if DEVIATION.search(entry[2])]
    return _choose(wanted)


def pointers(root, log, chosen_by, shown=str, what='this task'):
    """Brief lines that name the sections of the log to read, each with its line range."""
    try:
        text = (Path(root) / log).read_text(encoding='utf-8', errors='replace')
    except OSError:
        return ['- No implementation log yet (`{}`): nothing recorded to read.'.format(shown(log))]
    entries = index(text)
    if not entries:
        return ['- `{}` has no headings to point into: search it for what you need; do not read it whole.'.format(
            shown(log))]
    chosen = chosen_by(entries)
    if not chosen:
        return ['- `{}`: no section of it is about what {} needs; search it if you must, do not read it whole.'
                .format(shown(log), what)]
    lines = ['- `{}`: read only these sections, each a ranged read of the lines given:'.format(shown(log))]
    lines += ['  - [L{}-{}] {} ({})'.format(start, end, ' '.join(title.split()), '; '.join(reasons))
              for (start, end, title), reasons in chosen[:LISTED]]
    if len(chosen) > LISTED:
        lines.append('  - … {} more sections of the same kinds, from L{} on.'.format(
            len(chosen) - LISTED, chosen[LISTED][0][0]))
    lines.append('  For anything else, search the full log; do not read it whole.')
    return lines


def budget(root):
    """Lines a phase's section of the log may take: `impl_log.phase_section_lines`, default 40."""
    try:
        manifest = json.loads((Path(root) / '.agents/agentic.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return BUDGET
    settings = manifest.get('impl_log') if isinstance(manifest, dict) else None
    value = settings.get('phase_section_lines', BUDGET) if isinstance(settings, dict) else BUDGET
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError('impl_log.phase_section_lines must be a whole number above 0')
    return value


def _active(root):
    try:
        data = json.loads((Path(root) / 'feature_list.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return []
    features = data.get('features') if isinstance(data, dict) else None
    return [str(item.get('name')) for item in features or []
            if isinstance(item, dict) and item.get('status') == 'in_progress' and item.get('name')]


def over_budget(root, names=None):
    """One advisory line per phase section over budget, in the logs of `names` (default: the features
    in progress). Never raises: it only advises."""
    root = Path(root)
    try:
        limit = budget(root)
    except ValueError as error:
        limit, said = BUDGET, ['log budget: {}; using {}'.format(error, BUDGET)]
    else:
        said = []
    for name in (names if names is not None else _active(root)):
        log = path({'name': name})
        try:
            text = (root / log).read_text(encoding='utf-8', errors='replace')
        except OSError:
            continue
        for start, end, title in index(text):
            size = end - start + 1
            if PHASE.match(title) and size > limit:
                said.append('log budget: {} [L{}-{}] "{}" has {} lines (budget {}): keep R→test lines, deviations '
                            'with their reason, decisions, open items, notes for the next phase'.format(
                                log, start, end, ' '.join(title.split()), size, limit))
    return said
