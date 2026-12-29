"""The orders in the panel (.agents/lib/panel_orders.py, order_shown.py and order_follow.py): sending one, what is seen of it, stopping and
continuing it, and what the other views say of it. The agent CLIs are invented."""
import json
import os
import signal
import subprocess
import sys
import time
from unittest import main, mock

from orders_panel import FEATURE, LIB, RELEASE, PanelOrdersTest
from orders_support import CLAUDE_HELP

import order_clis  # noqa: E402
import order_new  # noqa: E402
import panel_orders  # noqa: E402

WAITS = 'begun()\n' + RELEASE
APPROVED = {'reviewer': 'Eva', 'human_confirmed': True, 'spec_digest': 'x', 'tasks_digest': 'x'}


class SendTests(PanelOrdersTest):
    def test_r13_an_order_is_seen_while_it_works_and_when_it_ends(self):
        self.does(WAITS + 'open("made.txt", "w").write("x")\nsay("**Done** \\u202e")')
        name = self.send(may='write', feature=self.data()['projects'][0]['features'][0]['key'])
        [seen] = self.orders()
        self.assertEqual((seen['id'], seen['state'], seen['may'], seen['minutes'], seen['title'], seen['feature']),
                         (name, 'running', 'write', 5, 'Look at it.', 'F-1'))
        self.assertEqual(self.one(name)['reply'], None)
        self.go()
        self.ended(name)
        said = self.one(name)
        self.assertEqual((said['state'], said['files'], said['text']), ('pass', ['made.txt'], 'Look at it.\nAll of it.'))
        self.assertTrue(said['reply'].startswith('**Done**'))
        self.assertNotIn('\u202e', said['reply'])
        [line] = self.lines()
        self.assertEqual((line['action'], line['result'], line['feature']), ('order', 'pass', 'F-1'))
        self.assertNotIn('Look at it', json.dumps(line))

    def works(self):
        name = self.send()
        self.wait(lambda: (self.ran / 'began').exists())
        return name, self.pids()

    def go(self):
        (self.ran / 'go').write_text('')

    def test_r3_what_is_confirmed_is_what_runs_and_the_text_is_apart(self):
        said = self.confirm(minutes='7')
        self.assertIn('--minutes=7 --until-closed=3 --json', said['command'])
        self.assertNotIn('--feature', said['command'])
        self.assertNotIn('Look', said['command'])
        self.assertEqual((said['text'], said['minutes']), ('Look at it.\nAll of it.', 7))
        self.assertEqual(self.calls(), [])
        self.assertEqual(self.orders(), [])

    def test_r13_what_cannot_begin_says_why_before_it_is_confirmed(self):
        for why, given in (('minutes', {'minutes': '0'}), ('minutes', {'minutes': '9999'}), ('minutes', {'minutes': 'nan'}), ('name', {'cli': 'gemini'}),
                           ('name', {'folder': str(self.root)}), ('name', {'feature': 'F-9'})):
            self.assertEqual(self.confirm(code=409, **given), {'why': why}, given)
        self.cli('codex', 'Usage: codex')
        said = self.data('/orders')['clis']
        self.assertEqual((said['claude']['why'], said['codex']['why'], bool(said['codex']['lacks'])), (None, 'old', True))
        self.assertEqual(self.confirm(code=409, cli='codex'), {'why': 'cli'})
        (self.bin / 'codex').unlink()
        self.assertEqual(self.data('/orders')['clis']['codex']['why'], 'absent')

    def test_r17_without_the_option_that_leaves_out_the_settings_there_is_no_new_feature(self):
        self.cli('claude', CLAUDE_HELP.replace('--setting-sources', '--other-sources'))
        said = self.data('/orders')['clis']
        self.assertEqual((said['claude'], said['codex']['may']), ({'why': None, 'may': ['write'], 'lacks': ['--setting-sources user']}, ['read', 'write', 'new']))
        self.assertEqual(self.confirm('order-new', code=409), {'why': 'cli'})
        self.confirm('order-new', cli='codex')
        self.confirm(may='write')

    def test_r17_nor_is_one_continued_that_writes(self):
        new, task = self.send('order-new'), None
        self.ended(new)
        task = self.send(may='write')
        self.ended(task)
        self.cli('claude', CLAUDE_HELP.replace('--setting-sources', '--other-sources'))
        self.data('/orders')
        self.assertEqual(self.confirm('order-more', code=409, order=new, may='write'), {'why': 'cli'})
        self.confirm('order-more', order=task, may='write')

    def test_r16_one_that_still_runs_is_not_continued(self):
        self.does(WAITS + 'say()')
        name, _ = self.works()
        self.assertEqual(self.confirm('order-more', code=409, order=name), {'why': 'session'})
        self.go()

    def test_r13_two_orders_do_not_share_a_folder_and_one_takes_no_turn(self):
        self.does(WAITS + 'say()')
        self.git('worktree', 'add', '-q', '-b', 'side', str(self.root / 'side'))
        self.data()
        self.send()
        self.assertEqual(self.confirm(code=409), {'why': 'order'})
        self.send(folder=str(self.root / 'side'))
        self.assertEqual([one['state'] for one in self.orders()], ['running', 'running'])
        self.assertEqual({one['folder'] for one in self.orders()}, {str(self.shop), str(self.root / 'side')})
        self.go()

    def test_r16_one_that_ended_is_continued_with_another_permission(self):
        name = self.send()
        self.ended(name)
        again = self.send('order-more', order=name, may='write', text='Do it then.')
        self.ended(again)
        [last, first] = self.orders()
        self.assertEqual((last['continues'], last['may'], last['session']), (name, 'write', first['session']))
        self.assertIn('--resume', self.calls()[-1]['words'])
        self.assertEqual(self.calls()[-1]['text'], 'Do it then.')

    def test_r13_what_was_free_when_it_was_confirmed_is_looked_at_again_when_it_runs(self):
        self.does(WAITS + 'say()')
        late = self.confirm()['code']
        self.send()
        self.ask('/act', {'codes': [late]})
        self.wait(lambda: self.data('/action?id=' + late)['state'] not in ('waiting', 'running'))
        said = self.data('/action?id=' + late)
        self.assertEqual((said['state'], said['why']), ('refused', 'order'))
        self.go()

    def test_r13_an_update_that_did_not_end_refuses_one_that_writes_and_an_open_session_is_told(self):
        with mock.patch.object(panel_orders, 'open_in', return_value=[{'what': 'unfinished', 'who': 'x', 'since': None}]):
            self.assertEqual(self.confirm(code=409, may='write'), {'why': 'unfinished'})
            self.assertEqual(self.confirm()['open'], [], 'to read it does not matter')
        session = {'what': 'session', 'who': 'codex', 'since': 1}
        with mock.patch.object(panel_orders, 'open_in', return_value=[session]):
            self.assertEqual(self.confirm(may='write')['open'], [session])

    def test_r3_what_cannot_be_seen_has_its_number_and_is_counted(self):
        said = self.confirm(text='Pay\u200b\u202e it.\n\tNow.')
        self.assertEqual((said['text'], said['hidden']), ('Pay<U+200B><U+202E> it.\n\tNow.', 2))
        self.assertEqual(self.confirm()['hidden'], 0)

    def test_r3_emoji_and_spaces_that_break_no_line_are_no_hidden_characters(self):
        flag = '\U0001f3f4' + ''.join(chr(0xe0000 + ord(one)) for one in 'gbsct') + '\U000e007f'
        fine = 'Hi \u2764\ufe0f \u26a0\ufe0f 1\ufe0f\u20e3 \U0001f469\U0001f3fd\u200d\U0001f4bb \u2764\ufe0f\u200d\U0001f525 {} 10\xa0km 5\u202f%'.format(flag)
        said = self.confirm(text=fine)
        self.assertEqual((said['text'], said['hidden']), (fine, 0))
        hides = flag[0] + ''.join(chr(0xe0000 + ord(one)) for one in 'obey') + '\U000e007f'
        for text, many in (('a\ufe0f', 1), ('\u2764\ufe0f\ufe0f', 1), ('a\u200db', 1), ('\u2764\u200d', 1), ('\u2764\u200db', 1), (hides, 5), (flag[1:], 6), ('1\ufe0f', 1), ('\u2009x', 1)):
            said = self.confirm(text='x' + text + 'x')
            self.assertEqual((said['hidden'], said['text'].count('<U+')), (many, many), ascii(text))
        name = self.send(text=fine)
        self.ended(name)
        self.assertEqual((self.one(name)['text'], self.orders()[0]['title']), (fine, fine))

    def test_r15_stopping_ends_what_it_started_and_leaves_its_line(self):
        self.does(WAITS + 'say()')
        name, pids = self.works()
        self.assertEqual(self.act('order-stop', order=name)['state'], 'pass')
        self.dead(pids)
        self.assertEqual(self.orders()[0]['state'], 'stopped')
        self.assertEqual({(one['action'], one['result']) for one in self.lines(most=2)}, {('order', 'fail'), ('order-stop', 'pass')})
        self.assertEqual(self.confirm('order-stop', code=409, order=name), {'why': 'over'})

    def test_r13_one_that_never_began_says_why(self):
        code = self.confirm(text='/clear')['code']
        self.ask('/act', {'codes': [code]})
        self.wait(lambda: self.data('/action?id=' + code)['state'] == 'fail')
        self.assertIn('/', self.data('/action?id=' + code)['output'])
        self.assertEqual(self.orders(), [])

    def test_r15_closing_the_panel_stops_its_orders(self):
        self.does(WAITS + 'say()')
        name, pids = self.works()
        self.close(self.server)
        self.assertEqual(self.alive(*pids), [])
        self.assertEqual(self.record(name)['result'], 'stopped')
        self.assertTrue(self.orders()[0]['panel'])
        self.assertEqual(self.lines()[0]['result'], 'fail')
        said = self.act()
        self.assertEqual((said['state'], said['why']), ('refused', 'closing'))

    def test_r15_a_panel_that_is_killed_leaves_no_order_running(self):
        self.does(WAITS + 'say()')
        code = ('import sys, threading, time\nsys.path.insert(0, {!r})\nimport panel\nserver = panel.Server(0, {!r})\nserver.projects.data()\nroot = {!r}\n'
                'code = server.actions.confirm(dict(action="order", project=root, cli="claude", may="read", folder=root, minutes="5", feature="", text="Go."))["code"]\n'
                'server.actions.run([code])\nprint("on", flush=True)\ntime.sleep(60)').format(str(LIB), str(self.shop), str(self.shop))
        panel = subprocess.Popen([sys.executable, '-c', code], stdout=subprocess.PIPE)
        self.addCleanup(panel.wait)
        self.addCleanup(panel.kill)
        self.addCleanup(panel.stdout.close)
        self.assertEqual(panel.stdout.readline(), b'on\n')
        self.wait(lambda: (self.ran / 'began').exists())
        pids = self.pids()
        panel.send_signal(signal.SIGKILL)
        self.dead(pids, 40)
        self.wait(lambda: self.orders()[0]['state'] == 'stopped')
        self.assertEqual([one['action'] for one in self.lines()], ['order'])


