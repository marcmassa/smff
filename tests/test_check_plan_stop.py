"""What is left of a check, of a stack, or of a run whose planner or supervisor is killed: nothing (.agents/lib/check_groups.py)."""
import contextlib
import os
import signal
import subprocess
import sys
import unittest
from unittest.mock import patch

from check_stop_support import LIB, PATIENCE, START, StopTest, check_resources

import check_groups  # noqa: E402
import stacks  # noqa: E402

GOOD = {'paths': ['src/**']}


class CheckTests(StopTest):
    def test_r12_after_a_time_limit_no_grandchild_is_left(self):
        run = self.launch(self.work('long', 'child=1', 'linger=300', timeout_seconds=2, **GOOD),
                          self.work('after', 'alive=long.0', needs=['other'], **GOOD),
                          self.work('other', 'until=+long', **GOOD))
        self.assertEqual(run.wait(timeout=PATIENCE), 1, self.said())
        self.assertRegex(self.said(), r'\[FAIL\] long \(required\): exit 124 \([\d.]+ s\)\n\ntimed out after 2 seconds\n')
        self.assertEqual((self.marked(), sorted(self.kept('check-cache.json'))), ({}, ['after', 'other']))

    def test_r12_what_a_check_leaves_behind_is_stopped_when_it_ends_and_its_line_says_it(self):
        run = self.launch(self.work('two', 'child=2', **GOOD), self.work('one', 'child=1', **GOOD), self.work('none', **GOOD),
                          self.work('next', 'alive=two.0', 'alive=two.1', needs=['two'], **GOOD))
        self.assert_clean(run, 0, ['next', 'none', 'one', 'two'])
        self.assertNotIn('!next', self.events(), 'they were gone when the next check started')
        self.assertRegex(self.said(), r'\[PASS\] two \(required\): exit 0 \([\d.]+ s\); it left 2 processes behind, stopped\n')
        self.assertRegex(self.said(), r'\[PASS\] one \(required\): exit 0 \([\d.]+ s\); it left 1 process behind, stopped\n')
        self.assertRegex(self.said(), r'\[PASS\] none \(required\): exit 0 \([\d.]+ s\)\n')

    def inner_run(self):
        (self.root / 'inner/.agents').mkdir(parents=True)
        for name in ('work.py', 'events'):
            (self.root / 'inner' / name).write_text((self.root / name).read_text())
        self.save_manifest(self.root / 'inner', {'check_plan': {'enabled': True}, 'quality_checks': [
            self.work('inside', 'stubborn', 'child=1', 'linger=300')]})

    def test_r12_a_run_inside_a_check_ends_with_that_check(self):
        self.inner_run()
        run = self.launch(self.work('outside', 'leave=' + str(LIB / 'quality.py'), **GOOD),
                          self.work('next', 'alive=inside', 'alive=inside.0', needs=['outside'], **GOOD))
        self.assert_clean(run, 0, ['next', 'outside'])
        self.assertNotIn('!next', self.events())

    def test_r12_an_interruption_also_ends_a_run_inside_a_check(self):
        self.inner_run()
        run = self.launch(self.work('outside', 'nested=' + str(LIB / 'quality.py')), self.work('other', **GOOD))
        self.wait('grandchild', lambda: '+inside.0' in (self.root / 'inner/events').read_text().split())
        run.send_signal(signal.SIGTERM)
        self.assert_clean(run, 143, ['other'])

    def test_r12_a_run_with_a_plan_inside_a_check_of_a_project_without_one_leaves_nothing(self):
        self.inner_run()
        self.save_manifest(self.root, {'quality_checks': [self.work('outside', 'nested=' + str(LIB / 'quality.py'))]})
        run = self.launch()
        self.wait('grandchild', lambda: '+inside.0' in (self.root / 'inner/events').read_text().split())
        run.send_signal(signal.SIGTERM)
        self.assertEqual(run.wait(timeout=PATIENCE), 143)
        self.assertEqual(self.marked(), {})

    def test_r12_nobody_inherits_the_lock_of_the_machine(self):
        run = self.launch(self.work('a', 'locks=too'), self.work('b', 'locks=too', stack='services'))
        self.assertEqual(run.wait(timeout=PATIENCE), 0, self.said())
        self.assertEqual({event[0] for event in self.events()}, {'+', '-'})
        self.assertIn('-b.child', self.events())


class StackTests(StopTest):
    def interrupt(self, code=143, **options):
        run = self.launch(self.work('big', 'linger=300', stack='services'), **options)
        self.wait_for('+big')
        run.send_signal(signal.SIGTERM)
        self.assert_clean(run, code)

    def test_r12_one_that_is_slow_to_stop_has_its_time_and_a_second_signal_does_not_cut_it(self):
        (self.root / 'slow').write_text('')
        run = self.launch(self.work('big', 'linger=300', stack='services'))
        self.wait_for('+big')
        run.send_signal(signal.SIGTERM)
        self.wait_for('+down')
        run.send_signal(signal.SIGINT)
        self.assert_clean(run, 143)
        self.assertEqual(self.stack_log(), ['up', 'down', 'stopped'], 'once')

    def test_r12_one_whose_stop_hangs_is_stopped_again_by_the_supervisor(self):
        (self.root / 'hang').write_text('')
        self.interrupt(patch='check_groups.STACKS_GRACE = 2')
        self.assertEqual(self.stack_log(), ['up', 'down', 'down', 'stopped'])
        self.assertIn('[WARN] the run did not stop by itself in 2 s: it is forced', self.said())
        self.assertIn('[NOTE] stopped stack ', self.said())

    def test_r12_one_that_never_stops_does_not_hold_the_run_and_is_told(self):
        (self.root / 'always').write_text('')
        self.declare(self.work('big', 'linger=300', stack='services'), seconds=4)
        run = self.launch(patch='check_groups.STACKS_GRACE = 1')
        self.wait_for('+big')
        run.send_signal(signal.SIGTERM)
        self.assert_clean(run, 143)
        self.assertEqual(self.stack_log(), ['up', 'down', 'down'])
        self.assertRegex(self.said(), r'\[WARN\] stack \S+ could not be stopped: .*timed out after 4 seconds')


