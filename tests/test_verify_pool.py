"""The verify pool of check_resources: separate from the delivery gate, one at a time, patient, at low priority."""
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from m1_support import ROOT

sys.path.insert(0, str(ROOT / '.agents/lib'))

import check_resources  # noqa: E402


class PoolTest(unittest.TestCase):
    def test_the_verify_pool_is_separate_from_the_delivery_gate_and_admits_one(self):
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(check_resources, 'lock_folder', lambda: Path(folder)), \
                mock.patch.dict(os.environ, {'HARNESS_CHECK_WAIT_SECONDS': '1'}):
            with check_resources.slot(True, 'verify'):
                with check_resources.slot(True, 'checks'):
                    pass
                child = subprocess.run(
                    [sys.executable, '-c', 'import sys; sys.path.insert(0, {!r}); import check_resources, pathlib; '
                     'check_resources.lock_folder = lambda: pathlib.Path({!r})\n'
                     'try:\n with check_resources.slot(True, "verify"): sys.exit(0)\n'
                     'except TimeoutError: sys.exit(7)'.format(str(ROOT / '.agents/lib'), folder)],
                    env=dict(os.environ, HARNESS_CHECK_WAIT_SECONDS='1'))
                self.assertEqual(child.returncode, 7, 'a second full verification waits')

    def test_the_verify_pool_may_wait_hours_for_its_turn_and_the_checks_pool_two_minutes(self):
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(check_resources, 'lock_folder', lambda: Path(folder)):
            with mock.patch.dict(os.environ, {'HARNESS_CHECK_WAIT_SECONDS': '3600'}):
                with check_resources.slot(True, 'verify'):
                    pass
                with self.assertRaisesRegex(ValueError, r'HARNESS_CHECK_WAIT_SECONDS must be an integer in 1\.\.120'):
                    with check_resources.slot(True, 'checks'):
                        pass
            with mock.patch.dict(os.environ, {'HARNESS_CHECK_WAIT_SECONDS': str(6 * 3600 + 1)}):
                with self.assertRaisesRegex(ValueError, 'in 1..21600'):
                    with check_resources.slot(True, 'verify'):
                        pass

    def test_a_background_run_is_nice_19_and_never_at_the_macos_background_qos(self):
        with mock.patch.object(check_resources.os, 'nice') as nice, \
                mock.patch.object(check_resources.subprocess, 'run') as run:
            with mock.patch.dict(os.environ, {'HARNESS_CHECK_BACKGROUND': '1'}):
                check_resources.background()
            with mock.patch.dict(os.environ, {'HARNESS_CHECK_BACKGROUND': '0'}):
                check_resources.background()
        self.assertEqual([call.args for call in nice.call_args_list], [(19,), (5,)])
        self.assertEqual([call.args[0][0] for call in run.call_args_list], ['ionice'])

    def test_an_unknown_pool_is_refused(self):
        with mock.patch.dict(os.environ, {'HARNESS_CHECK_POOL': 'elsewhere'}), \
                mock.patch.object(sys, 'argv', ['check_resources.py', 'true']), \
                mock.patch('sys.stderr', new_callable=io.StringIO) as said:
            self.assertEqual(check_resources.main(), 2)
        self.assertIn('HARNESS_CHECK_POOL', said.getvalue())


if __name__ == '__main__':
    unittest.main()
