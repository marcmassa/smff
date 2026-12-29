"""FEAT-024. Planned session totals are independent of per-check peak estimates."""
from contextlib import suppress
import os
import select
import signal
import subprocess as sp
import time
import unittest

import test_rs_pace_groups as suite
from test_rs_pace_groups import Harness, WARNING, setUpModule


class Limits(Harness):
    def test_r8_rss_whole_session(self):
        with self.gate('rss', timeout=3000):
            self.event('run')
            said = self.end(125)
            self.assertIn(b'group RSS 40 MiB exceeds 32 MiB; checks that were running: family', said)

    def test_r8_group_peak(self):
        with self.gate('peak'):
            self.event('run')
            self.event('measured')
            os.write(self.go, b'+')
            said = self.end(0)
            self.assertIn(b'left=1 peak=Some(40)', said)

    def test_r8_continuous_cpu_whole_session(self):
        with self.gate('cpu', timeout=24000):
            start = time.monotonic()
            self.event('run')
            said = self.end(125, limit=27)
            self.assertGreaterEqual(time.monotonic()-start,15)
            self.assertIn(b'group CPU above 1.5 cores for 15 s; checks that were running: family', said)

    def test_r4_cut_or_missing_leader(self):
        for mode, word in (('cut', b'ps: incomplete'), ('omitted', b'ps omitted')):
            with self.subTest(mode=mode), self.gate(mode, planner=False):
                self.event('run')
                said = self.end(2)
                self.assertIn(word, said)
                self.assertNotIn(WARNING, said)

    def test_r8_unavailable_ps_warns_once_keeps_deadline(self):
        for mode in ('missing','failed'):
            with self.subTest(mode=mode), self.gate(mode, planner=False, timeout=2400, errors=sp.PIPE) as gate:
                self.event('run')
                with gate.stderr as errors:
                    self.assertTrue(select.select([errors], [], [], 4)[0])
                    self.assertEqual(errors.readline(), WARNING)
                    # Restore ps before the next tick. The check is now over
                    # budget but sampling stays disabled. Cleanup can see it.
                    if mode == 'missing':
                        (self.root/'ps').symlink_to(suite.DRIVER)
                    (self.root/'restored').touch()
                    self.end(124)
                    self.assertEqual(errors.read(), b'')
                    self.assertTrue((self.root/'inspected').exists())

    def test_r8_warning_to_a_full_pipe_cannot_block_cleanup(self):
        reader, writer = os.pipe()
        try:
            os.set_blocking(writer, False)
            with suppress(BlockingIOError):
                while True:
                    os.write(writer, b'x' * 512)
            os.set_blocking(writer, True)
            with self.gate('one-failure', planner=False, timeout=1450, errors=writer):
                self.event('run')
                self.end(124)
        finally:
            os.close(writer)
            os.close(reader)

    def test_r8_twenty_slow_survivors(self):
        with self.gate('many', timeout=30000):
            self.event('run')
            self.assertEqual(len(list(self.root.glob('*.mover.live'))), 20)
            start = time.monotonic()
            self.planner_kill()
            self.end(137, limit=16)
            elapsed = time.monotonic()-start
            count = (self.root/'polls').stat().st_size
            print(f'20 survivors, 2.5 s per ps: {elapsed:.2f} s, {count} supervisor lists', flush=True)
            self.assertLess(elapsed, 16)
            self.assertLessEqual(count, 6)

    def test_r8_real_ps(self):
        try:
            sp.run(['ps', '-p', str(os.getpid())], check=True, stdout=sp.DEVNULL)
        except (OSError, sp.CalledProcessError):
            self.skipTest('run with system ps permitted')
        with self.gate('realrss', real=True):
            self.event('run')
            self.assertIn(b'group RSS', self.end(125))
        for mode in ('orphan','late','stack-kill'):
            with self.subTest(mode=mode), self.gate(mode, planner=mode=='stack-kill', real=True) as gate:
                if mode == 'stack-kill':
                    self.event('run')
                    self.planner_kill()
                    self.end(137)
                    self.down()
                elif mode == 'late':
                    self.event('run')
                    gate.send_signal(signal.SIGHUP)
                    self.event('forked')
                    self.end(129)
                else:
                    self.end(0)


if __name__ == '__main__':
    unittest.main()
