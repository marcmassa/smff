"""FEAT-024 T14. No container tools or sockets. Every command uses a private registry."""
from contextlib import contextmanager, ExitStack
import fcntl
import json
import os
from pathlib import Path
import select
import shutil
import signal
import subprocess as sp
import sys
import time
import unittest
import uuid

import rs_probe
import twins
import unseen
from program_support import ROOT, script
from twins import projects, observe

PY = sys.executable
LIB = str(ROOT / '.agents/lib')
LOCKS = f'harness-checks-{os.getuid()}'
BAD = dict(code=2, reason='The declaration or registry is invalid')
FAILED = dict(code=1, reason='The stack could not start')
ORACLE = [PY, '-B', str(Path(__file__).with_suffix('.oracle').resolve()), LIB]


def setUpModule(instrument=None):
    global DRIVER
    work, env = rs_probe._workspace()
    tools = work / 'bin'
    stub = Path(__file__).with_suffix('.docker').read_text()
    script(tools / 'docker', f'#!{PY} -B\n' + stub)
    previous = os.environ['PATH']
    os.environ['PATH'] = f'{tools}:{previous}'
    unittest.addModuleCleanup(os.environ.__setitem__, 'PATH', previous)

    def verify():
        unexpected = tools / 'unexpected'
        if unexpected.exists():
            raise AssertionError('unexpected docker invocation ' + unexpected.read_text())
    unittest.addModuleCleanup(verify)
    if sys.platform == 'darwin':
        env['SDKROOT'] = sp.check_output(['/usr/bin/xcrun', '--show-sdk-path'], text=True, stderr=sp.PIPE).strip()
    rs = work / 'rs'
    shutil.copytree(ROOT / 'rs', rs, ignore=shutil.ignore_patterns('target'))
    (rs / 'checks/examples').mkdir(exist_ok=True)
    shutil.copyfile(Path(__file__).with_suffix('.rs'), rs / 'checks/examples/stacks.rs')
    if instrument:
        instrument(rs / 'checks/src/stacks.rs')
    env['CARGO_PROFILE_DEV_DEBUG'] = '0'
    rs_probe.invoke(rs, 'cargo', 'build', '--offline', '--locked', '-j1', '-p', 'checks', '--example', 'stacks',
                    env=env, timeout=110)
    DRIVER = [str(rs / 'target/debug/examples/stacks')]


def declare(*entries):
    return json.dumps(dict(test_stacks=entries))


