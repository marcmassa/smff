"""Reading and compacting the Markdown of a progress log, for the digest; standard library only.

`blocks` splits a log into headings, items, paragraphs, tables and code. `compact` shortens a
kept item to its first sentence and the sentences worth most, and keeps the values of the rest
(code spans, numbers with units, short quotes) verbatim: it trims prose, never values.
"""
import re

HEADING = re.compile(r'^(#{1,6})\s+(.*?)\s*#*\s*$')
ITEM = re.compile(r'^(\s*)([-*+]|\d+[.)])\s+(.*)$')
FENCE = re.compile(r'^\s*(?:```|~~~)')
ROW = re.compile(r'^\s*\|')
RULE = re.compile(r'^\s*\|?\s*:?-{3,}')
SPAN = re.compile(r'`([^`]+)`')
UNIT = r'(?:\s?(?:ms|µs|ns|s|min|h|KiB|MiB|GiB|KB|MB|GB|B|bytes?|%|×|x)(?![\w-]))?'
VALUE = re.compile(r'`[^`]+`|"[^"\n]{1,60}"|(?<![\w.-])\d[\d,._]*\d' + UNIT + r'|(?<![\w.-])\d(?:\s?(?:ms|s|min|h|KiB|MiB|'
                   r'GiB|KB|MB|GB|B|bytes?|%|×)(?![\w-])|%)')
NEVER = re.compile(r'(?!)')


class Row(list):
    """The cells of one table row, and `line`, where it is in the log."""


def _cells(line):
    return [cell.strip().replace('\x01', '|') for cell in line.strip().replace('\\|', '\x01').strip('|').split('|')]


def blocks(text):
    """[(kind, line, data)] of heading, item, para, table and code blocks; line counts from 1."""
    lines, found, index = text.splitlines(), [], 0
    plain = lambda line: line.strip() and not any(rx.match(line) for rx in (ITEM, HEADING, ROW, FENCE))
    while index < len(lines):
        line, start = lines[index], index + 1
        if not line.strip():
            index += 1
        elif FENCE.match(line):
            end = index + 1
            while end < len(lines) and not FENCE.match(lines[end]):
                end += 1
            found.append(('code', start, lines[index + 1:end]))
            index = end + 1
        elif HEADING.match(line):
            match = HEADING.match(line)
            found.append(('heading', start, (len(match.group(1)), match.group(2))))
            index += 1
        elif ROW.match(line):
            rows = []
            while index < len(lines) and ROW.match(lines[index]):
                if not RULE.match(lines[index]):
                    rows.append(Row(_cells(lines[index])))
                    rows[-1].line = index + 1
                index += 1
            found.append(('table', start, rows))
        else:
            match, end = ITEM.match(line), index + 1
            while end < len(lines) and plain(lines[end]):
                end += 1
            body = ' '.join(part.strip() for part in [match.group(3) if match else line] + lines[index + 1:end])
            found.append(('item', start, (len(match.group(1)), match.group(2), body)) if match else ('para', start, body))
            index = end
    return found


def sections(text, found):
    """{line of a heading: last line of its section}, subsections included, trailing blank lines left out."""
    lines, ends, heads = text.splitlines(), {}, [(line, data[0]) for kind, line, data in found if kind == 'heading']
    for position, (start, level) in enumerate(heads):
        end = next((line - 1 for line, other in heads[position + 1:] if other <= level), len(lines))
        while end > start and not lines[end - 1].strip():
            end -= 1
        ends[start] = end
    return ends


def tidy(text):
    text = re.sub(r'<br\s*/?>', '; ', text)
    return ' '.join(re.sub(r'(\*\*|__)', '', text).split())


def values(text, present=''):
    """The values of `text`, in order and once each, that `present` does not already hold."""
    found = []
    for match in VALUE.finditer(text):
        value = match.group(0)
        if value not in found and value not in present:
            found.append(value)
    return found


def _clip(text, cap):
    """(the words of `text` that fit `cap`, the rest)."""
    out, words = '', re.findall(r'`[^`]*`\S*|\S+', text)
    for count, word in enumerate(words):
        if out and len(out) + len(word) + 2 > cap:
            return out, ' '.join(words[count:])
        out = (out + ' ' + word).strip()
    return out, ''


def sentences(text):
    """Sentences of `text`, split only outside code spans, parentheses and quotes."""
    out, start, depth, quoted = [], 0, 0, False
    hidden = SPAN.sub(lambda match: '\x00' * len(match.group(0)), text)
    for index, char in enumerate(hidden):
        depth += (char in '([{') - (char in ')]}') if not quoted else 0
        quoted = not quoted if char == '"' else quoted
        if char in '.!?' and depth <= 0 and not quoted and hidden[index + 1:index + 2] == ' ' \
                and re.match(r'[A-Z0-9\x00(¿¡]', hidden[index + 2:index + 3]):
            out.append(text[start:index + 1])
            start = index + 2
    return out + [text[start:]] if text[start:].strip() else out


def compact(text, cap, prefer, known=''):
    """The first sentence, then the sentences `prefer` matches, then the rest, in order, within `cap`
    characters of prose; each cut is ` … ` followed by the values it held that `known` (the text of
    the section so far) does not: prose is cut, values never."""
    text = tidy(text)
    if len(text) <= cap:
        return text
    pieces = sentences(text)
    if len(pieces[0]) >= cap - 2:
        head, rest = _clip(pieces[0], cap)
        pieces = [head] + ([rest] if rest else []) + pieces[1:]
    chosen, size = {0}, len(pieces[0])
    order = [i for i in range(1, len(pieces)) if prefer.search(pieces[i])]
    for index in order + [i for i in range(1, len(pieces)) if i not in order]:
        if size + len(pieces[index]) + 3 <= cap:
            chosen.add(index)
            size += len(pieces[index]) + 1
    kept = ' '.join(pieces[i] for i in chosen) + known
    out, gap = [], []
    for index, piece in enumerate(pieces + ['']):
        if index in chosen or index == len(pieces):
            if gap:
                held = values(' '.join(gap), kept)
                out.append('… ' + ', '.join(held) + ' …' if held else '…')
                kept += ' '.join(held)
                gap = []
            out.append(piece)
        else:
            gap.append(piece)
    return ' '.join(part for part in out if part).replace('… …', '…')
