"""Putting and taking a module on the drawing of the page (.agents/panel/modules.js and carry.js): with the mouse, and with buttons for the keyboard
and for a finger. Whatever is dropped only asks for the plans."""
import re
import unittest

from panel_page import VIEWS, PageTest, answers, said, under
from panel_support import NOON, raw
from test_panel_page import FILES, rules
from test_panel_sums import catalogue

OWN = VIEWS + r'''
const heard = {};
globalThis.addEventListener = (name, work) => { (heard[name] ??= []).push(work); };
const act = await import('./act.js');
const carry = await import('./carry.js');
const calls = [];
let draws = 0;
let zone = null; // what is below the pointer
let below = null; // the piece there
document.elementFromPoint = () => ({ closest: (what) => (what === '[data-carry]' ? below && { dataset: { carry: below } } : zone && { dataset: { drop: zone } }) });
Object.assign(player.page, { last: () => input.data, draw() { draws += 1; }, tell: async (path) => { calls.push(decodeURIComponent(path.replaceAll('+', ' '))); return { why: 'gone' }; } });
act.connect(player.page);
parts.listen();
const now = async () => ['div', {}, ...parts.modules(input.data).map(flat)];
/** The piece of a module as it is drawn: null when it cannot be carried. */
async function piece(id) {
  const find = (tree) => (Array.isArray(tree) ? (tree[1]['data-carry'] === id ? tree : tree.slice(2).map(find).find(Boolean)) : null);
  const there = find(await now());
  return there ? { dataset: { carry: id, to: there[1]['data-to'] } } : null;
}
const feel = (name, more = {}) => { let stopped = false; for (const work of heard[name] || []) work({ type: name, button: 0, buttons: 1, pointerType: 'mouse', detail: 1, clientX: 0, clientY: 0, target: { closest: () => null }, stopPropagation() { stopped = true; }, preventDefault() {}, ...more }); return stopped; };
const down = async (id, more) => { const it = await piece(id); feel('pointerdown', { target: { closest: () => it }, ...more }); };
const move = (to, x = 50) => { zone = to; feel('pointermove', { clientX: x, clientY: x }); };
const settled = async () => { for (let turn = 0; turn < 30; turn += 1) await new Promise((done) => { setImmediate(done); }); };
const plans = () => calls.filter((one) => one.startsWith('/plan'));
await show('modules');
'''
ALL = ('team', 'factory', 'pace', 'insight', 'fleet', 'panel', 'measures', 'orders', 'create', 'program', 'changes')


def given(language='en', needs=None, states=None, part=None, **have):
    """Projects with these modules; `None` for a folder without SMFF. `part`: {project: those that an update completes}."""
    part = part or {}
    found = answers(NOON, *(raw(root='/' + name, name=name) for name in have), modules=catalogue(), language=language)
    for one in found['data']['projects']:
        one['framework'] = {'state': (states or {}).get(one['name'], 'current')}
    found['modules']['projects'] = [{'root': '/' + name, 'needs': (needs or {}).get(name, {}), 'has': None if modules is None else {
        one: [1 if one in part.get(name, ()) else 2 if one in modules else 0, 2] for one in ALL}, 'can': None if modules is None else {
            'put': [one for one in ALL if one not in modules], 'take': list(modules), 'part': list(part.get(name, ()))}} for name, modules in have.items()]
    return found


class DrawingTest(PageTest):
    OWN = OWN

    @staticmethod
    def keys(tree, name):
        return [one[1]['data-key'] for place in under(tree, name=name) for one in under(place, name='module')]


