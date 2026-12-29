"""A panel per pipe with its own codes. All projects and user files are temporary."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import select
import signal
import subprocess
import time
import unittest
import zlib

from reads import Fixture, HERE, ROOT, panel
from post import request
from order_views import write
import panel_git
import panel_actions
import panel_add
import panel_create
import panel_decide
import panel_projects
import panel_update
import approval


class Pipe:
    def __init__(self, case, root, home=ROOT, **env):
        self.child = subprocess.Popen([HERE / 'target/debug/examples/probe', '--requests', root, home],
                                      start_new_session=True, env=dict(os.environ, **env),
                                      stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        case.addCleanup(self.close)

    def close(self):
        try:
            self.child.stdin.close()
            self.child.wait(timeout=12)
        finally:
            try:
                os.killpg(self.child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            self.child.wait(timeout=3)
            self.child.stdout.close()

    def ask(self, arg):
        self.child.stdin.write(json.dumps(arg).encode() + b'\n')
        self.child.stdin.flush()
        if not select.select([self.child.stdout], [], [], 35)[0]:
            raise TimeoutError('no response')
        return json.loads(self.child.stdout.readline())

    def post(self, data, path='/act', **headers):
        raw = request(json.dumps(data).encode(), path=path, **headers)
        return self.ask(dict(root='', wire=raw.decode()))

    def get(self, *args):
        return self.ask(args)

    def finish(self, code, timeout=10, until=None):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            row = self.get('/action', code)
            if row and (row['state'] not in ('running', 'waiting') or until and until(row)):
                return row
            time.sleep(.025)
        raise TimeoutError(str(row)[:300])


def fake_tip(root, suffix=b''):
    # A fixture object, no commit command, signing, hook or checkout.
    obj = b'tree 4b825dc642cb6eb9a060e54bf8d69288fbee4904\nauthor Test <a@b> 1700000000 +0000\ncommitter Test <a@b> 1700000000 +0000\n\nx\n'
    obj += suffix
    for body in [b'tree 0\0', b'commit %d\0' % len(obj) + obj]:
        name = hashlib.sha1(body).hexdigest()
        write(root / '.git/objects' / name[:2] / name[2:], zlib.compress(body))
    write(root / '.git/refs/heads/main', name + '\n')
    return name


def reference(case, root):
    panel_git._RUNNING["stopped"] = False
    projects = panel_projects.Projects(str(root))
    case.addCleanup(projects.stop)
    decisions = panel_decide.Decisions(projects, panel_update.Updates(projects))
    looks = panel_add.Looks(projects, decisions)
    create = panel_create.Part(projects, looks)
    case.addCleanup(looks.stop)
    case.addCleanup(create.stop)
    actions = panel_actions.Actions(create.listed, create.check, create.ended, create.add)
    def finish():
        actions.stop()
        for helper in actions.left:
            helper.wait(timeout=5)
    case.addCleanup(finish)
    return actions, decisions, looks


def compare(case, pipe, actions, data):
    status, said = actions.answer(data)
    code, actual = pipe.post(data)
    if status == 200:
        said.pop('code')
        case.assertEqual(code, 200, actual)
        case.assertRegex(actual.pop('code'), r'^[A-Za-z0-9_-]{43}$')
    case.assertEqual((code, actual), (status, said), data)
    return status, said


class Base(Fixture):
    def setUp(self):
        super().setUp()
        self.project = str(self.root)
        self.kept = self.home / 'config/smff/panel.json'
        self.tools = self.home / 'tools'
        for tool in ('claude', 'codex', 'gemini', 'cursor', 'opencode', 'antigravity'):
            write(self.tools / tool, '#!/bin/sh\ntouch "$HOME/agent"\nexit 1\n').chmod(0o755)
        os.environ['PATH'] = str(self.tools) + ':' + os.environ['PATH']
        self.addCleanup(lambda: self.assertFalse((self.home / 'agent').exists()))
        self.feature = dict(id='F-1', name='sample', status='spec_ready')
        self.list = write(self.root / 'feature_list.json', dict(features=[self.feature]))
        self.manifest = write(self.root / '.agents/agentic.json', {})
        self.tool = write(self.root / '.agents/bootstrap.sh', 'echo ran >> "$HOME/ran"\n')
        write(self.root / '.agents/lib/workflow_cli.py', "'--spec-digest'")
        write(self.root / '.agents/lib/verify.py', "'--start' '--fresh'")
        self.base = self.root / 'specs/F-1-sample'
        for name in ('requirements', 'design', 'tasks'):
            write(self.base / (name + '.md'), '- [ ] X\n')
        self.report = write(self.root / '.git/smff/reports/0000000001000-small.md',
                            '---\nask: Continue?\nfeature: F-1\n---\ntext\n')
        self.actions, self.decisions, self.looks = reference(self, self.root)
        self.pipe = Pipe(self, self.root)

    def approve(self):
        read = self.pipe.get('/spec', self.project, 'F-1')['decision']
        self.decisions.spec(self.project, 'F-1')
        return dict(project=self.project, action='approve', feature='F-1', digest=read['digest'], tasks=read['tasks'],
                    read=panel_decide.WHOLE, reviewer='  Jo    Li ', answers='{"Q1": true, "Q2":"A B"}')

    def startable(self):
        record = dict(reviewer='Jo', spec_digest=approval.digest_from_spec_dir(self.base),
                      task_digest=approval.task_structure_digest((self.base / 'tasks.md').read_bytes()))
        write(self.list, dict(features=[dict(self.feature, spec_approval=record)]))
        return dict(project=self.project, action='start', feature='F-1')

    def match(self, data):
        return compare(self, self.pipe, self.actions, data)


class Preview(Base):
    def tearDown(self):
        self.assertFalse((self.home / 'ran').exists())

    def test_exact_shape_token_origin_and_method(self):
        known = dict(project=self.project, action='remove')
        for change in ({'Origin': None}, {'Host': 'other'}, {'Origin': 'http://other'}, {panel.SECRET: None},
                       {panel.SECRET: 'no'}, {panel.SECRET: ['secret', 'secret']}):
            self.assertEqual(self.pipe.post(known, **change), [403, None])
        self.assertEqual(self.pipe.post(known, path='/act?x'), [405, None])
        for data in ({}, {'action': []}, {'project': self.project}, {'action': 'nothing'},
                     known | {'command': 'echo'}, known | {'project': 'elsewhere'}, known | {'project': []},
                     {'action': 'remove'}, {'codes': []}, {'codes': 'a'}, {'codes': ['a'] * 2},
                     {'codes': ['a', 1]}, {'codes': ['absent']}, {'codes': list(map(str, range(101)))}):
            self.assertNotEqual(self.match(data)[0], 200)

    def test_add_and_remove(self):
        other = self.home / 'unlisted'
        write(other / '.agents/agentic.json', {})
        data = dict(project=str(other), action='add')
        self.match(data)
        self.match(dict(project=self.project, action='remove'))
        for param in ('folder', 'search'):
            body = {param: str(other)}
            self.assertEqual(self.pipe.post(body, '/look'), list(self.looks.answer(body)))
            self.assertEqual(self.match(data)[0], 200)
        # Python only compares the displayed mark. A change at the same
        # address must invalidate the second Yes even if it looks identical.
        write(other / '.agents/agentic.json', dict(changed=True))
        self.assertEqual(self.actions.answer(data)[0], 200)
        self.assertEqual(self.pipe.post(data), [409, dict(why='changed')])
        self.git('init', '-q', str(other))
        write(other / '.git/config', '[core]\neditor = other\n')
        self.assertEqual(self.match(data)[0], 409)
        self.assertFalse(self.kept.exists())

    def test_decisions_and_refusals(self):
        start = dict(project=self.project, feature='F-1', action='start')
        self.assertEqual(self.match(start)[1]['why'], 'name')
        data = self.approve()
        self.assertEqual(self.match(data)[0], 200)
        self.assertEqual(self.match(start)[1]['why'], 'unapproved')
        for change in [dict(feature='other'), dict(reviewer='\0'), dict(reviewer='a\u202eb'), dict(read='x'),
                       dict(answers='[]'), dict(answers='{"Q":false}'), dict(digest='x'), dict(tasks='x')]:
            self.assertEqual(self.match(data | change)[0], 409)
        write(self.base / 'tasks.md', 'changed')
        self.assertEqual(self.match(data)[1]['open'][0]['what'], 'tasks')
        self.startable()
        self.assertEqual(self.match(start)[0], 200)
        self.assertEqual(self.match(data)[1]['why'], 'approved')
        write(self.list, dict(features=[self.feature | dict(status='done')]))
        self.assertEqual(self.match(start)[1]['why'], 'stage')

    def test_answer_only_after_listing(self):
        report = self.decisions.projects.data()['projects'][0]['reports'][0]
        data = dict(project=self.project, action='answer', report=report['id'], text='--x; touch ran\n\u202e')
        self.assertEqual(self.pipe.post(data), [409, dict(why='name')])
        self.pipe.get('/data')
        self.assertEqual(self.match(data)[0], 200)
        self.match(data | dict(text=' '))
        write(self.report.with_suffix('.answer.md'), 'yes')
        self.assertEqual(self.match(data)[1]['why'], 'answered')

    def test_workflow_gates_and_open_work(self):
        data = self.approve()
        journal = self.root / '.harness/backups/u/journal.json'
        for path, replacement, reason in [
            (self.list, dict(features=[]), 'list'),
            (self.tool, None, 'tool'),
            (self.root / '.agents/lib/workflow_cli.py', '', 'old'),
            (self.base / 'requirements.md', None, 'spec'),
            (self.base / 'design.md', 'a new design', 'text'),
            (self.manifest, dict(team_policy='policy.json'), 'team'),
            (journal, dict(state='started', actions=[]), 'unfinished'),
            (journal, 'bad', 'unknown'),
        ]:
            with self.subTest(reason=reason):
                before = path.read_bytes() if path.exists() else None
                try:
                    path.unlink() if replacement is None else write(path, replacement)
                    self.assertEqual(self.match(data)[1]['why'], reason)
                finally:
                    path.unlink() if before is None else write(path, before)

    def test_bad_list_is_not_an_empty_one(self):
        write(self.kept, '{')
        self.assertEqual(self.match(dict(action='remove', project=self.project))[0], 400)

    def test_creation_and_broken_records(self):
        data = self.startable()
        self.pipe.get('/data')
        self.decisions.projects.data()
        record = self.root / '.git/smff/create.json'
        started = dict(version=1, files={}, words='brief', git=[])
        for value in (dict(), started, dict(started, over=True)):
            write(record, value)
            status, reply = self.match(data)
            self.assertEqual(status, 200 if value.get('over') else 409, reply)

    def test_verification_states(self):
        tip = fake_tip(self.root)
        self.decisions.main(self.project)
        current = self.pipe.get('/tip', self.project)
        self.assertEqual(current['commit'], tip)
        data = dict(project=self.project, action='verify', commit=tip)
        self.assertEqual(self.match(data)[0], 200)
        again = data | dict(action='verify-again')
        self.assertEqual(self.match(again)[1]['why'], 'unverified')
        place = Path(current['words']['verify']).parent
        with write(place / 'tree.lock', '').open('rb') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.assertEqual(self.match(data)[1]['why'], 'queued')
        write(place / 'verified.json', {tip: dict(result='pass')})
        self.assertEqual(self.match(again)[0], 200)
        self.assertEqual(self.match(data)[1]['why'], 'verified')
        # In-place edits miss Python's directory-mtime cache. Rust reopens
        # the refs. Also exercise the usual Git-style atomic replacement.
        fake_tip(self.root, b'new')
        self.assertEqual(self.pipe.post(data), [409, dict(why='tip')])
        ref = self.root / '.git/refs/heads/main'
        write(ref.with_suffix('.lock'), ref.read_bytes()).replace(ref)
        self.assertEqual(self.match(data)[1]['why'], 'tip')
        tool = self.root / '.agents/lib/verify.py'
        write(tool, '')
        self.assertEqual(self.match(data)[1]['why'], 'old')
        tool.unlink()
        self.assertEqual(self.match(data)[1]['why'], 'factory')


if __name__ == '__main__':
    unittest.main()
