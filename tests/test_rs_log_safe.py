"""FEAT-023, R3 and R8. The limits of `on-agent` in Rust: its time, its size, its lock, and who wants to hold it. As test_rs_log.py."""
import fcntl
import json
import os
import resource
import signal
import socket
import subprocess
import sys
import threading
import time
import unittest

from test_rs_log import (  # noqa: F401 - unittest calls setUpModule
    AGENT, ENV, MANIFEST, SECONDS, START, STOP, WHOLE, HookTest, group, setUpModule, short)
import activity  # its folder is in the path since test_rs_log

CATALOGUE, LISTENER = '.agents/schemas/modules.json', '.agents/lib/activity.py'


def alive(pid):
    return subprocess.run(['ps', '-o', 'pid=', '-p', str(pid)], capture_output=True).stdout.strip()


class LimitTests(HookTest):
    def fill(self, size, end=b'\n'):
        self.log.parent.mkdir(exist_ok=True)
        lines = b''.join(b'{"n": %07d}\n' % number for number in range(size // 15 - 5))
        self.log.write_bytes(lines + b' ' * (size - len(lines) - len(end)) + end)
        return self.log.read_bytes()

    def test_r8_an_input_without_an_end(self):
        for given, there in (WHOLE, True), (b'', False), (b'{"hook', False):
            self.unclosed(given)
            self.assertEqual(self.log.exists(), there)
            self.log.unlink(missing_ok=True)
        for source in 'yes', 'echo "$0"; yes ""':
            with group(['sh', '-c', source, WHOLE.decode()], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as endless:
                began = time.monotonic()
                with self.start(endless.stdout) as child:
                    _, child.returncode, used = os.wait4(child.pid, 0)
                    self.assertEqual((child.returncode, child.stdout.read()), (0, b''))
                self.assertLess(time.monotonic() - began, SECONDS)
                self.assertLess(used.ru_maxrss * (1 if sys.platform == 'darwin' else 1024), 400e6)
            self.assertFalse(self.log.exists())
        self.tell(b'', order=['sh', '-c', 'exec "$@" <&-', 'sh', *self.program()])
        self.assertFalse(self.log.exists())

    def test_r3_r8_ten_megabytes(self):
        given = json.dumps(dict(STOP, last_assistant_message='ñ secret\n"' * 1_000_000)).encode()
        self.wrote(1, given)
        self.wrote(0, given[:-1])

    def test_r3_r8_the_lock_of_another(self):
        before = self.fill(280)
        with self.log.open('rb') as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            took = self.tell()
            self.assertTrue(1.1 < took < 1.8, took)  # before the 2 s of bootstrap.sh, which would leave its Git
            self.unclosed(WHOLE)  # the two waits together
            self.assertEqual(self.log.read_bytes(), before)
            threading.Timer(0.5, lambda: fcntl.flock(held, fcntl.LOCK_UN)).start()
            self.assertGreater(self.tell(), 0.4)
        self.assertEqual(self.log.read_bytes().count(b'\n'), before.count(b'\n') + 1)

    def test_r3_the_cut_at_the_limit(self):
        self.tell()
        line = self.log.stat().st_size
        for size in (activity.LIMIT - line - 1, activity.LIMIT - line, activity.LIMIT + 5_000_000):
            for end in b'\n', b'{"v": 1, "at':
                self.fill(size, end)
                self.both(AGENT)
        for text in b'x' * activity.LIMIT, b'x', b'\n':
            self.log.write_bytes(text)
            self.both(AGENT)

    def test_r3_r8_both_languages_at_once_while_the_file_is_cut(self):
        def slow(path, halve=activity._halve):  # who does not wait for the lock loses its line
            text = path.read_bytes()
            time.sleep(0.1)
            path.write_bytes(text)
            return halve(path)
        activity._halve = slow
        for turn in range(16):
            before = self.fill(activity.LIMIT - 60 - turn * 40).splitlines()
            writers = [threading.Thread(target=activity.receive, args=(self.project, 'session started', None, {'session': 'python'})) for _ in range(4)]
            writers += [threading.Thread(target=self.tell, args=(START,)) for _ in range(4)]
            for step in threading.Thread.start, threading.Thread.join:
                for writer in writers[::turn % 2 * 2 - 1]:
                    step(writer)
            after = self.log.read_bytes()
            lines, old = after.splitlines()[-8:], after.splitlines()[:-8]
            self.assertEqual(sorted(json.loads(line)['session'] for line in lines), sorted(['python'] * 4 + [short(START['session_id'])] * 4))
            self.assertTrue(after.endswith(b'\n') and 60_000 < len(old) < len(before) and old == before[-len(old):], turn)

    def test_r8_a_line_that_does_not_fit_leaves_no_part(self):
        def limit():
            signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
            resource.setrlimit(resource.RLIMIT_FSIZE, (100, resource.RLIM_INFINITY))
        for end in b'\n', b'{"v':
            before = self.fill(90, end)
            done = subprocess.run(self.program(), input=WHOLE, env=self.env, timeout=10, capture_output=True, preexec_fn=limit, restore_signals=False)
            self.assertEqual((done.returncode, done.stdout, done.stderr), (0, b'', b''))
            self.assertEqual(self.log.read_bytes(), before)

    def test_r8_a_git_that_does_not_end_is_stopped(self):
        planted, mark = self.place / 'git', self.place / 'pids'
        planted.write_text(f'#!/bin/sh\necho $$ >"{mark}"\nexec sleep 47\n')
        planted.chmod(0o755)
        self.env['PATH'] = f'{self.place}:{ENV["PATH"]}'
        self.tell()
        self.assertFalse(self.log.exists())
        time.sleep(0.2)
        alive = subprocess.run(['ps', '-o', 'pid=', '-p', mark.read_text().strip()], capture_output=True, text=True).stdout
        if alive:
            os.kill(int(alive), signal.SIGKILL)
        self.assertFalse(alive)


class HostileTests(HookTest):
    def lines(self):
        return self.log.read_bytes().splitlines() if self.log.exists() else []

    def grow(self, name, size):
        """More bytes in a file of JSON, which mean nothing."""
        path = self.project / name
        with path.open('a') as out:
            out.write(' ' * (size - path.stat().st_size))

    def test_r8_after_its_line_nothing_holds_it(self):
        path = self.project / CATALOGUE
        whole = path.read_text()
        for size, times in (0, 900), (3_000_000, 200):
            catalogue = json.loads(whole)
            catalogue['modules'] = {'insight': dict(catalogue['modules']['insight'], paths=[LISTENER], listeners=[LISTENER] * times)}
            path.write_text(json.dumps(catalogue))
            self.grow(MANIFEST, size)
            self.tell()
            self.assertEqual(len(self.lines()), 1)
            self.log.unlink()

    def test_r8_what_ends_its_group_ends_its_git(self):
        config = self.project / '.git/config'
        config.unlink()
        os.mkfifo(config)
        self.tell()  # alone, it stops it when the time is over
        for number in signal.SIGTERM, signal.SIGKILL, None:
            with self.start() as child:
                child.stdin.write(WHOLE)
                child.stdin.close()
                git = b''
                for _ in range(150):
                    git = git or subprocess.run(['pgrep', '-P', str(child.pid)], capture_output=True).stdout.strip()
                    if git:
                        break
                    time.sleep(0.005)
                self.assertTrue(git)
                os.killpg(child.pid, number) if number else None
                child.wait(timeout=5)
                time.sleep(0.1)
                left = alive(git.decode())
                os.kill(int(git), signal.SIGKILL) if left else None
                self.assertFalse(left, number)

    def test_r8_a_manifest_or_a_catalogue_that_is_no_file_or_too_large(self):
        for name in MANIFEST, CATALOGUE:
            path = self.project / name
            whole, large = path.read_bytes(), self.place / 'large'
            for size, count in (8_000_000, 1), (8_000_001, 0):
                self.grow(name, size)
                self.tell()
                self.assertEqual(len(self.lines()), count, (name, size))
                self.log.unlink(missing_ok=True)
            with large.open('wb') as out:
                out.truncate(3_000_000_000)
            for to in large, '/dev/zero', None:
                path.unlink()
                path.symlink_to(to) if to else os.mkfifo(path)
                began = time.monotonic()
                with self.start() as child:
                    try:
                        child.stdin.write(WHOLE)
                        child.stdin.close()
                    except BrokenPipeError:  # it ended before it read, as it may
                        pass
                    _, child.returncode, used = os.wait4(child.pid, 0)
                self.assertEqual(child.returncode, 0)
                self.assertLess(time.monotonic() - began, 1, to)
                self.assertLess(used.ru_maxrss * (1 if sys.platform == 'darwin' else 1024), 100e6, to)
                self.assertEqual(self.lines(), [])
            path.unlink()
            path.write_bytes(whole)

    def test_r8_an_input_that_is_not_ready_yet_is_waited_for(self):
        ours, its = socket.socketpair()
        with ours, its:
            its.setblocking(False)

            def later():
                for part in WHOLE[:40], WHOLE[40:]:
                    time.sleep(0.15)
                    ours.sendall(part)
                ours.shutdown(socket.SHUT_WR)
            writer = threading.Thread(target=later)
            with self.start(its) as child:
                writer.start()
                self.assertEqual((child.wait(timeout=5), child.stdout.read()), (0, b''))
            writer.join()
        self.assertEqual(len(self.lines()), 1)
        ours, its = socket.socketpair()
        with ours, its:
            its.setblocking(False)
            ours.sendall(WHOLE)
            began = time.monotonic()
            with self.start(its) as child:
                self.assertEqual(child.wait(timeout=5), 0)
            self.assertTrue(0.9 < time.monotonic() - began < 2)
        self.assertEqual(len(self.lines()), 2)

    def test_r3_a_framework_that_is_a_link(self):
        """The files of `insight` are looked for in the project. The Python looked beside the place where the link leads."""
        away = self.place / 'away'
        away.mkdir()
        (self.project / '.agents').rename(away / '.agents')
        (self.project / '.agents').symlink_to(away / '.agents')
        self.tell()
        self.assertEqual(len(self.lines()), 1)
        (self.project / 'docs').rename(away / 'docs')
        self.tell(AGENT)
        self.assertEqual(len(self.lines()), 1)


if __name__ == '__main__':
    unittest.main()
