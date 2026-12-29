"""Whole /update responses with trusted checkout, invented trees, and no render or action."""
import json
import os
import shlex
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from framework import picture
from newer import Checkout, HERE, ROOT, installed
from order_views import write
import inventory
import panel_framework
import panel_update


class Fleet(Checkout):
    def setUp(self):
        super().setUp()
        self.start()
        # The isolated no-index diff inherits no variables, even REAL.
        git = self.home / 'git'
        write(git, git.read_text().replace('"$REAL"', shlex.quote(os.environ['REAL'])))
        self.project_root = self.project('two words', doc=b'main', extra=b'added', rewritten=b'export')
        self.gone = self.home / "can't find"
        self.roots = list(map(str, (self.project_root, self.root, self.gone)))
        self.origin = panel_framework.origin(self.root)
        self.py = panel_update.Updates(SimpleNamespace(origin=lambda: self.origin, listed=lambda *_: self.roots))
        self.config = self.home / 'config/smff/panel.json'
        write(self.config, dict(version=1, projects=self.roots))

    def rust(self, root, checkout=None):
        request = json.dumps(['/update', str(root) if root is not None else None]) + '\n'
        command = [HERE / 'target/debug/examples/probe', '--requests', checkout or self.root, ROOT]
        result = subprocess.run(command, input=request, capture_output=True, timeout=20, text=True, check=True)
        return result.stdout.strip()

    def compare_update(self, root=None, why=None, checkout=None):
        root = root or self.project_root
        before = picture(root)
        expected = self.py.update(str(root))
        actual = self.rust(root, checkout)
        self.assertEqual(picture(root), before)
        self.assertEqual(expected['why'], why, expected)
        self.assertEqual(actual, json.dumps(expected))
        return expected

    def journal(self, name, order, state='complete', **extras):
        directory = self.project_root / '.harness/backups' / name
        record = dict(state=state, actions=[dict(path=name, before=None, after='a')], **extras)
        if order is not None:
            record['order'] = order
        write(directory / 'journal.json', record)
        ignored = write(directory / '.gitignore', '*')
        # Journal orders can be much larger than filesystem timestamps.
        when = 1000 + (order if order and abs(order) < 1000 else 0)
        os.utime(ignored, (when,)*2)
        return directory

    def connect(self, checkout=None):
        command = [HERE / 'target/debug/examples/probe', '--requests', checkout or self.root, ROOT]
        self.panel = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.addCleanup(self.disconnect, self.panel)

    def other_paths(self, program, check):
        """Run the probe with a program from another listed root, then its linked worktree."""
        side = self.home / 'side'
        self.git('worktree', 'add', '-q', '--orphan', '-b', 'side', str(side))
        trusted = self.home / 'git' if program == 'git' else sys.executable
        for folder in (self.root, side):
            with self.subTest(folder=folder):
                marker = self.home / (folder.name + '-ran')
                script = f'#!/bin/sh\necho "$*" >> {shlex.quote(str(marker))}\nexec {shlex.quote(str(trusted))} "$@"\n'
                local = folder / 'bin'
                write(local / program, script).chmod(0o755)
                with patch.dict(os.environ, PATH=str(local) + ':' + os.environ['PATH']):
                    self.connect()
                check()
                self.assertFalse(marker.exists(), marker.read_text() if marker.exists() else '')

    def disconnect(self, panel):
        panel.stdin.close()
        try:
            self.assertEqual(panel.wait(10), 0)
        finally:
            if panel.poll() is None:
                panel.kill()
                panel.wait()
            panel.stdout.close()

    def ask(self, *args):
        if not hasattr(self, 'panel'):
            self.connect()
        print(json.dumps(args), file=self.panel.stdin, flush=True)
        return self.panel.stdout.readline().rstrip()

    def control(self, **args):
        print(json.dumps(dict(root=self.project, **args)), file=self.panel.stdin, flush=True)
        return json.loads(self.panel.stdout.readline())


