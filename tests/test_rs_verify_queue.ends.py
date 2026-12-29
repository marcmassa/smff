"""FEAT-024 T42. Barriers inside checks and at the final unlock. Never search for or signal other jobs."""
from contextlib import closing, contextmanager
import fcntl
import json
import os
from pathlib import Path
import runpy
import select
import signal
import subprocess as sp
import sys
import time
import unittest

from factory_support import A, BOOT, CATALOGUE, ROOT, PYTHON, commit, forget, head, quiet, results
import test_rs_verify_queue as suite
from test_rs_verify_queue import QUEUE, RESULTS, RUST, Queue
from twins import machine, observe
from twins.seed import document, put


def setUpModule():
    suite.setUpModule()
    runpy.run_path(str(Path(__file__).with_suffix('.probes')))['instrument']()


REPORT = b'''
import json
with (home / "calls").open("a") as calls:
    calls.write(subprocess.check_output(["git", "rev-parse", "HEAD"], text=True))
if "REPORT" in os.environ:
    env = os.environ
    report = dict(parent=os.getppid(), sid=os.getsid(0), group=os.getpgrp(), pool=env.get("HARNESS_CHECK_POOL"),
                  background=env.get("HARNESS_CHECK_BACKGROUND"), session=env.get("HARNESS_CHECK_SESSION"),
                  git=env.get("GIT_INDEX_FILE"), config=env.get("GIT_CONFIG_COUNT"), stdin=os.path.samefile(0, os.devnull))
    (home / "report").write_text(json.dumps(report))
    probe = 'import os; print(os.getpriority(os.PRIO_PROCESS,0))'
    nice = subprocess.run([env["PROGRAM"], "check-turn", sys.executable, "-c", probe], text=True, timeout=8, capture_output=True)
    (home / "nice").write_text(nice.stdout.strip() if not nice.returncode else nice.stderr)
'''
CHECK = machine.WAITER.replace(b'home = Path.home()', b'home = Path.home()\n' + REPORT)
CHECK += b'print("a check failed")\nsys.exit(int(os.environ.get("CHECK_CODE", 0)))\n'


def exited(pid, seconds=10):
    """Wait for this child of the hook by number even after the hook exits."""
    try:
        if hasattr(os, 'pidfd_open'):
            fd = os.pidfd_open(pid)
            try:
                return bool(select.select([fd], [], [], seconds)[0])
            finally:
                os.close(fd)
        with closing(select.kqueue()) as k:
            change = select.kevent(pid, filter=select.KQ_FILTER_PROC, flags=select.KQ_EV_ADD, fflags=select.KQ_NOTE_EXIT)
            return bool(k.control([change], 1, seconds))
    except ProcessLookupError:
        return True


def finish(child):
    if child.poll() is None:
        child.terminate()
        try:
            child.wait(10)
        except sp.TimeoutExpired:
            child.kill()
    child.communicate(timeout=10)


class Workers(Queue):
    kind = 'moving-main'

    def setUp(self):
        super().setUp()
        put(self.root / 'check.sh', CHECK, True)
        self.head = commit(self.world, 'check.sh')
        self.home = self.world / 'home'
        self.place = self.world / 'verify'
        self.logfile = self.place / 'drain.log'
        self.env = observe.environment(self.world)
        self.env.update(STARTED=str(self.home / 'workers'), WORDS=str(self.home / 'words'))

    def calls(self):
        return (self.home / 'calls').read_text().splitlines()

    def begin(self, *args, **env):
        child = sp.Popen(args, cwd=self.root, env=dict(self.env, **env), stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.PIPE, text=True)
        self.addCleanup(finish, child)
        return child

    def success(self, child):
        out, err = child.communicate(timeout=12)
        self.assertEqual(child.returncode, 0, (out, err))
        return out

    @contextmanager
    def detached(self):
        # Even if the hook, an assertion, or a rendezvous fails, release the
        # check first, then wait for every worker that our launcher reported.
        try:
            with machine.Barrier(self.world) as barrier:
                yield barrier
        finally:
            workers = self.home / 'workers'
            for number in workers.read_text().splitlines() if workers.exists() else []:
                pid = int(number)
                if not exited(pid, 12):
                    os.kill(pid, signal.SIGTERM)
                    if not exited(pid, 10):
                        os.kill(pid, signal.SIGKILL)
                        self.assertTrue(exited(pid))
                    self.fail(f'drain {pid} did not finish')