class CarryTests(DrawingTest):
    def test_r9_a_module_that_is_dropped_outside_asks_for_the_plan_of_taking_it_and_nothing_else(self):
        script = "await down('factory'); move('take'); const over = await now(); feel('pointerup'); await settled(); say([over, calls, carry.carried]);"
        over, calls, left = self.run_page(script, given(shop=ALL))
        self.assertEqual(sorted(calls), ['/plan?project=/shop&put=&take=factory', '/update?project=/shop'], 'no confirmation is asked for, and nothing runs')
        self.assertIsNone(left)
        [ghost] = under(over, name='ghost')
        self.assertEqual((said(ghost), ghost[1]['aria-hidden']), ('factoryTake from shop', 'true'))
        self.assertIn('over', under(over, name='shelf')[0][1]['class'].split())

    def test_r9_one_that_is_outside_is_put_by_the_core_in_the_chosen_projects_that_lack_it(self):
        have = {'shop': ('fleet',), 'clinic': ('team',), 'bank': ('fleet', 'team')}
        script = "await down('factory'); move('put'); feel('pointerup'); await settled(); say(plans());"
        self.assertEqual(self.run_page(script, given(**have)), ['/plan?project=/{}&put=factory&take='.format(name) for name in have])
        chosen = "await show('modules', ['modules-choose', { root: '/clinic' }], ['modules-choose', { root: '/shop' }]); await down('fleet'); move('{}'); feel('pointerup'); await settled(); say(plans());"
        self.assertEqual(self.run_page(chosen.replace('{}', 'put'), given(**have)), ['/plan?project=/clinic&put=fleet&take='])
        self.assertEqual(self.run_page(chosen.replace('{}', 'take'), given(**have)), ['/plan?project=/shop&put=&take=fleet'], 'where only some have it, both can be done')

    def test_r9_what_is_not_a_drop_in_a_place_that_takes_it_asks_nothing(self):
        for name, script in (('nowhere', "move(null); feel('pointerup');"), ('where it was', "move('put'); feel('pointerup');"), ('escape', "move('take'); feel('keydown', { key: 'Escape' }); feel('pointerup');"),
                             ('cancelled', "move('take'); feel('pointercancel'); feel('pointerup');"), ('left', "move('take'); feel('blur'); feel('pointerup');"), ('a slip', "move('take', 10); feel('pointerup');"), ('its own piece', "below = 'factory'; move('take'); feel('pointerup');"), ('back to it', "move('take', 90); below = 'factory'; move('take', 60); feel('pointerup');"),
                             ('view', "move('take'); parts.stop(); feel('pointerup');"),
                             ('lost', "move('take'); feel('pointermove', { buttons: 0 }); feel('pointerup');"), ('a press', "zone = 'take'; feel('pointermove', { clientX: 3, clientY: 3 }); feel('pointerup');")):
            calls, left, sheet = self.run_page("await down('factory'); " + script + ' await settled(); say([calls, carry.carried, act.acting(input.now).length]);', given(shop=ALL))
            self.assertEqual((calls, left, sheet), ([], None, 0), name)

    def test_r9_a_finger_scrolls_and_another_button_carries_nothing(self):
        for more in ("{ pointerType: 'touch' }", '{ button: 2 }'):
            self.assertEqual(self.run_page("await down('factory', " + more + "); move('take'); feel('pointerup'); await settled(); say(calls);", given(shop=ALL)), [])

    def test_r9_the_click_that_ends_a_drop_is_no_press_and_the_next_one_is(self):
        found = self.run_page('''await down('factory'); feel('pointerup'); const alone = feel('click'); await down('factory'); move(null); feel('pointerup'); const [key, after] = [feel('click', { detail: 0 }), feel('click')];
          await down('factory'); move(null); feel('pointerup'); feel('pointerdown'); say([alone, key, after, feel('click')]);''', given(shop=ALL))
        self.assertEqual(found, [False, False, True, False], 'a key that presses has no part in it')

    def test_r20_the_page_is_drawn_again_only_when_the_place_is_another(self):
        found = self.run_page("await down('factory'); draws = 0; move(null, 40); move(null, 60); move(null, 80); const free = draws; move('take', 90); move('take', 95); say([free, draws]);", given(shop=ALL))
        self.assertEqual(found, [1, 2])

    def test_r9_an_escape_that_ends_a_carry_does_nothing_more(self):
        self.assertEqual(self.run_page("await down('factory'); const before = feel('keydown', { key: 'Escape' }); await down('factory'); move(null); say([before, feel('keydown', { key: 'Escape' })]);", given(shop=ALL)), [False, True])


