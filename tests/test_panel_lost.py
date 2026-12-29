"""What the person is told of a change of modules in the sheet (.agents/panel/act-modules.js): what they lose and what they gain, one truth of
what each module can do, a choice that is not lost, and the names of undoing."""
import re
import unittest

from panel_page import said, under
from panel_sheet import CLINIC, SHOP, SheetTest, applied, done, ended, look, now, ready
from panel_support import NOON
from test_panel_modules import CLOSES, asks, buttons, plan
from test_panel_page import words

import optional  # noqa: E402

TAKE = "act.change('take', '{0}', ['/p/shop']); await settled(); "
BOTH = "const first = drawn(); await push('act-update'); say([first, drawn()]);"


class LostTests(SheetTest):
    def both(self, kind, name, there, **more):
        return self.sheet("act.change('" + kind + "', '" + name + "', ['/p/shop']); await settled(); " + BOTH,
                          {asks(SHOP, **{kind: name}): [there], 'modules ' + SHOP: [ready('m')]}, **more)

    def test_r9_taking_a_module_says_what_stops_working_and_which_commands_go_before_any_yes(self):
        for tree in self.both('take', 'factory', plan(SHOP, 'team', leave=['factory'])):
            self.assertIn('factory. Nothing verifies', said(tree))
            self.assertIn('In a terminal, these stop working: verify, integrate', said(tree))
            self.assertNotIn('Verifies each commit', said(tree), 'what it gives is said of putting it')
        for tree in self.both('take', 'factory', plan(SHOP, 'team', leave=['factory']), language='es'):
            self.assertIn('factory. Ya nada verifica', said(tree))
            self.assertIn('En la terminal dejan de funcionar: verify, integrate', said(tree))

    def test_r9_putting_a_module_says_what_it_gives_in_the_confirmation_too(self):
        for tree in self.both('put', 'factory', plan(SHOP, 'team,factory', ['team'], ['factory'])):
            self.assertIn('factory. Verifies each commit', said(tree))
            self.assertIn('In a terminal, these arrive: verify, integrate', said(tree))
            self.assertNotIn('Nothing verifies', said(tree))
        self.assertNotIn('In a terminal', said(self.both('put', 'insight', plan(SHOP, 'insight', [], ['insight']))[1]), 'one without commands says none')

    def test_r9_a_module_that_the_page_does_not_know_says_what_the_catalogue_says(self):
        for kind, more, start in (('take', {'leave': ['other']}, 'It goes without this: '), ('put', {'come': ['other']}, '')):
            for tree in self.both(kind, 'other', plan(SHOP, 'team', **more)):
                self.assertIn('other. ' + start + 'The catalogue on other', said(tree))
                self.assertIn(': order', said(tree))

    def test_r9_what_comes_by_the_way_is_told_too_and_once_for_several_projects(self):
        first, sure = self.sheet("act.change('take', 'factory', ['/p/shop', '/p/clinic']); await settled(); " + BOTH, {
            asks(one, take='factory'): [plan(one, 'x', come=['team'], leave=['factory'])] for one in (SHOP, CLINIC)} | {'modules ' + one: [ready(one)] for one in (SHOP, CLINIC)}, SHOP, CLINIC)
        for tree in (first, sure):
            self.assertEqual([said(tree).count(one) for one in ('Nothing verifies', 'team. Records with an owner')], [1, 1])

    def test_r9_a_confirmation_that_only_completes_a_plan_loses_nothing_and_a_refused_project_neither(self):
        half = plan(SHOP, 'team', leave=['factory'], plan=None, edited=None, clis=['codex'])
        tree = self.sheet(TAKE.format('factory') + "await push('act-plan'); say(drawn());", {asks(SHOP, take='factory'): [half], 'modules-plan ' + SHOP: [ready('p')]})
        self.assertNotIn('Nothing verifies', said(tree))
        tree = self.sheet(TAKE.format('factory') + "await push('act-update'); say(drawn());", {asks(SHOP, take='factory'): [plan(SHOP, 'team', leave=['factory'])], 'modules ' + SHOP: [{'why': 'busy'}]})
        self.assertNotIn('Nothing verifies', said(tree))

    def test_r9_every_module_of_the_catalogue_has_its_words_of_what_is_lost(self):
        for language, there in words().items():
            for kind in ('lost', 'module'):
                self.assertEqual({'{}.{}'.format(kind, name) for name in optional.catalogue()} - set(there), set(), language)

    def test_r20_a_module_that_leaves_with_an_update_says_what_is_lost_and_the_list_that_keeps_it(self):
        text = 'note: the module {!r} leaves: "modules" in .agents/agentic.json does not have it. What goes: {}. To keep it, plan and apply with --modules={}'
        every = {name: entry['purpose'] for name, entry in optional.catalogue().items()}
        for language, start in (('es', ' se quita: no está en la lista de módulos'), ('en', ' goes away: it is not in the list of modules')):
            for step in ('', "await push('act-update'); "):
                notes = [text.format(name, purpose, ','.join(every)) for name, purpose in dict(every, other='A thing. And more').items()]
                tree = self.sheet("await open('/p/shop'); " + step + 'say(drawn());', {'/plan?project=' + SHOP: [look(SHOP, notes=notes)]}, language=language)
                for name in every:
                    self.assertIn(name + start, said(tree))
                    self.assertIn(words()[language]['lost.' + name], said(tree))
                    self.assertNotIn(every[name], said(tree), 'the words of the page, where it has them')
                self.assertIn(' A thing. And more', said(tree))
                self.assertEqual([said(one) for one in under(tree, 'code')].count('--modules=' + ','.join(every)), len(notes), 'whole, to be copied')


