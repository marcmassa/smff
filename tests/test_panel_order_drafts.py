"""What the page of the orders (.agents/orders/) keeps of what is written, where it says that an order works, and what it says before one that
is too long, that hides something or that goes to another copy. As test_panel_order_page.py, with node."""
import re
from unittest import main

import test_panel_order_page as pages
from orders_panel import PanelOrdersTest
from panel_page import PageTest, said, under
from panel_support import ROOT

import panel_swarm  # noqa: E402

ORDER, FOLDER = pages.ORDER, pages.FOLDER
SIDE = {'path': '/side', 'name': 'side', 'branch': 'try'}


# What the page begins such an order with.
TEXT_MENDS = re.search(r"'order\.mend': \['(.+?)', '(.+?)'\]", (ROOT / '.agents/orders/text-orders.js').read_text()).groups()


class LiveTests(PanelOrdersTest, PageTest):
    OWN, press = pages.LiveTests.OWN, pages.LiveTests.press

    def test_r16_an_order_of_a_worktree_goes_on_there_and_says_so(self):
        side = self.root / 'side'
        self.git('worktree', 'add', '-q', '-b', 'try', str(side))
        self.data()
        self.ended(self.send(folder=str(side)))
        there, sure = self.press('''await push('orders-see', {}, 'view'); const there = await until('Go on with', 'view'); type({ order: 'more-text' }, 'And now?');
          await push('orders-more', {}, 'view'); end([there, await until('--resume=', 'act')]);''')
        self.assertIn('shop · side · try', said(under(there, name='by')[0]))
        self.assertIn('goes on where it left off, in shop · side · try', said(sure))
        self.assertIn('--folder={}'.format(side.resolve()), said(sure))
        self.assertIn('To use the command in a terminal, take out --until-closed=3 --json', said(sure))

    def test_r13_sending_one_empties_only_what_was_sent(self):
        for text in ('The first.', 'The second.'):
            self.ended(self.send(text=text))
        second, first = [one['id'] for one in self.orders()]
        kept, new, other, sent = self.press('''const see = (id) => push('orders-see', { id }, 'view'); const field = (words) => until(words, 'view');
          await field('What do you want'); text('A new one.');
          await see(input.first); await field('Go on with'); type({ order: 'more-text' }, 'For the first.');
          await see(input.second); await field('Go on with'); type({ order: 'more-text' }, 'For the second.');
          await see(input.first); const mine = await field('For the first.');
          await push('orders-more', {}, 'view'); await push('act-send'); await field('It continues another order');
          await push('orders-new', {}, 'view'); const fresh = await field('A new one.');
          await see(input.second); const other = await field('For the second.');
          await see(input.first); end([mine, fresh, other, await field('Go on with')]);''', first=first, second=second)
        self.assertNotIn('For the second.', said(kept))
        self.assertEqual([said(one) for tree in (new, other, sent) for one in under(tree, 'textarea')], ['A new one.', 'For the second.', ''])

    def test_r13_the_changes_of_before_are_only_looked_at(self):
        later, again = self.press('''const ended = () => until('the agent has begun', 'act');
          await until('What do you want', 'view'); text('Look at it.'); await push('orders-send', {}, 'view'); await push('act-send'); await until('Its answer', 'view');
          await push('orders-new', {}, 'view'); await until('What do you want', 'view'); text('A new one.');
          await push('act-all', {}, 'bar'); await ended(); await new Promise((done) => { really.wait(done, 300); }); end([shown('view'), shown('act')]);''')
        self.assertIn('A new one.', said(under(later, 'textarea')[0]))
        self.assertIn('Send the order', said(again))
        self.assertIn('orders-see', [one[1]['data-do'] for one in under(again, 'button')])
        after = self.press('''await until('Your orders', 'view'); await push('act-all', {}, 'bar'); await until('the agent has begun', 'act'); await new Promise((done) => { really.wait(done, 300); }); end(shown('act'));''')
        self.assertIn('Send the order', said(after), 'also in a page that sent nothing')

    def test_r17_a_new_feature_says_that_nothing_of_the_project_is_loaded_and_any_other_that_writes_that_it_is(self):
        loads, none = 'The hooks and settings of the project are loaded and run as you, with the variables of the panel’s terminal. The agent can change what they run: it can end up running any command.', 'No setting or hook of the project is loaded, only your own'
        begin = '''await until('What do you want', 'view'); await push('orders-set', { value: 'order-new' }, 'view'); %s text('Sell books.'); await push('orders-send', {}, 'view'); end(await until('--until-closed=3', 'act'));'''
        go_on = '''await push('orders-see', { id: input.id }, 'view'); await until('Go on with', 'view'); type({ order: 'more-text' }, 'More.'); await push('orders-set', { value: input.may }, 'view');
          await push('orders-more', {}, 'view'); end(await until('--resume=', 'act'));'''
        codex = "await push('orders-set', { value: 'codex' }, 'view');"
        new, task = self.send('order-new'), None
        self.ended(new)
        task = self.send(may='write')
        self.ended(task)
        for words, there in ((self.press(begin % ''), none), (self.press(go_on, id=new, may='write'), none), (self.press(go_on, id=task, may='write'), loads),
                             (self.press(go_on, id=new, may='read'), None), (self.press(begin % codex), None)):
            self.assertEqual([one for one in (loads, none) if one in said(words)], [there] if there else [])
            self.assertEqual('Claude Code by itself lets through some that read or change files in the folder' in said(words), bool(there))
            self.assertNotIn('It cannot run commands', said(words))

    def test_r3_another_heading_than_the_one_that_was_read_is_asked_again(self):
        first, again, sent = self.press('''await until('What do you want', 'view'); await push('orders-set', { value: 'order-new' }, 'view'); text('Sell books.'); await push('orders-send', {}, 'view');
          const first = await until('--until-closed=3', 'act'); const before = globalThis.fetch;
          globalThis.fetch = async (...given) => { const answer = await before(...given); return given[0] === '/act' ? { status: answer.status, ok: answer.ok, json: async () => { const one = await answer.json(); return one.text ? { ...one, text: `${one.text} And more.` } : one; } } : answer; };
          await push('act-send'); end([first, await until('And more.', 'act'), sent]);''')
        self.assertNotIn('And more.', said(first))
        self.assertIn('Something changed while you read', said(again))
        self.assertEqual([one.get('action', 'run') for one in sent], ['order-new', 'order-new'], 'nothing ran')

    def test_r17_one_that_corrects_has_the_title_of_the_first(self):
        name = self.send('order-new', text='Sell books.')
        for words in TEXT_MENDS:
            self.ended(name)
            name = self.send('order-more', order=name, may='write', text=words + '\nIt fails.')
        self.ended(name)
        self.assertEqual({one['title'] for one in self.orders()}, {'Sell books.'})

    def test_r3_what_is_shown_is_what_the_server_will_send_with_what_cannot_be_seen(self):
        for kind in ('order', 'order-new'):
            sure = self.press('''await until('What do you want', 'view'); await push('orders-set', { value: input.kind }, 'view'); text('Pay\\u200b it.'); await push('orders-send', {}, 'view');
              end(await until('--until-closed=3', 'act'));''', kind=kind)
            self.assertIn('The text has 1 character that cannot be seen. Here it has its number.', said(sure))
            self.assertNotIn('\u200b', said(sure))
            self.assertIn('Pay<U+200B> it.', said(sure))
        sure = self.press('''await until('What do you want', 'view'); text('Pay it.'); const before = globalThis.fetch;
          globalThis.fetch = async (...given) => { const answer = await before(...given); return given[0] === '/act' ? { status: answer.status, ok: answer.ok, json: async () => ({ ...await answer.json(), text: 'What the server has.' }) } : answer; };
          await push('orders-send', {}, 'view'); end(await until('--until-closed=3', 'act'));''')
        self.assertIn('What the server has.', said(sure))
        self.assertNotIn('Pay it.', said(sure))


