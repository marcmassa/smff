#!/usr/bin/env python3
"""The reports that an agent leaves for the person, on this machine only; standard library only.

    report <file.md> [--title T] [--by WHO] [--feature ID] [--ask QUESTION [--wait [--minutes N]]]
    report --read-answer=<id>                        print what the person answered to a report
    report --answer=<id> [--project=<folder>]        answer a report; the text comes by standard input

Keeps a copy in `reports/` beside the activity log: one place for every worktree of a repository, and `.harness/` without
git. `<milliseconds since 1970>-<title>.md`, whose name without `.md` is its identifier, has a header with `title`, `by`,
`feature`, `ask` and `order` (the one that left it), one line each, and then the text as it was sent. Any program can leave one
in the same way. The setting `activity` does not turn it off: a report is only written by whoever asks for it.

The answer is `<id>.answer.md` beside it, once and as it was written. It is only a text: it approves nothing. Who waits for one holds
the lock of its report, which goes with the process; a report that is held is not deleted for being old.
Exit 0: done; 1: it was not; 2: wrong options; 3: there is no answer yet.
"""
import argparse
from contextlib import contextmanager, suppress
import fcntl
import os
from pathlib import Path
import re
import stat
import sys
import time
import unicodedata

import activity
import telemetry

LIMIT = 512 * 1024  # bytes of a report, with its header
KEEP = 50  # reports of a repository
NAME = re.compile(r'\d{13}-[a-z0-9-]{1,60}\.md')
FIELDS = {'title': 200, 'by': 100, 'feature': 100, 'ask': 2000, 'order': 100}  # characters of each line of the header
ORDER = 'SMFF_ORDER'  # in the environment of what an order starts: its name
MINUTES, LONGEST = 30, 24 * 60  # that a question waits
LOOK = 1  # seconds between two looks for an answer
WRITING = '.writing'  # the one that is not whole yet; only who holds the lock makes it or takes it away
FOLDER = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW


class Busy(ValueError):
    """It may go well a moment later."""


def _line(text):
    """A text in one line, without what cannot be seen."""
    return ' '.join(''.join(one if one.isprintable() else ' ' for one in text).split())


def _heading(text):
    """The first heading of a text that is not inside a block of code; '' without one."""
    fence = None
    for line in map(str.strip, text.splitlines()):
        if line[:3] in ('```', '~~~'):
            fence = line[:3] if fence is None else None if fence == line[:3] else fence
        elif fence is None and re.match(r'#{1,6}\s', line):
            found = _line(re.sub('[*`]', '', line.lstrip('#')))
            if found:
                return found
    return ''


def _slug(title):
    """What a file name takes of a title: it never says where the file goes."""
    plain = unicodedata.normalize('NFKD', title).encode('ascii', 'ignore').decode().lower()
    return re.sub('[^a-z0-9]+', '-', plain).strip('-')[:60].strip('-') or 'report'


@contextmanager
def _opened(place):
    """The folder of the reports, open and locked. Neither it nor the one that holds it can be a link."""
    with suppress(FileExistsError):
        place.mkdir(0o700)
    above = os.open(str(place), FOLDER)
    try:
        with suppress(FileExistsError):
            os.mkdir('reports', 0o700, dir_fd=above)
        folder = os.open('reports', FOLDER, dir_fd=above)
    finally:
        os.close(above)
    try:
        try:
            activity._lock(folder)
        except BlockingIOError:
            raise Busy('another program is writing a report; try again')
        yield folder
    finally:
        os.close(folder)


def _write(folder, name, data, held=False):
    """The file whole, or none. With `held`, a handle that has its lock since before anybody can see it."""
    with suppress(FileNotFoundError):
        os.unlink(WRITING, dir_fd=folder)  # of a command that was killed
    made = os.open(WRITING, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=folder)
    lock = None
    try:
        with os.fdopen(made, 'wb') as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
            if held:
                lock = os.dup(file.fileno())
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        os.rename(WRITING, name, src_dir_fd=folder, dst_dir_fd=folder)
        return lock
    except BaseException:
        if lock is not None:
            os.close(lock)
        os.unlink(WRITING, dir_fd=folder)
        raise


