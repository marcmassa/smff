"""The two files of the activity log: whole lines from several processes, their limit, the one place of a repository,
and a log that is off or cannot be written."""
import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from unittest import main, mock

from m1_support import RepositoryTest
from test_telemetry import LIB, TASKS

import activity  # noqa: E402
import events  # noqa: E402

LOG, TESTS = '.git/smff/activity.jsonl', '.git/smff/tests.jsonl'
# Lines of 10 KB, so that a few hundred of them pass the limit several times.
WRITER = '''import sys
sys.path.insert(0, sys.argv[1])
import events
for number in range(int(sys.argv[4])):
    events.emit(sys.argv[2], 'tests finished', log={'suite': sys.argv[3], 'tests': number, 'failures': ['x' * 200] * 50})
'''


class FileTest(RepositoryTest):
    def setUp(self):
        super().setUp()
        self.git('init', '-q', '-b', 'main')

    def git(self, *args):
        return self.command('git', '-c', 'user.name=t', '-c', 'user.email=t@example.invalid', *args).stdout.strip()

    def lines(self, name=LOG):
        return [json.loads(line) for line in (self.root / name).read_text(encoding='utf-8').splitlines()]


class LimitTests(FileTest):
    def test_r10_past_the_limit_the_newest_half_stays_and_a_line_cut_short_spoils_no_other(self):
        path = self.root / LOG
        path.parent.mkdir()
        last = 10 ** 6 + activity.LIMIT // 15 - 5
        path.write_text(''.join('{{"n": {}}}\n'.format(number) for number in range(10 ** 6, last + 1)) + '{"v": 1, "at')
        self.assertLess(path.stat().st_size, activity.LIMIT)
        events.emit(self.root, 'spec checked', log={'feature': 'F-1'})
        kept = path.read_text().splitlines()
        self.assertEqual((json.loads(kept[-1])['feature'], kept[-2]), ('F-1', '{"v": 1, "at'))
        numbers = [json.loads(line)['n'] for line in kept[:-2]]
        self.assertEqual(numbers, list(range(last + 1 - len(numbers), last + 1)), 'the oldest go')
        self.assertLessEqual(path.stat().st_size, activity.LIMIT // 2 + 200)
        self.assertGreater(path.stat().st_size, activity.LIMIT // 2 - 200)
        events.emit(self.root, 'spec checked', log={'feature': 'F-2'})
        self.assertEqual(path.read_text().splitlines()[:-1], kept)

    def test_r10_no_line_of_several_processes_is_lost_or_mixed_while_the_file_passes_its_limit(self):
        path, count = self.root / TESTS, 150
        writers = [subprocess.Popen([sys.executable, '-c', WRITER, str(LIB), str(self.root), name, str(count)])
                   for name in ('a', 'b', 'c', 'd')]
        largest = 0
        while any(writer.poll() is None for writer in writers):
            largest = max(largest, path.stat().st_size if path.exists() else 0)
            time.sleep(0.005)
        self.assertEqual([writer.returncode for writer in writers], [0] * 4)
        self.assertGreater(largest, activity.LIMIT // 2)
        self.assertLessEqual(largest, activity.LIMIT)
        kept = self.lines(TESTS)
        self.assertGreater(len(kept), 50)
        for name in ('a', 'b', 'c', 'd'):
            numbers = [line['tests'] for line in kept if line['suite'] == name]
            self.assertEqual(numbers, list(range(count - len(numbers), count)), name + ' lost a line in the middle')


class PlaceTests(FileTest):
    def test_r10_the_worktrees_of_a_repository_share_one_private_log_outside_all_of_them(self):
        (self.root / 'a.txt').write_text('a\n')
        self.git('add', '-A')
        self.git('commit', '-q', '-m', 'one')
        side = self.root / 'side tree'
        self.git('worktree', 'add', '-q', '-b', 'side', str(side))
        other = self.root / 'other'
        self.git('init', '-q', str(other))
        # A git hook hands down where its own repository is.
        with mock.patch.dict(os.environ, {'GIT_DIR': str(other / '.git'), 'GIT_COMMON_DIR': str(other / '.git')}):
            events.emit(self.root, 'spec checked', log={'feature': 'F-1'})
            events.emit(side, 'review started', log={'feature': 'F-2'})
        self.assertEqual([(line['event'], line['worktree']) for line in self.lines()],
                         [('spec checked', self.root.name), ('review started', 'side tree')])
        self.assertFalse((other / '.git/smff').exists())
        self.assertEqual([(self.root / name).stat().st_mode & 0o777 for name in (os.path.dirname(LOG), LOG)], [0o700, 0o600])
        self.assertEqual(self.command('git', 'status', '--porcelain', cwd=side).stdout, '')

    def test_r10_without_git_it_is_in_the_folder_the_framework_keeps_for_itself(self):
        plain = self.root.parent / (self.root.name + '-plain')
        plain.mkdir()
        self.addCleanup(plain.rmdir)
        events.emit(plain, 'spec checked', log={})
        found = plain / '.harness/activity.jsonl'
        self.addCleanup(lambda: (found.unlink(), found.parent.rmdir()))
        self.assertEqual(json.loads(found.read_text())['event'], 'spec checked')

    def test_r10_a_folder_that_is_a_link_is_not_followed(self):
        """A project can bring `.harness` as a link to a folder of the person."""
        with tempfile.TemporaryDirectory() as place:
            plain, away = Path(place) / 'plain', Path(place) / 'away'
            plain.mkdir(), away.mkdir()
            (away / 'activity.jsonl').write_text('mine\n')
            (plain / '.harness').symlink_to(away)
            events.emit(plain, 'spec checked', log={})
            events.emit(plain, 'tests finished', log={'suite': 'x'})
            self.assertEqual([(path.name, path.read_text()) for path in away.iterdir()], [('activity.jsonl', 'mine\n')])
            (plain / '.harness').unlink()
            (plain / '.harness').symlink_to(Path(place) / 'nothing')
            events.emit(plain, 'spec checked', log={})
            self.assertFalse((Path(place) / 'nothing').exists())


class NoLogTests(FileTest):
    """`spec-check` in a small project, with the log in each state."""

    def setUp(self):
        super().setUp()
        for name, text in (('.agents/agentic.json', '{}'), ('specs/sample/requirements.md', '### R1 — Rule\nIt SHALL work.\n'),
                           ('specs/sample/design.md', '# Design\n'), ('specs/sample/tasks.md', TASKS), ('feature_list.json', json.dumps(
                               {'features': [{'id': 'F-1', 'name': 'sample', 'status': 'pending', 'sdd': True}]}))):
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            (self.root / name).write_text(text)

    def check(self):
        result = subprocess.run([sys.executable, str(LIB / 'spec_check.py'), 'check', '--root', str(self.root), '--feature-id',
                                 'F-1'], env=self.env, text=True, capture_output=True, timeout=activity.WAIT + 20)
        return result.returncode, result.stdout, result.stderr

    def test_r10_a_log_that_cannot_be_written_changes_no_result_and_is_not_waited_for(self):
        expected, path = self.check(), self.root / LOG
        self.assertEqual((len(self.lines()), expected[0], expected[2]), (1, 0, ''))
        with path.open('a') as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            self.assertEqual(self.check(), expected, 'another program keeps the lock')
        self.assertEqual(len(self.lines()), 1)
        path.unlink()
        path.mkdir()
        self.assertEqual(self.check(), expected, 'a folder in the place of the file')
        path.rmdir()
        path.parent.rmdir()
        path.parent.write_text('')
        self.assertEqual(self.check(), expected, 'a file in the place of the folder')

    def test_r10_a_project_that_turns_it_off_or_whose_manifest_is_broken_has_no_log(self):
        for text, there in (('{"activity": {"enabled": false}}', False), ('{broken', False), ('{"activity": {}}', True)):
            (self.root / '.agents/agentic.json').write_text(text)
            events.emit(self.root, 'spec checked', log={})
            self.assertEqual((self.root / LOG).parent.exists(), there, text)


if __name__ == '__main__':
    main()
