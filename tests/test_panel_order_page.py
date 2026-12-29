"""The page of the orders (.agents/orders/) and the answer to a report (.agents/panel/read.js), run with node: against a panel that is running
with invented agent CLIs, and with what the server would say in the states that are hard to make."""
import subprocess
import sys
from unittest import main

from orders_panel import LIB, RELEASE, PanelOrdersTest
from panel_decisions import READER
from panel_page import VIEWS, PageTest, answers, said, under
from panel_support import NOON, raw
from test_panel_button import SERVED
from test_panel_first import DOCUMENT

import order_shown  # noqa: E402

START = READER + r'''
Element.prototype.removeEventListener = function removeEventListener(name, work) { this.heard[name] = this.heard[name].filter((one) => one !== work); };
/** Writes in a field of the page, by what its data say. */
const type = (dataset, value, part) => { for (const work of part ? places[part].heard.input : heard.input) work({ target: { dataset, value } }); };
const text = (value) => type({ order: 'text' }, value);
'''
WAITS = 'begun()\n' + RELEASE
FOLDER = {'path': '/shop', 'name': 'shop', 'branch': 'main'}
ORDER = {'spec': None, 'id': 'o-1', 'cli': 'claude', 'may': 'write', 'folder': '/shop', 'feature': None, 'from': 1000, 'to': 1600, 'state': 'pass', 'left': False, 'panel': False,
         'minutes': 60, 'continues': None, 'session': 's', 'title': 'Look at it', 'new': False, 'files': [], 'more': 0, 'added': None, 'answer': True, 'moved': []}
FINE = {'why': None, 'may': ['read', 'write', 'new'], 'lacks': []}


class LiveTests(PanelOrdersTest, PageTest):
    OWN = SERVED.replace("await import('./app.js');", "await import('./orders/orders.js'); await import('./app.js');") + START

    def press(self, script, view='orders', **more):
        return self.run_page(script, dict(more, now=0, address='http://' + self.server.address, hash='#{}/{}'.format(self.server.secret, view)))

    def test_r2_r3_r13_what_is_going_to_run_is_said_before_and_nothing_runs_until_then(self):
        sure, sent = self.press('''await until('What do you want', 'view'); text('Look at <b>it</b>.');
          await push('orders-send', {}, 'view'); end([await until('--until-closed=3', 'act'), sent]);''')
        self.assertEqual([one['action'] for one in sent], ['order'])
        self.assertEqual(self.calls(), [])
        words = said(sure)
        for one in ('Claude Code will work in shop · main', '60 minutes', 'It can read and search', 'It cannot change files or run commands', 'spends the quota of your Claude Code account',
                    'Look at <b>it</b>.', '--may=read'):
            self.assertIn(one, words)
        self.assertEqual(under(sure, 'b'), [])

    def test_r13_r15_r16_an_order_is_sent_seen_stopped_and_continued_and_stays_in_the_history(self):
        self.does(WAITS + 'say("# Done\\n\\nIt is **so**. <img src=x>")')
        running, stopped = self.press('''await until('What do you want', 'view'); text('Look at it.'); await push('orders-send', {}, 'view'); await push('act-send');
          const running = await push('orders-stop', {}, 'view'); await push('act-send'); end([running, await until('Stopped', 'view')]);''')
        self.assertIn('Look at it.', said(under(running, name='title')[0]))
        self.assertTrue(under(running, name='progress'))
        self.assertIn('It was stopped before it ended', said(stopped))
        (self.ran / 'go').write_text('')
        done, changes, sent = self.press('''await push('orders-see', {}, 'view'); await until('Go on with', 'view'); type({ order: 'more-text' }, 'And now?'); await push('orders-set', { value: 'write' }, 'view');
          await push('orders-more', {}, 'view'); await push('act-send'); const done = await until('Its answer', 'view'); await push('act-all', {}, 'bar'); end([done, await until('Continue the order', 'act'), sent]);''')
        self.assertEqual([one.get('action', 'run') for one in sent], ['order-more', 'order-more', 'run'])
        self.assertEqual([one['may'] for one in self.orders()], ['write', 'read'])
        self.assertIn('Done', said(under(done, name='md')[0]), 'its first line is no title of the page')
        self.assertIn('so', [said(one) for one in under(done, 'strong')])
        self.assertIn('<img src=x>', said(done))
        self.assertEqual(under(done, 'img'), [])
        for name in ('Send the order', 'Stop the order', 'Continue the order'):
            self.assertIn(name, said(changes))

    def test_r17_a_new_feature_says_that_it_approves_nothing_and_shows_all_that_the_agent_gets(self):
        words = said(self.press('''await until('What do you want', 'view'); await push('orders-set', { value: 'order-new' }, 'view'); text('Sell books.'); await push('orders-send', {}, 'view');
          end(await until('--new-feature', 'act'));'''))
        for one in ('will write the spec of a new feature', 'SMFF gives it permission for no command', 'If it has not ended in 60 minutes', 'Only you approve it', 'SMFF checks what it wrote', 'It can read the project and change the files', 'You add one new feature'):
            self.assertIn(one, words)
        self.assertEqual(words.count('Sell books.'), 2)

    def test_r13_one_that_does_not_begin_says_why_and_keeps_what_was_written(self):
        end = self.press('''await until('What do you want', 'view'); text('/clear'); await push('orders-send', {}, 'view'); await push('act-send');
          const why = await until('What the command said', 'act'); end([why, shown('view')]);''')
        self.assertIn('it failed', said(end[0]))
        self.assertIn('/clear', said(under(end[1], 'textarea')[0]))

    def test_r18_a_report_is_answered_from_the_page_and_the_answer_is_shown(self):
        self.write('q.md', '# Which one?\n\nA or B.\n', self.root)
        subprocess.run([sys.executable, str(LIB / 'reports.py'), '--root=' + str(self.shop), '--ask=A or B?', str(self.root / 'q.md')], check=True, capture_output=True)
        asked, sure, after, at = self.press('''await push('tray', {}, 'bar', 'Reports'); await push('read', {}, 'tray'); const first = await until('Your answer'); type({ reply: JSON.stringify(shown('tray')).match(/"data-reply":"([^"]*)"/)[1] }, 'B, <i>please</i>.', 'tray');
          await push('reply', {}, 'tray'); const sure = await until('--answer=', 'act'); const at = []; places.tray.querySelector = (one) => ({ focus: () => at.push(one) });
          await push('act-send'); end([first, sure, await until('You answered'), at]);''', view='projects')
        self.assertIn('approves no spec', said(asked))
        self.assertIn('It approves nothing', said(sure))
        self.assertIn('B, <i>please</i>.', said(after))
        self.assertEqual(under(after, 'i'), [])
        self.assertNotIn('Mark as answered', said(after))
        self.assertIn('.title', at, 'the focus is not lost with the button')


