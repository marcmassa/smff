"""Confirmation through execution, using only private scripts and temporary projects."""
import fcntl
import json
import os
from pathlib import Path
import shutil
import signal
import unittest

from act import Base, fake_tip, write
from queue_checks import wait_for
import queue_checks
import panel_list
import panel_run


class Recheck(Base):
    confirm = queue_checks.Queue.confirm
    send = queue_checks.Queue.send

    def setUp(self):
        super().setUp()
        self.start = self.startable()
        self.pipe.get('/data')
        self.decisions.projects.data()
        self.turn = self.kept.parent / 'turns' / ('%s-%s' % panel_run.place(self.project))

    def test_three_additions_share_a_changing_list(self):
        folders, codes = [], []
        for n in range(3):
            other = self.home / str(n)
            write(other / '.agents/agentic.json', {})
            folders.append(str(other))
            self.pipe.post(dict(folder=str(other)), '/look')
            codes.append(self.confirm(dict(action='add', project=str(other))))
        self.send(*codes)
        self.assertEqual([self.pipe.finish(c)['state'] for c in codes], ['pass'] * 3)
        self.assertEqual(panel_list.listed(), [self.project, *folders])

    def test_two_starts_bind_only_their_own_feature(self):
        shutil.copytree(self.base, self.base.with_name('F-2-sample'))
        first = json.loads(self.list.read_bytes())['features'][0]
        write(self.list, dict(features=[first, dict(first, id='F-2')]))
        write(self.tool, """python3 -IBS - <<'PY'
import json
path = 'feature_list.json'
data = json.load(open(path))
next(f for f in data['features'] if f['status'] == 'spec_ready')['status'] = 'in_progress'
json.dump(data, open(path, 'w'))
PY
""")
        self.pipe.get('/data')
        codes = [self.confirm(), self.confirm(self.start | dict(feature='F-2'))]
        self.send(*codes)
        self.assertEqual([self.pipe.finish(c)['state'] for c in codes], ['pass', 'pass'])
        self.assertEqual([f['status'] for f in json.loads(self.list.read_text())['features']], ['in_progress'] * 2)

    def test_edit_to_selected_entry_requires_new_preview(self):
        code = self.confirm()
        data = json.loads(self.list.read_bytes())
        data['features'][0]['title'] = 'Different'
        write(self.list, data)
        self.send(code)
        self.assertEqual(self.pipe.finish(code)['why'], 'changed')

    def test_link_text_and_target_are_both_checked(self):
        for path in (self.root / '.git/hooks/pre-commit', self.root / '.agents/extra'):
            with self.subTest(path=path):
                target = write(self.home / 'target', 'ok')
                path.symlink_to(target)
                self.assertEqual(self.actions.answer(self.start)[0], 200)
                for what in ('content', 'spelling'):
                    code = self.confirm()
                    if what == 'content':
                        write(target, 'changed')
                    else:
                        path.unlink()
                        path.symlink_to(os.path.relpath(target, path.parent))
                    self.send(code)
                    self.assertEqual(self.pipe.finish(code)['why'], 'changed')
                code = self.confirm()
                self.send(code)
                self.assertEqual(self.pipe.finish(code)['state'], 'pass')
                path.unlink()

    def test_start_logs_panel(self):
        write(self.root / panel_run.LOG, '')
        code = self.confirm()
        self.send(code)
        self.assertEqual(self.pipe.finish(code)['state'], 'pass')
        log = self.root / '.git/smff/activity.jsonl'
        self.assertEqual(json.loads(log.read_bytes())['agent'], 'panel')

    def test_turn_is_released_even_if_a_new_session_inherits_it(self):
        write(self.tool, """exec python3 -IBS - <<'PY'
import os, time
from pathlib import Path
if not os.fork():
    os.setsid()
    Path('detached').write_text(str(os.getpid()))
    time.sleep(12)
else:
    for _ in range(200):
        if Path('detached').exists():
            break
        time.sleep(.01)
PY
""")
        code = self.confirm()
        self.send(code)
        pid = int(wait_for(lambda: (self.root / 'detached').read_text() if (self.root / 'detached').exists() else None))
        try:
            self.assertEqual(self.pipe.finish(code)['state'], 'pass')
            os.kill(pid, 0)
            with self.turn.open('rb') as turn:
                fcntl.flock(turn, fcntl.LOCK_EX | fcntl.LOCK_NB)
        finally:
            os.killpg(pid, signal.SIGKILL)

    def test_repeat_waits_only_for_startup_on_both_panels(self):
        tip = fake_tip(self.root)
        self.decisions.main(self.project)
        place = Path(self.pipe.get('/tip', self.project)['words']['verify']).parent
        write(place / 'verified.json', {tip: dict(result='pass')})
        action = dict(action='verify-again', project=self.project, commit=tip)
        write(self.tool, """echo $$ > leader
for ((i=0;i<600;i++)); do
    if test -f finish; then echo done; exit 0; fi
    /bin/sleep .025
done
exit 1
""")
        finish, leader = self.root / 'finish', self.root / 'leader'
        for python in (True, False):
            with self.subTest(python=python):
                try:
                    if python:
                        code = self.actions.confirm(action)['code']
                        self.actions.run([code])
                        wait_for(lambda: self.actions.one(code)['state'] == 'pass')
                        row = self.actions.one(code)
                    else:
                        code = self.confirm(action)
                        self.send(code)
                        row = self.pipe.finish(code, timeout=7)
                    self.assertEqual(row['state'], 'pass')
                    self.assertGreaterEqual(row['seconds'], panel_run.BEGINS)
                    os.kill(int(leader.read_text()), 0)
                    with self.turn.open('rb') as turn:
                        fcntl.flock(turn, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    finish.touch()
                    wait_for(lambda: 'done' in (place / 'repeat.log').read_text())
                finally:
                    finish.touch()
                    if leader.exists():
                        try:
                            os.killpg(int(leader.read_text()), signal.SIGKILL)
                        except ProcessLookupError:
                            pass
                        leader.unlink()
                    finish.unlink(missing_ok=True)

    def test_turn_file_mode_and_hard_link(self):
        write(self.turn, '').chmod(0o644)
        for kind in ('public', 'hardlink', 'symlink'):
            with self.subTest(kind=kind):
                if kind == 'hardlink':
                    self.turn.chmod(0o600)
                    os.link(self.turn, self.home / 'other')
                if kind == 'symlink':
                    self.turn.unlink()
                    self.turn.symlink_to(self.home / 'other')
                code = self.confirm()
                self.send(code)
                self.assertEqual(self.pipe.finish(code)['why'], 'turn')
        self.assertFalse((self.home / 'ran').exists())

    def test_commit_must_be_the_one_issued_for_this_root(self):
        tip = fake_tip(self.root)
        action = dict(action='verify', project=self.project, commit=tip)
        self.assertEqual(self.match(action)[1]['why'], 'name')
        self.decisions.main(self.project)
        self.pipe.get('/tip', self.project)
        self.assertEqual(self.match(action | dict(commit='0' * 40))[1]['why'], 'name')
        self.assertEqual(self.match(action)[0], 200)

    def test_report_id_only_works_for_its_project(self):
        other = self.home / 'other'
        write(other / '.agents/agentic.json', {})
        write(self.kept, dict(version=1, projects=[self.project, str(other)]))
        report = self.pipe.get('/data')['projects'][0]['reports'][0]
        self.decisions.projects.data()
        data = dict(action='answer', project=str(other), report=report['id'], text='yes')
        self.assertEqual(self.match(data)[1]['why'], 'name')

    def test_hooks_spec_folder_and_policy_checked(self):
        entry = json.loads(self.list.read_bytes())['features'][0]
        write(self.root / 'progress/work/sample.json', dict(approval=entry['spec_approval']))
        write(self.manifest, dict(team_policy='policy.json'))
        for path in (self.root / 'hooks/h', self.root / '.githooks/h', self.base / 'other.md', self.root / 'policy.json'):
            with self.subTest(path=path):
                write(path, '{}')
                code = self.confirm()
                write(path, '{ }')
                self.send(code)
                self.assertEqual(self.pipe.finish(code)['why'], 'changed')
        self.assertFalse((self.home / 'ran').exists())


if __name__ == '__main__':
    unittest.main()