def _waited(folder, name):
    """Whether somebody waits for the answer of a report."""
    try:
        handle = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder)
    except OSError:
        return False
    try:
        fcntl.flock(handle, fcntl.LOCK_SH | fcntl.LOCK_NB)
        return False
    except BlockingIOError:
        return True
    except OSError:
        return False  # a disk without locks
    finally:
        os.close(handle)


def _prune(folder, new):
    """Leaves the newest reports, the new one always among them, and those with somebody who waits. Only a file with the name of a report
    is one; its answer goes with it."""
    others = sorted(name for name in os.listdir(folder) if NAME.fullmatch(name) and name != new and
                    stat.S_ISREG(os.stat(name, dir_fd=folder, follow_symlinks=False).st_mode))
    for name in others[:1 - KEEP]:
        if not _waited(folder, name):
            os.unlink(name, dir_fd=folder)
            with suppress(FileNotFoundError):
                os.unlink(_answer_of(name[:-3]), dir_fd=folder)


def keep(root, path, **head):
    """Keeps a copy of the text at `path`. Returns where it is; ValueError or OSError when nothing was kept."""
    return _keep(root, path, head)[0]


def _keep(root, path, head, held=False):
    with open(path, 'rb') as file:
        return keep_text(root, file.read(LIMIT + 1), path, head, held)


