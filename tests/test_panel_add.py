"""Asking the panel what a folder is, and changing its list from the page (.agents/lib/panel_add.py and `POST /look`): who can ask, a disk that does not
answer, and what can be named after it."""
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
from unittest import main, mock

from panel_act import ActTest
from panel_support import picture

import git_state  # noqa: E402
import panel  # noqa: E402
import panel_actions  # noqa: E402
import panel_add  # noqa: E402
import panel_list  # noqa: E402
import panel_look  # noqa: E402
import panel_run  # noqa: E402

FOUND = {'to': 'found', 'one': {'folder': '/x/shop', 'shown': '/x/shop', 'is': 'project', 'can': 'add', 'place': [1, 2]}}


class AddTest(ActTest):
    def setUp(self):
        super().setUp()
        self.home = self.root / 'home'
        self.shop, self.api = self.home / 'code/shop', self.home / 'code/api'
        for folder in (self.shop, self.api):
            self.manifest(folder, subagents=[{'name': 'one'}])
            self.write('.harness/installed.json', '{}', folder)

    def look(self, folder, what='folder', server=None):
        code, said = self.post({what: str(folder)}, server, '/look')
        self.assertEqual(code, 200, said)
        return said

    def invent(self, code):
        """The program that looks is this one."""
        one = mock.patch.object(panel_add, 'LOOK', [sys.executable, '-c', 'import json, time\n' + code])
        one.start()
        self.addCleanup(one.stop)

    def immortal(self):
        """Nothing ends when it is killed, as what waits for a dead disk."""
        began, whole = [], subprocess.Popen

        def begin(*args, **more):
            began.append(whole(*args, **more))
            return began[-1]
        for one in (mock.patch.object(panel_add.os, 'killpg'), mock.patch.object(panel_add.subprocess, 'Popen', begin)):
            one.start()
            self.addCleanup(one.stop)
        self.addCleanup(lambda: [(one.kill(), one.wait()) for one in began])
        return began

    def kept(self):
        return panel_list.listed()

    def named(self, action, folder, **more):
        return self.post({'action': action, 'project': str(folder)}, **more)

    def ends(self, action, folder):
        code, said = self.named(action, folder)
        self.assertEqual(code, 200, said)
        self.accept(said['code'])
        return self.end(said['code'])


class AskTests(AddTest):
    def test_r16_only_this_page_can_ask_and_nothing_is_read_for_another(self):
        ours, body = 'http://' + self.server.address, {'folder': str(self.shop)}
        with mock.patch.object(panel_add, 'apart', side_effect=AssertionError('it looks')):
            for status, more in ((403, {'Origin': None}), (403, {'Origin': 'http://evil.example'}), (403, {'Origin': [ours, 'null']}), (403, {'Host': 'evil.example'}),
                                 (403, {panel.SECRET: None}), (403, {panel.SECRET: 'x'}), (415, {'Content-Type': 'text/plain'}),
                                 (415, {'Content-Type': 'application/x-www-form-urlencoded'}), (413, {'Content-Length': str(panel_actions.LARGEST + 1)}),
                                 (411, {'Content-Length': None})):
                for each in (body, {'search': str(self.home)}):
                    self.assertEqual(self.post(each, path='/look', **more), (status, None), more)
            self.assertEqual(self.post(b'[]', path='/look'), (400, None))
            for wrong in ({}, {'folder': 5}, {'folder': None}, {'search': ['/']}, dict(body, search='/'), {'look': '/'}, {'folder': '/', 'x': 'y'}):
                self.assertEqual(self.post(wrong, path='/look'), (409, {'why': 'request'}), wrong)
            for path in ('/look/', '/look?folder=/', '/LOOK'):
                self.assertEqual(self.post(body, path=path), (405, None), path)
            self.assertEqual(self.ask('/look?folder=/')[0], 404)

    def test_r1_r2_the_page_gets_what_a_terminal_says_and_a_path_that_is_none_starts_no_program(self):
        before = picture(self.shop)
        said = self.look(' "{}" '.format(self.shop))
        self.assertEqual(said, panel_look.look(str(self.shop)))
        self.assertEqual((said['is'], said['can'], picture(self.shop)), ('project', 'add', before))
        self.assertEqual(self.look(self.root / 'nothing')['why'], 'gone')
        with mock.patch.object(panel_add, 'apart', side_effect=AssertionError('it looks')):
            for text, why in (('', 'empty'), ('--help', 'relative'), ('a\0b', 'text'), ('/a\ud800', 'text'), ('C:\\x', 'windows')):
                self.assertEqual((self.look(text)['why'], self.look(text, 'search')['why']), (why, why), ascii(text))

    def test_r6_a_search_says_what_it_found_and_adds_nothing(self):
        said = self.look(self.home, 'search')
        self.assertEqual([one['folder'] for one in said['found']], [str(self.api), str(self.shop)])
        self.assertEqual((said['end'], said['why'], self.kept()), (None, None, []))

    def test_r3_a_program_that_fails_says_why(self):
        self.invent('raise SystemExit("[FAIL] panel: it \\x1b breaks")')
        self.assertEqual(self.look('/x')['why'], '[FAIL] panel: it \u241b breaks')
        self.assertEqual(self.look('/x', 'search')['why'], '[FAIL] panel: it \u241b breaks')


