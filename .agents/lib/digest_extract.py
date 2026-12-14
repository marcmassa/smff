"""The deterministic digest of one progress log: the rules, no I/O (that is digest.py); stdlib only.

The digest is a map of the log: every heading, with the line range of its section, and under it
what later agents act on. Kept text is compacted with the largest item cap in LEVELS that fits
the budget; values are never cut, and a kept item is never dropped to fit. Markdown reading and
compacting: digest_md.py; the R<n> -> test map: digest_trace.py. Rules: docs/context-digest.md.
"""
import re

from digest_md import NEVER, SPAN, blocks, compact, sections, sentences, tidy
from digest_trace import PATH, Trace, is_trace_item, is_trace_table

LEVELS = (520, 420, 340, 280, 230, 190, 160)  # item caps tried in turn; 160 still holds a sentence
KINDS = ('trace', 'review', 'deviation', 'decision', 'open', 'next')  # a section's kind, by precedence
LABEL = re.compile(r'^[^`]{2,80}:$')
META = re.compile(r'^\**[\w ]{2,30}\**:\s+\S.*`')
REVIEWED = re.compile(r'round|ronda|finding|hallazgo|fix|correcc|verdict|veredicto|reviewer|revisor|'
                      r'(?:review|revisi[oó]n)\W*(?:\(|:|$)', re.I)  # a review heading, not a domain noun


def _plan(text, markers):
    """Classify every block once: (kind, line, data, section kind, label kind, superseded).

    A heading's data is (level, title, last line of its section).
    """
    found, stack, plan = blocks(text), [], []
    ends = sections(text, found)
    nexts = [i for i, (kind, _, data) in enumerate(found) if kind == 'heading' and data[0] > 1
             and markers['next'].search(data[1]) and not markers['trace'].search(data[1])]
    dropped_until, label = None, None
    for index, (kind, line, data) in enumerate(found):
        if kind == 'heading':
            level, title = data
            data = (level, title, ends[line])
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, {name for name in KINDS if level > 1 and markers[name].search(title)
                                  and (name != 'review' or REVIEWED.search(title))}))
            label = None
            if dropped_until is not None and level <= dropped_until:
                dropped_until = None
            if index in nexts[:-1]:  # notes for a next step that later sections already took
                dropped_until = level
        flags = set().union(*[item[1] for item in stack]) if stack else set()
        section = next((name for name in KINDS if name in flags), 'other')
        if kind == 'para' and LABEL.match(tidy(data)):
            label = next((name for name in ('deviation', 'decision', 'open', 'next', 'review')
                          if markers[name].search(data)), section)
        plan.append((kind, line, data, section, label or section, dropped_until is not None))
    return plan


def _category(text, section, markers):
    """open (kept longest), keep, fixed (one line), loc (paths) or None (dropped)."""
    meta, spans, text = META.match(text), SPAN.findall(text), SPAN.sub(' ', text)  # no marker inside a name
    if section == 'open' or any(markers[name].search(text) for name in ('verdict', 'answer', 'open', 'unfixed')):
        return 'open'
    if section == 'review':
        return 'fixed'
    if section in ('deviation', 'decision', 'next') or markers['deviation'].search(text) \
            or markers['decision'].search(text):
        return 'keep'
    if any(PATH.match(span) for span in spans) or meta:
        return 'loc'
    return None


