"""A checkout of SMFF with two commits, small projects installed from the first one, and a panel opened from that checkout: for the
tests of updating from the panel (.agents/lib/panel_update.py)."""
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import time
from unittest import addModuleCleanup
from urllib.parse import urlencode

from install_support import complete
from panel_act import ActTest  # noqa: E402
from panel_support import just_read
import real_program
from test_panel_framework import FrameworkTest

CHANGED, NEW, GONE = 'docs/sdd.md', '.agents/reviews/brand.md', '.agents/reviews/visual.md'
FIRST = '.agents/lib/bootstrap-common.sh'  # what each command of a project reads before it does anything
TEMPLATE, SETTINGS = '.agents/adapters/claude-code/claude-settings.json.tmpl', '.claude/settings.json'


class UpdateTest(ActTest, FrameworkTest):
    """`self.first_release` is of the commit before; `self.release`, of the main line."""
    rows, built = {}, False

    @classmethod
    def setUpClass(cls):
        """Built once for all the classes of a process: each test leaves the checkout as it was."""
        if UpdateTest.built:
            return
        super().setUpClass()
        cls.cache = os.environ['XDG_CACHE_HOME']  # one export for all the tests
        cls.first_release = cls.case.root / 'first'
        shutil.copytree(str(cls.release), str(cls.first_release))
        cls.rendered = cls.case.root / 'rendered'
        shutil.copytree(str(cls.first_release), str(cls.rendered))
        complete(cls.rendered)
        subprocess.run(['bash', '.agents/bootstrap.sh', 'init', '--apply', '--clis', 'claude-code'], cwd=str(cls.rendered), check=True,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'))
        (cls.checkout / GONE).unlink()
        (cls.checkout / NEW).write_text('brand new\n')
        with open(str(cls.checkout / CHANGED), 'a') as file:
            file.write('\nnew in SMFF\n')
        text = (cls.checkout / TEMPLATE).read_text()
        (cls.checkout / TEMPLATE).write_text(text.replace('"Read(./AGENTS.md)"', '"Read(./NEW.md)",\n      "Read(./AGENTS.md)"', 1))
        cls.second = cls.case.commit('second')
        cls.release = cls.origin.release()[1]
        addModuleCleanup(cls.case.doCleanups)
        UpdateTest.built = True
        for name in ('case', 'checkout', 'first', 'origin', 'release', 'cache', 'first_release', 'rendered', 'second'):
            setattr(UpdateTest, name, getattr(cls, name))

    @classmethod
    def tearDownClass(cls):
        """Not yet: other classes use it."""

    def setUp(self):
        self.addCleanup(self.case.git, 'reset', '-q', '--hard', self.second)
        just_read(self.case.root)  # for each test: one before may have had the release made again
        super().setUp()
        for one in (self.first_release, self.release):  # in the home of this test, the hooks of both can write the log
            real_program.stand_in(Path.home() / '.local/share/smff/programs', real_program.asked(Path(one)))
        # As `serve` leaves it. A shell leaves it ignored for what it puts behind, and then a command would ignore it too.
        self.addCleanup(signal.signal, signal.SIGINT, signal.signal(signal.SIGINT, signal.default_int_handler))

    def started(self):
        return self.checkout

    def small(self, name, rendered=True, git=True):
        """A project of the first release, in the list."""
        project = self.root / name
        shutil.copytree(str(self.rendered if rendered else self.first_release), str(project), symlinks=True)
        if git:
            self.git('init', '-q', '-b', 'main', folder=project)
            self.commit('installed', folder=project)
        self.added = getattr(self, 'added', []) + [project]
        self.listed(*self.added)
        return project

    def get(self, path, code=200, **query):
        status, _, body = self.ask('{}?{}'.format(path, urlencode({name: str(value) for name, value in query.items()})))
        self.assertEqual(status, code, body)
        return json.loads(body) if body else None

    def plan(self, project):
        """The plan of a project, asked for with a confirmation where its own program has to say it."""
        said = self.get('/plan', project=project)
        if said['why'] is None and said['plan'] is None:
            self.assertEqual(self.do('plan', project, release=said['release'])['state'], 'pass')
            said = self.get('/plan', project=project)
        self.assertEqual((said['why'], said['plan'] is None), (None, False), said)
        return said

    def ready(self, project, plan=None):
        """The confirmation of the update of a project, as its plan was shown."""
        plan = plan or self.plan(project)
        return self.confirm('update', project=str(project), release=plan['release'], plan=plan['plan'])

    def updated(self, project):
        """What the command said of an update that was done."""
        code = self.ready(project)['code']
        self.accept(code)
        said = self.end(code)
        self.assertEqual(said['state'], 'pass', said)
        return self.told(code)['result']

    def take(self, project, name):
        """SMFF's file, once the difference was seen."""
        there = self.get('/update', project=project)
        return self.do('take', project, release=there['release'], file=name, current=self.get('/difference', project=project, file=name)['current'])

    def do(self, action, project, **given):
        if action == 'undo':
            given.setdefault('through', given['update'])
        return self.act(action, project=str(project), **given)

    def end(self, code, server=None):
        limit = time.time() + 60
        while self.told(code, server)['state'] in ('waiting', 'running') and time.time() < limit:
            time.sleep(0.02)
        return super().end(code, server)

    def no(self, why, action, project, **given):
        """It is refused before there is a code."""
        self.assertEqual(self.post(dict(given, action=action, project=str(project))), (409, {'why': why}))

    @staticmethod
    def paths(items):
        return [item['path'] for item in items]

    @staticmethod
    def everything(project):
        """{path: (mode, content or target)}, but the backups and the lock file of the renders."""
        return {path.relative_to(project).as_posix(): (
            path.lstat().st_mode, os.readlink(str(path)) if path.is_symlink() else path.is_file() and path.read_bytes())
            for path in Path(project).rglob('*') if '.harness/backups' not in path.as_posix() and '/.git/' not in path.as_posix()}

    def same(self, project, before):
        now = self.everything(project)
        self.assertEqual({name for name in {*before, *now} if before.get(name) != now.get(name)}, set())

    @staticmethod
    def instead(project, when, does):
        """Its own bootstrap.sh does something else when it is asked for `when`. An update leaves the file as it is, which bootstrap.sh reads
        first: a bootstrap.sh that was changed stops the update."""
        path = project / FIRST
        path.write_text('#!/bin/bash\nif [ "$*" = "{}" ]; then {}; fi\n{}'.format(when, does, path.read_text()))

    def hang(self, project, when):
        """That never ends. Its number is in `pid`."""
        self.instead(project, when, 'echo $$ > {0}/pid; touch {0}/began; while :; do sleep 0.05; done'.format(self.ran))
        self.addCleanup(self.stop_hung)

    def running(self):
        """Whether the program of `hang` still runs."""
        try:
            os.kill(int((self.ran / 'pid').read_text()), 0)
        except ProcessLookupError:
            return False
        return True

    def stop_hung(self):
        if (self.ran / 'pid').exists() and self.running():
            os.kill(int((self.ran / 'pid').read_text()), signal.SIGKILL)
