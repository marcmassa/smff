"""The list of projects of the panel (.agents/lib/panel_list.py), and what stops a project from leaving it (.agents/lib/panel_add.py)."""
import errno
import fcntl
import io
import json
import os
import subprocess
import sys
import time
import unicodedata
from unittest import main, mock

from panel_support import PanelTest, picture

import git_state  # noqa: E402
import panel  # noqa: E402
import panel_add  # noqa: E402
import panel_list  # noqa: E402


class ListTest(PanelTest):
    def setUp(self):
        super().setUp()
        self.home = self.root / 'home'
        self.home.mkdir()
        self.at(self.home)
        self.shop, self.api = self.home / 'code/shop', self.root / 'srv/api'
        for folder in (self.shop, self.api):
            self.manifest(folder)

    def at(self, home):
        there = mock.patch.dict(os.environ, {'HOME': str(home), 'XDG_CONFIG_HOME': str(home / 'settings')})
        there.start()
        self.addCleanup(there.stop)

    def kept(self):
        return json.loads((self.home / 'settings/smff/panel.json').read_text(encoding='utf-8'))

    def write_list(self, text):
        return self.write('settings/smff/panel.json', text, self.home)


class ListTests(ListTest):
    def test_r3_without_a_list_it_is_the_project_it_started_from_and_with_one_the_list(self):
        self.assertEqual(panel_list.projects(self.project), [str(self.project)])
        panel_list.add([str(self.shop), str(self.api), str(self.shop) + '/'])
        self.assertEqual(self.kept(), {'version': 1, 'projects': ['~/code/shop', str(self.api)]})
        self.assertEqual(panel_list.projects(self.project), [str(self.shop), str(self.api)])
        before = self.kept()
        panel_list.add([str(self.shop)])
        self.assertEqual(self.kept(), before, 'once')
        self.assertEqual(panel_list.remove([str(self.shop), str(self.api)]), [])
        self.assertEqual(panel_list.projects(self.project), [str(self.project)])

    def test_r2_the_same_list_serves_in_another_home_and_a_project_that_is_not_there_is_absent(self):
        panel_list.add([str(self.shop)])
        other = self.root / 'other'
        self.write('settings/smff/panel.json', json.dumps(self.kept()), other)
        self.manifest(other / 'code/shop')
        self.at(other)
        self.assertEqual(panel_list.projects(self.project), [str(other / 'code/shop')])
        self.write('settings/smff/panel.json', '{"version": 1, "projects": ["~/gone"]}', other)
        self.assertEqual(panel_list.projects(self.project), [str(other / 'gone')])
        self.assertEqual(self.codes(self.read(other / 'gone')), ['absent'])
        self.assertEqual(panel_list.remove([str(other / 'gone')]), [], 'one that is gone can be taken out')

    def test_r3_all_the_folders_of_an_order_or_none(self):
        panel_list.add([str(self.shop)])
        before = picture(self.home)
        for work, folders in ((panel_list.add, [str(self.api), str(self.root)]), (panel_list.add, [str(self.root / 'gone')]),
                              (panel_list.remove, [str(self.shop), str(self.api)])):
            with self.assertRaises(ValueError):
                work(folders)
        self.assertEqual(picture(self.home), before)

    def test_r3_a_list_that_cannot_be_used_is_said_and_never_written_over(self):
        for text in ('', '{broken', '[]', '{"version": 2, "projects": []}', '{"version": 1}', '{"version": 1, "projects": ["code"]}',
                     '{"version": 1, "projects": [1]}', '{"version": 1, "projects": ["/a\\u0000"]}'):
            path = self.write_list(text)
            for work in (lambda: panel_list.projects(self.project), lambda: panel_list.add([str(self.shop)]),
                         lambda: panel_list.remove([str(self.shop)])):
                with self.assertRaisesRegex(ValueError, 'panel.json', msg=text):
                    work()
            self.assertEqual(path.read_text(encoding='utf-8'), text)

    def test_r2_a_list_that_is_a_link_stays_one(self):
        real = self.write('dotfiles/panel.json', '{"version": 1, "projects": []}', self.home)
        (self.home / 'settings/smff').mkdir(parents=True)
        (self.home / 'settings/smff/panel.json').symlink_to(real)
        panel_list.add([str(self.shop)])
        self.assertTrue((self.home / 'settings/smff/panel.json').is_symlink())
        self.assertIn('~/code/shop', real.read_text(encoding='utf-8'))
        self.assertEqual([path.name for path in real.parent.iterdir()], ['panel.json'])