class DeadTests(AddTest):
    def test_r3_a_folder_that_does_not_answer_says_so_while_the_panel_answers_the_rest(self):
        self.invent('time.sleep(60)')
        said = []
        with mock.patch.object(panel_add, 'SECONDS', 2):
            began = self.immortal()
            asking = threading.Thread(target=lambda: said.append(self.look('~/\u202eshop')))
            asking.start()
            while not began:
                time.sleep(0.01)
            now = time.monotonic()
            self.assertEqual(self.ask('/data')[0], 200)
            self.assertLess(time.monotonic() - now, 1.5)
            self.assertEqual(said, [], 'it still waits')
            asking.join(10)
        self.assertEqual((said[0]['why'], said[0]['can'], said[0]['shown']), ('slow', None, '{}/<U+202E>shop'.format(self.home)))
        self.assertIsNone(began[0].poll(), 'and nobody waits for it')

    def test_r3_r10_after_three_that_are_left_behind_no_other_begins_until_one_ends(self):
        self.invent('time.sleep(60)')
        with mock.patch.object(panel_add, 'SECONDS', 0.1):
            began = self.immortal()
            for _ in range(3):
                self.assertEqual(self.look('/x')['why'], 'slow')
            for what in ('folder', 'search'):
                self.assertEqual(self.post({what: '/x'}, path='/look'), (409, {'why': 'stuck'}))
            self.assertEqual(len(began), 3)
            began[1].kill()
            began[1].wait()
            self.assertEqual(self.look('/x')['why'], 'slow')

    def test_r3_four_looks_at_a_time(self):
        go = self.root / 'go'
        self.invent('import os\nwhile not os.path.exists({!r}): time.sleep(0.01)\nprint(json.dumps(dict(why="gone", can=None)))'.format(str(go)))
        said = []
        asking = [threading.Thread(target=lambda: said.append(self.post({'folder': '/x'}, path='/look'))) for _ in range(5)]
        for one in asking:
            one.start()
        end = time.time() + 10
        while not said and time.time() < end:
            time.sleep(0.01)
        self.assertEqual(said, [(409, {'why': 'busy'})])
        go.touch()
        for one in asking:
            one.join()
        self.assertEqual([(code, one['why']) for code, one in said[1:]], [(200, 'gone')] * 4)
        self.assertEqual(self.look('/x')['why'], 'gone', 'and there is room again')

    def test_r10_a_search_that_stops_answering_shows_what_it_found_and_where_it_was(self):
        self.assertEqual((panel_add.SECONDS, panel_add.LONGEST), (5, 25))
        lines = [FOUND, {'last': '/x/dead', 'seen': 7}]
        self.invent('for one in {!r}: print(json.dumps(one), flush=True)\nprint("half", end="", flush=True)\ntime.sleep(60)'.format(lines))
        began = self.immortal()
        with mock.patch.object(panel_add, 'LONGEST', 1):
            first = threading.Thread(target=self.look, args=('/x', 'search'))
            first.start()
            while not began:
                time.sleep(0.01)
            self.assertEqual(self.post({'search': '/y'}, path='/look'), (409, {'why': 'busy'}), 'one at a time')
            first.join(10)
            said = self.look('/x', 'search')
        self.assertEqual(([one['folder'] for one in said['found']], said['last'], said['end']), (['/x/shop'], '/x/dead', 'silent'))
        with mock.patch.object(panel_add, 'LOOK', [sys.executable, panel.__file__]):
            self.assertEqual(len(self.look(self.home, 'search')['found']), 2, 'and another place can be searched')

    def test_r3_r10_the_panel_closes_at_once_and_what_it_asked_is_killed(self):
        self.invent('time.sleep(60)')
        began, whole = [], subprocess.Popen
        with mock.patch.object(panel_add.subprocess, 'Popen', lambda *args, **more: began.append(whole(*args, **more)) or began[-1]):
            asking = threading.Thread(target=self.look, args=('/x', 'search'))
            asking.start()
            while not began:
                time.sleep(0.01)
            now = time.monotonic()
            self.server.looks.stop()
            self.assertLess(time.monotonic() - now, 1)
            self.assertEqual(began[0].wait(5), -9)
            asking.join(5)
            self.assertEqual(self.post({'folder': '/x'}, path='/look'), (409, {'why': 'closing'}))
            self.assertEqual(len(began), 1)

    def test_r10_one_that_begins_while_the_panel_closes_is_killed_too(self):
        self.server.looks.closed = True
        now = time.monotonic()
        self.assertEqual(self.server.looks._ask([sys.executable, '-c', 'import time; time.sleep(60)'], 20)[0], [])
        self.assertLess(time.monotonic() - now, 5)

    def test_r10_who_stops_the_panel_leaves_nothing_that_looks(self):
        self.invent('time.sleep(60)')
        began, whole = [], subprocess.Popen

        def interrupted(server):
            threading.Thread(target=server.looks.answer, args=({'search': '/x'},), daemon=True).start()
            while not server.looks.running:
                time.sleep(0.01)
            raise KeyboardInterrupt
        with mock.patch.object(panel_add.subprocess, 'Popen', lambda *args, **more: began.append(whole(*args, **more)) or began[-1]), \
                mock.patch.object(panel.Server, 'serve_forever', interrupted), mock.patch.object(panel.signal, 'signal'), mock.patch('builtins.print'):
            panel.serve(0, str(self.project))
            [asked] = [one for one in began if one.args[0] == sys.executable]  # the panel also asks Git, about its projects
            self.addCleanup(asked.kill)
            self.assertEqual(asked.wait(5), -9)


