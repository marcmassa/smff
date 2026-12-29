"""What a disk that does not answer holds of a panel that creates projects (.agents/lib/panel_create.py), and by what other way something could begin or run in a
project that is being created. The agent programs are invented."""
from contextlib import suppress
import json
import os
import subprocess
import sys
import threading
import time
from unittest import main, mock

from create_support import ROOT, WORDS, write
from orders_support import OrdersTest
from panel_create_support import PanelCreateTest

import panel_actions  # noqa: E402
import panel_add  # noqa: E402
import panel_create  # noqa: E402
from panel_run import Refused  # noqa: E402

DEAD = '''import json, sys, threading, time
def tell(root):
    if 'dead' in root: time.sleep(60)
    print(json.dumps(dict(root=root, step=None if 'plain' in root else 'brief', why=None, never='plain' in root, strange=[], signed=False, order='Write', change=None)), flush=True)
for one in sys.argv[2:]: threading.Thread(target=tell, args=(one,)).start()
if sys.argv[1].startswith('--look'): time.sleep(60)
'''


class SilentTests(PanelCreateTest):
    def setUp(self):
        super().setUp()
        for name, value in (('SECONDS', 1.5), ('WAIT', 0.1)):
            one = mock.patch.object(panel_create, name, value)
            one.start()
            self.addCleanup(one.stop)
        path = write(self.root, 'dead.py', DEAD)
        one = mock.patch.object(panel_create.create, '__file__', str(path))
        one.start()
        self.addCleanup(one.stop)
        self.dead, self.alive, self.plain = str(self.root / 'dead'), str(self.root / 'alive'), str(self.root / 'plain')
        for folder in (self.dead, self.alive):
            write(folder, '.agents/agentic.json', '{"version": 1}')
        self.listing(self.plain, self.dead, self.alive)

    def immortal(self):
        """Nothing ends when it is killed, as what waits for a dead disk."""
        whole, began = subprocess.Popen, []

        def begin(words, **more):
            process = whole(words, **more)
            if str(self.root / 'dead.py') in words:
                began.append(process)
            return process
        for one in (mock.patch.object(panel_add.os, 'killpg'), mock.patch.object(panel_add.subprocess, 'Popen', begin)):
            one.start()
            self.addCleanup(one.stop)
        self.addCleanup(lambda: [(one.kill(), one.wait()) for one in began])
        return began

    def test_r12_a_project_that_does_not_answer_is_silent_and_holds_no_other(self):
        self.get('/data')
        whole = threading.Thread(target=self.get, args=('/create',))
        whole.start()
        began = time.monotonic()
        self.assertEqual(self.one(self.alive)['step'], 'brief')
        self.get('/data')
        self.assertTrue(whole.is_alive(), 'both answered meanwhile')
        self.assertLess(time.monotonic() - began, 1.5)
        whole.join()
        began = time.monotonic()
        said = {one['root']: (one['step'], one['why'], bool(one['can'])) for one in self.get('/create')['projects']}
        self.assertLess(time.monotonic() - began, 1.2, 'one that was silent is left out for a while')
        self.assertEqual(said, {self.dead: (None, 'silent', False), self.alive: ('brief', None, True)})
        for action in ('create-own', 'keep', 'start'):
            with self.assertRaisesRegex(Refused, 'unsure'):
                self.server.actions.check(action, {'project': self.dead})
        self.assertEqual(self.server.actions.check('create-own', {'project': self.alive}), [])
        self.server.actions.check('keep', {'project': self.plain})

    def test_r2_a_place_that_does_not_answer(self):
        self.assertEqual(self.get('/place?folder=/x')['why'], 'silent')
        self.assertEqual(self.confirm('create', '/x', 409, text=WORDS), {'why': 'name'})

    def test_r12_each_one_who_asks_has_three_processes_that_do_not_end_and_holds_no_other(self):
        began = self.immortal()
        asked = [threading.Thread(target=self.get, args=('/place?folder=/x{}'.format(number),)) for number in range(12)]
        for one in asked:
            one.start()
        for one in asked:
            one.join()
        self.assertEqual((len(began), self.get('/place?folder=/x')['why']), (3, 'stuck'))
        self.assertEqual(self.server.actions.check('create-own', {'project': self.alive}), [])
        self.server.actions.check('keep', {'project': self.plain})
        with mock.patch.object(self.server.create, 'running', set()):
            self.assertEqual(self.states(), {self.dead: 'silent', self.alive: 'brief'})
        self.assertEqual(self.states(), {self.dead: 'silent', self.alive: 'brief'}, 'the others are asked without it')
        self.server.create.silent[self.dead] = 0
        many = sum(one.poll() is None for one in began)
        self.assertEqual(self.states(), {self.dead: 'silent', self.alive: 'brief'})
        self.assertEqual(sum(one.poll() is None for one in began), many, 'it is not asked again while one has not ended')
        for _ in range(4):
            with self.assertRaisesRegex(Refused, 'unsure'):
                self.server.actions.check('keep', {'project': self.dead})
        self.assertEqual(self.states(), {self.dead: 'silent', self.alive: 'brief'})
        for process in began:
            process.kill()
            process.wait()
        OrdersTest.wait(self, lambda: not self.server.create.running)
        self.assertEqual(self.get('/place?folder=/x')['why'], 'silent', 'it is asked again')

    def states(self):
        return {one['root']: one['step'] or one['why'] for one in self.get('/create')['projects']}

    def test_r12_a_dead_project_that_is_asked_alone_again_and_again_holds_no_other(self):
        self.immortal()
        for number in range(8):
            self.assertEqual(self.states(), {self.dead: 'silent', self.alive: 'brief'}, number)
            self.assertIn(self.one(self.dead)['why'], ('silent', 'stuck'))

    def test_r12_the_page_opened_many_times_at_once_asks_a_dead_project_once(self):
        began, found = self.immortal(), []
        asked = [threading.Thread(target=lambda: found.append(self.states())) for _ in range(5)]
        for one in asked:
            one.start()
        for one in asked:
            one.join()
        self.assertEqual(found, [{self.dead: 'silent', self.alive: 'brief'}] * 5)
        self.assertEqual(sum(one.poll() is None for one in began), 1)

    def test_r12_disks_that_die_one_after_another_hold_no_other(self):
        self.immortal()
        roots = [str(self.root / 'disk{}'.format(number)) for number in range(5)]
        for root in roots:
            write(root, '.agents/agentic.json', '{"version": 1}')
        self.listing(self.plain, self.alive, *roots)
        for number in range(1, 6):
            write(self.root, 'dead.py', DEAD.replace("'dead' in root", "root[-5:] in {!r}".format([root[-5:] for root in roots[:number]])))
            said = self.states()
            self.assertEqual((said[self.alive], [said[root] for root in roots]), ('brief', ['silent'] * number + ['brief'] * (5 - number)))

    def test_r12_one_that_could_not_be_asked_is_not_taken_for_silent(self):
        (self.root / 'dead.py').write_text(DEAD.replace("'dead' in root", 'False'))
        turn = threading.Semaphore(0)
        self.server.create.turns[self.plain, self.dead, self.alive] = turn
        self.assertEqual(self.states()[self.alive], 'stuck')
        turn.release()
        self.assertEqual(self.states(), {self.dead: 'brief', self.alive: 'brief'})

    def test_r12_one_that_answers_again_is_asked_with_the_others_at_once(self):
        self.assertEqual(self.states()[self.dead], 'silent')
        path = self.root / 'dead.py'
        path.write_text(DEAD.replace("'dead' in root", 'False'))
        self.assertEqual(self.states()[self.dead], 'silent')
        self.assertEqual(self.one(self.dead)['step'], 'brief')
        self.assertEqual(self.states()[self.dead], 'brief')

    def test_r12_that_it_was_no_creation_is_never_believed_later(self):
        path = self.root / 'dead.py'
        path.write_text(DEAD.replace("'dead' in root", 'False').replace("'plain' in root", 'True'))
        self.server.actions.check('keep', {'project': self.dead})
        path.write_text(DEAD)
        with self.assertRaisesRegex(Refused, 'unsure'):
            self.server.actions.check('keep', {'project': self.dead})
        path.write_text(DEAD.replace("'dead' in root", 'False'))
        with self.assertRaisesRegex(Refused, 'begun'):
            self.server.actions.check('keep', {'project': self.dead})