class StateTests(PageTest):
    OWN, drawn = pages.StateTests.OWN, pages.StateTests.drawn

    def button(self, tree, name):
        return next(one[1] for one in under(tree, 'button') if one[1]['data-do'] == name)

    def test_r13_a_text_that_does_not_fit_in_a_request_says_so_and_is_not_sent(self):
        script = "for (const work of heard.input) work({ target: { dataset: { order: '%s' }, value: 'é'.repeat(%d) } });"
        for field, one, name in (('text', None, 'orders-send'), ('more-text', ORDER, 'orders-more')):
            for many, much in ((29000, False), (31000, True)):  # characters of two bytes, and the server takes 65,536
                tree = self.drawn(one, script=script % (field, many))
                self.assertEqual(('a shorter text' in said(tree), 'aria-disabled' in self.button(tree, name)), (much, much), (field, many))
                self.assertEqual(len(said(under(tree, 'textarea')[0])), many, 'nothing is lost')

    def test_r18_neither_is_an_answer_to_a_report(self):
        tree = self.run_page(r'''const read = await import('./read.js');
          const data = { projects: [{ root: '/p', name: 'p', features: [], reports: [{ id: 'r', title: 'T', at: 1, by: 'x', ask: 'Which?' }] }] };
          Object.assign(page, { get: async () => ({ text: 'x' }), last: () => data }); read.connect(page);
          read.acts.read({ id: 'r' }); await new Promise((done) => setImmediate(done));
          for (const work of places.tray.heard.input) work({ target: { dataset: { reply: 'r' }, value: 'é'.repeat(31000) } });
          console.log(JSON.stringify(['div', {}, ...read.reading(data, 2).map(flat)]));''',
                             {'said': {'projects': [], 'clis': {}, 'minutes': 60, 'longest': 1440}, 'now': 1, 'data': {'projects': []}})
        self.assertIn('It is too long', said(tree))
        self.assertIn('aria-disabled', self.button(tree, 'reply'))

    def test_r13_with_the_main_copy_busy_it_says_that_the_order_goes_to_another(self):
        busy = dict(ORDER, state='running', to=None)
        words = said(self.drawn(orders=[busy], folders=(FOLDER, SIDE)))
        self.assertIn('Another order works in shop · main. This one goes to shop · side · try.', words)
        self.assertNotIn('Another order works', said(self.drawn(orders=[ORDER], folders=(FOLDER, SIDE))))
        type_ = "for (const work of heard.input) work({ target: { dataset: { order: 'text' }, value: 'x' } });"
        tree = self.drawn(orders=[busy], script=type_)
        self.assertIn('Missing: a folder where no other order works.', said(tree))
        self.assertIn('aria-disabled', self.button(tree, 'orders-send'))

    def test_r16_what_is_sent_empties_the_draft_of_its_own_order(self):
        tree = self.drawn(orders=[ORDER, dict(ORDER, id='o-2')], script='''const write = (value) => { for (const work of heard.input) work({ target: { dataset: { order: 'more-text' }, value } }); };
          for (const id of ['o-1', 'o-2']) { orders.acts['orders-see']({ root: '/shop', id }); write(`For ${id}`); }
          known.others['order-more'].then({ project: '/shop', action: 'order-more', output: '{"id": "o-3"}' }, { order: 'o-1' });
          const both = ['o-1', 'o-2'].map((id) => { orders.acts['orders-see']({ root: '/shop', id }); return draw(); }); draw = () => ['div', {}, ...both];''')
        self.assertEqual([said(one) for one in under(tree, 'textarea')], ['', 'For o-2'])

    def test_r17_a_cli_that_cannot_leave_out_the_settings_is_not_offered_a_new_feature_and_it_says_why(self):
        clis = {'claude': {'why': None, 'may': ['write'], 'lacks': ['--setting-sources user']}, 'codex': pages.FINE}
        for kind, out in (('order', False), ('order-new', True)):
            tree = self.drawn(clis=clis, script="orders.acts['orders-set']({ field: 'may', value: 'write' }); orders.acts['orders-set']({ field: 'kind', value: '%s' });" % kind)
            claude = next(one[1] for one in under(tree, 'button') if said(one) == 'Claude Code')
            self.assertEqual(('disabled' in claude, 'lacks what is needed to limit it: --setting-sources user' in said(tree)), (out, out))

    def test_r17_a_spec_that_does_not_wait_has_no_tick_in_the_list(self):
        one = dict(ORDER, new=True, added=['F-2'], moved=[], spec={'why': 'check', 'said': []})
        for status, word, mark in (('pending', 'does not wait for you yet', None), ('spec_ready', 'Ended', 'good')):
            [row] = under(under(self.drawn(one, features=[{'key': 'F-2', 'id': 'F-2', 'title': 'Books', 'status': status, 'spec': 'specs/F-2'}]), 'nav')[0], 'li')
            self.assertIn(word, said(row))
            self.assertEqual(under(row, 'svg')[0][1]['class'].split()[1:], [mark] if mark else [])

    def test_r17_correcting_a_spec_asks_for_permission_to_write(self):
        one = dict(ORDER, may='read', new=True, added=['F-2'], spec={'why': 'check', 'said': []})
        chosen = [said(each) for each in under(self.drawn(one, script="orders.acts['orders-mend']();"), 'button') if each[1].get('data-field') == 'more-may' and each[1]['aria-pressed'] == 'true']
        self.assertEqual(chosen, ['Change files'])

    def test_r17_what_it_approved_in_another_copy_says_in_which(self):
        moved = [{'id': 'F-%d' % at, 'status': 'done', 'folder': folder} for at, folder in enumerate(('/shop', '/side', '/shop/in', ''))]
        self.assertIn('It left F-0, F-1 (shop · side · try), F-2 (shop · /shop/in), F-3 approved', said(self.drawn(dict(ORDER, moved=moved), folders=(FOLDER, SIDE))))

    def test_r13_a_late_answer_of_another_order_is_not_shown(self):
        tree = self.drawn(orders=[ORDER, dict(ORDER, id='o-2')], script='''let late; player.page.get = (path) => (path.includes('o-1') ? new Promise((done) => { late = done; }) : Promise.resolve({ id: 'o-2', text: 'x', reply: 'The second.' }));
          orders.acts['orders-see']({ root: '/shop', id: 'o-1' }); orders.acts['orders-see']({ root: '/shop', id: 'o-2' });
          late({ id: 'o-1', text: 'x', reply: 'The first.' }); await new Promise((done) => setImmediate(done));''')
        self.assertIn('The second.', said(tree))
        self.assertNotIn('The first.', said(tree))

    def test_r20_only_the_word_of_the_state_is_read_aloud(self):
        tree = under(self.drawn(dict(ORDER, state='running', to=None)), name='now')[0]
        self.assertNotIn('role', tree[1])
        self.assertEqual([said(one) for one in under(tree, 'span') if one[1].get('role') == 'status'], ['Running'])

    def test_r13_opening_an_order_brings_it_into_view_and_reads_its_answer(self):
        at, left = self.run_page('''const read = await import('./read.js'); const at = []; globalThis.scrollTo = (...given) => at.push(given);
          input.data.projects[0].reports = [{ id: 'answer', order: 'o-1', own: true, at: 2 }, { id: 'other', order: 'o-1', at: 4 }, { id: 'ask', order: 'o-1', ask: '?', at: 3 }]; read.connect(page);
          orders.acts['orders-see']({ root: '/shop', id: 'o-1' }); await new Promise((done) => setImmediate(done));
          console.log(JSON.stringify([at, kept['smff-read']]));''',
                                 {'said': {'projects': [{'root': '/shop', 'folders': [FOLDER], 'orders': [ORDER]}], 'clis': {}, 'minutes': 60, 'longest': 1440}, 'now': 1,
                                  'data': {'projects': [{'root': '/shop', 'name': 'shop', 'features': []}]}, 'one': dict(ORDER, text='x', reply='Yes.')})
        self.assertEqual(at[-1:], [[0, 0]])
        self.assertEqual(left, '["answer"]', 'only its answer was read')

    def test_r20_a_long_word_breaks_and_the_list_stays_beside_the_order(self):
        css = (self.folder / 'orders/orders.css').read_text()
        self.assertRegex(css, r'\.orders \.sheet \{[^}]*overflow-wrap: anywhere')
        self.assertRegex(css, r'\.orders \.papers \{[^}]*position: sticky;[^}]*max-height')
        self.assertRegex(css.partition('@media (max-width: 899px)')[2], r'\.orders \.papers \{[^}]*position: static; max-height: none')


