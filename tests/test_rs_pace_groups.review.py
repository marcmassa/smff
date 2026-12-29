"""FEAT-024 T24. Regressions found by comparing the planned turn with Python."""
import fcntl
import json
import os
from pathlib import Path
import signal
import subprocess as sp
import tempfile
import time
import unittest
import uuid

import test_rs_pace_groups as suite
from test_rs_pace_groups import Harness, SIGNALS, identities, setUpModule


def until(read):
    stop = time.monotonic() + 4
    while time.monotonic() < stop:
        if result := read():
            return result
        os.sched_yield()
    raise AssertionError("no planner request")


class Review(Harness):
    def test_r8_transient_ps_failure(self):
        with self.gate('temporary', planner=False):
            said = self.end(0)
            self.assertGreater((self.root/'polls').stat().st_size, 2)
            self.assertNotIn(b'could not inspect', said)

    def test_r8_slow_cleanup_list(self):
        with self.gate('slow-clean', planner=False):
            self.end(0, limit=16)
            self.assertTrue((self.root/'answered').exists())
            self.assertTrue((self.root/'empty').exists(), 'no list after KILL')

    def test_r4_cut_then_complete_still_fails(self):
        with self.gate('first-cut', planner=False):
            self.assertIn(b'ps: incomplete', self.end(2))
            self.assertGreater((self.root/'polls').stat().st_size, 1)

    def test_r8_slow_ps_rss(self):
        with self.gate('slow', planner=False, timeout=4400):
            self.assertIn(b'group RSS 150 MiB exceeds 60 MiB', self.end(125))

    def test_r8_fast_exit_during_slow_ps(self):
        with self.gate('fast'):
            self.event('sampling')
            self.event('started')
            os.write(self.go, b'+')
            self.end(0)
            self.assertTrue((self.root/'slow').exists())
            self.assertTrue((self.root/'ran').exists())

    def test_r8_forking_group(self):
        with self.gate('forks'):
            self.event('run')
            self.planner_kill()
            self.end(137)
            self.assertFalse((self.root/'replaced').exists())

    def test_r8_chain_without_leader(self):
        with self.gate('chain', planner=False):
            self.event('listed')
            os.write(self.second, b'+')
            relay = self.event('born')
            self.assertNotEqual(os.getpgid(relay), relay)
            os.write(self.go, b'+')
            self.end(0)
            self.assertFalse((self.root/'replaced').exists())

    def test_r8_hung_down(self):
        for force in (False, True):
            with self.subTest(force=force), self.gate('hang', timeout=40000) as gate:
                hung = self.event('hung')
                if force:
                    gate.terminate()
                    self.assertIn(b'forced', self.end(143, limit=28))
                else:
                    self.planner_kill()
                    self.end(137)
                self.assertNotIn(hung, identities(self.root))
                first, retry = (self.root/'downs').read_text().splitlines()
                self.assertEqual(list(map(int, first.split())), [self.event('planner'), hung, hung])
                self.assertEqual(len(set(retry.split())), 1)
                self.assertTrue((self.root/'stopped').exists())

    def test_r8_planner_own_group(self):
        with self.gate('different-ok', wrapper=True):
            self.end(0)
            self.assertTrue((self.root/'ran').exists())
        with self.gate('different', wrapper=True) as gate:
            self.event('run')
            gate.terminate()
            self.end(143)
            self.event('forwarded')

    def test_r8_wrapped_environment(self):
        for mode in ('tmp','no-session'):
            with self.subTest(mode=mode), self.gate(mode, wrapper=True):
                self.end(0)
                self.assertTrue((self.root/'ran').exists())

    def test_r8_diagnostic_note_and_poison(self):
        for mode in ('write','poison'):
            with self.subTest(mode=mode), self.gate(mode):
                self.end(0)
                self.event('finished')
                if mode == 'write':
                    self.assertTrue((self.root/'ran').exists())

    def test_r8_end_needs_close_and_receipt(self):
        for mode in ('cut-close','no-end'):
            with self.subTest(mode=mode), self.gate(mode):
                self.assertIn(b'planner did not finish', self.end(2))

    def test_r8_concurrent_planners(self):
        for mode in ('pair','pair-drop'):
            with self.subTest(mode=mode), self.gate(mode) as gate:
                self.event('pair')
                notes, = self.locks.glob('groups-*')
                gate.send_signal(signal.SIGSTOP)
                try:
                    os.write(self.go, b'+')
                    until(lambda: notes.read_bytes().count(b'["planner",') == 2)
                finally:
                    gate.send_signal(signal.SIGCONT)
                if mode == 'pair':
                    self.end(0)
                else:
                    self.assertIn(b'planner did not finish', self.end(2))

    def test_r8_stop_after_connection(self):
        for sig in SIGNALS:
            for twice in (False, True):
                with self.subTest(sig=sig, twice=twice), self.gate('connected', planner=False, twice=True) as gate:
                    self.event('connected')
                    gate.send_signal(sig)
                    self.event('caught')
                    if twice:
                        gate.send_signal(sig)
                    os.write(self.second, b'+')
                    os.write(self.go, b'+')
                    self.assertIn(b'handed off', self.end(128+sig))

    def test_r8_dead_notes_only(self):
        with self.gate('prune', planner=False) as gate:
            self.event('before')
            self.locks.mkdir(mode=0o700, exist_ok=True)
            with sp.Popen(['/usr/bin/true']) as child:
                child.wait(timeout=2)
            def note(pid):
                return self.locks/f'groups-{pid}-{uuid.uuid4().hex}'
            dead, live, link = note(child.pid), note(gate.pid), note(child.pid)
            wrong = self.locks/f'groups-{child.pid}-short'
            for path in (dead,live,wrong):
                path.touch(mode=0o600)
            link.symlink_to(live)
            os.write(self.go, b'+')
            self.assertEqual(gate.wait(timeout=5), 0)
            self.assertEqual(set(self.locks.glob('groups-*')), {live,link,wrong})

    def test_r8_reject_unconfirmed_session(self):
        # Even the fake supervisor's shell is in its own, disposable session.
        for mode in ('wrong','missing','forged','owner','stale','folder'):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)/f'harness-checks-{os.getuid()}'
                folder.mkdir(mode=0o700)
                if mode == 'folder':
                    folder.chmod(0o755)
                pid = os.getpid()
                if mode == 'owner':
                    with sp.Popen(['/usr/bin/true']) as old:
                        old.wait(timeout=2)
                        pid = old.pid
                path = folder/f'groups-{pid}-{uuid.uuid4().hex}'
                path.touch(mode=0o600)
                env = dict(os.environ, STACK='{}', MODE='fake', TMPDIR=tmp,
                           HARNESS_CHECK_SESSION=str(pid), HARNESS_CHECK_GROUPS=str(path))
                (Path(tmp)/'events').touch()
                with path.open('a+b', buffering=0) as notes:
                    if mode == 'stale':
                        notes.write(b'["session", 1, "stale"]\n')
                    else:
                        fcntl.lockf(notes, fcntl.LOCK_EX)
                    cmd = ['/bin/sh','-c','"$@"; exit $?', 'shell', suite.DRIVER, 'planner','/usr/bin/true']
                    with sp.Popen(cmd, start_new_session=True, cwd=tmp, stderr=sp.PIPE, env=env) as shell:
                        try:
                            if mode in ('wrong','forged'):
                                line = until(lambda: os.pread(notes.fileno(), 500, 0) or shell.poll())
                                self.assertIsInstance(line, bytes)
                                _, _, token = json.loads(line)
                                if mode == 'forged':
                                    # A receipt for another request with our SID cannot
                                    # authorize us. Follow it with our own refusal.
                                    bogus = ['session', shell.pid, uuid.uuid4().hex]
                                    notes.write((json.dumps(bogus)+'\n').encode())
                                notes.write((json.dumps(['session', os.getpid(), token])+'\n').encode())
                            _, err = shell.communicate(timeout=7)
                            self.assertEqual(shell.returncode, 2, err)
                            word = {'folder': b'invalid planner notes', 'wrong': b'wrong planner session',
                                    'forged': b'wrong planner session'}
                            self.assertIn(word.get(mode, b'session was not confirmed'), err)
                            if mode == 'missing':
                                self.assertIn(b'["planner",', os.pread(notes.fileno(), 500, 0))
                            self.assertFalse((Path(tmp)/'events').read_bytes())
                        finally:
                            if shell.poll() is None:
                                shell.kill()


if __name__ == '__main__':
    unittest.main()
