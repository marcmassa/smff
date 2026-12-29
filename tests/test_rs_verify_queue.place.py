"""FEAT-024 T42. Retry shared failures, even with more than one commit to lose."""
import fcntl
import os
from pathlib import Path
import runpy
import select
import signal
import sys
import unittest

from factory_support import PYTHON, commit, head, quiet, results
from test_rs_verify_queue import Queue, QUEUE, RUST
from twins import machine
from twins.seed import put

ends = runpy.run_path(str(Path(__file__).with_name('test_rs_verify_queue.ends.py')))
setUpModule = ends['setUpModule']


def with_check(world, *, mode='100644', blob=None, parent=None):
    """Make a candidate without changing the caller's check.sh."""
    quiet(world, 'update-index', '--cacheinfo', mode, blob or head(world, 'HEAD:check.sh'), 'check.sh')
    tree = quiet(world, 'write-tree')
    quiet(world, 'read-tree', 'HEAD')
    parents = ['-p', parent] if parent else []
    return quiet(world, 'commit-tree', '-m', 'candidate', *parents, tree)


class Place(Queue):
    def setUp(self):
        super().setUp()
        self.place = self.world / 'verify'
        self.place.mkdir(exist_ok=True)
        self.ids = [self.head, commit(self.world), commit(self.world)]
        self.queue(*self.ids)

    def kept(self, **env):
        before = (self.world / QUEUE).read_bytes()
        said = self.call('--drain', code=2, **env)
        self.assertEqual(self.queued(), self.ids, said)
        self.assertEqual((self.world / QUEUE).read_bytes(), before)
        self.assertEqual(results(self.world), {})
        self.assertIn('verify --drain', said)
        self.assertNotIn('[SKIP]', said)
        return said

    def test_r4_r7_python_tree_without_mark(self):
        # Python was interrupted between worktree add and writing its mark.
        quiet(self.world, 'worktree', 'add', '-q', '--detach', str(self.tree))
        put(self.tree / 'mine', b'unsaved')
        said = self.kept()
        self.assertIn('git worktree move', said)
        self.assertIn('3 commits', said)
        for oid in self.ids:
            self.assertEqual(said.count('[FAIL] full verification of ' + oid[:12]), 1, said)
        self.assertEqual((self.tree / 'mine').read_bytes(), b'unsaved')
        quiet(self.world, 'worktree', 'move', str(self.tree), str(self.world / 'saved'))
        self.assertIn('[PASS]', self.call('--drain'))
        self.assertEqual(self.queued(), [])
        self.assertEqual(list(results(self.world)), [self.ids[-1]])

    def between_good_commits(self, bad):
        other = quiet(self.world, 'commit-tree', '-m', 'other', 'HEAD^{tree}')
        self.queue(self.head, bad, other)
        said = self.call('--drain', code=2, timeout=12)
        self.assertEqual({oid: row['result'] for oid, row in results(self.world).items()},
                         {self.head: 'pass', other: 'pass'}, 'both good commits must pass\n' + said)
        self.assertEqual(self.queued(), [bad])
        self.assertEqual(said.count('[FAIL] full verification of ' + bad[:12]), 1, said)
        self.assertIn('verify --drain', said)
        self.assertIn(str(self.world / QUEUE), said)
        self.assertIn('remove', said)
        return said

    def test_r7_non_executable_check(self):
        bad = with_check(self.world)
        said = self.between_good_commits(bad)
        self.assertIn('check.sh', said)
        self.assertLess(said.index('[PASS]'), said.index('[FAIL]'))
        self.assertLess(said.index('[FAIL]'), said.rindex('[PASS]'))

    def test_r4_r6_r7_lost_start_blob(self):
        file = self.world / 'only-in-bad'
        put(file, b'#!/bin/sh\necho repaired\n')
        blob = quiet(self.world, 'hash-object', '-w', str(file))
        bad = with_check(self.world, mode='100755', blob=blob)
        (self.root / '.git/objects' / blob[:2] / blob[2:]).unlink()
        self.between_good_commits(bad)
        self.assertEqual(quiet(self.world, 'hash-object', '-w', str(file)), blob)
        self.assertIn('[PASS] full verification of ' + bad[:12], self.call('--drain'))
        self.assertEqual(self.queued(), [])

    def test_r7_failed_tip_does_not_cover_ancestor(self):
        bad = with_check(self.world, parent=self.head)
        self.queue(self.head, bad)
        said = self.call('--drain', code=2, timeout=12)
        self.assertIn('[PASS] full verification of ' + self.head[:12], said)
        self.assertNotIn('[SKIP]', said)
        self.assertEqual(self.queued(), [bad])

    def test_r4_r7_foreign_folder(self):
        tree = head(self.world, 'HEAD^{tree}')
        self.ids = [quiet(self.world, 'commit-tree', '-m', str(i), tree) for i in range(3)]
        self.queue(*self.ids)
        put(self.tree / 'mine', b'keep')
        self.assertIn('HARNESS_VERIFY_DIR', self.kept())
        self.assertEqual((self.tree / 'mine').read_bytes(), b'keep')

    def test_r7_tree_lock_busy(self):
        with (self.place / 'tree.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.assertIn('busy', self.kept(HARNESS_VERIFY_WAIT_SECONDS='0'))

    def test_r4_r7_blocked_logs_folder(self):
        put(self.place / 'logs', b'keep')
        self.assertIn('logs', self.kept())
        self.assertEqual((self.place / 'logs').read_bytes(), b'keep')

    def test_r4_r7_disk_full_while_preparing_candidate(self):
        cap = ('import os, resource, signal, sys; signal.signal(signal.SIGXFSZ,signal.SIG_IGN); '
               'resource.setrlimit(resource.RLIMIT_FSIZE,(32,32)); os.execv(sys.argv[1],sys.argv[1:])')
        self.assertIn('File too large', self.kept(prefix=[sys.executable, '-c', cap, *RUST]))

    def test_r4_r7_no_temporary_folder(self):
        file = self.world / 'not-a-folder'
        put(file, b'keep')
        self.assertIn(str(file), self.kept(TMPDIR=str(file)))

    def broken_history(self, name):
        tree = head(self.world, 'HEAD^{tree}')
        parent = quiet(self.world, 'commit-tree', '-m', 'lost ' + name, tree)
        bad = quiet(self.world, 'commit-tree', '-m', name, '-p', parent, tree)
        quiet(self.world, 'update-ref', 'refs/heads/' + name, bad)
        (self.root / '.git/objects' / parent[:2] / parent[2:]).unlink()
        return bad

    def test_r7_distinct_broken_histories(self):
        broken = [self.broken_history(name) for name in ('bad-one', 'bad-two')]
        self.queue(*broken)
        said = self.call('--drain')
        warnings = [line for line in said.splitlines() if line.startswith('[WARN] git merge-base')]
        self.assertEqual(len(warnings), 2, said)
        for oid in broken:
            self.assertEqual(sum(oid in line for line in warnings), 1, warnings)
        self.assertCountEqual(results(self.world), broken)

    def test_r7_one_warning_for_broken_history(self):
        bad = self.broken_history('bad')
        good = self.ids + [commit(self.world) for _ in range(3)]
        self.queue(bad, *good)
        said = self.call('--drain')
        self.assertEqual(said.count('[WARN] git merge-base'), 1, said)
        self.assertIn(bad, said)
        self.assertCountEqual(results(self.world), [bad, good[-1]])
        self.assertEqual(self.queued(), [])


class Handoff(ends['Workers']):
    def test_r7_r8_stop_with_one_set_aside(self):
        bad = with_check(self.world)
        remaining = commit(self.world)
        self.queue(bad, remaining)
        with machine.Barrier(self.world) as check:
            drain = self.begin(*RUST, '--drain')
            pid = check.wait(10)
            drain.send_signal(signal.SIGTERM)
            self.assertEqual(drain.wait(timeout=12), 128 + signal.SIGTERM)
            self.assertTrue(ends['exited'](pid))
            check.released = True
        self.assertEqual(self.calls(), [remaining])
        self.assertEqual(self.queued(), [bad, remaining])
        self.assertEqual(results(self.world), {})

    def test_r7_last_enqueue_with_one_set_aside(self):
        bad = with_check(self.world, parent=self.head)
        self.queue(bad)
        (self.home / 'checked').touch()
        (self.home / 'once').touch()
        with machine.Barrier(self.world) as last:
            drain = self.begin(*RUST, '--drain', LAST=str(self.home))
            ready = select.select([last.ready, drain.stderr], [], [], 10)[0]
            self.assertIn(last.ready, ready, 'drain quit before the last look')
            self.assertEqual(last.wait(), drain.pid)
            self.assertEqual(self.queued(), [bad])
            self.call('--queue', prefix=PYTHON)
            self.assertIn('already running', self.call('--drain', prefix=PYTHON))
            last.release()
            out, err = drain.communicate(timeout=10)
        self.assertEqual(drain.returncode, 2, (out, err))
        self.assertEqual(out.count('[FAIL] full verification of ' + bad[:12]), 1, out)
        self.assertIn('[PASS] full verification of ' + self.head[:12], out)
        self.assertEqual(self.calls(), [self.head])
        self.assertEqual(self.queued(), [bad])

    def test_r4_r7_r8_handoff_without_log(self):
        self.place.mkdir(exist_ok=True)
        target = self.world / 'mine'
        put(target, b'keep')
        log = self.logfile
        for kind in ('read-only', 'folder', 'pipe', 'symlink', 'hardlink'):
            with self.subTest(kind=kind):
                if log.is_dir():
                    log.rmdir()
                else:
                    log.unlink(missing_ok=True)
                if kind == 'read-only':
                    put(log, b'keep')
                    log.chmod(0o400)
                elif kind == 'folder':
                    log.mkdir()
                elif kind == 'pipe':
                    os.mkfifo(log)
                elif kind == 'symlink':
                    log.symlink_to(target)
                else:
                    os.link(target, log)
                oid = commit(self.world)
                (self.home / 'checked').unlink(missing_ok=True)
                (self.home / 'workers').unlink(missing_ok=True)
                with self.detached() as check:
                    with (self.place / 'state.lock').open('a') as lock:
                        fcntl.flock(lock, fcntl.LOCK_EX)
                        hook = self.begin(*RUST, '--queue', '--start', GIT_PREFIX='')
                        out, err = hook.communicate(timeout=4)
                        self.assertEqual(hook.returncode, 0, (out, err))
                        self.assertIn('[STARTED]', out)
                        self.assertIn('without a log', out)
                        commit(self.world, says='branch moved')
                    check.wait(10)
                    self.assertEqual(self.queued(), [oid])
                    check.release()
                self.assertEqual(results(self.world)[oid]['result'], 'pass')
                self.assertEqual(self.queued(), [])
                self.assertEqual(target.read_bytes(), b'keep')
                if kind == 'read-only':
                    self.assertEqual(log.read_bytes(), b'keep')


if __name__ == '__main__':
    unittest.main()
