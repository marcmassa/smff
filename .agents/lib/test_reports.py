"""What the tests of a run gave, in the activity log: one line for each suite; standard library only.

The project says where its reports are, in JUnit format, with globs from its root:
`"checks": {"test_reports": ["target/nextest/*/junit.xml"]}` in the manifest. When check.sh ends it runs this file with the
moment when it started, in nanoseconds, and only the reports written after it are of the run. It prints one line with
what was recorded and what was left out, and always exits 0.

A report is not trusted. It is read as a stream, with limits of size, depth and time; one with a document type is
refused before its first entity, so nothing is expanded and nothing is fetched. No link is followed. Only the names of
suites and tests are kept, without the folder of the project or of the person.
"""
import argparse
from collections import Counter
import fnmatch
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import sys
import time
from xml.parsers import expat

import activity
import events
import git_state

SIZE = 20 * 10 ** 6  # bytes of a report
FILES = 5000  # reports of a run; some tools write one for each class
SUITES = 100  # lines of a run, or a few runs would fill the log
SECONDS = 5  # to look for the reports, and as many to read them
STEP = 1 << 20  # bytes given to the parser at once
DEEPEST, MOST = 100, 10000  # nested elements; different names of elements, or suites
NOT_RUN = ('notrun', 'disabled', 'skipped')  # `status` in the reports of GoogleTest and CTest
UNREADABLE = 'not readable as JUnit'


class Late(Exception):
    """The time to read is over."""


def declared(root):
    """The globs of the project at `root`, [] when it has none; ValueError for anything else."""
    path = Path(root) / '.agents/agentic.json'
    manifest = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
    setting = manifest.get('checks') or {}
    globs = (setting.get('test_reports') or []) if isinstance(setting, dict) else None
    if not isinstance(globs, list) or not all(map(_inside, globs)):
        raise ValueError('checks.test_reports must be a list of paths inside the project')
    return globs


def _inside(glob):
    parts = PurePosixPath(glob).parts if isinstance(glob, str) else ()
    return bool(parts) and parts[0] != '/' and '..' not in parts


class Suite:
    """What is kept of the tests of one name."""

    def __init__(self):
        self.tests = self.failed = self.skipped = self.seconds = 0
        self.slowest, self.failures = [], set()

    def add(self, name, seconds, found):
        """A test, its time or None, and what it holds of `failure`, `error` and `skipped`."""
        failed = bool(found - {'skipped'})
        self.tests += 1
        self.failed += failed
        self.skipped += not failed and 'skipped' in found
        self.seconds += seconds or 0
        self.keep([] if seconds is None or 'skipped' in found else [(name, seconds)], [name] if failed else [])

    def join(self, other):
        for field in ('tests', 'failed', 'skipped', 'seconds'):
            setattr(self, field, getattr(self, field) + getattr(other, field))
        self.keep(other.slowest, other.failures)

    def keep(self, slowest, failures, room=500):
        """Add to both lists, and cut them to what goes in the log when they pass `room`."""
        self.slowest += slowest
        self.failures.update(failures)
        if len(self.slowest) > room:
            self.slowest = sorted(self.slowest, key=lambda pair: (-pair[1], pair[0]))[:10]
        if len(self.failures) > room:
            self.failures = set(sorted(self.failures)[:50])

    def line(self):
        self.keep([], [], room=0)
        return {'tests': self.tests, 'failed': self.failed, 'skipped': self.skipped, 'seconds': round(self.seconds, 3),
                'slowest': [[name, round(seconds, 3)] for name, seconds in self.slowest], 'failures': sorted(self.failures)}


class Names:
    """Names as the log accepts them: one line of up to 200 characters that says nothing of where the project is."""

    def __init__(self, *roots):
        # A path below the home of the person, and out of the project, keeps its last name alone.
        places = [(str(root), '/') for root in roots] + [(os.path.expanduser('~'), r'/(?:[^\s:]*/)?')]
        self.places = re.compile('|'.join(
            re.escape(place) + '(?:' + below + r'|(?![\w.-]))' for place, below in places if len(place) > 1))

    def test(self, text):
        text = self.places.sub('', text)
        if not text.isprintable():
            text = ''.join(char if char.isprintable() else ' ' for char in text)
        text = ' '.join(text.split())
        # Two names that only differ after the cut stay two.
        return text if len(text) <= 200 else text[:187] + '~' + hashlib.sha256(text.encode()).hexdigest()[:12]

    def suite(self, text):
        """The same; some tools name a suite, or a class, with the path of its file."""
        text = self.test(text)
        return text.rsplit('/', 1)[1] if text.startswith('/') and ' ' not in text else text


