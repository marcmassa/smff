"""FEAT-024 T12. Real turns, workers, process identities and signals, with controlled resource samples."""
from contextlib import contextmanager, ExitStack
import json
import os
from pathlib import Path
import select
import shutil
import signal
import subprocess as sp
import sys
import tempfile
import time
import unittest

import rs_probe
import twins
import unseen
from program_support import ROOT, script
from twins import machine, observe, projects

import check_resources as py

PY = sys.executable
LIB = str(ROOT / '.agents/lib')
LOCKS = f'harness-checks-{os.getuid()}'
BAD = dict(code=2, reason='Refused before the check could run')
ORACLE = [PY, '-B', '-c', f'''
import os, subprocess, sys
sys.path.insert(0, {LIB!r})
import check_resources as c
try:
    sys.exit(c.run(sys.argv[1:], os.environ, delivery=True, pool=os.environ.get("HARNESS_CHECK_POOL", "checks"),
                   timeout=int(os.environ.get("HARNESS_TEST_MS", 5000))/1000))
except subprocess.TimeoutExpired:
    sys.exit(124)
except (ValueError, OSError) as exc:
    print("[FAIL] check resources:", exc, file=sys.stderr)
    sys.exit(2)
''']


def setUpModule():
    global DRIVER
    work, env = rs_probe._workspace()
    if sys.platform == 'darwin':
        os.environ['SDKROOT'] = env['SDKROOT'] = sp.check_output(
            ['/usr/bin/xcrun', '--show-sdk-path'], text=True, stderr=sp.PIPE).strip()
    rs = work / 'rs'
    shutil.copytree(ROOT / 'rs', rs, ignore=shutil.ignore_patterns('target'))
    (rs / 'pace/examples').mkdir(exist_ok=True)
    shutil.copyfile(Path(__file__).with_suffix('.rs'), rs / 'pace/examples/turns.rs')
    rs_probe.invoke(rs, 'cargo', 'build', '--offline', '--locked', '-j1', '-p', 'pace', '--example', 'turns',
                    env=env, timeout=110)
    DRIVER = str(rs / 'target/debug/examples/turns')