def _render(plan, cap, markers):
    prefer = re.compile('|'.join(markers[name].pattern for name in ('reason', 'open', 'unfixed', 'decision',
                                                                       'deviation', 'verdict', 'answer')), re.I)
    caps = {'open': int(cap * 1.5), 'keep': cap, 'fixed': min(cap, 200), 'loc': max(140, int(cap * 0.7))}
    pick = lambda what: NEVER if what == 'fixed' else prefer  # what was fixed reads in order
    trace, out, seen, place, preamble, pending, out_text = Trace(), [], set(), None, '', None, ['']
    traced = [i for i, entry in enumerate(plan) if entry[0] == 'heading' and entry[3] == 'trace']

    def emit(text, prefix=''):
        out_text[0] += ' ' + text
        key = re.sub(r'\W+', ' ', text.lower()).strip()
        if key and key not in seen:
            seen.add(key)
            if pending and pending[1] not in seen:
                seen.add(pending[1])
                out.append(pending[0])
            out.append(prefix + text)

    for index, (kind, line, data, section, label, dropped) in enumerate(plan):
        if kind == 'heading':  # every heading stays: the digest is a map of the log
            out += ['', '{} {} [L{}-{}]'.format('#' * data[0], tidy(data[1]), line, data[2])]
            preamble, pending, out_text[0] = '', None, ''
            if traced and index == traced[-1] and (len(traced) == 1 or data[0] <= 2):
                place = len(out)
            continue
        if dropped and (kind not in ('para', 'item')
                        or _category(data[2] if kind == 'item' else data, '', markers) != 'open'):
            continue  # a superseded note stays only when it holds an open item
        preamble += ' ' + data if kind == 'para' else ''  # may name a table's base path
        if kind == 'para' and section == 'trace':
            continue
        if kind == 'table':
            if section == 'trace' and len(data[0]) > 1 or is_trace_table(data):
                trace.table(data, preamble, markers)
                continue
            rows = data[1:] if len(data) > 1 else data
            if label == 'review':
                for row in rows:
                    what = _category(' '.join(row), 'review', markers)
                    emit(tidy(row[0]) + ': ' + compact(row[1] if len(row) > 1 else '', caps[what], pick(what), out_text[0]),
                         '- ')
                continue
            if section == 'trace':
                continue
            cell_cap = max(30, int(cap * 0.3))
            emit('Columns: ' + ' | '.join(tidy(cell) for cell in data[0]))
            for row in rows:
                emit(compact(' | '.join(compact(cell, cell_cap, prefer) for cell in row), cap, prefer), '- ')
            continue
        if kind == 'code':
            if len(data) <= 3 and section != 'other' and data:
                emit('\n'.join(['```'] + [line_[:160] for line_ in data] + ['```']))
            continue
        text = data[2] if kind == 'item' else data
        if kind == 'item' and section in ('trace', 'other') and is_trace_item(tidy(text)):
            trace.item(tidy(text), line)
            continue
        if section == 'trace':
            continue
        if kind == 'para' and LABEL.match(tidy(text)):
            pending = (tidy(text), re.sub(r'\W+', ' ', tidy(text).lower()).strip())
            continue
        what = _category(text, label, markers)
        if what in (None, 'loc') and kind == 'para' and label == 'other':
            wanted = [piece for piece in sentences(tidy(text)) if _category(piece, 'other', markers) not in (None, 'loc')
                      or any(PATH.match(span) for span in SPAN.findall(piece))]
            text, what = ' '.join(wanted), 'loc' if wanted else None
        if what is None or kind == 'para' and (what == 'loc' and label != 'other' or label == 'review' and what != 'open'):
            continue
        prefix = '' if kind == 'para' else ' ' * min(data[0], 4) + ('- ' if data[1] in '-*+' else data[1] + ' ')
        emit(compact(text, caps[what], pick(what), out_text[0]), prefix)
    merged = trace.lines(cap, prefer)
    if merged:
        note = 'Merged from every R<n> ↔ test table and item: each requirement\'s tests, verbatim, by file.'
        if place is None:
            out += ['', '## Traceability R ↔ test (merged)']
            place = len(out)
        out[place:place] = [note] + merged
    return '\n'.join(out).strip() + '\n'


def extract(text, budget, markers):
    """(body, cap used, fits): the largest item cap that fits `budget` bytes, else the smallest.

    `markers`: each group of digest.MARKERS as one compiled, case-insensitive pattern.
    """
    plan = _plan(text, markers)
    for cap in LEVELS:
        body = _render(plan, cap, markers)
        if len(body.encode('utf-8')) <= budget:
            return body, cap, True
    return body, cap, False
