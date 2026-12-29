"""What happens while an action of the panel runs and after it (.agents/lib/panel_actions.py): how it ends, the turn of its project,
a panel that closes or is killed in the middle, and its line in the activity log."""
import contextlib
import json
import os
import signal
import socket
import subprocess
import sys
import threading
import time
from unittest import main, mock

from panel_support import LIB

from panel_act import ActTest  # noqa: E402
import panel_actions  # noqa: E402
import panel_run  # noqa: E402

PANEL = '''import sys
sys.path[:0] = [{!r}, {!r}]
import panel, panel_act, panel_actions
panel_actions.ACTIONS.update(panel_act.ROWS)
sys.exit(panel.main(['--root', sys.argv[1], '--port', '0']))
'''


class EndTests(ActTest):
    def test_r19_a_command_that_fails_is_not_done_and_what_it_printed_is_shown(self):
        self.assertEqual(self.act('fail'), {'state': 'fail', 'why': None, 'output': 'it \u241b[31mbreaks\n'})
        (self.project / '.agents/bootstrap.sh').unlink()
        said = self.act('try')
        self.assertEqual(said['state'], 'fail')
        self.assertIn('bootstrap.sh', said['output'])

    def test_r19_a_command_that_is_killed_or_cannot_start_is_not_done(self):
        self.write('.agents/bootstrap.sh', 'echo half; kill -9 $$')
        self.assertEqual(self.act('try'), {'state': 'fail', 'why': None, 'output': 'half\n'})
        code = self.confirm('try')['code']
        with mock.patch.dict(os.environ, {'PATH': str(self.root / 'nothing')}):
            self.accept(code)
            said = self.end(code)
        self.assertEqual(said['state'], 'fail')
        self.assertIn('bash', said['output'])
        self.assertEqual(self.act('try')['state'], 'fail', 'and the turn is free')

    def test_r19_of_a_command_that_prints_too_much_its_end_is_shown(self):
        self.write('.agents/bootstrap.sh', 'head -c 3000000 /dev/zero | tr "\\0" x; echo; echo the end')
        said = self.act('try')
        self.assertEqual((said['output'][:6], said['output'][-9:]), ('[...]\n', '\nthe end\n'))
        self.assertLess(len(said['output']), panel_actions.OUTPUT + 10)

    def test_r2_the_command_runs_as_from_a_terminal_without_what_would_take_it_to_another_place(self):
        with mock.patch.dict(os.environ, {'ROOT_DIR': '/x', 'HARNESS_VERIFY_DIR': '/y', 'KEPT': 'yes'}):
            self.act('try')
        env = self.environment()
        self.assertEqual((env.get('ROOT_DIR'), env.get('HARNESS_VERIFY_DIR'), env['KEPT']), (None, None, 'yes'))
        self.assertNotIn(self.server.secret, (self.ran / 'env').read_text())
        self.assertEqual((self.ran / 'folder').read_text().strip(), str(self.project))

    def environment(self):
        return dict(line.split('=', 1) for line in (self.ran / 'env').read_text().splitlines() if '=' in line)

    def test_r2_git_in_a_command_is_of_its_project_and_keeps_what_the_person_chose(self):
        away = self.root / 'away'
        self.git('init', '-q', away, folder=self.root)
        self.write('.agents/bootstrap.sh', 'git rev-parse --absolute-git-dir; echo "$GIT_AUTHOR_NAME"')
        with mock.patch.dict(os.environ, {'GIT_DIR': str(away / '.git'), 'GIT_WORK_TREE': str(away), 'GIT_INDEX_FILE': str(away / 'x'),
                                          'GIT_AUTHOR_NAME': 'Ana'}):
            self.assertEqual(self.act('try')['output'], '{}/.git\nAna\n'.format(self.project))

    def test_r2_a_command_leaves_no_compiled_files_in_a_project(self):
        with mock.patch.dict(os.environ):
            del os.environ['PYTHONDONTWRITEBYTECODE']
            self.act('try')
        self.assertEqual(self.environment()['PYTHONDONTWRITEBYTECODE'], '1')

    def test_r2_a_command_of_the_panel_runs_its_own_copy_away_from_the_files_of_the_project(self):
        self.write('json.py', 'open({!r}, "w")\n'.format(str(self.ran / 'planted')))
        said = self.act('undo', update='--overwrite-edits')
        self.assertEqual((said['state'], self.times()), ('fail', []))
        self.assertIn('[FAIL] update: ', said['output'])
        self.assertNotIn('Traceback', said['output'])
        self.assertFalse((self.ran / 'planted').exists())


