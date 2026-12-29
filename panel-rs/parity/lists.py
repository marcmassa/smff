"""List commands and project reads with invented settings, without a socket."""
import fcntl
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from reads import Fixture, HERE, ROOT, probe
import panel_list
import panel_projects
import panel_read


class Lists(Fixture):
    def setUp(self):
        super().setUp()
        self.api = self.home / 'api'
        for root in (self.root, self.api):
            (root / '.agents').mkdir(parents=True)
            (root / '.agents/agentic.json').write_text('{}')
        self.git('init', '-q', '-b', 'main', str(self.api))
        self.kept = Path(panel_list.path())
        self.kept.parent.mkdir(parents=True)
        self.alias = self.home / 'alias'
        self.alias.symlink_to(self.api)

    def write(self, *folders):
        self.kept.write_text(json.dumps(dict(version=1, projects=list(folders), name='Ana')))

    def compare(self, *args, code=0):
        before = self.kept.read_bytes()

        def run(*command):
            out = subprocess.run([*command, '--root', self.root, *args], capture_output=True, timeout=15, cwd=self.home)
            return out.returncode, out.stdout, out.stderr, self.kept.read_bytes()

        expected = run(sys.executable, '-B', ROOT / '.agents/lib/panel.py')
        self.assertEqual(expected[0], code, expected)
        self.kept.write_bytes(before)
        self.assertEqual(run(HERE / 'target/debug/smff-panel'), expected)

    def test_seed_alias_lock_and_signer(self):
        self.write()
        (self.home / 'json.py').write_text('raise RuntimeError("untrusted")')
        self.compare('--add', self.api, self.alias)
        self.assertEqual(json.loads(self.kept.read_bytes())['name'], 'Ana')
        self.kept.with_name('panel.lock').unlink()
        self.compare('--remove', self.alias)
        self.assertTrue(self.kept.with_name('panel.lock').exists())
        self.compare('--remove', self.root, self.api, code=1)

    def test_waits_for_lock_and_rereads_before_writing(self):
        self.write()
        with self.kept.with_name('panel.lock').open('w') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            command = [HERE / 'target/debug/smff-panel', '--root', self.root, '--add', self.api]
            with subprocess.Popen(command, cwd=self.home, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as child:
                try:
                    with self.assertRaises(subprocess.TimeoutExpired):
                        child.wait(0.5)
                    self.write('~/third')
                finally:
                    fcntl.flock(lock, fcntl.LOCK_UN)
                self.assertEqual(child.wait(10), 0)
        self.assertEqual(json.loads(self.kept.read_text())['projects'], ['~/third', '~/api'])

    def test_refuses_a_broken_list(self):
        self.kept.write_text('{broken')
        self.compare('--add', self.api, code=1)
        self.compare('--remove', self.api, code=1)
        self.assertEqual(self.kept.read_text(), '{broken')

    def order(self, late=False):
        self.write('~/shop', '~/api')
        order = self.root / '.git/smff/orders/o-7'
        order.mkdir(parents=True)
        (order / 'order.json').write_text(json.dumps(dict(result='running', pid=os.getpid(), since='2025-01-01T00:00:00Z')))
        ps = self.home / 'ps'
        before = 'if grep -q shop "$XDG_CONFIG_HOME/smff/panel.json"; then echo "Fri Jan 1 00:00:00 2021"; exit; fi\n' if late else ''
        ps.write_text('#!/bin/sh\n' + before + 'echo "Wed Jan 1 00:00:00 2025"\n')
        ps.chmod(0o700)
        with patch.dict(os.environ, PATH=str(self.home) + ':' + os.environ['PATH']):
            self.compare('--remove', self.api, self.root, code=3)

        self.assertEqual(json.loads(self.kept.read_text())['projects'], ['~/shop', '~/api'])

    def test_order_refuses_all(self):
        self.order()

    def test_late_order_rolls_back(self):
        self.order(late=True)

    def data(self):
        return json.loads(probe('answers', root=str(self.root), home=None, paths=['/data'])['/data'])

    def test_listed(self):
        for entries in (None, (), ('~/shop',), ('~/shop', '~/alias'), ()):
            if entries is not None:
                self.write(*entries)
            data = self.data()
            self.assertEqual(list(data), ['projects', 'listed', 'actions'])
            self.assertEqual(data['actions'], [])
            self.assertIs(data['listed'], bool(panel_list.listed()))
            self.assertEqual([p['root'] for p in data['projects']], panel_list.projects(self.root))

    def test_list_helpers_skip_the_worktrees_of_listed_projects(self):
        tree = self.home / 'side'
        self.git('-C', str(self.api), 'worktree', 'add', '-q', '--orphan', '-b', 'side', str(tree))
        self.write('~/shop', '~/alias')
        local = tree / '.venv/bin'
        local.mkdir(parents=True)
        program = local / 'python3'
        program.write_text('#!/bin/sh\necho "$4" >> "$HOME/ran"\nexec "$PYTHON" "$@"\n')
        program.chmod(0o755)
        with patch.dict(os.environ, PATH=str(local) + ':' + os.environ['PATH'], PYTHON=sys.executable):
            self.assertEqual([one['root'] for one in self.data()['projects']], [str(self.root), str(self.api)])
            subprocess.run([HERE / 'target/debug/smff-panel', '--root', self.root, '--remove', self.root],
                           capture_output=True, timeout=15, check=True)
        self.assertFalse((self.home / 'ran').exists())

    def test_checks(self):
        # Supply tips and history, without making a commit or running a verification.
        main, side = 'a' * 40, 'b' * 40
        git = self.home / 'git'
        git.write_text(r"""#!/bin/sh
case "$*" in
  *for-each-ref*) echo "$SIDE side"; echo "$MAIN main" ;;
  *"log -z"*) printf '%s\000\000123\000main\000%s\000\000124\000side\000' "$MAIN" "$SIDE" ;;
  *) exec "$REAL" "$@" ;;
esac
""")
        git.chmod(0o700)
        tool = self.root / '.agents/lib/verify.py'
        tool.parent.mkdir()
        tool.touch()
        self.assertIsNone(self.data()['projects'][0]['checks'])
        verified = Path(panel_read._place(str(self.root), self.root / '.git')) / 'verified.json'
        verified.parent.mkdir(parents=True)
        with patch.dict(os.environ, PATH=str(self.home) + ':' + os.environ['PATH'], REAL=shutil.which('git'), MAIN=main, SIDE=side):
            for tip, result, expected in ((side, 'pass', False), (main, 'fail', True), (main, 'pass', True), (main, None, None)):
                if result is None:
                    tool.unlink()
                verified.write_text(json.dumps({tip: {'result': result or 'pass'}}))
                raw = dict(panel_read.read(str(self.root)), told={})
                py = panel_projects.Projects._one(SimpleNamespace(marked={}, framework={}), str(self.root), raw)
                self.assertIs(py['checks'], expected)
                [found] = self.data()['projects']
                self.assertIs(found['checks'], py['checks'])
                self.assertEqual(list(found), list(py))

    def test_partial_resolution_and_reuse(self):
        self.write('~/alias', '~/other', '~/shop')
        wrapper = self.home / 'python3'
        wrapper.write_text("""#!/bin/sh
echo asked >> "$HOME/calls"
echo '[0, "RESOLVED", null]'
echo '[1, "RESOLVED", null]'
printf '[2, "/unfinished", null]'
(sleep 2.5; touch "$HOME/survived") &
exec sleep 5
""".replace("RESOLVED", str(self.api)))
        wrapper.chmod(0o700)
        began = time.monotonic()
        with patch.dict(os.environ, PATH=str(self.home) + ':' + os.environ['PATH']):
            result = probe('answers', root=str(self.root), home=None, paths=['/line', '/line'])
        self.assertEqual([p['root'] for p in json.loads(result['/line'])['projects']], [str(self.api), str(self.root)])
        self.assertLess(time.monotonic() - began, 5)
        self.assertEqual((self.home / 'calls').read_text(), 'asked\n')
        time.sleep(max(0, 3 - (time.monotonic() - began)))
        self.assertFalse((self.home / 'survived').exists(), 'the whole process group should be stopped')


if __name__ == '__main__':
    unittest.main()