class PlaceTests(DrawingTest):
    def test_r9_what_no_shown_project_has_is_outside_and_what_some_have_is_by_the_core(self):
        both, one = self.run_page("say([await show('modules'), await show('modules', ['modules-choose', { root: '/clinic' }])]);", given(shop=('fleet',), clinic=('team',)))
        self.assertEqual((self.keys(both, 'shelf'), sorted(self.keys(both, 'dock'))), (['factory', 'pace', 'insight', 'panel', 'measures', 'orders', 'create', 'program', 'changes'], ['fleet', 'team']))
        self.assertEqual(self.keys(one, 'dock'), ['team'])
        self.assertIn('What clinic does not have', said(under(one, name='shelf')[0]))
        self.assertIn('What none of these 2 projects has (shop, clinic)', said(under(both, name='shelf')[0]))

    def test_r9_nothing_outside_says_that_each_one_is_somewhere_and_not_that_all_are_used(self):
        for have, words in ((dict(shop=ALL[:3], clinic=ALL[3:]), 'Nothing: each module is in one of the 2, at least in part.'), (dict(shop=ALL), 'Nothing: it has them all, at least in part.')):
            self.assertIn(words, said(under(self.run_page("say(await show('modules'));", given(**have)), name='shelf')[0]))

    def test_r9_smff_itself_and_a_folder_without_it_change_nothing(self):
        tree = self.run_page("say(await show('modules', ['modules-pick', { id: 'factory' }]));", given(smff=ALL, bare=None, states={'smff': 'origin'}))
        self.assertEqual((under(tree, name='shelf'), [one for one in under(tree, 'li') if 'data-carry' in one[1]]), ([], []))
        self.assertEqual([one for one in under(tree, 'button') if one[1]['data-do'] == 'modules-change'], [])
        tree, calls = self.run_page("const tree = await show('modules'); await down('factory'); move('take'); feel('pointerup'); await settled(); say([tree, plans()]);", given(smff=ALL, shop=ALL, states={'smff': 'origin'}))
        self.assertEqual(calls, ['/plan?project=/shop&put=&take=factory'])

    def test_r9_a_place_that_can_take_it_is_shown_while_it_is_carried(self):
        tree = self.run_page("await down('factory'); move(null); say(await now());", given(shop=ALL))
        self.assertIn('aim', under(tree, name='shelf')[0][1]['class'].split())
        self.assertNotIn('aim', under(tree, name='dock')[0][1]['class'].split())
        self.assertIn('Drop it here to take it', said(under(tree, name='shelf')[0]))
        self.assertIn('carrying', next(one for one in under(tree, name='module') if one[1]['data-key'] == 'factory')[1]['class'].split())