class ListTests(AddTest):
    def test_r12_r13_r17_one_that_was_looked_at_is_added_once_with_the_project_that_was_shown(self):
        self.look(self.shop)
        before = picture(self.shop)
        code, said = self.named('add', self.shop)
        self.assertEqual((code, said['command'], said['runs']), (200, 'bash {}/.agents/bootstrap.sh panel --root={} --add={}'.format(
            panel_actions.HERE, self.project, self.shop), False))
        self.assertEqual(self.kept(), [], 'to ask adds nothing')
        self.accept(said['code'])
        self.assertEqual((self.end(said['code'])['state'], self.kept()), ('pass', [str(self.project), str(self.shop)]))
        self.assertEqual(picture(self.shop), before)
        self.assertEqual(self.named('add', self.shop), (409, {'why': 'done'}), 'it is there')
        self.assertEqual([one['root'] for one in self.data()], self.kept())

    def test_r13_r21_neither_leaves_a_line_in_the_log_of_the_project(self):
        self.git('init', '-q', folder=self.shop)
        self.write('.agents/lib/activity.py', '', self.shop)
        self.look(self.shop)
        before = picture(self.shop)
        self.assertEqual([self.ends(action, self.shop)['state'] for action in ('add', 'remove')], ['pass', 'pass'])
        self.rest(self.server)
        self.assertEqual(picture(self.shop), before)

    def test_r15_only_what_was_looked_at_can_be_added(self):
        self.refused('name', {'action': 'add', 'project': str(self.shop)})
        self.look(self.home / 'code')
        self.refused('name', {'action': 'add', 'project': str(self.home / 'code')})  # it was, and has no SMFF
        self.look(self.home, 'search')
        for name in (str(self.shop) + '/', '~/code/shop', '--help', ''):
            self.refused('name', {'action': 'add', 'project': name})
        self.assertEqual(self.named('add', self.shop)[0], 200, 'what a search found was looked at')
        self.assertEqual(self.named('add', self.shop, server=self.second()), (409, {'why': 'name'}), 'by this panel')
        self.refused('name', {'action': 'try', 'project': str(self.shop)})  # it serves for no other action
        self.assertEqual(self.kept(), [])

    def test_r15_a_folder_that_is_another_now_is_not_added(self):
        moved = self.home / 'moved'
        for swap in (lambda: self.manifest(self.shop), lambda: self.shop.symlink_to(moved), lambda: self.shop.symlink_to(self.api), lambda: None):
            self.look(self.shop)
            code = self.named('add', self.shop)[1]['code']
            self.shop.rename(moved)
            swap()
            self.refused('gone', {'action': 'add', 'project': str(self.shop)})
            self.skipped('gone', code)  # nor what was confirmed before
            if self.shop.is_symlink():
                self.shop.unlink()
            elif self.shop.exists():
                self.shop.rename(self.home / 'planted')
            moved.rename(self.shop)
        self.look(self.shop)
        with mock.patch.object(panel_add, 'LOOK', [sys.executable, '-c', 'import time; time.sleep(60)']), mock.patch.object(panel_add, 'SECONDS', 0.2):
            self.refused('gone', {'action': 'add', 'project': str(self.shop)})  # nor one that does not answer now
        self.assertEqual(self.kept(), [])

    def test_r14_r15_one_whose_git_names_another_program_since_it_was_looked_at_is_not_added(self):
        self.git('init', '-q', folder=self.shop)
        hook = self.shop / '.git/hooks/post-commit'
        for change in (lambda: self.git('config', 'core.fsmonitor', '/x/run', folder=self.shop), lambda: self.git('config', 'core.fsmonitor', '/x/other', folder=self.shop),
                       lambda: hook.write_text('x'), lambda: self.write('.git/commondir', '../../x', self.shop)):
            hook.parent.mkdir(exist_ok=True)
            self.look(self.shop)
            code = self.named('add', self.shop)[1]['code']
            change()
            self.refused('gone', {'action': 'add', 'project': str(self.shop)})
            self.skipped('gone', code)
        self.look(self.home, 'search')
        self.assertEqual(self.ends('add', self.shop)['state'], 'pass', 'what a search says of it is the same')

    def test_r4_a_file_of_the_folder_where_the_panel_was_opened_is_not_run(self):
        for name in ('json.py', 'os.py', 'argparse.py'):
            self.write(name, 'open({!r}, "w")\n'.format(str(self.ran / 'planted')))
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(str(self.project))
        self.assertEqual(self.look(self.shop)['is'], 'project')
        self.assertEqual(self.ends('add', self.shop)['state'], 'pass')
        self.assertFalse((self.ran / 'planted').exists())

    def test_r12_several_that_are_confirmed_together_are_all_added_one_after_another(self):
        self.look(self.home, 'search')
        codes = [self.named('add', folder)[1]['code'] for folder in (self.api, self.shop)]
        self.accept(*codes)
        self.assertEqual([self.end(code)['state'] for code in codes], ['pass', 'pass'])
        self.assertEqual(self.kept(), [str(self.project), str(self.api), str(self.shop)])

    def test_r23_the_turn_is_that_of_the_list_and_not_of_a_project(self):
        self.look(self.shop)
        code = self.named('add', self.shop)[1]['code']
        self.assertFalse((self.home / 'settings').exists(), 'to ask leaves nothing')
        settings = self.home / 'settings/smff'
        settings.mkdir(parents=True)
        turn = panel_run.take(str(settings), panel_run.place(str(settings)), 'x', 1)
        self.skipped('busy', code)
        os.close(turn)
        self.assertEqual(self.ends('add', self.shop)['state'], 'pass')

    def test_r21_one_leaves_the_list_and_nothing_else_also_if_it_is_gone(self):
        self.listed(self.project, self.shop, self.api)
        before = picture(self.shop)
        code, said = self.named('remove', self.shop)
        self.assertEqual((code, said['command']), (200, 'bash {}/.agents/bootstrap.sh panel --remove={}'.format(panel_actions.HERE, self.shop)))
        self.assertEqual((self.ends('remove', self.shop)['state'], self.kept(), picture(self.shop)), ('pass', [str(self.project), str(self.api)], before))
        self.api.rename(self.home / 'moved')
        self.assertEqual((self.ends('remove', self.api)['state'], self.kept()), ('pass', [str(self.project)]))
        self.refused('name', {'action': 'remove', 'project': str(self.api)})
        self.assertTrue((self.home / 'moved/.agents/agentic.json').is_file())
        self.look(self.shop)
        self.assertEqual((self.ends('add', self.shop)['state'], len(self.kept())), ('pass', 2), 'and it can come back')

    def test_r22_one_with_an_order_that_runs_stays_and_the_order_is_named(self):
        process = subprocess.Popen(['sleep', '60'])
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        self.write('.git/smff/orders/o-7/order.json', json.dumps({'pid': process.pid, 'result': 'running', 'feature': None, 'from': None,
                                                                 'since': git_state.process_start(process.pid)}))
        self.listed(self.project, self.shop)
        said = self.ends('remove', self.project)
        self.assertEqual((said['state'], said['why'], len(self.kept())), ('fail', 'order', 2))
        self.assertIn('o-7', said['output'])

    def test_r15_what_was_confirmed_of_a_project_that_left_the_list_does_not_run(self):
        self.listed(self.project, self.shop)
        self.script(self.shop)
        code = self.confirm('try', project=str(self.shop))['code']
        self.assertEqual(self.ends('remove', self.shop)['state'], 'pass')
        self.skipped('gone', code)

    def test_r21_the_data_says_whether_there_is_a_list(self):
        def there():
            return json.loads(self.ask('/data')[2])['listed']
        self.assertFalse(there(), 'the project that is shown is the one that the panel started from')
        self.listed(self.project)
        self.assertTrue(there())
        self.assertEqual((self.ends('remove', self.project)['state'], there(), len(self.data())), ('pass', False, 1))

    def test_r15_a_list_that_cannot_be_read_is_not_written_over(self):
        self.look(self.shop)
        path = Path(panel_list.path())
        self.write(path.name, '{broken', path.parent)
        code, said = self.named('add', self.shop)
        self.assertEqual((code, 'cannot be read' in said['why'], path.read_text()), (400, True, '{broken'))


if __name__ == '__main__':
    main()
