"""FEAT-023, R5: taking the file of a program that another computer built. `test_take.pack.py` has the making of it.

What takes and runs a program finds neither Cargo nor Python: its PATH has only the tools of TOOLS."""
import os
from pathlib import Path
import platform
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

from program_support import BOOT, PROGRAM, ROOT, ProgramTest, digest, false_tool, finish, script, start
from test_program_projects import NOT_INSTALLED

TOOLS = 'bash cat chmod dirname find grep head ln ls mkdir mktemp mv readlink rm rmdir sleep tr'.split()
SOURCE, OTHER = 'a' * 64, 'b' * 64
MAC = sys.platform == 'darwin'
TARGET = f"{platform.machine().replace('arm64', 'aarch64')}-{platform.system().lower()}"
MOST = 16 << 20


def quoted(path):
    return shlex.quote(str(path))


def few(folder):
    """The tools that a computer without Rust and Python has."""
    folder.mkdir()
    for name in TOOLS:
        (folder / name).symlink_to(shutil.which(name))
    tool = next(name for name in ('sha256sum', 'openssl', 'shasum') if shutil.which(name))
    (folder / tool).symlink_to(shutil.which(tool))
    assert not any(shutil.which(name, path=str(folder)) for name in ('cargo', 'rustc', 'python3', 'python', 'curl'))
    return str(folder)


def state(folder):
    """All that a folder has: names, rights, links and bytes. None if it is not there."""
    if not folder.exists():
        return None
    return {path.relative_to(folder).as_posix(): (path.lstat().st_mode, os.readlink(path) if path.is_symlink() else path.read_bytes() if path.is_file() else '')
            for path in folder.rglob('*')}


class TakeTest(ProgramTest):
    @classmethod
    def setUpClass(cls):
        place = tempfile.TemporaryDirectory()
        cls.addClassCleanup(place.cleanup)
        cls.exported = Path(place.name) / 'exported'
        subprocess.run([BOOT, 'export', cls.exported, '--modules', 'program'], cwd=ROOT, check=True, capture_output=True, timeout=60)

    def setUp(self):
        super().setUp()
        self.env['PATH'] = few(self.root / 'few')
        self.here = self.root / 'a project'
        shutil.copytree(self.exported, self.here)
        self.mark = self.root / 'ran'

    def false(self, body=f'echo smff {SOURCE}', name='a file'):
        """A program that leaves a mark when it runs. As one that arrives, it has no permission to run."""
        file = script(self.root / name, f'#!/bin/sh\necho ran >> {quoted(self.mark)}\n{body}\n')
        file.chmod(0o600)
        return file

    def order(self, file, **other):
        said = {'take': file, 'source': SOURCE, 'target': TARGET, 'digest': other.get('digest') or digest(file), **other}
        return [f'--{name}={value}' for name, value in said.items() if value is not None]

    def take(self, *order, code=0, **more):
        return self.command(self.here, BOOT, 'program', *order, code=code, **more)

    def refused(self, order, reason, ran=False, **more):
        """Exit 2, the reason, the store as it was, and nothing run before all that the order says was looked at."""
        before = state(self.data)
        said = self.take(*order, code=2, **more)
        self.assertEqual(said.stdout, '')
        self.assertIn('No program was taken: ', said.stderr)
        self.assertRegex(said.stderr, reason)
        self.assertEqual(state(self.data), before)
        self.assertEqual(self.mark.exists(), ran)
        self.mark.unlink(missing_ok=True)
        return said.stderr

    def another(self):
        """A store that has a program already."""
        self.take(*self.order(self.false(f'echo smff {OTHER}', 'before'), source=OTHER))
        self.mark.unlink()