class TurnTests(ActTest):
    def test_r1_two_panels_find_the_project_busy_and_no_confirmation_is_lost(self):
        second = self.second()
        first = self.confirm('slow')['code']
        self.refused('code', {'codes': [first]}, server=second)  # a code is of one panel
        self.assertIsNone(self.told(first, second))
        self.accept(first)
        self.until('began')
        other, page = self.confirm('try', second)['code'], self.confirm('try', second)['code']
        self.skipped('busy', other, second)
        self.go()
        self.assertEqual(self.end(first), {'state': 'pass', 'why': None, 'output': 'whole\n'})
        self.accept(page, server=second)
        self.assertEqual((self.end(page, second)['state'], self.times()), ('pass', ['slow', 'try']), 'the one of another page still serves')

    def test_r1_the_same_folder_with_another_name_has_the_same_turn(self):
        (self.root / 'link').symlink_to(self.project)
        where = panel_run.place(str(self.project))
        turn = panel_run.take(str(self.project), where, 'x', 1)
        self.addCleanup(os.close, turn)
        with self.assertRaisesRegex(panel_run.Refused, 'busy'):
            panel_run.take(str(self.root / 'link'), where, 'y', 1)

    def test_r4_the_actions_of_several_projects_run_one_after_another(self):
        other = self.other()
        self.listed(self.project, other)
        slow, then = self.confirm('slow')['code'], self.confirm('try', project=str(other))['code']
        self.accept(slow)
        self.accept(then)
        self.until('began')
        time.sleep(0.4)
        self.assertEqual((self.times(), self.told(then)['state']), (['slow'], 'waiting'))
        self.go()
        self.assertEqual((self.end(then)['state'], self.end(slow)['state'], self.times()), ('pass', 'pass', ['slow', 'try']))

    def test_r3_the_turn_is_a_file_of_the_person_that_nobody_else_can_hold(self):
        self.assertFalse((self.root / 'home/settings/smff').exists())
        self.confirm('try')
        self.assertFalse((self.root / 'home/settings/smff').exists(), 'to ask leaves nothing')
        self.act('try')
        folder = self.root / 'home/settings/smff/turns'
        [turn] = folder.iterdir()
        self.assertEqual([path.stat().st_mode & 0o777 for path in (folder.parent, folder, turn)], [0o700, 0o700, 0o600])
        turn.unlink()
        turn.symlink_to(self.root / 'aimed')
        self.skipped('turn', self.confirm('try')['code'])
        self.assertFalse((self.root / 'aimed').exists())

    def test_r3_a_project_whose_folder_is_gone_runs_nothing(self):
        other = self.other()
        self.listed(self.project, other)
        code = self.confirm('try', project=str(other))['code']
        other.rename(self.root / 'moved')
        self.skipped('gone', code)


class ClosingTests(ActTest):
    def panel(self, interruption=signal.SIG_DFL):
        process = subprocess.Popen([sys.executable, '-c', PANEL.format(str(LIB), str(LIB.parents[1] / 'tests')), str(self.project)], text=True,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True,
                                   preexec_fn=lambda: signal.signal(signal.SIGINT, interruption))
        for end in (process.stderr.close, process.stdout.close, process.wait, process.kill):
            self.addCleanup(end)
        address, secret = process.stdout.readline().split('http://')[1].strip().split('/#')
        there = mock.Mock(address=address, secret=secret, server_port=int(address.split(':')[1]))
        with mock.patch.object(self, 'server', there):
            self.data()
        return process, there

    def running(self):
        process, there = self.panel()
        return process, there, self.begin(server=there)

    def test_r3_the_panel_that_closes_waits_for_the_command_and_begins_no_other(self):
        self.write('.agents/lib/activity.py', '')
        for how in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            process, _, _ = self.running()
            os.killpg(process.pid, how)  # as a terminal does: to all of its group
            time.sleep(0.5)
            self.assertIsNone(process.poll(), how)
            self.assertFalse((self.ran / 'ended').exists())
            self.go()
            self.assertEqual(process.wait(20), 0)
            self.assertTrue((self.ran / 'ended').exists(), 'whole')
            self.assertIn('waiting', process.stdout.read())
            self.assertNotIn('Traceback', process.stderr.read())
            for name in ('began', 'go', 'ended'):
                (self.ran / name).unlink()
        self.assertEqual([one['result'] for one in self.log(3)], ['pass'] * 3)

    def test_r3_an_action_that_waits_for_its_turn_does_not_begin_when_the_panel_closes(self):
        other = self.other()
        self.listed(self.project, other)
        slow, then = self.confirm('slow')['code'], self.confirm('try', project=str(other))['code']
        late = self.confirm('try')['code']
        self.accept(slow, then)
        self.until('began')
        closing = threading.Thread(target=self.server.actions.stop)
        closing.start()
        time.sleep(0.2)
        self.assertTrue(closing.is_alive(), 'it waits')
        self.refused('closing', {'codes': [late]})
        self.go()
        closing.join(20)
        self.assertEqual((self.end(slow)['state'], self.end(then)['why'], self.times()), ('pass', 'closing', ['slow']))

    def whole(self):
        return json.loads(self.ask('/data')[2])

    def test_r3_r19_a_panel_that_is_killed_leaves_the_command_whole_with_its_turn_and_its_line(self):
        self.write('.agents/lib/activity.py', '')
        process, _, code = self.running()
        process.kill()
        process.wait(10)
        [there] = self.whole()['actions']
        self.assertEqual((there['id'], there['state'], there['project']), (code, 'running', str(self.project)), 'another panel shows it')
        self.skipped('busy', self.confirm('try')['code'])
        self.go()
        [line] = self.log(1)
        self.assertTrue((self.ran / 'ended').exists())
        self.assertEqual((line['action'], line['result'], self.whole()['actions'][1:]), ('slow', 'pass', []))
        self.assertEqual(self.act('try')['state'], 'pass', 'its turn ended with it')

    def test_r3_a_panel_that_a_shell_put_behind_can_be_interrupted_and_so_can_what_it_begins(self):
        process, _ = self.panel(signal.SIG_IGN)
        process.send_signal(signal.SIGINT)
        self.assertEqual(process.wait(10), 0)

    def test_r3_a_second_interruption_does_not_cut_the_command_either(self):
        process, _, _ = self.running()
        process.send_signal(signal.SIGINT)
        while 'waiting' not in process.stdout.readline():
            self.assertIsNone(process.poll())
        process.send_signal(signal.SIGINT)
        self.assertEqual(process.wait(10), 130)
        self.assertNotIn('Traceback', process.stderr.read())
        self.go()
        self.until('ended')


