"""R5/R7. Change the world specifically at the lock, commit and unlock boundaries."""
from pathlib import Path
import runpy
import signal
import unittest

from factory_support import B, head, results
from test_rs_integrate import PY, RS, Repo
from twins import machine
from twins.seed import document, put

ends = runpy.run_path(str(Path(__file__).with_name('test_rs_integrate.ends.py')))
setUpModule = ends['setUpModule']


class Moving(Repo):
    def moving(self, times):
        tip = self.topic(check=b'''#!/bin/sh
set -e
cd "$HOME/../project"
n=$(git rev-list --count "$START..main")
if test "$n" -lt "$TIMES"; then
    echo "$n" >main-work
    git add main-work
    git commit -qm "another $n"
fi
''')
        said = self.call('topic', code=int(times == 3), START=self.head, TIMES=str(times))
        self.assertEqual(said.count('[RETRY]'), times)
        self.assertEqual(len(results(self.world)), min(times + 1, 3))
        self.assertEqual(self.git('show', 'main:main-work'), str(times - 1))
        if times < 3:
            self.merged(tip, head(self.world, 'main^1'))
            self.assertEqual(self.record()['result'], 'pass')
        else:
            self.assertIn('after 3 attempts', said)
            self.assertEqual(self.git('log', '-1', '--format=%s'), 'another 2')
            self.assertFalse((self.root / 'topic').exists())

    def test_r2_r7_once(self):
        self.moving(1)

    def test_r2_r7_twice(self):
        self.moving(2)

    def test_r2_r7_always(self):
        self.moving(3)


