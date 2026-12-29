"""What the page that creates a project (.agents/create/) never sends twice, nor loses, and what it says of a step that did not go well."""
from unittest import main

from panel_page import PageTest, said, under
import test_panel_create_states as states
import test_panel_order_page as pages

SIGN = '<!-- smff:write Who agreed -->'
AGREE = {'step': 'agree', 'page': '# Tools\n\n' + SIGN + '\n', 'can': ['order', 'order-more', 'create-agree', 'create-own']}
ORDER = dict(pages.ORDER, may='write', minutes=20, folder='/code/tools')
CHANGE = 'Change it.\n\nThe person says:\n\n'
FAILED = {'id': 'o-1', 'reply': None, 'text': CHANGE + 'Only one street.'}
STAYS, HALF = 'What it wrote stays', 'did not write it all'


class GuardTests(PageTest):
    does = states.StateTests.does
    OWN = states.StateTests.OWN + r"""
page.last = player.page.last = () => ({ projects: [{ root: '/code/shop', name: 'shop' }], actions: input.actions || [] });
globalThis.document.getElementById = () => Object.assign(new Element('dialog'), { close() {} });
Date.now = () => 4600000;
const acts = [], { others } = known; let wait = null;
page.tell = player.page.tell = async (path, body) => { asks.push(path); if (path === '/act') acts.push(body); if (wait && path !== '/act') await wait; return { said: path === '/act' ? { code: 'c', command: 'x', text: '' } : input.place }; };
const press = async (name, given = {}) => { create.acts[name](given); await calm(); };
const sheet = (name, given) => ['div', {}, ...[others[name].confirming(given)].flat(9).filter(Boolean).map(flat)];
const looks = () => asks.filter((path) => path.startsWith('/place')).length;
const fill = async () => { await open(null); type('name', 'tools'); type('holder', '/code'); type('words', 'Lend.'); };
"""

    def seen(self, script="end(await open('/code/tools'));", typed=None, actions=(), **more):
        run = self.run_page
        self.run_page = lambda script, given: run(script, dict(given, typed=typed, actions=list(actions)))
        try:
            return states.StateTests.seen(self, script, **more)
        finally:
            del self.run_page

    def test_r7_a_page_that_changed_after_it_was_agreed_to_says_that_the_agreement_does_not_count(self):
        for language, words in (('en', 'that agreement no longer counts'), ('es', 'ese acuerdo ya no vale')):
            self.assertIn(words, said(self.seen(language=language, **dict(AGREE, page='# Tools\n\nAna, 2026-01-01\n'))))
            self.assertNotIn(words, said(self.seen(language=language, **AGREE)))
            self.assertNotIn(words, said(self.seen(language=language, **dict(AGREE, page='Eve', signed=True))), 'nobody agreed here')

    def test_r5_an_order_that_ended_without_writing_it_all_says_so_before_another_is_paid(self):
        left = {'what': 'places', 'count': 1, 'places': [['DESIGN.md', 4, 'Parts']]}
        one = {'id': 'o-1', 'reply': None, 'text': 'Write it.'}
        for language, words in (('en', HALF), ('es', 'no lo escribió todo')):
            self.assertIn(words, said(self.seen(orders=[ORDER], one=one, left=left, language=language)))
            self.assertIn(words, said(self.seen(orders=[ORDER], one=one, left=left, step='rest', language=language)))
            self.assertNotIn(words, said(self.seen(orders=[ORDER], one=dict(one, text='The page.'), left=left, step='rest', language=language)), 'it was the order of the page')
            self.assertNotIn(words, said(self.seen(left=left, language=language)), 'nothing was asked yet')
        self.assertNotIn(HALF, said(self.seen(orders=[ORDER], one=FAILED, **AGREE)), 'the change was written')

    def test_r5_how_an_order_ended_is_told_only_in_its_step(self):
        limit = [dict(ORDER, state='limit')]
        first = {'id': 'o-1', 'reply': None, 'text': 'Write it.'}
        self.assertIn(STAYS, said(self.seen(orders=limit, one=first)))
        self.assertIn(STAYS, said(self.seen(orders=limit, one=first, **AGREE)), 'it wrote a page that may lack something')
        self.assertIn(STAYS, said(self.seen(orders=limit, one=dict(first, text='Write the rest.'), step='finish', order=None)))
        self.assertIn(STAYS, said(self.seen(orders=limit, one=FAILED, **AGREE)))
        self.assertNotIn(STAYS, said(self.seen(orders=limit, one=FAILED, step='rest', order='Write the rest.')))
        self.assertIn(STAYS, said(self.seen(orders=limit, one=dict(first, text='Write the rest.'), step='rest', order='Write the rest.')))
        later = "await open('/code/tools'); answers.orders.projects[0].orders.unshift({ ...answers.orders.projects[0].orders[0], id: 'o-2' }); input.one = null; create.ask(); await calm(); end(draw());"
        self.assertNotIn(STAYS, said(self.seen(later, orders=limit, one=FAILED, **AGREE)), 'the text of the last one could not be read')

    def test_r6_a_change_that_failed_is_still_in_its_field(self):
        for state, words in (('fail', 'Only one street.'), ('limit', 'Only one street.'), ('pass', '')):
            tree = self.seen(orders=[dict(ORDER, state=state)], one=FAILED, **AGREE)
            self.assertEqual([said(one) for one in under(tree, 'textarea')], [words])
            self.assertEqual(self.does(tree)['create-change'], None if words else 'true')
        tree = self.seen("await open('/code/tools'); type('change', ''); end(draw());", orders=[dict(ORDER, state='fail')], one=FAILED, **AGREE)
        self.assertEqual(said(under(tree, 'textarea')[0]), '', 'the person took it out')

    def test_r6_who_agrees_with_a_change_that_was_not_sent_is_told(self):
        script = "await open('/code/tools'); type('change', input.typed); end(sheet('create-agree', { given: { by: 'Ada' } }));"
        for language, words in (('en', 'you agree without it'), ('es', 'la aceptas sin él')):
            self.assertIn(words, said(self.seen(script, 'No chat.', language=language, **AGREE)))
            self.assertNotIn(words, said(self.seen(script, ' ', language=language, **AGREE)))

    def test_r6_who_agrees_with_a_change_that_failed_and_came_back_is_told(self):
        script = "await open('/code/tools'); end(sheet('create-agree', { given: { by: 'Ada' } }));"
        for state, told in (('fail', self.assertIn), ('pass', self.assertNotIn)):
            told('you agree without it', said(self.seen(script, orders=[dict(ORDER, state=state)], one=FAILED, **AGREE)))

    def test_r5_a_confirmation_that_waits_does_not_serve_after_another_view_sent_an_order(self):
        script = """await open('/code/tools'); await press('create-order'); const { ready } = await import('./act.js'); const first = ready[0].given.folder;
          create.ask(); await calm(); const same = ready[0].given.folder; answers.orders.projects[0].orders.unshift(input.typed); create.ask(); await calm(); end([first, same, ready[0].given.folder]);"""
        self.assertEqual(self.seen(script, dict(ORDER, id='o-2'), orders=[ORDER]), ['/code/tools', '/code/tools', ''], 'the server refuses it without a folder')

    def test_r2_a_place_that_does_not_serve_says_what_is_true_of_a_new_project(self):
        script = "await fill(); await press('create-send'); end([draw(), looks(), acts, asks.filter((path) => path === '/create').length]);"
        for why, words in (('gone', 'The folder that will hold it is not there'), ('closed', 'or cannot be written'), ('name', 'does not serve on every computer'), ('silent', 'does not answer')):
            tree, asked, acts, lists = self.seen(script, place={'folder': '/code/tools', 'why': why, 'warn': None, 'left': []})
            self.assertIn(words, said(tree))
            self.assertEqual((asked, acts, lists), (1, [], 2))
            self.assertIsNone(self.does(tree)['create-send'], 'it can be looked at again')
        *_, lists = self.seen(script, place={'folder': '/code/tools', 'why': 'begun', 'warn': None, 'left': []})
        self.assertEqual(lists, 3, 'to go on with it, the list is read again')

    def test_r4_a_main_button_that_does_not_work_says_why(self):
        tree = self.seen("await open('/code/tools'); type('by', ' '); end(draw());", **AGREE)
        self.assertEqual(self.does(tree)['create-agree'], 'true')
        self.assertIn('Missing: the name.', said(tree))
        self.assertNotIn('Missing', said(self.seen(**AGREE)))
        tree = self.seen(step='finish', can=['create-finish'])
        self.assertEqual(self.does(tree)['create-finish'], 'true')
        self.assertIn('Missing: a program.', said(tree))
        tree = self.seen("await open('/code/tools'); await press('create-program', { id: 'codex' }); end(draw());", step='finish', can=['create-finish'])
        self.assertNotIn('Missing', said(tree))
        self.assertIsNone(self.does(tree)['create-finish'])
        self.assertIn('Reading', said(self.seen(folders=())))

    def test_r4_a_name_that_is_written_while_the_first_one_is_looked_at_can_be_sent(self):
        during, after, asked = self.seen("""await fill(); let free; wait = new Promise((done) => { free = done; }); await press('create-send'); const during = draw();
          await press('create-send'); type('name', 'other'); const after = draw(); end([during, after, looks()]);""", place={'folder': '/code/tools', 'why': None, 'warn': None, 'left': []})
        self.assertEqual((self.does(during)['create-send'], self.does(after)['create-send'], asked), ('true', None, 1))
        self.assertIn('Reading', said(during))

    def test_r10_a_setting_up_that_failed_is_said_on_the_page(self):
        def tree(state, project='/code/tools', action='create-finish', **more):
            return said(self.seen(actions=[{'id': 'c', 'project': project, 'action': action, 'state': state}], step='finish', can=['create-finish'], **more))
        for state in ('fail', 'limit', 'lost'):
            self.assertIn('The setting up failed, and the project is as it was', tree(state))
        self.assertIn('La preparación falló', tree('fail', language='es'))
        self.assertNotIn('is as it was', tree('fail', clis='codex'), 'it was cut while the files were put there')
        for other in (tree('pass'), tree('fail', project='/code/shop'), tree('fail', action='create-agree')):
            self.assertNotIn('failed', other)

    # What pays, or loses something

    def test_r5_nothing_is_asked_for_while_the_page_reads_how_the_project_is(self):
        for name, state in (('create-agree', AGREE), ('create-order', {}), ('create-own', {})):
            sent, before, tree = self.seen("""await open('/code/tools'); create.acts['create-look'](); create.acts[input.typed]({}); const tree = draw(); const before = acts.length; await calm();
              const none = acts.length; await press(input.typed); end([none, acts.length, tree]);""", name, **state)
            self.assertEqual((sent, before), (0, 1), name)
            self.assertEqual(self.does(tree)[name], 'true')

    def test_r5_what_lacks_something_is_not_sent_even_if_its_button_is_pressed(self):
        for script in ("await open(null); await press('create-send');", "await fill(); type('words', ' '); await press('create-send');"):
            self.assertEqual(self.seen(script + ' end([looks(), acts]);'), [0, []])
        place = {'folder': '/code/tools', 'why': None, 'warn': None, 'left': []}
        self.assertEqual(self.seen("await fill(); await press('create-send'); end([looks(), acts]);", place=place), [1, [{'action': 'create', 'project': '/code/tools', 'text': 'Lend.'}]])
        self.assertEqual(self.seen("await open('/code/tools'); type('by', ' '); await press('create-agree'); type('change', ' '); await press('create-change'); end(acts);", **AGREE), [])
        self.assertEqual(self.seen("await open('/code/tools'); await press('create-finish'); end(acts);", step='finish', can=['create-finish']), [])
        self.assertEqual(self.seen("await open('/code/tools'); await press('create-order'); end(acts);", folders=()), [])

    def test_r2_who_goes_on_writing_while_the_place_is_looked_at_is_not_interrupted(self):
        for change in ("type('words', 'Lend and sell.')", "type('name', 'other')", "create.acts['create-go']({ root: '/code/tools' })", "location.hash = '#s/projects'"):
            script = "await fill(); let free; wait = new Promise((done) => { free = done; }); await press('create-send'); " + change + "; free(); await calm(); end(acts);"
            self.assertEqual(self.seen(script, place={'folder': '/code/tools', 'why': None, 'warn': None, 'left': []}), [], change)

    def test_r2_the_reason_against_a_place_goes_when_it_is_written_again(self):
        for name in ('name', 'holder'):
            before, after = self.seen("await fill(); await press('create-send'); const before = draw(); type(input.typed, '/else'); end([before, draw()]);", name, place={'folder': None, 'why': 'taken', 'warn': None, 'left': []})
            self.assertIn('Something is there', said(before))
            self.assertNotIn('Something is there', said(after))

    def test_r6_an_order_goes_on_only_with_the_session_of_the_same_agent(self):
        script = "await open('/code/tools'); type('change', 'No chat.'); if (input.typed) await press('create-cli', { id: input.typed }); await press('create-change'); end(acts);"
        both = {'claude': pages.FINE, 'codex': pages.FINE}
        [more] = self.seen(script, None, orders=[ORDER], agents=both, one=FAILED, **AGREE)
        self.assertEqual((more['action'], more['order'], more['text']), ('order-more', 'o-1', 'The person says:\n\nNo chat.'))
        for cli, order in (('codex', ORDER), (None, dict(ORDER, session=None))):
            [new] = self.seen(script, cli, orders=[order], agents=both, one=FAILED, **AGREE)
            self.assertEqual((new['action'], new['cli'], new['text']), ('order', cli or 'claude', 'Write it.\n\nThe person says:\n\nNo chat.'))

    def test_r4_only_what_was_sent_leaves_its_field(self):
        script = """await fill(); others.create.then({ action: 'create', project: '/code/tools' }, { text: input.typed }); await calm(); create.acts['create-open'](); await calm(); end(draw());"""
        for text, left in (('Lend.', ['', '']), ('Another.', ['tools', 'Lend.'])):
            tree = self.seen(script, text)
            self.assertEqual([under(tree, 'input')[0][1]['value'], said(under(tree, 'textarea')[0])], left)
        script = """await open('/code/tools'); type('change', 'No chat.'); await press('create-change'); others['create-own'].then({ action: 'order', project: '/code/tools' }, { text: input.typed }); await calm(); end(draw());"""
        for text, left in (('The person says:\n\nNo chat.', ''), ('The person says:\n\nOther.', 'No chat.')):
            self.assertEqual(said(under(self.seen(script, text, **AGREE), 'textarea')[0]), left)

    def test_r5_an_order_that_was_sent_from_another_view_does_not_come_here(self):
        self.assertNotIn('/create', self.seen("draw(); location.hash = '#s/orders'; others.order.then({ action: 'order', project: '/code/tools', id: 'c' }, { text: 'x' }); await calm(); end(location.hash);"))

    def test_r2_r6_nothing_that_is_hidden_is_shown_as_if_it_were_not(self):
        tree = self.seen("end(sheet('create', { seen: { folder: '/code/a\\u202eb', warn: null, left: [] }, text: 'Lend.', hidden: 2 }));")
        self.assertIn('/code/a<U+202E>b', said(tree))
        self.assertIn('2 characters that cannot be seen', said(tree))
        self.assertEqual(said(under(self.seen("end(await open('/code/a\\u202eb'));"), 'code')[0]), '/code/a<U+202E>b')
        [raw] = [one for one in under(self.seen(**AGREE), 'details') if 'All its text' in said(one)]
        self.assertIn(SIGN, said(raw))

    def test_r8_r13_what_mends_and_what_keeps_the_start_can_be_copied(self):
        tree = self.seen(strange=[{'path': 'AGENTS.md', 'what': 'changed'}], mend='create --mend=x')
        self.assertIn('add-copy', self.does(tree))
        for commit, there in (('git commit', True), (None, False)):
            self.assertEqual('create-go' in self.does(self.seen("await open(null); end(draw());", step='done', commit=commit, can=[])), there)


if __name__ == '__main__':
    main()
