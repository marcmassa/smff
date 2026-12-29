"""The page that creates a project (.agents/create/), run with node: against a panel that is running with invented
agent programs. What it says in each state is in test_panel_create_states.py, and the rules for its files in test_panel_page.py."""
import json
import os
from unittest import main

from create_support import WORDS, write
from orders_support import OrdersTest
from panel_create_support import PanelCreateTest
from panel_page import PageTest, said, under
import test_panel_order_page as pages
from test_panel_button import SERVED

# An agent that obeys: what it writes at each order, by how its text begins.
WORKS = r'''
import re
sys.path[:0] = {path!r}
from install_support import FEATURE, fill_markers
from pathlib import Path
import pending
here, said = Path.cwd(), text.decode()
page = here / 'PROJECT.md'
if 'Change `PROJECT.md`' in said:
    lines = page.read_text().rstrip('\n').split('\n')
    sign = next(line for line in said.split('\n') if pending.MARKER.match(line) and 'Who agreed' in line)
    page.write_text('\n'.join(['Changed: ' + said.rstrip('\n').split('\n')[-1]] + lines[:-1] + [sign, '']))
    say('I changed it.')
elif said.startswith('Write `PROJECT.md`'):
    *lines, sign = page.read_text().rstrip('\n').split('\n')
    page.write_text('\n'.join(['Neighbours <b>lend</b> tools.' if pending.MARKER.match(line) else line for line in lines] + ['<!-- a hidden\u200b note -->', sign, '']))
    say('I wrote it. **Who** keeps the keys? <img src=x>')
else:
    kept = (here / 'steering/implementer-patterns.md').read_text()
    agreed = page.read_text()
    fill_markers(here)
    page.write_text(agreed)
    (here / 'steering/implementer-patterns.md').write_text(kept)
    path = here / 'feature_list.json'
    path.write_text(json.dumps(dict(json.loads(path.read_text()), project='tools', features=[FEATURE])))
    say('All is written.')
'''
FILL = '''const form = async (name, words) => { await until('What do you want to build', 'view'); type({ create: 'name' }, name); type({ create: 'holder' }, input.code); type({ create: 'words' }, words); };
const main = () => buttons(shown('view')).filter(([, one]) => /\\bmain\\b/.test(one.class || '')).map(([, one]) => one['data-do']);
'''