class SameTests(ListTest):
    def test_projects_resolves_links_away_from_the_server_even_if_one_disk_never_answers(self):
        self.write_list(json.dumps({'version': 1, 'projects': ['/dead/web', '/alias', str(self.shop)]}))
        self.dead()
        child = 'import time; print(\'{}\', flush=True); time.sleep(60)'.format(json.dumps([1, str(self.shop), None]))
        with mock.patch.object(panel_list, 'ASK', [sys.executable, '-c', child]), mock.patch.object(panel_list, 'SECONDS', 0.6):
            began = time.monotonic()
            self.assertEqual(panel_list.projects(self.project), ['/dead/web', str(self.shop)])
            self.assertLess(time.monotonic() - began, 4)

    def test_projects_asks_the_disks_again_only_for_another_list_or_after_a_while_and_keeps_what_it_knew(self):
        alias, asked, real = self.home / 'alias', [], panel_add.apart
        alias.symlink_to(self.shop)
        answers = lambda: panel_list.projects(self.project)  # noqa: E731
        with mock.patch.object(panel_add, 'apart', lambda words, *more: asked.append(words) or real(words, *more)):
            self.write_list(json.dumps({'version': 1, 'projects': [str(alias)]}))
            self.assertEqual([answers() for _ in range(3)], [[str(self.shop)]] * 3)
            self.assertEqual(len(asked), 1)
            self.write_list(json.dumps({'version': 1, 'projects': [str(alias), str(self.api)]}))
            self.assertEqual(answers(), [str(self.shop), str(self.api)])
            self.assertEqual(len(asked), 2, 'another list')
            alias.unlink()
            alias.symlink_to(self.api)
            with mock.patch.object(panel_list, 'AGAIN', 0):
                panel_list._ASKED.clear()
                self.assertEqual(answers(), [str(self.api)])
                with mock.patch.object(panel_list, 'ASK', [sys.executable, '-c', 'pass']):
                    self.assertEqual(answers(), [str(self.api)], 'without an answer, where it led before')
            self.assertEqual(len(asked), 4, 'after a while')

    def test_projects_waits_for_a_dead_disk_once_and_not_at_each_refresh(self):
        self.write_list(json.dumps({'version': 1, 'projects': ['/dead/shop', str(self.api)]}))
        self.dead()
        with mock.patch.object(panel_list, 'ASK', [sys.executable, '-c', 'import time; time.sleep(60)']), mock.patch.object(panel_list, 'SECONDS', 0.5):
            began = time.monotonic()
            for _ in range(10):
                self.assertEqual(panel_list.projects(self.project), ['/dead/shop', str(self.api)])
            self.assertLess(time.monotonic() - began, 3)

    def dead(self):
        """Fails when the disk is asked for anything under /dead: there, it would never answer."""
        for name in ('stat', 'lstat'):
            real = getattr(os, name)
            asked = mock.patch.object(os, name, side_effect=lambda path, *more, real=real, **named: self.assertNotIn('/dead', str(path)) or real(path, *more, **named))
            asked.start()
            self.addCleanup(asked.stop)

    def test_r12_a_project_is_in_the_list_once_also_by_a_link_and_with_other_capital_letters(self):
        (self.home / 'again').symlink_to(self.shop)
        accents = self.home / 'code/Ca\u0301fe'
        self.manifest(accents)
        panel_list.add([str(self.shop), str(self.home / 'again'), str(accents)])
        whole = self.kept()['projects']
        self.assertEqual(len(whole), 2)
        others = [str(self.home / 'again'), str(self.shop) + '/.', str(self.home / 'code/SHOP'), unicodedata.normalize('NFC', str(accents)).replace('C', 'c')]
        for other in filter(os.path.exists, others):  # a disk can tell capital letters apart
            panel_list.add([other])
            self.assertEqual(self.kept()['projects'], whole, other)
        for number, other in enumerate(filter(os.path.exists, others[1:])):
            self.write_list(json.dumps({'version': 1, 'projects': whole}))
            self.assertEqual(len(panel_list.remove([other])), 1, other)

    def test_r12_two_projects_with_the_same_name_are_two(self):
        self.manifest(self.root / 'srv/shop')
        self.assertEqual(panel_list.add([str(self.shop), str(self.root / 'srv/shop')]), ['~/code/shop', str(self.root / 'srv/shop')])

    def test_r12_r21_the_disk_of_another_project_is_not_asked_nor_that_of_one_that_leaves(self):
        self.write_list('{"version": 1, "projects": ["/dead/web", "/dead/api"]}')
        self.dead()
        self.assertEqual(panel_list.add([str(self.shop)]), ['/dead/web', '/dead/api', '~/code/shop'])
        self.assertEqual(panel_list.remove(['/dead/web/']), ['/dead/api', '~/code/shop'])
        self.write_list(json.dumps({'version': 1, 'projects': ['/dead/api', str(self.api), '~/code/shop']}))
        self.assertEqual(panel_list.remove([str(self.api)]), ['/dead/api', '~/code/shop'], 'nor one with the same last name')
        with mock.patch.object(panel_add, 'ASK', [sys.executable, '-c', 'import time; print(1, end="", flush=True); time.sleep(60)']), mock.patch.object(panel_add, 'SECONDS', 0.3):
            began = time.monotonic()
            with mock.patch('sys.stderr', io.StringIO()) as said:
                self.assertEqual(panel_add.leave(['/dead/api']), ['~/code/shop'])
            self.assertIn('not known whether an order runs in /dead/api', said.getvalue())
            self.assertLess(time.monotonic() - began, 5)

    def test_r21_a_program_that_does_not_answer_is_killed(self):
        said, _, process = panel_add.apart([sys.executable, '-c', 'import time; print("[1]", flush=True); time.sleep(60)'], 3)
        self.assertEqual((said, process.wait(10)), ([[1]], -9))

    def test_r23_the_disks_are_asked_before_the_turn_of_the_list(self):
        panel_list.add([str(self.shop)])
        done = []
        with mock.patch.object(panel_list, 'same', side_effect=lambda *_: done.append('asks')), \
                mock.patch.object(panel_list, 'turn', side_effect=lambda *_: done.append('has it')):
            panel_list.add([str(self.api)])
        self.assertEqual(done, ['asks', 'has it', 'asks'])

    def test_r21_an_entry_that_the_person_wrote_with_a_link_leaves_by_what_the_page_shows(self):
        (self.home / 'again').symlink_to(self.shop)
        self.write_list('{"version": 1, "projects": ["~/again"]}')
        [shown] = panel_list.projects(self.project)
        self.assertEqual((shown, panel_list.remove([shown])), (str(self.shop), []))


