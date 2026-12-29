"""The documents of the panel: the reports that agents left beside a log, and the texts of a feature, with
the limits and the rule of the links of panel_files.py."""
import hashlib
import os
import re

from approval import spec_digest, task_structure_digest
from panel_files import BLANK, MARKS, SEEN, TEXT, Notes, _open, entries, read_bytes, word
from panel_git import HIDDEN, clean
from panel_open import _held
from panel_read import folders_of

REPORT, HEAD, KEPT = 512 * 1024, 16384, 50  # bytes of a report and of its header; reports of a repository
NAME = re.compile(r'(\d{13})-([a-z0-9-]{1,60})\.md')
FIELDS = {'title': 200, 'by': 100, 'feature': 100, 'ask': 2000, 'order': 100}  # characters
TEXTS = ('requirements', 'design', 'tasks')


def _head(said):
    """({field: text or None}, where the text begins). A header that is broken, or of another thing, is text."""
    found, end = {}, said.find(b'\n---\n', 0, HEAD)
    if said.startswith(b'---\n') and end > 0:
        for line in said[4:end].decode('utf-8', 'replace').split('\n'):
            name, colon, value = line.partition(':')
            if colon and name in FIELDS:
                found.setdefault(name, word(value, FIELDS[name]))
    return dict(dict.fromkeys(FIELDS), **found), end + 5 if found else 0


def _headed(path, home):
    with _open(path, home) as file:
        return _head(file.read(HEAD))[0]


def _answer(path):
    return path[:-3] + '.answer.md'


def reports(folder, notes):
    """[{id, at, title, by, feature, ask, order, waits, answered, path}] beside the log of a project, the newest first: 50, and any other whose
    answer somebody `waits` for. `answered`: the person wrote an answer; `order`: the one that left it."""
    if folder is None:
        return []
    home, found = [os.path.realpath(folder)], []
    held = notes.attempt('reports', os.path.join(folder, 'reports'), entries, folder, 'reports', home, default={})
    names = [name for name in sorted(held, reverse=True) if NAME.fullmatch(name) and not os.path.islink(held[name])]
    for number, name in enumerate(names):
        waits = _held(held[name])
        if number >= KEPT and not waits:
            continue
        said = notes.attempt('reports', held[name], _headed, held[name], home)
        if said:
            at, title = NAME.fullmatch(name).groups()
            found.append(dict(said, id=hashlib.sha256(os.fsencode(held[name])).hexdigest()[:24], at=int(at) // 1000,
                              title=said['title'] or title.replace('-', ' '), path=held[name], waits=waits, answered=_answer(name) in held))
    return found


def _plain(said):
    return said.decode('utf-8', 'replace').replace('\r\n', '\n').replace('\r', '\n').expandtabs(4)


def _shown(said):
    text = _plain(said)
    return clean(text, len(text), lines=True)


def _hidden(text):
    """How many characters nobody sees, but for those that join an emoji. A wide or a thin space is seen: it is a space."""
    rest = ''.join(SEEN.split(text)[::2])
    return len(HIDDEN.findall(rest)) + len(MARKS.findall(rest)) + sum(map(rest.count, BLANK))


def answer(path):
    """What the person answered to a report, or None."""
    return report(_answer(path), whole=True)


def report(path, whole=False):
    """The text of a report, or None when it can no longer be read. `whole`: with what looks like a header, which an answer does not have."""
    try:
        said = read_bytes(path, REPORT, [os.path.dirname(path)])
    except (OSError, ValueError):
        return None
    return _shown(said if whole else said[_head(said)[1]:])


def spec(raw, key):
    """{texts {name: text or None}, problems} of a feature, from the worktree that `read` found; or None. With the `digest` of an
    approval of these texts, that of the `tasks`, both None if one is missing, and how many characters of the first two are `hidden`."""
    item = next((item for item in raw['features'] if item['key'] == key and item['spec']), None)
    if item is None:
        return None
    notes, folders, bytes_ = Notes(), folders_of(raw['worktrees']), {}
    for name in TEXTS:
        path = os.path.join(item['spec_in'], item['spec'], name + '.md')
        bytes_[name] = notes.attempt('spec', path, read_bytes, path, TEXT, folders)
    whole = None not in bytes_.values()
    return {'texts': {name: None if said is None else _shown(said) for name, said in bytes_.items()}, 'problems': notes.problems,
            'digest': spec_digest(bytes_['requirements'], bytes_['design']) if whole else None, 'tasks': task_structure_digest(bytes_['tasks']) if whole else None,
            'hidden': sum(_hidden(_plain(bytes_[name])) for name in ('requirements', 'design') if bytes_[name])}