def _seconds(text):
    """The number in a `time`, also as `1,234.5`; None for what is not one: `nan`, a negative, one out of all measure."""
    text = text or ''
    if not re.fullmatch(r'[\d.,]{1,40}(?:[eE][+-]?\d{1,3})?', text, re.A):
        return None
    try:
        value = float(text.replace(',', '') if '.' in text else text)
    except ValueError:
        return None
    return value if events.KINDS['seconds'](value) else None


class Report:
    """One report. A suite inside another counts in the outer one, as in its own numbers; a test in none has the name
    of the whole report. The numbers come from the tests: in the attributes each tool counts in its own way."""

    def __init__(self, title, names):
        self.title, self.names = names.suite(title) or 'unnamed', names
        self.suites, self.loose, self.depth, self.suite, self.case, self.last = {}, Suite(), 0, None, None, None

    def read(self, data, end):
        """{name: Suite}; an error for what is not a whole JUnit report."""
        parser = expat.ParserCreate()
        parser.StartDoctypeDeclHandler = self.refuse  # an error in a handler stops the parser where it is
        parser.StartElementHandler, parser.EndElementHandler = self.start, self.stop
        for at in range(0, len(data) + 1, STEP):
            if time.monotonic() > end:
                raise Late
            # What the parser holds: a tag that does not end, and each different name.
            if at - parser.CurrentByteIndex > 2 * STEP or max(len(parser.intern), len(self.suites)) > MOST:
                self.refuse()
            parser.Parse(data[at:at + STEP], at + STEP > len(data))
        self.settle()
        self.close(self.title, self.loose)
        return self.suites

    def refuse(self, *_):
        raise ValueError(UNREADABLE)

    def close(self, name, suite):
        if suite.tests:
            self.suites.setdefault(name, Suite()).join(suite)

    def settle(self):
        """Count the last test: pytest can write after it, with its name, the error of what it does when a test ends."""
        if self.last:
            (self.suite[3] if self.suite else self.loose).add(*self.last)
            self.last = None

    def start(self, tag, given):
        self.depth += 1
        if self.depth > DEEPEST or self.depth == 1 and tag not in ('testsuites', 'testsuite'):
            self.refuse()
        if tag == 'testsuites':
            self.title = self.names.suite(given.get('name') or '') or self.title
        elif tag == 'testsuite' and not self.suite:
            self.settle()
            name = self.names.suite(given.get('name') or '') or self.title
            self.suite = self.depth, name, _seconds(given.get('time')), Suite()
        elif tag == 'testcase' and not self.case:
            name, group = self.names.test(given.get('name') or ''), self.names.suite(given.get('classname') or '')
            if group and not name.startswith(group) and not (self.suite and group == self.suite[1]):
                name = self.names.test(group + '::' + name) if name else group
            found = {'skipped'} if given.get('status') in NOT_RUN else set()
            self.case = self.depth, (name or 'unnamed', _seconds(given.get('time')), found)
        elif self.case and self.depth == self.case[0] + 1 and tag in ('failure', 'error', 'skipped'):
            self.case[1][2].add(tag)

    def stop(self, _):
        if self.case and self.depth == self.case[0]:
            case, self.case = self.case[1], None
            if self.last and self.last[0] == case[0] and case[2] == {'error'}:
                self.last[2].add('error')
            else:
                self.settle()
                self.last = case
        elif self.suite and self.depth == self.suite[0]:
            self.settle()
            _, name, seconds, suite = self.suite
            if seconds is not None:
                suite.seconds = seconds
            self.close(name, suite)
            self.suite = None
        self.depth -= 1


def _matches(folder, parts, end, left):
    """The files below `folder` that a glob names, in parts. `**` is any depth, and like `*` it leaves out hidden names."""
    part, rest = parts[0], parts[1:]
    if part == '**':
        yield from _matches(folder, rest or ('*',), end, left)
    try:
        with os.scandir(folder) as entries:
            entries = sorted(entries, key=lambda entry: entry.name)
    except OSError:
        return
    for entry in entries:
        if time.monotonic() > end:
            raise Late
        inside, hidden = entry.is_dir(follow_symlinks=False), entry.name.startswith('.')
        if part == '**':
            if inside and not hidden and entry.name != 'node_modules':
                yield from _matches(entry.path, parts, end, left)
        elif fnmatch.fnmatchcase(entry.name, part) and (part.startswith('.') or not hidden):
            if rest and inside:
                yield from _matches(entry.path, rest, end, left)
            elif not rest and entry.is_file(follow_symlinks=False):
                yield entry
            elif entry.is_symlink() or not rest and not inside:
                left[entry.path] = 'not a plain file'


