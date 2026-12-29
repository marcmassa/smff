"""FEAT-024. Launch, measurement, missing samples, limits, and cleanup of processes."""
import os
from pathlib import Path
import select
import signal
import subprocess as sp
import time
import unittest
import uuid

import test_rs_checks_turns as support
from program_support import script
from test_rs_checks_turns import PY
from twins import machine, observe, projects

setUpModule = support.setUpModule
WARNING = b'[WARN] ps unavailable, RSS and CPU sampling disabled for this run\n'
SELF = 'echo "$PPID 1 S 0 0 Mon Dec 28 00:00:00 2026"\n'


class Launch(support.Harness):
    def compare(self, name, search):
        # Ask the host kernel through Python, including its errno on a failed launch.
        try:
            result = sp.run([name], cwd=self.root, env=dict(self.env, PATH=search), capture_output=True, timeout=5)
        except OSError as error:
            code, output, failure = 2, b'', f'[Errno {error.errno}] {error.strerror}'.encode()
        else:
            self.assertEqual(result.returncode, 0, result.stderr)
            code, output, failure = 0, result.stdout, None
        for session in ('', 'outer'):
            with self.subTest(session=session):
                actual = self.call('phase', name, code=code, PATH=search, HARNESS_CHECK_SESSION=session)
                self.assertEqual(actual.stdout, output)
                if failure:
                    self.assertIn(failure, actual.stderr)

    def test_r8_interpreter_line(self):
        boundaries = ['#!' + '/bin/sh'.rjust(n-3) + '\n' for n in (256, 257, 512, 513)]
        for line in ('#!\n', '#! \t\n', '#!/bin/sh', '#!/bin/sh'.ljust(512)+'\n', *boundaries):
            with self.subTest(start=line[:10], size=len(line)):
                script(self.root / 'task', line + ('echo ran\n' if line.endswith('\n') else ''))
                self.compare('./task', '.')

    def test_r8_path_search(self):
        (self.root / 'loop').symlink_to('loop')
        script(self.root / 'plain/task', 'echo wrong\n')
        script(self.root / 'broken/task', '#!./absent\necho wrong\n')
        script(self.root / 'denied/task', 'echo wrong\n').chmod(0o600)
        script(self.root / 'good/task', '#!/bin/sh\necho found\n')
        for search in ('plain:good', 'loop:good', 'broken:good', 'plain:loop:denied',
                       'loop:denied:plain', 'denied:plain:loop', 'missing', 'plain/task'):
            with self.subTest(search=search):
                self.compare('task', 'missing:plain/task:'+search)