class Harness(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.world = stack.enter_context(projects.temporary('empty'))
        self.root = self.world / 'project'
        self.registry = self.world / 'tmp' / LOCKS / 'stacks.json'
        self.mark = 'stack-' + uuid.uuid4().hex
        self.env = dict(observe.environment(self.world), EXPECT_ROOT=str(self.root), PROJECT=str(self.root),
                        REGISTRY=str(self.registry), MARK=self.mark, RAW=b'\xff', GIT_SENTINEL='kept')
        self.env['HARNESS_DECL'] = declare(self.service(), self.service('broker'))
        os.mkfifo(self.root / 'events')
        self.events = os.open(self.root / 'events', os.O_RDWR | os.O_NONBLOCK)
        self.addCleanup(os.close, self.events)

    def service(self, key='db', seconds=8):
        def command(action):
            return ['docker', 'compose', '-f', 'a file;$', action, key, self.mark]
        return dict(id=key, up=command('up'), down=command('down'), timeout_seconds=seconds)

    def call(self, *args, driver=None, code=0, **env):
        done = sp.run([*(driver or DRIVER), *args], env=dict(self.env, **env), cwd=self.world,
                      timeout=14, capture_output=True)
        self.assertEqual(done.returncode, code, (args, done.stdout, done.stderr))
        return done

    @contextmanager
    def active(self, *args, driver=None, **env):
        with sp.Popen([*(driver or DRIVER), *args], env=dict(self.env, **env), cwd=self.world,
                      start_new_session=True, bufsize=0, stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.PIPE) as gate:
            try:
                yield gate
            finally:
                if gate.poll() is None:
                    gate.kill()
                    gate.wait(timeout=3)

    def ready(self, gate, event=False):
        fd = self.events if event else gate.stdout
        if not select.select([fd], [], [], 5)[0]:
            self.fail(gate.communicate(timeout=10))
        if event:
            return int(os.read(fd, 64))
        line = fd.readline()
        if not line:
            self.fail(gate.communicate(timeout=3))
        return line.strip()

    def records(self):
        return json.loads(self.registry.read_bytes())

    def log(self):
        path = self.root / 'log'
        return [s.split() for s in path.read_text().splitlines()] if path.exists() else []

    def gone(self, pid):
        until = time.monotonic() + 2
        while time.monotonic() < until:
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return
            os.sched_yield()
        self.fail(f'process {pid} survived')

    def dead(self):
        with sp.Popen(['true']) as process:
            process.wait(timeout=3)
        return dict(pid=process.pid, root=str(self.root), name=f'old-db-{process.pid}', down=self.service()['down'])


class Stacks(Harness):
    def test_r2_twins(self):
        valid = dict(id='db', up=['true'], down=['true'])
        def case(name, kind, *args, stacks=None, exit=None, normalize=None):
            row = dict(name=name, project='stack' if stacks is None else 'empty', kind=kind, args=list(args))
            if stacks is not None:
                row['env'] = dict(HARNESS_DECL=declare(*stacks))
            if exit:
                row['expected_exit'] = exit
            if normalize:
                row['normalize'] = [dict(field='stdout', value='pid', after='-db-', reason='Run-specific stack name')]
            return row
        output = " noisy\r\n BAD-KEY=yes\n NO=first\u2028NO=second\x1c _X2= =ט= \vA=\n9A=b\x85Å=abc\nlower=z\n"
        raw = ['sh', '-c', "printf '%s' \"$1\"; printf 'RAW=\\377\\n'; echo ERR=no >&2", 'sh', output]
        cases = [
            case('real consumer', 'normal', 'check', 'check'),
            case('never used', 'normal', stacks=[valid]),
            case('assignments', 'normal', 'db', stacks=[dict(valid, up=raw)], normalize=True),
            case('override', 'normal', 'db', stacks=[dict(valid, up=['echo', 'HARNESS_STACK_NAME=project'])]),
            case('undeclared', 'broken', 'missing', stacks=[], exit=BAD),
            case('duplicate', 'hostile', stacks=[valid, valid], exit=BAD),
            case('failed once', 'broken', 'db', 'db', stacks=[
                dict(valid, up=['sh', '-c', 'echo ignored; echo refused >&2; exit 3'])], exit=FAILED),
            case('missing tool', 'broken', 'db', stacks=[dict(valid, up=['./absent'])], exit=FAILED),
        ]
        for change in (dict(id='Bad'), dict(id=''), dict(id=4), dict(id='-a'), dict(up=[]), dict(down=['x', 1]),
                       dict(timeout_seconds=True), dict(timeout_seconds=0), dict(timeout_seconds=1.5)):
            cases.append(case(str(change), 'hostile', stacks=[dict(valid, **change)], exit=BAD))
        twins.check(dict(command='stacks', cases=cases, git=False), python=ORACLE, rust=DRIVER, timeout=8)

    def test_r2_commands_and_order(self):
        for planned in (False, True):
            with self.active('broker', 'db', 'broker', HOLD='1', REGISTERED='1',
                             **({'PLANNED': '1'} if planned else {})) as gate:
                one = json.loads(self.ready(gate))
                out, err = gate.communicate(b'x', timeout=6)
                self.assertEqual((gate.returncode, err), (0, b''))
                two, again = map(json.loads, out.splitlines())
                self.assertEqual(one, again)
                self.assertNotEqual(one['SERVICE'], two['SERVICE'])
                names = [f'project-{key}-{gate.pid}' for key in ('broker', 'db')]
                self.assertEqual([one['HARNESS_STACK_NAME'], two['HARNESS_STACK_NAME']], names)
                rows = self.log()[-4:]
                self.assertEqual([r[:2] for r in rows], [[a, n] for a in ('up', 'down') for n in names])
                for _, _, pid, sid in rows:
                    self.assertEqual(int(sid), gate.pid if planned else int(pid))
            self.assertEqual(self.records(), [])
            self.assertFalse(list(self.root.glob('4300?')))

    def test_r8_failed_start_rollback_and_failure_tail(self):
        done = self.call('db', 'db', UP='fail', DOWN='fail', code=1)
        self.assertEqual(done.stdout, b'')
        self.assertEqual(done.stderr.count(('stack db did not start (exit 3):\n' + 'é'*1499+'!').encode()), 2)
        self.assertIn(b'stop exited 3:\nfirst-middle-last', done.stderr)
        self.assertEqual([r[0] for r in self.log()], ['up', 'down'])
        self.assertEqual(self.records(), [])
        self.assertIn(b'exit -15', self.call('db', UP='signal', code=1).stderr)

    def test_r8_down_failure_warns_and_continues(self):
        err = self.call('db', 'broker', DOWN='fail').stderr
        self.assertEqual(err.count(b'stop exited 3:\nfirst-middle-last'), 2)
        self.assertEqual(self.records(), [])
        absent = dict(self.service(), down=['./missing'])
        self.assertIn(b'could not be stopped', self.call('db', HARNESS_DECL=declare(absent)).stderr)

    def test_r7_live_pair_and_dead_peer_both_directions(self):
        for first, second in [(ORACLE, DRIVER), (DRIVER, ORACLE)]:
            with self.active('db', driver=first, HOLD='1') as a:
                left = json.loads(self.ready(a))
                with self.active('db', driver=second, HOLD='1') as b:
                    right = json.loads(self.ready(b))
                    for key in ('SERVICE', 'HARNESS_STACK_NAME'):
                        self.assertNotEqual(left[key], right[key])
                    both = self.records()
                    self.assertEqual([v['pid'] for v in both], [a.pid, b.pid])
                    self.assertEqual(self.registry.read_text(), json.dumps(both, indent=1, sort_keys=True))
                    self.assertFalse(self.call('sweep', driver=second).stderr)
                    self.assertEqual(self.records(), both)
                    a.kill()
                    a.wait(timeout=3)
                    note = self.call('sweep', driver=second, PROJECT=str(self.world)).stderr
                    self.assertIn(('[NOTE] stopped stack ' + left['HARNESS_STACK_NAME']).encode(), note)
                    self.assertEqual(self.records(), both[1:])
                    self.assertEqual([s.read_text() for s in self.root.glob('4300?')], [right['HARNESS_STACK_NAME']])
                    self.assertEqual(b.communicate(b'x', timeout=5), (b'', b''))
                    self.assertEqual(b.returncode, 0)
            self.assertEqual(self.records(), [])
            self.assertFalse(list(self.root.glob('4300?')))

    def test_r7_owner_only_and_live_pid(self):
        self.assertEqual(self.call('alive', '1').stdout, b'true\n')
        self.call('alive', '-1', code=2)
        self.call('alive', '0', code=2)
        with self.active('db', HOLD='1') as old:
            self.ready(old)
            old.kill()
            old.wait(timeout=3)
        with self.active('broker', HOLD='1') as busy:
            self.ready(busy)
            self.call('sweep', str(busy.pid))
            self.assertEqual([r['pid'] for r in self.records()], [old.pid])
            self.assertIsNone(busy.poll())
            busy.kill()
            busy.wait(timeout=3)
        self.call('sweep')
        self.assertEqual(self.records(), [])

    def test_r7_locked_through_sweep(self):
        self.registry.parent.mkdir(mode=0o700)
        self.registry.write_text(json.dumps([self.dead()]))
        with self.active('sweep', DOWN='hold') as sweep:
            self.ready(sweep, event=True)
            with self.registry.open('r+') as handle, self.assertRaises(BlockingIOError):
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.assertIn(b'stopped stack', sweep.communicate(b'x', timeout=5)[1])
        self.assertEqual(self.records(), [])

    def test_r4_r7_malformed_entries(self):
        self.registry.parent.mkdir(mode=0o700)
        entry = self.dead()
        bad = [dict(entry, **fields) for fields in (dict(pid='1'), dict(pid=True), dict(pid=0), dict(pid=-5),
               dict(root='.'), dict(root=0), dict(name=[]), dict(timeout=False), dict(down=[]), dict(down=[1]))]
        bad.append({k: v for k, v in entry.items() if k != 'down'})
        self.registry.write_text(json.dumps([None, *bad, dict(entry, failed=True, pid=0),
                                             dict(entry, root=str(self.root/'gone'))]))
        err = self.call('sweep').stderr
        self.assertEqual(err.count(b'invalid stack'), len(bad)+1)
        self.assertIn(b'is gone', err)
        self.assertIn(b'failed stop', err)
        self.assertEqual(self.records(), bad)
        self.assertFalse(self.log())

    def test_r4_r7_untrusted_registry(self):
        self.registry.parent.mkdir(mode=0o700)
        real = self.world / 'record'
        real.write_text(json.dumps([self.dead()]))
        for fault in ('link', 'hard', 'fifo', 'folder', 'group', 'other', 'large'):
            with self.subTest(fault=fault):
                if fault == 'link':
                    self.registry.symlink_to(real)
                elif fault == 'hard':
                    os.link(real, self.registry)
                elif fault == 'fifo':
                    os.mkfifo(self.registry)
                else:
                    shutil.copyfile(real, self.registry)
                    if fault == 'folder':
                        self.registry.parent.chmod(0o750)
                    elif fault == 'large':
                        with self.registry.open('ab') as stream:
                            stream.write(b' ' * 8_000_001)
                    else:
                        self.registry.chmod(0o620 if fault == 'group' else 0o602)
                self.assertIn(b'stack registry unavailable', self.call('sweep').stderr)
                msg = b'check lock directory' if fault == 'folder' else b'stacks.json'
                self.assertIn(msg, self.call('db', code=2).stderr)
                self.assertFalse(self.log())
                self.registry.parent.chmod(0o700)
                self.registry.unlink()

    def test_r4_unseen(self):
        cases = []
        name = f'tmp/{LOCKS}/stacks.json'
        for bad in (False, True):
            root = self.root / str(bad)
            registry = root / name
            registry.parent.mkdir(mode=0o700, parents=True)
            registry.write_bytes(b'[]')
            registry.chmod(0o622 if bad else 0o600)
            cases.append(dict(project=root, **(dict(expected_exit=BAD, decides=name) if bad else {})))
        decl = declare(dict(id='db', up=['true'], down=['true']))
        command = ['sh', '-c', 'export TMPDIR="$PWD/tmp" HARNESS_DECL="$1"; exec "$2" db', 'sh', decl, *DRIVER]
        self.assertEqual(unseen.check(command, cases), 8)

    def test_r4_r8_registry_lost_after_up(self):
        for folder in (False, True):
            with self.active('db', HOLD='1') as gate:
                self.ready(gate)
                place = self.registry.parent if folder else self.registry
                place.chmod(0o750 if folder else 0o622)
                err = gate.communicate(b'x', timeout=5)[1]
                self.assertEqual(gate.returncode, 2)
                self.assertIn(b'check lock' if folder else b'stacks.json', err)
                self.assertEqual([r[0] for r in self.log()[-2:]], ['up', 'down'])
                self.assertEqual(self.records()[0]['pid'], gate.pid)
                place.chmod(0o700 if folder else 0o600)
                self.registry.unlink()

    def test_r8_only_our_group_and_first_signal(self):
        with sp.Popen(['sh', '-c', 'read line'], stdin=sp.PIPE, start_new_session=True) as other:
            with self.active('db', PLANNED='1', UP='wait', DOWN='hold') as gate:
                child = self.ready(gate, event=True)
                gate.terminate()
                self.ready(gate, event=True)  # down may finish even after the second signal
                gate.send_signal(signal.SIGINT)
                gate.communicate(b'x', timeout=5)
                self.assertEqual(gate.returncode, 143)
                self.gone(child)
                self.assertIsNone(other.poll())
                self.assertEqual(self.records(), [])
                self.assertEqual([r[0] for r in self.log()], ['up', 'down'])

    def test_r8_timeout(self):
        for action, mode, exit in [('UP', 'left', 1), ('DOWN', 'closed', 0)]:
            with self.active('db', HARNESS_DECL=declare(self.service(seconds=1)), **{action: mode}) as gate:
                pid = self.ready(gate, event=True)
                err = gate.communicate(timeout=13)[1]
                self.assertEqual(gate.returncode, exit, err)
                self.assertIn(b'timed out after 1 seconds', err)
                self.assertIn(b'exit 124' if action == 'UP' else b'could not be stopped', err)
                self.gone(pid)
                self.assertEqual(self.records(), [])
                self.assertEqual([r[0] for r in self.log()[-2:]], ['up', 'down'])

        self.no_mark()

    def test_r8_signals(self):
        for sig in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM):
            for planned in (False, True):
                for moment in ('before', 'up', 'using', 'down'):
                    with self.subTest(sig=sig, planned=planned, moment=moment):
                        opts = {'PLANNED': '1'} if planned else {}
                        opts.update(dict(before={}, up=dict(UP='wait'), using=dict(HOLD='1'),
                                         down=dict(DOWN='hold' if planned else 'wait'))[moment])
                        with self.active('before' if moment == 'before' else 'db', **opts) as gate:
                            event = moment in ('up', 'down')
                            ack = self.ready(gate, event)
                            gate.send_signal(sig)
                            err = gate.communicate(b'x', timeout=9)[1]
                            self.assertEqual(gate.returncode, 128+sig, err)
                            if event:
                                self.gone(ack)
                            if not planned and event:
                                self.assertEqual([v['pid'] for v in self.records()], [gate.pid])
                                self.call('sweep')
                            if moment != 'before':
                                self.assertEqual(self.records(), [])
                                self.assertFalse(list(self.root.glob('4300?')))
                            calls = [r[0] for r in self.log() if r[1].endswith(f'-{gate.pid}')]
                            expected = [] if moment == 'before' else ['up', 'down']
                            if moment == 'down' and not planned:
                                expected.append('down')
                            self.assertEqual(calls, expected)
        self.no_mark()

    def no_mark(self):
        try:
            listing = sp.check_output(['ps', '-axww', '-o', 'command='], timeout=5)
        except PermissionError:
            return  # The separate real-ps case reports this sandbox restriction.
        self.assertNotIn(self.mark.encode(), listing)

    def test_r8_real_ps(self):
        try:
            sp.run(['ps', '-p', str(os.getpid())], check=True, stdout=sp.DEVNULL)
        except PermissionError:
            self.skipTest('run with system ps permitted')
        with self.active('db', UP='wait') as gate:
            self.ready(gate, event=True)
            self.assertIn(self.mark.encode(), sp.check_output(['ps', '-axww', '-o', 'command='], timeout=5))
            gate.terminate()
            self.assertEqual(gate.wait(timeout=9), 143)
        self.call('sweep')
        self.no_mark()


if __name__ == '__main__':
    unittest.main()
