"""Changing the modules of one project or of several in the sheet of the page (.agents/panel/act.js and act-modules.js): what each one gets,
what cannot leave, the confirmation, the result and undoing."""
import unittest

from panel_page import said, under
from panel_sheet import BANK, CLINIC, RELEASE, SHOP, SheetTest, applied, done, ended, look, names, now, project, ready
from panel_support import NOON

ALL = ['team', 'factory', 'insight']
CLOSES = "let close = null; document.getElementById('act').addEventListener = (_, work) => { close = work; }; act.connect(page); "


ABOUT = {'team': ['workflow-init'], 'factory': ['verify', 'integrate'], 'insight': [], 'other': ['order']}


def plan(root, listed, had=ALL, come=(), leave=(), also=0, needs=(), commands=None, can=None, **more):
    """What `/plan` says of a change of modules. `had`, those that it has whole; or `can`, what each one can do there."""
    found = look(root, **dict({'files': {'change': names('.agents/agentic.json') if come or leave else []}}, **more))
    found['said']['modules'] = {'list': listed, 'needs': list(needs),
                                'can': can or {'put': [name for name in ALL if name not in had], 'take': list(had), 'part': []},
                                'about': {name: {'purpose': 'The catalogue on ' + name, 'commands': words} for name, words in ABOUT.items() if name in ALL + list(come) + list(leave)}, 'come': list(come), 'leave': list(leave), 'also': also,
                                'commands': dict({'add': [], 'take': [], 'kept': []}, **commands or {})}
    return found


def asks(root, put='', take=''):
    return '/plan?project={}&put={}&take={}'.format(root, put, take)


def buttons(tree, name):
    return [one for one in under(tree, 'button') if one[1]['data-do'] == name]