class Limits(support.Harness):
    def test_r8_no_ps(self):
        with projects.temporary('hang') as world, machine.Barrier(world) as barrier:
            env = dict(observe.environment(world), PATH=str(self.root), HARNESS_TEST_MS='2400')
            with sp.Popen([support.DRIVER, 'phase', PY, './wait', 'hang'], cwd=world / 'project', env=env, stderr=sp.PIPE) as gate:
                pid = barrier.wait()
                _, err = gate.communicate(timeout=7)
            self.assertEqual(gate.returncode, 124)
            self.assertEqual(err, WARNING)
            self.assertRaises(ProcessLookupError, os.getpgid, pid)

    def test_r4_cut_ps(self):
        for fault in ('echo "1 1 S 1 1"', 'printf "1 1 S 0 0 Mon Dec 28 00:00:00 2026"', 'echo bad >&2; printf "1 1"'):
            script(self.root / 'ps', '#!/bin/sh\n'+SELF+fault+'\n')
            err = self.call('delivery', 'true', code=2, PATH=f'{self.root}:{self.env["PATH"]}').stderr
            self.assertIn(b'ps', err)
            self.assertNotIn(b'[WARN]', err)

    def test_r4_ps_missing_supervisor(self):
        script(self.root / 'ps', '#!/bin/sh\necho "1 1 S 0 0 Mon Dec 28 00:00:00 2026"\n')
        err = self.call('delivery', '/usr/bin/true', code=2, PATH=str(self.root)).stderr
        self.assertIn(b'ps: incomplete', err)

    def test_r4_ps_missing_live_leader(self):
        script(self.root / 'ps', '#!/bin/sh\n'+SELF)
        with self.active('phase', PY, '-c', 'input()', PATH=str(self.root), HARNESS_TEST_MS='4000') as gate:
            self.assertEqual(gate.wait(timeout=6), 2)
            self.assertIn(b'ps omitted the check leader', gate.stderr.read())

    def test_r8_exit_after_ps_row(self):
        # Release the leader between the snapshot and the supervisor's ownership check.
        os.mkfifo(self.root / 'finish')
        script(self.root / 'ps', '#!/bin/sh\n'+SELF+'''if test ! -f listed; then
    read -r pid < leader
    echo "$pid $pid S 3 0 Mon Dec 28 00:00:00 2026"
    : > listed
    echo done > finish
fi
''')
        work = '''import os
from pathlib import Path
held = bytearray(32 * 1024 * 1024)
Path('leader').write_text(str(os.getpid()) + "\\n")
with open("finish") as stream:
    assert stream.readline().strip() == "done"
os._exit(0)
'''
        self.call('phase', PY, '-c', work, PATH=str(self.root), HARNESS_TEST_MS='5000')
        self.assertTrue((self.root / 'listed').exists())

    def sampling_disabled(self):
        with self.active('phase', PY, '-c', 'input()', PATH=str(self.root), HARNESS_TEST_MS='6500') as gate:
            self.assertTrue(select.select([gate.stderr], [], [], 6)[0])
            self.assertEqual(gate.stderr.readline(), WARNING)
            self.assertEqual(gate.communicate(b'ok\n', timeout=5), (b'', b''))
            self.assertEqual(gate.returncode, 0)

    def test_r8_ps_no_permission(self):
        script(self.root / 'ps', '#!/bin/sh\nexit 0\n').chmod(0o600)
        self.sampling_disabled()

    def test_r8_failed_ps(self):
        for fault in ('exit 1', 'kill -KILL $$', 'echo diagnostic >&2'):
            with self.subTest(fault=fault):
                script(self.root / 'ps', '#!/bin/sh\n'+SELF+fault+'\n')
                self.sampling_disabled()

    def test_r8_late_ps(self):
        os.mkfifo(self.root / 'blocked')
        script(self.root / 'ps', '#!/bin/sh\nread -r line < blocked\n')
        self.sampling_disabled()

    def test_r8_term_grace(self):
        with self.active('delivery', PY, '-c', support.STOP, '1', PATH=str(self.root)) as gate:
            self.assertEqual(self.line(gate), b'live')
            sent = time.monotonic()
            gate.terminate()
            self.assertEqual(self.line(gate), b'term')
            self.assertEqual(gate.wait(timeout=3), 143)
            self.assertGreaterEqual(time.monotonic()-sent, 0.75)
            self.assertLess(time.monotonic()-sent, 1.0)

    def family(self, mode, *, real=False):
        mark = 'check-'+uuid.uuid4().hex
        script(self.root / 'family', FAMILY)
        if not real:
            script(self.root / 'ps', '#!/bin/sh\nexec "$PY" sample\n')
            (self.root / 'sample').write_text(SAMPLE)
        # Another live session (our own child) appears in every sample with an enormous RSS.
        with sp.Popen([PY, '-c', 'input()'], stdin=sp.PIPE, start_new_session=True) as other:
            try:
                env = dict(PATH=f'{self.root}:{self.env["PATH"]}', OTHER=str(other.pid), MODE=mode, PY=PY,
                           HARNESS_CHECK_RSS_MIB='32', HARNESS_CHECK_CORES='1', HARNESS_TEST_MS='25000' if mode=='cpu' else '5000')
                with self.active('delivery', PY, 'family', mark, **env) as gate:
                    self.assertEqual(self.line(gate), b'ready')
                    if mode == 'move':
                        gate.send_signal(signal.SIGTERM)
                    code = gate.wait(timeout=32)
                    out, err = gate.communicate(timeout=3)  # a surviving descendant holds stdout
                self.assertIsNone(other.poll())
                self.assertEqual(out, b'', err)
                self.assertEqual(code, 143 if mode=='move' else 125, err)
                if real:
                    listing = sp.check_output(['ps', '-axww', '-o', 'command='], timeout=5)
                    self.assertNotIn(mark.encode(), listing)
                return err
            finally:
                other.communicate(b'ok\n', timeout=4)

    def test_r8_rss(self):
        self.assertIn(b'group RSS 40 MiB exceeds 32 MiB', self.family('rss'))

    def test_r8_continuous_cpu(self):
        self.assertIn(b'group CPU above 1 cores for 15 s', self.family('cpu'))
        t = list(map(float, (self.root / 'times').read_text().split()))
        self.assertGreaterEqual(t[-1]-t[3], 14.5)  # the third sample was at the limit

    def test_r8_changed_birth(self):
        self.family('move')
        self.assertFalse((self.root / 'wrong-term').exists())

    def test_r8_real_ps(self):
        try:
            sp.run(['ps', '-p', str(os.getpid())], check=True, stdout=sp.DEVNULL)
        except (PermissionError, FileNotFoundError):
            self.skipTest('run with system ps permitted')
        self.assertIn(b'group RSS', self.family('rss', real=True))
        self.family('move', real=True)


