"""The command `create` in a home of its own, for its tests. No real agent program, list of projects nor project of the person is touched."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from install_support import FEATURE, fill_markers
from m1_support import ROOT, RepositoryTest

LIB = ROOT / '.agents/lib'
sys.path.insert(0, str(LIB))

import pending  # noqa: E402

BY = 'Ana Pi'
CACHE = '.harness/check-cache.json'
WORDS = 'A page where the neighbours lend each other tools.\n'


class CreateTest(RepositoryTest):
    made = None  # a project that was just made, for the tests that change one: each works in a copy

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.keeper = CreateTest('run')
        cls.keeper.setUp()

    @classmethod
    def tearDownClass(cls):
        CreateTest.made = None
        cls.keeper.doCleanups()
        super().tearDownClass()

    def setUp(self):
        super().setUp()
        self.root = self.root.resolve()
        self.code, self.settings = self.root / 'code', self.root / 'settings'
        self.code.mkdir()
        self.env = {name: value for name, value in self.env.items() if not name.startswith(('HARNESS_', 'XDG_'))}
        self.env.update(XDG_CONFIG_HOME=str(self.settings), XDG_CACHE_HOME=str(self.root / 'cache'), PYTHONDONTWRITEBYTECODE='1')

    def words(self, *args, before=''):
        """The command, whose modules `before` changed."""
        if not before:
            return [sys.executable, str(LIB / 'create.py'), *args]
        return [sys.executable, '-c', 'import os, signal, sys\nsys.path.insert(0, {!r})\nimport create, create_files\ncut = lambda *_, **__: os.kill(os.getpid(), signal.SIGKILL)\n'
                '{}\nsys.exit(create.main(sys.argv[1:]))'.format(str(LIB), before), *args]

    def create(self, *args, text='', code=0, before='', env=None, cwd=None):
        """The last object that it says; or its errors, when it says none."""
        done = subprocess.run(self.words(*args, before=before), input=text.encode() if isinstance(text, str) else text, env=env or self.env,
                              cwd=str(cwd or self.root), stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
        self.assertEqual(done.returncode, code, (done.stdout[-3000:], done.stderr[-3000:]))
        self.said = done.stdout.decode()
        lines = [json.loads(line) for line in self.said.splitlines() if line.startswith('{')]
        return lines[-1] if lines else done.stderr.decode('utf-8', 'replace')

    def look(self, folder):
        return self.create('--look={}'.format(folder))

    def make(self, name='tools', words=WORDS):
        folder = self.code / name
        self.create('--folder={}'.format(folder), text=words)
        return folder

    def project(self, name='tools'):
        """A new project, as `make` leaves it, in much less time."""
        if CreateTest.made is None:
            CreateTest.made = self.keeper.make()
        shutil.copytree(str(CreateTest.made), str(self.code / name), symlinks=True)
        return self.code / name

    # What each order writes, as an agent that obeys would.
    def brief(self, project, text='Written for a test.'):
        page = project / 'PROJECT.md'
        *lines, sign = page.read_text().rstrip('\n').split('\n')
        page.write_text('\n'.join([text if pending.MARKER.match(line) else line for line in lines] + [sign, '']))
        return project

    def agree(self, project, code=0, digest=None, by=BY):
        return self.create('--agree={}'.format(project), '--digest={}'.format(digest or self.step(project)['digest']), '--by={}'.format(by), code=code)

    def rest(self, project, **fields):
        kept = (project / 'steering/implementer-patterns.md').read_text()
        fill_markers(project)
        (project / 'steering/implementer-patterns.md').write_text(kept)
        self.features(project, [dict(FEATURE, **fields)])
        return project

    def features(self, project, features, **more):
        path = project / 'feature_list.json'
        path.write_text(json.dumps(dict(json.loads(path.read_text()), project='tools', features=features, **more)))

    def ready(self, name='tools'):
        """One that waits only for its setting up."""
        project = self.brief(self.project(name))
        self.agree(project)
        return self.rest(project)

    def step(self, project):
        return self.create('--step={}'.format(project))

    def mend(self, project, code=0, **more):
        return self.create('--mend={}'.format(project), code=code, **more)

    def named(self, project):
        return sorted((one['what'], one['path']) for one in self.step(project)['strange'])

    def record(self, project):
        return json.loads((project / '.git/smff/create.json').read_text())

    def listed(self):
        path = self.settings / 'smff/panel.json'
        return json.loads(path.read_text())['projects'] if path.exists() else []

    def tree(self, folder):
        """{path: (its bytes or where it leads, whether it can be run)} of all that a folder holds."""
        found = {}
        for path in sorted(folder.rglob('*')):
            name = path.relative_to(folder).as_posix()
            if path.is_symlink():
                found[name] = 'link ' + os.readlink(path)
            elif path.is_file():
                found[name] = path.read_bytes(), bool(path.stat().st_mode & 0o111)
            elif path.is_dir():
                found[name] = 'folder'
        return found

    def program(self, name, body):
        """A shell script that PATH finds first; in it, `{real}` is the program with that name of the system."""
        folder = self.root / 'bin'
        folder.mkdir(exist_ok=True)
        (folder / name).write_text('#!/bin/sh\n' + body.replace('{real}', shutil.which(name)) + '\n')
        (folder / name).chmod(0o755)
        self.env['PATH'] = '{}:{}'.format(folder, os.environ['PATH'])


class FinishTest(CreateTest):
    def finish(self, project, code=0, clis='claude-code,codex', **more):
        return self.create('--finish={}'.format(project), '--clis={}'.format(clis), code=code, **more)

    def files(self, project):
        """What it has, but for the Git folder and what a check keeps for itself."""
        return {name: said for name, said in self.tree(project).items() if not name.startswith('.git/') and name != CACHE and said != 'folder'}

    def finished(self):
        """What a creation that nothing cut has in the end."""
        project = self.ready('whole')
        self.finish(project)
        return self.files(project)

    def after_the_look(self, code):
        """`code` runs when the project was looked at and the copy is made, before the first command."""
        return 'real, begun = create.run, []\ndef run(*a, **b):\n if not begun:\n  begun.append(1)\n  {}\n return real(*a, **b)\ncreate.run = run'.format(code.replace('\n', '\n  '))


def write(folder, name, text, mode=None):
    path = Path(folder) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    if mode is not None:
        path.chmod(mode)
    return path
