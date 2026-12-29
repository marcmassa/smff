"""FEAT-024 T40. A run that is killed, told to stop, or at once with the other language."""
import fcntl
import json
import os
import shutil
import signal
import subprocess as sp
import time
import unittest

from factory_support import PYTHON, One, ask, commit, driver, results
from program_support import script
from twins import machine, observe
from twins.seed import put

KEPT = 'verify/verified.json'


class Ends(One):
    kind = 'moving-main'

    def begin(self, **env):
        child = sp.Popen([driver(), 'run'], cwd=self.root, env=dict(observe.environment(self.world), **env), stdout=sp.PIPE, stderr=sp.PIPE,
                         text=True, start_new_session=True)
        self.addCleanup(child.communicate)
        self.addCleanup(lambda: child.poll() is None and child.kill())
        return child

    def test_r8_killed_in_the_middle_there_is_no_result(self):
        with machine.Barrier(self.world) as barrier:
            child = self.begin()
            barrier.wait(20)
            child.kill()
            self.assertEqual(child.wait(10), -signal.SIGKILL)
            barrier.release()
        self.assertEqual(results(self.world), {})
        self.passed(code=1)
        self.verify()  # what it left does not stop the next one
        self.passed()
        (self.world / 'home/checked').unlink()
        with machine.Barrier(self.world) as barrier:
            child = self.begin()
            barrier.wait(20)
            self.assertEqual(results(self.world), {}, 'what is judged again has no result until it ends')
            child.kill()
            child.wait(10)
            barrier.release()
        self.passed(code=1)

        # A failure stays: without it, a pass of another commit with the same files would count.
        fail = {self.head: dict(result='fail', exit=1)}
        put(self.world / KEPT, json.dumps(fail).encode())
        (self.world / 'home/checked').unlink()
        with machine.Barrier(self.world) as barrier:
            child = self.begin()
            barrier.wait(20)
            child.kill()
            child.wait(10)
            barrier.release()
        self.assertEqual(results(self.world), fail)

    def test_r8_a_check_that_was_stopped_and_says_that_it_is_well(self):
        put(self.root / 'check.sh', b'#!/bin/sh\ntrap "exit 0" TERM\necho >"$HOME/ready"\nwhile :; do sleep 0.1; done\n', True)
        commit(self.world, 'check.sh')
        child = self.begin()
        with (self.world / 'home/ready').open('rb') as ready:  # a pipe of the fixture
            ready.read(1)
        child.send_signal(signal.SIGTERM)
        self.assertEqual(child.wait(20), 128 + signal.SIGTERM)
        self.assertEqual(results(self.world), {})

    def test_r8_told_to_stop_it_stops_the_check(self):
        for told in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            with self.subTest(told=told), machine.Barrier(self.world) as barrier:
                child = self.begin()
                check = barrier.wait(20)
                child.send_signal(told)
                self.assertEqual(child.wait(20), 128 + told)
                with self.assertRaises(ProcessLookupError):
                    os.kill(check, 0)
                self.assertEqual(results(self.world), {})
                (self.world / 'home/checked').unlink()
                barrier.released = True

    def test_r7_each_language_waits_for_the_tree_of_the_other(self):
        busy = dict(HARNESS_VERIFY_WAIT_SECONDS='0')
        for mine, other in ([driver(), 'run'], PYTHON), (PYTHON, [driver(), 'run']):
            with self.subTest(mine=mine), machine.Barrier(self.world) as barrier:
                child = sp.Popen(mine, cwd=self.root, env=observe.environment(self.world), stdout=sp.DEVNULL, stderr=sp.DEVNULL)
                barrier.wait(20)
                code, _, said = ask(self.world, other, **busy)
                self.assertEqual((code, 'the verification tree is busy' in said), (2, True), said)
                barrier.release()
                self.assertEqual(child.wait(20), 0)
            (self.world / 'home/checked').unlink()

    def test_r7_a_record_that_another_writes_meanwhile_is_not_lost(self):
        with machine.Barrier(self.world) as barrier:
            child = self.begin()
            barrier.wait(20)
            with (self.world / 'verify/state.lock').open('a') as turn:
                fcntl.flock(turn, fcntl.LOCK_EX)
                barrier.release()
                with self.assertRaises(sp.TimeoutExpired):
                    child.wait(1)
                put(self.world / KEPT, json.dumps({'c' * 40: dict(result='pass')}).encode())
            self.assertEqual(child.wait(20), 0)
        self.assertEqual(set(results(self.world)), {self.head, 'c' * 40})


class Points(One):
    def cut(self, words):
        """A run that is killed as soon as this command of Git ends."""
        real = shutil.which('git', path=observe.environment(self.world)['PATH'])
        script(self.world / 'cut/git', f'#!/bin/sh\n"{real}" "$@" || exit\ncase "$*" in "-c core.sparseCheckout=false {words}"*) kill -9 $PPID ;; esac\n')
        code = ask(self.world, [driver(), 'run'], PATH=f'{self.world}/cut:{observe.environment(self.world)["PATH"]}')[0]
        self.assertEqual(code, -signal.SIGKILL)

    def test_r8_a_tree_that_was_cut_is_known(self):
        self.cut('worktree add')
        self.assertFalse((self.tree / '.harness/verification-tree').exists())
        self.verify()

    def test_r3_a_tree_that_was_cut_does_not_say_how_it_is_written(self):
        self.verify()
        before = (self.tree / 'a.txt').read_bytes()
        sp.run(['git', 'config', 'core.autocrlf', 'true'], cwd=self.root, check=True)
        self.cut('checkout --detach --force')
        later = time.time() + 9
        os.utime(self.root / '.git/worktrees/tree/index', (later, later))  # or Git looks again at what is as new as its index
        sp.run(['git', 'config', '--unset', 'core.autocrlf'], cwd=self.root, check=True)
        self.verify()
        self.assertEqual((self.tree / 'a.txt').read_bytes(), before)

    def test_r8_killed_at_each_call_of_git(self):
        """Neither a result nor a tree that stops the next run, wherever it is killed."""
        real = shutil.which('git', path=observe.environment(self.world)['PATH'])
        tools, count = self.world / 'tools', self.world / 'home/count'
        script(tools / 'git', f'#!/bin/sh\necho >>"{count}"\n[ "$(wc -l <"{count}")" -ne "$AT" ] || {{ kill -9 $PPID; exit 1; }}\n'
                              f'exec "{real}" "$@"\n')
        put(self.root / 'check.sh', b'#!/bin/sh\nexit 0\n', True)
        commit(self.world, 'check.sh')
        path = f'{tools}:{observe.environment(self.world)["PATH"]}'
        written = False
        for at in range(1, 60):
            count.unlink(missing_ok=True)
            code, *said = ask(self.world, [driver(), 'run'], PATH=path, AT=str(at))
            if code != -signal.SIGKILL:
                break
            left = results(self.world)
            written = written or bool(left)
            self.assertEqual(bool(left), written and at > 15, at)  # only when it is whole, and the end is told after it
            self.assertLessEqual({(one['result'], one['exit']) for one in left.values()}, {('pass', 0)})
        self.assertEqual((code, at > 17), (0, True), (at, said))
        self.assertEqual(self.record()['result'], 'pass')


if __name__ == '__main__':
    unittest.main()