class Races(ends['queue']['Concurrent']):
    def setUp(self):
        super().setUp()
        self.home = self.world / 'home'
        (self.home / 'checked').touch()
        (self.home / 'once').touch()

    def pause(self, sync, *args):
        process = self.begin(*RS, *args, LAST=str(self.home))
        self.assertEqual(sync.wait(12), process.pid)
        return process

    def test_r7_diverged_checkout(self):
        with machine.Barrier(self.world) as sync:
            process = self.pause(sync, 'feat/one')
            self.assertEqual(head(self.world), self.head)
            self.git('merge', '--ff-only', 'next-tip')
            new = head(self.world)
            sync.release()
            said = self.finish(process)
        self.assertIn('[RETRY]', said)
        self.assertEqual(head(self.world, 'main^1'), new)
        self.assertEqual(len(results(self.world)), 2)
        self.assertEqual(self.record()['result'], 'pass')
        self.assertEqual([e['result'] for e in self.events() if e['event'] == 'merge finished'], ['merged'])

    def test_r7_compare_and_swap(self):
        self.git('switch', '--detach')
        new = head(self.world, 'next-tip')
        with machine.Barrier(self.world) as sync:
            process = self.pause(sync, 'feat/one')
            self.git('update-ref', 'refs/heads/main', new, self.head)
            sync.release()
            said = self.finish(process)
        self.assertIn('[RETRY]', said)
        self.assertEqual(head(self.world, 'main^1'), new)
        self.assertEqual(len(results(self.world)), 2)
        self.assertEqual(head(self.world), self.head)

    def proof_changed(self, path):
        tip = self.topic()
        self.proofs(tip)
        with machine.Barrier(self.world) as sync:
            process = self.begin(*RS, 'topic', PROOF=str(self.home))
            self.assertEqual(sync.wait(12), process.pid)
            document(path, {})
            sync.release()
            self.assertIn('full verification of', self.finish(process))
        self.merged(tip)
        self.assertEqual(self.record()['result'], 'pass')

    def test_r6_r7_changed_full(self):
        self.proof_changed(self.root / '.git/smff/checks.json')

    def test_r6_r7_changed_verified(self):
        self.proof_changed(self.place / 'verified.json')

    def test_r4_r6_cannot_retire(self):
        self.topic(check=b'#!/bin/sh\nchmod u+w ..\necho ran >"$HOME/ran"\n')
        with machine.Barrier(self.world) as sync:
            process = self.begin(*RS, 'topic', RETIRE=str(self.home))
            self.assertEqual(sync.wait(12), process.pid)
            merge = self.git('-C', str(self.tree), 'rev-parse', 'HEAD')
            self.proofs(merge, full=None)
            self.place.chmod(0o555)
            self.addCleanup(self.place.chmod, 0o755)
            sync.release()
            self.assertIn('verified.json', self.finish(process, 2))
        self.assertTrue((self.home / 'ran').exists())
        self.assertEqual(head(self.world), self.head)

    def test_r4_r7_last_save(self):
        self.git('config', 'merge.autoStash', 'true')
        with machine.Barrier(self.world) as sync:
            process = self.pause(sync, 'feat/one')
            put(self.root / 'one', b'mine')
            sync.release()
            said = self.finish(process, 2)
        self.assertEqual(head(self.world, 'main'), self.head)
        self.assertEqual((self.root / 'one').read_bytes(), b'mine')
        self.assertIn('git status', said)

    def test_r4_r7_last_ignored(self):
        put(self.root / '.git/info/exclude', b'one\n')
        with machine.Barrier(self.world) as sync:
            process = self.pause(sync, 'feat/one')
            put(self.root / 'one', b'mine')
            self.assertEqual(self.git('check-ignore', 'one'), 'one')
            sync.release()
            self.finish(process, 2)
        self.assertEqual(head(self.world, 'main'), self.head)
        self.assertEqual((self.root / 'one').read_bytes(), b'mine')

    def test_r4_r7_last_tracked_save(self):
        self.topic('topic', ('a.txt', 'changed'))
        self.git('config', 'merge.autoStash', 'true')
        with machine.Barrier(self.world) as sync:
            process = self.pause(sync, 'topic')
            put(self.root / 'a.txt', b'mine')
            sync.release()
            said = self.finish(process, 2)
        self.assertEqual(head(self.world, 'main'), self.head)
        self.assertEqual((self.root / 'a.txt').read_bytes(), b'mine')
        self.assertIn('git status', said)

    def test_r4_r7_last_switch(self):
        with machine.Barrier(self.world) as sync:
            process = self.pause(sync, 'feat/one')
            self.git('switch', '-qc', 'side')
            sync.release()
            said = self.finish(process, 2)
        self.assertEqual(head(self.world, 'main'), self.head)
        self.assertEqual(head(self.world, 'side'), self.head)
        self.assertIn('side', said)
        self.assertIn('main', said)
        self.assertNotIn('moved to the merge', said)
        self.assertNotIn('Files of the merge', said)

    def test_r7_r8_cut_during_ref_transaction(self):
        # The prepared hook runs after the checkout and before the ref commit.
        guard = b"""
if sys.argv[1] != 'prepared' or not any(row.endswith(' refs/heads/main\\n') for row in sys.stdin):
    sys.exit(0)
"""
        hook = machine.WAITER.replace(b'home = Path.home()', guard + b'home = Path.home()')
        put(self.root / '.git/hooks/reference-transaction', hook.replace(b'os.getpid()', b'os.getppid()'), True)
        with machine.Barrier(self.world) as sync:
            process = self.begin(*RS, 'feat/one')
            git = sync.wait(12)
            self.assertEqual(head(self.world), self.head)
            self.assertTrue((self.root / 'one').exists())
            self.assertEqual(self.git('show', ':one'), self.git('show', 'feat/one:one'))
            process.kill()
            self.finish(process, -signal.SIGKILL)
            sync.release()
            self.assertTrue(ends['queue']['ends']['exited'](git))
        self.assertEqual(head(self.world, 'main^1'), self.head)
        self.assertEqual(self.record()['result'], 'pass')
        put(self.root / 'a.txt', b'person')
        self.git('commit', '-qam', 'person')
        self.assertEqual(self.git('show', 'main:one'), self.git('show', 'feat/one:one'))
        self.assertIn('[SKIP]', self.call('feat/one'))

    def test_r5_caller_before_ref(self):
        with machine.Barrier(self.world) as sync:
            process = self.pause(sync, 'feat/one')
            document(self.root / '.harness/backups/x/journal.json', dict(state='started'))
            sync.release()
            self.assertIn('was cut', self.finish(process, 2))
        self.assertEqual(head(self.world), self.head)

    def test_r5_caller_before_queue(self):
        with machine.Barrier(self.world) as sync:
            with self.lock('state.lock'):
                process = self.pause(sync, '--queue', 'feat/one')
                put(self.root / '.agents/program/source', (B + '\n').encode())
                sync.release()
            self.finish(process, 2)
        self.assertFalse(self.file.exists())

    def test_r7_after_wait_reads_main(self):
        with machine.Barrier(self.world) as sync:
            with self.lock('tree.lock'):
                process = self.pause(sync, 'feat/one')
                self.git('merge', '--ff-only', 'next-tip')
                new = head(self.world)
                sync.release()
            self.finish(process)
        self.assertEqual(head(self.world, 'main^1'), new)
        self.assertEqual(len(results(self.world)), 1)

    def test_r6_r7_after_wait_reads_result(self):
        tip = self.topic()
        with machine.Barrier(self.world) as sync:
            with self.lock('tree.lock'):
                process = self.pause(sync, 'topic')
                self.proofs(tip)
                sync.release()
            self.assertIn('not verified again', self.finish(process))
        self.merged(tip)

    def test_r7_last_look_with_kept(self):
        document(self.file, [dict(branch='bad', message=0)])
        with machine.Barrier(self.world) as sync:
            process = self.pause(sync, '--drain')
            self.call('--queue', 'feat/one', prefix=PY)
            self.assertIn('already running', self.call('--drain'))
            sync.release()
            said = self.finish(process, 2)
        self.assertIn('[PASS]', said)
        self.assertEqual(said.count('[FAIL] bad:'), 1)
        self.assertEqual(self.queued(), ['bad'])


def load_tests(loader, tests, pattern):
    suite = loader.loadTestsFromTestCase(Moving)
    suite.addTests(Races(name) for name in vars(Races) if name.startswith('test_'))
    return suite


if __name__ == '__main__':
    unittest.main()
