"""GETs against both panels, with a scratch home outside any repository."""
import fcntl
import json
import os
from pathlib import Path
import shutil
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from look import write
from reads import HERE, ROOT
import panel_look
import create_files
import panel_list
from review import process
import panel_create


class Reader(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.root = self.home / 'start'
        self.root.mkdir()
        self.tools = self.home / 'tools'
        for name in ['claude', 'codex', 'gemini', 'cursor', 'opencode', 'antigravity']:
            write(self.tools / name, '#!/bin/sh\ntouch "$HOME/agent"\nexit 1\n').chmod(0o755)
        env = patch.dict(os.environ, HOME=str(self.home), XDG_CONFIG_HOME=str(self.home / 'config'),
                         PATH=str(self.tools) + os.pathsep + os.environ['PATH'])
        env.start()
        self.addCleanup(env.stop)
        self.kept = Path(panel_list.path())
        self.roots = [str(self.root)]
        self.python = panel_create.Part(SimpleNamespace(listed=lambda *_: self.roots), None)
        self.addCleanup(self.python.stop)

    def tearDown(self):
        self.assertFalse((self.home / 'agent').exists())

    def ask(self, *questions, home=ROOT):
        args = [HERE / 'target/debug/examples/probe', '--requests', self.root, home]
        with process(args, stdin=-1) as child:
            out, err = child.communicate(''.join(json.dumps(q) + '\n' for q in questions).encode(), timeout=29)
            self.assertEqual(child.returncode, 0, err[:500])
            self.assertEqual(len(out.splitlines()), len(questions))
            return list(map(json.loads, out.splitlines()))

    def traps(self, folder):
        for name in ('python3', 'git', 'df', 'ps'):
            write(folder / name, '#!/bin/sh\ntouch "$HOME/ran"\nexit 1\n').chmod(0o755)
        return patch.dict(os.environ, PATH=str(folder) + ':' + os.environ['PATH'], PYTHONPATH=str(folder),
                          GIT_TRACE=str(self.home / 'trace'))


class Places(Reader):
    def compare(self, *names):
        asked = [str(name) for name in names]
        expected = [self.python.place(name) for name in asked]
        self.assertEqual(self.ask(*[('/place', name) for name in asked]), expected)
        return expected

    def test_optional_route_and_missing_query(self):
        self.assertIsNone(self.ask(('/place', str(self.root)), home=self.root)[0])
        self.assertEqual(self.ask(('/place',)), [self.python.place(None)])

    def test_names_and_locations(self):
        write(self.root / 'file', 'mine')
        write(self.root / 'new/.git/smff/create.json', '{}')
        (self.root / 'empty').mkdir()
        (self.root / 'alias').symlink_to(self.root / 'empty')
        (self.root / 'broken').symlink_to(self.root / 'absent')
        os.mkfifo(self.root / 'pipe')
        names = ['file', 'new', 'absent/next', 'empty', 'alias', 'alias/x', 'broken', 'pipe', 'a.', 'a ', '.abc',
                 'a*b', 'b\u202e', 'COM1', 'é' * 51, 'é' * 50]
        self.compare('', 'relative', 'C:\\abc', '~/abc', *[self.root / n for n in names])
        self.assertFalse((self.home / 'abc').exists())

    def test_ancestors_and_cloud(self):
        write(self.root / 'project/.agents/agentic.json', '{}')
        write(self.root / 'tree/.git', 'gitdir: x')
        write(self.root / 'bare/HEAD', 'ref: refs/heads/x')
        for d in ('bare/refs', 'bare/objects', 'Mobile Documents'):
            (self.root / d).mkdir()
        said = self.compare(*[self.root / name / 'x' for name in ['tree', 'project', 'bare', 'Mobile Documents']])
        self.assertEqual([x['why'] for x in said[:3]], ['inside'] * 3)

    def test_abandoned_only_and_no_project_program(self):
        left = self.root / '.smff-new-left'
        held = self.root / '.smff-new-held'
        left.mkdir()
        held.mkdir()
        (self.root / '.smff-new-link').symlink_to(left)
        os.mkfifo(self.root / '.smff-new-pipe')
        fd = os.open(held, os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(os.close, fd)
        fcntl.flock(fd, fcntl.LOCK_EX)
        target = str(self.root / 'future')
        [expected] = self.compare(target)
        self.assertEqual(expected['left'], [str(left)])
        with self.traps(self.root / 'bin'):
            self.assertEqual(self.ask(('/place', target)), [expected])
        self.assertFalse((self.home / 'ran').exists())
        self.assertFalse(Path(target).exists())

    def test_place_requires_the_source_checkout(self):
        installation = self.home / 'installed'
        catalogue = '.agents/schemas/modules.json'
        paths = json.loads((ROOT / catalogue).read_text())['modules']['create']['paths']
        for name in [catalogue, *paths]:
            (installation / name).parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(ROOT / name, installation / name)
        write(installation / '.harness/installed.json', '{}')
        (installation / '.agents/skeletons').mkdir()
        target = str(self.root / 'new')
        with patch.object(panel_look, 'HERE', installation):
            expected = create_files.asked(target)
        self.assertEqual(expected['why'], 'source')
        self.assertEqual(self.ask(('/place', target), home=installation), [expected])

    def test_an_outside_record_does_not_make_a_link_a_creation(self):
        outside = self.home / 'there'
        write(outside / '.git/smff/create.json', '{}')
        link = self.root / 'link'
        link.symlink_to(outside)
        self.assertEqual(self.ask(('/place', str(link)))[0]['why'], 'taken')

    def test_text_that_cannot_be_an_argument(self):
        for name in ['x\0x', '/\ud800']:
            self.assertEqual(self.ask(('/place', name))[0]['why'], 'text')


if __name__ == '__main__':
    unittest.main()
