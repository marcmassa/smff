"""Creating a project in the panel (.agents/lib/panel_create.py): who can ask, what a disk that does not answer holds, and what can begin in a project that is
being created, when it is confirmed and when it begins. The agent programs are invented."""
from collections import defaultdict
import json
import os
import re
import signal
import subprocess
import sys
import time
from types import SimpleNamespace
from unittest import main, mock
from urllib.parse import quote

from create_support import ROOT, WORDS, write
from orders_support import OrdersTest
from panel_create_support import PanelCreateTest

import panel_actions  # noqa: E402
import panel_add  # noqa: E402
import panel_create  # noqa: E402
import panel_run  # noqa: E402
from panel_run import Refused  # noqa: E402

ANY = {'order-stop', 'answer', 'remove', 'add'}
STEPS = {  # what can begin at each step, besides ANY; None: all but the actions of a creation. A new action is in none until somebody decides
    'brief': {'order', 'order-more', 'create-own'}, 'agree': {'order', 'order-more', 'create-own', 'create-agree'}, 'rest': {'order', 'order-more', 'create-own'},
    'finish': {'order-more', 'create-own', 'create-finish'}, 'own': set(), 'ended': None, 'done': None, 'none': None}


class AskTests(PanelCreateTest):
    def test_r2_only_this_page_can_ask(self):
        with mock.patch.object(panel_add, 'apart', side_effect=AssertionError('it asks')):
            for path in ('/create', '/place?folder=/x'):
                for secret in ('', 'another'):
                    self.assertEqual(self.ask(path, secret=secret), (403, None), path)

    def test_r1_from_a_place_and_a_few_words_to_a_project_in_the_page(self):
        folder = self.code / 'Fleca $HOME l\'àvia'
        said = self.get('/place?folder=' + quote(str(folder)))
        self.assertEqual(said, {'folder': str(folder), 'why': None, 'warn': None, 'left': []})
        said = self.confirm('create', folder, text=WORDS)
        self.assertEqual((said['text'], said['minutes'], folder.exists()), (WORDS, 2, False))
        self.assertEqual(self.send(said['code'])['state'], 'pass')
        self.assertEqual(self.listed(), [str(self.root / 'plain'), str(folder)])
        [one] = self.get('/create')['projects']
        self.assertEqual((one['root'], one['step'], one['can']), (str(folder), 'brief', ['create-own', 'order', 'order-more']))
        self.assertIn(WORDS, one['order'])

    def test_r1_a_project_created_with_an_empty_list_goes_after_the_one_that_the_panel_was_opened_from(self):
        self.listing()
        folder = self.code / 'tools'
        self.get('/place?folder={}'.format(folder))
        self.assertEqual(self.act('create', folder, text=WORDS)['state'], 'pass')
        self.assertEqual(self.listed(), [str(self.root / 'plain'), str(folder)])

    def test_r2_a_place_that_was_not_looked_at_or_changed_since_makes_nothing(self):
        folder = self.code / 'tools'
        self.assertEqual(self.confirm('create', folder, 409, text=WORDS), {'why': 'name'})
        for text, why in (('tools', 'relative'), ('', 'empty'), (self.root / 'plain/x', 'inside')):
            self.assertEqual(self.get('/place?folder={}'.format(text))['why'], why)
        self.assertEqual(self.confirm('create', self.root / 'plain/x', 409, text=WORDS), {'why': 'name'})
        self.assertEqual(self.get('/place')['why'], 'empty')
        self.assertEqual(self.ask('/place?folder=/x%00')[0], 400)
        self.get('/place?folder={}'.format(folder))
        code = self.confirm('create', folder, text=WORDS)['code']
        write(folder, 'mine.txt', 'mine')
        self.refused('gone', code)
        self.assertEqual(self.confirm('create', folder, 409, text=WORDS), {'why': 'gone'})
        self.assertEqual(os.listdir(folder), ['mine.txt'])

    def test_r4_a_place_that_is_another_kind_of_disk_since_it_was_looked_at(self):
        folder = str(self.code / 'tools')
        self.get('/place?folder=' + folder)
        with mock.patch.object(self.server.create, '_create', return_value=([{'folder': folder, 'why': None, 'warn': 'icloud', 'left': []}], '')):
            self.assertEqual(self.confirm('create', folder, 409, text=WORDS), {'why': 'gone'})
            self.assertEqual(self.confirm('create', folder, 409, text=WORDS), {'why': 'gone'}, 'nobody was told yet')


