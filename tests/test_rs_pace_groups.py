"""FEAT-024 T24. Supervisor, planner, independent process groups and stack commands."""
from contextlib import contextmanager, suppress
import fcntl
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
import uuid

import rs_probe
import twins
from program_support import ROOT, script
from twins import observe
from unittest.mock import patch

PY = sys.executable
FIXTURE = str(Path(__file__).resolve().with_suffix('.fixture'))
SIGNALS = (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)
WARNING = b'[WARN] ps unavailable, RSS and CPU sampling disabled for this run\n'
ORACLE = [PY, '-B', '-c', f'''
import os, subprocess, sys
sys.path.insert(0, {str(ROOT / ".agents/lib")!r})
import check_groups, check_resources
try:
    sys.exit(check_resources.run(sys.argv[1:], os.environ, delivery=True, supervise=check_groups.supervise,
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
    env['CARGO_PROFILE_DEV_DEBUG'] = '0'
    if sys.platform == 'darwin':
        env['SDKROOT'] = sp.check_output(['/usr/bin/xcrun', '--show-sdk-path'], text=True, stderr=sp.PIPE).strip()
    rs = work / 'rs'
    shutil.copytree(ROOT / 'rs', rs, ignore=shutil.ignore_patterns('target'))
    with (rs/'pace/src/planner.rs').open('a') as source:
        source.write(Path(__file__).with_suffix('.hooks').read_text())
    # Freeze the worker only after the parent has verified the nonce and session.
    session = rs/'checks/src/session.rs'
    point = 'if process::getppid() != Some(parent)'
    session.write_text(session.read_text().replace(point, r'''
    if env::var("MODE").as_deref() == Ok("connected") {
        OpenOptions::new().write(true).open("events")?.write_all(format!("connected {}\n", id()).as_bytes())?;
        OpenOptions::new().read(true).open("go")?.read_exact(&mut [0])?;
    }
    '''+point))
    # Let the recorded group fork *after* the verification list, still
    # before the kernel membership tests and real signal delivery.
    turns = rs/'checks/src/turns.rs'
    listed = 'let fresh = sample(leader, first.seconds)?;'
    turns.write_text(turns.read_text().replace(listed, listed+r'''
    if sig == Signal::KILL && env::var("MODE").as_deref() == Ok("chain")
        && File::create_new("listed").is_ok() {
        OpenOptions::new().write(true).open("events")?.write_all(format!("listed {}\n", id()).as_bytes())?;
        io::Read::read_exact(&mut File::open("go")?, &mut [0])?;
    }
    '''))
    groups = rs/'pace/src/groups.rs'
    spawn = 'let mut child = turns::spawn_planned(run)?;'
    groups.write_text(groups.read_text().replace(spawn,
        spawn+' if std::env::var("MODE").as_deref() == Ok("connected") { eprintln!("handed off"); }'))
    (rs / 'pace/examples').mkdir(exist_ok=True)
    shutil.copyfile(Path(__file__).with_suffix('.rs'), rs / 'pace/examples/groups.rs')
    try:
        rs_probe.invoke(rs, 'cargo', 'build', '--offline', '--locked', '-j1', '-p', 'pace', '--example', 'groups',
                    env=env, timeout=110)
    except sp.CalledProcessError as e:
        print(e.stderr, e.stdout)
        raise
    DRIVER = str(rs / 'target/debug/examples/groups')


def identities(root, kill=False):
    """Only our actors hold these unique files locked. Recheck both identities at cleanup."""
    found = {}
    for path in root.glob('*.live'):
        pid = int(path.name.split('.')[0])
        with path.open() as stream:
            try:
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                found[pid] = path.name
                if kill:
                    with suppress(ProcessLookupError):
                        if stream.read().split() == [str(os.getsid(pid)), str(os.getpgid(pid))]:
                            os.kill(pid, signal.SIGKILL)
    return found


class Harness(unittest.TestCase):
    @contextmanager
    def gate(self, mode, *, planner=True, real=False, other=None, timeout=9000, wrapper=False, twice=False, errors=None):
        with tempfile.TemporaryDirectory() as folder:
            world = Path(folder).resolve()
            self.root = root = world / 'project'
            for path in (root, world/'home', world/'tmp'):
                path.mkdir()
            self.mode = mode
            self.locks = world / 'tmp' / f'harness-checks-{os.getuid()}'
            env = observe.environment(world)
            mark = 'check-' + uuid.uuid4().hex
            for name in ('events', 'go', 'second', 'death'):
                os.mkfifo(root/name)
            if mode not in ('missing','lost-ps') and not real:
                (root/'ps').symlink_to(DRIVER)
            script(root/'cargo', '#!/bin/sh\nexec "$PY" "$FIXTURE" cargo "$@"\n')
            if twice:
                env['TWICE'] = 'yes'
            if other:
                env['OTHER'] = str(other.pid)
            def actor(name):
                return [PY, FIXTURE, name, mark]
            stack = dict(id='service', up=actor('up'), down=actor('down'), timeout_seconds=35 if mode=="hang" else 6)
            env.update(MARK=mark, MODE=mode, PY=PY, FIXTURE=FIXTURE, STACK=json.dumps(dict(test_stacks=[stack])),
                       PATH=str(root)+(':'+env['PATH'] if real else ''), HARNESS_TEST_MS=str(timeout),
                       HARNESS_CHECK_RSS_MIB='32' if mode in ('rss', 'realrss') else '60' if mode=='slow' else '256', HARNESS_CHECK_CORES='1')
            cmd = [DRIVER, 'planner', *actor('check')] if planner else actor('leader')
            if mode == 'nested':
                cmd = [DRIVER, 'planner', *cmd]
            if mode.startswith('pair'):
                cmd = [*actor('pair'), DRIVER]
            if mode in ('no-end', 'poison'):
                cmd = [DRIVER, 'planner', '/usr/bin/true']
            if wrapper:
                (root/'local').mkdir()
                setup = {'tmp':'export TMPDIR="$PWD/local"; ', 'no-session':'export HARNESS_CHECK_SESSION=unknown; '}
                body = setup.get(mode, '')+'"$@" 9>&-; exit $?'
                cmd = [*actor('shell'), '-c', body, 'shell', *cmd]
            self.events = {}
            self.buffer = b''
            self.reader = os.open(root/'events', os.O_RDWR)
            self.go = os.open(root/'go', os.O_RDWR)
            self.second = os.open(root/'second', os.O_RDWR)
            self.log = root/'log'
            try:
                with self.log.open('wb') as log:
                    self.proc = sp.Popen([DRIVER, 'turn', *cmd], cwd=root, env=env, start_new_session=True,
                                         stdin=sp.DEVNULL, stdout=sp.PIPE, stderr=log if errors is None else errors)
                try:
                    yield self.proc
                    self.assertTrue(select.select([self.proc.stdout], [], [], 2)[0], identities(root))
                    self.assertEqual(os.read(self.proc.stdout.fileno(), 1), b'')
                    self.assertFalse(identities(root), self.log.read_bytes())
                    if real:
                        listing = sp.check_output(['ps', '-axww', '-o', 'command='], timeout=5)
                        self.assertNotIn(mark.encode(), listing)
                finally:
                    if self.proc.poll() is None:
                        self.proc.kill()
                        self.proc.wait(timeout=4)
                    os.write(self.go, b'xxxxxxxx')
                    self.proc.stdout.close()
                    identities(root, kill=True)
            finally:
                os.close(self.reader)
                os.close(self.go)
                os.close(self.second)

    def event(self, word, limit=6):
        until = time.monotonic() + limit
        while word not in self.events:
            left = until-time.monotonic()
            if left <= 0 or not select.select([self.reader], [], [], left)[0]:
                self.fail((word, self.events, self.proc.poll(), self.log.read_bytes()))
            self.buffer += os.read(self.reader, 4096)
            while b'\n' in self.buffer:
                line, self.buffer = self.buffer.split(b'\n', 1)
                name, pid = line.decode().split()
                self.events[name] = int(pid)
        return self.events[word]

    def end(self, code, limit=9):
        got = self.proc.wait(timeout=limit)
        said = self.log.read_bytes()
        self.assertEqual(got, code, said)
        self.assertEqual(list(self.locks.glob('groups-*')), [])
        return said

    def down(self, remaining=()):
        self.assertTrue((self.root/'stopped').is_file(), self.log.read_bytes())
        sid, pid, group = map(int, (self.root/'downs').read_text().split())
        self.assertEqual(group, pid)
        self.assertEqual(sid, pid if self.mode == 'stack-kill' and self.proc.returncode == 137 else self.event('planner'))
        self.assertEqual(json.loads((self.locks/'stacks.json').read_text()), list(remaining))

    def planner_signal(self, sig):
        number = self.event('planner')
        self.assertIn(number, identities(self.root))
        self.assertEqual(os.getsid(number), number)
        self.assertEqual(os.getpgid(number), number)
        os.kill(number, sig)

    def planner_kill(self):
        self.planner_signal(signal.SIGKILL)


class Stops(Harness):
    def test_r2_r8_twins(self):
        def case(name, kind, *args, code=0, project='checks', **env):
            result = dict(name=name, kind=kind, project=project, args=list(args), env=env)
            if code:
                result['expected_exit'] = dict(code=code, reason=name)
            return result
        cases = [
            case('planned command', 'normal', 'sh', '-c', 'test -f "$HARNESS_CHECK_GROUPS" && echo ok'),
            case('failed check', 'broken', 'sh', '-c', 'echo bad >&2; exit 7', code=7),
            case('killed leader', 'hostile', 'sh', '-c', 'kill -KILL $$', code=137),
            case('tool absent', 'broken', './absent-tool', code=2, project='tool-missing'),
            case('deadline', 'broken', './wait', 'hang', code=124, project='hang', HARNESS_TEST_MS='450'),
        ]
        try:
            native = sp.call(['ps','-p',str(os.getpid())], stdout=sp.DEVNULL, stderr=sp.DEVNULL) == 0
        except OSError:
            native = False
        if native:
            return twins.check(dict(command='check_groups', cases=cases, git=False), python=ORACLE, rust=[DRIVER,'turn'], timeout=9)
        # The sandbox denies system ps. Both sides see the same two real
        # identities. Only the deadline case still has a live command at ps.
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, PATH=folder+':'+os.environ['PATH']):
            marker = str(Path(folder)/'waiter')
            cases[-1]['args'] = [PY, '-c', '''
import fcntl, os, sys
live = open(sys.argv[1], 'w')
fcntl.flock(live, fcntl.LOCK_EX)
live.write(str(os.getpid()))
live.flush()
os.set_inheritable(live.fileno(), True)
os.execv(sys.argv[2], sys.argv[2:])
''', marker, *cases[-1]['args']]
            script(Path(folder)/'ps', f'''#!{PY}
import fcntl, os, sys
def row(pid):
    tail = ' Mon Dec 28 10:11:12 2026' if 'lstart' in sys.argv[-1] else ''
    print(pid, os.getpgid(pid), 'S 1 0'+tail)
row(os.getppid())
try:
    with open({marker!r}) as live:
        try:
            fcntl.flock(live, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            row(int(live.read()))
except (FileNotFoundError, ProcessLookupError):
    pass
''')
            twins.check(dict(command='check_groups', cases=cases, git=False), python=ORACLE, rust=[DRIVER,'turn'], timeout=9)

    def test_r8_each_signal_at_each_barrier(self):
        for mode in ('before', 'during', 'cargo', 'up', 'run', 'clean', 'down', 'stack', 'sweep'):
            for sig in SIGNALS:
                for twice in (False, True):
                    with self.subTest(mode=mode, sig=sig, twice=twice), self.gate(mode, planner=mode!='clean', twice=twice) as gate:
                        label = {'clean':'cleaning', 'stack':'run', 'sweep':'run'}.get(mode, mode)
                        self.event(label)
                        if mode == 'sweep':
                            self.planner_kill()
                            self.event('down')
                        if mode == 'clean':
                            # The leader has exited. Its zombie still reserves this SID.
                            leader, = self.root.glob('*.leader.live')
                            os.kill(int(leader.name.split('.')[0]), 0)
                        gate.send_signal(sig)
                        if mode == 'stack':
                            self.event('down')
                        if twice:
                            self.event('caught')
                            gate.send_signal(sig if mode != 'stack' else (signal.SIGINT if sig==signal.SIGTERM else signal.SIGTERM))
                            os.write(self.second, b'+')
                        if mode in ('before', 'clean', 'down', 'stack'):
                            os.write(self.go, b'+')
                        self.end(128+sig, limit=3 if mode=='sweep' else 9)
                        if mode == 'sweep':
                            self.assertFalse((self.root/'stopped').exists())
                            self.assertTrue(json.loads((self.locks/'stacks.json').read_text()))
                        if mode == 'cargo':
                            self.event('cargo-stopped')
                        if mode in ('before','during'):
                            self.assertFalse(list(self.root.glob('*.live')))
                        if mode in ('up','stack','down'):
                            self.down()

    def test_r8_shell_leader_exits_during_cargo(self):
        with self.gate('cargo', wrapper=True) as gate:
            self.event('cargo')
            self.event('shell-sampled')
            gate.terminate()
            self.end(143)
            self.event('cargo-stopped')

    def test_r8_planner_killed_sweeps_its_stacks(self):
        with self.gate('stack-kill'):
            self.event('run')
            # A general stale-owner sweep would also take this test's second stack.
            with sp.Popen([PY, '-c', 'pass']) as old:
                old.wait(timeout=3)
            registry = self.locks/'stacks.json'
            entries = json.loads(registry.read_text())
            other = dict(entries[0], pid=old.pid, name='previous-owner')
            registry.write_text(json.dumps([other, *entries]))
            self.planner_kill()
            self.assertIn(b'stopped stack', self.end(137))
            self.down([other])

    def test_r8_killed_supervisor_in_run_and_selector(self):
        for mode, shell in [('lost', True), ('lost', False), ('cargo',False), ('stack-kill', False)]:
            with self.subTest(mode=mode, shell=shell), self.gate(mode, wrapper=shell) as gate:
                self.event('cargo' if mode=='cargo' else 'run')
                gate.kill()
                self.assertEqual(gate.wait(timeout=2), -9)
                with (self.locks/'checks.gate').open() as turn:
                    fcntl.flock(turn, fcntl.LOCK_EX | fcntl.LOCK_NB)
                self.event('finished', limit=10)
                self.assertIn(b'the supervisor of this run is gone', self.log.read_bytes())
                if mode == 'cargo':
                    self.event('cargo-stopped')
                if mode == 'stack-kill':
                    self.down()

    def test_r8_frozen_planner(self):
        with self.gate('frozen') as gate:
            # Only the check holds this writer. EOF proves the supervisor
            # forced it while the planner could not run its own cleanup.
            fd = os.open(self.root/'death', os.O_RDONLY | os.O_NONBLOCK)
            try:
                self.event('run')
                self.planner_signal(signal.SIGSTOP)
                try:
                    start = time.monotonic()
                    gate.terminate()
                    self.assertTrue(select.select([fd], [], [], 6)[0])
                    self.assertEqual(os.read(fd, 1), b'')
                    self.assertGreaterEqual(time.monotonic()-start, 3)
                finally:
                    self.planner_signal(signal.SIGCONT)
                self.end(143)
            finally:
                os.close(fd)

    def test_r8_simple_shares_lists(self):
        with self.gate('simple', planner=False):
            self.end(0)
            self.assertLessEqual((self.root/'polls').stat().st_size, 6)

    def test_r8_plain_server_group_and_orphans(self):
        for mode in ('ordinary','left','orphan','late','ignore','check-time'):
            with self.subTest(mode=mode), self.gate(mode, planner=mode in ('left','check-time','ignore')) as gate:
                if mode in ('late','ignore'):
                    self.event('run')
                    gate.terminate()
                    self.end(143)
                    if mode == 'late':
                        self.event('forked')
                elif mode == 'check-time':
                    self.end(124)
                else:
                    said = self.end(0)
                    if mode == 'left':
                        self.assertIn(b'left=1', said)

    def test_r8_nested_stays_in_its_enclosing_group(self):
        with self.gate('nested'):
            self.assertIn(b'left=1', self.end(0))

    def test_r8_killed_planner_without_ps(self):
        with self.gate('lost-ps'):
            self.event('run')
            self.planner_kill()
            self.assertIn(b"could not inspect", self.end(137))

    def test_r8_missing_planner_end_is_not_a_pass(self):
        with self.gate('broken', planner=False):
            self.assertIn(b'planner did not finish', self.end(2))

    def test_r8_birth_rechecked_before_term(self):
        with self.gate('birth', planner=False):
            self.end(0)
            self.assertTrue((self.root/'seen').exists())
            self.assertFalse((self.root/'wrong-term').exists())

    def test_r8_foreign_session_in_notes_and_samples(self):
        with sp.Popen([PY, '-c', 'input()'], stdin=sp.PIPE, start_new_session=True) as other:
            try:
                for mode in ('foreign','foreign-failed'):
                    with self.gate(mode, planner=False, other=other):
                        said = self.end(0)
                        if mode == 'foreign-failed':
                            self.assertEqual(said.count(b'could not inspect'), 1)
                        self.assertIsNone(other.poll())
            finally:
                other.communicate(b'ok\n', timeout=3)


if __name__ == '__main__':
    unittest.main()
