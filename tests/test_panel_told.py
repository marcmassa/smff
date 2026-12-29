"""What the list and the drawing of the agents (.agents/panel/agents.js) say of each one at work: what it does, first. From invented answers of
the server, run with bun or node; and how two orders that begin the same are told apart (panel_files.py)."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from panel_page import PageTest, VIEWS, answers, said, under
from panel_support import NOON, item, raw, told

import panel_files  # noqa: E402

S = 'aaaaaaaaaaaa'
EVIL = 'Look <img src=x onerror=alert(1)> **here** {n}'
LONG = 'Changes and requests to merge in the panel, with their reviews, their conflicts and ' + 'averylongwordwithoutaspace' * 4


def order(title, root='/p', session='o', **more):
    """A session of an order, as the server gives it with `orders`."""
    return dict({'kind': 'session', 'session': session, 'cli': 'codex', 'from': NOON - 65, 'to': None, 'started': True, 'turns': [[NOON - 65, None, None]],
                 'working': True, 'home': root, 'orders': [[NOON - 65, {'order': 'o-1', 'title': title, 'feature': more.pop('feature', None)}]]}, **more)


def agent(kind, feature=None, session=S, **more):
    return told(NOON - 60, 'agent started', session=session, id=kind, type=kind, feature=feature, **more)


class ToldTests(PageTest):
    OWN = VIEWS

    def drawn(self, *lines, features=(), orders=(), language='en', others=(), act=''):
        """(what each row says, by its name, its rows, what each circle says)."""
        given = answers(NOON, raw(root='/p', name='shop', log='/p/log', features=list(features), events=list(lines)), *others, language=language)
        there = given['agents']['projects'][0]
        there['agents'] += orders
        there['days'] = [0] * 13 + [1]
        tree = self.run_page("say(await show('agents'{}));".format(act), given)
        rows = {said(under(row, 'b')[0]): row for top in under(tree, name='top-line') for row in under(top, 'li') if under(row, 'b')}
        return tree, rows, [one for name in ('centre', 'agent') for one in under(tree, name=name) if one[0] == 'button']

    def test_r24_an_order_says_first_what_was_asked_and_opens_it(self):
        for language, since in (('en', 'since '), ('es', 'desde las ')):
            tree, rows, [centre] = self.drawn(orders=[order('Look at the prices', feature='F-1')], features=[item('F-1', title='Gift cards')], language=language)
            [(name, row)] = rows.items()
            self.assertEqual(name, 'Look at the prices')
            button = under(row, 'button')[0][1]
            self.assertEqual((button['data-do'], button['data-root'], button['data-id']), ('orders-see', '/p', 'o-1'))
            for one in ('Codex', 'Gift cards', 'F-1', since, '1:05'):
                self.assertIn(one, said(row))
            self.assertNotIn('shop', said(row) + said(centre), 'the only project is not said each time')
            self.assertEqual(said(under(centre, 'b')[0]), 'Look at the prices')
            self.assertNotIn('phase', said(row).lower(), 'nobody recorded which one an order builds')

    def test_r24_a_sub_agent_says_the_title_of_its_feature_and_its_role_in_words(self):
        features = [item('F-1', 'pending', title='Taxes', spec='specs/F-1'), item('F-2', 'in_progress', title='Cards')]
        lines = [agent('architect-qa', 'F-1'), agent('implementer', 'F-2'), agent('code-reviewer', 'F-2', session='b')]
        for language, words in (('en', ('writes the spec', 'builds', 'reviews')), ('es', ('escribe la spec', 'construye', 'revisa'))):
            tree, rows, circles = self.drawn(*lines, features=features, language=language)
            self.assertIn(words[0], said(rows['Taxes']))
            self.assertEqual(under(rows['Taxes'], 'button')[0][1]['data-do'], 'spec', 'its spec can be read')
            self.assertEqual(under(rows['Cards'], 'button')[0][1]['data-do'], 'agents-pick')
            self.assertEqual([[said(one) for one in under(circle, 'small')] for circle in circles if 'agent' in circle[1]['class'].split()],
                             [[words[0], 'Taxes'], [words[1], 'Cards'], [words[2], 'Cards']])

    def test_r9_who_designs_is_said_to_write_a_spec_only_while_there_is_none(self):
        _, rows, _ = self.drawn(agent('architect-qa', 'F-1'), features=[item('F-1', 'spec_ready', title='Taxes')])
        self.assertIn('another task', said(rows['Taxes']), 'it can correct it or review it')
        _, rows, _ = self.drawn(agent('architect-qa', 'F-1'), features=[item('F-1', 'in_progress', title='Taxes', phases=[{'title': 'One', 'tasks': 2, 'done': 0, 'open': 2, 'closing': 0}])])
        self.assertIn('another task', said(rows['Taxes']))
        self.assertNotIn('Phase', said(rows['Taxes']), 'nor to build a phase')

    def test_r9_what_is_not_known_is_said_in_few_words(self):
        for language, words, name in (('en', 'Task not recorded', 'Session with you'), ('es', 'Tarea sin registrar', 'Sesión contigo')):
            _, rows, [centre, circle] = self.drawn(told(NOON - 60, 'turn started', session=S), agent('Explore'), language=language)
            self.assertEqual(list(rows), [words])
            self.assertEqual((said(under(centre, 'b')[0]), said(under(circle, 'small')[-1])), (name, 'Explore'))

    def test_r24_a_sub_agent_without_a_feature_is_named_by_the_order_that_it_helps(self):
        _, rows, circles = self.drawn(agent('Explore', session='o'), features=[item('F-1')], orders=[order('Look at the prices')])
        self.assertEqual(set(rows), {'Look at the prices', 'Task not recorded'}, 'only the server joins them')
        given = {'kind': 'agent', 'id': 'x', 'type': 'Explore', 'work': None, 'phase': None, 'source': None, 'ended': None, 'turns': None}
        _, rows, circles = self.drawn(orders=[order('Look at the prices', **given)])
        self.assertEqual(under(rows['Look at the prices'], 'button')[0][1]['data-do'], 'orders-see')
        self.assertIn('Explore', said(rows['Look at the prices']))

    def test_r24_a_session_whose_turn_is_over_has_the_name_of_its_order_or_a_neutral_one(self):
        over = [[NOON - 65, NOON - 30, 'log']]
        for language, neutral in (('en', 'Session'), ('es', 'Sesión')):
            _, _, [centre, _] = self.drawn(told(NOON - 900, 'turn started', session=S), told(NOON - 800, 'turn finished', session=S), agent('Explore'), language=language)
            self.assertEqual(said(under(centre, 'b')[0]), neutral)
        _, _, [centre] = self.drawn(orders=[order('Look at the prices', turns=over, working=False)])
        self.assertEqual(said(under(centre, 'b')[0]), 'Look at the prices', 'it has just finished')
        helper = order('Look at the prices', kind='agent', id='x', type='Explore', work=None, phase=None, source=None, ended=None, turns=None)
        gone = order('Look at the prices', turns=[[NOON - 900, NOON - 800, 'log']], working=False)
        _, _, [centre, _] = self.drawn(orders=[gone, helper])
        self.assertEqual(said(under(centre, 'b')[0]), 'Look at the prices', 'only who helps it is at work')

    def test_r24_each_turn_of_a_session_has_the_order_that_began_it(self):
        turns = [[NOON - 1000, NOON - 600, 'log'], [NOON - 500, None, None]]
        both = [[turns[0][0], {'order': 'o-1', 'title': 'Look', 'feature': None}], [turns[1][0], {'order': 'o-2', 'title': 'Go on', 'feature': None}]]
        one = order('', turns=turns, orders=both, **{'from': NOON - 1000})
        _, rows, [centre] = self.drawn(orders=[one])
        self.assertEqual((list(rows), said(under(centre, 'b')[0]), under(rows['Go on'], 'button')[0][1]['data-id']), (['Go on'], 'Go on', 'o-2'))
        tree, _, [centre] = self.drawn(orders=[one], act=", ['agents-slide', { to: 0.2 }]")
        self.assertEqual(said(under(centre, 'b')[0]), 'Look')
        [row] = [row for row in under(under(tree, name='aside')[0], 'li')]
        self.assertEqual((said(under(row, 'b')[0]), under(row, 'button')[0][1]['data-id']), ('Look', 'o-1'))

    def test_r24_a_turn_after_the_end_of_its_order_is_of_the_person(self):
        given = {'order': 'o-1', 'title': 'Look at the prices', 'feature': 'F-1'}
        for to, name in ((NOON - 900, 'Task not recorded'), (NOON - 600, 'Look at the prices'), (None, 'Look at the prices')):
            _, rows, _ = self.drawn(orders=[order('', turns=[[NOON - 600, None, None]], orders=[[NOON - 1000, given, to]], **{'from': NOON - 1000})])
            self.assertEqual(list(rows), [name], to)

    def test_r24_a_button_of_an_unknown_task_says_who_works_to_who_listens(self):
        tree, _, _ = self.drawn(agent('Explore'), agent('worker', session='b', agent='codex'))
        names = [under(row, 'button')[0][1]['aria-label'] for row in under(under(tree, name='feed')[0], 'li')]
        self.assertEqual(sorted(names), ['Task not recorded · another task · Claude Code · Explore', 'Task not recorded · builds · Codex · worker'])
        _, rows, _ = self.drawn(agent('worker', 'F-1'), features=[item('F-1', title='Cards')])
        self.assertNotIn('aria-label', under(rows['Cards'], 'button')[0][1])

    def test_r20_a_long_name_is_whole_for_who_points_or_listens(self):
        _, rows, circles = self.drawn(agent('implementer', 'F-1'), features=[item('F-1', title=LONG)], orders=[order(LONG[::-1])])
        self.assertEqual(set(rows), {LONG, LONG[::-1]})
        for name in rows:
            [circle] = [one for one in circles if name in one[1]['title']]
            self.assertIn(name, circle[1]['aria-label'])
            self.assertEqual([said(one) for one in under(circle, name='task')], [name], 'the style cuts it, at its end')

    def test_r19_a_text_with_markup_is_only_text(self):
        tree, rows, circles = self.drawn(agent('<b>x</b>', 'F-1'), features=[item('F-1', title=EVIL + '2')], orders=[order(EVIL)])
        self.assertEqual(set(rows), {EVIL, EVIL + '2'})
        self.assertEqual(under(tree, 'img'), [])

    def test_r24_the_project_is_said_only_when_there_are_several(self):
        other = raw(root='/q', name='clinic', log='/q/log', events=[told(NOON - 60, 'turn started', session='b')])
        _, rows, circles = self.drawn(orders=[order('Look')], others=[other])
        self.assertIn('shop', said(rows['Look']))
        self.assertIn('clinic', said(rows['Task not recorded']))
        self.assertTrue(all(any(name in said(circle) for name in ('shop', 'clinic')) for circle in circles))

    def test_r24_the_project_is_said_also_when_the_others_of_the_list_have_nobody(self):
        _, rows, [circle] = self.drawn(orders=[order('Look')], others=[raw(root='/q', name='clinic', log='/q/log', events=[])])
        self.assertIn('shop', said(rows['Look']))
        self.assertIn('shop', said(circle))

    def test_r14_in_the_past_the_list_is_beside_and_does_not_move_the_drawing(self):
        lines = [told(NOON - 1000, 'agent started', session=S, id='a', type='worker'), told(NOON - 10, 'agent finished', session=S, id='a', type='worker')]
        tree, rows, _ = self.drawn(*lines, act=", ['agents-slide', { to: 0.5 }]")
        self.assertEqual(rows, {})
        self.assertIn('Working: 1', said(under(tree, name='aside')[0]))


# A page that has only what `renew` touches; as in a browser, what is moved loses the focus.
MOVED = r'''
class Spot extends Node {
  constructor(tag, given, ...inside) {
    super(); Object.assign(this, { nodeType: 1, nodeName: tag, localName: tag, given, dataset: {}, childNodes: [], up: null }); inside.forEach((one) => this.insertBefore(one, null)); }
  get attributes() { return Object.entries(this.given).map(([name, value]) => ({ name, value })); }
  get children() { return this.childNodes; }
  get firstChild() { return this.childNodes[0] ?? null; }
  get nextSibling() { return this.up.childNodes[this.up.childNodes.indexOf(this) + 1] ?? null; }
  getAttribute(name) { return this.given[name] ?? null; }
  hasAttribute(name) { return name in this.given; }
  setAttribute(name, value) { this.given[name] = value; }
  contains(one) { return one === this || this.childNodes.some((child) => child.contains(one)); }
  focus() { document.activeElement = this; }
  remove() {
    if (this.contains(document.activeElement)) document.activeElement = document.body;
    this.up.childNodes.splice(this.up.childNodes.indexOf(this), 1);
  }
  insertBefore(one, at) {
    if (one.up) one.remove();
    this.childNodes.splice(at ? this.childNodes.indexOf(at) : this.childNodes.length, 0, one);
    one.up = this;
  }
}
document.body = new Spot('body', {});
document.activeElement = document.body;
const { renew } = await import('./draw.js');
const rows = (...keys) => keys.map((key) => new Spot('li', { 'data-key': key }, new Spot('button', {})));
const list = new Spot('ol', {}, ...rows('a', 'b', 'c'));
'''


class MovedTests(PageTest):
    OWN = MOVED

    def test_r24_a_row_that_moves_up_keeps_the_focus(self):
        for before, after in (('c', "'c', 'a', 'b'"), ('b', "'n', 'b', 'a', 'c'"), ('a', "'b', 'c', 'a'")):
            found = self.run_page('''list.childNodes.find((one) => one.given['data-key'] === input).childNodes[0].focus();
              renew(list, rows(%s));
              console.log(JSON.stringify([document.activeElement.up?.given['data-key'] ?? null, list.childNodes.map((one) => one.given['data-key'])]));''' % after, before)
            self.assertEqual(found, [before, [one.strip(" '") for one in after.split(',')]])


class RunnerTests(unittest.TestCase):
    def said(self, code, folder):
        """What Python says of the helper of these tests, with only this folder to look for programs."""
        return subprocess.run([sys.executable, '-c', 'import sys; sys.path.insert(0, {!r})\nfrom panel_page import *\n'.format(str(Path(__file__).parent)) + code],
                              env=dict(os.environ, PATH=folder), capture_output=True, text=True, timeout=60)

    def test_r24_without_bun_nor_node_it_is_said_and_a_broken_bun_is_a_failure(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(self.said('', folder).stdout.count('SKIPPED: '), 1)
            bun = Path(folder) / 'bun'
            bun.write_text('#!/bin/sh\nexit 1\n')
            bun.chmod(0o755)
            run = "class T(PageTest):\n    def test(self): self.run_page('', None)\nunittest.main(argv=['x'])"
            done = self.said(run, folder)
            self.assertNotIn('SKIPPED', done.stdout)
            self.assertIn('FAILED (failures=1)', done.stderr)


class PartedTests(unittest.TestCase):
    def test_r24_two_texts_that_begin_the_same_are_called_by_where_they_part(self):
        same = 'Read AGENTS.md first. You are working on the shop with an agent'
        cases = {same + '; the owner decided it.\nMore.': '…the owner decided it.', same + '. This is a trial': 'This is a trial',
                 'Correct the page of the orders in Spanish': '…page of the orders in Spanish', 'Correct the page of the orders in English': '…page of the orders in English',
                 'Fix:\none': 'one', 'Fix:\ntwo': 'two'}
        self.assertEqual(panel_files.parted(list(cases) * 2), cases)

    def test_r24_a_no_is_never_cut_from_what_it_denies(self):
        for one, other in (('Do not touch the very long name of a thing', 'Do not touch the very long name of a person'), ("Look. You can't change the files that are of the shop", "Look. You can't change the files that are of the owner"),
                           ('Do nothing with the big folder of the payments', 'Do nothing with the big folder of the people'),
                           ('Trabaja sin cambiar los archivos que son de la tienda', 'Trabaja sin cambiar los archivos que son de la dueña')):
            whole = {text: text.replace('Look. ', '') for text in (one, other)}
            self.assertEqual(panel_files.parted([one, other]), whole)

    def test_r24_one_that_begins_as_no_other_or_that_another_goes_on_keeps_its_own(self):
        text = 'Explain in a page how the price is worked out'
        self.assertEqual(panel_files.parted(['', 'a', 'ab', text, text, 'Look']), {})
        self.assertEqual(panel_files.parted([text, text + ', and the taxes']), {text + ', and the taxes': '…and the taxes'})


if __name__ == '__main__':
    unittest.main()