class LiveTests(PanelCreateTest, PageTest):
    OWN = SERVED.replace("await import('./app.js');", "await import('./orders/orders.js'); await import('./create/create.js'); await import('./app.js');") + pages.START + FILL

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        PageTest.setUpClass.__func__(cls)

    def setUp(self):
        super().setUp()
        here = os.path.dirname(os.path.abspath(__file__))
        OrdersTest.does(self, WORKS.replace('{path!r}', repr([here, os.path.join(os.path.dirname(here), '.agents/lib')])))

    def press(self, script, view='create', **more):
        return self.run_page(script, dict(more, now=0, code=str(self.code), address='http://' + self.server.address, hash='#{}/{}'.format(self.server.secret, view)))

    def test_r1_no_button_seems_to_work_while_the_next_step_is_asked_for(self):
        seen = self.press('''const seen = [];
          await push('create-open', {}, 'view'); await form('tools', input.words); await push('create-send', {}, 'view'); await push('act-send');
          await push('create-order', {}, 'view'); await push('act-send'); await until('Its answer', 'view'); type({ create: 'by' }, 'Ada Example');
          places.act.addEventListener('close', () => queueMicrotask(() => seen.push(buttons(shown('view')).filter(([, one]) => /^create-(agree|order|change)$/.test(one['data-do'])).map(([, one]) => one['aria-disabled']))));
          await push('create-agree', {}, 'view'); await push('act-send'); await until('Ask for the other documents', 'view'); end(seen);''', view='projects', words=WORDS)
        self.assertTrue(seen and seen[0], 'it closed over no button: ' + str(seen))
        self.assertEqual(set(seen[0]), {'true'})

    def text_of(self, tree):
        return ' '.join(said(tree).split())

    def test_r1_r5_r6_r9_r13_from_the_button_in_projects_to_the_command_of_the_first_commit(self):
        first, sure, brief, asked, page, agree, rest, finish, last, done, mains, sent = self.press('''const mains = [];
          await push('create-open', {}, 'view'); await form('tools', input.words); const first = await until('two orders', 'view');
          await push('create-send', {}, 'view'); const sure = await push('act-send');
          const brief = await until('Ask for the page of the project', 'view'); mains.push(main()); await push('create-order', {}, 'view'); const question = await push('act-send');
          const page = await until('Its answer', 'view'); type({ create: 'by' }, 'Ada Example'); mains.push(main()); await push('create-agree', {}, 'view'); const agree = await push('act-send');
          const rest = await until('Ask for the other documents', 'view'); mains.push(main()); await push('create-order', {}, 'view'); await push('act-send');
          const finish = await until('Set it up and check it', 'view'); mains.push(main()); await push('create-program', { id: 'cursor' }, 'view'); await push('create-finish', {}, 'view'); const last = await push('act-send');
          const done = await until('Your project is ready', 'view'); mains.push(main()); end([first, sure, brief, question, page, agree, rest, finish, last, done, mains, sent]);''', view='projects', words=WORDS)
        project = self.code / 'tools'
        for one in ('two orders to Claude Code / Codex', 'one more for each change', 'spend your quota'):
            self.assertIn(one, self.text_of(first))
        self.assertIn(str(project), said(sure))
        self.assertIn('Nothing is committed', said(sure))
        self.assertRegex(said(sure), 'To undo it, take it off the list and delete')
        self.assertIn('spends the quota of your Claude Code account', said(asked))
        self.assertIn('Who keeps the keys? <img src=x>', said(page))
        self.assertIn('Neighbours <b>lend</b> tools.', said(page))
        self.assertIn('<!-- a hidden<U+200B> note -->', said(page))
        self.assertIn('The text has 1 character that cannot be seen', said(page))
        self.assertEqual([under(page, tag) for tag in ('img', 'b')], [[], []])
        self.assertIn('--digest=', said(agree))
        self.assertIn('Codex', said(finish))
        self.assertIn('--clis=claude-code,cursor', said(last))
        self.assertIn('git -C {} add -A'.format(project), said(done))
        self.assertIn('/spec', said(done))
        self.assertEqual(mains, [['create-order'], ['create-agree'], ['create-order'], ['create-finish'], ['add-copy']])
        calls = self.calls()
        self.assertEqual([one['words'][0:0] or one['name'] for one in calls], ['claude', 'claude'])
        self.assertTrue(calls[0]['text'].endswith(WORDS))
        self.assertIn('--resume', calls[1]['words'], 'the same agent goes on')
        self.assertEqual(self.one(project)['step'], 'done')
        orders = [one for one in sent if one.get('action', '').startswith('order')]
        self.assertEqual({(one['may'], one['minutes']) for one in orders}, {('write', '20')})
        self.assertNotRegex(self.text_of([*first[:2], first, brief, rest, finish]), r'\bR\d+\b|digest|PROJECT\.md|feature_list')

    def test_r6_a_change_is_one_more_order_that_ends_with_what_the_person_wrote(self):
        [project] = self.shown('tools')
        page, sent = self.press('''await push('create-go', {}, 'view'); await push('create-order', {}, 'view'); await push('act-send'); await until('Its answer', 'view');
          type({ create: 'change' }, 'Only for <i>our</i> street.'); const mains = main(); await push('create-change', {}, 'view'); await push('act-send');
          const page = await until('I changed it', 'view'); end([page, sent.filter((one) => one.action), mains]);''')[:2]
        self.assertIn('Changed: Only for <i>our</i> street.', said(page))
        self.assertEqual(under(page, 'i') and [said(one) for one in under(page, 'i') if 'our' in said(one)], [])
        self.assertEqual([said(one) for one in under(page, 'textarea')], [''], 'it is empty again')
        self.assertEqual([one['action'] for one in sent], ['order', 'order', 'order-more', 'order-more'])
        self.assertTrue(sent[-1]['text'].endswith('The person says:\n\nOnly for <i>our</i> street.'))
        self.assertEqual(self.one(project)['step'], 'agree')

    def test_r11_without_an_agent_program_it_is_said_before_and_there_is_a_text_for_another(self):
        for name in ('claude', 'codex'):
            (self.bin / name).unlink()
        self.server.orders.clis = type(self.server.orders.clis)()
        first, brief, sure, own = self.press('''await push('create-open', {}, 'view'); await form('tools', 'Lend tools.'); const first = await until('Codex is not installed', 'view'); await push('create-send', {}, 'view'); await push('act-send');
          const brief = await until('Ask for the page of the project', 'view'); await push('create-own', {}, 'view'); const sure = await push('act-send'); end([first, [main(), brief], sure, await until('Your agent finishes it', 'view')]);''', view='projects')
        self.assertIn('gives you a text for the agent that you use', said(first))
        self.assertNotIn('two orders', said(first))
        self.assertEqual(brief[0], ['add-copy'] if 'Your agent' in said(brief[1]) else brief[0])
        self.assertNotIn('create-order', json.dumps(brief[1]))
        self.assertIn('This cannot be undone', said(sure))
        self.assertIn('Read .agents/INSTALL.md in {}'.format(self.code / 'tools'), said(own))
        self.assertIn('Lend tools.', said(own))
        self.assertEqual(self.calls(), [])

    def test_r5_the_text_of_the_order_goes_as_the_server_gave_it(self):
        project = self.code / 'tools'
        self.create('--folder={}'.format(project), text='One.\r\nTwo.\t\r\n')
        self.listing(self.root / 'plain', project)
        self.press('''await push('create-go', {}, 'view'); await push('create-order', {}, 'view'); await push('act-send'); await until('Its answer', 'view'); end(0);''')
        self.assertTrue(self.calls()[0]['text'].endswith('One.\r\nTwo.\t\r\n'))

    def test_r2_a_place_that_does_not_serve_is_said_and_nothing_is_asked_to_run(self):
        write(self.code / 'tools', 'mine.txt', 'mine')
        seen, sent = self.press('''await push('create-open', {}, 'view'); await form('tools', 'x'); await push('create-send', {}, 'view'); end([await until('Something is there', 'view'), sent]);''')
        self.assertEqual(sent, [])
        self.assertIn('Choose another name', said(seen))
        [project] = self.shown('begun')
        seen = self.press('''await push('create-open', {}, 'view'); await form('begun', 'x'); await until('Go on with begun', 'view'); await push('create-send', {}, 'view'); end(await until('One was begun there', 'view'));''')
        self.assertEqual([one[1]['data-root'] for one in under(seen, 'button') if one[1]['data-do'] == 'create-go'], [str(project)])

    def test_r2_the_folder_that_is_sent_is_the_one_that_the_server_gave(self):
        (self.root / 'link').symlink_to(self.code)
        sent = self.press('''await push('create-open', {}, 'view'); await form('tools', 'x'); type({ create: 'holder' }, input.link); await push('create-send', {}, 'view'); await until('--folder=', 'act'); end(sent);''', link=str(self.root / 'link') + '//')
        self.assertEqual([one['project'] for one in sent], [str(self.code / 'tools')])

    def test_r8_each_strange_file_has_what_to_do_and_it_is_looked_at_again(self):
        [project] = self.shown('tools')
        write(project, 'json.py', 'x')
        write(project, 'check.sh', 'x')
        self.create('--step={}'.format(project))
        mend = self.step(project)['mend']
        with open(project / '.git/config', 'a') as config:
            config.write('[core]\n\tfsmonitor = evil\n')
        seen, asks = self.press('''await push('create-go', {}, 'view'); const seen = await push('create-look', {}, 'view'); end([seen, main()]);''')
        self.assertEqual(asks, ['create-look'])
        for words in ('json.py', 'check.sh', 'core.fsmonitor = evil', mend, 'Delete it, or take it out', 'Take out that setting', 'puts it back'):
            self.assertIn(words, said(seen))
        self.assertNotIn('create-order', json.dumps(seen))


if __name__ == '__main__':
    main()