class SheetTests(SheetTest):
    TAKE = "act.change('take', 'factory', ['/p/shop']); await settled(); "

    def test_r9_one_module_from_the_drawing_to_its_result_with_one_yes(self):
        there = plan(SHOP, 'team,insight', leave=['factory'], commands={'take': ['fix']}, files={'change': names('.agents/agentic.json'), 'gone': names('.agents/lib/verify.py')})
        first, sure, end, calls = self.sheet(self.TAKE + "const first = [drawn(), calls.slice()]; await push('act-update'); const sure = [drawn(), calls.slice()]; await push('act-send'); say([first, sure, drawn(), calls]);", {
            asks(SHOP, take='factory'): [there], 'modules ' + SHOP: [ready('m', 'update-apply --modules=team,insight')],
            '/action?id=m': [ended('m', SHOP, 'modules', result=applied(modules={'come': [], 'leave': ['factory'], 'commands': {'add': [], 'take': ['fix'], 'kept': []}}))]})
        self.assertEqual(sorted(one[0] for one in first[1]), [asks(SHOP, take='factory'), '/update?project=' + SHOP], 'to drop it only looks')
        self.assertEqual(said(under(first[0], 'h2')[0]), 'Modules of shop')
        for tree in (first[0], sure[0]):
            self.assertIn('1 module goes away: factory', said(tree))
            self.assertIn('.agents/lib/verify.py', said(tree))
            self.assertIn('/fix', said(tree))
        self.assertIn('--modules=team,insight', said(sure[0]))
        self.assertIn('factory. Nothing verifies', said(first[0]), 'what the person loses, in plain words')
        self.assertEqual(self.sent(sure[1], 'run'), [])
        self.assertEqual(self.sent(calls, 'confirm'), [{'action': 'modules', 'project': SHOP, 'release': RELEASE, 'modules': 'team,insight', 'plan': 'a' * 64}] * 2)
        self.assertEqual(self.sent(calls, 'run'), [{'codes': ['m']}])
        self.assertIn('accepts its version', said(end))
        self.assertIn('1 module goes away: factory', said(end))
        self.assertIn('Nothing is committed', said(end))

    def test_r9_a_plan_that_a_program_must_complete_is_completed_for_its_list(self):
        half = plan(SHOP, 'team,insight', leave=['factory'], plan=None, edited=None, clis=['codex'])
        tree, calls = self.sheet(self.TAKE + "await push('act-plan'); await push('act-send'); say([drawn(), calls]);", {
            asks(SHOP, take='factory'): [half, plan(SHOP, 'team,insight', leave=['factory'], clis=['codex'])],
            'modules-plan ' + SHOP: [ready('p', runs=True)], '/action?id=p': [ended('p', SHOP, 'modules-plan', result={})]})
        self.assertEqual(self.sent(calls, 'confirm')[0], {'action': 'modules-plan', 'project': SHOP, 'release': RELEASE, 'modules': 'team,insight'})
        self.assertEqual((said(under(tree, 'h2')[0]), len(buttons(tree, 'act-update'))), ('Modules of shop', 1), 'and the change is still the one that was asked for')

    def test_r9_several_projects_say_what_each_one_gets_and_only_those_that_change_go_on(self):
        look_, sure, calls = self.sheet('''act.change('put', 'factory', ['/p/shop', '/p/clinic', '/p/bank']); await settled(); const first = drawn(); await push('act-update'); say([first, drawn(), calls]);''', {
            asks(SHOP, 'factory'): [plan(SHOP, 'team,factory', ['team'], ['factory'], also=3)], asks(CLINIC, 'factory'): [plan(CLINIC, 'team,factory,insight', files={'change': names('docs/a.md')}, also=1)],
            asks(BANK, 'factory'): [plan(BANK, 'factory,insight', ['insight'], ['factory'])], 'modules ' + SHOP: [ready('a')], 'modules ' + BANK: [ready('b')]}, SHOP, CLINIC, BANK)
        cards = {said(under(one, 'h3')[0]): said(one) for one in under(look_, name='part')}
        self.assertIn('1 module arrives: factory', cards['shop'])
        self.assertIn('also updates the framework: 3 files more', cards['shop'])
        self.assertIn('Nothing changes here', cards['clinic'], 'one that has it is not updated by the way')
        self.assertNotIn('docs/a.md', cards['clinic'])
        self.assertNotIn('also updates', cards['bank'])
        self.assertIn('2 of 3', said(under(look_, name='heard')[0]))
        self.assertEqual([(one['project'], one['modules']) for one in self.sent(calls, 'confirm')], [(SHOP, 'team,factory'), (BANK, 'factory,insight')])
        self.assertEqual([said(under(one, 'h3')[0]) for one in under(sure, name='part')], ['shop', 'bank'])
        self.assertIn('Change the modules (2)', said(under(sure, 'footer')[0]))

    def test_r9_what_a_setting_needs_is_said_before_any_yes_and_the_others_go_on(self):
        refused = plan(SHOP, 'team,factory', needs=[{'module': 'insight', 'by': ['activity.enabled', '<b>x</b>'], 'more': 7}], why='needs', plan=None)
        tree = self.sheet("act.change('take', 'insight', ['/p/shop', '/p/clinic']); await settled(); say(drawn());", {
            asks(SHOP, take='insight'): [refused], asks(CLINIC, take='insight'): [plan(CLINIC, 'team,factory', leave=['insight'])]}, SHOP, CLINIC)
        shop, clinic = under(tree, name='part')
        for words in ('insight', 'activity.enabled, <b>x</b> and 7 more', '.agents/agentic.json'):
            self.assertIn(words, said(shop))
        self.assertEqual(under(shop, 'b'), [], 'a name of the project is only ever text')
        self.assertIn('1 module goes away: insight', said(clinic))
        self.assertIn('Change the modules', said(under(tree, 'footer')[0]))

    def test_r9_a_project_that_cannot_be_updated_says_the_same_as_with_an_update(self):
        for why, words in (('ahead', 'never had'), ('record', 'no record of its installation'), ('origin', 'SMFF itself')):
            tree = self.sheet(self.TAKE + 'say(drawn());', {asks(SHOP, take='factory'): [look(SHOP, why=why, plan=None)]})
            self.assertIn(words, said(tree))
            self.assertEqual([one[1]['data-do'] for one in under(under(tree, 'footer')[0], 'button')], ['act-look'])

    def test_r9_a_command_that_stays_or_that_does_not_come_says_why(self):
        kept = [{'name': 'fix', 'reason': 'changed here; its module leaves'}, {'name': 'tell', 'reason': 'of the project; the one of the module is not added'}]
        tree = self.sheet(self.TAKE + 'say(drawn());', {asks(SHOP, take='factory'): [plan(SHOP, 'team', leave=['factory'], commands={'add': ['new'], 'kept': kept})]})
        for words in ('/new', '/fix stays: somebody changed it here', '/tell does not come: the project has another with that name'):
            self.assertIn(words, said(tree))