class MeanwhileTests(PanelCreateTest):
    def at(self, step):
        """A project at that step."""
        project = self.project(step)
        if step == 'none':
            (project / '.git/smff/create.json').unlink()
        if step not in ('brief', 'none', 'own', 'ended'):
            self.brief(project)
        if step in ('rest', 'finish', 'done'):
            self.agree(project)
        if step in ('finish', 'done'):
            self.rest(project)
        if step == 'done':
            self.finish(project)
        if step in ('own', 'ended'):
            self.create('--own={}'.format(project))
        return project

    def answers(self, step, strange=False):
        """(what `--step` says, the actions that can be confirmed, those that begin) of a project at a step, among all that there are."""
        project = self.at(step)
        if strange:
            write(project, 'json.py', 'x')
        said = self.step(project)
        if step == 'ended':
            said['step'] = 'ended'  # test_create_steps.py comes to it with an agent
        self.listing(project)
        part, actions = self.server.create, self.server.actions
        began = []
        last = SimpleNamespace(check=lambda *_: [], listed=lambda *_: [str(project)], ended=lambda *_: None, apart=defaultdict(lambda: lambda one: began.append(1) or {'state': 'pass'}))
        given = {'project': str(project), 'digest': said['digest'], 'by': 'Ana', 'clis': 'codex', 'order': str(project)}
        confirmed, begin, whys = set(), set(), set()
        with mock.patch.object(part, 'last', last), mock.patch.object(part, '_create', return_value=([said], '')), \
                mock.patch.object(self.server.looks, 'check', part.check), mock.patch.object(actions, 'listed', last.listed), \
                mock.patch.object(panel_actions.subprocess, 'Popen', side_effect=lambda *_, **__: began.append(1) or (_ for _ in ()).throw(OSError())), \
                mock.patch.object(panel_actions, '_tell'):
            for name, action in panel_actions.ACTIONS.items():
                if name == 'create':
                    continue  # of no project that is there
                try:
                    actions.check(name, dict(given))
                    confirmed.add(name)
                except Refused as error:
                    whys.add(str(error))
                began.clear()
                one = SimpleNamespace(said={}, output=None, ready=SimpleNamespace(
                    action=name, project=str(project), given=dict(given), where=actions._place(action, str(project)), what=name, made=time.time(), text=said['change'] or said['order'] or 'x'))
                actions._go(one, actions.apart.get(name) or actions._run)
                if began:
                    begin.add(name)
                else:
                    self.assertEqual(one.said['state'], 'refused', name)
                    whys.add(one.said['why'])
        return said, confirmed, begin, whys

    def test_r12_every_action_at_each_step_when_it_is_confirmed_and_when_it_begins(self):
        new = {'tomorrow': panel_actions.Action({}, ('tomorrow',), 'project')}
        with mock.patch.dict(panel_actions.ACTIONS, new):
            all_ = set(panel_actions.ACTIONS) - {'create'}
            for step, can in STEPS.items():
                with self.subTest(step):
                    can = all_ - set(panel_create.ACTIONS) if can is None else can | ANY
                    said, confirmed, begin, whys = self.answers(step)
                    self.assertEqual(said['step'], None if step == 'none' else step)
                    self.assertEqual((confirmed, begin, whys), (can, can, {'begun'}))

    def test_r8_with_something_strange_no_order_begins_nor_is_it_set_up(self):
        for step in ('agree', 'rest', 'finish'):
            with self.subTest(step):
                _, confirmed, begin, whys = self.answers(step, True)
                self.assertEqual((confirmed, begin, whys), (ANY | {'create-own'}, ANY | {'create-own'}, {'strange'}))

    def test_r12_what_takes_no_turn_is_asked_again_whatever_module_it_is_of(self):
        self.assertEqual(set(self.server.actions.apart), set(self.server.orders.apart))
        self.assertEqual(set(self.server.actions.apart.values()), {self.server.create.run})

    def test_r12_a_record_that_cannot_be_read_lets_nothing_begin(self):
        [project] = self.shown('tools')
        (project / '.git/smff/create.json').write_text('{broken')
        said = self.one(project)
        self.assertEqual((said['step'], said['can']), (None, []))
        self.assertIn('its record cannot be read', said['why'])
        self.assertEqual(self.confirm('create-own', project, 409), {'why': 'unsure'})
        with self.assertRaisesRegex(Refused, 'unsure'):
            self.server.actions.check('keep', {'project': str(project)})
        folder = project / '.git/smff'
        folder.chmod(0)
        self.addCleanup(folder.chmod, 0o700)
        self.assertEqual(self.confirm('create-own', project, 409), {'why': 'unsure'})


