"""R2/R4/R5/R6/R7/R8. The integration queue survives errors and concurrent writers."""
import fcntl
import json
import os
import runpy
import signal
import subprocess as sp
import unittest
from unittest.mock import patch
from pathlib import Path

from factory_support import B, head, results
from test_rs_integrate import PY, QUEUE, RS, Repo, setUpModule
from twins import machine, observe, projects
from twins.seed import document, put

ends = runpy.run_path(str(Path(__file__).with_name('test_rs_verify_queue.ends.py')))


class Queue(Repo):
    def setUp(self):
        super().setUp()
        self.place = self.world / 'verify'
        self.place.mkdir(exist_ok=True)
        self.file = self.world / QUEUE

    def queue(self, *branches):
        document(self.file, [dict(branch=name, message=None) for name in branches])

    def queued(self):
        return [v['branch'] for v in json.loads(self.file.read_bytes())]

    def test_r2_r7_order_and_error(self):
        self.topic('first')
        self.topic('broken', check=b'#!/bin/sh\nexit 1\n')
        self.topic('third')
        for branch in ['first', 'broken', 'third']:
            self.call('--queue', branch, prefix=PY)
        self.call('--queue', 'first', '--message', 'first again')
        self.assertEqual(self.queued(), ['broken', 'third', 'first'])
        out = self.call('--drain', code=1)
        self.assertIn('verification; main stays at', out)
        self.assertEqual(self.queued(), [])
        self.assertEqual(self.git('log', '-2', '--format=%s', '--first-parent').splitlines(),
                         ['first again', "Merge branch 'third'"])
        self.assertFalse((self.root / 'broken').exists())
        self.assertFalse((self.place / 'drain.lock').exists())

    def test_r4_r6_r7_missing_and_shared(self):
        self.topic('program', source=B)
        self.topic('shared', check=b'#!/bin/sh\nexit 0\n')
        self.git('switch', '-q', 'shared')
        (self.root / 'check.sh').chmod(0o644)
        self.git('add', 'check.sh')
        self.git('commit', '-qm', 'cannot execute')
        self.git('switch', '-q', 'main')
        tip = self.topic('good')
        self.queue('shared', 'gone', 'program', 'good')
        out = self.call('--drain', code=2)
        self.assertEqual(out.count('[FAIL] shared:'), 1)
        self.assertIn('check.sh', out)
        self.assertIn('not a branch or commit: gone', out)
        self.assertIn('./rs/build.sh ' + B, out)
        self.assertIn('integrate --drain again', out)
        self.assertEqual(self.queued(), ['shared'])
        self.merged(tip)

    def test_r4_r7_python_tree_without_mark(self):
        self.topic()
        self.queue('topic')
        self.git('worktree', 'add', '-q', '--detach', str(self.tree))
        put(self.tree / 'mine', b'unsaved')
        out = self.call('--drain', code=2)
        self.assertIn('git worktree move', out)
        self.assertEqual((self.tree / 'mine').read_bytes(), b'unsaved')
        self.assertEqual(self.queued(), ['topic'])
        self.assertEqual(results(self.world), {})

    def test_r4_r7_queue_damage(self):
        self.topic()
        put(self.file, b'[')
        self.call('--queue', 'topic', code=2)
        self.assertEqual(self.file.read_bytes(), b'[')
        document(self.file, [None, dict(branch='topic'), dict(branch='bad', message=0)])
        self.assertIn('[PASS]', self.call('--drain', code=2))
        self.assertEqual(json.loads(self.file.read_bytes()), [None, dict(branch='bad', message=0)])

    def test_r4_unseen_queue(self):
        import unseen
        original = projects.prepare

        def ready(world, name):
            original(world, 'empty')
            document(world / QUEUE, [] if name == 'normal' else [dict(branch='missing')])

        writes = {f'@/verify/{name}': 'The drain locks and retires requests'
                  for name in ('integrate-drain.lock', 'state.lock', 'integrate-queue.json')}
        with patch.object(projects, 'prepare', ready):
            jobs = [dict(project='normal', writes=writes), dict(project='old-queue', writes=writes,
                    decides='@/' + QUEUE, expected_exit=dict(code=1))]
            self.assertEqual(unseen.check([*RS, '--root', str(self.root), '--drain'], jobs), 8)

    def test_r4_r7_busy(self):
        self.topic()
        self.queue('topic')
        with self.lock('tree.lock'):
            out = self.call('--drain', code=2, HARNESS_VERIFY_WAIT_SECONDS='0')
            self.assertIn('tree.lock', out)
            self.assertIn('drain', out)
            self.assertEqual(self.queued(), ['topic'])
        os.link(self.place / 'tree.lock', self.place / 'alias')
        self.assertIn('lock', self.call('topic', code=2))
        self.assertEqual(head(self.world), self.head)

    def lock(self, name):
        handle = (self.place / name).open('a')
        self.addCleanup(handle.close)
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return handle


