"""Small projects for the tests of the panel, and a picture of a whole folder to see that nothing changes in it."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from unittest import mock

from m1_support import ROOT, RepositoryTest

LIB = ROOT / '.agents/lib'
sys.path.insert(0, str(LIB))

import events  # noqa: E402
import panel_git  # noqa: E402
import panel_read  # noqa: E402

TASKS = ('# Tasks\n\n## Phase 1 — Build\n\n- [{}] **T1** — Store it _(R1)_\n- [{}] **T2** — Read it _(R2)_\n\n'
         '## Closure\n\n- [{}] **T3** — Hand it over\n')
REQUIREMENTS = '# Requirements\n\n### R1 — Store\n- It SHALL store.\n\n### R2 — Read\n- It SHALL read.\n'
NOON = 1766318400  # 2025-12-21T12:00:00Z


def feature(number, name, status='pending', **more):
    return dict({'id': 'F-{}'.format(number), 'name': name, 'title': name.title(), 'status': status}, **more)


def raw(**parts):
    """What `read` gives of a project with nothing in it but `parts`: the model takes only this."""
    found = {'root': '/p', 'name': 'p', 'at': NOON, 'git': True, 'main': 'main', 'worktrees': [], 'features': [], 'specs': [],
             'commits': [], 'branches': [], 'merges': [], 'cut': False, 'sides': {}, 'events': [], 'tests': [], 'skipped': {},
             'verifications': {'results': [], 'open': [], 'queued': [], 'merging': []}, 'problems': [], 'retry': False,
             'clis': [], 'log': None}
    found.update(parts)
    return found


def item(key, status='pending', **more):
    """A feature as `read` gives it."""
    return dict({'key': key, 'id': key, 'name': key.lower(), 'title': key.title(), 'status': status, 'type': None,
                 'sdd': True, 'approval': None, 'blocked_from': None, 'worktree': '/p', 'own': False, 'elsewhere': [],
                 'spec': None, 'spec_in': None, 'phases': None, 'requirements': None, 'tested': None}, **more)


def told(at, event, **fields):
    """A line of the log as `read` gives it: every field of its event, None when it is absent."""
    found = dict.fromkeys(events.KNOWN[event])
    found.update({'at': at, 'event': event, 'feature': None, 'agent': 'claude-code', 'worktree': None}, **fields)
    return found


def picture(folder):
    """{path: everything but the time of the last reading} of all that a folder holds, `.git` and itself included."""
    found = {}
    for path in [folder] + sorted(folder.rglob('*')):
        said = path.lstat()
        content = os.readlink(str(path)) if path.is_symlink() else path.read_bytes() if path.is_file() else None
        found[path.relative_to(folder).as_posix()] = (said.st_mode, said.st_ino, said.st_nlink, said.st_size,
                                                      said.st_mtime_ns, said.st_ctime_ns, content)
    return found


def just_read(folder):
    """macOS deletes each night, also in the middle of a suite, what nobody has read in three days in the temporary folder, and what comes
    from a commit has its date."""
    for path in folder.rglob('*'):
        if path.is_file() and not path.is_symlink() and path.stat().st_atime < time.time() - 86400:
            os.utime(str(path), (time.time(), path.stat().st_mtime))


class PanelTest(RepositoryTest):
    """A project at `self.project`, in a home of its own."""
    cache = None  # one that several tests share

    def setUp(self):
        super().setUp()
        self.root = self.root.resolve()
        self.project = self.root / 'project'
        self.clock = NOON
        home = mock.patch.dict(os.environ, {'XDG_CACHE_HOME': self.cache or str(self.root / 'cache'), 'XDG_CONFIG_HOME': str(self.root / 'settings'),
                                           'GIT_CONFIG_GLOBAL': '/dev/null'})
        home.start()
        self.addCleanup(home.stop)
        self.manifest(self.project)

    def manifest(self, folder, **more):
        self.write('.agents/agentic.json', json.dumps(dict(version=1, **more)), folder)

    def write(self, name, text, folder=None):
        path = (folder or self.project) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text) if isinstance(text, bytes) else path.write_text(text, encoding='utf-8')
        return path

    def features(self, *features, folder=None):
        self.write('feature_list.json', json.dumps({'features': features}, indent=2), folder)

    def spec(self, name, done='   ', folder=None):
        self.write('specs/{}/tasks.md'.format(name), TASKS.format(*done), folder)
        self.write('specs/{}/requirements.md'.format(name), REQUIREMENTS, folder)

    def git(self, *args, folder=None):
        """A git command; each one happens a minute after the one before."""
        self.clock += 60
        when = '{} +0000'.format(self.clock)
        env = {key: value for key, value in self.env.items() if not key.startswith('GIT_')}
        env.update(GIT_AUTHOR_DATE=when, GIT_COMMITTER_DATE=when, GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_NOSYSTEM='1',
                   **{'GIT_{}_{}'.format(who, what): 't@example.invalid' for who in ('AUTHOR', 'COMMITTER')
                      for what in ('NAME', 'EMAIL')})
        result = subprocess.run(['git', '-c', 'maintenance.auto=false', '-c', 'gc.auto=0'] + [str(arg) for arg in args], cwd=str(folder or self.project), env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.decode('utf-8', 'surrogateescape').strip()

    def commit(self, message, folder=None):
        self.git('add', '-A', folder=folder)
        self.git('commit', '-q', '--allow-empty', '-m', message, folder=folder)
        return self.git('rev-parse', 'HEAD', folder=folder)

    def start(self):
        self.git('init', '-q', '-b', 'main')
        return self.commit('start')

    def worktree(self, name, branch):
        path = self.root / name
        self.git('worktree', 'add', '-q', '-b', branch, path)
        return path

    def read(self, folder=None):
        """What the panel reads, which is always something that can be sent to the page."""
        raw = panel_read.read(folder or self.project)
        json.dumps(raw, allow_nan=False).encode('ascii')
        return raw

    def one(self, raw, key):
        found = [item for item in raw['features'] if item['key'] == key]
        self.assertEqual(len(found), 1, (key, [item['key'] for item in raw['features']]))
        return found[0]

    def codes(self, raw):
        return [problem['code'] for problem in raw['problems']]


def where(path, at):
    """(stage, source) of a feature at a moment, from its `moments`, as place.js has it; (None, None) before the first record and
    after a stage whose end is not recorded."""
    found = None, None
    for number, one in enumerate(path):
        if one['from'] is not None and one['from'] <= at:
            open_ = one['to'] is None and number + 1 < len(path) and at > one['from']
            found = (None, None) if open_ else (one['stage'], one['source'])
    return found