def _files(root, globs, since, left):
    """The reports of this run, by name. `left` gets the rest: {path: why}."""
    found, end = set(), time.monotonic() + SECONDS
    for glob in globs:
        try:
            for entry in _matches(str(root), PurePosixPath(glob).parts, end, left):
                try:
                    state = entry.stat(follow_symlinks=False)
                except OSError:
                    continue  # it is gone
                # By the time of its content, which a copy can keep. One from the future would be of every run.
                if not since < state.st_mtime_ns <= time.time_ns() + 2 * 10 ** 9:
                    left[entry.path] = 'not of this run'
                elif state.st_size > SIZE:
                    left[entry.path] = 'over {} MB'.format(SIZE // 10 ** 6)
                else:
                    found.add(entry.path)
        except (Late, RecursionError):
            left[glob] = 'not searched to the end in {} s'.format(SECONDS)
    files = sorted(found)
    left.update((path, 'past the first {} files'.format(FILES)) for path in files[FILES:])
    return files[:FILES]


def _bytes(path):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as report:
        return report.read(SIZE + 1)


def _suites(files, names, left):
    """{name: Suite} of all the reports together, so that a name is one line for each run."""
    suites, seen, end = {}, set(), time.monotonic() + SECONDS
    for path in files:
        try:
            if time.monotonic() > end:
                raise Late
            data = _bytes(path)
            digest = hashlib.sha256(data).digest()
            if len(data) > SIZE:  # it grew
                left[path] = 'over {} MB'.format(SIZE // 10 ** 6)
            elif digest in seen:
                left[path] = 'the same as another'
            elif len(suites) > MOST:
                left[path] = 'past the first {} suites'.format(MOST)
            else:
                for name, suite in Report(Path(path).stem, names).read(data, end).items():
                    suites.setdefault(name, Suite()).join(suite)
                seen.add(digest)
        except Late:
            left[path] = 'not read in {} s'.format(SECONDS)
        except Exception:  # noqa: BLE001 - whatever the parser says of a file that anybody can write
            left[path] = UNREADABLE
    return suites


def _tree(root, reports, since):
    """The tree that was tested: None with changes that are not committed, other than the reports themselves, or when
    the commit is newer than the start of the run."""
    commit = git_state._git(root, 'log', '-1', '--no-show-signature', '--format=%T %ct')
    status = git_state._git(root, '--no-optional-locks', 'status', '--porcelain=v1', '-z', '--untracked-files=all',
                            '--no-renames')
    if commit.returncode or status.returncode:
        return None
    changed = {entry[3:] for entry in status.stdout.decode('utf-8', 'surrogateescape').split('\0') if entry}
    tree, at = commit.stdout.decode('ascii').split()
    return None if changed - {os.path.relpath(path, str(root)) for path in reports} or int(at) * 10 ** 9 > since else tree


def record(root, since):
    """Write the lines of a run; what to say of it, or None when the project does not ask for it."""
    given, root, left = Path(root).absolute(), Path(root).resolve(), {}
    globs = declared(root)
    if not globs or not activity.enabled(root):
        return None
    files = _files(root, globs, since, left)
    suites = _suites(files, Names(given, root), left)
    kept = sorted(suites, key=lambda name: (not suites[name].failed, -suites[name].seconds, name))[:SUITES]
    tree = _tree(root, set(files) | set(left), since) if kept else None
    written = 0
    for name in kept:
        said = events._known('tests finished', dict(suites[name].line(), suite=name, tree=tree))
        try:
            activity.receive(root, 'tests finished', None, said)
        except (OSError, ValueError):
            break  # a log that is held would make each of the others wait too
        written += 1
    out = Counter(left.values())
    out['suites past the first {}'.format(SUITES)] = len(suites) - len(kept)
    out['suites not written: the log is held or cannot be written'] = len(kept) - written
    out = ['{} {}'.format(count, why) for why, count in sorted(out.items()) if count]
    return 'suites recorded: {}'.format(written) + ('; left out: ' + ', '.join(out) if out else '')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--root', default='.')
    parser.add_argument('--since', type=int, required=True, help='when the run started, in nanoseconds')
    args = parser.parse_args(argv)
    try:
        said = record(args.root, args.since)
    except Exception as error:  # noqa: BLE001 - nothing here changes the result of check.sh
        said = 'nothing read: {}'.format(error if type(error) is ValueError else type(error).__name__)
    if said:
        print('test reports: ' + said)
    return 0


if __name__ == '__main__':
    sys.exit(main())
