"""The process that runs an action of the panel (.agents/lib/panel_run.py): its limits, what it leaves when it is killed, what every
panel knows of it, several actions in one request, and a confirmation that no longer is for the project as it was."""
import os
import resource
import signal
import time
from unittest import main, mock

from panel_act import Action, ActTest  # noqa: E402
import panel_actions  # noqa: E402
import panel_run  # noqa: E402

RESTORES = 'trap "sleep 0.4; echo restored; exit 1" INT; touch {0}/began; while :; do sleep 0.05; done'
IGNORES = 'trap "" INT; (while :; do sleep 0.05; done) & echo $! > {0}/child; echo $$ > {0}/pid; touch {0}/began; while :; do sleep 0.05; done'
LEAVES = '(trap "" INT; sleep 1; echo later) & touch {0}/began; sleep 20'


class RunTest(ActTest):
    def does(self, text, folder=None, minutes=0.01):
        """What `short` does in a project, which has a second for it."""
        self.write('.agents/bootstrap.sh', text.format(self.ran), folder)
        rows = mock.patch.dict(panel_actions.ACTIONS, {'short': Action({}, ('short',), 'project', minutes)})
        rows.start()
        self.addCleanup(rows.stop)

    def set(self, where, name, value):
        patch = mock.patch.object(where, name, value)
        patch.start()
        self.addCleanup(patch.stop)

    def alive(self, name):
        try:
            os.kill(int((self.ran / name).read_text()), 0)
        except ProcessLookupError:
            return False
        return True


class LimitTests(RunTest):
    def test_r4_a_command_with_no_end_is_interrupted_restores_and_the_next_project_goes_on(self):
        self.write('.agents/lib/activity.py', '')
        self.addCleanup(signal.signal, signal.SIGINT, signal.signal(signal.SIGINT, signal.SIG_IGN))  # as a shell leaves it for what it puts behind
        other = self.other()
        self.listed(self.project, other)
        self.does(RESTORES)
        short, then = self.confirm('short')['code'], self.confirm('try', project=str(other))['code']
        self.accept(short, then)
        self.assertEqual((self.end(then)['state'], self.end(short)), ('pass', {'state': 'limit', 'why': None, 'output': 'restored\n'}))
        self.assertEqual([one['result'] for one in self.log(1)], ['fail'])

    def test_r4_what_does_not_end_after_that_is_killed_with_all_its_group(self):
        self.set(panel_actions, 'GRACE', 0.5)
        self.does(IGNORES)
        self.assertEqual(self.act('short')['state'], 'limit')
        self.assertEqual((self.alive('pid'), self.alive('child')), (False, False))

    def test_r19_a_command_that_ends_well_when_it_is_interrupted_was_done(self):
        self.does('trap "echo whole; exit 0" INT; while :; do sleep 0.05; done')
        self.assertEqual(self.act('short'), {'state': 'pass', 'why': None, 'output': 'whole\n'})

    def test_r4_what_the_command_began_has_that_time_too(self):
        self.does(LEAVES)
        self.assertEqual(self.act('short'), {'state': 'limit', 'why': None, 'output': 'later\n'})

    def test_r1_the_limit_is_of_each_row_and_is_shown(self):
        self.does('exit 0', minutes=7)
        self.assertEqual((self.confirm('short')['minutes'], self.confirm('try')['minutes']), (7, 15))
        self.assertGreaterEqual(panel_actions.GRACE, 60)

    def test_r19_what_a_command_prints_has_a_limit_on_the_disk_and_its_end_is_kept(self):
        self.set(panel_actions, 'MOST', 1000000)
        self.does('for n in 1 2 3; do head -c 3000000 /dev/zero | tr "\\0" x; sleep 0.3; done\n'
                  'echo; python3 -c "import os; print(os.fstat(1).st_size)"; echo the end', minutes=1)
        said = self.act('short')['output']
        size, end = said.splitlines()[-2:]
        self.assertEqual((said[:6], end), ('[...]\n', 'the end'))
        self.assertLess(int(size), 1100000)
        self.assertLess(len(said), panel_actions.OUTPUT + 11)


