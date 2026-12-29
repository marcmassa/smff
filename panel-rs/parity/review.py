"""Read-only regressions at the two public boundaries, without sockets."""
from contextlib import contextmanager
import errno
import json
import os
import select
import signal
import sys
import subprocess
import time
import tempfile
from pathlib import Path
import unittest

from look import BINARY, HERE, Folders, panel, panel_look, probe, project, repository, run, write


@contextmanager
def process(args, **options):
    child = subprocess.Popen(args, start_new_session=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **options)
    try:
        yield child
    finally:
        try:
            os.killpg(child.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        child.communicate(timeout=3)


def hold_reader(fifo):
    until = time.monotonic() + 3
    while time.monotonic() < until:
        try:
            return os.open(fifo, os.O_WRONLY | os.O_NONBLOCK)
        except OSError as error:
            if error.errno != errno.ENXIO:
                raise
            time.sleep(.01)
    raise TimeoutError('no reader of the list')


class Display(Folders):
    def inspect(self):
        code, result = probe('inspect', body={'folder': str(self.root)})
        self.assertEqual(code, 200)
        code, out, err = run([BINARY, '--look', str(self.root), '--json'], self.home)
        self.assertEqual((code, json.loads(out), err), (0, result, b''))
        return result

    def settings(self, *values):
        write(self.root / '.git/config', '[credential]\n' + ''.join(
            'helper = ' + json.dumps(value, ensure_ascii=False) + '\n' for value in values))
        return [one['value'] for one in self.inspect()['programs']]

    def test_shell_syntax_survives(self):
        commands = ["!echo 'a://';touch${IFS}ran;echo${IFS}@", 'a://;touch${IFS}ran;@x']
        commands += [f'!echo a://{sign}run@host' for sign in ";|&$`()<>\"'"]
        self.assertEqual(self.settings(*commands), commands)
        original = panel_look.look(str(self.root))['programs']
        self.assertEqual(original[0]['value'], commands[0])
        self.assertEqual(original[1]['value'], 'a://x')
        code, shown, error = run([BINARY, '--look', self.root], self.home)
        self.assertEqual((code, error), (0, b''))
        for command in commands:
            self.assertIn(('credential.helper = ' + command).encode(), shown)
        self.assertFalse((self.home / 'ran').exists())

    def test_redaction_is_visible_before_cut(self):
        address = 'https://me:secret' + 'x' * 520 + '@example.org/path'
        self.assertEqual(self.settings(address + ';run'), ['https://[redacted]@example.org/path;run'])

    def test_simple_secrets(self):
        write(self.root / 'PROJECT.md', '<!-- smff:write https://me:se/cr et@host/p?token=hidden&x=1 -->')
        values = self.settings('!fetch https://me:pass word@host/p?token=masked;run')
        self.assertEqual(values, ['!fetch https://me:pass word@host/p?token=[redacted];run'])
        note = self.inspect()['left']['places'][0][-1]
        self.assertEqual(note, 'https://[redacted]@host/p?token=[redacted]&x=1')

    def test_command_arguments_survive_on_every_display(self):
        commands = ['!env A=a://b:c touch ran @x', '!A=a://b:c touch ran @x',
                    '!{env,A=a://,touch,ran,@x}', '!{env,A=a://?token=x,touch,ran,@x}']
        commands += [f'!A=a://b:c{sep}touch{sep}ran{sep}@x' for sep in '\n\t\u00a0{},␊␡']
        expected = [panel_look.visible(one.replace('token=x', 'token=[redacted]')) for one in commands]
        folder = self.settings(*commands)
        original = [one['value'] for one in panel_look.look(str(self.root))['programs']]
        self.assertEqual(original[:2], commands[:2])
        code, result = probe('inspect', body={'search': str(self.root)})
        self.assertEqual(code, 200)
        found = [one['value'] for one in result['found'][0]['programs']]
        code, shown, error = run([BINARY, '--look', self.root], self.home)
        self.assertEqual((code, error), (0, b''))
        prefix = 'programs: credential.helper = '
        terminal = [line[len(prefix):] for line in shown.decode().splitlines() if line.startswith(prefix)]
        for name, actual in [('folder', folder), ('search', found), ('terminal', terminal)]:
            with self.subTest(name):
                self.assertEqual(actual, expected)
        self.assertFalse((self.home / 'ran').exists())

    def test_port_in_quotes_is_still_visible(self):
        value = "!echo 'https://host:8181'"
        self.assertEqual(self.settings(value), [value])

    def test_password_with_an_at_sign_and_two_addresses(self):
        value = '!fetch https://me:p@ss@one/a https://you:p@two/b'
        self.assertEqual(self.settings(value), ['!fetch https://[redacted]@one/a https://[redacted]@two/b'])

    def test_large_notes_leave_room_for_other_rows(self):
        top = self.home / 'tree'
        first = project(top / 'a')
        big = project(top / 'b')
        write(big / 'PROJECT.md', '# Read me\ntext')
        for n in range(20):
            write(big / f'steering/{n}.md', '<!-- smff:write ' + '界' * 320000 + ' -->')
        status, said = probe('inspect', body={'search': str(top)})
        self.assertEqual(status, 200)
        self.assertEqual([row['folder'] for row in said['found']], [str(first), str(big)])
        places = said['found'][1]['left']['places']
        self.assertEqual([one[-1] == '界' * 500 + ' [...]' for one in places], [True] * 20)
        self.assertIsNone(said['end'])


class Relations(Folders):
    def linked_source(self):
        path = self.root / '.agents'
        path.rename(self.home / 'elsewhere')
        path.symlink_to(self.home / 'elsewhere')

    def compare(self, name, key='folder'):
        expected = getattr(panel_look, 'look' if key == 'folder' else 'search')(str(name))
        self.assertEqual(probe('inspect', body={key: str(name)}), [200, expected])
        self.cli('--look' if key == 'folder' else '--find', str(name))
        return expected

    def test_source_and_parent(self):
        self.linked_source()
        review = project(self.home / 'review')
        write(review / '.harness/review-copy.json', json.dumps(str(self.root)))
        child = self.root / 'sub'
        child.mkdir()
        with self.subTest('parent'):
            self.assertEqual(self.compare(child)['is'], 'inside')
        with self.subTest('source'):
            self.assertEqual(self.compare(review, 'search')['copies'][0]['of'], str(self.root))
        self.assertIsNone(self.compare(self.root)['can'])

    def test_owner(self):
        self.linked_source()
        tree = project(self.home / 'tree')
        write(tree / '.git', f'gitdir: {self.root}/.git/worktrees/x\n')
        self.assertIsNone(self.compare(tree)['command'])

    def test_clone_with_linked_layout(self):
        for linked in ('refs', 'objects'):
            with self.subTest(linked):
                base = repository(project(self.home / ('base-' + linked)), 'https://host/project')
                clone = repository(project(self.home / ('clone-' + linked)), 'https://host/project.git')
                self.listed(base)
                layout = clone / '.git' / linked
                layout.rmdir()
                layout.symlink_to(base / '.git' / linked)
                self.assertEqual(self.compare(clone, 'search')['copies'][0]['of'], str(base))
                row = probe('inspect', body={'folder': str(clone)})[1]
                self.assertEqual(row['of'], str(base))
                self.assertIn('link that leaves', row['why'])

    def test_listed_with_linked_layout(self):
        self.listed(repository(self.root, 'https://host/project'))
        refs = self.root / '.git/refs'
        refs.rename(self.home / 'refs')
        refs.symlink_to(self.home / 'refs')
        clone = repository(project(self.home / 'clone'), 'https://host/project')
        self.assertEqual(self.compare(clone)['of'], str(self.root))

    def test_overlong_paths_are_closed(self):
        top = self.home / 'deep'
        top.mkdir()
        name = 'x' * 222
        def descend(fd, length):
            if length > os.pathconf('/', 'PC_PATH_MAX'):
                return self.compare(top, 'search')
            os.mkdir(name, dir_fd=fd)
            try:
                child = os.open(name, os.O_RDONLY | os.O_DIRECTORY, dir_fd=fd)
                try:
                    return descend(child, length + 1 + len(name))
                finally:
                    os.close(child)
            finally:
                os.rmdir(name, dir_fd=fd)
        parent = os.open(top, os.O_RDONLY | os.O_DIRECTORY)
        try:
            self.assertTrue(descend(parent, len(os.fsencode(top)))['closed'])
        finally:
            os.close(parent)


class Build(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=HERE / 'target')
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()

    def test_build_watches_the_trusted_programs(self):
        script = self.home / 'build'
        with process(['rustc', '--edition=2024', 'build.rs', '-o', script], cwd=HERE) as child:
            _, err = child.communicate(timeout=25)
            self.assertEqual(child.returncode, 0, err)
        tools = self.home / 'bin'
        targets = [write(self.home / 'cellar' / name, '') for name in ('python3', 'git')]
        tools.mkdir()
        for target in targets:
            target.chmod(0o755)
            (tools / target.name).symlink_to(target)
        env = dict(os.environ, PATH=str(tools), OUT_DIR=str(self.home))
        with process([script], cwd=HERE, env=env) as child:
            out, err = child.communicate(timeout=5)
            self.assertEqual(child.returncode, 0, err)
        lines = out.decode().splitlines()
        for directive in ['rerun-if-env-changed=PATH', *(f'rerun-if-changed={file}' for file in targets)]:
            with self.subTest(directive):
                self.assertIn('cargo:' + directive, lines)


class Lifecycle(Folders):
    def fifo(self):
        self.kept.parent.mkdir(parents=True)
        os.mkfifo(self.kept)

    def test_interrupt_is_quiet(self):
        # A shell starts what it leaves behind with this signal ignored, and children inherit that.
        self.addCleanup(signal.signal, signal.SIGINT, signal.signal(signal.SIGINT, signal.default_int_handler))
        self.fifo()
        for command in ([sys.executable, '-B', panel.__file__], [BINARY]):
            with self.subTest(command), process([*command, '--look', self.root]) as child:
                writer = hold_reader(self.kept)
                try:
                    if command[0] == sys.executable:
                        # Python can miss SIGINT between open and read. Observe
                        # its first read without consuming the byte ourselves.
                        with open(self.kept, 'rb', buffering=0) as monitor:
                            os.write(writer, b' ')
                            until = time.monotonic() + 3
                            while select.select([monitor], [], [], 0)[0]:
                                if time.monotonic() >= until:
                                    self.fail('Python did not read the list')
                                time.sleep(.01)
                    child.send_signal(signal.SIGINT)
                    out, err = child.communicate(timeout=3)
                    self.assertEqual((child.returncode, out, err), (130, b'', b''))
                    with self.assertRaises(BrokenPipeError):
                        os.write(writer, b'x')
                finally:
                    os.close(writer)

    def test_list_fifo_never_waits_for_a_writer(self):
        self.fifo()
        with process([HERE / 'target/debug/examples/probe'], stdin=subprocess.PIPE) as child:
            body = json.dumps(dict(ask='get', root=str(self.root), home=None, address='/modules'))
            out, err = child.communicate(body.encode(), timeout=3)
            self.assertEqual((child.returncode, err), (0, b''))
            self.assertEqual(json.loads(out)[0], 400)


if __name__ == '__main__':
    unittest.main()
