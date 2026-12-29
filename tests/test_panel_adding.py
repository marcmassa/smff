"""Adding projects and taking them out on the page (.agents/panel/add.js), run with node: against a panel that is running, and with what the server
would say of the folders that are hard to make."""
import json
import re
import subprocess
from unittest import main

from panel_page import PageTest, said, under
from panel_support import picture
from test_panel_add import AddTest
from test_panel_button import SERVED

import panel_list  # noqa: E402
import git_state  # noqa: E402
import panel_look  # noqa: E402

MORE = r'''
const until = async (words, part = 'act') => { for (let turn = 0; turn < 1500; turn += 1) { if (JSON.stringify(shown(part)).includes(words)) return shown(part); await new Promise((done) => { really.wait(done, 20); }); } throw new Error(`${words} never came: ${JSON.stringify(shown(part)).slice(0, 4000)}`); };
const path = (value) => { for (const work of heard.input) work({ target: { dataset: { folder: 'yes' }, value } }); };
const { shop, api, code } = input;
'''
ALONE = r'''
Object.defineProperty(globalThis, 'navigator', { value: { languages: [input.language || 'en'], clipboard: { writeText: async () => { if (input.closed) throw new Error('no'); } } }, configurable: true });
const heard = {};
document.addEventListener = (name, work) => { heard[name] = work; };
globalThis.addEventListener = () => {};
globalThis.requestAnimationFrame = () => 0;
const { connect, acting } = await import('./act.js');
const add = await import('./add.js');
const asked = [];
const answers = { '/look': input.answer, '/act': { said: { code: 'c', command: 'panel --add=/x', text: '', open: [] } } };
connect({ last: () => input.data, draw() {}, ask() {}, tell: async (path, body) => { asked.push([path, body]); return answers[path]; } });
add.listen();
const drawn = () => ['div', {}, ...acting(9).map(flat)];
const wait = () => new Promise((done) => { setTimeout(done, 5); });
const type = (value) => heard.input({ target: { dataset: { folder: 'yes' }, value } });
const late = []; // looks that wait for the test: `late[0](what it says)`
const slow = () => { Object.defineProperty(answers, '/look', { get: () => new Promise((done) => { late.push(done); }) }); };
const has = (name) => JSON.stringify(drawn()).includes(`"data-do":"${name}"`);
add.acts['add-open']();
type('/x/shop');
'''
SHOP = {'folder': '/x/shop', 'shown': '/x/shop', 'is': 'project', 'of': None, 'why': None, 'left': None, 'programs': [], 'hooks': [], 'command': None, 'can': 'add', 'place': [1, 2]}
FOUND = {'why': None, 'found': [], 'copies': [], 'closed': [], 'end': None, 'last': '/x', 'seen': 3}
NONE = 'Its Git names no program'