class Concurrent(Queue):
    kind = 'moving-main'

    def begin(self, *args, **env):
        child = sp.Popen(args, cwd=self.root, env=dict(observe.environment(self.world), **env), start_new_session=True,
                         stdout=sp.PIPE, stderr=sp.PIPE, text=True)
        self.addCleanup(ends['finish'], child)
        return child

    def finish(self, child, code=0):
        out, err = child.communicate(timeout=14)
        self.assertEqual(child.returncode, code, (out, err))
        return out + err

    def test_r7_two_languages(self):
        self.queue('feat/one')
        with machine.Barrier(self.world) as sync:
            one = self.begin(*RS, '--drain')
            guard = os.getpgid(sync.wait(12))
            with self.lock('state.lock'), self.lock('drain.lock'):
                with self.assertRaises(BlockingIOError):
                    self.lock('integrate-drain.lock')
                with self.assertRaises(BlockingIOError):
                    self.lock('tree.lock')
            self.assertIn('already running', self.call('--drain'))
            self.call('--queue', 'next-tip', prefix=PY)
            self.assertIn('busy', self.call('feat/one', prefix=PY, HARNESS_VERIFY_WAIT_SECONDS='0', code=2))
            sync.release()
            self.assertEqual(self.finish(one).count('[PASS] main moved'), 2)
            # Normal completion reaps the guard without starting a timer.
            with self.assertRaises(ProcessLookupError):
                os.killpg(guard, 0)
        self.assertEqual(self.queued(), [])

    def test_r7_requeued_tip(self):
        self.queue('feat/one')
        with machine.Barrier(self.world) as sync:
            one = self.begin(*RS, '--drain')
            sync.wait(12)
            tip = self.git('commit-tree', '-p', 'feat/one', '-m', 'after', 'feat/one^{tree}')
            self.git('update-ref', 'refs/heads/feat/one', tip)
            self.call('--queue', 'feat/one', prefix=PY)
            sync.release()
            self.assertEqual(self.finish(one).count('[PASS] main moved'), 2)
        self.assertEqual(head(self.world, 'main^2'), tip)
        self.assertEqual(self.queued(), [])

    def test_r7_python_holds_tree(self):
        with machine.Barrier(self.world) as sync:
            one = self.begin(*PY, 'feat/one')
            sync.wait(12)
            self.assertIn('busy', self.call('feat/one', code=2, HARNESS_VERIFY_WAIT_SECONDS='0'))
            sync.release()
            self.finish(one)
        self.assertIn('[SKIP]', self.call('feat/one'))

    def test_r7_r8_killed_inside_check(self):
        self.queue('feat/one')
        with machine.Barrier(self.world) as sync:
            one = self.begin(*RS, '--drain')
            check = sync.wait(12)
            guard = os.getpgid(check)
            one.kill()
            self.finish(one, -signal.SIGKILL)
            unittest.addModuleCleanup(lambda: self.assertTrue(ends['exited'](guard, 18)))
            self.assertTrue(ends['exited'](check, 4))
            sync.released = True
        self.assertEqual(results(self.world), {})
        self.assertEqual(head(self.world), self.head)
        self.assertEqual(self.queued(), ['feat/one'])
        self.assertIn('[PASS]', self.call('--drain'))

    def test_r7_r8_guard_deadline(self):
        # A plain check in the guard's own group can ignore the request to stop.
        check_sh = machine.WAITER.replace(b'home = Path.home()', b'''
import signal
home = Path.home()
signal.signal(signal.SIGTERM, lambda *_: os.write(ready, b"1\\n"))
''')
        self.topic(check=check_sh)
        with machine.Barrier(self.world) as sync:
            one = self.begin(*RS, 'topic')
            check = sync.wait(12)
            guard = os.getpgid(check)
            one.kill()
            self.finish(one, -signal.SIGKILL)
            self.assertEqual(sync.wait(4), 1)
            self.assertFalse(ends['exited'](guard, 1))
            self.assertTrue(ends['exited'](check, 17))
            self.assertTrue(ends['exited'](guard, 2))
            sync.released = True
        self.assertEqual(results(self.world), {})
        self.assertEqual(head(self.world), self.head)

    def test_r7_r8_signal(self):
        self.queue('feat/one', 'next-tip')
        with machine.Barrier(self.world) as sync:
            one = self.begin(*RS, '--drain')
            check = sync.wait(12)
            one.send_signal(signal.SIGTERM)
            self.finish(one, 143)
            self.assertTrue(ends['exited'](check))
            sync.released = True
        self.assertEqual(results(self.world), {})
        self.assertEqual(head(self.world), self.head)
        self.assertEqual(self.queued(), ['feat/one', 'next-tip'])

    def test_r8_signal_exit_cleans_group_and_continues(self):
        self.topic('bad', check=b'#!/bin/sh\nsleep 30 & echo $! >"$HOME/child"\nexit 143\n')
        self.queue('bad', 'feat/one')
        (self.world / 'home/checked').touch()
        self.assertIn('[PASS] main moved', self.finish(self.begin(*RS, '--drain'), 143))
        self.assertTrue(ends['exited'](int((self.world / 'home/child').read_text())))
        self.assertEqual(self.queued(), [])
        self.assertEqual(sorted(row['exit'] for row in results(self.world).values()), [0, 143])


# Only the moving-main cases need a live worker.
def load_tests(loader, tests, pattern):
    suite = loader.loadTestsFromTestCase(Queue)
    suite.addTests(Concurrent(name) for name in vars(Concurrent) if name.startswith('test_'))
    return suite


if __name__ == '__main__':
    unittest.main()