class LogTests(ActTest):
    def test_r19_an_action_leaves_one_line_without_any_text_and_is_seen_in_the_history(self):
        self.write('.agents/lib/activity.py', '')
        past = self.data()[0]['past']
        with mock.patch.dict(os.environ, {'HARNESS_AGENT': 'claude-code'}):
            self.act('begin', feature='F-1')
            self.act('say', who='Ana secret', words='a secret text')
            self.act('fail')
        self.confirm('try')
        lines = self.log(3)
        self.assertEqual([(one['event'], one['action'], one['result'], one['feature'], one['agent']) for one in lines], [
            ('action finished', 'begin', 'pass', 'F-1', 'panel'), ('action finished', 'say', 'pass', None, 'panel'),
            ('action finished', 'fail', 'fail', None, 'panel')])
        for one in lines:
            self.assertEqual(set(one), {'v', 'at', 'event', 'feature', 'agent', 'worktree', 'action', 'result', 'seconds'})
            self.assertLess(one['seconds'], 20)
        self.assertNotIn('secret', json.dumps(lines))
        self.assertNotEqual(self.data()[0]['past'], past)
        self.assertEqual([(one['event'], one['action'], one['result'], one['features']) for one in self.data('/line')[0]['timeline']], [
            ('action finished', 'begin', 'pass', ['F-1']), ('action finished', 'say', 'pass', []), ('action finished', 'fail', 'fail', [])])

    def test_r19_a_project_without_the_log_gets_none_and_its_failure_is_shown(self):
        self.assertEqual(self.act('fail')['state'], 'fail')
        self.write('.agents/lib/activity.py', '')
        self.manifest(self.project, activity={'enabled': False})
        self.assertEqual(self.act('fail')['output'], 'it \u241b[31mbreaks\n')
        self.rest(self.server)
        self.assertFalse((self.project / '.git/smff').exists())
        self.assertFalse((self.project / '.harness').exists())

    def test_r19_a_log_that_cannot_be_written_changes_no_result(self):
        self.write('.agents/lib/activity.py', '')
        self.write('.git/smff', 'a file')
        self.assertEqual(self.act('try'), {'state': 'pass', 'why': None, 'output': ''})

    def test_r19_a_log_that_never_answers_holds_neither_the_answer_nor_the_turn(self):
        self.write('.agents/lib/activity.py', '')
        code = self.confirm('try')['code']
        manifest = self.project / '.agents/agentic.json'
        manifest.unlink()
        os.mkfifo(str(manifest))
        began = time.monotonic()
        self.accept(code)
        self.assertEqual((self.end(code)['state'], self.act('fail')['state']), ('pass', 'fail'))
        self.assertLess(time.monotonic() - began, 10)
        while any(process.poll() is None for process in self.server.actions.left):  # nothing waits for it after the test
            with contextlib.suppress(OSError):
                os.close(os.open(str(manifest), os.O_WRONLY | os.O_NONBLOCK))
            time.sleep(0.05)

    def test_r19_nothing_of_an_action_is_sent_by_the_telemetry_of_the_project(self):
        self.write('.agents/lib/activity.py', '')
        with socket.create_server(('127.0.0.1', 0)) as outside:
            outside.settimeout(0.5)
            host = 'http://127.0.0.1:{}'.format(outside.getsockname()[1])
            self.manifest(self.project, telemetry={'posthog': {'host': host}})
            with mock.patch.dict(os.environ, {'POSTHOG_API_KEY': 'x', 'HARNESS_TELEMETRY': '', 'HARNESS_TELEMETRY_SYNC': '1'}):
                self.act('try')
            self.assertRaises(socket.timeout, outside.accept)
        self.assertEqual(len(self.log(1)), 1)


if __name__ == '__main__':
    main()