class LiveTests(AddTest, PageTest):
    OWN = SERVED + MORE

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        PageTest.setUpClass.__func__(cls)

    def press(self, script):
        return self.run_page(script, {'now': 0, 'address': 'http://' + self.server.address, 'hash': '#{}/projects'.format(self.server.secret),
                                      'shop': str(self.shop), 'api': str(self.api), 'code': str(self.home / 'code')})

    def test_r1_r12_r13_r14_r17_r21_from_a_path_to_the_list_and_back(self):
        subprocess.run(['git', 'init', '-q', str(self.shop)], check=True)
        self.write('.git/hooks/pre-commit', 'x', self.shop)
        still = picture(self.shop)
        first, sure, sent = self.press('''const first = await push('add-open', {}, 'view'); path(shop); await push('add-look'); await push('add-sure'); const sure = await until('--add=');
          await push('act-send'); await until('it is in your list'); end([first, sure, sent]);''')
        self.assertIn('You only see', said(under(first, name='empty')[0]))
        for one in ('Add only what you trust', 'with your permissions', '.git/hooks/pre-commit', '{}, which you see now, is added too'.format(self.project.name), str(self.shop)):
            self.assertIn(one, said(sure))
        self.assertEqual([sorted(one) for one in sent], [['folder'], ['action', 'project'], ['action', 'project'], ['codes']])
        self.assertEqual(self.kept(), [str(self.project), str(self.shop)])
        sure = self.press('''await push('open', { root: shop }, 'view'); await push('add-leave', { root: shop }, 'view'); const sure = await until('--remove='); await push('act-send');
          await until('no longer in your list'); end(sure);''')
        self.assertIn('nothing is deleted', said(sure))
        self.assertEqual(self.kept(), [str(self.project)])
        self.assertEqual(picture(self.shop), still)

    def test_r6_r11_r12_a_search_with_copies_and_only_what_is_chosen_enters(self):
        for folder in (self.shop, self.home / 'code/again'):
            self.manifest(folder, subagents=[{'name': 'one'}])
            self.write('.harness/installed.json', '{}', folder)
            subprocess.run(['git', 'init', '-q', str(folder)], check=True)
            subprocess.run(['git', '-C', str(folder), 'remote', 'add', 'origin', 'https://host.example/shop'], check=True)
        found = self.press('''await push('add-open', {}, 'view'); path(code); await push('add-search'); const found = await push('add-choose', { root: api }); await push('add-sure'); await until('--add=');
          await push('act-send'); await until('it is in your list'); end(found);''')
        self.assertIn('2 projects with SMFF', said(found))
        self.assertIn('1 copy of a project', said(found))
        self.assertIn('a copy of ', said(under(found, 'details')[0]))
        self.assertEqual(self.kept(), [str(self.project), str(self.api)])

    def test_r22_an_order_that_runs_keeps_its_project_and_the_page_names_it(self):
        process = subprocess.Popen(['sleep', '60'])
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        subprocess.run(['git', 'init', '-q', str(self.shop)], check=True)
        self.write('.git/smff/orders/o-7/order.json', json.dumps({'pid': process.pid, 'result': 'running', 'feature': None, 'from': None,
                                                                 'since': git_state.process_start(process.pid)}), self.shop)
        self.listed(self.project, self.shop)
        end = said(self.press('''await push('open', { root: shop }, 'view'); await push('add-leave', { root: shop }, 'view'); await until('--remove='); await push('act-send'); end(await until('o-7'));'''))
        self.assertIn('The list is as it was', end)
        self.assertNotIn('no longer in your list', end)
        self.assertEqual(self.kept(), [str(self.project), str(self.shop)])