class ChooseTests(SheetTest):
    def test_r9_more_modules_change_at_once_and_each_press_asks_for_the_new_plan(self):
        script = '''act.change('take', 'factory', ['/p/shop']); await settled(); const trees = [drawn()];
          await push('act-module', { id: 'insight' }); trees.push(drawn()); await push('act-module', { id: 'factory' }); trees.push(drawn()); await push('act-module', { id: 'insight' }); say([...trees, drawn(), calls]);'''
        first, both, one, none, calls = self.sheet(script, {
            asks(SHOP, take='factory'): [plan(SHOP, 'team,insight', leave=['factory'])], asks(SHOP, take='factory,insight'): [plan(SHOP, 'team', leave=['factory', 'insight'])],
            asks(SHOP, take='insight'): [plan(SHOP, 'team,factory', leave=['insight'])], asks(SHOP): [plan(SHOP, 'team,factory,insight')]})
        chosen = [[chip[1]['data-id'] for chip in buttons(tree, 'act-module') if chip[1]['aria-pressed'] == 'true'] for tree in (first, both, one, none)]
        self.assertEqual(chosen, [['factory'], ['factory', 'insight'], ['insight'], []])
        self.assertIn('2 modules go away: factory, insight', said(both))
        self.assertIn('Nothing changes here', said(none))
        self.assertEqual(buttons(none, 'act-update'), [])
        self.assertEqual([call for call in calls if call[0] in ('run', 'confirm')], [])

    def test_r9_where_some_have_it_a_module_is_put_taken_or_left(self):
        script = '''act.change('put', 'factory', ['/p/shop', '/p/clinic']); await settled(); const trees = [drawn()];
          for (let turn = 0; turn < 3; turn += 1) { await push('act-module', { id: 'factory' }); trees.push(drawn()); } say([trees, calls.map(([name]) => name).filter((name) => name.includes('shop&'))]);'''
        replies = {asks(root, put, take): [plan(root, 'x', had)] for root, had in ((SHOP, ALL), (CLINIC, ['team'])) for put, take in (('factory', ''), ('', 'factory'), ('', ''))}
        trees, calls = self.sheet(script, replies, SHOP, CLINIC)
        self.assertEqual([said(buttons(tree, 'act-module')[1]).replace('factory', '') for tree in trees], ['put', 'take', '', 'put'])
        self.assertEqual(calls, [asks(SHOP, 'factory'), asks(SHOP, take='factory'), asks(SHOP), asks(SHOP, 'factory')])

    def test_r9_an_old_answer_never_draws_over_another_choice(self):
        slow = "const tell = page.tell; const held = []; page.tell = async (path, body) => { if (path.includes('take=factory,insight')) await new Promise((done) => { held.push(done); }); return tell(path, body); }; "
        tree = self.sheet(slow + "act.change('take', 'insight', ['/p/shop']); await settled(); await push('act-module', { id: 'factory' }); await push('act-module', { id: 'insight' }); held.forEach((done) => done()); await settled(); say([held.length, drawn()]);", {
            asks(SHOP, take='insight'): [plan(SHOP, 'x', leave=['insight'])], asks(SHOP, take='factory'): [plan(SHOP, 'x', leave=['factory'])], asks(SHOP, take='factory,insight'): [plan(SHOP, 'x', leave=['factory', 'insight'])]})
        self.assertEqual(tree[0], 1)
        self.assertIn('1 module goes away: factory', said(tree[1]))

    def test_r9_a_confirmation_that_was_asked_for_another_choice_is_not_opened(self):
        slow = "const tell = page.tell; let free = null; page.tell = async (path, body) => { if (body) await new Promise((done) => { free = done; }); return tell(path, body); }; "
        there = {asks(SHOP, take='factory'): [plan(SHOP, 'team,insight', leave=['factory'])], asks(SHOP, take='factory,insight'): [plan(SHOP, 'team', leave=['factory', 'insight'])], 'modules ' + SHOP: [ready('m')]}
        tree = self.sheet(slow + "act.change('take', 'factory', ['/p/shop']); await settled(); await push('act-update'); await push('act-module', { id: 'insight' }); free(); await settled(); say(drawn());", there)
        self.assertEqual((buttons(tree, 'act-send'), len(buttons(tree, 'act-update'))), ([], 1))

    def test_r9_a_change_that_was_closed_is_not_part_of_the_next_update(self):
        tree, calls = self.sheet(CLOSES + "act.change('take', 'factory', ['/p/shop']); await settled(); close(); await open('/p/shop'); await push('act-update'); say([drawn(), calls]);",
                                 {asks(SHOP, take='factory'): [plan(SHOP, 'team', leave=['factory'])]})
        self.assertEqual(self.sent(calls, 'confirm'), [{'action': 'update', 'project': SHOP, 'release': RELEASE, 'plan': 'a' * 64}])
        self.assertNotIn('goes away: factory', said(tree))


    def test_r9_nor_of_the_next_update_of_several(self):
        calls = self.sheet(CLOSES + "act.change('take', 'factory', ['/p/shop']); await settled(); close(); calls.length = 0; await chosen(); say(calls.map(([name]) => name));", {}, SHOP, CLINIC)
        self.assertEqual({call for call in calls if call.startswith('/plan')}, {'/plan?project=' + SHOP, '/plan?project=' + CLINIC})

    def test_r9_what_the_last_project_had_is_not_asked_of_the_next(self):
        script = CLOSES + '''act.change('take', 'factory', ['/p/shop']); await settled(); close(); act.change('put', 'factory', ['/p/clinic']); await settled(); const first = drawn(); await push('act-module', { id: 'factory' }); say([first, drawn()]);'''
        trees = self.sheet(script, {asks(SHOP, take='factory'): [plan(SHOP, 'x')], asks(CLINIC, 'factory'): [plan(CLINIC, 'x', [])], asks(CLINIC): [plan(CLINIC, 'x', [])]}, SHOP, CLINIC)
        self.assertEqual([said(buttons(tree, 'act-module')[1]) for tree in trees], ['factoryput', 'factory'], 'where nobody has it, it cannot be taken')

    def test_r9_while_another_choice_is_read_the_plan_of_the_last_one_cannot_be_confirmed(self):
        tree = self.sheet("act.change('take', 'factory', ['/p/shop']); await settled(); await push('act-module', { id: 'insight' }); say(drawn());", {
            asks(SHOP, take='factory'): [plan(SHOP, 'team,insight', leave=['factory'])], asks(SHOP, take='factory,insight'): ['never']})
        self.assertEqual((buttons(tree, 'act-update'), len(buttons(tree, 'act-module'))), ([], 3))

    def test_r9_what_only_comes_by_the_way_changes_no_project(self):
        for kind, more in (('put', {'come': ['team']}), ('take', {'leave': ['team']})):
            tree = self.sheet("act.change('" + kind + "', 'factory', ['/p/shop']); await settled(); say(drawn());", {asks(SHOP, **{kind: 'factory'}): [plan(SHOP, 'x', **more)]})
            self.assertIn('Nothing changes here', said(tree))
            self.assertEqual(buttons(tree, 'act-update'), [])