class SeenTests(PanelOrdersTest):
    def test_r13_an_order_is_a_session_among_the_agents(self):
        self.does(WAITS + 'say()')
        name = self.send(cli='claude')
        [agent] = self.data('/agents')['projects'][0]['agents']
        self.assertEqual((agent['kind'], agent['orders'][0][1]['order'], agent['orders'][0][1]['title'], agent['working'], agent['cli'], agent['to']), ('session', name, 'Look at it.', True, 'claude-code', None))
        self.assertEqual(self.data('/agents')['projects'][0]['days'][-1], 1)
        self.assertEqual(self.data()['projects'][0]['overview']['working'], 1)
        (self.ran / 'go').write_text('')
        self.ended(name)
        [agent] = self.data('/agents')['projects'][0]['agents']
        self.assertEqual((agent['working'], agent['turns'][-1][2]), (False, 'log'))
        self.assertEqual(self.data()['projects'][0]['overview']['working'], 0)

    def test_r13_a_session_that_the_log_has_is_not_counted_twice(self):
        name = self.send(cli='claude')
        self.ended(name)
        [one] = self.orders()
        raw = {'events': [{'event': 'session started', 'session': one['session'], 'agent': 'claude-code', 'id': None, 'at': one['from']}]}
        self.assertIs(self.server.projects.worked(str(self.shop), raw), raw)
        self.assertEqual([each['event'] for each in self.server.projects.worked(str(self.shop), {'events': []})['events']], ['session started', 'turn started', 'turn finished'])

    def new(self, **more):
        entry = dict({'id': 'F-2', 'name': 'books', 'title': 'Books', 'sdd': True, 'status': 'spec_ready'}, **more)
        self.does('begun()\nimport pathlib\npathlib.Path("specs/F-2-books").mkdir(parents=True)\nfor one in ("requirements", "design", "tasks"): pathlib.Path("specs/F-2-books", one + ".md").write_text("# It\\n")\n'
                  'json.dump({}, open("feature_list.json", "w"))\nsay("Is it so?")'.format(json.dumps({'version': 1, 'features': [FEATURE, entry]}).replace('true', 'True').replace('null', 'None')))
        name = self.send('order-new')
        self.ended(name)
        return self.one(name)

    def test_r17_a_new_feature_shows_the_words_of_the_person_and_not_the_instructions(self):
        said = self.confirm('order-new')
        self.assertEqual(said['text'], order_new.whole(b'Sell books.', order_new.brief(str(self.shop))).decode())
        self.assertIn('--new-feature', said['command'])
        said = self.new()
        self.assertEqual((said['new'], said['added'], said['text'], said['title']), (True, ['F-2'], 'Sell books.', 'Sell books.'))
        self.assertEqual(said['spec']['why'], 'check')
        self.assertIn('requirements.md', said['spec']['said'][0])
        [entry] = [one for one in self.data()['projects'][0]['features'] if one['id'] == 'F-2']
        self.assertEqual(entry['status'], 'pending', 'and it asks for no approval')

    def test_r17_a_feature_that_an_order_approved_by_itself_waits_for_the_person(self):
        said = self.new(spec_approval=APPROVED)
        self.assertEqual([one['id'] for one in said['moved']], ['F-2'])
        project = self.data()['projects'][0]
        self.assertEqual([(one['kind'], one['feature']) for one in project['waiting'] if one['feature'] == 'F-2'], [('moved', 'F-2')])
        [item] = [one for one in project['features'] if one['id'] == 'F-2']
        self.assertTrue(item['approval']['stale'])

    def test_r17_so_does_one_that_an_order_for_a_task_approved(self):
        self.does('begun()\njson.dump({}, open("feature_list.json", "w"))\nsay()'.format(json.dumps({'version': 1, 'features': [dict(FEATURE, status='spec_ready', spec_approval=APPROVED)]}).replace('true', 'True')))
        name = self.send(may='write')
        self.ended(name)
        self.assertEqual([one['id'] for one in self.one(name)['moved']], ['F-1'])
        self.assertEqual([one['kind'] for one in self.data()['projects'][0]['waiting']], ['moved'])

    def test_r19_a_record_that_is_not_one_or_that_lies_breaks_nothing(self):
        name = self.send()
        self.ended(name)
        path, good = self.place(name) / 'order.json', self.record(name)
        for lie in ([], {}, dict(good, cli='<b>'), dict(good, folder=7), dict(good, pid='x', result='running'), dict(good, files=[7, 'a\u202eb'], moved=[3], more=None, new=True, spec={'ready': 1, 'why': ['x'], 'said': 7}),
                    dict(good, minutes='9', session=['x'], more='x'), *(dict(good, minutes=one, more=one) for one in (float('nan'), float('inf'), -float('inf'), 1e308, 10 ** 400, -1, True))):
            path.write_text(json.dumps(lie))
            os.utime(path, (time.time(), time.time() + len(str(lie))))
            for one in self.orders():
                self.assertNotIn('\u202e', json.dumps(one, ensure_ascii=False))
                self.assertTrue(one['minutes'] is None or 0 < one['minutes'] <= 1440, one)
                self.assertTrue(0 <= one['more'] < 10 ** 10, one)
                self.assertEqual(self.one(name)['id'], name)
            self.data(), self.data('/agents')
        self.assertEqual(self.ask('/order?project={}&id=../../x'.format(self.shop))[0], 404)

    def test_r15_one_whose_process_is_gone_was_cut(self):
        name = self.send()
        self.ended(name)
        path = self.place(name) / 'order.json'
        path.write_text(json.dumps(dict(self.record(name), result='running', to=None, why=None, pid=2 ** 22 + 7)))
        self.assertEqual([(one['state'], one['left']) for one in self.orders()], [('cut', False)])

    def test_r17_the_copy_where_it_approved_is_told_and_is_only_text(self):
        name = self.send()
        self.ended(name)
        path = self.place(name) / 'order.json'
        path.write_text(json.dumps(dict(self.record(name), moved=[{'id': 'F-1', 'status': 'done', 'folder': '/in\u202e'}, {'id': 'F-2', 'folder': 7}])))
        self.assertEqual([one['folder'] for one in self.orders()[0]['moved']], ['/in<U+202E>', '7'])

    def test_r19_a_link_among_its_texts_is_not_followed(self):
        name = self.send()
        self.ended(name)
        self.write('secret', 'A secret.', self.root)
        answer = self.place(name) / 'answer.md'
        answer.unlink()
        answer.symlink_to(self.root / 'secret')
        self.assertIsNone(self.one(name)['reply'])

    def test_r13_what_the_help_of_a_cli_lacks_is_read_without_starting_it(self):
        with mock.patch.object(order_clis, '_help', side_effect=order_clis._help) as helped:
            self.data('/orders')
            self.data('/orders')
        self.assertLessEqual(helped.call_count, 2)
        self.assertEqual(self.calls(), [])