class StateTests(PageTest):
    OWN = ALONE

    def drawn(self, answer, what='look', script='', projects=('/p/one',), **more):
        data = {'projects': [{'root': one, 'name': one[3:]} for one in projects], 'actions': [], 'listed': True}
        return self.run_page("add.acts['add-{}']({{}}); await wait(); {} console.log(JSON.stringify(drawn()));".format(what, script), dict({'answer': answer, 'data': data}, **more))

    def one(self, script='', **more):
        return self.drawn({'said': dict(SHOP, **more)}, script=script)

    def sure(self, **more):
        return said(self.one("add.acts['add-sure'](); await wait();", **more))

    def keys(self, start):
        text = (self.folder / 'text-add.js').read_text(encoding='utf-8')
        return {key[len(start):] for key in re.findall(r"^  '([\w.-]+)': \[", text, re.M) if key.startswith(start)}

    def test_r2_r3_each_path_that_is_refused_says_what_to_do_and_offers_nothing(self):
        self.assertEqual(self.keys('look.why.'), {*panel_look.WHY, 'slow', 'busy', 'stuck'})
        for why in self.keys('look.why.'):
            tree = self.drawn({'why': why} if why in ('busy', 'stuck') else {'said': dict(SHOP, **{'is': None, 'can': None, 'why': why})})
            [words] = [said(one) for one in under(tree, 'h3')]
            self.assertTrue(words.endswith('.') and len(words) > 15 and '«' not in words, words)
            self.assertNotIn('add-sure', json.dumps(tree), why)
        self.assertIn('no such option', said(self.drawn({'said': dict(SHOP, **{'is': None, 'can': None, 'why': 'no such option'})})))

    def test_r1_r11_what_cannot_be_added_offers_the_project_that_it_is_of(self):
        for kind in ('worktree', 'inside'):
            tree = self.one(**{'is': kind, 'can': None, 'of': '/x/main'})
            [button] = [one for one in under(tree, 'button') if one[1]['data-do'] == 'add-other']
            self.assertEqual(button[1]['data-path'], '/x/main')
            self.assertNotIn('add-sure', json.dumps(tree))
        command = 'bash /s/bootstrap.sh panel --add /x/shop'
        bare = self.one(**{'is': 'worktree', 'can': None, 'of': '/x/bare', 'command': command})
        self.assertNotIn('add-other', json.dumps(bare))
        copies = self.drawn({'said': dict(FOUND, copies=[{'folder': '/x/shop', 'shown': '/x/shop', 'of': '/x/bare', 'command': command}])}, 'search')
        for tree in (bare, copies):
            self.assertIn('Its repository is not a project', said(tree))
            self.assertIn(command, said(tree))

    def test_r18_r19_r20_what_each_one_needs_is_said_with_its_command_to_copy(self):
        for kind, can, words in (('none', None, 'open your agent in this folder'), ('old', 'add', 'Before you update it'), ('smff', 'add', 'and not SMFF itself')):
            tree = self.one(**{'is': kind, 'can': can, 'command': 'bash <smff>/x'})
            for one in (words, 'bash <smff>/x', 'Change <smff> for the folder of SMFF'):
                self.assertIn(one, said(tree))
            self.assertEqual('add-sure' in json.dumps(tree), bool(can))
        copy, none = "await add.acts['add-copy']({ text: 'x' });", {'said': dict(SHOP, **{'is': 'none', 'can': None, 'command': 'x'})}
        self.assertIn('Copied', said(self.drawn(none, script=copy)))
        self.assertIn('could not be copied', said(self.drawn(none, script=copy, closed=True)))
        half = said(self.one(**{'is': 'half', 'left': {'what': 'places', 'count': 23, 'places': [['PROJECT.md', 4, 'the goal']]}}))
        for one in ('23 places are left', 'PROJECT.md:4', 'the goal', 'and 22 more'):
            self.assertIn(one, half)

    def test_r18_a_folder_that_may_hold_projects_offers_to_search_in_it_before_installing(self):
        tree = self.one(**{'folder': '/real/shop', 'is': 'none', 'can': None, 'command': 'Read it'})
        self.assertLess(said(tree).index('Does it have several projects inside?'), said(tree).index('If it is one project'))
        [button] = [one[1] for one in under(under(tree, name='part')[0], 'button') if one[1]['data-do'] == 'add-search']
        self.assertEqual(button['data-path'], '/real/shop', 'in the folder of the answer')
        self.assertNotIn('several projects inside', said(self.one()))
        asked = self.run_page("add.acts['add-search']({ path: '/x/y' }); await wait(); add.acts['add-search']({}); await wait(); console.log(JSON.stringify(asked));", {
            'answer': {'said': FOUND}, 'data': {'projects': [], 'actions': [], 'listed': True}})
        self.assertEqual(asked, [['/look', {'search': '/x/y'}]] * 2)

    def steps(self, script, answer=None):
        return self.run_page(script + ' console.log(JSON.stringify(seen));', {'answer': {'said': answer or SHOP}, 'data': {'projects': [], 'actions': [], 'listed': True}})

    def test_r14_another_path_takes_away_what_was_found_and_chosen_of_the_one_before(self):
        seen = self.steps('''add.acts['add-look'](); await wait(); const seen = [has('add-sure')]; type('/x/shop'); seen.push(has('add-sure')); type('/x/shop2'); seen.push(has('add-sure'));
          type('/x/shop'); seen.push(has('add-sure')); add.acts['add-look'](); await wait(); seen.push(has('add-sure'));''')
        self.assertEqual(seen, [True, True, False, False, True], 'the same text says the same; another, and back, is looked at again')
        found = dict(FOUND, found=[SHOP, dict(SHOP, folder='/x/b', shown='/x/b')])
        seen = self.steps('''add.acts['add-search']({}); await wait(); add.acts['add-all'](); const seen = [has('add-sure')]; type('/y'); seen.push(has('add-sure'), has('add-choose'));
          add.acts['add-search']({}); await wait(); seen.push(has('add-choose'), has('add-sure'));''', found)
        self.assertEqual(seen, [True, False, False, True, False], 'another search begins with none')

    def test_r14_going_back_from_the_confirmation_and_changing_the_path_leaves_nothing_to_add(self):
        seen = self.steps('''add.acts['add-look'](); await wait(); add.acts['add-sure'](); await wait(); add.acts['add-back']({}); const seen = [has('add-sure')]; type('/x/other');
          seen.push(has('add-sure'), has('act-send'));''')
        self.assertEqual(seen, [True, False, False])

    def test_r14_an_answer_of_a_path_that_is_no_longer_in_the_field_is_dropped(self):
        seen = self.steps('''slow(); const busy = () => JSON.stringify(drawn()).includes('data-since'); add.acts['add-look'](); await wait(); const seen = [busy()];
          type('/x/other'); seen.push(busy(), has('add-home')); late[0]({ said: input.answer.said }); await wait(); seen.push(has('add-sure'), has('add-home'));''')
        self.assertEqual(seen, [True, False, True, False, True])
        seen = self.steps('''slow(); add.acts['add-look'](); await wait(); type('/x/other'); type('/x/shop'); add.acts['add-look'](); await wait();
          const seen = [late.length]; late[0]({ said: input.answer.said }); await wait(); seen.push(has('add-sure'));''')
        self.assertEqual(seen, [1, True], 'back to the path that is being looked at: its answer serves')

    def test_r14_another_path_can_be_looked_at_during_a_slow_look_and_only_its_answer_counts(self):
        for order in ([0, 1], [1, 0]):
            seen = self.steps('''slow(); add.acts['add-look'](); await wait(); type('/x/other'); add.acts['add-look'](); await wait(); const seen = [asked.length];
              const said = [input.answer.said, { ...input.answer.said, folder: '/x/other', shown: '/x/other' }];
              for (const one of %s) { late[one]({ said: said[one] }); await wait(); } add.acts['add-sure'](); await wait(); seen.push(asked.at(-1)[1].project);''' % order)
            self.assertEqual(seen, [2, '/x/other'])

    def test_r14_closing_and_opening_again_does_not_bring_the_answer_of_another_path(self):
        seen = self.steps('''slow(); add.acts['add-look'](); await wait(); type('/x/other'); add.acts['add-open'](); type('/x/new'); late[0]({ said: input.answer.said }); await wait();
          const seen = [has('add-sure')];''')
        self.assertEqual(seen, [False])

    def test_r15_after_a_folder_that_changed_the_button_looks_at_it_again(self):
        script = "await wait(); add.acts['add-look'](); await wait(); {} add.acts['add-sure'](); await wait(); add.acts['add-back']({{}}); await wait(); console.log(JSON.stringify(asked.filter(([path]) => path === '/look')));"
        given = {'answer': {'said': SHOP}, 'data': {'projects': [], 'actions': [], 'listed': True}}
        self.assertEqual(self.run_page(script.format("answers['/act'] = { why: 'gone' };"), given), [['/look', {'folder': '/x/shop'}]] * 2)
        self.assertEqual(self.run_page(script.format(''), given), [['/look', {'folder': '/x/shop'}]], 'a no keeps the answer')

    def test_r14_what_its_git_names_is_said_and_what_is_not_known_is_never_none(self):
        self.assertIn(NONE, self.sure())
        some = self.sure(programs=[{'name': 'core.pager', 'value': '<b>x</b>\u202e'}, {'name': 'core.fsmonitor', 'value': '/x'}], hooks=['pre-push'], why='.git: 3 more settings are not shown; .git: 1 more hooks are not shown')
        for one in ('core.pager = <b>x</b><U+202E>', 'core.fsmonitor = /x', '.git/hooks/pre-push', 'There are 4 more that you do not see here'):
            self.assertIn(one, some)
        self.assertNotIn(NONE, some)
        for why, words in (('.git: its settings are in another folder: what git would run is not known', 'in another folder'), ('.git: it is not a repository: x', 'is not complete'),
                           ('.git: a repository without a folder of work: x', 'without a working folder'), ('.git/config: it is too large', 'too large'),
                           ('.git/config: it is larger than 1 MB', 'too large'), ('.git/config: git takes too long', 'could not be read'), (None, 'could not be read')):
            for null in ({'programs': None}, {'hooks': None}, {'programs': None, 'hooks': None}):
                unknown = self.sure(why=why, **null)
                self.assertIn('It is not known which programs its Git names: ', unknown)
                self.assertIn(words, unknown)
                self.assertNotIn(NONE, unknown)

    def test_r7_r9_r10_a_search_says_its_limit_and_what_was_not_searched(self):
        self.assertEqual(self.keys('add.end.'), set(panel_look.MOST))
        for end, words in (('seconds', '20 seconds'), ('folders', '100,000 folders'), ('projects', '100 projects'), ('silent', 'It stopped answering in /x/deep')):
            tree = said(self.drawn({'said': dict(FOUND, end=end, last='/x/deep', found=[SHOP], closed=[{'folder': '/x/no', 'why': 'closed'}])}, 'search'))
            for one in (words, '1 project with SMFF', '3 folders searched', '1 folder that could not be searched', '/x/no', 'The permission to read it is missing'):
                self.assertIn(one, tree)

    def test_r6_nothing_is_chosen_by_itself_and_all_are_chosen_and_left_at_once(self):
        others = [dict(SHOP, folder='/x/b', shown='/x/b'), dict(SHOP, **{'folder': '/x/c', 'shown': '/x/c', 'is': 'listed', 'can': None})]
        answer, all_ = {'said': dict(FOUND, found=[SHOP, *others])}, "add.acts['add-all']();"
        self.assertNotIn('add-sure', json.dumps(self.drawn(answer, 'search')))
        self.assertIn('Add to the list (2)…', said(self.drawn(answer, 'search', all_)))
        self.assertNotIn('add-sure', json.dumps(self.drawn(answer, 'search', all_ * 2)))
        self.assertNotIn('add-sure', json.dumps(self.drawn(answer, 'search', all_ + "add.acts['add-search']({}); await wait();")), 'another search begins with none')
        rows = [one[1] for one in under(self.drawn(answer, 'search'), 'button') if one[1]['data-do'] == 'add-choose']
        self.assertEqual(['disabled' in one for one in rows], [False, False, True])

    def test_r17_what_else_enters_is_said_unless_it_is_what_was_chosen(self):
        for folder, there in (('/p/two', True), ('/p/one', False)):
            tree = self.run_page("input.data.listed = false; add.acts['add-look'](); await wait(); add.acts['add-sure'](); await wait(); console.log(JSON.stringify(drawn()));", {
                'answer': {'said': dict(SHOP, folder=folder, shown=folder)}, 'data': {'projects': [{'root': '/p/one', 'name': 'one'}], 'actions': []}})
            self.assertEqual('one, which you see now, is added too' in said(tree), there)

    def test_r1_r26_enter_looks_and_the_words_of_a_folder_hide_nothing(self):
        asked, tree = self.run_page("heard.keydown({ key: 'Enter', target: { dataset: { folder: 'yes' } } }); await wait(); console.log(JSON.stringify([asked, drawn()]));",
                                    {'answer': {'said': dict(SHOP, shown='/x/a\u200bb')}, 'data': {'projects': [], 'actions': [], 'listed': True}})
        self.assertEqual(asked, [['/look', {'folder': '/x/shop'}]])
        self.assertIn('/x/a<U+200B>b', said(tree))

    def test_r21_the_last_one_says_what_the_page_shows_after(self):
        for language, words in (('en', 'Without a list'), ('es', 'Sin lista')):
            script = "add.acts['add-leave']({ root: '/p/one' }); await wait();"
            self.assertIn(words, said(self.drawn({}, script=script, language=language)))
            self.assertNotIn(words, said(self.drawn({}, script=script, language=language, projects=('/p/one', '/p/two'))))


if __name__ == '__main__':
    main()