class KnownTests(RunTest):
    def actions(self, server=None):
        return (server or self.server).actions.told()

    def test_r4_to_run_answers_at_once_and_the_data_says_how_it_goes(self):
        began = time.time()
        code = self.begin()
        self.assertLess(time.time() - began, 5)
        [said] = self.actions()
        os.kill(said['pid'], 0)
        self.assertEqual(said, {'id': code, 'action': 'slow', 'project': str(self.project), 'feature': None, 'state': 'running', 'why': None,
                                'since': said['since'], 'seconds': None, 'pid': said['pid'], 'open': []})
        self.assertAlmostEqual(said['since'], began, delta=5)
        [there] = self.second().actions.told()
        self.assertEqual(there, dict(said, pid=there['pid']))
        self.go()
        self.end(code)
        [said] = self.actions()
        self.assertEqual((said['state'], said['seconds'] < 20), ('pass', True))
        self.assertIn('bootstrap.sh slow', self.told(code)['command'])
        self.assertIsNone(self.told('x'))

    def test_r19_only_the_newest_that_ended_are_kept_and_none_runs_again(self):
        self.set(panel_actions, 'KEPT', 3)
        codes = [self.confirm('say', who=str(number), words='x')['code'] for number in range(5)]
        for code in codes:
            self.accept(code)
            self.end(code)
        self.assertEqual([one['id'] for one in self.actions()], codes[2:])
        self.refused('code', {'codes': codes[:1]})

    def test_r3_when_the_process_that_runs_it_is_killed_the_command_goes_on_and_keeps_its_turn(self):
        other = self.other()
        self.listed(self.project, other)
        code, before = self.begin(), self.confirm('slow')['code']
        self.server.actions.left[-1].kill()
        then = self.confirm('try', project=str(other))['code']
        self.accept(then)
        self.assertEqual(self.end(then)['state'], 'pass')
        self.assertEqual((self.told(code)['state'], len(self.actions())), ('running', 2))
        self.skipped('busy', self.confirm('try')['code'])
        self.go()
        self.until('ended')
        self.assertEqual(self.end(code), {'state': 'lost', 'why': None, 'output': None})
        self.skipped('done', before)
        self.assertEqual(self.act('try')['state'], 'pass')

    def test_r3_what_the_command_left_running_does_not_keep_the_turn(self):
        self.does('sleep 5 & echo "$!" > {0}/child; echo done', minutes=1)
        self.assertEqual(self.act('short'), {'state': 'pass', 'why': None, 'output': 'done\n'})
        self.assertEqual(self.act('short')['state'], 'pass')
        self.assertTrue(self.alive('child'), 'and it goes on')

    def test_r3_a_turn_that_says_nothing_known_is_free(self):
        self.act('try')
        [turn] = (self.root / 'home/settings/smff/turns').iterdir()
        for text in ('', '{', '[]', '{"running": 5, "ended": {}}', '{"running": null, "ended": {"x": "y"}}', '\x00' * 50):
            turn.write_text(text)
            self.assertEqual(panel_run.running(), [])
            self.assertEqual(self.act('try')['state'], 'pass', text)


class TogetherTests(RunTest):
    def test_r4_one_that_fails_or_finds_its_project_busy_stops_no_other(self):
        folders = [self.other(name) for name in ('one', 'two', 'three')]
        self.listed(*folders)
        self.write('.agents/bootstrap.sh', 'exit 3', folders[0])
        turn = panel_run.take(str(folders[1]), panel_run.place(str(folders[1])), 'x', 1)
        self.addCleanup(os.close, turn)
        codes = [self.confirm('try', project=str(folder))['code'] for folder in folders]
        self.assertEqual({one['state'] for one in self.accept(*codes)} - {'waiting', 'running'}, set())
        self.assertEqual([(said['state'], said['why']) for said in map(self.end, codes)], [('fail', None), ('refused', 'busy'), ('pass', None)])
        self.assertEqual(self.times(), ['try'])

    def test_r4_one_that_waits_long_does_not_expire(self):
        other = self.other()
        self.listed(self.project, other)
        codes = [self.confirm('slow')['code'], self.confirm('try', project=str(other))['code']]
        self.accept(*codes)
        self.until('began')
        later = time.time() + 3000
        with mock.patch.object(panel_actions.time, 'time', return_value=later):
            self.go()
            while self.server.actions.told()[-1]['state'] in ('waiting', 'running'):
                time.sleep(0.02)
        self.assertEqual(self.told(codes[1])['state'], 'pass')

    def test_r4_a_project_that_waits_for_another_is_free_until_then(self):
        other, second = self.other(), self.second()
        self.listed(self.project, other)
        self.begin()
        then = self.confirm('try', project=str(other))['code']
        self.accept(then)
        time.sleep(0.2)
        code = self.confirm('fail', second, project=str(other))['code']
        self.accept(code, server=second)
        self.assertEqual((self.end(code, second)['state'], self.told(then)['state']), ('fail', 'waiting'))