class Updates(Fleet):
    def test_undo_starts_at_the_newest_full_update(self):
        for i, name in enumerate(('old', 'accept-before', 'new', 'accept-after'), 1):
            self.journal(name, i)
        last = self.compare_update()['last']
        self.assertEqual((last['id'], last['through']), ('new', 'accept-after'))
        self.assertEqual([row['path'] for row in last['accepted']], ['accept-after'])

    def test_journal_order_is_an_arbitrary_precision_integer(self):
        huge = 10 ** 80
        self.journal('first', -huge)
        self.journal('accept-negative-z', 1-huge)
        self.journal('accept-negative-a', 2-huge)
        last = self.compare_update()['last']
        self.assertEqual([row['path'] for row in last['accepted']], ['accept-negative-z', 'accept-negative-a'])
        self.journal('z', 1)
        self.journal('a', huge-1)
        self.journal('accept-z', huge)
        self.journal('accept-a', huge+1)
        last = self.compare_update()['last']
        self.assertEqual((last['id'], last['through']), ('a', 'accept-a'))
        self.assertEqual([row['path'] for row in last['accepted']], ['accept-z', 'accept-a'])

    def test_journal_order_and_partial_updates(self):
        self.journal('accept-one', None)
        self.journal('accept-two', 1)
        self.assertEqual(self.compare_update()['last']['id'], 'accept-one')
        self.journal('full', 2, **{'from': '0.1.0', 'to': '1.0.0'},
                     generated=[dict(path='folder/a\nb', before='x', after=None)],
                     modules=dict(come=['one\u200b'], leave=['other'], commands={}))
        self.journal('accept-a', 4)
        self.journal('accept-z', 3)
        self.journal('gone', 6, 'restored')
        self.journal('old.restored-123', 7)
        last = self.compare_update()['last']
        self.assertEqual([last['id'], last['through']], ['full', 'accept-a'])
        self.assertEqual([one['path'] for one in last['accepted']], ['accept-z', 'accept-a'])
        self.journal('broken', 1, 'started')
        self.journal('later', 9, 'started')
        write(self.project_root / 'doc', 'different')
        self.compare_update(why='plan')  # no manifest: open returns unknown, planning sees the interruption
        write(self.project_root / '.agents/agentic.json', {})
        now = self.compare_update()
        self.assertEqual((now['last']['id'], now['different']), ('broken', []))

    def test_accepted_digest_and_later_edits(self):
        record = self.project_root / inventory.INVENTORY
        installed(self.project_root, {'doc': b'old', 'extra': b'added', 'rewritten': b'export'})
        data = json.loads(record.read_text())
        entry = data['files']['doc']
        entry.update(accepted=entry['sha256'], sha256=None)
        write(record, data)
        with self.subTest(stage='accepted'):
            self.assertEqual(self.compare_update()['different'], [])
        with self.subTest(stage='framework'):
            self.assertEqual(self.compare(self.project_root, 'behind', False)['behind'], 1)
        write(self.project_root / 'doc', 'edited again')
        with self.subTest(stage='changed'):
            [file] = self.compare_update()['different']
            self.assertEqual(file['reason'], 'changed after it was accepted')
        with self.subTest(stage='removed'):
            (self.project_root / 'doc').unlink()
            [file] = self.compare_update()['different']
            self.assertEqual(file['reason'], 'deleted locally')

    def test_every_conflict(self):
        root = self.project_root
        installed(self.release, {name: b'new' for name in ['ours', 'deleted', 'other', 'uncertain', 'link', 'file/sub', 'pipe', 'x\ny']})
        installed(root, {name: b'old' for name in ['ours', 'gone', 'deleted', 'uncertain']})
        record = root / inventory.INVENTORY
        data = json.loads(record.read_text())
        data['files']['uncertain']['sha256'] = None
        write(record, dict(data, conflicts=['other']))
        (root / 'deleted').unlink()
        for name in ('ours', 'gone', 'other', 'file', 'x\ny'):
            write(root / name, 'mine')
        (root / 'link').symlink_to(self.home / 'outside')
        os.mkfifo(root / 'pipe')
        write(root / '.agents/bootstrap.sh', '#!/bin/sh\ntouch "$HOME/ran"').chmod(0o755)
        rows = self.compare_update()['different']
        self.assertEqual(len(rows), 9)
        self.assertFalse((self.home / 'ran').exists())

    def test_projects_and_bounds(self):
        for root in (self.home, None, str(self.project_root) + '/'):
            self.assertEqual(self.rust(root), 'null')
        self.compare_update(self.root, 'origin')
        self.compare_update(self.gone, 'folder')
        record = self.project_root / inventory.INVENTORY
        record.unlink()
        self.compare_update(why='record')
        write(record, '{')
        self.compare_update(why='plan')
        installed(self.project_root, dict(doc=b'old'))
        os.truncate(self.project_root / 'doc', 20_000_001)
        self.compare_update(why='plan')

    def test_without_checkout_still_lists_undo(self):
        self.origin = None
        self.journal('first', 1)
        self.assertEqual(self.compare_update(why='checkout', checkout=self.project_root)['last']['id'], 'first')

    def test_bad_path_keeps_recovery_instructions(self):
        folder = self.journal('bad', 1)
        write(folder / 'journal.json', dict(state='started', actions=[dict(path='../bad', before=None, after=None)]))
        result = self.compare_update(why='plan')
        self.assertIn('may be half done', result['said'])


if __name__ == '__main__':
    unittest.main()