class OrderTests(PanelCreateTest):
    def test_r5_the_confirmation_shows_all_of_the_order_and_only_its_code_sends_it(self):
        [project] = self.shown('tools')
        text = self.one(project)['order']
        said = self.order(project, text)
        self.assertEqual((said['text'], said['minutes'], self.calls()), (text, 20, []))
        for word in ('--cli=claude', '--may=write', '--minutes=20'):
            self.assertIn(word, said['command'].split())
        self.assertEqual(self.send(said['code'])['state'], 'pass')
        OrdersTest.wait(self, self.calls)
        [call] = self.calls()
        self.assertEqual((call['name'], call['text'], call['folder']), ('claude', text, str(project)))

    def test_r8_an_order_confirmed_before_a_file_was_planted_is_not_sent(self):
        [project] = self.shown('tools')
        code = self.order(project, self.one(project)['order'])['code']
        write(project, 'json.py', 'x')
        self.refused('strange', code)
        self.assertEqual(self.confirm('order', project, 409, cli='claude', may='write', folder=str(project), minutes='20', feature='', text='x'), {'why': 'strange'})

    def test_r7_the_second_order_is_not_sent_when_the_page_changed_after_it_was_confirmed(self):
        [project] = self.shown('tools')
        self.brief(project)
        self.agree(project)
        text = self.one(project)['order']
        code = self.order(project, text)['code']
        with open(project / 'PROJECT.md', 'a') as page:
            page.write('More.')
        self.refused('changed', code)
        self.refused('unasked', self.order(project, text)['code'])  # of a page of the browser that is old
        self.assertEqual(self.send(self.order(project, self.one(project)['order'] + '\nMore colour.')['code'])['state'], 'pass')

    def test_r7_r12_only_the_order_of_the_step_is_sent_at_every_one_that_is_not_over(self):
        [project] = self.shown('tools')
        free = 'Build all of it.'
        self.refused('unasked', self.order(project, free)['code'])
        first = self.one(project)['order']
        self.brief(project)
        self.refused('unasked', self.order(project, free)['code'])
        self.agree(project)
        second = self.one(project)['order']
        for text in (free, first):
            self.refused('unasked', self.order(project, text)['code'])
        page = (project / 'PROJECT.md').read_text()
        (project / 'PROJECT.md').write_text(page + '\n<!-- smff:write More -->\n')
        self.assertEqual(self.one(project)['step'], 'brief')
        self.refused('unasked', self.order(project, second)['code'])
        (project / 'PROJECT.md').write_text(page)
        self.rest(project)
        self.finish(project)
        self.assertEqual(self.send(self.order(project, free)['code'])['state'], 'pass', 'it is over')

    def test_r5_a_change_is_not_paid_again_from_a_page_that_did_not_see_the_first_one(self):
        [project] = self.shown('tools')
        self.brief(project)

        def go_on(name, code=200):
            return self.confirm('order-more', project, code, order=name, may='write', minutes='20', text=self.one(project)['change'] + 'No chat.')

        def ended(many):
            OrdersTest.wait(self, lambda: len(self.orders(project)) == many and self.orders(project)[0]['state'] == 'pass')
            return self.orders(project)[0]['id']
        self.assertEqual(self.send(self.order(project, self.one(project)['order'])['code'])['state'], 'pass')
        first = ended(1)
        here, there = go_on(first)['code'], go_on(first)['code']
        self.assertEqual(self.send(here)['state'], 'pass')
        second = ended(2)
        said = self.send(there)
        self.assertEqual((said['state'], said['why']), ('refused', 'changed'), 'it was confirmed before')
        self.assertEqual(go_on(first, 409), {'why': 'changed'})
        self.assertEqual(len(self.calls()), 2)
        self.assertEqual(self.send(go_on(second)['code'])['state'], 'pass', 'another change goes on from the last one')

    def orders(self, project):
        return self.server.orders.orders(str(project))

    def test_r10_an_order_of_a_step_that_is_over_is_not_sent(self):
        [project] = self.shown('tools')
        code = self.order(project, self.one(project)['order'])['code']
        self.brief(project)
        self.refused('changed', code)
        self.agree(project)
        code = self.order(project, self.one(project)['order'])['code']
        self.rest(project)
        self.finish(project)
        self.refused('changed', code)


