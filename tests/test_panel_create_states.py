"""What the page that creates a project (.agents/create/) says and offers in each state, run with node with what the server would say."""
import inspect
import re
from unittest import main

from panel_page import PageTest, said, under
import test_panel_order_page as pages

import create_files  # noqa: E402
import panel_look  # noqa: E402

PLACE = re.compile("'([a-z]+)'")
STATE = {'root': '/code/tools', 'why': None, 'step': 'brief', 'left': None, 'faults': [], 'strange': [], 'page': '# Tools\n\nIt lends.\n', 'digest': 'd1', 'hidden': 0, 'signed': False, 'old': False, 'order': 'Write it.', 'change': 'The person says:\n\n',
         'own': 'Read it.', 'mend': None, 'commit': None, 'clis': None, 'can': ['order', 'order-more', 'create-own']}


class StateTests(PageTest):
    OWN = pages.StateTests.OWN.split("const player")[0].replace('get: () => false', 'get: () => Boolean(globalThis.there)') + r"""
const [player, known] = [await import('./play.js'), await import('./act-known.js')];
await import('./orders/orders.js'); await import('./create/create.js');
const { create } = player.plugged;
const asks = [], focused = [];
let answers = input.answers, holds = null;
globalThis.document.querySelector = (what) => ({ focus: () => focused.push(what) });
globalThis.requestAnimationFrame = (work) => { work(); return 0; };
globalThis.location = { hash: '#s/create' }; globalThis.scrollTo = () => {};
const page = { draw() {}, ask() {}, last: () => ({ projects: [{ root: '/code/shop', name: 'shop' }], actions: [] }), tell: async (path) => { asks.push(path); return { said: input.place }; },
  get: async (path) => { asks.push(path); if (path.startsWith('/order?')) return input.one; if (holds && path.includes('project=')) await holds; return structuredClone(path === '/orders' ? answers.orders : answers.create); } };
Object.assign(player.page, page); known.join(page);
const calm = async () => { for (let turn = 0; turn < 20; turn += 1) await new Promise((done) => setImmediate(done)); };
const draw = () => ['div', {}, ...create.draw(page.last(), 4600).map(flat)];
const type = (name, value) => { for (const work of heard.input) work({ target: { dataset: { create: name }, value } }); };
const open = async (root) => { draw(); create.acts[root ? 'create-go' : 'create-open']({ root }); await calm(); return draw(); };
const end = (value) => console.log(JSON.stringify(value));
"""

    def seen(self, script="end(await open('/code/tools'));", orders=(), agents=None, one=None, place=None, language='en', folders=({'path': '/code/tools', 'name': 'tools'},), **state):
        clis = agents or {'claude': pages.FINE, 'codex': dict(pages.FINE, why='absent', may=[])}
        return self.run_page(script, {'language': language, 'one': one, 'place': place, 'answers': {
            'create': {'projects': [dict(STATE, **state)], 'programs': ['claude-code', 'codex', 'cursor'], 'name': 'Ada'},
            'orders': {'projects': [{'root': '/code/tools', 'folders': list(folders), 'orders': list(orders)}], 'clis': clis, 'minutes': 60, 'longest': 1440}}})

    def does(self, tree):
        return {one[1]['data-do']: one[1].get('aria-disabled') for one in under(tree, 'button')}

    def test_r6_a_page_that_somebody_else_signed_cannot_be_agreed_and_the_change_is_ready(self):
        tree = self.seen(step='agree', signed=True, can=['order'])
        self.assertIn('Somebody else signed the page', said(tree))
        self.assertNotIn('create-agree', self.does(tree))
        self.assertEqual([said(one) for one in under(tree, 'textarea')], ['Take out the signature and leave the last line as it was.'])
        self.assertIsNone(self.does(tree)['create-change'])

    def test_r7_documents_of_the_page_of_before_are_asked_for_again_or_kept(self):
        tree = self.seen(step='finish', old=True, can=['order', 'create-finish'])
        self.assertIn('The documents are of the page of before', said(tree))
        self.assertEqual([one[1]['data-do'] for one in under(tree, 'button', 'main') if 'main' in one[1].get('class', '')], ['create-order'])
        self.assertIn('create-finish', self.does(tree))

    def test_r9_after_a_cut_setting_up_the_programs_are_those_and_no_order_is_offered(self):
        tree = self.seen(step='finish', clis='codex,cursor', order=None, change=None, can=['create-finish'])
        self.assertIn('It was cut halfway', said(tree))
        chips = [(said(one), one[1].get('aria-pressed'), 'disabled' in one[1]) for one in under(tree, 'button') if one[1]['data-do'] == 'create-program']
        self.assertEqual(chips, [('Claude Code', 'false', True), ('Codex', 'true', True), ('Cursor', 'true', True)])
        self.assertNotIn('create-order', self.does(tree))

    def test_r8_once_the_setting_up_began_no_order_is_offered_and_it_says_what_to_do(self):
        left = {'what': 'places', 'count': 1, 'places': [['README.md', 2, 'What it is']]}
        for state in ({'step': 'brief', 'left': left}, {'step': 'agree', 'can': ['create-agree', 'create-own']}, {'step': 'agree', 'signed': True}, {'step': 'rest', 'left': left, 'faults': [['F-1', 'id']]}):
            for language, words in (('en', 'no more orders are sent'), ('es', 'no se envían más órdenes')):
                tree = self.seen(language=language, **dict(dict(why='begins: hooks', order=None, change=None, clis='codex', can=['create-own']), **state))
                self.assertIn(words, said(tree))
                self.assertEqual(under(tree, 'textarea'), [])
                self.assertFalse({'create-order', 'create-change'} & set(self.does(tree)))
                self.assertIn('create-own', self.does(tree))
                self.assertEqual('create-agree' in self.does(tree), 'create-agree' in state.get('can', ()))
                self.assertEqual('README.md:2' in said(tree), 'left' in state)
                self.assertEqual('F-1 id' in said(tree), 'faults' in state)

    def test_r7_the_faults_of_the_list_are_named(self):
        self.assertIn('has faults: F-1 id, features.', said(self.seen(step='rest', faults=[['F-1', 'id'], ['', 'features']])))

    def test_r11_what_another_agent_finished_is_never_called_ready(self):
        own = self.seen(step='own', left={'what': 'places', 'count': 1, 'places': [['DESIGN.md', 4, 'Parts']]}, can=[])
        self.assertIn('DESIGN.md:4', said(own))
        ended = self.seen(step='ended', commit='git commit', can=[])
        self.assertIn('Finished, not checked by the panel', said(ended))
        self.assertIn('git commit', said(ended))
        self.assertNotIn('ready', said(ended))
        self.assertEqual(under(ended, 'ol'), [], 'no step says that it was checked')

    def test_r4_a_step_that_is_not_known_says_why_and_a_button_looks_again(self):
        for why, words in (('silent', 'It does not answer'), ('stuck', 'Three folders do not answer'), ('.agents/x: <b>odd</b>', '.agents/x: <b>odd</b>')):
            tree = self.seen(**dict(dict.fromkeys(STATE), root='/code/tools', why=why, can=[]))
            self.assertIn(words, said(tree))
            self.assertIn('create-look', self.does(tree))

    def test_r5_while_an_agent_works_only_stopping_is_offered_and_one_that_failed_says_so(self):
        order = dict(pages.ORDER, may='write', minutes=20, state='running', to=None)
        tree = self.seen(orders=[order])
        self.assertIn('Claude Code: Running', said(tree))
        self.assertEqual([one for one in self.does(tree) if one not in ('create-open', 'create-go')], ['create-stop'])
        tree = self.seen(orders=[dict(order, state='limit', to=2000)], one={'id': 'o-1', 'reply': None}, left={'what': 'places', 'count': 2, 'places': []})
        self.assertIn('What it wrote stays', said(tree))
        self.assertIsNone(self.does(tree)['create-order'])

    def test_r5_an_order_waits_until_the_panel_has_read_the_new_project(self):
        self.assertEqual(self.does(self.seen(folders=()))['create-order'], 'true')

    def test_r2_a_slash_in_the_name_does_not_become_part_of_the_folder(self):
        tree, asked = self.seen("""await open(null); type('name', 'a/b'); type('words', 'Lend.');
          await create.acts['create-send'](); end([draw(), asks]);""", place={'why': 'gone'})
        self.assertIn('That name', said(tree))
        self.assertFalse(any(path.startswith('/place') for path in asked))

    def test_r2_r12_the_place_is_warned_about_before_and_the_folder_of_the_server_is_the_one_sent(self):
        tree, sent, asks = self.seen("""const act = await import('./act.js'); globalThis.document.getElementById = () => new Element('dialog'); await open(null); type('name', 'tools'); type('holder', '/link//'); type('words', 'Lend.');
          await create.acts['create-send'](); await calm(); end([['div', {}, ...others()], 0, asks]);""".replace("...others()", "flat(known.others.create.confirming({ seen: input.place, text: 'Lend.', hidden: 0 }).flat(9).reduce((all, one) => { if (one) all.append(one); return all; }, new Element('div')))"),
            place={'folder': '/code/tools', 'why': None, 'warn': 'icloud', 'left': ['/code/.smff-1']})
        self.assertEqual([one for one in asks if one.startswith('/place')], ['/place?folder=%2Flink%2Ftools'])
        for words in ('/code/tools', 'iCloud copies that folder', '/code/.smff-1', 'Lend.'):
            self.assertIn(words, said(tree))

    def test_r5_what_does_not_fit_in_a_request_is_said_before_the_folder_is_made(self):
        for words in ("'x'.repeat(40001)", r"'\n'.repeat(35000)"):
            tree = self.seen("await open(null); type('name', 'tools'); type('words', " + words + "); end(draw());")
            self.assertIn('a shorter text: 40 KB fit', said(tree))
            self.assertEqual(self.does(tree)['create-send'], 'true')
        tree = self.seen(r"await open('/code/tools'); type('change', '\n'.repeat(33000) + 'x'); end(draw());", step='agree', can=['order', 'create-agree'])
        self.assertIn('It is too long', said(tree))
        self.assertEqual(self.does(tree)['create-change'], 'true')

    def test_r4_a_late_answer_clears_nothing_that_is_written_nor_moves_the_focus(self):
        before, after, focus = self.seen("""await open('/code/tools'); type('change', 'Shorter'); type('by', 'Eve'); const before = draw(); const moved = focused.length;
          let free; holds = new Promise((done) => { free = done; }); create.ask(); await calm(); type('change', 'Shorter, please'); answers.create.name = 'Other'; free(); await calm(); const after = draw(); end([before, after, focused.length - moved]);""", step='agree', can=['order', 'create-agree'])
        self.assertEqual(focus, 0)
        self.assertEqual([one[1]['value'] for one in under(after, 'input')], ['Eve'])
        self.assertEqual(said(under(after, 'textarea')[0]), 'Shorter, please')
        self.assertEqual(under(before, 'textarea')[0][1]['data-key'], under(after, 'textarea')[0][1]['data-key'], 'it is the same field')

    def test_r6_what_the_agent_says_is_open_once_and_then_as_the_person_leaves_it(self):
        first, later = self.seen("""const first = await open('/code/tools'); globalThis.there = true; end([first, draw()]);""",
                                 step='agree', orders=[dict(pages.ORDER, may='write')], one={'id': 'o-1', 'reply': 'Who?'})
        self.assertEqual(['open' in one[1] for tree in (first, later) for one in under(tree, 'details') if one[1]['data-key'] == 'answer'], [True, False])

    def test_r4_an_answer_of_another_project_is_not_taken(self):
        tree = self.seen("""const free = {}, { get } = player.page; player.page.get = async (path) => { const said = await get(path); if (path.includes('project=')) await new Promise((done) => { free[path] = done; });
          return path.includes('late') ? { ...said, projects: [{ ...said.projects[0], step: 'done', commit: 'git late' }] } : said; };
          draw(); create.acts['create-go']({ root: '/code/late' }); await calm(); create.acts['create-go']({ root: '/code/tools' }); await calm(); free['/create?project=%2Fcode%2Ftools'](); await calm(); free['/create?project=%2Fcode%2Flate'](); await calm(); end(draw());""")
        self.assertIn('Ask for the page', said(tree))
        self.assertNotIn('git late', said(tree))

    def test_r4_a_page_that_changed_under_the_reader_is_said(self):
        tree = self.seen("await open('/code/tools'); answers.create.projects[0] = { ...answers.create.projects[0], digest: 'd2', page: 'Other' }; create.ask(); await calm(); end(draw());", step='agree', can=['order', 'create-agree'])
        self.assertIn('Other', said(tree))
        self.assertIn('changed', said(tree))

    def test_r13_both_languages_say_the_whole_of_each_step(self):
        for state in ({}, {'step': 'agree'}, {'step': 'rest'}, {'step': 'finish'}, {'step': 'done', 'commit': 'git commit'}, {'step': 'own'}, {'step': 'ended'}, {'strange': [{'path': 'a.py', 'what': 'new'}]}):
            for language in ('es', 'en'):
                self.assertNotRegex(said(self.seen(language=language, **state)), r'undefined|\[object|\bcreate\.\w|\{\w+\}', (state, language))


class WordTests(PageTest):
    OWN = 'globalThis.document.addEventListener = () => {};\n'

    def test_r2_every_reason_against_a_place_has_its_words(self):
        words = self.run_page("await import('./create/create.js'); const { has } = await import('./text.js'); console.log(JSON.stringify(input.filter((one) => !has(`look.why.${one}`))));", sorted({*panel_look.WHY, *PLACE.findall(inspect.getsource(create_files.place)), 'slow', 'stuck'}))
        self.assertEqual(words, [])


if __name__ == '__main__':
    main()