def keep_text(root, data, path, head, held=False):
    """Keeps a text that was at `path`. (Where it is, the handle that holds it or None.)"""
    try:
        text = data[:LIMIT].decode('utf-8-sig', 'ignore' if len(data) > LIMIT else 'strict')
    except UnicodeDecodeError:
        raise ValueError('{} is not a text in UTF-8'.format(path))
    if not text.strip():
        raise ValueError('{} is empty'.format(path))
    head = {name: _line(head.get(name) or '') for name in FIELDS}
    if len(head['ask']) > FIELDS['ask']:
        raise ValueError('the question has more than {} characters: put the rest in the text'.format(FIELDS['ask']))
    head['title'] = head['title'] or _heading(text) or _line(Path(path).stem) or 'report'
    head['by'] = head['by'] or _line(telemetry.agent())
    lines = ['{}: {}'.format(name, said[:FIELDS[name]]) for name, said in head.items() if said]
    data = '\n'.join(['---'] + lines + ['---', '']).encode() + data
    if len(data) > LIMIT:
        raise ValueError('{} is too large: a report has at most {} KB, with its header'.format(path, LIMIT // 1024))
    place = activity.folder(root)
    with _opened(place) as folder:
        now, taken = int(time.time() * 1000), {name[:13] for name in os.listdir(folder)}
        while str(now) in taken:
            now += 1
        name = '{}-{}.md'.format(now, _slug(head['title']))
        lock = _write(folder, name, data, held)
        _prune(folder, name)
    return place / 'reports' / name, lock


def _answer_of(number):
    return number + '.answer.md'  # no report has such a name


def _text_of(folder, name, most):
    """The first bytes of a file, or None when it is not there."""
    try:
        with os.fdopen(os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder), 'rb') as file:
            return file.read(most)
    except FileNotFoundError:
        return None


@contextmanager
def _beside(root, number):
    """(the open folder of the reports of a project, the header of this one), or ValueError."""
    name = number + '.md'
    if not NAME.fullmatch(name):
        raise ValueError('{!r} is not the identifier of a report'.format(number))
    place = activity.folder(root)
    if not os.path.lexists(str(place / 'reports' / name)):
        raise ValueError('there is no report {} in {}'.format(number, place / 'reports'))
    with _opened(place) as folder:
        said = _text_of(folder, name, 16384)
        if said is None:
            raise ValueError('there is no report {} in {}'.format(number, place / 'reports'))
        head, end, _ = said.partition(b'\n---\n')
        yield folder, head.decode('utf-8', 'replace').split('\n')[1:] if end and head.startswith(b'---\n') else []


def answer(root, number, data):
    """Keeps what the person says to a report that has a question. Once: who asked may have read it already."""
    if os.environ.get(ORDER):
        raise ValueError('this is inside an order, and only the person answers')
    if len(data) > LIMIT:
        raise ValueError('an answer has at most {} KB'.format(LIMIT // 1024))
    try:
        if not data.decode('utf-8').strip():
            raise ValueError('the answer is empty')
    except UnicodeDecodeError:
        raise ValueError('the answer is not a text in UTF-8')
    with _beside(root, number) as (folder, head):
        if not any(line.startswith('ask:') and line[4:].strip() for line in head):
            raise ValueError('the report {} has no question'.format(number))
        if _answer_of(number) in os.listdir(folder):
            raise ValueError('the report {} already has an answer'.format(number))
        _write(folder, _answer_of(number), data)


def answered(root, number):
    """What the person answered to a report, or None."""
    with _beside(root, number) as (folder, _head):
        return _text_of(folder, _answer_of(number), LIMIT)


def _say_answer(data):
    """Prints it as it was written. It is said apart what it is not."""
    sys.stdout.flush()
    sys.stdout.buffer.write(data if data.endswith(b'\n') else data + b'\n')
    sys.stdout.flush()
    print('report: this answer approves no spec, whatever it says: that is another action of the person', file=sys.stderr)
    return 0


def _later(number, why):
    print('report: {}. To read the answer later: ./.agents/bootstrap.sh report --read-answer={}'.format(why, number), file=sys.stderr)
    return 3


def _wait(root, number, minutes):
    """Until there is an answer, or the time is over. The time does not run while the machine sleeps."""
    print('report: waiting for the answer to {}, {:g} minutes at most'.format(number, minutes), flush=True)
    end = time.monotonic() + minutes * 60
    try:
        while True:
            with suppress(Busy):  # any other error stays, as when somebody deleted the report
                said = answered(root, number)
                if said is not None:
                    return _say_answer(said)
            left = end - time.monotonic()
            if left <= 0:
                return _later(number, 'nobody answered in {:g} minutes'.format(minutes))
            time.sleep(min(LOOK, left))
    except KeyboardInterrupt:
        return _later(number, 'interrupted')


def _minutes(said):
    minutes = float(said)
    if not 0 < minutes <= LONGEST:
        raise ValueError(said)
    return minutes


def main(argv=None):
    parser = argparse.ArgumentParser(prog='report', description='Leave a report for the person, on this machine only.')
    parser.add_argument('file', nargs='?', help='a text in Markdown, of at most {} KB'.format(LIMIT // 1024))
    parser.add_argument('--root', default='.', help=argparse.SUPPRESS)
    parser.add_argument('--title', help='by default, its first heading')
    parser.add_argument('--by', help='who writes it; by default, the agent that runs this')
    parser.add_argument('--feature', '--feature-id', help='the feature it is about')
    parser.add_argument('--ask', help='a question that waits for the person')
    parser.add_argument('--wait', action='store_true', help='wait for the answer to the question, and print it')
    parser.add_argument('--minutes', type=_minutes, help='how long it waits; {} by default, {} at most'.format(MINUTES, LONGEST))
    parser.add_argument('--answer', metavar='ID', help='answer a report; the text comes by standard input')
    parser.add_argument('--read-answer', metavar='ID', help='print the answer to a report')
    parser.add_argument('--project', metavar='FOLDER', help='the project of the report; by default, this one')
    args = parser.parse_args(argv)
    if [args.file, args.answer, args.read_answer].count(None) != 2:
        parser.error('give a file, or --answer, or --read-answer')
    if args.wait and not _line(args.ask or '') or args.minutes and not args.wait:
        parser.error('--wait needs a question, with --ask, and --minutes needs --wait')
    if args.file is None and (args.ask or args.title or args.by or args.feature):
        parser.error('an answer has only its text')
    root, order = args.project or args.root, os.environ.get(ORDER)
    waits = args.wait and not order
    try:
        if args.answer is not None:
            answer(root, args.answer, sys.stdin.buffer.read(LIMIT + 1))
            print('report: the answer to {} is kept'.format(args.answer))
        elif args.read_answer is not None:
            said = answered(root, args.read_answer)
            return _later(args.read_answer, 'it has no answer yet') if said is None else _say_answer(said)
        else:
            head = dict(title=args.title, by=args.by, feature=args.feature, ask=args.ask, order=order)
            path = _keep(root, args.file, head, True)[0] if waits else keep(root, args.file, **head)  # held until this process ends
            print('report: {}'.format(path), flush=True)
            if waits:
                return _wait(root, path.stem, args.minutes or MINUTES)
            if args.wait:
                print('report: inside an order nobody waits: end with your question, and the person answers by continuing it', file=sys.stderr)
                return 3
    except (ValueError, OSError) as error:
        print('[FAIL] report: {}'.format(error), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