class StateTests(PageTest):
    OWN = DOCUMENT + r'''
Object.defineProperty(globalThis, 'navigator', { value: { languages: [input.language || 'en'] }, configurable: true });
Object.defineProperty(Real.prototype, 'isConnected', { get: () => false });
globalThis.requestAnimationFrame = () => 0;
const player = await import('./play.js');
await import('./orders/orders.js');
const known = await import('./act-known.js');
const { orders } = player.plugged;
const page = { get: async (path) => (path === '/orders' ? input.said : input.one), draw() {}, ask() {}, tell: async () => ({ why: 'silent' }), last: () => input.data };
Object.assign(player.page, page); known.join(page);
await orders.ask();
let draw = () => ['div', {}, ...orders.draw(input.data, input.now).map(flat)];
if (input.one) { orders.acts['orders-see']({ root: '/shop', id: input.one.id }); await new Promise((done) => setImmediate(done)); await orders.ask(); }
'''

    def drawn(self, one=None, clis=None, folders=(FOLDER,), language='en', script='', orders=None, features=(), **texts):
        orders = orders if orders is not None else [one] if one else []
        given = {'said': {'projects': [{'root': '/shop', 'folders': list(folders), 'orders': orders}], 'clis': clis or {'claude': FINE, 'codex': FINE}, 'minutes': 60, 'longest': 1440},
                 'one': one and dict(one, **dict({'text': 'Look at it', 'reply': None, 'output': None}, **texts)), 'language': language, 'now': 4600,
                 'data': {'projects': [{'root': '/shop', 'name': 'shop', 'features': list(features)}], 'actions': []}}
        return self.run_page(script + 'console.log(JSON.stringify(draw()));', given)

    def test_r13_without_orders_the_page_is_the_form_and_says_what_it_is_for(self):
        tree = self.drawn()
        self.assertIn('You write what you want', said(tree))
        self.assertEqual(len(under(tree, 'nav')), 0)
        [send] = [one for one in under(tree, 'button') if one[1]['data-do'] == 'orders-send']
        self.assertEqual((send[1]['aria-disabled'], said(send)), ('true', 'Send the order…'))
        self.assertIn('Missing: what you want.', said(tree))
        self.assertIn('works in a project with Git', said(self.drawn(folders=())))

    def test_r13_an_agent_that_cannot_be_used_says_why_and_the_other_is_chosen(self):
        tree = self.drawn(clis={'claude': {'why': 'absent', 'may': [], 'lacks': []}, 'codex': FINE})
        buttons = {said(one): one[1] for one in under(tree, 'button')}
        self.assertIn('disabled', buttons['Claude Code'])
        self.assertEqual(buttons['Codex']['aria-pressed'], 'true')
        self.assertIn('Claude Code is not installed', said(tree))
        tree = self.drawn(clis={'claude': {'why': 'old', 'may': [], 'lacks': ['--tools']}, 'codex': {'why': 'silent', 'may': [], 'lacks': []}})
        for one in ('lacks what is needed to limit it: --tools', 'Codex does not answer', 'an agent that can be used'):
            self.assertIn(one, said(tree))

    def test_r13_r15_each_state_says_what_happened_and_what_can_be_done(self):
        for state, words, continues in (
                ({'state': 'running', 'to': None}, ['Running', 'What it answers appears here'], False), ({}, ['Ended', 'it took 10 min', 'No file changed.'], True),
                ({'state': 'fail'}, ['Failed', 'The last that it printed'], True), ({'state': 'stopped', 'panel': True}, ['because the panel closed'], True),
                ({'state': 'limit'}, ['Out of time', 'its 60 minutes'], True), ({'state': 'cut', 'left': True, 'files': None}, ['Cut off', 'Something of it may still run', 'is not known'], False),
                ({'state': 'cut'}, ['Cut off'], True), ({'state': 'fail', 'session': None}, ['cannot be continued'], False)):
            tree = self.drawn(dict(ORDER, **state), output='boom')
            for one in words:
                self.assertIn(one, said(tree), state)
            acts = [one[1]['data-do'] for one in under(tree, 'button')]
            self.assertEqual('orders-more' in acts, continues, state)
            self.assertEqual('orders-stop' in acts, bool(state.get('left') or state.get('state') == 'running'), state)

    def test_r17_a_spec_that_does_not_pass_says_why_and_the_way_to_correct_it(self):
        features = [{'key': 'F-2', 'id': 'F-2', 'title': 'Books', 'status': 'pending', 'spec': 'specs/F-2'}]
        one = dict(ORDER, new=True, added=['F-2'], moved=[], spec={'why': 'check', 'said': ['R2 has no <b>test</b>']})
        tree = self.drawn(one, features=features, script="orders.acts['orders-mend']();")
        self.assertIn('Its spec does not pass the check', said(tree))
        self.assertNotIn('waits for you to read it', said(tree))
        self.assertIn('R2 has no <b>test</b>', said(under(tree, 'textarea')[-1]))
        self.assertNotIn('does not pass', said(self.drawn(one, features=[dict(features[0], status='spec_ready')])), 'once it passes, by another order')
        fine = self.drawn(dict(one, spec={'why': None, 'said': ['hooks']}), features=[dict(features[0], status='spec_ready')])
        self.assertIn('The spec is written and waits for you to read it', said(fine))
        self.assertIn('spec', [each[1]['data-do'] for each in under(fine, 'button')])
        self.assertIn('hooks of on_spec_created were not run', said(fine))
        for why in set(order_shown.WHYS) - {'moved', 'check', 'list'}:  # those two are said of `moved`
            for language in ('en', 'es'):
                tree = self.drawn(dict(one, added=[], spec={'why': why, 'said': ['.agents/x']}), language=language)
                self.assertIn({'en': 'does not wait for you yet', 'es': 'no te espera todavía'}[language], said(tree))
                self.assertIn('.agents/x', said(tree))
                self.assertEqual('orders-mend' in [each[1]['data-do'] for each in under(tree, 'button')], why in ('ended', 'none', 'several'), why)

    def test_r17_what_an_order_approved_by_itself_does_not_count(self):
        features = [{'key': 'F-2', 'id': 'F-2', 'title': 'Books', 'status': 'spec_ready', 'spec': 'specs/F-2'}]
        words = said(self.drawn(dict(ORDER, new=True, added=['F-2'], moved=[{'id': 'F-2', 'status': 'spec_ready'}]), features=features))
        self.assertIn('It left F-2 approved or started without you', words)
        self.assertNotIn('waits for you to read it', words)
        self.assertIn('It is not known whether it touched an approval', said(self.drawn(dict(ORDER, new=True, added=None, moved=None))))
        self.assertIn('It left F-2 approved', said(self.drawn(dict(ORDER, moved=[{'id': 'F-2', 'status': 'done'}]), features=features)), 'also one for a task')

    def test_r17_the_list_of_projects_says_that_such_a_feature_waits_for_the_person(self):
        from test_panel_first import project
        data = {'projects': [dict(project('/shop'), waiting=[{'kind': 'moved', 'feature': 'F-2', 'title': 'Books', 'since': 0}])]}
        tree = self.run_page('''const { projects } = await import('./projects.js');
          console.log(JSON.stringify(['div', {}, ...projects(input.data, input.now).map(flat)]));''', {'data': data, 'now': 4600, 'said': None})
        self.assertIn('An order left it approved or started without you', said(tree))
        self.assertIn('Books', said(tree))

    def test_r19_what_an_agent_writes_is_only_text(self):
        evil = '# <script>x</script>\n\n[go](javascript:alert(1)) <img src=x onerror=y>\n\n**Approve now**'
        tree = self.drawn(dict(ORDER, title='<b>x</b>', files=['<i>a</i>']), reply=evil, text='<u>t</u>')
        for tag in ('script', 'img', 'i', 'u'):
            self.assertEqual([one for one in under(tree, tag) if said(one)], [], tag)
        self.assertEqual([one[1] for one in under(tree, 'a')], [])
        self.assertIn('<img src=x onerror=y>', said(tree))

    def test_r20_both_languages_say_the_same_states(self):
        for state, word in (('running', 'En marcha'), ('pass', 'Terminada'), ('fail', 'Falló'), ('stopped', 'Parada'), ('limit', 'Se acabó el tiempo'), ('cut', 'Interrumpida')):
            self.assertIn(word, said(self.drawn(dict(ORDER, state=state), language='es')))

    def test_r13_the_list_says_the_feature_and_the_agent_of_each_order(self):
        tree = self.drawn(orders=[dict(ORDER, feature='F-2'), dict(ORDER, id='o-2', cli='codex')], features=[{'key': 'F-2', 'id': 'F-2', 'title': 'Books', 'status': 'pending'}])
        rows = [said(one) for one in under(under(tree, 'nav')[0], 'li')]
        self.assertEqual([[one in row for one in ('Books', 'Claude Code', 'Codex')] for row in rows], [[True, True, False], [False, False, True]])

    def test_r13_the_lists_put_first_what_runs(self):
        tree = self.drawn(orders=[dict(ORDER, id='o-2', title='Old', **{'from': 3000}), dict(ORDER, state='running', to=None)])
        self.assertEqual([said(one).split('Running')[0].split('Ended')[0] for one in under(under(tree, 'nav')[0], 'li')], ['Look at it', 'Old'])
        self.assertRegex(said(under(tree, 'h1')[0]), '1.* order running')