# Only the measurements come from a fixture. The kernel supplies group and session
# ownership. The second look in move gives the same number a different birth.
SAMPLE = '''import os, time
from pathlib import Path
assert os.environ["LC_ALL"] == "C"
mode = os.environ["MODE"]
with open("times", "a+") as stream:
    print(time.monotonic(), file=stream)
    stream.seek(0)
    n = len(stream.readlines())
def row(pid, kib, cpu=0, year=2026):
    try:
        group = os.getpgid(pid)
        if os.sys.platform.startswith("linux") and Path(f"/proc/{pid}/stat").read_text().split(") ")[-1].startswith("Z"):
            return
    except (ProcessLookupError, FileNotFoundError): return
    print(pid, group, "S", kib, cpu, "Mon Dec 28 10:11:12", year)
row(os.getppid(), 1)
row(int(os.environ["OTHER"]), 10000000, 500)
for path in Path(".").glob("member-*"):
    pid = int(path.name[7:])
    if mode == "cpu":
        # The second process is in this session but outside the charged group.
        if path.read_text() == "moved":
            row(pid, 999999, 300)
        else:
            row(pid, 10, 100 if n == 3 else 120)
    else:
        row(pid, 20480 if mode == "rss" else 10, 50, 2025 if mode=="move" and n==1 else 2026)
'''

FAMILY = '''import os, signal, sys
from pathlib import Path
mode = os.environ["MODE"]
def live():
    signal.alarm(35)
    if mode == "rss":
        memory = bytearray(b'x'*24*1024*1024)
    Path("member-"+str(os.getpid())).write_text("moved" if os.getpgrp() != os.getsid(0) else "leader")
    return memory if mode == "rss" else None
def term(*_):
    Path("wrong-term").touch()
read, write = os.pipe()
if not os.fork():
    if mode in ("move", "cpu"):
        os.setpgid(0,0)
    signal.signal(signal.SIGTERM, term if mode == "move" else signal.SIG_IGN)
    held = live()
    os.write(write, b'+')
else:
    held = live()
    os.close(write)
    assert os.read(read,1) == b'+'
    print("ready", flush=True)
while True: signal.pause()
'''


if __name__ == '__main__':
    unittest.main()
