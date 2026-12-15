"""Admission, CPU, RSS and cancellation contracts for local checks."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from m1_support import ROOT

sys.path.insert(0, str(ROOT / '.agents/lib'))
import check_resources as resources  # noqa: E402


class ResourceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        env = dict(os.environ)
        for key in list(env):
            if key.startswith('HARNESS_CHECK_'):
                del env[key]
        changed = patch.dict(os.environ, env, clear=True)
        changed.start()
        self.addCleanup(changed.stop)
        directory = patch.object(resources.tempfile, 'gettempdir', return_value=self.temp.name)
        directory.start()
        self.addCleanup(directory.stop)

    def test_delivery_is_exclusive_and_two_phase_slots_recover(self):
        with patch.dict(os.environ, HARNESS_CHECK_WAIT_SECONDS='1'):
            with resources.slot(), resources.slot():
                with self.assertRaises(TimeoutError), resources.slot():
                    self.fail('third phase admitted')
                with self.assertRaises(TimeoutError), resources.slot(delivery=True):
                    self.fail('delivery overlapped a phase')
            with resources.slot(delivery=True):
                with self.assertRaises(TimeoutError), resources.slot():
                    self.fail('phase overlapped a delivery')
            with resources.slot():
                pass

    def test_invalid_budget_refused_before_execution(self):
        for value in ('0', '-1', '9999', 'bad'):
            with patch.dict(os.environ, HARNESS_CHECK_CORES=value):
                with self.assertRaises(ValueError):
                    resources.budgets()

    def test_sampler_ignores_unrelated_groups(self):
        rows = '19 2048 100.0\n22 990000 500.0\n19 1024 62.5\n'
        with patch.object(subprocess, 'check_output', return_value=rows):
            self.assertEqual(resources.sample(19), (3, 1.625))

    def test_sustained_cpu_and_spike_reset(self):
        with patch.object(resources.time, 'monotonic', side_effect=[0, 1, 15, 16, 25, 32]), \
                patch.object(resources, 'sample', side_effect=[(1, 3), (1, 1), (1, 3), (1, 3), (1, 3)]):
            watch = resources.Watch((512, 2))
            self.assertEqual([watch.exceeded(7) for _ in range(5)], [False, False, False, False, True])

    def test_rss_limit_cancels_only_its_group(self):
        marker = Path(self.temp.name) / 'orphan'
        child = 'import time, pathlib; time.sleep(2); pathlib.Path({!r}).touch()'.format(str(marker))
        parent = 'import subprocess, sys, time; subprocess.Popen([sys.executable,"-c",{!r}]); time.sleep(10)'.format(child)
        sibling = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(10)'])
        try:
            with patch.object(resources, 'sample', return_value=(9999, 0)):
                self.assertEqual(resources.run([sys.executable, '-c', parent], os.environ), 125)
            self.assertIsNone(sibling.poll())
            resources.time.sleep(0.5)
            self.assertFalse(marker.exists())
        finally:
            sibling.terminate()
            sibling.wait()

    def test_process_exit_and_thread_overrides(self):
        env = resources.environment(dict(os.environ, OMP_NUM_THREADS='3'))
        self.assertEqual(env['OMP_NUM_THREADS'], '3')
        self.assertEqual(resources.run([sys.executable, '-c', 'import sys; sys.exit(7)'], os.environ), 7)


if __name__ == '__main__':
    unittest.main()