class TakenTests(TakeTest):
    def test_r5_it_is_put_in_the_store_and_serves_the_project_that_asks_for_it(self):
        file = self.false(f'/usr/bin/env > {quoted(self.root)}/env\necho smff {SOURCE}')
        name = digest(file)
        self.assertNotEqual((self.here / PROGRAM / 'source').read_text().split()[0], SOURCE, 'this project asks for another version')
        for _ in range(2):
            self.assertEqual(self.take(*self.order(file)).stderr, '')
            receipt = f'{SOURCE}.{TARGET}'
            self.assertEqual({path: (oct(mode & 0o777), data) for path, (mode, data) in state(self.store).items()},
                             {name: ('0o500', file.read_bytes()), receipt: ('0o600', f'{SOURCE}\n{TARGET}\n{name}\n'.encode())})
        self.assertEqual(self.data.stat().st_mode & 0o777, 0o700)
        self.assertIn('PWD=', (self.root / 'env').read_text())
        self.assertLessEqual({line.split('=')[0] for line in (self.root / 'env').read_text().splitlines()}, {'PWD', 'SHLVL', '_', 'OLDPWD'})
        self.assertEqual(self.launch(self.project(SOURCE)).stdout, f'smff {SOURCE}\n')

    def test_r5_the_file_is_found_from_the_folder_of_the_person(self):
        file = self.false(name='-r it is')
        self.command(self.root, self.here / BOOT, 'program', *self.order(file, take=file.name))
        self.assertTrue(self.store.exists())

    def test_r5_the_launcher_of_before_is_not_used_if_it_was_changed(self):
        with (self.here / PROGRAM / 'run.sh').open('a') as launcher:
            launcher.write(f'touch {quoted(self.mark)}\n')
        self.assertRegex(self.take(*self.order(self.false()), code=2).stderr, NOT_INSTALLED.format('run.sh'))
        self.assertEqual((self.mark.exists(), self.store.exists()), (False, False))

    def test_r5_without_python_a_launcher_that_is_not_here_is_said(self):
        shutil.rmtree(self.here / PROGRAM)
        self.assertRegex(self.take('--version', code=2).stderr, NOT_INSTALLED.format('run.sh') + '.*update-plan')


