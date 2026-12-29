"""R3/R4/R6/R7/R8. The recorded judge and the real verification turn."""
import fcntl
import os
from pathlib import Path
import runpy
import signal
import subprocess as sp
import sys
import time
import unittest

import factory_support as fs
import test_rs_integrate as suite
from test_rs_integrate import Repo, build, RS
from program_support import BOOT, start
from test_rs_story import Project, read
from twins import machine, observe
from twins.seed import document, put

# Return the factory error to the test without writing another diagnostic to the broken pipe.
PROBE = b'''
use std::path::Path;
use std::process::ExitCode;
use kernel::events::{Fields, Listener};

struct Sink;
impl Listener for Sink {
    fn place(&self) -> (&'static str, &'static str) { ("test", "test") }
    fn receive(&self, _: &Path, _: &str, _: Option<&Fields>, _: Option<&Fields>) -> base::error::Found<()> { Ok(()) }
}

fn main() -> ExitCode {
    let root = Path::new(".");
    let program = "a".repeat(64);
    let command = std::env::args().nth(1).unwrap();
    let code = match command.as_str() {
        "passed" => {
            let judge = kernel::judge::of(root, &program).unwrap();
            u8::from(!factory::verify::passed(&judge, "HEAD").unwrap().0)
        }
        "blob" => {
            let blob = kernel::candidate::regular_blob_at(root, "topic", "a.txt", "a").unwrap();
            u8::from(blob != b"original")
        }
        name => factory::serve(name, &["--invalid".into()], Some(&program), &[&Sink]).unwrap().unwrap_or(42),
    };
    ExitCode::from(code)
}
'''


class Kept(Repo):
    @classmethod
    def setUpClass(cls):
        suite.setUpModule()
        put(build.RS / 'factory/examples/receipt.rs', PROBE)
        build.rs_probe.invoke(build.RS, 'cargo', 'build', '--offline', '--locked', '-j2', '-p', 'factory', '--example', 'receipt',
                              env=build.BUILD_ENV, timeout=110)
        cls.driver = str(build.RS / 'target/debug/examples/receipt')

    def row(self, key=None, **fields):
        record = dict(result='pass', tree=fs.head(self.world, 'HEAD^{tree}'))
        record.update(fields)
        document(self.world / 'verify/verified.json', {key or self.head: record})

    def verify_cmd(self, *args, code=0):
        rc, out, err = fs.ask(self.world, [RS[0], 'verify', *args])
        self.assertEqual(rc, code, (out, err))
        return out

    def gate(self, code):
        self.assertEqual(fs.ask(self.world, [self.driver, 'passed'])[0], code)

    def test_r6_commit_status(self):
        for fields in (dict(judge='commit', program=fs.B), dict(judge='commit'), dict(program=fs.A)):
            with self.subTest(fields=fields):
                self.row(**fields)
                self.assertIn('[NONE]', self.verify_cmd('--status', code=3))

    def test_r6_commit_drain(self):
        self.row(judge='commit', program=fs.B)
        self.verify_cmd('--queue')
        self.assertIn('[PASS]', self.verify_cmd('--drain'))
        self.assertEqual(self.record()['program'], fs.A)

    def test_r6_commit_gate(self):
        for key in (self.head, 'c' * 40):
            for fields, code in ((dict(judge='commit', program=fs.B), 1), (dict(judge='commit'), 1),
                                 (dict(program=fs.A), 1), (dict(judge='commit', program=fs.A), 0), ({}, 0)):
                with self.subTest(key=key, fields=fields):
                    self.row(key, **fields)
                    self.gate(code)

    def test_r6_incomplete_installation(self):
        self.head = fs.ignore(self.world)
        self.row(judge='installation')
        self.verify_cmd('--status', code=3)
        self.gate(1)

    def installation(self, **fields):
        self.head = fs.ignore(self.world)
        self.row(**fields)
        self.gate(0)
        self.verify_cmd('--queue')
        expected = 'the program ' + fs.B if fields else 'a program that it does not name'
        for action in ('--status', '--drain'):
            with self.subTest(action=action):
                out = self.verify_cmd(action)
                self.assertIn('judged by the installation', out)
                self.assertIn(expected, out)
                self.assertNotIn(fs.A, out)
        self.assertFalse(self.tree.exists())

    def test_r6_installation_program(self):
        self.installation(judge='installation', program=fs.B)

    def test_r6_installation_python(self):
        self.installation()

    def test_r4_stderr(self):
        for name in ('verify', 'integrate'):
            with self.subTest(name=name):
                read, write = os.pipe()
                os.close(read)
                with os.fdopen(write, 'wb') as pipe:
                    done = sp.run([self.driver, name], cwd=self.root, env=observe.environment(self.world), stderr=pipe, timeout=5)
                self.assertEqual(done.returncode, 42)

    def test_r3_kernel_blob(self):
        self.topic('topic', ('a.txt', 'original'))
        self.git('replace', fs.head(self.world, 'topic:a.txt'), fs.head(self.world, 'main:a.txt'))
        self.git('config', 'core.useReplaceRefs', 'true')
        self.assertEqual(fs.ask(self.world, [self.driver, 'blob'])[0], 0)

    def test_r3_check_appends_config(self):
        self.topic('topic', ('a.txt', 'original'), check=b'''#!/bin/sh
set -e
test "$GIT_NO_REPLACE_OBJECTS" = 1
test "$GIT_CONFIG_COUNT" = 3
test "$(git config test.keep)" = first
test "$(git config --bool core.useReplaceRefs)" = false
test "$(git show HEAD:a.txt)" = original
''')
        self.git('replace', fs.head(self.world, 'topic:a.txt'), fs.head(self.world, 'main:a.txt'))
        self.git('config', 'core.useReplaceRefs', 'true')
        self.call('topic', GIT_CONFIG_COUNT='2', GIT_CONFIG_KEY_0='test.keep', GIT_CONFIG_VALUE_0='first',
                  GIT_CONFIG_KEY_1='core.useReplaceRefs', GIT_CONFIG_VALUE_1='true')