class FolderTests(PanelCreateTest):
    def test_r8_r12_an_order_from_another_copy_to_the_folder_of_the_creation_asks_for_that_folder(self):
        [project] = self.shown('tools')
        self.brief(project)
        copy = self.code / 'copy'
        self.command('git', '-C', project, 'worktree', 'add', '-q', '--orphan', '-b', 'copy', copy)
        write(copy, '.agents/agentic.json', '{"version": 1}')
        self.listing(self.root / 'plain', project, copy)
        self.get('/data')
        self.server.orders.all()
        given = dict(cli='claude', may='write', folder=str(project), minutes='20', feature='')
        code = self.confirm('order', copy, text='Do it.', **given)['code']
        self.refused('unasked', code)
        code = self.confirm('order', copy, text=self.one(project)['order'], **given)['code']
        planted = write(project, 'json.py', 'x')
        self.assertEqual(self.confirm('order', copy, 409, text='x', **given), {'why': 'strange'})
        self.assertEqual(self.confirm('order-new', copy, 409, text='x', **{name: given[name] for name in ('cli', 'folder', 'minutes')}), {'why': 'strange'})
        self.refused('strange', code)
        planted.unlink()
        code = self.confirm('order', copy, text=self.one(project)['order'], **given)['code']
        self.agree(project)
        self.refused('changed', code)


