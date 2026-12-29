"""Reads the files of a project for the panel, and changes none.

A project is not trusted: a file has a limit, no pipe nor link that leaves the project is opened, and long lines are cut. What
cannot be read becomes a problem in `Notes`, never a guess.
"""
from collections import Counter
from datetime import datetime
import fcntl
import json
import os
import re
import stat
import time

import events
from panel_git import clean

LIST, TEXT, LOG = 8000000, 1000000, 4000000  # bytes of a JSON file, of a text and, from its end, of a log
ENTRIES, LINE = 5000, 600  # what a list or a folder can hold; characters of a line of a text
MANIFEST = '.agents/agentic.json'
LOGS = ('activity.jsonl', 'tests.jsonl')
WAIT = 2  # seconds for a program that is writing the log
_LAST = {}  # path of a log -> its whole lines the last time, their events and what was skipped


BLANK = '\u115f\u1160\u2800\u3164\uffa0\U0001d159'  # letters and signs that are drawn as nothing
MARKS = re.compile('[\u034f\u17b4\u17b5\u180b-\u180f\ufe00-\ufe0f\ufff9-\ufffb\U0001bca0-\U0001bca3\U0001d173-\U0001d17a\U000e0080-\U000e0fff]')  # that nobody sees either

_EMOJI = '[\xa9\xae\u203c\u2049\u2122\u2139\u2190-\u21ff\u2300-\u23ff\u24c2\u25a0-\u27bf\u2900-\u297f\u2b00-\u2bff\u3030\u303d\u3297\u3299\U0001f000-\U0001faff]\ufe0f?'
_FLAGS = '|'.join(''.join(chr(0xe0000 + ord(one)) for one in name) for name in ('gbeng', 'gbsct', 'gbwls'))  # no other: tags can hide a whole text
SEEN = re.compile('(\U0001f3f4(?:{1})\U000e007f|{0}(?:\u200d{0})*|[0-9#*]\ufe0f\u20e3|[\xa0\u202f])'.format(_EMOJI, _FLAGS))


class Busy(OSError):
    """Another program is writing: the same will be readable in a moment."""


def why(error, limit=200):
    said = getattr(error, 'strerror', None) or str(error) or type(error).__name__
    return clean(' '.join(said.split()), limit)


def visible(text, lines=False):
    """A text of a project with a sign in the place of each character that is not seen or that changes how the rest is shown. A tab stays;
    the end of a line too, with `lines`."""
    if text.isascii() and text.isprintable():
        return text
    return ''.join(one if one == '\t' or one == '\n' and lines or one.isprintable() and one not in BLANK and not MARKS.match(one) else
                   chr(0x2400 + ord(one)) if one < ' ' else '\u2421' if one == '\x7f' else '<U+{:04X}>'.format(ord(one)) for one in text)


def readable(text):
    """`visible`, for what a person or an agent writes: the characters that join an emoji, and the spaces that break no line, stay."""
    return ''.join(part if at % 2 else visible(part, True) for at, part in enumerate(SEEN.split(text)))


def unseen(text):
    """How many characters `readable` gives with their number."""
    return sum(visible(one, True) != one for part in SEEN.split(text)[::2] for one in part)


NOT = re.compile(r"\b(?:not?|nothing|nobody|never|avoid|without|nada|nadie|nunca|evita|ni|sin)\b|n['’]t\b", re.I)


def parted(texts):
    """{a text: what it says from where it parts from the one that begins most like it}, of those that begin as another. A sentence that said
    no before that is whole: without it, it would say the contrary."""
    all_, found = sorted(set(texts)), {}
    for index, one in enumerate(all_):
        at = max([len(os.path.commonprefix([one, other])) for other in all_[max(0, index - 1):index + 2] if other != one] or [0])
        near = one[at:at + 1].isalnum() and re.search(r'[ \n]([^\n.:?!]{0,24})$', one[:at])
        cut = near.start(1) if near else at
        before = re.split(r'[.:?!]\s|\n', one[:cut])[-1]
        said = one[cut - len(before) * bool(NOT.search(before)):].lstrip(' \n#.,:;-')
        if said and (at > 30 or '\n' in one[:at]):
            found[one] = '…' * (one[:-len(said)].rstrip(' #-')[-1:] not in '.:?!\n') + said.split('\n')[0]
    return found


class Notes:
    """What could not be read, and whether it is worth to read again without a change."""

    def __init__(self):
        self.problems, self.retry = [], False

    def add(self, code, where, why):
        self.problems.append({'code': code, 'where': clean(str(where), 500), 'why': why})

    def attempt(self, code, where, work, *args, default=None):
        """What `work` gives. What is not there gives `default` and is not a problem; what cannot be read is one."""
        try:
            return work(*args)
        except FileNotFoundError:
            pass
        except Exception as error:  # noqa: BLE001 - one project, or one file of it, never hides the rest
            self.retry = self.retry or isinstance(error, (Busy, TimeoutError))
            self.add(code, where, why(error))
        return default


def inside(path, folders):
    """Where a path leads, in one of the folders of the project; ValueError when a link takes it out of them."""
    real = os.path.realpath(path)
    if not any(real == folder or real.startswith(folder + os.sep) for folder in folders):
        raise ValueError('it is a link that leaves the project')
    return real