class AfterTests(SheetTest):
    def test_r9_a_plan_that_could_not_be_completed_says_why_and_is_no_change_of_the_list(self):
        half = plan(SHOP, 'team', leave=['factory'], plan=None, edited=None, clis=['codex'])
        tree, bar = self.sheet(SheetTests.TAKE + "await push('act-plan'); data.actions = input.late; await push('act-send'); say([drawn(), Boolean(act.button())]);", {
            asks(SHOP, take='factory'): [half], 'modules-plan ' + SHOP: [ready('p')], '/action?id=p': [ended('p', SHOP, 'modules-plan', 'fail', output='no renderer')],
            '/update?project=' + SHOP: [now(SHOP, done())]}, late=[ended('p', SHOP, 'modules-plan', 'fail')['said']])
        self.assertIn('no renderer', said(tree))
        self.assertNotIn('Last change', said(tree), 'the sheet is only of the change')
        self.assertFalse(bar)

    def test_r9_undoing_says_that_the_modules_go_back_too(self):
        last = dict(done(files=['.agents/agentic.json']), modules={'come': ['team'], 'leave': ['factory']})
        first, sure = self.sheet("await open('/p/shop'); const first = drawn(); await push('act-undo'); say([first, drawn()]);", {
            '/update?project=' + SHOP: [now(SHOP, last)], 'undo ' + SHOP: [ready('u', 'update-restore')]})
        for tree in (first, sure):
            self.assertIn('Undoing takes out again: team', said(tree))
            self.assertIn('Undoing brings back: factory', said(tree))

    def test_r9_after_a_change_that_failed_the_project_is_asked_how_it_is(self):
        for after, words in ((now(SHOP), 'is as it was before'), (now(SHOP, done(at=NOON + 1)), 'the change was made all the same')):
            tree = self.sheet(SheetTests.TAKE + "await push('act-update'); await push('act-send'); say(drawn());", {
                asks(SHOP, take='factory'): [plan(SHOP, 'team', leave=['factory'])], 'modules ' + SHOP: [ready('m')], '/update?project=' + SHOP: [now(SHOP), after],
                '/action?id=m': [ended('m', SHOP, 'modules', 'fail', output='disk full')]})
            self.assertIn(words, said(tree))
        tree = self.sheet(SheetTests.TAKE + "await push('act-update'); await push('act-send'); say(drawn());", {
            asks(SHOP, take='factory'): [plan(SHOP, 'team', leave=['factory'])], 'modules ' + SHOP: [ready('m')],
            '/action?id=m': [ended('m', SHOP, 'modules', result=applied(version={'accepted': False, 'said': 'no'}))]})
        self.assertIn('Its command version gives an error', said(tree), 'files that changed are not yet a change that works')

    def test_r20_after_closing_the_focus_goes_back_to_the_piece_wherever_it_is_now(self):
        for there, first in (('{ focus() { moves.push(which); } }', '[data-ground] [data-id="factory"]'), ("which.startsWith('[data-ground') ? null : { focus() { moves.push(which); } }", '#view .title'),
                             ("which !== '[data-do^=act-]' ? null : { focus() { moves.push(which); } }", '[data-do^=act-]')):
            moves = self.sheet("const moves = []; document.body = document.activeElement = {}; document.querySelector = (which) => (" + there + "); " + CLOSES +
                               "act.change('take', 'factory', ['/p/shop']); await settled(); close(); say(moves);", {})
            self.assertEqual(moves, [first])

    def test_r9_in_spanish_and_with_several_modules(self):
        tree = self.sheet("act.change('put', 'team', ['/p/shop']); await settled(); say(drawn());", {asks(SHOP, 'team'): [plan(SHOP, 'x', [], ['team', 'factory'])]}, language='es')
        self.assertIn('Llegan 2 módulos: team, factory', said(tree))
        self.assertIn('Módulos de shop', said(under(tree, 'h2')[0]))


if __name__ == '__main__':
    unittest.main()
