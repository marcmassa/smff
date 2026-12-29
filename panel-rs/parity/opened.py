"""Parity of the checks before a change, without executing project code."""
import fcntl
import json
import os
import shlex
import shutil
import time
import unittest
from unittest.mock import patch

from reads import Fixture, git_state
from queries import query
import panel_open


START = '2025-01-01T00:00:00Z'


def ago(seconds):
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(time.time() - seconds))


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value))
    return path


class Project(Fixture):
    def setUp(self):
        super().setUp()
        self.log = self.root / '.git/smff'
        self.log.mkdir()
        self.place = git_state.verification_place(self.root, self.root / '.git')
        self.place.mkdir(parents=True)
        self.writer = self.setup_project(self.root)
        # One known process, one dead and a known reader. No dependency on access to host processes.
        ps = self.home / 'ps'
        ps.write_text('#!/bin/sh\n[ "$4" = 99999999 ] || echo "Wed Jan 1 00:00:00 2025"\n')
        ps.chmod(0o700)
        # A plain or broken fixture must not find the checkout above target/.
        git = self.home / 'git'
        git.write_text('#!/bin/sh\nexport GIT_CEILING_DIRECTORIES="$HOME"\nexec ' + shlex.quote(shutil.which('git')) + ' "$@"\n')
        git.chmod(0o700)
        os.environ['PATH'] = str(self.home) + os.pathsep + os.environ['PATH']

    def setup_project(self, root):
        write(root / '.agents/agentic.json', {})
        return write(root / '.agents/lib/agent_events.py', {})

    def event(self, event, elapsed, **fields):
        row = dict(v=1, at=ago(elapsed), event=event, feature=None, agent='codex', worktree='shop')
        with (self.log / 'activity.jsonl').open('a') as log:
            log.write(json.dumps(dict(row, **fields)) + '\n')


class OpenTests(Project):
    def check(self, *kinds, root=None, fleet=True):
        root = str(root or self.root)
        expected = panel_open.open_in(root)
        self.assertEqual([row['what'] for row in expected], list(kinds), expected)
        self.assertEqual(query(root, 'open', str(int(fleet))), expected)
        return expected

    def test_orders_and_verifications(self):
        for name, updates in [('c', dict(feature='F\u202e')), ('a', {}), ('ended', dict(result='pass')),
                              ('gone', dict(pid=99999999)), ('other', dict(since=ago(1)))]:
            write(self.log / 'orders' / name / 'order.json',
                  dict(dict(result='running', pid=77, since=START, **{'from': START}), **updates))
        self.event('verification started', 30, run='old', pid=77, since=START, commit='a'*40)
        self.event('verification finished', 29, run='old', commit='a'*40, result='pass', seconds=1)
        self.event('verification started', 20, run='now', pid=77, since=START, commit='b'*40)
        with (self.place / 'tree.lock').open('w') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.assertEqual(self.check('order', 'order', 'verification')[-1]['who'], 'b'*12)
            for i in range(5):
                self.event('verification started', 10-i, run=f'r{i}', pid=99999999, since=START, commit='c'*40)
            self.assertIsNone(self.check('order', 'order', 'verification')[-1]['who'])
        self.check('order', 'order')

    def test_unusable_order(self):
        folder = self.log / 'orders/o'
        path = write(folder / 'order.json', {})
        for record in ({}, [], dict(result='running', pid=True), dict(result='running', pid=77), dict(result='running', pid=0)):
            write(path, record)
            self.assertIn(str(path), self.check('unknown')[0]['why'])
        path.write_text('{')
        self.check('unknown')
        path.unlink()
        os.mkfifo(path)
        self.check('unknown')
        path.unlink()
        self.check()

    def test_verification_without_run_id(self):
        self.event('verification started', 10, pid=77, since=START)
        self.check('verification')
        self.event('verification finished', 5)
        self.check()

    def test_no_process_table(self):
        (self.home / 'ps').write_text('#!/bin/sh\nexit 1\n')
        write(self.log / 'orders/o/order.json', dict(result='running', pid=77, since=START))
        self.event('verification started', 10, run='active', pid=77, since=START)
        self.check('order')

    def test_log_and_sessions(self):
        self.event('session started', 13 * 3600, session='old')
        self.event('session started', 900, session='ended')
        self.event('session finished', 800, session='ended')
        self.event('session started', 700, session='one')
        self.event('session started', 600, session='two', worktree='inner')
        self.check('session', 'session')
        nested = self.root / 'inner'
        self.setup_project(nested)
        self.check('session', root=nested)
        write(self.root / '.agents/agentic.json', {'activity': {'enabled': False}})
        self.check('log', 'session', 'session')
        self.writer.unlink()
        self.check('log', 'session', 'session')
        write(self.root / '.agents/schemas/modules.json', {'modules': {'insight': {'paths': ['.agents/lib/agent_events.py']}}})
        self.check('log', 'session', 'session')
        (self.root / '.agents/agentic.json').unlink()
        self.check('unknown')

    def test_updates(self):
        base = self.root / '.harness/backups'
        for name, order, state in [('a', 2, 'started'), ('b', 1, 'started'), ('c', 3, 'complete'), ('d.restored-1', 4, 'started')]:
            write(base / name / 'journal.json', dict(order=order, state=state, actions=[]))
        write(base / 'legacy/journal.json', dict(state='started', actions=[]))
        self.check('unfinished', 'unfinished', 'unfinished')
        with patch.object(panel_open.optional, 'report', return_value=None):
            self.check(fleet=False)
        path = write(base / 'bad/journal.json', dict(state='started', actions=[{'path': '../out'}]))
        self.check('unknown')
        path.write_text('{')
        [expected] = panel_open.open_in(str(self.root))
        [actual] = query(self.root, 'open', '1')
        # The shared Rust JSON reader reports invalid input without Python's decoder position.
        prefix, _, repair = expected['why'].partition(' (JSONDecodeError:')
        self.assertIn('and move the folder out of .harness/backups', repair)
        self.assertEqual(actual, dict(expected, why=prefix + ' (ValueError: it is not valid JSON), and its update' +
                                      repair.split('), and its update', 1)[1]))
        path.unlink()
        os.mkfifo(path)
        self.check('unknown')

    def test_plain_and_broken(self):
        plain = self.home / 'plain'
        self.setup_project(plain)
        self.check(root=plain)
        (self.root / '.git/HEAD').write_text('broken')
        self.check('unknown')


if __name__ == '__main__':
    unittest.main()