class FirstTests(ListTest):
    def test_r17_the_first_one_does_not_hide_the_project_that_was_shown(self):
        for before in (None, '{"version": 1, "projects": [], "name": "Ana"}'):
            if before:
                self.write_list(before)
            self.assertEqual(panel_list.add([str(self.shop)], str(self.project)), [str(self.project), '~/code/shop'])
            self.assertEqual(self.kept().get('name'), 'Ana' if before else None)
        self.assertEqual(panel_list.add([str(self.api)], str(self.home)), [str(self.project), '~/code/shop', str(self.api)])
        self.write_list('{"version": 1, "projects": ["~/code/shop"]}')
        self.assertEqual(panel_list.add([str(self.api)], str(self.project)), ['~/code/shop', str(self.api)], 'only the first time')
        self.write_list('{"version": 1, "projects": []}')
        self.assertEqual(panel_list.add([str(self.api)], str(self.home)), [str(self.api)], 'it is no project')
        self.write_list('{"version": 1, "projects": []}')
        self.assertEqual(panel_list.add([str(self.shop)], str(self.shop)), ['~/code/shop'])


class TogetherTests(ListTest):
    def test_r23_twenty_programs_that_change_the_list_at_once_lose_nothing(self):
        folders = [self.root / 'many/p{:02}'.format(number) for number in range(20)]
        for folder in folders:
            self.manifest(folder)
        panel_list.add([str(self.shop)] + list(map(str, folders[10:])))
        begin = self.root / 'begin'
        code = ('import os, sys, time; sys.path.insert(0, sys.argv[1]); import panel_list\nwhile not os.path.exists(sys.argv[2]): time.sleep(0.001)\n'
                'getattr(panel_list, sys.argv[3])([sys.argv[4]])')
        ran = [subprocess.Popen([sys.executable, '-c', code, os.path.dirname(panel_list.__file__), str(begin), 'add' if number < 10 else 'remove', str(folder)])
               for number, folder in enumerate(folders)]
        time.sleep(1)
        begin.touch()
        for number in range(5):
            panel_list.name('Ana {}'.format(number))
        self.assertEqual([one.wait() for one in ran], [0] * 20)
        self.assertEqual((self.kept()['projects'][0], sorted(self.kept()['projects'][1:])), ('~/code/shop', list(map(str, folders[:10]))))
        self.assertEqual(self.kept()['name'], 'Ana 4')

    def test_r23_it_waits_for_another_change_and_then_fails_with_the_list_as_it_was(self):
        panel_list.add([str(self.shop)])
        before, lock = picture(self.home), os.open(str(self.home / 'settings/smff/panel.lock'), os.O_RDWR)
        self.addCleanup(os.close, lock)
        fcntl.flock(lock, fcntl.LOCK_EX)
        with mock.patch.object(panel_list, 'WAIT', 0.1):
            for work in (lambda: panel_list.add([str(self.api)]), lambda: panel_list.remove([str(self.shop)]), lambda: panel_list.name('Ana')):
                with self.assertRaisesRegex(OSError, 'as it was'):
                    work()
        self.assertEqual(picture(self.home), before)
        with mock.patch.object(fcntl, 'flock', side_effect=OSError(errno.ENOTSUP, 'no locks')):
            self.assertEqual(len(panel_list.add([str(self.api)])), 2, 'a disk without locks')


