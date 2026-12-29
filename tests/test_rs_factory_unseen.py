"""FEAT-024 R4. verify never passes where a file that it needs cannot be looked at. Each file of a small world, with each fault."""
import sys
import unittest
from unittest.mock import patch

import factory_support as fs
from factory_support import RECORD, driver, quiet
from twins import observe, projects
from twins.seed import put, repository
import unseen

WRITES = {'@/verify/tree/': 'the tree', '.git/worktrees/': 'Git keeps its worktrees there', '@/verify/logs/': 'the output of the check',
          '@/verify/tree.lock': 'its turn', '@/verify/state.lock': 'the turn of the records', '@/verify/verified.json': 'only a failure',
          '.git/smff/activity.jsonl': 'its events', '@/verify/tree.note': 'whose the tree is'}
# Git waits for ever for who writes in a pipe, in both languages. That is no pass: once it waits, all of it is stopped.
PIPES = """
import os, signal, subprocess, sys, time
from pathlib import Path
pipes = [str(path) for path in Path('.git').rglob('*') if path.is_fifo()] if os.access('.git', os.X_OK) else []
child = subprocess.Popen(sys.argv[1:], start_new_session=bool(pipes))
while child.poll() is None:
    for pipe in pipes:
        try:
            os.close(os.open(pipe, os.O_WRONLY | os.O_NONBLOCK))
        except OSError:
            continue
        os.killpg(child.pid, signal.SIGKILL)
        child.wait()
        while True:
            try:
                os.killpg(child.pid, 0)
            except (ProcessLookupError, PermissionError):
                sys.exit(2)
            time.sleep(0.01)
    time.sleep(0.01) if pipes else child.wait()
sys.exit(child.returncode)
"""


def world(how, code):
    """As few files as it needs: Git has one pack, and nothing else is there that a commit has."""
    def prepare(place, kind, command=None, real=projects.prepare):
        real(place, 'empty')
        project = place / 'project'
        put(project / 'a.txt', b'a\n')
        repository(place, project, ['a.txt'])
        names = fs.start(project, check=f'#!/bin/sh\nexit {code}\n'.encode())
        fs.store(place, fs.A)
        if how == 'commit':
            fs.commit(place, *names)
            for name in names:
                if name not in (fs.SOURCE, RECORD, fs.VERSIONS):
                    (project / name).unlink()
        else:
            fs.ignore(place)
        (project / 'a.txt').unlink()
        (project / '.agents/lib/activity.py').unlink(missing_ok=True)
        (project / fs.CATALOGUE).unlink(missing_ok=True)
        quiet(place, 'repack', '-adq')
        quiet(place, 'pack-refs', '--all')
        for file in (project / '.git/objects/pack').iterdir():
            file.chmod(0o644)  # so that a pipe in its place can be written
            if file.suffix == '.rev':
                file.unlink()  # only to go faster
        for name in ('COMMIT_EDITMSG', 'logs/HEAD', 'logs/refs/heads/main', 'info/refs', 'objects/info/commit-graph', 'objects/info/packs'):
            (project / '.git' / name).unlink(missing_ok=True)
    return prepare


class Unseen(unittest.TestCase):
    def challenge(self, how, decides, excused):
        worlds = {'merged': world(how, 0), 'squashed': world(how, 7)}
        cases = [dict(project='squashed', decides=decides, expected_exit=dict(code=7, reason='the check fails'), writes=WRITES),
                 dict(project='merged', writes=WRITES, may_unsee=excused)]
        with patch.object(projects, 'prepare', lambda place, kind, command=None: worlds.get(kind, projects_prepare)(place, kind)):
            print(how, unseen.check([sys.executable, '-B', '-c', PIPES, driver(), 'run'], cases, timeout=20), 'faults')

    def test_r4_the_commit_judges(self):
        self.challenge('commit', RECORD, {})

    def test_r4_the_installation_judges(self):
        self.challenge('installation', 'check.sh', {})


projects_prepare = projects.prepare

if __name__ == '__main__':
    unittest.main()