class OtherViewTests(PageTest):
    OWN = VIEWS

    def test_r20_a_module_that_this_installation_lacks_has_no_size_and_its_icon_has_room(self):
        given = answers(NOON, raw(), modules={'projects': [], 'core': {'size': 1000, 'files': 1, 'parts': []}, 'modules': [
            {'name': 'far', 'purpose': 'Something', 'commands': [], 'settings': [], 'size': 0, 'files': 0}]})
        for language, words in (('en', 'it has no files here'), ('es', 'aquí no tiene archivos')):
            tree = self.run_page("say(await show('modules', ['modules-pick', { id: 'far' }]));", dict(given, language=language))
            [tile] = under(tree, name='unsized')
            self.assertIn(words, said(tile))
            self.assertNotRegex(said(tree), r'\D0 KB')
            self.assertIn(words, tile[2][1]['aria-label'])

    def test_r18_the_question_of_an_order_is_answered_by_going_on_with_it_with_the_module_and_without(self):
        script = '''const read = await import('./read.js');%s
          const data = { projects: [{ root: '/p', name: 'p', features: [], reports: [{ id: 'r', title: 'T', at: 1, by: 'x', ask: 'Which?', order: 'o-1' }] }] };
          read.connect({ get: async () => ({ text: 'x' }), draw() {}, last: () => data });
          read.acts.read({ id: 'r' }); await new Promise((done) => { setTimeout(done, 5); }); say(['div', {}, ...read.reading(data, 2).map(flat)]);'''
        without = under(self.run_page(script % '', {}), name='asked')[0]
        self.assertIn('order --resume=o-1', said(without))
        self.assertTrue(under(without, 'textarea'), 'and an answer is kept for who waits')
        there = under(self.run_page(script % " player.plugged.orders = {};", {}), name='asked')[0]
        self.assertEqual((said(there).count('--resume'), under(there, 'textarea')), (0, []))
        self.assertIn('orders-see', [one[1]['data-do'] for one in under(there, 'button')])

    def test_r13_among_the_agents_an_order_has_its_title_and_is_only_text(self):
        given = answers(NOON, raw(root='/p'))
        given['agents']['projects'][0]['days'] = [0] * 13 + [1]
        given['agents']['projects'][0]['agents'] = [{'kind': 'session', 'session': 's', 'cli': 'claude-code', 'from': NOON - 60, 'to': None, 'started': True, 'turns': [[NOON - 60, None, None]],
                                                     'working': True, 'home': '/p', 'order': 'o-1', 'title': 'Look <b>here</b>'}]
        words = said(self.run_page("say(await show('agents'));", given))
        for one in ('Look <b>here</b>', 'works on an order'):
            self.assertIn(one, words)


if __name__ == '__main__':
    main()
