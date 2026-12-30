"""A project that takes long to read (.agents/lib/panel_projects.py): it holds no other, it is given as it was or as one that is being read,
it is never read twice at once, several are read at once within a limit, and what changes without a new stamp is still seen."""
import os
import signal
import subprocess
import sys
import threading
import time
from unittest import main, mock

from panel_support import LIB, feature
from test_panel_server import ServedTest, ServerTest

import panel_projects  # noqa: E402
import panel_read  # noqa: E402
import panel_update  # noqa: E402

CHILD = '''import os, sys, time
sys.path.insert(0, sys.argv[1])
import panel, panel_read
panel_read.stamp = lambda root: (os.write(1, b'reading\\n'), time.sleep(60))  # with print, Python can end while it holds the output, and aborts
panel.serve(0, sys.argv[2])
'''


class SlowTests(ServedTest):
    def setUp(self):
        super().setUp()
        self.go, self.reads, stamp = threading.Event(), [], panel_read.stamp
        self.addCleanup(self.go.set)

        def slowly(root):
            if 'slow' in str(root):
                self.reads.append(root)
                self.go.wait(60)
            return stamp(root)
        for patch in (mock.patch.object(panel_read, 'stamp', slowly), mock.patch.object(panel_projects, 'PATIENCE', 1.5), mock.patch.object(panel_projects, 'AGAIN', 0.1)):
            patch.start()
            self.addCleanup(patch.stop)

    def slow(self, name):
        self.manifest(self.root / name)
        self.features(feature(1, 'store', 'in_progress'), folder=self.root / name)
        return self.root / name

    def soon(self, path='/data'):
        began = time.monotonic()
        found = self.data(path)
        self.assertLess(time.monotonic() - began, 6, path)  # far less than the slow one takes
        return found

    def test_r4_r9_r15_a_project_that_is_slow_holds_no_other_and_says_of_when_it_is(self):
        self.listed(self.slow('slow'), self.project)
        slow, other = self.soon()
        self.assertEqual((slow['name'], slow['reading'], 'overview' in slow, slow['problems']), ('slow', True, False, []))
        self.assertTrue('overview' in other and 'reading' not in other and 'late' not in other)
        for path, key in (('/data', 'overview'), ('/line', 'timeline'), ('/measures', 'measures')):
            slow, other = self.soon(path)
            self.assertEqual((key in slow, key in other), (False, True), path)
        self.assertEqual([one['days'] for one in self.soon('/agents')], [[], [None] * 14])
        self.assertEqual(len(self.reads), 1, 'never two readings of one project at once')
        self.go.set()
        while self.server.projects.reading:
            time.sleep(0.01)
        slow, _ = self.soon()
        self.assertEqual((slow['overview']['stages']['building'], 'late' in slow, 'reading' in slow), (1, False, False))
        self.go.clear()
        before = int(time.time())
        self.features(feature(1, 'store', 'done'), folder=self.root / 'slow')
        self.features(feature(1, 'store', 'done'))
        slow, other = self.soon()
        end = time.monotonic() + 10  # on a busy computer the other one can need more than one answer, and the slow one is held all the time
        while other['overview']['stages']['main'] != 1 and time.monotonic() < end:
            slow, other = self.soon()
        self.assertEqual((slow['overview']['stages']['building'], other['overview']['stages']['main']), (1, 1), 'the last that is known, and what is now')
        self.assertTrue(before - 5 < slow['late'] <= time.time())
        self.assertIn('timeline', self.soon('/line')[0])
        self.go.set()
        while self.server.projects.reading:
            time.sleep(0.01)
        self.assertEqual(self.soon()[0]['overview']['stages']['main'], 1)

    def test_r4_many_slow_projects_leave_room_for_the_others(self):
        many = panel_projects.READERS[0] + 2
        self.listed(*[self.slow('slow-{}'.format(number)) for number in range(many)], self.project)
        end = time.monotonic() + 20
        while 'overview' not in self.soon()[-1]:
            self.assertLess(time.monotonic(), end)
        self.assertEqual(['overview' in one for one in self.soon()], [False] * many + [True])

    def test_a_disk_that_does_not_answer_takes_no_place_of_those_that_are_read(self):
        there = os.path.isdir
        with mock.patch.object(os.path, 'isdir', lambda path: ('slow' not in str(path) or self.go.wait(20)) and there(path)):
            self.listed(*[self.slow('slow-{}'.format(number)) for number in range(panel_projects.READERS[0] + 2)], self.project)
            self.assertIn('overview', self.soon()[-1], 'in the first answer')
            self.go.set()

    def test_no_more_are_read_at_once_than_the_limit_and_they_stay_in_their_order(self):
        names, now, most, lock, read = ['one-{}'.format(number) for number in range(12)], [], [], threading.Lock(), panel_read.read

        def counted(root):
            with lock:
                now.append(root)
                most.append(len(now))
            time.sleep(0.15 if root.endswith('0') else 0.05)
            with lock:
                now.remove(root)
            return read(root)
        for name in names:
            self.slow(name)
        self.listed(*[self.root / name for name in names])
        with mock.patch.object(panel_read, 'read', counted), mock.patch.object(panel_projects, 'PATIENCE', 3):
            found = self.data()
        self.assertEqual([(one['name'], 'overview' in one) for one in found], [(name, True) for name in names])
        self.assertEqual(max(most), panel_projects.READERS[0])

    def test_those_that_are_known_are_looked_at_one_at_a_time(self):
        self.listed(self.project, self.slow('one'), self.slow('two'))
        now, most, look = [], [], panel_read.look

        def counted(raw):
            now.append(1)
            most.append(len(now))
            time.sleep(0.05)
            now.pop()
            return look(raw)
        with mock.patch.object(panel_read, 'look', counted), mock.patch.object(panel_projects, 'PATIENCE', 10), mock.patch.object(panel_projects, 'AGAIN', 10):
            for _ in range(panel_projects.ASKED):
                self.data()
            self.assertGreater(max(most), 1, 'Git is asked again after a reading')
            most.clear()
            self.data()
        self.assertEqual(most, [1, 1, 1])

    def test_r15_what_changes_without_a_new_stamp_is_seen_without_reading_all_again(self):
        with mock.patch.object(panel_read, 'read', side_effect=panel_read.read) as read:
            self.assertEqual(self.data()[0]['overview']['uncommitted'], 0)
            self.write('new.txt', 'x')
            self.assertEqual(self.data()[0]['overview']['uncommitted'], 1)
            self.assertEqual(read.call_count, 1)

    def test_r15_the_hooks_of_an_agent_are_part_of_what_tells_that_a_project_changed(self):
        for name in ('.claude/settings.json', '.claude/settings.local.json', '.codex/hooks.json'):
            before = panel_read.stamp(self.project)
            self.write(name, '{}')
            self.assertNotEqual(panel_read.stamp(self.project), before, name)