class CalledTests(PanelOrdersTest):
    def test_r13_two_orders_that_begin_the_same_are_told_apart_and_say_their_feature(self):
        self.does(pages.WAITS + 'say()')
        begins = 'Read AGENTS.md first. You are working on this shop with another agent. '
        first = self.send(text=begins + 'Look at the taxes.', feature='F-1')
        self.assertEqual(self.orders()[0]['title'], begins + 'Look at the taxes.')
        (self.ran / 'go').write_text('')
        self.ended(first)
        second = self.send(text=begins + 'Look at the cards.')
        self.assertEqual({one['id']: one['title'] for one in self.orders()}, {first: 'Look at the taxes.', second: 'Look at the cards.'})
        told = [one['orders'] for one in self.data('/agents')['projects'][0]['agents']]
        said = sorted(([order for _, order, _ in one] for one in told), key=lambda one: one[0]['order'])  # ids are times
        self.assertEqual(said, [[{'order': first, 'title': 'Look at the taxes.', 'feature': 'F-1'}], [{'order': second, 'title': 'Look at the cards.', 'feature': None}]])

    def test_r13_a_session_has_each_of_its_orders_with_its_start(self):
        first = self.send(text='Look.')
        self.ended(first)
        second = self.send('order-more', order=first, text='Go on.')
        self.ended(second)
        [one] = self.data('/agents')['projects'][0]['agents']
        self.assertEqual([order['order'] for _, order, _ in one['orders']], [first, second])
        self.assertEqual([(at, to) for at, _, to in one['orders']], [(self.one(name)['from'], self.one(name)['to']) for name in (first, second)])

    def test_r13_an_order_that_ended_is_not_at_work_when_the_log_lacks_its_end(self):
        name = self.send()
        self.ended(name)
        [one] = self.orders()
        line = {'session': one['session'], 'agent': 'claude-code', 'id': None, 'type': None, 'feature': None}
        begun = [dict(line, event='turn started', at=one['from']), dict(line, event='agent started', id='x', type='Explore', at=one['from'])]
        raw = {'features': [], 'events': begun}
        for turned, more in ((raw, ['turn finished', 'session finished']), (dict(raw, events=begun + [dict(line, event='turn finished', at=one['to'])]), [])):
            told = self.server.projects.worked(str(self.shop), turned)
            self.assertEqual([each['event'] for each in told['events'][len(turned['events']):]], more)
        told = self.server.projects.worked(str(self.shop), raw)
        self.assertEqual([(each['working'], each['turns'][-1][1] if each['kind'] == 'session' else each['to']) for each, _ in panel_swarm.worked(told, one['to'] + 60)], [(False, one['to'])] * 2)
        later = dict(raw, events=begun + [dict(line, event='turn started', at=one['to'] + 5)])
        self.assertIn((True, 'session'), [(each['working'], each['kind']) for each, _ in panel_swarm.worked(self.server.projects.worked(str(self.shop), later), one['to'] + 60)], 'the person goes on with it')


if __name__ == '__main__':
    main()