class AnswerTests(PanelOrdersTest):
    def test_r18_the_answer_of_an_order_is_told_from_what_its_agent_left_by_itself(self):
        name = self.send()
        self.ended(name)
        for title in ('Look at it.', 'Answer of claude'):  # as the answer could be called
            self.write('more.md', '# {}\n\nMore.\n'.format(title), self.root)
            subprocess.run([sys.executable, str(LIB / 'reports.py'), '--root=' + str(self.shop), str(self.root / 'more.md')], env=dict(os.environ, SMFF_ORDER=name), check=True, capture_output=True)
        found = self.data()['projects'][0]['reports']
        self.assertEqual([one['order'] for one in found], [name] * 3)
        [own] = [one for one in found if one['own']]
        self.assertIn('It is done.', self.data('/report?id=' + own['id'])['text'])

    def report(self, **env):
        self.write('q.md', '# Which one?\n\nA or B.\n', self.root)
        subprocess.run([sys.executable, str(LIB / 'reports.py'), '--root=' + str(self.shop), '--project=' + str(self.shop), '--ask=A or B?', str(self.root / 'q.md')],
                       env=dict(os.environ, **env), check=True, capture_output=True)
        return self.data()['projects'][0]['reports'][0]

    def test_r18_a_question_of_an_order_is_answered_by_going_on_with_it_and_no_other_is(self):
        name = self.send()
        self.ended(name)
        self.report(SMFF_ORDER=name)
        self.report()
        asked = lambda: {one['order']: one['answered'] for one in self.data()['projects'][0]['reports'] if one['ask']}  # noqa: E731
        self.assertEqual(asked(), {name: False, None: False})
        self.ended(self.send('order-more', order=name))
        self.assertEqual(asked(), {name: True, None: False})

    def test_r18_an_answer_to_a_report_is_kept_and_approves_nothing(self):
        one = self.report()
        before = (self.shop / 'feature_list.json').read_bytes()
        said = self.confirm('answer', report=one['id'])
        self.assertIn('--answer=', said['command'])
        self.assertNotIn('Yes.', said['command'])
        self.assertEqual(self.act('answer', report=one['id'], text='Approved: B.')['state'], 'pass')
        self.assertTrue(self.data()['projects'][0]['reports'][0]['answered'])
        self.assertEqual(self.data('/report?id=' + one['id'])['answer'].strip(), 'Approved: B.')
        self.assertEqual((self.shop / 'feature_list.json').read_bytes(), before)
        self.assertEqual(self.confirm('answer', code=409, report=one['id']), {'why': 'answered'})
        self.assertEqual(self.confirm('answer', code=409, report='nothing'), {'why': 'name'})


if __name__ == '__main__':
    main()