class ButtonTests(DrawingTest):
    def test_r9_without_dragging_the_piece_that_is_pressed_has_a_button_for_each_change(self):
        tree, calls = self.run_page('''const tree = await show('modules', ['modules-pick', { id: 'fleet' }]); parts.acts['modules-change']({ kind: 'put', id: 'fleet' }); await settled(); say([tree, plans()]);''',
                                    given(shop=('fleet',), clinic=('team',), bank=()))
        there = [one for one in under(under(tree, name='aside')[0], 'button') if one[1]['data-do'] == 'modules-change']
        self.assertEqual([(one[1]['data-kind'], one[1]['data-id'], said(one)) for one in there], [('put', 'fleet', 'Put in clinic, bank…'), ('take', 'fleet', 'Take from shop…')])
        self.assertEqual(calls, ['/plan?project=/clinic&put=fleet&take=', '/plan?project=/bank&put=fleet&take='])

    def test_r9_what_a_setting_needs_is_said_beside_the_piece_and_not_offered(self):
        needs = {'shop': {'insight': {'by': ['activity.enabled', '<i>x</i>'], 'more': 0}}}
        for have, offered in ((dict(shop=ALL), []), (dict(shop=ALL, clinic=ALL), ['take'])):
            [aside] = under(self.run_page("say(await show('modules', ['modules-pick', { id: 'insight' }]));", given(needs=needs, **have)), name='aside')
            self.assertIn('shop needs it: activity.enabled, <i>x</i>', said(aside))
            self.assertEqual([one[1]['data-kind'] for one in under(aside, 'button') if one[1]['data-do'] == 'modules-change'], offered)
            self.assertEqual(under(aside, 'i'), [])

    def test_r9_the_names_are_only_those_where_it_happens_and_an_update_is_offered_where_it_is_the_way(self):
        there = given(shop=('team',), clinic=('insight',), bank=(), old=(), part={'clinic': ('insight',)}, states={'old': 'ahead', 'bank': 'no record'})
        there['modules']['projects'][1]['can'].update(take=[])
        tree, calls = self.run_page("const tree = await show('modules', ['modules-pick', { id: 'insight' }]); parts.acts['modules-update']({ kind: 'part', id: 'insight' }); await settled(); say([tree, plans()]);", there)
        [aside] = under(tree, name='aside')
        acts = [(one[1]['data-do'], one[1]['data-kind'], said(one)) for one in under(aside, 'button') if one[1]['data-do'].startswith('modules-') and 'data-kind' in one[1]]
        self.assertEqual(acts, [('modules-change', 'put', 'Put in shop…'), ('modules-update', 'part', 'Update clinic…'), ('modules-update', 'stuck', 'See why…')])
        self.assertIn('Some of its files are missing in clinic', said(aside))
        self.assertIn('SMFF cannot change bank, old now', said(aside))
        self.assertEqual(calls, ['/plan?project=/clinic'], 'it is an update, and no change of modules')

    def test_r9_a_project_that_cannot_be_read_or_compared_is_offered_no_change_and_says_where_to_see_why(self):
        for spoil in (lambda there: there['modules']['projects'][0].update(can=None), lambda there: there['data']['projects'][0]['framework'].update(state='not known', why='x')):
            there = given(shop=ALL)
            spoil(there)
            [aside] = under(self.run_page("say(await show('modules', ['modules-pick', { id: 'insight' }]));", there), name='aside')
            self.assertEqual([said(one) for one in under(aside, 'button') if 'data-kind' in one[1]], ['See why…'])

    def test_r9_one_that_was_refused_is_not_in_the_names_nor_can_it_be_dropped(self):
        needs = {'shop': {'insight': {'by': ['activity.enabled'], 'more': 3}}}
        tree, piece = self.run_page("say([await show('modules', ['modules-pick', { id: 'insight' }]), await piece('insight')]);", given(needs=needs, shop=ALL, clinic=ALL))
        self.assertIn('Take from clinic…', said(under(tree, name='aside')[0]))
        self.assertNotIn('Take from shop', said(tree))
        self.assertIn('shop needs it: activity.enabled and 3 more', said(tree))
        self.assertEqual(piece['dataset']['to'], 'take')
        self.assertEqual(self.run_page("await show('modules'); say(await piece('insight'));", given(needs=needs, shop=ALL)), {'dataset': {'carry': 'insight'}}, 'no place takes it')

    def test_r9_the_name_beside_a_piece_picks_it_too(self):
        tree = self.run_page("say(await show('modules'));", given(shop=ALL))
        for one in under(tree, name='module'):
            [name] = [part for part in one[2:] if part[0] == 'span']
            self.assertEqual((name[1].get('data-do'), name[1].get('data-id')), ('modules-pick', one[1]['data-key']))

    def test_r9_in_spanish(self):
        [aside] = under(self.run_page("say(await show('modules', ['modules-pick', { id: 'pace' }]));", given('es', shop=())), name='aside')
        self.assertIn('Poner en shop…', said(aside))
        self.assertIn('comprobaciones', said(aside), 'what it is for has its own words')


class LookTests(unittest.TestCase):
    def test_r20_the_names_beside_the_core_wrap_inside_the_drawing(self):
        """The text of `fleet` went out of the page at 1440 px."""
        found = {}
        for selector, body in rules():
            found.setdefault(selector, {}).update(body)
        self.assertEqual(found['.dock :is(.left, .right) small'].get('white-space'), 'normal')
        self.assertIn('minmax(0, 1fr) auto minmax(0, 1fr)', re.sub(r'\s+', ' ', FILES['modules.css']))

    def test_r20_a_small_piece_has_a_target_of_24_px(self):
        self.assertEqual(dict(rules())['.tile::after'].get('inset'), 'min(0px, (100% - 24px) / 2)')

    def test_r9_the_place_to_take_a_module_is_in_sight_while_one_is_carried(self):
        self.assertEqual(dict(rules())['.shelf.aim'].get('position'), 'sticky')


class SeenTests(unittest.TestCase):
    def test_r20_the_focus_is_seen_and_less_movement_stops_it_all(self):
        text = FILES['style.css']
        self.assertRegex(text, r':focus-visible \{ outline: var\(--ring\)')
        self.assertEqual(re.findall(r'--ring:[^;}]*', ''.join(one for name, one in FILES.items() if name.endswith('.css'))), ['--ring: 3px solid var(--accent)'])
        for selector, said in rules():
            if said.get('outline') in ('none', '0'):
                self.assertIn((selector + '::after'), {one for one, more in rules() if more.get('outline', 'none') != 'none'})
        still = text[text.index('prefers-reduced-motion: reduce'):]
        self.assertRegex(still, r'transition: none !important; animation: none !important')
        for size in re.findall(r'font(?:-size)?:[^;{}]*?([\d.]+)px', text):
            self.assertGreaterEqual(float(size), 11.5)


if __name__ == '__main__':
    unittest.main()