class RefusedTests(TakeTest):
    def test_r5_each_datum_that_is_wrong_missing_or_twice(self):
        file, elsewhere = self.false(), 'x86_64-linux' if TARGET != 'x86_64-linux' else 'aarch64-darwin'
        order = self.order(file)
        for turn in range(2):
            for wrong, reason in ((dict(digest=OTHER), f'has the digest {digest(file)}, and the order says {OTHER}'),
                                  (dict(target=elsewhere), f'this computer is {TARGET}, and the order is for {elsewhere}'), (dict(target=''), '--target= is not of'),
                                  (dict(source='A' * 64), 'with 64 digits, once each'), (dict(source=SOURCE[1:]), 'with 64 digits, once each'), (dict(digest='../x'), 'with 64 digits, once each'),
                                  (dict(digest=None), 'with 64 digits, once each'), (dict(source=None), 'with 64 digits, once each'), (dict(target=None), 'with 64 digits, once each')):
                with self.subTest(turn=turn, wrong=wrong):
                    self.refused(self.order(file, **wrong), reason)
            self.refused([*order, order[1]], 'with 64 digits, once each')
            self.refused([*order, '--force'], '--force is not of this order')
            self.refused(['--take', str(file)], '--take is not of this order')
            self.refused(self.order(file, source=OTHER), f'answers .*{SOURCE}.*, and the order says the source {OTHER}', ran=True)
            if not turn:
                self.another()

    def test_r5_what_is_not_the_whole_file(self):
        whole = self.false()
        name, bytes_ = digest(whole), whole.read_bytes()
        cut, link, lost, fifo, large, shut = (self.root / name for name in ('cut', 'link', 'lost', 'fifo', 'large', 'shut'))
        cut.write_bytes(bytes_[:-9])
        link.symlink_to(whole)
        lost.symlink_to(self.root / 'nowhere')
        os.mkfifo(fifo)
        with large.open('wb') as file:
            file.write(bytes_)
            file.truncate(MOST + 1)
        shut.write_bytes(bytes_)
        shut.chmod(0)
        for turn in range(2):
            for file, reason in ((cut, f'has the digest {digest(cut)}'), (link, 'is not a plain file'), (lost, 'is not a plain file'), (fifo, 'is not a plain file'),
                                 (self.root, 'is not a plain file'), (self.root / 'none', 'there is no file'), (large, 'more than 16 MB'), (shut, 'that you can read')):
                with self.subTest(turn=turn, file=file.name):
                    self.refused(self.order(file, digest=digest(large) if file == large else name), reason)
            if not turn:
                self.another()

    def test_r5_a_file_that_changes_while_it_is_read(self):
        # The tool that copies it is false: it changes the file before its work, or after it.
        name = digest(self.false())
        path = quoted(self.root / 'a file')
        for before in (f'echo more >> {path}', f'rm {path}; mkfifo {path}'):
            with self.subTest(before=before):
                file = self.false()
                (self.root / 'few/head').unlink()
                false_tool(self.root / 'few', 'head', f'PATH=/bin:/usr/bin\n[ "$2" = 200 ] || {{ {before}; }}')
                if 'mkfifo' in before:  # what was opened is whole
                    self.take(*self.order(file, digest=name))
                else:
                    self.refused(self.order(file, digest=name), 'has the digest')
                file.unlink()

    def test_r5_a_link_put_in_its_place_after_it_was_looked_at(self):
        file = self.false()
        order, path = self.order(file), quoted(file)
        (self.root / 'few/mktemp').unlink()  # it runs between that look and the copy
        false_tool(self.root / 'few', 'mktemp', f'/bin/mv {path} {path}.away; /bin/ln -s {path}.away {path}')
        self.refused(order, 'changed or could not be copied')
        self.assertTrue(file.is_symlink())

    @unittest.skipUnless(MAC, 'only macOS marks what was downloaded')
    def test_r5_the_mark_of_a_download_is_said_and_not_taken_away(self):
        file, mark = self.false(name="it's a file"), 'com.apple.quarantine'
        order = self.order(file)
        self.command(self.root, '/usr/bin/xattr', '-w', mark, '0081;00000000;Example;', file)
        self.assertNotIn('xattr', self.refused(self.order(file, digest=OTHER), 'has the digest'), 'the mark of another file is not to be taken away')
        said = self.refused(order, 'mark of a download')
        self.command(self.root, '/usr/bin/xattr', '-p', mark, file)
        [line] = [line for line in said.splitlines() if line.startswith('xattr ')]
        self.command(self.root, 'bash', '-c', line, PATH='/usr/bin:/bin')
        self.take(*order)

    def test_r5_a_program_that_lies_fails_or_does_not_start(self):
        bodies = {f'echo smff {OTHER}': 'answers', 'echo ok': 'answers ok', '': 'answers', f'echo smff {SOURCE}; echo more': 'answers',
                  f"printf 'smff \\0{SOURCE}\\n'": 'answers', f"printf 'smff {SOURCE}'": 'answers', f'echo smff {SOURCE}; echo': 'answers',
                  f"echo smff {SOURCE}; printf '%0200d' 0 | /usr/bin/tr 0 '\\n'; echo more": 'answers|does not start or fails',  # who writes too much can die of it
                  f'echo smff {SOURCE} >&2': 'answers', "printf '\\033[2J'": r"answers \$'\\(E|033)\[2J'", '/bin/chmod 700 "$0"; echo more >> "$0"; echo smff ' + SOURCE: 'was changed', 'while echo y; do :; done': 'does not start or fails',
                  f'echo smff {SOURCE}; exit 3': r'does not start or fails \(exit 3\)', 'kill -9 $$': r'does not start or fails \(exit 137\)'}
        for body, reason in bodies.items():
            with self.subTest(body=body):
                self.refused(self.order(self.false(body)), reason, ran=True)
        alien = self.root / 'alien'
        alien.write_bytes(b'\x7fELF\x02\x01\x01' + bytes(200))
        self.refused(self.order(alien), 'does not start or fails')
        self.another()
        self.refused(self.order(self.false('exit 1')), 'does not start or fails', ran=True)

    def test_r5_a_program_that_hangs_is_stopped_with_all_that_it_started(self):
        pids = quoted(self.root / 'pids')
        for body in (f'sleep 60 & echo $! $$ > {pids}; echo smff {SOURCE}; wait', f'sleep 60 & echo $! $$ > {pids}; echo smff {SOURCE}'):
            with self.subTest(body=body):
                began = time.monotonic()
                self.refused(self.order(self.false(f'PATH=/bin:/usr/bin\n{body}')), 'did not end in 5 seconds', ran=True)
                self.assertTrue(4.9 < time.monotonic() - began < 20)
                self.gone()

    def gone(self):
        for pid in map(int, (self.root / 'pids').read_text().split()):
            for _ in range(50):
                try:
                    os.kill(pid, 0)
                except ProcessLookupError:
                    break
                time.sleep(0.1)
            else:
                self.fail(f'{pid} is still there')

    def test_r5_the_person_stops_it(self):
        for number in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            with self.subTest(number=number):
                file = self.false(f'PATH=/bin:/usr/bin\necho $$ > {quoted(self.root)}/pids; exec sleep 60')
                process = start(self.here, [BOOT, 'program', *self.order(file)], self.env)
                for _ in range(300):
                    if (self.root / 'pids').exists() and (self.root / 'pids').read_text().strip():
                        break
                    time.sleep(0.05)
                process.send_signal(number)
                finish(process, 20)
                self.assertNotEqual(process.returncode, 0)
                self.gone()
                self.assertIsNone(state(self.data))
                (self.root / 'pids').unlink()