class Processes(Workers):
    def test_r7_rust_holds_the_drain(self):
        self.both(RUST, PYTHON)

    def test_r7_python_holds_the_drain(self):
        self.both(PYTHON, RUST)

    def both(self, mine, other):
        self.call('--queue', prefix=other)
        with machine.Barrier(self.world) as barrier:
            drain = self.begin(*mine, '--drain')
            barrier.wait(10)
            later = commit(self.world)
            self.call('--queue', prefix=other)
            self.call('--queue', self.head, prefix=other)
            self.assertEqual(self.queued(), [self.head, later])
            self.assertIn('already running', self.call('--drain', prefix=other, timeout=4, HARNESS_VERIFY_WAIT_SECONDS='0'))
            barrier.release()
            self.success(drain)
        self.assertEqual(self.calls(), [self.head, later])
        self.assertEqual(self.queued(), [])
        self.call('--status', prefix=other)
        self.call('--queue', prefix=mine)
        self.call('--drain', prefix=other)
        self.assertEqual(self.calls(), [self.head, later])

    def test_r7_shared_state_lock(self):
        later = commit(self.world)
        (self.home / 'once').touch()
        with machine.Barrier(self.world) as barrier:
            active = self.begin(*RUST, '--queue', self.head, WRITING=str(self.home))
            self.assertEqual(barrier.wait(10), active.pid)
            with (self.place / 'state.lock').open('a') as lock:
                with self.assertRaises(BlockingIOError):
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            writer = self.begin(*PYTHON, '--queue', later)
            barrier.release()
            self.success(active)
            self.success(writer)
        self.assertEqual(self.queued(), [self.head, later])

    def test_r7_last_moment(self):
        (self.home / 'once').touch()
        (self.home / 'checked').touch()  # only the drain waits at this barrier
        with machine.Barrier(self.world) as barrier:
            active = self.begin(*RUST, '--drain', LAST=str(self.home))
            self.assertEqual(barrier.wait(10), active.pid)
            self.call('--queue', prefix=PYTHON)
            self.assertIn('already running', self.call('--drain', prefix=PYTHON))
            barrier.release()
            self.assertIn('[PASS]', self.success(active))
        self.assertEqual(self.calls(), [self.head])
        self.assertEqual(self.queued(), [])

    def test_r8_stop_only_its_check(self):
        self.call('--queue')
        with machine.Barrier(self.world) as barrier:
            other = self.begin('cat')
            child = self.begin(*RUST, '--drain')
            check = barrier.wait(10)
            child.send_signal(signal.SIGTERM)
            self.assertEqual(child.wait(timeout=12), 128 + signal.SIGTERM)
            self.assertIsNone(other.poll())
            self.assertTrue(exited(check))
            barrier.released = True
        self.assertEqual(results(self.world), {})
        self.assertEqual(self.queued(), [self.head])
        self.call('--drain', prefix=PYTHON)
        self.assertEqual(self.queued(), [])

    def test_r7_r8_kill_then_resume(self):
        self.call('--queue', prefix=PYTHON)
        with machine.Barrier(self.world) as barrier:
            child = self.begin(*RUST, '--drain')
            check = barrier.wait(10)
            child.kill()
            self.assertEqual(child.wait(timeout=10), -signal.SIGKILL)
            barrier.release()
            self.assertTrue(exited(check))
        self.assertEqual(results(self.world), {})
        self.assertEqual(self.queued(), [self.head])
        self.call('--drain')
        self.assertEqual(self.queued(), [])
        self.assertEqual(self.calls(), [self.head, self.head])

    def test_r8_detached_stop(self):
        self.call('--queue')
        with self.detached() as barrier:
            self.assertIn('[STARTED]', self.success(self.begin(*RUST, '--start')))
            check = barrier.wait(10)
            pid = int((self.home / 'workers').read_text())
            self.assertEqual(os.getsid(check), pid)
            os.kill(pid, signal.SIGTERM)
            self.assertTrue(exited(pid))
            self.assertTrue(exited(check, 1))
            barrier.released = True
        self.assertEqual(results(self.world), {})
        self.assertEqual(self.queued(), [self.head])
        self.assertNotIn('[PASS]', self.logfile.read_text())

    def test_r2_r8_session_files_priority_log(self):
        put(self.root / CATALOGUE, (ROOT / CATALOGUE).read_bytes())
        self.head = commit(self.world, CATALOGUE)
        put(self.logfile, b'earlier\n')
        self.env.update(PROGRAM=RUST[0], REPORT='1', HARNESS_CHECK_SESSION='outer', CHECK_CODE='1', GIT_INDEX_FILE='/not/the/index',
                        GIT_DIR='/not/the/repo', GIT_CONFIG_COUNT='1', GIT_CONFIG_KEY_0='user.name', GIT_CONFIG_VALUE_0='me')
        with self.detached() as barrier:
            read, write = os.pipe()
            self.addCleanup(os.close, read)
            try:
                started = sp.run([*RUST, '--queue', '--start'], cwd=self.root, env=self.env, pass_fds=(write,),
                                 capture_output=True, timeout=6, text=True)
            finally:
                os.close(write)
            self.assertEqual(started.returncode, 0, started)
            self.assertIn('[STARTED]', started.stdout)
            self.assertIn(str(self.logfile), started.stdout)
            try:
                barrier.wait(10)
            except observe.Failure as error:
                self.fail(f'{error}: {self.logfile.read_text()}')
            # Both implementations request nice 19. A sandbox can deny it to both.
            python = ('import os,sys; sys.path.insert(0,sys.argv[1]); import check_resources; '
                      'check_resources.background(); print(os.getpriority(os.PRIO_PROCESS,0))')
            expected = sp.check_output([sys.executable, '-B', '-c', python, ROOT / '.agents/lib'],
                                       env=dict(self.env, HARNESS_CHECK_BACKGROUND='1'), text=True, timeout=5).strip()
            self.assertEqual((self.home / 'nice').read_text(), expected)
            if expected != '19':
                print(f'Python and Rust both ran at nice {expected}. Repeat where nice 19 is allowed.', flush=True)
            self.assertTrue(select.select([read], [], [], 1)[0], 'the drain inherited an extra descriptor')
            self.assertEqual(os.read(read, 1), b'')
            pid = int((self.home / 'workers').read_text())
            self.assertEqual((self.home / 'words').read_text().splitlines(), [*RUST, '--root', str(self.root), '--drain'])
            self.assertEqual(json.loads((self.home / 'report').read_text()),
            # The setting of the caller, and that which keeps Git from believing a replacement.
                             dict(parent=pid, sid=pid, group=pid, pool='verify', background='1', session=None,
                                  git=None, config='2', stdin=True))
            self.assertTrue(self.logfile.read_text().startswith('earlier\n[INFO]'))
            barrier.release()
        self.assertIn('[FAIL] full verification of ' + self.head[:12], self.logfile.read_text())
        self.assertIn('a check failed', self.logfile.read_text())
        self.call('--status', code=1)

    def test_r2_r7_r8_commit_hook(self):
        self.hook(['commit', '--allow-empty', '-qm', 'hook'])

    def test_r2_r7_r8_merge_hook(self):
        quiet(self.world, 'checkout', '-qb', 'side')
        commit(self.world, says='topic')
        quiet(self.world, 'checkout', '-q', 'main')
        self.hook(['merge', '-q', '--ff-only', 'side'])

    def hook(self, args):
        self.call('--install-hooks')
        put(self.root / BOOT, b'#!/bin/sh\nexec "$PROGRAM" "$@"\n', True)
        self.env.update(PROGRAM=RUST[0])
        self.place.mkdir(exist_ok=True)
        with self.detached() as barrier:
            with (self.place / 'state.lock').open('a') as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                before = time.monotonic()
                made = sp.run(['git', *args], cwd=self.root, env=self.env,
                              capture_output=True, timeout=6)
                elapsed = time.monotonic() - before
                self.assertGreaterEqual(elapsed, 0.9)
                self.assertLess(elapsed, 3)
                self.assertEqual(made.returncode, 0, made)
                oid = head(self.world)
                self.assertIn('verify --queue ' + oid, self.logfile.read_text().splitlines()[0])
                commit(self.world, says='branch moved')
            barrier.wait(10)
            self.assertEqual(self.calls(), [oid])
            self.assertEqual(self.queued(), [oid])
            barrier.release()
        self.assertEqual(self.queued(), [])
        self.assertEqual(results(self.world)[oid]['result'], 'pass')
        put(self.world / QUEUE, b'broken')
        sp.run(['git', 'commit', '--allow-empty', '-qm', 'still works'], cwd=self.root, env=self.env, check=True, timeout=5)
        self.assertEqual((self.world / QUEUE).read_bytes(), b'broken')

    def test_r4_linked_drain_log(self):
        target = self.world / 'mine'
        log = self.logfile
        self.place.mkdir(exist_ok=True)
        put(target, b'keep')
        for link in (os.link, os.symlink):
            with self.subTest(link=link), self.detached():
                log.unlink(missing_ok=True)
                link(target, log)
                said = self.call('--start', code=2, **self.env)
                self.assertIn(str(log), said)
                self.assertIn('delete that file', said)
                self.assertEqual(target.read_bytes(), b'keep')
        log.unlink()
        os.mkfifo(log)
        with self.detached():
            self.assertIn('drain.log', self.call('--start', code=2, **self.env))

    def test_r7_foreground_failed(self):
        self.foreground(1)

    def test_r7_foreground_passed(self):
        self.foreground(0)

    def foreground(self, code, missing=False):
        self.queue(self.head)
        second = self.world / 'waiting'
        (second / 'home').mkdir(parents=True)
        for name in ('ready', 'go'):
            os.mkfifo(second / 'home' / name)
        (second / 'home/once').touch()
        with machine.Barrier(self.world) as check, machine.Barrier(second) as waiting:
            foreground = self.begin(*PYTHON, CHECK_CODE=str(code))
            check.wait(10)
            drain = self.begin(*RUST, '--drain', WAITING=str(second / 'home'))
            self.assertEqual(waiting.wait(10), drain.pid)
            check.release()
            self.assertEqual(foreground.wait(10), code)
            if missing:
                forget(self.world, A)
            waiting.release()
            out, err = drain.communicate(timeout=10)
        self.assertEqual(drain.returncode, 2 if missing else code, (out, err))
        if missing:
            self.assertIn('build it, then queue it again', out)
        elif code:
            self.assertIn(self.call('--status', code=1), out)
        self.assertEqual(self.calls(), [self.head])
        self.assertEqual(self.queued(), [])

    def test_r6_r7_missing_after_tree_wait(self):
        self.foreground(0, missing=True)

    def test_r5_judge_before_queue(self):
        self.judge('--queue')

    def test_r5_judge_before_removal(self):
        self.judge('--drain')

    def test_r5_judge_before_status(self):
        self.judge('--status')

    def judge(self, action):
        self.queue(*([self.head] if action == '--drain' else []))
        before = self.queued()
        document(self.world / RESULTS, {self.head: dict(result='pass')})
        (self.home / 'once').touch()
        with machine.Barrier(self.world) as barrier:
            reader = self.begin(*RUST, action, JUDGE=str(self.home))
            self.assertEqual(barrier.wait(10), reader.pid)
            put(self.root / '.harness/backups/x/journal.json', b'{"state":"started"}')
            barrier.release()
            out, err = reader.communicate(timeout=10)
        self.assertEqual(self.queued(), before)
        self.assertEqual(reader.returncode, 2, (out, err))
        self.assertIn('was cut', out + err)
        self.assertNotIn('[PASS]', out)

    def test_r7_worktree_removed(self):
        side = self.world / 'side'
        quiet(self.world, 'worktree', 'add', '-q', '--detach', str(side))
        self.queue(self.head)
        with machine.Barrier(self.world) as check:
            drain = self.begin(*RUST, '--root', str(side), '--drain')
            check.wait(10)
            quiet(self.world, 'worktree', 'remove', '--force', str(side))
            check.release()
            out, err = drain.communicate(timeout=10)
        self.assertEqual(drain.returncode, 2, (out, err))
        self.assertEqual(self.queued(), [self.head])
        self.assertIn(str(side), out + err)
        self.assertIn('removed', out + err)
        self.assertNotIn('update-plan', out + err)

    def test_r7_brief_lock_queues_in_hook(self):
        document(self.world / RESULTS, {self.head: dict(result='pass')})
        (self.home / 'once').touch()
        with self.detached() as waiting:
            with (self.place / 'state.lock').open('a') as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                hook = self.begin(*RUST, '--queue', '--start', GIT_PREFIX='', WAITING=str(self.home))
                blocked = waiting.wait(10)
            waiting.release()
            said = self.success(hook)
            self.assertEqual(blocked, hook.pid)
            self.assertIn('[QUEUED]', said)
        self.assertEqual(self.queued(), [])
        self.assertNotIn('verify --queue ', self.logfile.read_text())

    def test_r7_r8_stopped_before_queue(self):
        self.place.mkdir(exist_ok=True)
        with (self.place / 'state.lock').open('a') as lock, self.detached():
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.success(self.begin(*RUST, '--queue', '--start', GIT_PREFIX='', STOP_EARLY='1'))
            self.assertTrue(exited(int((self.home / 'workers').read_text())))
            self.assertFalse((self.world / QUEUE).exists())
            self.assertIn('verify --queue ' + self.head, self.logfile.read_text())

    def test_r8_failed_handshake(self):
        with self.detached():
            self.assertIn('handshake failed', self.call('--queue', '--start', code=2, NO_REPLY='1', **self.env))
        self.assertEqual(self.queued(), [self.head])
        log = self.logfile.read_text()
        self.assertIn('handshake failed', log)
        self.assertIn('verify --drain', log)

    def test_r2_r8_worker_environment(self):
        side = self.world / 'other/side'
        quiet(self.world, 'worktree', 'add', '-q', '--detach', str(side))
        startup = self.home / 'env'
        imported = self.home / 'imported'
        imported.touch()
        put(startup, b'echo "$$" >> "$HOME/imported"\n')
        document(self.world / RESULTS, {self.head: dict(result='pass')})
        with self.detached():
            self.success(self.begin(*RUST, '--root', str(side), '--queue', '--start', GIT_PREFIX='mine',
                                    BASH_ENV=str(startup), HARNESS_VERIFY_DIR='../verify'))
        self.assertNotIn((self.home / 'workers').read_text().strip(), imported.read_text().splitlines())
        self.assertEqual((self.home / 'words').read_text().splitlines(), [*RUST, '--root', str(side), '--drain'])
        self.assertEqual(self.queued(), [])
        self.assertFalse((side.parent / 'verify').exists())


if __name__ == '__main__':
    unittest.main()