class Guard(Project):
    def test_r7_r8_killed_with_check_turn(self):
        ends = runpy.run_path(str(Path(__file__).with_name('test_rs_verify_queue.ends.py')))
        self.make('rust', False)
        main = self.g('rev-parse', 'main')
        self.g('switch', '-qc', 'topic')
        manifest = self.project / '.agents/agentic.json'
        config = read(manifest)
        self.assertNotIn('check_plan', config)
        # A real project command, below check.sh --quiet and its check-turn.
        # The second invocation must never see the first one's lock.
        probe = b'''
import fcntl, signal
home = Path.home()
lock = (home / "running").open("a")
try:
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError:
    (home / "overlap").touch()
    sys.exit(1)
supervisor = int(os.environ["HARNESS_CHECK_SESSION"])
with (home / "sessions").open("a") as calls:
    print(os.getsid(0), os.getppid(), supervisor, os.getpgid(supervisor), file=calls)
if (home / "retry").exists():
    sys.exit(0)
signal.signal(signal.SIGTERM, signal.SIG_IGN)
'''
        command = machine.WAITER.replace(b'home = Path.home()', probe).decode()
        config['quality_checks'] = [dict(id='live', command=[sys.executable, '-c', command, 'live'],
                                         when=['delivery'], cache=False)]
        document(manifest, config)
        tip = self.save('supervised check')
        self.g('switch', '-q', 'main')
        self.call(BOOT, 'integrate', '--queue', 'topic')
        for name in ('ready', 'go'):
            os.mkfifo(self.home / name)
        with machine.Barrier(self.root) as sync:
            first = start(self.project, [BOOT, 'integrate', 'topic'], self.env)
            self.addCleanup(ends['finish'], first)
            check = sync.wait(12)
            session, parent, supervisor, guard = map(int, (self.home / 'sessions').read_text().split())
            self.assertNotEqual(session, guard)
            with (self.root / f'harness-checks-{os.getuid()}/verify.gate').open() as turn:
                with self.assertRaises(BlockingIOError):
                    fcntl.flock(turn, fcntl.LOCK_EX | fcntl.LOCK_NB)
            deadline = time.monotonic() + 4
            first.kill()
            self.assertEqual(first.wait(4), -signal.SIGKILL)
            # Only the guard's fallback timer can outlive the check. Join it
            # after the other cases have used their own private projects.
            unittest.addModuleCleanup(lambda: self.assertTrue(ends['exited'](guard, 18)))
            self.assertEqual(self.g('rev-parse', 'main'), main)
            for path in (self.place / 'verified.json', self.records / 'checks.json'):
                self.assertFalse(read(path) if path.exists() else {})
            queue = self.place / 'integrate-queue.json'
            self.assertEqual([row['branch'] for row in read(queue)], ['topic'])
            (self.home / 'retry').touch()
            again = start(self.project, [BOOT, 'integrate', '--drain'], self.env)
            self.addCleanup(ends['finish'], again)
            live = [pid for pid in (check, parent, session, supervisor)
                    if not ends['exited'](pid, max(0, deadline - time.monotonic()))]
            out, err = again.communicate(timeout=14)
            if check in live:
                sync.release()
                ends['exited'](session, 8)
            sync.released = True
            self.assertEqual((live, (self.home / 'overlap').exists()), ([], False))
        self.assertEqual(again.returncode, 0, (out, err))
        self.assertIn('[PASS] main moved', out)
        self.assertEqual(self.g('rev-parse', 'main^2'), tip)
        self.assertEqual(read(queue), [])
        self.assertEqual(len((self.home / 'sessions').read_text().splitlines()), 2)


if __name__ == '__main__':
    unittest.main()
