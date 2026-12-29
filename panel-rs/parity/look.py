"""The same folders, through the page's read-only operation and both commands."""
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

from reads import Fixture, HERE, PROGRAMS, panel, probe
import panel_add
import panel_list
import panel_look

BINARY = HERE / 'target/debug/smff-panel'


def write(file, text):
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text)
    return file


def project(root, **data):
    write(root / '.agents/agentic.json', json.dumps(dict(subagents=['one']) | data))
    write(root / '.harness/installed.json', '{}')
    return root


def repository(root, origin):
    write(root / '.git/config', '[remote "origin"]\nurl = ' + str(origin) + '\n')
    write(root / '.git/HEAD', 'ref: refs/heads/main\n')
    for name in ['objects', 'refs']:
        (root / '.git' / name).mkdir(exist_ok=True)
    return root


def run(args, cwd):
    child = subprocess.Popen(args, cwd=cwd, start_new_session=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        out, err = child.communicate(timeout=32)
        return child.returncode, out, err
    finally:
        try:
            os.killpg(child.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        child.wait(timeout=2)


class Folders(Fixture):
    def setUp(self):
        super().setUp()
        project(self.root)
        self.kept = Path(panel_list.path())
        self.page = panel_add.Looks(None, None)
        self.addCleanup(self.page.stop)

    def cli(self, *args):
        rust = run([BINARY, *args], self.home)
        python = run([sys.executable, '-B', panel.__file__, *args], self.home)
        self.assertEqual(rust, python, args)
        return rust

    def listed(self, *roots):
        write(self.kept, json.dumps(dict(version=1, projects=list(map(str, roots)))))

    def planted(self, folder):
        programs = folder / 'my bin'
        links = self.home / 'links'
        links.mkdir()
        for name in ['python3', 'git', 'ps']:
            tool = write(programs / name, '#!/bin/sh\ntouch "$HOME/ran"\nexit 1\n')
            tool.chmod(0o755)
            (links / name).symlink_to(tool)
        return patch.dict(os.environ, PATH=os.pathsep.join([str(programs), str(links), '.', os.environ['PATH']]),
                          PYTHONPATH=str(folder), GIT_TRACE=str(self.home / 'trace'))


class LookTests(Folders):
    def compare(self, name):
        before = self.kept.read_bytes() if self.kept.is_file() else None
        name = str(name)
        expected = panel_look.look(name)
        self.assertEqual(probe('inspect', body={'folder': name}), [200, expected], name)
        self.assertEqual(self.kept.read_bytes() if self.kept.is_file() else None, before)
        return expected

    def test_request(self):
        for body in [{}, {'folder': 1}, {'folder': False}, {'folder': []}, {'place': 'x'},
                     {'folder': 'x', 'extra': None}, {'folder': 'x', 'search': '/'}]:
            self.assertEqual(probe('inspect', body=body), list(self.page.answer(body)))
        for text in ['', '""', '   ', './local', 'C:\\x', r'\\share', '/a\0b', '/a\ud800']:
            self.compare(text)

    def test_paths_and_terminal(self):
        (self.home / 'alias').symlink_to(self.root)
        (self.home / 'space ').mkdir()
        for name in ['  "~/alias" ', '~/shop/..', '/', 'space', self.home / 'space ', '~/missing', self.root / '.git/HEAD']:
            self.compare(name)
        for args in [('--look', 'shop'), ('--look=shop', '--json'), ('--json', '--look', '~/shop'),
                     ('--look', 'D:'), ('--look', 'missing'), ('--look', '~/alias')]:
            self.cli(*args)
        for args in [('--json',), ('--json', '--add', 'shop'), ('--look', 'x', '--port', '1')]:
            self.assertEqual(run([BINARY, *args], self.home)[0], 2)
        self.assertFalse(self.kept.exists())

    def test_classification(self):
        inner = self.root / 'api'
        inner.mkdir()
        self.compare(inner)
        project(inner)
        (inner / '.harness/installed.json').unlink()
        self.compare(inner)
        (inner / '.agents/skeletons').mkdir()
        self.compare(inner)
        self.compare(project(inner, _template_subagents_examples=['x']))
        project(inner)
        write(inner / 'PROJECT.md', '# Sample\n<!-- smff:write Say\u202e what -->\n' + '## Empty\n' * 30)
        self.assertEqual(self.compare(inner)['left']['count'], 31)
        write(inner / '.git', 'gitdir: ../.git/worktrees/side\n')
        self.compare(inner)
        self.listed(inner)
        self.compare(inner)
        self.compare(self.root)

    def test_git_is_only_data(self):
        config = ''.join(f'[{section}]\n{name} = !touch "$HOME/ran"\n' for section, name in PROGRAMS)
        config += '[remote "https://one:secret@host"]\nuploadpack = https://user:secret@host\n'
        config += '[include]\npath = ' + str(write(self.home / 'other', '[core]\npager = trap\n')) + '\n'
        write(self.root / '.git/config', config)
        write(self.root / '.git/config.worktree', '[core]\neditor = other\n')
        write(self.root / '.git/hooks/pre\u202epush', '#!/bin/sh\ntouch "$HOME/ran"').chmod(0o755)
        write(self.root / '.gitattributes', '* filter=a.b diff=a merge=a\n')
        write(self.root / 'panel_look.py', 'raise SystemExit(4)')
        expected = panel_look.look(str(self.root))
        self.assertEqual(probe('inspect', body={'folder': str(self.root)}), [200, expected])
        self.assertNotIn('secret', json.dumps(expected))
        self.assertNotIn('trap', json.dumps(expected))
        with self.planted(self.root):
            self.assertEqual(probe('inspect', body={'folder': '~/shop'}), [200, expected])
            self.assertEqual(json.loads(run([BINARY, '--look', 'shop', '--json'], self.home)[1])['why'], 'relative')
        self.assertFalse((self.home / 'ran').exists())
        self.assertFalse((self.home / 'trace').exists())
        code, out, err = run([sys.executable, '-B', panel.__file__, '--look', 'shop'], self.home)
        self.assertEqual(run([BINARY, '--look', 'shop'], self.home),
                         (code, out, err))
        write(self.root / '.git/config', '[broken')
        self.compare(self.root)

    def test_copies_and_traps(self):
        self.listed(repository(project(self.home / 'base'), 'https://one:secret@host/p.git'))
        repository(self.root, 'https://host/p')
        self.compare(self.root)
        outside = write(self.home / 'outside', '<!-- smff:write SECRET -->\n')
        for name in ['PROJECT.md', '.git/config', '.agents/agentic.json']:
            path = self.root / name
            old = path.read_bytes() if path.exists() else None
            path.unlink(missing_ok=True)
            path.symlink_to(outside)
            self.assertNotIn('SECRET', json.dumps(self.compare(self.root)))
            path.unlink()
            os.mkfifo(path)
            self.compare(self.root)
            path.unlink()
            if old is not None:
                path.write_bytes(old)

    def test_no_password_in_quoted_credentials_or_installation_notes(self):
        write(self.root / '.git/config', "[core]\npager = https://a:se'cret@example.org/\n")
        write(self.root / 'PROJECT.md', '<!-- smff:write use https://user:othersecret@host.example/ -->')
        answer = probe('inspect', body={'folder': str(self.root)})[1]
        self.assertNotIn("se'cret", str(answer))
        self.assertNotIn("othersecret", str(answer))
        self.assertEqual(answer['programs'][0]['value'], "https://[redacted]'cret@example.org/")

    def test_escape_through_directory(self):
        elsewhere = project(self.home / 'elsewhere')
        (self.root / '.harness').rename(self.root / 'saved')
        (self.root / '.harness').symlink_to(elsewhere / '.harness')
        result = probe('inspect', body={'folder': str(self.root)})[1]
        self.assertIn('link that leaves', result['why'])
        self.assertIsNone(result['can'])

    def test_git_directory_links_are_reported(self):
        for name in ['objects', 'refs', 'HEAD', 'hooks']:
            path = self.root / '.git' / name
            other = self.home / name
            if name == 'hooks':
                path.mkdir(exist_ok=True)
            path.rename(other)
            path.symlink_to(other)
            answer = probe('inspect', body={'folder': str(self.root)})[1]
            self.assertIn('link that leaves', answer['why'] or '', name)
            path.unlink()
            other.rename(path)

    def test_dead_disk_and_invalid_input(self):
        self.kept.parent.mkdir(parents=True)
        os.mkfifo(self.kept)
        self.compare('relative')
        start = time.monotonic()
        result = probe('inspect', body={'folder': str(self.root)})
        self.assertLess(time.monotonic() - start, 8)
        self.assertEqual(result, [200, self.page._said('folder', str(self.root), [], 'slow')])


if __name__ == '__main__':
    unittest.main()
