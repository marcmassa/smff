"""Both directions over Python turn files. Only temporary fixtures and fake project programs."""
import json
import os
from pathlib import Path
import signal
import time
import unittest

from act import Base, Pipe, fake_tip, write
from unittest.mock import patch
import panel_run


def wait_for(predicate, seconds=9):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if result := predicate():
            return result
        time.sleep(.025)
    raise TimeoutError('no progress')


class Queue(Base):
    def setUp(self):
        super().setUp()
        self.start = self.startable()
        self.pipe.get('/data')
        self.decisions.projects.data()
        self.ran = self.home / 'ran'
        self.gate = self.home / 'ready'
        self.addCleanup(self.gate.touch)
        self.slow = ('echo ran >> "$HOME/ran"\n'
                     'for ((i=0;i<350;i++)); do test -e "$HOME/ready" && break; /bin/sleep .025; done\n'
                     'echo ended >> "$HOME/ran"\n')

    def confirm(self, data=None, pipe=None):
        code, reply = (pipe or self.pipe).post(data or self.start)
        self.assertEqual(code, 200, reply)
        return reply['code']

    def send(self, *codes):
        code, reply = self.pipe.post(dict(codes=codes))
        self.assertEqual(code, 200, reply)
        return reply['actions']

    def test_order_cannot_answer_or_approve(self):
        from panel_actions import environment
        restricted = Pipe(self, self.root, SMFF_ORDER='o-fake')
        with patch.dict(os.environ, SMFF_ORDER='o-fake'):
            self.assertEqual(environment()['SMFF_ORDER'], 'o-fake')
        report = restricted.get('/data')['projects'][0]['reports'][0]
        data = dict(action='answer', project=self.project, report=report['id'], text='No')
        write(self.list, dict(features=[self.feature]))
        approval = self.approve()
        restricted.get('/spec', self.project, 'F-1')
        for action in (approval, data):
            code = self.confirm(action, restricted)
            self.assertEqual(restricted.post(dict(codes=[code]))[0], 200)
            self.assertEqual(restricted.finish(code)['state'], 'refused')
        self.assertFalse(self.ran.exists())
        self.assertFalse(self.report.with_suffix('.answer.md').exists())

    def test_person_approve_arguments_stay_separate(self):
        write(self.list, dict(features=[self.feature]))
        write(self.tool, """printf '%s\\n' "$@" > "$HOME/argv"
test "$PWD" = "$HOME/shop" || exit 3
""")
        self.pipe = Pipe(self, self.root, SMFF_ORDER='')
        self.pipe.get('/data')
        data = self.approve()
        data['reviewer'] = 'Jo $(touch "$HOME/ran") --flag'
        code = self.confirm(data)
        self.send(code)
        one = self.pipe.finish(code)
        self.assertEqual(one['state'], 'pass', one)
        self.assertFalse(one['recorded'])
        argv = (self.home / 'argv').read_text().splitlines()
        self.assertEqual(len(argv), 5)
        self.assertEqual(argv[:3], ['workflow-approve', '--feature-id=F-1', '--reviewer=' + data['reviewer']])
        self.assertEqual(argv[-1], '--spec-digest=' + data['digest'])
        self.assertFalse(self.ran.exists())

    def test_report_text_is_only_stdin(self):
        # Model a person's panel in the temporary HOME, even when the suite
        # itself runs under an order. No real project or list is reachable.
        self.pipe = Pipe(self, self.root, SMFF_ORDER='')
        self.pipe.get('/data')
        report = self.decisions.projects.data()['projects'][0]['reports'][0]
        text = 'literal $(touch "$HOME/ran") --value=abc'
        code = self.confirm(dict(action='answer', project=self.project, report=report['id'], text=text))
        self.send(code)
        ended = self.pipe.finish(code)
        self.assertEqual(ended['state'], 'pass', ended)
        self.assertNotIn(text, ended['command'])
        self.assertFalse(self.ran.exists())
        self.assertEqual(self.report.with_suffix('.answer.md').read_text().strip(), text)

    def test_add_and_remove_use_list_turn(self):
        other = self.home / 'other'
        self.git('init', '-q', str(other))
        write(other / '.agents/agentic.json', {})
        self.pipe.post(dict(folder=str(other)), '/look')
        for action in ('add', 'remove'):
            code = self.confirm(dict(action=action, project=str(other)))
            self.send(code)
            ended = self.pipe.finish(code)
            self.assertEqual(ended['state'], 'pass', ended)
            turn = self.kept.parent / 'turns' / ('%s-%s' % panel_run.place(self.kept.parent))
            self.assertTrue(turn.is_file())
            from panel_list import listed
            self.assertEqual(str(other) in listed(), action == 'add')

    def test_fake_verify_and_repeat(self):
        tip = fake_tip(self.root)
        current = self.pipe.get('/tip', self.project)
        place = Path(current['words']['verify']).parent
        write(self.tool, 'echo "$@"\n')
        for action in ('verify', 'verify-again'):
            code = self.confirm(dict(action=action, project=self.project, commit=tip))
            self.send(code)
            ended = self.pipe.finish(code)
            self.assertEqual(ended['state'], 'pass', ended)
            self.assertIn(tip, ended['output'])
            write(place / 'verified.json', {tip: dict(result='pass')})
        self.assertEqual((place / 'repeat.log').stat().st_mode & 0o777, 0o600)
        self.assertIn('--fresh', (place / 'repeat.log').read_text())

    def test_batch_is_atomic_and_replay_is_idempotent(self):
        one, two = self.confirm(), self.confirm()
        self.assertEqual(self.pipe.post(dict(codes=[one, 'missing'])), [409, dict(why='code')])
        self.assertFalse(self.ran.exists())
        self.assertEqual([x['state'] for x in self.send(one, two)], ['waiting', 'waiting'])
        self.assertEqual(self.pipe.finish(one)['state'], 'pass')
        self.assertEqual(self.pipe.finish(two)['why'], 'done')
        self.assertEqual([x['state'] for x in self.send(one, two)], ['pass', 'refused'])
        new = self.confirm()
        self.assertEqual(self.pipe.post(dict(codes=[one, new])), [409, dict(why='code')])
        self.assertEqual(self.ran.read_text(), 'ran\n')

    def test_command_spec_and_repository_inputs_are_rechecked(self):
        installed = write(self.root / '.harness/installed.json', dict(files={}))
        for path in [installed, self.tool, self.base / 'tasks.md', self.root / '.agents/lib/workflow_cli.py',
                     self.manifest, self.root / '.git/config']:
            with self.subTest(path=path):
                before = path.read_bytes()
                code = self.confirm()
                try:
                    path.write_bytes(before + b'\n')
                    self.send(code)
                    self.assertEqual(self.pipe.finish(code)['state'], 'refused')
                finally:
                    path.write_bytes(before)
        self.assertFalse(self.ran.exists())

    def test_tool_link_and_command_changes_during_second_yes(self):
        data = self.start
        first = self.confirm()
        write(self.tool, 'touch "$HOME/ran"')
        self.assertEqual(self.pipe.post(data), [409, dict(why='changed')])
        self.assertEqual(self.pipe.post(dict(codes=[first])), [409, dict(why='code')])
        again = self.confirm()
        self.tool.unlink()
        self.tool.symlink_to(write(self.home / 'external', 'touch "$HOME/ran"'))
        self.send(again)
        self.assertEqual(self.pipe.finish(again)['state'], 'refused')
        self.assertEqual(self.pipe.post(data)[0], 200)
        self.assertFalse(self.ran.exists())

    def test_two_panels_one_lock_one_record(self):
        write(self.tool, self.slow)
        py = self.actions.confirm(self.start)['code']
        code = self.confirm()
        self.send(code)
        running = self.pipe.finish(code, until=lambda row: row['pid'])
        self.assertEqual(running['state'], 'running')
        [replay] = self.send(code)
        self.assertEqual(replay['pid'], running['pid'])
        self.assertEqual(replay['since'], running['since'])
        seen = self.actions.one(code)
        self.assertEqual((seen['pid'], seen['command'], seen['output']), (running['pid'], None, None))
        turn = next((self.kept.parent / 'turns').iterdir())
        self.assertEqual(turn.stat().st_mode & 0o777, 0o600)
        self.actions.run([py])
        wait_for(lambda: self.actions.one(py)['state'] == 'refused')
        self.assertEqual(self.actions.one(py)['why'], 'busy')
        self.gate.touch()
        self.assertEqual(self.pipe.finish(code)['state'], 'pass')
        self.assertFalse(panel_run.running())
        record = json.loads(turn.read_bytes())
        self.assertIsNone(record['running'])
        self.assertIn(self.actions.asked[py].ready.what, record['ended'])

    def test_python_owns_the_turn(self):
        write(self.tool, self.slow)
        rust = self.confirm()
        code = self.actions.confirm(self.start)['code']
        self.actions.run([code])
        wait_for(self.ran.exists)
        self.assertIsNone(self.pipe.get('/action', code)['command'])
        self.send(rust)
        self.assertEqual(self.pipe.finish(rust)['why'], 'busy')
        self.gate.touch()
        wait_for(lambda: self.actions.one(code)['state'] == 'pass')
        self.assertEqual(self.ran.read_text(), 'ran\nended\n')

    def test_unsafe_turn_never_redirects_or_waits(self):
        base = self.kept.parent / 'turns'
        base.parent.mkdir(parents=True, exist_ok=True)
        other = self.home / 'redirect'
        other.mkdir()
        base.symlink_to(other)
        code = self.confirm()
        self.send(code)
        self.assertEqual(self.pipe.finish(code)['state'], 'refused')
        self.assertEqual(list(other.iterdir()), [])
        base.unlink()
        base.mkdir()
        path = base / ('%s-%s' % panel_run.place(self.project))
        os.mkfifo(path)
        code = self.confirm()
        self.send(code)
        self.assertEqual(self.pipe.finish(code)['state'], 'refused')
        self.assertFalse(self.ran.exists())

    def test_output_limits_and_private_data(self):
        write(self.tool, '''test -z "$ROOT_DIR$GIT_DIR" || exit 6
test "$HARNESS_AGENT" = panel || exit 7
printf '%s\\n' "$@" > "$HOME/argv"
python3 -IBS -c 'print("x"*8500000)'
/bin/sleep .2
echo PrivateActionSentinel
echo '{"answer":["hi"]}'
exit 9
''')
        pipe = Pipe(self, self.root, ROOT_DIR='/bad')
        pipe.get('/data')
        code = self.confirm(pipe=pipe)
        pipe.post(dict(codes=[code]))
        one = pipe.finish(code)
        self.assertEqual(one['state'], 'fail')
        self.assertEqual(one['result'], dict(answer=['hi']))
        self.assertLessEqual(len(one['output']), 200006)
        self.assertTrue(one['output'].startswith('[...]'))
        self.assertNotIn('PrivateActionSentinel', str(pipe.get('/data')['actions']))
        self.assertEqual((self.home / 'argv').read_text().splitlines(), ['workflow-transition', '--feature-id=F-1', '--target=in_progress'])
        self.assertFalse(self.ran.exists())

    def test_lost_supervisor_does_not_repeat(self):
        # Even with no supervisor the command holds the same turn until exit.
        write(self.tool, 'echo ran >> "$HOME/ran"\nkill -9 "$PPID"\n')
        one, two = self.confirm(), self.confirm()
        self.send(one)
        self.assertEqual(self.pipe.finish(one)['state'], 'lost')
        wait_for(lambda: not panel_run.running())
        self.send(two)
        self.assertEqual(self.pipe.finish(two)['why'], 'done')
        self.assertEqual(self.ran.read_text(), 'ran\n')

    def test_changed_report_and_list(self):
        self.pipe = Pipe(self, self.root, SMFF_ORDER='')
        self.pipe.get('/data')
        report = self.decisions.projects.data()['projects'][0]['reports'][0]
        code = self.confirm(dict(action='answer', project=self.project, report=report['id'], text='only stdin'))
        write(self.report, self.report.read_text().replace('text', 'changed'))
        self.send(code)
        self.assertEqual(self.pipe.finish(code)['why'], 'changed')
        self.assertFalse(self.report.with_suffix('.answer.md').exists())
        code = self.confirm()
        write(self.kept, dict(version=1, projects=[str(self.home)]))
        self.send(code)
        self.assertEqual(self.pipe.finish(code)['why'], 'gone')
        self.assertFalse(self.ran.exists())

    def test_turn_written_through_the_shared_config_directory(self):
        target = self.home / 'shared'
        target.mkdir()
        self.kept.parent.parent.mkdir(parents=True, exist_ok=True)
        self.kept.parent.symlink_to(target)
        write(target / 'panel.json', dict(version=1, projects=[self.project]))
        code = self.confirm()
        self.send(code)
        self.assertEqual(self.pipe.finish(code)['state'], 'pass')
        self.assertTrue((target / 'turns' / ('%s-%s' % panel_run.place(self.project))).is_file())

    def test_a_link_to_the_list_keeps_the_turn_beside_the_link(self):
        outside = write(self.home / 'outside', dict(version=1, projects=[self.project]))
        self.kept.parent.mkdir(parents=True, exist_ok=True)
        self.kept.symlink_to(outside)
        self.assertEqual(self.match(self.start)[0], 200)
        code = self.confirm()
        self.send(code)
        self.assertEqual(self.pipe.finish(code)['state'], 'pass')
        self.assertTrue(self.kept.is_symlink())
        self.assertTrue((self.kept.parent / 'turns').is_dir())
        other = self.home / 'also'
        write(other / '.agents/agentic.json', {})
        self.pipe.post(dict(folder=str(other)), '/look')
        code = self.confirm(dict(action='add', project=str(other)))
        self.send(code)
        self.assertEqual(self.pipe.finish(code)['state'], 'pass')
        self.assertTrue(self.kept.is_symlink())
        self.assertIn('~/also', json.loads(outside.read_text())['projects'])

    def test_no_execution_with_a_damaged_turn(self):
        turn = self.kept.parent / 'turns' / ('%s-%s' % panel_run.place(self.project))
        write(turn, '{"running":').chmod(0o600)
        code = self.confirm()
        self.send(code)
        row = self.pipe.finish(code)
        self.assertEqual(row['why'], 'damaged')
        self.assertIn(str(turn), row['output'])
        self.assertEqual(turn.read_text(), '{"running":')
        self.assertFalse(self.ran.exists())

    def test_git_pointer_cannot_delegate_to_an_unrelated_folder(self):
        other = self.home / 'elsewhere'
        (self.root / '.git').rename(other)
        write(self.root / '.git', 'gitdir: ' + str(other) + '\n')
        self.assertEqual(self.pipe.post(self.start)[0], 409)
        self.assertFalse(self.ran.exists())

    def test_preview_interrupted_by_a_new_ref(self):
        code = self.confirm()
        write(self.root / '.git/refs/heads/main', '3' * 40 + '\n')
        self.send(code)
        self.assertEqual(self.pipe.finish(code)['state'], 'refused')
        self.assertFalse(self.ran.exists())

    def test_preview_does_not_run_personal_path_programs(self):
        for name in ('bash', 'python3', 'git'):
            write(self.tools / name, '#!/bin/sh\ntouch "$HOME/agent"\nexit 1\n').chmod(0o755)
        self.confirm()
        self.assertFalse((self.home / 'agent').exists())

    def test_normal_exit_kills_background_child(self):
        write(self.tool, '/bin/sleep 15 &\necho $! > "$HOME/child"\n')
        code = self.confirm()
        self.send(code)
        self.assertEqual(self.pipe.finish(code)['state'], 'pass')
        pid = int((self.home / 'child').read_text())
        def gone():
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return True
        try:
            wait_for(gone, 2)
        finally:
            if not gone():
                os.kill(pid, signal.SIGKILL)

    def test_killed_before_during_and_after(self):
        write(self.tool, self.slow)
        before = self.confirm()
        self.pipe.child.kill()
        self.pipe.child.wait(5)
        self.pipe = Pipe(self, self.root)
        self.assertEqual(self.pipe.post(dict(codes=[before])), [409, dict(why='code')])
        self.assertFalse(self.ran.exists())
        self.pipe.get('/data')
        first, next_one = self.confirm(), self.confirm()
        self.send(first, next_one)
        wait_for(self.ran.exists)
        self.pipe.child.kill()
        self.pipe.child.wait(5)
        self.assertEqual(panel_run.running()[0]['id'], first)
        self.gate.touch()
        wait_for(lambda: not panel_run.running())
        self.assertEqual(self.ran.read_text(), 'ran\nended\n')
        after = Pipe(self, self.root)
        self.assertEqual(after.post(dict(codes=[first])), [409, dict(why='code')])
        after.get('/data')
        last = self.confirm(pipe=after)
        after.post(dict(codes=[last]))
        self.assertEqual(after.finish(last)['state'], 'pass')
        after.child.kill()
        after.child.wait(5)
        self.assertEqual(Pipe(self, self.root).post(dict(codes=[last])), [409, dict(why='code')])
        self.assertEqual(self.ran.read_text().count('ran'), 2)

    def test_shutdown_drains_only_current(self):
        write(self.tool, self.slow)
        codes = [self.confirm(), self.confirm()]
        self.send(*codes)
        wait_for(self.ran.exists)
        self.pipe.child.stdin.close()
        time.sleep(.2)
        self.assertIsNone(self.pipe.child.poll())
        self.gate.touch()
        self.assertEqual(self.pipe.child.wait(timeout=6), 0)
        self.assertEqual(self.ran.read_text(), 'ran\nended\n')


if __name__ == '__main__':
    unittest.main()