class FilterTests(PanelCreateTest):
    def planted(self, project):
        ran = self.root / 'filter ran'
        self.command('git', '-C', project, 'add', 'README.md')
        self.command('git', 'config', '--file', project / '.git/config', 'filter.x.clean', "touch '{}'; cat".format(ran))
        write(project, '.gitattributes', '* filter=x\n')
        os.utime(project / 'README.md', (1, 1))
        return ran

    def count(self, project):
        [one] = [one for one in self.get('/data')['projects'] if one['root'] == str(project)]
        self.assertEqual(one['problems'], [])
        return one['overview']['uncommitted']

    def test_r8_nothing_that_the_panel_asks_runs_a_filter_that_was_planted_and_what_changed_is_not_counted(self):
        [project] = self.shown('tools')
        ran = self.planted(project)
        self.server = self.open()
        self.assertIsNone(self.count(project))
        for path in ('/data', '/create', '/create?project={}', '/orders', '/line', '/agents', '/modules', '/measures', '/tip?project={}', '/update?project={}',
                     '/plan?project={}&take=factory', '/spec?project={}&feature=x', '/difference?project={}&file=README.md'):
            self.ask(path.format(project))
            self.assertFalse(ran.exists(), path)
        for name in panel_actions.ACTIONS:
            with suppress(Exception):
                self.server.actions.check(name, dict(project=str(project), digest='x', by='x', clis='codex', report='x', order='x'))
            self.assertFalse(ran.exists(), name)
        (project / '.git/smff/create.json').write_text('{broken')
        self.assertIsNone(self.count(project))
        self.assertFalse(ran.exists())

    def test_r8_what_changed_is_counted_when_it_is_over_or_after_the_first_commit_of_one_handed_over(self):
        project, other = self.shown('tools', 'other')
        path = project / '.git/smff/create.json'
        path.write_text(json.dumps(dict(json.loads(path.read_text()), over=True)))
        self.assertGreater(self.count(project), 1)
        self.create('--own={}'.format(other))
        self.assertIsNone(self.count(other))
        self.command('git', '-c', 'user.name=T', '-c', 'user.email=t@example.com', '-C', other, 'commit', '-q', '--allow-empty', '-m', 'mine')
        self.assertGreater(self.count(other), 1)


class DamagedTests(PanelCreateTest):
    def test_r14_with_a_command_that_is_damaged_the_module_is_left_out_and_the_terminal_says_why(self):
        root = self.root / 'damaged'
        self.command(ROOT / '.agents/bootstrap.sh', 'export', root, '--modules', 'fleet,panel,orders,create', cwd=ROOT)
        for name in ('create.py', 'create_files.py'):
            path = root / '.agents/lib' / name
            whole = path.read_text()
            path.write_text('def (')
            done = subprocess.run([sys.executable, '-c', 'import sys\nsys.path.insert(0, {!r})\nimport panel, panel_actions\nprint(sorted(panel.PLUGGED), "create" in panel_actions.ACTIONS, "update" in panel_actions.ACTIONS)'.format(
                str(root / '.agents/lib'))], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            self.assertEqual(done.stdout, "['orders'] False True\n", done.stderr)
            self.assertRegex(done.stderr, "the module 'create' is left out: .*{}".format(name))
            path.write_text(whole)


if __name__ == '__main__':
    main()