def _open(path, folders):
    """A regular file, to read it. Neither a pipe nor a device is waited for."""
    opened = os.open(inside(path, folders), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    if stat.S_ISREG(os.fstat(opened).st_mode):
        return os.fdopen(opened, 'rb')
    os.close(opened)
    raise ValueError('it is not a file')


def read_bytes(path, limit, folders):
    with _open(path, folders) as file:
        said = file.read(limit + 1)
    if len(said) > limit:
        raise ValueError('it is larger than {:g} MB'.format(limit / 1000000))
    return said


def load(path, folders):
    said = read_bytes(path, LIST, folders)
    try:
        return json.loads(said)
    except (ValueError, RecursionError):
        raise ValueError('it is not valid JSON')


def object_of(text):
    """The object that a text in JSON is, or None."""
    try:
        said = json.loads(text)
    except (ValueError, RecursionError):
        return None
    return said if isinstance(said, dict) else None


def text_of(path, folders):
    """A text with its lines cut and without repeated spaces, so that no line takes long to look at."""
    said = read_bytes(path, TEXT, folders).decode('utf-8', 'replace')
    return '\n'.join([' '.join(line[:LINE].split()) for line in said.splitlines()])


def entries(folder, name, folders):
    """{name: path} of what a folder of a worktree holds."""
    found = {}
    with os.scandir(inside(os.path.join(folder, name), folders)) as entries:
        for entry in entries:
            if len(found) == ENTRIES:
                raise ValueError('it has more than {} entries'.format(ENTRIES))
            found[entry.name] = entry.path
    return found


def mark(path):
    try:
        said = os.stat(path)
        return said.st_ino, said.st_size, said.st_mtime_ns, said.st_ctime_ns
    except (OSError, ValueError):
        return None


def word(value, limit=200):
    if type(value) is int:
        value = str(value) if abs(value) < 10 ** 15 else None
    value = clean(value, limit).strip() if isinstance(value, str) else ''
    return ' '.join(value.split()) or None


def moment(said):
    try:
        at = datetime.fromisoformat(said.replace('Z', '+00:00'))
        return int(at.timestamp()) if at.tzinfo and at.year >= 1970 else None
    except (AttributeError, TypeError, ValueError, OverflowError):
        return None


def _event(line):
    """(a line of the log, None), or (None, why it is skipped). It has every field of its event in the table of events.py:
    None is for one that is missing or is not what the table says."""
    said = object_of(line)
    if said is None or type(said.get('v')) is not int:
        return None, 'lines'
    if said['v'] != 1:
        return None, 'versions'
    name, at = said.get('event'), moment(said.get('at'))
    if not isinstance(name, str) or at is None:
        return None, 'lines'
    if name not in events.KNOWN:
        return None, 'events'
    found = dict.fromkeys(events.KNOWN[name])
    found.update({'feature': None}, **events._known(name, said))
    agent, worktree = said.get('agent'), said.get('worktree')
    found.update(at=at, event=name, agent=agent if events.KINDS['word'](agent) else 'unknown',
                 worktree=worktree if events.KINDS['name'](worktree) else None)
    if 'since' in found:
        found['since'] = moment(found['since'])
    return found, None


def turn(file, kind, seconds, late):
    """Waits for a lock, and says `late` when it is. A file system without locks goes on."""
    end = time.monotonic() + seconds
    while True:
        try:
            return fcntl.flock(file, kind | fcntl.LOCK_NB)
        except BlockingIOError:
            if time.monotonic() > end:
                raise Busy(late)
            time.sleep(0.01)
        except OSError:
            return None


def _log(path, folders):
    """The newest lines of a log, under its shared lock: a writer cuts the file in place."""
    with _open(path, folders) as log:
        turn(log, fcntl.LOCK_SH, WAIT, 'another program is writing in it')
        start = max(0, os.fstat(log.fileno()).st_size - LOG)
        log.seek(start)
        said = log.read(LOG)
    return said.partition(b'\n')[2] if start else said


def _lines(path, said):
    """The events of a log and its skipped lines by the reason. What it had the last time is not looked at again."""
    before, found, skipped = _LAST.get(path, (b'', (), Counter()))
    if not said.startswith(before):
        before, found, skipped = b'', (), Counter()
    found, skipped, whole = list(found), Counter(skipped), said.rfind(b'\n') + 1
    for number, part in enumerate((said[len(before):whole], said[whole:])):
        if number:  # a line that its writer has not finished, perhaps
            _LAST[path] = said[:whole], tuple(found), Counter(skipped)
        for line in filter(bytes.strip, part.split(b'\n')):
            event, why = _event(line)
            if event:
                found.append(event)
            else:
                skipped[why] += 1
    return sorted(found, key=lambda event: event['at']), skipped


def events_of(folder, notes):
    """The events and the results of the tests in the log of a repository, from the oldest; and how many lines were skipped,
    by the reason: `lines` that are not of the format, and `events` and `versions` that are not known."""
    paths = [os.path.join(folder, name) for name in LOGS]
    (told, first), (tests, second) = [
        _lines(path, notes.attempt('log', path, _log, path, [os.path.realpath(folder)], default=b'')) for path in paths]
    return told, tests, {why: (first + second)[why] for why in ('lines', 'events', 'versions')}