class Harness(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.world = self.stack.enter_context(projects.temporary('empty'))
        self.root = self.world / 'project'
        self.env = observe.environment(self.world)
        self.locks = self.world / 'tmp' / LOCKS

    def call(self, *args, code=0, **env):
        done = sp.run([DRIVER, *args], cwd=self.root, env=dict(self.env, **env), timeout=10, capture_output=True)
        self.assertEqual(done.returncode, code, (args, done.stdout, done.stderr))
        return done

    @contextmanager
    def active(self, *args, **env):
        with sp.Popen([DRIVER, *args], cwd=self.root, env=dict(self.env, **env), stdin=sp.PIPE,
                      stdout=sp.PIPE, stderr=sp.PIPE, start_new_session=True) as proc:
            try:
                yield proc
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    proc.wait(timeout=10)

    def line(self, proc):
        self.assertTrue(select.select([proc.stdout], [], [], 6)[0], 'no acknowledgement')
        line = proc.stdout.readline()
        if not line:
            self.fail(proc.communicate(timeout=5))
        return line.strip()


class Turns(Harness):
    def test_r7_twin_locks_and_results(self):
        def case(name, kind, project, *args, exit=None, **env):
            result = dict(name=name, kind=kind, project=project, args=list(args), env=env)
            if exit:
                result['expected_exit'] = exit
            return result
        deadline = dict(code=124, reason='Deadline of a blocked check')
        cases = [
            case('admitted', 'normal', 'checks', 'true'),
            case('owned', 'broken', 'turn-held', 'true', exit=BAD),
            case('other pool', 'normal', 'turn-held', 'true', HARNESS_CHECK_POOL='verify'),
            case('missing', 'broken', 'tool-missing', './absent-tool', exit=BAD),
            case('invalid', 'hostile', 'checks', 'true', exit=BAD, HARNESS_CHECK_CORES='+1'),
            case('hang', 'broken', 'hang', './wait', 'hang', exit=deadline, HARNESS_TEST_MS='650'),
            case('fork', 'hostile', 'leftover', 'sh', '-ec', './wait leftover; exec ./wait hang',
                 exit=deadline, HARNESS_TEST_MS='650'),
        ]
        twins.check(dict(command='check-turn', cases=cases, git=False), python=ORACLE, rust=[DRIVER, 'delivery'], timeout=8)

    def test_r7_limits(self):
        def budget(**env):
            return self.call('budgets', **env).stdout.split()
        memory, cores = map(int, sp.check_output([*ORACLE[:2], '-c', f'import sys;sys.path.insert(0, {LIB!r});'
                                                'import check_resources;print(*check_resources.budgets())'],
                                                env=self.env).split())
        self.assertEqual(list(map(int, budget())), [memory, cores])
        for setting, maximum in [('RSS_MIB', memory), ('CORES', cores), ('WAIT_SECONDS', 120)]:
            for bad in ('', '0', '+1', ' 2', '٢', str(maximum+1), '9'*50):
                name = 'HARNESS_CHECK_' + setting
                result = self.call('delivery', 'touch', 'ran', code=2, **{name: bad})
                self.assertIn(f'{name} must be an integer in 1..{maximum}'.encode(), result.stderr)
        self.call('delivery', 'touch', 'ran', code=2, HARNESS_CHECK_POOL='other')
        self.assertFalse((self.root / 'ran').exists())
        self.call('delivery', 'true', HARNESS_CHECK_POOL='verify', HARNESS_CHECK_WAIT_SECONDS='21600',
                  HARNESS_CHECK_RSS_MIB='001', HARNESS_CHECK_CORES='01')

    def test_r8_channel(self):
        self.assertIn(b'Missing(', self.call('kind', './absent', code=2).stderr)
        (self.root / 'denied').touch()
        self.assertIn(b'Other(', self.call('kind', './denied', code=2).stderr)
        for fault in ('intruder', 'silent', 'counterfeit'):
            err = self.call('kind', 'true', code=2, FAULT=fault).stderr
            self.assertIn(b'handshake', err)
            self.assertIn(b'true', err)
        result = self.call('kind', 'sh', '-c', 'echo fake-error >&2; exit 2', code=2)
        self.assertEqual(result.stderr, b'fake-error\n')
        self.assertEqual(sorted(p.name for p in self.locks.iterdir()), ['checks.0', 'checks.1', 'checks.gate'])
        here = self.root / 'elsewhere'
        here.mkdir()
        check = '''import os, sys
assert os.getcwd() == os.environ["RUN_IN"]
assert os.getsid(0) == os.getpid() == os.getpgrp()
assert os.environ["HARNESS_CHECK_SESSION"] == str(os.getppid())
assert float(os.environ["HARNESS_CHECK_WAITED"]) >= 0
assert not any(k.startswith("_SMFF_") for k in os.environ)
for fd in range(3,256):
    try: os.fstat(fd)
    except OSError: continue
    raise AssertionError(fd)
assert os.fsencode(sys.argv[1]) == b"\\xff"
for k in ["RAYON_NUM_THREADS","NUMEXPR_NUM_THREADS","MKL_NUM_THREADS","OPENBLAS_NUM_THREADS","VECLIB_MAXIMUM_THREADS"]:
    assert os.environ[k] == "1"
print(os.environ["OMP_NUM_THREADS"])
'''
        self.assertEqual(self.call('phase', PY, '-c', check, b'\xff', RUN_IN=str(here), OMP_NUM_THREADS='7').stdout, b'7\n')
        self.call('phase', 'sh', '-c', 'kill -TERM $$', code=143)
        negative = self.call('phase', 'sh', '-c', 'kill -TERM $$', code=143, HARNESS_CHECK_SESSION='outer', HARNESS_CHECK_CORES='0')
        self.assertEqual(negative.stdout, b'-15\n')
        self.call('phase', PY, '-c', 'import signal; signal.pause()', HARNESS_CHECK_SESSION='outer',
                  HARNESS_TEST_MS='300', code=124)

    def test_r8_execute_only(self):
        tool = self.root / 'probe'
        shutil.copyfile(DRIVER, tool)
        tool.chmod(0o111)
        self.assertRaises(PermissionError, tool.read_bytes)
        expected = sp.check_output([tool, 'budgets'], env=self.env, timeout=5)
        self.assertRegex(expected, rb'^\d+ \d+\n$')
        for session in ('', 'outer'):
            with self.subTest(session=session):
                result = self.call('phase', 'probe', 'budgets', PATH=str(self.root), HARNESS_CHECK_SESSION=session)
                self.assertEqual(result.stdout, expected)

    def test_r8_no_implicit_shell(self):
        here = self.root / 'working'
        tool = script(here / 'bin/task', 'echo wrong > ran\nexit 0\n')
        for session in ('', 'outer'):
            env = dict(HARNESS_CHECK_SESSION=session, RUN_IN=str(here), PATH='bin:/bin:/usr/bin')
            for name in ('task', './bin/task', str(tool)):
                with self.subTest(session=session, name=name):
                    err = self.call('phase', name, code=2, **env).stderr
                    self.assertIn(b'Exec format error', err)
                    self.assertIn(os.fsencode(name), err)
                    self.assertFalse((here / 'ran').exists())
        script(tool, '#!/bin/sh\necho explicit\n')
        for session in ('', 'outer'):
            self.assertEqual(self.call('phase', 'task', PATH='bin', RUN_IN=str(here),
                                       HARNESS_CHECK_SESSION=session).stdout, b'explicit\n')

    def test_r8_handshake_deadline(self):
        with self.active('phase', 'true', FAULT='blocked') as gate:
            self.assertEqual(self.line(gate), b'blocked')
            start = time.monotonic()
            self.assertEqual(gate.wait(timeout=7), 2)
            self.assertAlmostEqual(time.monotonic()-start, 5, delta=0.5)
            self.assertIn(b'handshake failed', gate.stderr.read())

    def test_r8_worker_deadline(self):
        # A parent reads the nonce but never authorizes exec by unlinking the channel.
        key = 'b'*32
        fifo = self.root / f'setsid-{os.getpid()}-{"a"*32}'
        os.mkfifo(fifo, 0o600)
        reader = os.open(fifo, os.O_RDONLY | os.O_NONBLOCK)
        self.addCleanup(os.close, reader)
        start = time.monotonic()
        err = self.call('check-worker', 'setsid', 'touch', 'ran', code=2,
                        _SMFF_CHANNEL=str(fifo), _SMFF_KEY=key).stderr
        self.assertAlmostEqual(time.monotonic()-start, 5, delta=0.5)
        self.assertEqual(os.read(reader, 100), key.encode())
        self.assertIn(b'channel still linked', err)
        self.assertFalse((self.root / 'ran').exists())

    def test_r8_dead_and_live_channels(self):
        with self.active('phase', 'true', FAULT='blocked') as live:
            self.assertEqual(self.line(live), b'blocked')
            current, = [p for p in self.locks.iterdir() if p.is_fifo()]
            with self.active('phase', 'true', FAULT='blocked') as gate:
                self.assertEqual(self.line(gate), b'blocked')
                stale, = [p for p in self.locks.iterdir() if p.is_fifo() and p != current]
                gate.kill()
                gate.communicate(timeout=5)
            self.assertTrue(stale.is_fifo())
            other = self.locks / f'setsid-{gate.pid}-{"c"*32}'
            other.write_text('leave me')
            os.mkfifo(self.locks / 'unrelated')
            # Keep a reader open, as if a worker were still waiting for the dead
            # parent. The sweeper's unlink must never authorize its command.
            reader = os.open(stale, os.O_RDWR | os.O_NONBLOCK)
            self.addCleanup(os.close, reader)
            env = dict(self.env, _SMFF_CHANNEL=str(stale), _SMFF_KEY='d'*32)
            with sp.Popen([DRIVER, 'check-worker', 'setsid', 'touch', 'ran'], cwd=self.root, env=env, stderr=sp.PIPE) as worker:
                self.assertTrue(select.select([reader], [], [], 3)[0])
                self.assertEqual(os.read(reader, 32), b'd'*32)
                self.call('delivery', 'true', HARNESS_CHECK_POOL='verify')
                self.assertEqual(worker.wait(timeout=3), 2)
                self.assertIn(b'lost its supervisor', worker.stderr.read())
                self.assertFalse((self.root / 'ran').exists())
            self.assertTrue(current.is_fifo())
        self.assertFalse(stale.exists())
        self.assertTrue((self.locks / 'unrelated').is_fifo())
        self.assertEqual(other.read_text(), 'leave me')

    def test_r4_channel_directory(self):
        self.locks.mkdir(mode=0o700)
        (self.locks / 'checks.gate').touch()
        self.locks.chmod(0o500)
        try:
            err = self.call('delivery', 'true', code=2).stderr
            self.assertIn(os.fsencode(self.locks), err)
            self.assertNotIn(b"'true'", err)
        finally:
            self.locks.chmod(0o700)

    def test_r7_both_languages_hold_a_phase(self):
        # The second slot is the Rust one. Python may take neither a third slot nor the gate.
        from unittest.mock import patch
        with patch.object(tempfile, 'gettempdir', return_value=self.env['TMPDIR']), \
                patch.dict(os.environ, HARNESS_CHECK_WAIT_SECONDS='1'):
            with py.slot(), self.active('phase', 'sh', '-c', 'echo held; read go') as rust:
                self.assertEqual(self.line(rust), b'held')
                for delivery in [False, True]:
                    with self.assertRaises(TimeoutError), py.slot(delivery=delivery):
                        self.fail('unexpected admission')
                self.assertEqual(rust.communicate(b'ok\n', timeout=6)[0], b'')
                self.assertEqual(rust.returncode, 0)
            with py.slot(), py.slot():
                self.call('phase', 'true', code=2, HARNESS_CHECK_WAIT_SECONDS='1')
            with self.active('delivery', 'sh', '-c', 'echo held; read go') as rust:
                self.assertEqual(self.line(rust), b'held')
                with self.assertRaises(TimeoutError), py.slot():
                    self.fail('delivery did not exclude a phase')
                rust.communicate(b'ok\n', timeout=6)
            with py.slot(delivery=True):
                pass

    def test_r7_gate_and_priority(self):
        tree(self.root)
        reference = f'''import os, sys
sys.path.insert(0, {LIB!r})
import check_resources
check_resources.background()
print(os.getpriority(os.PRIO_PROCESS,0))
'''
        script(self.root / 'ionice', '#!/bin/sh\necho "$@" > priority\n')
        for mode in ('1', 'wrong'):
            out = self.call('check-turn', PY, '-c', 'import os;print(os.getpriority(os.PRIO_PROCESS,0))',
                            PATH=f'{self.root}:{self.env["PATH"]}', HARNESS_CHECK_BACKGROUND=mode)
            expected = sp.check_output([PY, '-B', '-c', reference], env=dict(self.env, HARNESS_CHECK_BACKGROUND=mode))
            self.assertEqual(out.stdout, expected)
            record = self.root / 'priority'
            self.assertEqual(record.exists(), mode == '1')
            if record.exists():
                self.assertRegex(record.read_text(), r'^-c 3 -p \d+\n$')
                record.unlink()
        (self.root / '.agents/program/source').write_text('b'*64)
        self.assertIn(b'needs the program', self.call('check-turn', 'touch', 'ran', code=2).stderr)
        self.assertFalse((self.root / 'ran').exists())

    def test_r4_unknown(self):
        marker = dict(file='Judge checks presence without opening the marker.',
                      oversize='Marker size does not determine checkout status.',
                      fifo='A FIFO also marks the checkout by its presence.')
        cases = []
        for bad in (False, True):
            root = self.root / str(bad)
            tree(root)
            script(root / 'task', '#!/bin/sh\nexit 0\n')
            locks = root / 'tmp' / LOCKS
            locks.mkdir(mode=0o700, parents=True)
            (locks / 'checks.gate').write_bytes(b'bad' if bad else b'')
            if bad:
                cases.append(dict(project=root, expected_exit=BAD, decides=f'tmp/{LOCKS}/checks.gate'))
            else:
                cases.append(dict(project=root, may_unsee={'rs/smff/Cargo.toml': marker}))
        # Keep the real locks in each unseen copy, alongside the manifest that selects the supervisor.
        cmd = ['sh', '-c', 'export TMPDIR="$PWD/tmp"; exec "$1" check-turn ./task', 'sh', DRIVER]
        self.assertEqual(unseen.check(cmd, cases), 48)
        self.locks.mkdir(mode=0o700)
        for suffix in ('gate', '0', '1'):
            lock = self.locks / ('checks.'+suffix)
            lock.unlink(missing_ok=True)
            lock.symlink_to('/dev/null')
            self.assertIn(os.fsencode(lock), self.call('phase', 'true', code=2).stderr)
            lock.unlink()

    def test_r8_signals(self):
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            with self.subTest(sig=sig):
                # Stop during handshake, while the actual check runs, and during cleanup.
                with self.active('delivery', 'true', FAULT='blocked') as gate:
                    self.assertEqual(self.line(gate), b'blocked')
                    gate.send_signal(sig)
                    self.assertEqual(gate.wait(timeout=6), 128+sig)
                for during in [True, False]:
                    with self.active('delivery', PY, '-c', STOP, str(int(during))) as gate:
                        self.assertEqual(self.line(gate), b'live')
                        if during:
                            gate.send_signal(sig)
                        else:
                            gate.stdin.write(b'go\n')
                            gate.stdin.flush()
                        self.assertEqual(self.line(gate), b'term')
                        gate.send_signal(signal.SIGHUP if during else sig)
                        self.assertEqual(gate.wait(timeout=6), 128+sig)
                        self.assertEqual(gate.communicate(timeout=3)[0], b'')

    @contextmanager
    def waiting(self):
        machine.prepare(self.world, 'turn-held')
        (self.locks / 'checks.1').unlink(missing_ok=True)
        with machine.held(self.world, 'turn-held'), self.active('phase', 'touch', 'ran') as gate:
            until = time.monotonic()+6
            while not (self.locks / 'checks.1').exists():
                self.assertLess(time.monotonic(), until)
                select.select([], [], [], 0.01)
            yield gate
        self.assertFalse((self.root / 'ran').exists())

    def test_r7_replaced_gate(self):
        with self.waiting() as gate:
            lock = self.locks / 'checks.gate'
            lock.unlink()
            lock.touch()
            self.assertIn(b'checks.gate', gate.communicate(timeout=5)[1])
            self.assertEqual(gate.returncode, 2)

    def test_r7_wait_is_interruptible(self):
        for sig in (signal.SIGINT, signal.SIGHUP, signal.SIGTERM):
            with self.waiting() as gate:
                gate.send_signal(sig)
                self.assertEqual(gate.wait(timeout=3), 128+sig)


def tree(root):
    for name, value in {
        'rs/smff/Cargo.toml': '', '.agents/program/source': 'a'*64, '.agents/agentic.json': '{}',
        '.agents/schemas/modules.json': json.dumps(dict(format_version=1, on_by_default=[], modules=dict(
            pace=dict(paths=[], settings=['check_plan.enabled'], purpose='plan', commands=[]))))
    }.items():
        place = root / name
        place.parent.mkdir(parents=True, exist_ok=True)
        place.write_text(value)


STOP = '''import os, signal, sys
signal.signal(signal.SIGTERM, lambda *_: os.write(1,b"term\\n"))
if sys.argv[1] == "0" and os.fork():
    sys.stdin.readline()
    sys.exit(0)
signal.alarm(12)
print("live", flush=True)
while True: signal.pause()
'''


if __name__ == '__main__':
    unittest.main()