class OutputTests(StopTest):
    """The one that reads what the run says stays without reading, or goes away."""

    def stopped(self, output, *files):
        for name in files:
            (self.root / name).write_text('')
        (self.root / 'said').write_text('')
        self.declare(self.work('quick', **GOOD), self.work('big', 'linger=300', stack='services'))
        command = [sys.executable, '-c', START.format(str(LIB), 'check_groups.STACKS_GRACE = 2'), sys.executable,
                   str(LIB / 'quality.py'), '--root', str(self.root)]
        run = subprocess.Popen(command, cwd=str(self.root), env=self.env, stdout=output, stderr=output)
        self.addCleanup(lambda: run.poll() is None and (run.kill(), run.wait()))
        return run

    def test_r12_a_run_whose_output_nobody_reads_ends_and_leaves_the_turn(self):
        read, write = os.pipe()
        self.addCleanup(os.close, read)
        os.set_blocking(write, False)
        with contextlib.suppress(BlockingIOError):
            while True:
                os.write(write, b'x' * 512)
        os.set_blocking(write, True)
        run = self.stopped(write)
        os.close(write)
        self.wait('result of the quick one', lambda: 'quick' in self.kept('check-times.json'))
        run.send_signal(signal.SIGTERM)
        self.assertEqual(run.wait(timeout=25), 143)
        self.assert_clean(run, 143, ['quick'])

    def test_r12_a_run_whose_terminal_was_closed_stops_its_stack(self):
        read, write = os.pipe()
        run = self.stopped(write, 'hang')
        os.close(write)
        self.wait_for('+big')
        os.close(read)
        run.send_signal(signal.SIGHUP)
        self.assertEqual(run.wait(timeout=40), 129)
        self.assert_clean(run, 129, ['quick'])
        self.assertEqual(self.stack_log(), ['up', 'down', 'down', 'stopped'])


class KilledTests(StopTest):
    def planner(self):
        path, = self.folder().glob('groups-*')
        return check_groups.json.loads(path.read_text().split('\n')[0])[1]

    def launched(self):
        run = self.launch(self.work('big', 'child=1', 'linger=300', stack='services', heavy=False), self.work('quick', **GOOD))
        self.wait_for('+big.0')
        self.wait('result of the quick one', lambda: 'quick' in self.kept('check-times.json'))
        return run

    def test_r12_a_planner_that_is_killed_leaves_nothing(self):
        run = self.launched()
        os.kill(self.planner(), signal.SIGKILL)
        self.assert_clean(run, 128 + signal.SIGKILL, ['quick'])
        self.assertEqual(self.stack_log(), ['up', 'down', 'stopped'])

    def test_r12_a_planner_whose_supervisor_is_killed_stops_and_the_turn_is_free_at_once(self):
        run = self.launched()
        run.kill()
        run.wait()
        with patch.object(check_resources.tempfile, 'gettempdir', return_value=str(self.root / 'tmp')), \
                patch.dict(os.environ, HARNESS_CHECK_WAIT_SECONDS='1'), check_resources.slot(delivery=True):
            pass
        self.wait('end of its processes', lambda: not self.marked())
        self.wait('end of its stack', lambda: self.stack_log() == ['up', 'down', 'stopped'])
        self.assertIn('[FAIL] the supervisor of this run is gone: the run stops', self.said())


class OursTests(StopTest):
    """What is not of the run is never signalled, whatever is written of it."""

    def sleeper(self):
        process = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(300)', self.mark], start_new_session=True)
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        return process

    def test_r12_a_group_whose_number_is_now_of_another_is_left_alone(self):
        other, first = self.sleeper(), self.sleeper()
        notes = self.root / 'notes'
        notes.write_text('["planner", {0}]\n["check", {0}, "old"]\n["che'.format(other.pid))
        session = check_groups._Session(first, notes)
        for says in (check_groups.processes, lambda: None):  # also when `ps` does not work
            with patch.object(check_groups, 'processes', side_effect=says), patch.object(check_groups, 'CHECKS_GRACE', 0.2):
                self.assertEqual(session.written(), (other.pid, {other.pid: 'old'}))
                self.assertEqual(session.groups(), {} if first.poll() is not None else {first.pid: [first.pid]})
                session.signal(other.pid, [other.pid], signal.SIGKILL)
                session.stop()
                session.clean()
                self.assertIsNone(other.poll())
        self.assertIsNotNone(first.wait(timeout=PATIENCE))

    def test_r12_a_sweep_for_one_owner_takes_only_its_stacks(self):
        with patch.object(check_resources.tempfile, 'gettempdir', return_value=str(self.root / 'tmp')):
            entry = {'root': str(self.root), 'down': ['sh', 'stack.sh', 'down'], 'timeout': 30}
            with stacks._registry() as entries:
                entries.extend([dict(entry, name='mine', pid=os.getpid()), dict(entry, name='old', pid=2 ** 30)])
            stacks.sweep(lambda _line: None, owner=os.getpid())
            with stacks._registry() as entries:
                self.assertEqual([one['name'] for one in entries], ['old'])


if __name__ == '__main__':
    unittest.main()