class LeaveTests(ListTest):
    def setUp(self):
        super().setUp()
        self.git('init', '-q', folder=self.shop)
        panel_list.add([str(self.shop), str(self.api)])

    def order(self, name='o-1', text=None, **more):
        process = subprocess.Popen(['sleep', '60'])
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        said = dict({'pid': process.pid, 'result': 'running', 'since': git_state.process_start(process.pid), 'feature': 'F-9', 'from': None}, **more)
        self.write('.git/smff/orders/{}/order.json'.format(name), text or json.dumps(said), self.shop)

    def leave(self, *folders, code=0):
        """What the command says; it changes nothing of the project."""
        before = picture(self.shop)
        result = self.command('python3', panel.__file__, '--root', self.project, '--remove', *folders, env=dict(os.environ), ok=False)
        self.assertEqual((result.returncode, picture(self.shop)), (code, before), result.stdout + result.stderr)
        return result.stderr

    def test_r22_a_project_with_an_order_that_runs_does_not_leave_and_the_order_is_named(self):
        self.order('o-0', '{broken')  # one that cannot be read does not hide the one that runs
        self.order('o-1')
        before = self.kept()
        said = self.leave(self.api, self.shop, code=3)
        self.assertIn('o-1', said)
        self.assertIn(str(self.shop), said)
        self.assertEqual(self.kept(), before, 'nor does the other one')

    def test_r22_an_order_that_starts_after_the_question_brings_its_project_back_to_its_place(self):
        asked, whole = [], panel_add.apart

        def apart(words, *more):
            said = whole(words, *more)
            if words[:-1] == panel_add.ASK:
                asked.append(self.kept()['projects'])
                if len(asked) == 2:
                    self.order('o-1')  # after both were asked
                    panel_list.add([str(self.project)])  # and another program adds one, and takes one out
                    panel_list.remove([str(self.root / 'third')])
            return said
        self.manifest(self.root / 'third')
        panel_list.add([str(self.root / 'third')])
        with mock.patch.object(panel_add, 'apart', apart), self.assertRaisesRegex(panel_add.Ordered, 'o-1'):
            panel_add.leave([str(self.shop), str(self.api)])
        self.assertEqual(self.kept()['projects'], ['~/code/shop', str(self.api), str(self.project)])
        self.assertEqual(asked[2:], [[str(self.project)]], 'it was asked again with the list written')

    def test_r21_r22_one_that_ended_or_whose_process_is_another_stops_nothing(self):
        self.order('o-1', result='pass')
        self.order('o-2', since='2001-01-01T00:00:00Z')
        self.assertEqual(self.leave(self.shop), '')
        self.assertEqual(self.kept()['projects'], [str(self.api)])

    def test_r22_when_it_cannot_be_known_it_leaves_and_that_is_said(self):
        self.order(text='{broken')
        self.assertIn('not known', self.leave(self.shop))
        gone = self.root / 'gone'
        self.api.rename(gone)
        self.assertIn('not known', self.leave(self.api))
        self.assertEqual(self.kept()['projects'], [])

    def test_r22_without_the_module_of_the_orders_it_is_the_same(self):
        with mock.patch.object(panel_add, 'ASK', [sys.executable, '-c', 'import sys\nfor name in ("orders", "order_record"): sys.modules[name] = None\n'
                                                  'import runpy; sys.argv = sys.argv[1:]; sys.path.insert(0, sys.argv[0].rpartition("/")[0]); runpy.run_path(sys.argv[0], run_name="__main__")',
                                                  panel_add.ASK[1]]):
            self.assertEqual(panel_add.leave([str(self.shop)]), [str(self.api)])

    def test_r13_adding_changes_nothing_of_the_project(self):
        panel_list.remove([str(self.shop)])
        before = picture(self.shop)
        panel_list.add([str(self.shop)], str(self.project))
        self.assertEqual(picture(self.shop), before)


class CommandTests(ListTest):
    def test_r3_the_command_says_what_it_did(self):
        def said(*args, code=0):
            result = self.command('python3', str(panel.__file__), '--root', str(self.project), *args, env=dict(os.environ), ok=False)
            self.assertEqual(result.returncode, code, result.stdout + result.stderr)
            return result.stdout + result.stderr
        self.assertEqual(said('--find', str(self.home)), str(self.shop) + '\n')
        self.assertIn('panel.json: 2 projects\n  {}\n  ~/code/shop\n'.format(self.project), said('--add', str(self.shop)))
        self.assertIn('[FAIL] panel: SMFF is not installed in', said('--add', str(self.home), code=1))
        self.assertIn(': 1 project\n', said('--remove', str(self.shop)))
        odd = self.home / 'code/a\u202eb\x1b[2J'
        self.manifest(odd)
        self.assertIn('  ~/code/a<U+202E>b␛[2J\n', said('--add', str(odd)))
        self.assertIn('  ~/code/a<U+202E>b␛[2J\n', said('--add', str(self.shop)))
        self.assertIn('  ~/code/a<U+202E>b␛[2J\n', said('--remove', str(self.shop)))


if __name__ == '__main__':
    main()