class AsItWasTests(RunTest):
    def test_r1_the_same_thing_confirmed_before_the_other_ended_is_not_done_again(self):
        second = self.second()
        early = self.confirm('slow', second)['code']
        self.begin()
        waiting, there = self.confirm('slow')['code'], self.confirm('slow', second)['code']
        other = self.confirm('say', who='Ana', words='x')['code']
        self.accept(waiting)
        self.go()
        self.assertEqual(self.end(waiting)['why'], 'done')
        self.skipped('done', there, second)
        self.accept(other)
        self.assertEqual(self.end(other)['state'], 'pass', 'another thing is still confirmed')
        self.skipped('done', early, second)
        self.assertEqual((self.act('slow')['state'], self.times()), ('pass', ['slow', 'say', 'slow']))

    def test_r3_a_project_that_is_no_longer_in_the_list_or_is_another_folder_runs_nothing(self):
        other, third = self.other(), self.other('third')
        self.listed(self.project, other)
        code = self.confirm('try', project=str(other))['code']
        self.listed(self.project)
        self.skipped('gone', code)
        self.listed(self.project, other)
        linked, replaced = self.confirm('try', project=str(other))['code'], self.confirm('fail', project=str(other))['code']
        other.rename(self.root / 'old')
        other.symlink_to(third)
        self.skipped('gone', linked)
        other.unlink()
        third.rename(other)
        self.skipped('gone', replaced)

    def test_r3_with_a_full_disk_nothing_runs(self):
        code = self.confirm('say', who='Ana', words='x' * 9000)['code']
        then = self.confirm('try')['code']
        limits = resource.getrlimit(resource.RLIMIT_FSIZE)
        resource.setrlimit(resource.RLIMIT_FSIZE, (3000, limits[1]))
        try:
            self.accept(code, then)
            self.assertEqual(self.end(code), {'state': 'refused', 'why': 'system', 'output': None})
            self.assertEqual((self.end(then)['state'], self.times()), ('pass', ['try']), 'and the turn is free at once')
        finally:
            resource.setrlimit(resource.RLIMIT_FSIZE, limits)

    def test_r3_an_error_of_the_panel_is_a_refusal_and_the_next_one_goes_on(self):
        codes = [self.confirm('try')['code'], self.confirm('fail')['code']]
        whole, lost = panel_actions.subprocess.Popen, [OSError('no')]

        def begin(words, **more):
            if panel_run.__file__ in words and lost:  # what asks whether it can begin is another process
                raise lost.pop()
            return whole(words, **more)
        with mock.patch.object(panel_actions.subprocess, 'Popen', begin):
            self.accept(*codes)
            self.assertEqual([(said['state'], said['why']) for said in map(self.end, codes)], [('refused', 'system'), ('fail', None)])
        self.server.actions.stop()  # and the thread that ran them ended
        self.server.actions.stopped, code = False, self.confirm('try')['code']
        with mock.patch.object(panel_actions.threading, 'Thread', side_effect=RuntimeError('no')):
            answer = self.server.actions.answer({'codes': [code]})
        self.assertEqual((answer, len(self.server.actions.told())), ((409, {'why': 'system'}), 2))
        self.accept(code)
        self.assertEqual(self.end(code)['state'], 'pass')


if __name__ == '__main__':
    main()
