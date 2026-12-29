"""FEAT-023, R7 to R9. The update that brings a command in Rust, killed before each one of its writes, going and coming back."""
import json
import shutil
import signal
import sys
import unittest

import test_switch
from program_support import finish, start
from test_switch import CUT, GUIDE, LIB, SwitchTest, content, setUpModule  # noqa: F401


class CutTest(SwitchTest):
    def cut(self, project, at, release, *args):
        """Whether it was killed at that write: else it had fewer, and ended."""
        process = start(self.root, [sys.executable, '-c', CUT, LIB, at, project, '--release', release, *args], self.env)
        said = finish(process)
        self.assertIn(process.returncode, (0, -signal.SIGKILL), said)
        return process.returncode != 0

    def each(self, whole, release, *args):
        """The project after each cut of that operation, a copy of `whole` each time."""
        project, at = self.root / 'cut', 0
        while True:
            at += 1
            shutil.rmtree(project, ignore_errors=True)
            shutil.copytree(whole, project, symlinks=True)
            if not self.cut(project, at, release, *args):
                break
            self.at = at
            yield project
        self.assertGreater(at, 10, 'it has that many writes at least')

    def halfway(self, project):
        found = [json.loads(path.read_text())['state'] for path in (project / '.harness/backups').glob('*/journal.json')
                 if '.restored-' not in path.parent.name]
        return 'started' in found

    def go(self, names, allowed, last):
        """Killed on the way there, `on-agent` gives one of those lines, and the update can be undone or, if nothing began, done."""
        whole = self.project(names)
        before, seen = content(whole), []
        digest = self.plan(whole)['plan_digest']
        for project in self.each(whole, test_switch.made.after, 'apply', whole.with_name('cut'), '--plan', digest):
            lines = self.lines(project)
            self.assertIn(lines, allowed, f'at the write {self.at}')
            seen.append(lines)
            if self.halfway(project):
                self.assertIn('must be restored first (update-restore)', self.update('plan', project, code=1).stderr)
                self.update('restore', project)
                self.assertEqual(content(project), before)
                self.assertEqual(self.lines(project), ['python'])
        self.assertEqual([seen[0], seen[-1]], [['python'], last])
        self.assertEqual([one for at, one in enumerate(seen) if not at or one != seen[at - 1]], [['python'], last], 'it changes once')

    def back(self, names, allowed, first):
        """The same on the way back, and the same order again ends it."""
        whole = self.project(names)
        before, seen = content(whole), []
        self.apply(whole)
        for project in self.each(whole, test_switch.made.after, 'restore', whole.with_name('cut')):
            lines = self.lines(project)
            self.assertIn(lines, allowed, f'at the write {self.at}')
            seen.append(lines)
            if content(project) != before or self.halfway(project):
                self.update('restore', project)
            self.assertEqual(content(project), before)
            self.assertEqual(self.lines(project), ['python'])
        self.assertEqual([one for at, one in enumerate(seen) if not at or one != seen[at - 1]], [first, ['python']], 'it changes once')


class GoingTests(CutTest):
    def test_r7_r8_with_the_program_there_is_always_a_line(self):
        self.have()
        self.go('insight,program', (['python'], self.rust()), self.rust())

    def test_r7_r8_also_where_the_launcher_was_never_here(self):
        self.have()
        self.go('insight', (['python'], self.rust()), self.rust())

    def test_r8_without_the_program_there_is_a_line_or_none(self):
        self.go('insight', (['python'], []), [])


class ComingBackTests(CutTest):
    def test_r8_r9_with_the_program_there_is_always_a_line(self):
        self.have()
        self.back('insight,program', (['python'], self.rust()), self.rust())

    def test_r8_r9_also_where_the_launcher_goes_away(self):
        self.have()
        self.back('insight', (['python'], self.rust()), self.rust())

    def test_r8_r9_without_the_program_there_is_a_line_or_none(self):
        self.back('insight', (['python'], []), [])


class NextTests(CutTest):
    """Between two versions in Rust the launcher is not run while it is not the one of the inventory. Then there is no line, and no other
    file is changed meanwhile."""

    def each_right(self, whole, before, *args):
        self.have()
        self.have('next')
        silent, last = 0, (test_switch.made.next if args[0] == 'apply' else whole.parent / 'was') / GUIDE
        for project in self.each(whole, test_switch.made.next, *args):
            lines = self.lines(project)
            self.assertIn(lines, (self.rust(), self.rust('next'), []), f'at the write {self.at}')
            if not lines:
                silent += 1
                record = '.harness/installed.json'  # going it is right after the launcher, and coming back it is the last
                self.assertEqual((project / record).read_bytes(), (whole / record).read_bytes(), f'at the write {self.at}')
                self.assertEqual((project / GUIDE).read_bytes(), last.read_bytes(), f'at the write {self.at}')
            if self.halfway(project):
                self.update('restore', project)
                self.assertEqual((content(project), self.lines(project)), (before, self.rust()))
        self.assertGreater(silent, 0)

    def test_r8_going_each_line_is_of_a_program_that_is_right(self):
        whole = self.project('later')
        digest = self.plan(whole, release=test_switch.made.next)['plan_digest']
        self.each_right(whole, content(whole), 'apply', whole.with_name('cut'), '--plan', digest)

    def test_r8_coming_back_each_line_is_of_a_program_that_is_right(self):
        whole = self.project('later')
        shutil.copytree(whole, self.root / 'was')
        self.apply(whole, release=test_switch.made.next)
        self.each_right(whole, content(self.root / 'was'), 'restore', whole.with_name('cut'))


if __name__ == '__main__':
    unittest.main()
