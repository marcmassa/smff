"""The R<n> -> test map of a digest: every requirement-to-test table and item of a log, merged into
one line per requirement that names its tests verbatim; standard library only."""
import re

from digest_md import SPAN, tidy, compact

PATH = re.compile(r'^[\w.@{}*-]*[\w}*-](?:/[\w.@{}*,-]+)+/?$|^[\w-]+\.[a-z]{1,5}$')
CODE = re.compile(r'^(?:[\w.@{},-]+/)*[\w@-][\w.@-]*\.(?:rs|py|[jt]sx?|mjs|go|java|kts?|rb|php|cs|[ch]|cpp|swift|exs?|'
                  r'sh|sql|ya?ml|json|toml|feature|md)$')  # a file a test can live in
TEST = re.compile(r'^[a-z_][a-z0-9_]*(?:\.\.\.|…)?$')
REQ = re.compile(r'\bR(\d+)(?:\s*[–-]\s*R?(\d+))?\b')
HEAD = re.compile(r'^\W*R\d+(?:\s*[,–-]\s*R?\d+)*[^`]{0,40}?(?:→|->|↔|:)')
BASE = re.compile(r'(?:relative to|relativ[oa]s? a)\s+`([^`]+)`', re.I)
SAME = re.compile(r'^\W*(?:same|ídem|idem|igual)\b', re.I)


def requirements(text):
    numbers = []
    for first, last in REQ.findall(text):
        first, last = int(first), int(last or first)
        numbers += range(first, last + 1) if last - first < 50 else [first]
    return numbers


def names(numbers):
    """R1–R3, R7: a run of three or more as a range."""
    runs = []
    for n in numbers:
        if runs and n == runs[-1][1] + 1:
            runs[-1][1] = n
        else:
            runs.append([n, n])
    return ', '.join('R{}–R{}'.format(a, b) if b - a > 1 else ', '.join('R%d' % n for n in range(a, b + 1)) for a, b in runs)


def _file(path, base):
    path = path.rstrip('/')
    inner = path.split('/')[0] in ('src', 'tests', 'test', 'benches', 'lib', 'migrations') or '/' not in path
    return base.rstrip('/') + '/' + path if base and inner and not path.startswith(base) else path


def is_trace_table(rows):
    """A table whose first column holds requirements: a header like `R` or `Req…`, rows starting R<n>."""
    return len(rows[0]) > 1 and bool(re.match(r'\W*(?:R(?:<n>)?\W*$|req)', rows[0][0], re.I)) \
        and any(REQ.match(row[0].strip('* ')) for row in rows[1:])


def is_trace_item(text):
    return bool(HEAD.match(text)) and any('::' in span or TEST.match(span) and '_' in span for span in SPAN.findall(text))


