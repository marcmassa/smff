"""The last step of `export` fails, is stopped or meets another one after some files: what it wrote goes, and nothing else."""
import contextlib
import errno
import fcntl
import os
import shutil
import signal
import subprocess
from types import SimpleNamespace
from unittest import main, mock

from test_install_existing import BOOTSTRAP, IGNORE, ExistingTest, state

import inventory  # noqa: E402
import render_install  # noqa: E402


class HalfwayTests(ExistingTest):
    @contextlib.contextmanager
    def failing(self, call, at, action, more=None):
        """`os.<call>` does `action` in its call number `at`, together with `more` calls that fail."""
        real, calls = getattr(os, call), []

        def run(*args, **options):
            calls.append(args)
            return action(real, *args, **options) if len(calls) == at else real(*args, **options)
        with mock.patch.object(render_install.os, call, run), more or contextlib.nullcontext():
            yield

    def stopped(self, before, code, said, errors):
        self.assertEqual((code, said), (1, ''))
        self.assertRegex(errors, '^ERROR: .*nothing was written')
        self.assertEqual(state(self.root), before)

    def test_r8_a_disk_that_fails_leaves_everything_as_it_was(self):
        def full(real, *args, **options):
            raise OSError(errno.ENOSPC, 'No space left on device')

        def part(real, handle, content):
            real(handle, content[:len(content) // 2])
            full(real)
        self.team()
        before, files = state(self.root), len(inventory.load(self.release)['files']) - 1  # and the inventory itself
        for call, at, action in (('utime', 1, full), ('utime', 60, full), ('utime', files, full), ('mkdir', 2, full),
                                 ('mkdir', 9, full), ('write', 1, full), ('write', 1, part),
                                 ('write', 1, lambda real, handle, content: real(handle, content[:9]))):
            self.stopped(before, *self.install(self.failing(call, at, action)))

    def test_r8_a_disk_without_room_is_known_before_the_copy(self):
        before = state(self.root)
        for free, code in ((2 ** 20, 1), (2 ** 26, 0)):
            disk = SimpleNamespace(total=2 ** 30, free=free)
            result = self.install(mock.patch.object(render_install.shutil, 'disk_usage', lambda path: disk))
            self.assertEqual(result[0], code, result)
            if code:
                self.stopped(before, *result)

    def test_r8_what_cannot_be_removed_is_named(self):
        def action(real, name, **options):
            self.write('steering/theirs.md', 'just now\n')
            raise OSError(errno.EIO, 'Input/output error')
        code, said, errors = self.install(self.failing('unlink', 1, action, self.failing('utime', 60, lambda *a, **b: 1 / 0)))
        self.assertEqual((code, said), (1, ''))
        self.assertNotIn('nothing was written', errors)
        left = {str(path.relative_to(self.repo)) for path in self.repo.rglob('*')} - {'steering/theirs.md'}
        self.assertEqual(set(errors.split('removed: ')[1].split(': ')[0].split(', ')), left)
        self.assertIn('steering', left, 'the folder of someone else stays')

    def test_r8_a_new_folder_goes_with_what_was_in_it(self):
        self.repo.rmdir()
        before = state(self.root)
        self.stopped(before, *self.install(self.failing('utime', 60, lambda *args, **options: 1 / 0)))

    def test_r8_a_signal_stops_the_copy_and_nothing_stays(self):
        self.team()
        before = state(self.root)
        for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            self.addCleanup(signal.signal, number, signal.getsignal(number))
            handler = lambda *_: self.fail('the export did not take the signal')  # a shell ignores some in the background
            signal.signal(number, handler)
            stop = self.failing('utime', 60, lambda *args, **options: os.kill(os.getpid(), number))
            self.stopped(before, *self.install(stop))
            self.assertEqual(signal.getsignal(number), handler)

    def test_r8_a_signal_that_the_caller_ignores_does_not_stop_the_copy(self):
        self.addCleanup(signal.signal, signal.SIGHUP, signal.signal(signal.SIGHUP, signal.SIG_IGN))

        def hang_up(real, *args, **options):
            os.kill(os.getpid(), signal.SIGHUP)
            return real(*args, **options)
        code, _said, errors = self.install(self.failing('utime', 60, hang_up))
        self.assertEqual((code, signal.getsignal(signal.SIGHUP)), (0, signal.SIG_IGN), errors)

    def test_r8_what_someone_else_writes_during_the_copy_stays(self):
        def write(name):
            def action(real, *args, **options):
                self.write(name, 'just now\n')
                return real(*args, **options)
            return action
        for name in ('zz.md', 'check.sh', 'steering/global-conventions.md'):  # beside our files, and where one goes
            before = state(self.root)
            code, _said, errors = self.install(self.failing('mkdir', 2, write(name)))  # 1: the destination
            self.assertEqual((self.repo / name).read_text(), 'just now\n')
            if name == 'zz.md':
                self.assertEqual(code, 0)
                shutil.rmtree(str(self.repo))
                self.repo.mkdir()
                continue
            self.assertEqual(code, 1, errors)
            (self.repo / name).unlink()
            if '/' in name:
                (self.repo / name).parent.rmdir()
            self.assertEqual(state(self.root), before)

    def test_r8_an_export_waits_for_the_one_that_is_writing(self):
        before, other = state(self.root), os.open(str(self.repo), os.O_RDONLY)
        fcntl.flock(other, fcntl.LOCK_EX)
        waiting = subprocess.Popen([str(BOOTSTRAP), 'export', str(self.repo)], env=self.env, stdout=subprocess.DEVNULL)
        self.assertRaises(subprocess.TimeoutExpired, waiting.wait, timeout=3)
        self.assertEqual(state(self.repo), {'.': before[self.repo.name]})
        os.close(other)
        self.assertEqual((waiting.wait(), (self.repo / 'check.sh').is_file()), (0, True))

    def test_r8_two_exports_at_once_leave_one_installation(self):
        self.team()
        for dest in (self.repo, self.root / 'new'):
            running = [subprocess.Popen([str(BOOTSTRAP), 'export', str(dest)], env=self.env, stdout=subprocess.PIPE,
                                        stderr=subprocess.PIPE, text=True) for _ in range(4)]
            ended = [(one.communicate()[1], one.returncode) for one in running]
            self.assertEqual(sorted(code for _errors, code in ended), [0, 1, 1, 1], ended)
            _document, found = inventory.status(dest)
            self.assertEqual((found['modified'], found['missing']), ([], []))
        self.assertEqual(sorted(path.name for path in self.root.iterdir()), ['new', self.repo.name])
        self.assertEqual((self.repo / IGNORE).read_bytes().count(b'/.harness/*'), 1)


if __name__ == '__main__':
    main()