class ComparedTests(ServerTest):
    """After an action, what was compared before it is not given again, not even by a comparison that had begun."""

    def test_r4_after_an_action_a_project_is_being_compared_until_it_has_been(self):
        root, began, free, states = str(self.project.resolve()), threading.Semaphore(0), threading.Semaphore(1), iter(('behind', 'behind'))

        def state(asked):
            found = next(states, 'current')  # as it is when the comparison begins
            began.release()
            free.acquire(timeout=20)
            return {'state': found}
        with mock.patch.object(panel_projects.panel_framework, 'origin', return_value=mock.Mock(state=state)):
            projects = panel_projects.Projects(self.project)
            self.addCleanup(panel_projects.panel_git._RUNNING.update, stopped=False)
            self.addCleanup(projects.stop)
            self.addCleanup(free.release, 100)
            given = lambda: (projects.data()['projects'][0]['framework'] or {}).get('state')  # noqa: E731
            while given() is None:
                time.sleep(.02)
            for _ in range(2):  # the second one waits: it has begun, and does not end
                self.assertTrue(began.acquire(timeout=20))
            panel_update.Updates(projects).ended('undo', {'project': root}, {'state': 'pass', 'output': ''})
            self.assertIsNone(given(), 'the page says that it is comparing')
            free.release()
            self.assertTrue(began.acquire(timeout=20))  # the old one ended, and the one after it does not end yet
            self.assertIsNone(given(), 'what it found is of before')
            free.release(100)
            seen = [given()]
            while seen[-1] is None:
                time.sleep(.02)
                seen.append(given())
        self.assertEqual(seen[-1], 'current')


class StopTests(ServerTest):
    def test_r1_it_ends_at_once_also_while_a_project_is_being_read(self):
        process = subprocess.Popen([sys.executable, '-c', CHILD, str(LIB), str(self.project)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                   preexec_fn=lambda: signal.signal(signal.SIGINT, signal.default_int_handler))
        self.addCleanup(process.stderr.close)
        self.addCleanup(process.stdout.close)
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        address, secret = process.stdout.readline().split()[1].split('#')
        asks = threading.Thread(target=subprocess.run, args=([sys.executable, '-c', (
            'import sys, urllib.request as r; r.urlopen(r.Request(sys.argv[1], headers={"X-Panel-Secret": sys.argv[2]}))'), address + 'data', secret],),
            kwargs={'stderr': subprocess.DEVNULL})
        asks.start()
        while process.stdout.readline() != 'reading\n':
            pass
        began = time.monotonic()
        process.send_signal(signal.SIGINT)
        self.assertEqual(process.wait(10), 0)
        self.assertLess(time.monotonic() - began, 2)
        asks.join()
        self.assertNotIn('Traceback', process.stderr.read())


if __name__ == '__main__':
    main()