class TruthTests(SheetTest):
    def test_r9_a_module_that_is_not_there_can_be_chosen_again_and_never_taken(self):
        """A project without a list whose files of the module are gone."""
        there = plan(SHOP, 'x', come=['factory'], can={'put': ['factory'], 'take': ['team'], 'part': ['insight']})
        script = """act.change('put', 'factory', ['/p/shop']); await settled(); const trees = [drawn()];
          for (const id of ['factory', 'factory', 'insight', 'insight']) { await push('act-module', { id }); trees.push(drawn()); } say(trees);"""
        trees = self.sheet(script, {asks(SHOP, 'factory'): [there], asks(SHOP): [there]})
        self.assertEqual([said(buttons(tree, 'act-module')[1]) for tree in trees], ['factoryput', 'factory', 'factoryput', 'factoryput', 'factoryput'])
        self.assertEqual({said(buttons(tree, 'act-module')[2]) for tree in trees}, {'insight'}, 'one that an update completes is neither put nor taken')


class ChoiceTests(SheetTest):
    HALF = plan(SHOP, 'x', leave=['factory'], plan=None, edited=None, clis=['codex'])
    BEGUN = CLOSES + TAKE.format('factory') + "await push('act-plan'); const ends = input.replies['/action?id=p']; input.replies['/action?id=p'] = [input.going]; await push('act-send'); close(); "

    def begun(self, script, *projects, ends='pass', **more):
        return self.sheet(self.BEGUN + script, dict({
            asks(SHOP, take='factory'): [self.HALF], asks(CLINIC, 'team'): [plan(CLINIC, 'x', [], ['team'], plan=None, edited=None, clis=['codex'])],
            'modules-plan ' + SHOP: [ready('p')], 'modules-plan ' + CLINIC: [ready('q')], '/action?id=p': [ended('p', SHOP, 'modules-plan', ends, result={})],
            '/action?id=q': [ended('q', CLINIC, 'modules-plan', result={})]}, **more), *projects, going=ended('p', SHOP, 'modules-plan', 'running'))

    def test_r9_going_back_to_a_plan_that_is_completed_returns_to_its_choice(self):
        for ends in ('pass', 'fail'):
            tree, asked = self.begun("calls.length = 0; input.replies['/action?id=p'] = ends; await push('act-all', {}, flat(act.button())); say([drawn(), calls.map(([name]) => name)]);", ends=ends)
            self.assertEqual(said(under(tree, 'h2')[0]), 'Modules of shop')
            self.assertEqual([one[1]['data-id'] for one in buttons(tree, 'act-module') if one[1]['aria-pressed'] == 'true'], ['factory'])
            self.assertIn(asks(SHOP, take='factory'), asked)
            self.assertNotIn('/plan?project=' + SHOP, asked)

    def test_r9_a_plan_beside_others_returns_to_its_own_choice_and_an_update_to_none(self):
        both, tree, asked = self.begun("""act.change('put', 'team', ['/p/clinic']); await settled(); await push('act-plan');
          const last = input.replies['/action?id=q']; input.replies['/action?id=q'] = [{ said: { ...input.going.said, id: 'q', project: '/p/clinic' } }]; await push('act-send'); close();
          Object.assign(input.replies, { '/action?id=p': ends, '/action?id=q': last }); await push('act-all', {}, flat(act.button())); const both = drawn(); calls.length = 0; await push('act-project', { root: '/p/shop' });
          const mine = drawn(); close(); await open('/p/shop'); say([both, mine, calls.map(([name]) => name).filter((name) => name.startsWith('/plan'))]);""", SHOP, CLINIC)
        self.assertEqual(len(buttons(both, 'act-project')), 2, 'two choices are not one sheet')
        self.assertEqual([one[1]['data-id'] for one in buttons(tree, 'act-module') if one[1]['aria-pressed'] == 'true'], ['factory'])
        self.assertEqual(asked, [asks(SHOP, take='factory'), '/plan?project=' + SHOP])


class UndoTests(SheetTest):
    def test_r9_undoing_has_the_name_of_what_it_undoes(self):
        for change, name in ((None, 'Undo the last change'), ({'come': [], 'leave': ['factory']}, 'Undo the change of modules')):
            last = dict(done(), modules=change)
            first, sure = self.sheet("await open('/p/shop'); const first = drawn(); await push('act-undo'); say([first, drawn()]);", {
                '/update?project=' + SHOP: [now(SHOP, last)], 'undo ' + SHOP: [ready('u', 'update-restore')]})
            self.assertIn('Last change by SMFF', said(first))
            self.assertEqual((said(under(sure, 'h2')[0]), said(buttons(sure, 'act-send')[0])), (name + ': shop', name))

    def test_r9_no_word_of_undoing_says_that_every_change_is_an_update(self):
        keys = 'act.name.undo', 'act.name.undo-modules', 'act.last', 'act.unaccepted', 'act.cutoff', 'open.unfinished'
        for language, there in words().items():
            for key in keys:
                self.assertIsNone(re.search('actualiza|update', there[key], re.I), (language, key))

    def test_r6_r9_the_result_says_where_the_undo_is(self):
        script = TAKE.format('factory') + "await push('act-update'); await push('act-send'); say(drawn());"
        def end(action='modules', **more):
            return {asks(SHOP, take='factory'): [plan(SHOP, 'team', leave=['factory'])], 'modules ' + SHOP: [ready('m')], '/action?id=m': [ended('m', SHOP, action, **more)]}
        tree = self.sheet(script, end(result=applied()))
        self.assertIn('To undo it, press Review: it is in “Last change by SMFF”', said(tree))
        self.assertEqual(said(buttons(tree, 'act-project')[0]), 'Review')
        self.assertNotIn('To undo it', said(self.sheet(script, end('undo', result={'files': 1}))), 'only of what can be undone')


if __name__ == '__main__':
    unittest.main()