class WholeTests(PanelCreateTest):
    def test_r7_r10_r11_each_step_on_the_page_also_with_another_panel_in_the_middle(self):
        project, other = self.shown('tools', 'other')
        self.brief(project)
        said = self.one(project)
        self.assertEqual(self.confirm('create-agree', project, 409, digest='x', by='Ana'), {'why': 'changed'})
        page = (project / 'PROJECT.md').read_text()
        (project / 'PROJECT.md').write_text(page.rstrip().rpartition('\n')[0] + '\nSomebody else\n')
        signed = self.one(project)
        self.assertEqual((signed['step'], signed['signed'], signed['can']), ('agree', True, ['create-own', 'order', 'order-more']))
        self.assertEqual(self.confirm('create-agree', project, 409, digest=signed['digest'], by='Ana'), {'why': 'begun'})
        (project / 'PROJECT.md').write_text(page)
        code = self.confirm('create-agree', project, digest=said['digest'], by='Ana')['code']
        with open(project / 'PROJECT.md', 'a') as page:
            page.write('\n')
        self.refused('changed', code)
        self.assertEqual(self.act('create-agree', project, digest=self.one(project)['digest'], by='Ana')['state'], 'pass')
        self.assertEqual(self.confirm('create-finish', project, 409, clis='codex'), {'why': 'begun'})
        self.rest(project)
        self.server = self.open()
        self.get('/data')
        said = self.get('/create')
        self.assertEqual({one['root']: one['step'] for one in said['projects']}, {str(project): 'finish', str(other): 'brief'})
        self.assertEqual(said['programs'], ['antigravity', 'claude-code', 'codex', 'cursor', 'gemini-cli', 'opencode'])
        self.assertEqual(self.confirm('create-finish', project, 409, clis='codex,nope'), {'why': 'value'})
        said = self.confirm('create-finish', project, clis='codex,claude-code')
        self.assertTrue(said['runs'])
        self.assertEqual(self.send(said['code'])['state'], 'pass')
        said = self.one(project)
        self.assertEqual((said['step'], said['can']), ('done', []))
        self.assertEqual(self.act('create-own', other)['state'], 'pass')
        said = self.one(other)
        self.assertEqual((said['step'], said['can']), ('own', []))
        self.assertIn('INSTALL.md', said['own'])


class WithoutTests(PanelCreateTest):
    def begin(self, name, modules, change=lambda root: None):
        """(what asks a panel that was installed with these modules, what its terminal says)."""
        root = self.root / name
        self.command(ROOT / '.agents/bootstrap.sh', 'export', root, '--modules', modules, cwd=ROOT)
        change(root)
        process = subprocess.Popen([sys.executable, str(root / '.agents/lib/panel.py'), '--port', '0', '--root', str(self.root / 'plain')], text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        for close in (process.stderr.close, process.stdout.close, process.wait, lambda: process.send_signal(signal.SIGINT)):
            self.addCleanup(close)
        address, port, secret = re.search(r'http://(.+:(\d+))/#(\S+)', process.stdout.readline()).groups()
        self.server = SimpleNamespace(address=address, server_port=int(port), secret=secret)

    def test_r14_without_the_module_the_panel_works_and_does_not_offer_it(self):
        self.begin('without', 'fleet,panel,orders')
        self.assertEqual(len(self.get('/data')['projects']), 1)
        self.assertEqual((self.ask('/create')[0], self.ask('/place?folder=/x')[0], self.ask('/create/text-create.js')[0]), (404, 404, 404))
        self.assertEqual(self.confirm('create', '/x', 409, text='x'), {'why': 'action'})
        self.assertEqual(self.confirm('keep', self.root / 'plain', 409, file='x'), {'why': 'name'})

    def test_r14_with_orders_that_are_damaged_the_panel_and_the_rest_of_the_creation_work(self):
        self.begin('damaged', 'fleet,panel,orders,create', lambda root: (root / '.agents/lib/panel_orders.py').write_text('def ('))
        self.assertEqual(self.ask('/orders')[0], 404)
        self.assertEqual(self.get('/create')['projects'], [])


if __name__ == '__main__':
    main()