class Trace:
    """Every R<n> <-> test row and item of a log, merged per requirement."""

    def __init__(self):
        self.rows, self.header = {}, None

    def add(self, numbers, pairs, files, note, tags, line):
        for number in numbers:
            row = self.rows.setdefault(number, {'pairs': {}, 'files': set(), 'note': '', 'tags': [], 'lines': []})
            row['pairs'].update((pair, None) for pair in pairs if number in self.owners(pair[1], numbers))
            row['files'] |= files
            row['note'] = '' if pairs or row['pairs'] else note or row['note']
            row['tags'] += [tag for tag in tags if tag not in row['tags']]
            row['lines'] += [line] if line not in row['lines'] else []

    @staticmethod
    def owners(test, numbers):
        """The requirements of a row a test belongs to: those its name starts with (`r1_r39_…`), else all."""
        named = [int(n) for n in re.findall(r'(?:^|_)r(\d+)(?=_)', re.match(r'(?:r\d+_)*', test).group(0))]
        return [n for n in numbers if n in named] or numbers

    @staticmethod
    def spans(text, default, base):
        """([(file, test)], {files}) named in `text`; a bare test belongs to the file named before it."""
        pairs, files, current = [], set(), default
        for span in SPAN.findall(text):
            left, sep, name = span.partition('::')
            if sep and (PATH.match(left) or not left) and TEST.match(name):
                current = _file(left, base) if left else current
                pairs.append((current or '', name))
            elif TEST.match(span) and '_' in span:
                pairs.append((current or '', span))
            elif CODE.match(span):
                beside = '/' not in span and current and '/' in current and span.rpartition('.')[2] == current.rpartition('.')[2]
                current = current.rpartition('/')[0] + '/' + span if beside else _file(span, base)
                files.add(current)
        return pairs, files

    def table(self, rows, preamble, markers):
        if REQ.match(rows[0][0].strip('* ')):  # no header row: the previous table's columns
            header = self.header or ['r', 'tests', 'file'][:len(rows[0])]
        else:
            header, rows = [cell.lower() for cell in rows[0]], rows[1:]
            self.header = header
        tests_at = next((i for i, cell in enumerate(header) if re.search(r'test|prueba', cell)), 1)
        file_at = next((i for i, cell in enumerate(header) if re.search(r'^(?:file|archivo|fichero|where)', cell)), None)
        base = (BASE.search(preamble) or [None, None])[1]
        default = next((_file(left, base) for left, _, name in (span.partition('::') for span in SPAN.findall(preamble))
                        if PATH.match(left) and name), None)
        previous = None
        for row in rows:
            numbers = requirements(row[0]) if row else []
            if not numbers or len(row) <= tests_at:
                continue
            here = default
            if file_at is not None and file_at < len(row):
                named = [_file(span, base) for span in SPAN.findall(row[file_at]) if CODE.match(span)]
                here = previous if SAME.match(row[file_at]) else (named or [default])[0]
                previous = here or previous
            pairs, files = self.spans(row[tests_at], here, base)
            tags = [tidy(tag) for tag in re.findall(r'\(([^()]{2,40})\)', row[0]) if markers['review'].search(tag)]
            self.add(numbers, pairs, files, tidy(row[tests_at]), tags, getattr(row, 'line', 0))

    def item(self, text, line):
        head = HEAD.match(text)
        pairs, files = self.spans(text[head.end():], None, None)
        self.add(requirements(text[:head.end()]), pairs, files, '', [], line)

    def _full(self):
        """{short path: the one full path written elsewhere that ends with it}."""
        known = {path for row in self.rows.values() for path in row['files'] | {f for f, _ in row['pairs']} if path}
        full = {}
        for path in known:
            longer = [other for other in known if other.endswith('/' + path)]
            if len(longer) == 1:
                full[path] = longer[0]
        return full

    def lines(self, cap, prefer):
        """One line per requirement: its tests verbatim, by file, its own (`r<n>_…`) first; a list longer
        than the cap ends with the count and the lines of the log where it is whole."""
        full, out, shown_at_most = self._full(), [], max(2, cap // 80)
        for number in sorted(self.rows):
            row = self.rows[number]
            pairs = list(dict.fromkeys((full.get(path, path), test) for path, test in row['pairs']))
            whole = {test for _, test in pairs}
            pairs = [(p, t) for p, t in pairs if not any(q != p and t == u and (not p or q.endswith('/' + p))
                                                        for q, u in pairs)]  # the fullest path of a test stays
            pairs = [pair for pair in pairs if not (
                pair[1][-1] in '.…' and any(o != pair[1] and o.startswith(pair[1].rstrip('.…')) for o in whole))]
            if not pairs:
                continue
            mine = lambda test: 0 if test.startswith('r%d_' % number) else 1 if re.match(r'(?:r\d+_)*r%d_' % number, test) else 2
            pairs.sort(key=lambda pair: (mine(pair[1]), '/' not in pair[0]))  # stable: then as the log lists them
            by_file = {}
            for path, test in pairs[:shown_at_most]:
                by_file.setdefault(path, []).append(test)
            parts = [('`{}`: '.format(path) if path else '') + ', '.join('`{}`'.format(t) for t in tests)
                     for path, tests in by_file.items()]
            more = ' … +{} more, all at {}'.format(len(pairs) - shown_at_most, ', '.join(
                'L%d' % line for line in row['lines'][-2:])) if len(pairs) > shown_at_most else ''
            out.append('- R{}: {}{}'.format(number, '; '.join(parts), more))
        tested = [number for number in sorted(self.rows) if self.rows[number]['pairs']]
        out.append('- With named tests: {} ({}).'.format(len(tested), names(tested)))
        for number in sorted(self.rows):
            if not self.rows[number]['pairs']:
                note = self.rows[number]['note'].lstrip('—–-: ') or 'none given'
                out.append('- R{}: no test name — {} (L{})'.format(number, compact(note, int(cap * 0.6), prefer),
                                                                   self.rows[number]['lines'][-1]))
        tags = ['R{} ({})'.format(number, ', '.join(self.rows[number]['tags'][:6])) for number in sorted(self.rows)
                if self.rows[number]['tags']]
        if tags:
            out.append('- Tests tagged in the R column: ' + '; '.join(tags) + '.')
        return out