class StoreTests(TakeTest):
    def test_r5_a_store_that_others_can_change_or_in_the_project(self):
        self.another()
        order = self.order(self.false())
        self.store.chmod(0o777)
        self.refused(order, 'others can use or change')
        self.store.chmod(0o700)
        self.refused(order, 'is inside', SMFF_PROGRAMS=str(self.here / 'one/two'))
        self.assertFalse((self.here / 'one').exists())
        self.refused(order, 'absolute path', SMFF_PROGRAMS='store')
        self.refused(order, 'cannot write in', SMFF_PROGRAMS=str(self.root / 'a file/store'))

    def test_r5_what_is_in_its_place_is_not_written_over(self):
        self.another()
        file = self.false()
        order, program, receipt = self.order(file), self.store / digest(file), self.store / f'{SOURCE}.{TARGET}'
        for path, reason in ((program, 'was changed. Delete it'), (receipt, 'Delete it')):
            for make in (Path.mkdir, lambda path: path.symlink_to(self.root), lambda path: path.symlink_to(self.root / 'nowhere')):
                with self.subTest(path=path.name):
                    make(path)
                    self.refused(order, reason, ran=True)
                    path.unlink() if path.is_symlink() else path.rmdir()
        program.write_text('another')
        self.refused(order, 'was changed. Delete it', ran=True)
        program.unlink()
        receipt.write_text('of another')
        self.take(*order)
        self.launch(self.project(SOURCE))

    def test_r5_a_tool_that_fails_or_is_cut_leaves_nothing_wrong(self):
        order = self.order(self.false())
        for tool, reason, end in (('ln', 'hard links', 1), ('mv', 'cannot write', 1), ('chmod', 'cannot write', 1), ('mktemp', 'cannot write', 1), ('ln', '', 9), ('mv', '', 9), ('head', '', 9)):
            with self.subTest(tool=tool, end=end):
                (self.root / 'few' / tool).unlink()
                script(self.root / 'few' / tool, '#!/bin/bash\n' + ('exit 1\n' if end == 1 else 'kill -9 $PPID\n'))
                if end == 1:
                    self.refused(order, reason, ran=tool in ('ln', 'mv'))
                else:  # a cut can leave its folder, and never a receipt of what is not whole
                    process = start(self.here, [BOOT, 'program', *order], self.env)
                    finish(process, 30)
                    self.assertNotEqual(process.returncode, 0)
                    self.assertEqual([*self.store.glob('*.*-*')], [])
                (self.root / 'few' / tool).unlink()
                (self.root / 'few' / tool).symlink_to(shutil.which(tool))
        self.take(*order)
        self.launch(self.project(SOURCE))

    def test_r5_without_a_tool_of_digests_nothing_is_run(self):
        order = self.order(self.false())
        for name in ('sha256sum', 'openssl', 'shasum'):
            (self.root / 'few' / name).unlink(missing_ok=True)
            script(self.root / 'few' / name, '#!/bin/sh\nexit 1\n')
        self.assertIn('cannot be worked out', self.take(*order, code=2).stderr)
        self.assertEqual((self.mark.exists(), self.store.exists()), (False, False))


if __name__ == '__main__':
    unittest.main()
