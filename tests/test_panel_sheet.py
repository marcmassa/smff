"""What the person asks SMFF to do from the page (.agents/panel/act.js): what is asked of the server and when, for one project and for
several, and what is read when it ends."""
import unittest

from panel_page import said, under
from panel_sheet import BANK, CLINIC, RELEASE, SHOP, SheetTest, applied, done, ended, look, names, now, project, ready
from panel_support import NOON


class AskedTests(SheetTest):
    def test_r1_to_open_a_project_only_looks_and_its_program_runs_only_after_a_yes_that_shows_the_command(self):
        half = look(SHOP, plan=None, edited=None, clis=['codex'])
        first, sure, calls = self.sheet('''await open('/p/shop'); const first = [drawn(), calls.slice()];
          await push('act-plan'); const sure = [drawn(), calls.slice()]; await push('act-send'); say([first, sure, calls]);''', {
              '/plan?project=' + SHOP: [half, look(SHOP, clis=['codex'], edited=names('.codex/hooks.json'))],
              'plan ' + SHOP: [ready('p', 'update-plan /p/shop --render --json', runs=True)], '/action?id=p': [ended('p', SHOP, 'plan', result={})]})
        self.assertEqual(sorted(one[0] for one in first[1]), ['/plan?project=' + SHOP, '/update?project=' + SHOP])
        self.assertEqual([one[1]['data-do'] for one in under(under(first[0], 'footer')[0], 'button')], ['act-look', 'act-plan'], 'no update without its whole plan')
        self.assertEqual((self.sent(sure[1], 'run'), self.sent(sure[1], 'confirm')), ([], [{'action': 'plan', 'project': SHOP, 'release': RELEASE}]))
        for words in ('It runs programs of this project', 'bash /smff/bootstrap.sh update-plan /p/shop --render --json'):
            self.assertIn(words, said(sure[0]))
        self.assertEqual(self.sent(calls, 'run'), [{'codes': ['p']}])
        self.assertGreater([one[0] for one in calls].index('run'), 3)
        self.assertEqual([one[0] for one in calls].count('/plan?project=' + SHOP), 2, 'and its plan is looked at again')

    def test_r1_two_quick_presses_send_one_code_once(self):
        calls = self.sheet('''await open('/p/shop'); await push('act-update'); act.acts['act-send'](); act.acts['act-send'](); await settled(); say(calls);''', {})
        self.assertEqual(self.sent(calls, 'run'), [{'codes': ['code' + SHOP]}])

    def test_r1_r8_what_is_open_is_asked_again_just_before_and_if_it_changed_nothing_is_sent(self):
        busy = [{'what': 'session', 'who': 'codex', 'since': NOON - 60, 'why': None}]
        first, again, calls = self.sheet('''await open('/p/shop'); await push('act-update'); const first = drawn(); await push('act-send');
          const again = [drawn(), calls.slice()]; await push('act-send'); say([first, again, calls]);''',
                                         {'update ' + SHOP: [ready('one'), ready('two', open=busy), ready('three', open=busy)], '/action?id=three': [ended('three', SHOP, result=applied())]})
        self.assertNotIn('codex', said(first))
        self.assertEqual(self.sent(again[1], 'run'), [])
        self.assertIn('codex', said(again[0]))
        self.assertIn('Something changed', said(under(again[0], name='asked')[0]))
        self.assertEqual(self.sent(calls, 'run'), [{'codes': ['three']}], 'the last code, and only that one')

    def test_r1_closing_the_sheet_while_it_asks_sends_nothing(self):
        calls = self.sheet('''let close = null; document.getElementById('act').addEventListener = (_, work) => { close = work; }; act.connect(page);
          await open('/p/shop'); await push('act-update'); act.acts['act-send'](); close(); await settled(); say(calls);''', {})
        self.assertEqual(self.sent(calls, 'run'), [])

    def test_r1_another_command_than_the_one_on_the_page_is_not_sent(self):
        tree, calls = self.sheet("await open('/p/shop'); await push('act-update'); await push('act-send'); say([drawn(), calls]);",
                                 {'update ' + SHOP: [ready('one'), ready('two', 'update-apply --other')]})
        self.assertEqual(self.sent(calls, 'run'), [])
        self.assertIn('update-apply --other', said(tree))

    CLOSES = "let close = null; document.getElementById('act').addEventListener = (_, work) => { close = work; }; act.connect(page); "

    def test_r1_a_confirmation_that_arrives_after_closing_does_not_open_the_sheet(self):
        shown = self.sheet(self.CLOSES + "await open('/p/shop'); act.acts['act-update'](); close(); await settled(); say(act.acting(input.now).length);", {})
        self.assertEqual(shown, 0)

    def test_r20_the_focus_goes_to_the_name_of_the_sheet_and_back_to_a_button(self):
        moves = self.sheet('''const moves = []; const sheet = document.getElementById('act'); sheet.showModal = () => moves.push('modal'); sheet.querySelector = (which) => ({ focus: () => moves.push(which) });
          document.body = document.activeElement = {}; document.querySelector = (which) => ({ focus: () => moves.push(which) });
          ''' + self.CLOSES + "await open('/p/shop'); await push('act-update'); close(); say(moves);", {})
        self.assertEqual(moves, ['modal', 'h2', 'h2', '#view .title'], 'once open, each step begins at its name')


class SeveralTests(SheetTest):
    def test_r4_the_warning_names_only_the_projects_that_changed_and_sends_nothing(self):
        tree, calls = self.sheet("await chosen(); await push('act-update'); await push('act-send'); say([drawn(), calls]);",
                                 {'update ' + BANK: [ready('old'), ready('new', 'update-apply --other')],
                                  'update ' + CLINIC: [ready('before'), {'why': 'verification'}]}, SHOP, CLINIC, BANK)
        warning = said(under(tree, name='asked')[0])
        self.assertIn('Something changed', warning)
        self.assertIn('bank', warning)
        self.assertIn('clinic', warning)
        self.assertNotIn('shop', warning)
        self.assertEqual(self.sent(calls, 'run'), [])

    def test_r4_each_one_has_its_plan_all_have_one_confirmation_and_each_one_its_result(self):
        other = ready('b', 'update-apply /p/bank')
        trees, calls = self.sheet('''const trees = []; await push('act-pick', {}, flat(act.several(data.projects))); await push('act-behind'); trees.push(drawn());
          await push('act-choose', { root: '/p/old' }); await push('act-look'); trees.push(drawn()); await push('act-update'); trees.push(drawn());
          await push('act-send'); trees.push(drawn()); say([trees, calls]);''', {
              'update ' + CLINIC: [{'why': 'verification'}], 'update ' + BANK: [other], '/plan?project=/p/old': [look('/p/old', files={'change': []})], '/update?project=/p/old': [now('/p/old')],
              '/update?project=' + CLINIC: [now(CLINIC, open=[{'what': 'verification', 'who': 'abc123', 'since': NOON, 'why': None}])],
              '/action?id=b': [ended('b', BANK, state='fail', output='[FAIL] update: disk full', command='x')]}, SHOP, CLINIC, BANK,
                                  projects=[project(SHOP), project(CLINIC), project(BANK), project('/p/old', 'current'), project('/p/smff', 'origin')])
        chips = {one[1]['data-root']: one[1]['aria-pressed'] for one in under(trees[0], name='chip')}
        self.assertEqual(chips, {SHOP: 'true', CLINIC: 'true', BANK: 'true', '/p/old': 'false'}, 'those behind are chosen, and SMFF itself is not there')
        self.assertEqual([said(under(one, 'h3')[0]) for one in under(trees[1], name='part')], ['shop', 'clinic', 'bank', 'old'])
        self.assertIn('Up to date', said(under(trees[1], name='part')[3]))
        self.assertEqual(len(self.sent(calls, 'confirm')), 3 + 2, 'one for each with something to do; and again, of those that can be')
        clinic = said(under(trees[2], name='part')[1])
        self.assertIn('A full verification is running (abc123', clinic)
        self.assertIn('Update (2)', said(under(trees[2], 'footer')[0]))
        self.assertEqual(self.sent(calls, 'run'), [{'codes': ['code' + SHOP, 'b']}])
        results = under(trees[3], name='part')
        self.assertEqual([said(under(one, 'h3')[0]) for one in results], ['shop', 'bank'])
        self.assertIn('disk full', said(results[1]))
        self.assertIn('1 of 2', said(under(trees[3], 'h2')[0]))

    def test_r4_the_button_of_several_waits_for_all_their_plans(self):
        script = "await chosen(); say(drawn());"
        for slow, there in ('never', []), (look(CLINIC), ['act-update']):
            tree = self.sheet(script, {'/plan?project=' + CLINIC: [slow]}, SHOP, CLINIC)
            self.assertEqual([one[1]['data-do'] for one in under(under(tree, 'footer')[0], 'button')], ['act-look'] + there)

    def test_r4_completing_the_plan_of_one_leaves_the_others_with_it(self):
        tree = self.sheet('''await chosen(); await push('act-plan'); await push('act-send'); say(drawn());''', {
            '/plan?project=' + SHOP: [look(SHOP, plan=None, edited=None, clis=['codex']), look(SHOP, clis=['codex'])], 'plan ' + SHOP: [ready('p', runs=True)],
            '/action?id=p': [ended('p', SHOP, 'plan', result={})]}, SHOP, CLINIC)
        self.assertEqual([said(under(one, 'h3')[0]) for one in under(tree, name='part')], ['shop', 'clinic'])
        self.assertIn('Update (2)', said(under(tree, 'footer')[0]))

    def test_r4_what_ended_does_not_wait_for_the_next_question_about_the_projects(self):
        tree, bar = self.sheet('''await chosen(); await push('act-plan'); data.actions = input.late; await push('act-send');
          say([drawn(), Boolean(act.button())]);''', {
            '/plan?project=' + SHOP: [look(SHOP, plan=None, edited=None, clis=['codex']), look(SHOP, clis=['codex'])], 'plan ' + SHOP: [ready('p', runs=True)],
            '/action?id=p': [ended('p', SHOP, 'plan', result={})]}, SHOP, CLINIC, late=[ended('p', SHOP, 'plan', state='running')['said']])
        self.assertIn('Update (2)', said(under(tree, 'footer')[0]), 'no project is left out because the page is late')
        self.assertFalse(bar)

    def test_r4_from_a_result_to_a_project_and_back_nothing_is_sent_again(self):
        tree, calls = self.sheet('''await chosen(); await push('act-update'); await push('act-send');
          data.actions = input.after;
          await push('act-project', { root: '/p/shop' }); await push('act-all'); say([drawn(), calls]);''', {}, SHOP, CLINIC,
                                 after=[ended('code' + root, root)['said'] for root in (SHOP, CLINIC)])
        self.assertEqual(len(under(tree, name='part')), 2)
        self.assertEqual(len(self.sent(calls, 'run')), 1)


class EndTests(SheetTest):
    UPDATE = "await open('/p/shop'); await push('act-update'); await push('act-send'); say([drawn(), calls]);"

    def ends(self, *actions, after=None, language='en'):
        replies = {'/action?id=code' + SHOP: list(actions)}
        if after:
            replies['/update?project=' + SHOP] = [now(SHOP), after]
        return self.sheet(self.UPDATE, replies, language=language)

    def test_r5_a_command_that_ended_well_is_not_yet_an_update_that_is_accepted(self):
        for version, title, word in (({'accepted': True, 'said': 'x'}, 'good', 'Update: done, and the project accepts its version'),
                                     ({'accepted': False, 'said': 'no <b>such</b> thing'}, 'warn', 'Its command version gives an error'), (None, 'warn', 'Its command version gives an error')):
            tree, _ = self.ends(ended('x', SHOP, result=applied(version=version)))
            self.assertEqual('good' in under(under(tree, name='strong')[0], 'svg')[0][1]['class'], title == 'good')
            self.assertIn(word, said(tree))
        self.assertNotIn('accepts its version', said(tree))
        tree, _ = self.ends(ended('x', SHOP, result=None))
        self.assertIn('did not say what it did', said(tree))

    def test_r5_it_says_what_stays_different_what_was_replaced_and_that_nothing_is_committed(self):
        tree, _ = self.ends(ended('x', SHOP, result=applied(changed=7, conflicts=['docs/mine.md'], rendered={'clis': ['codex'], 'changed': ['a', 'b'], 'replaced': ['.codex/hooks.json']})))
        words = said(tree)
        for one in ('7 files changed', '2 generated files', 'docs/mine.md', '.codex/hooks.json', '.harness/backups/1.1-aaa/generated', 'Nothing is committed'):
            self.assertIn(one, words)

    def test_r4_r6_after_what_did_not_end_well_the_project_is_asked_how_it_is(self):
        for after, words in ((now(SHOP), 'is as it was before'), (now(SHOP, done(at=NOON - 500)), 'is as it was before'), (now(SHOP, done(at=NOON + 1)), 'the change was made all the same'),
                             (now(SHOP, done(state='started')), 'it is halfway'), ({'why': 'silent'}, 'could not be checked')):
            for state in ('limit', 'lost', 'fail'):
                tree, calls = self.ends(ended('x', SHOP, state=state, output='what it said'), after=after)
                self.assertIn(words, said(tree), (state, after))
                self.assertIn('what it said', said(tree))
                self.assertGreater([one[0] for one in calls][::-1].index('run'), [one[0] for one in calls][::-1].index('/update?project=' + SHOP), 'after it ended')

    def test_r1_an_answer_that_was_lost_is_looked_for_and_never_sent_again(self):
        for found, words in ((ended('x', SHOP, result=applied()), 'accepts its version'), ({'why': 'gone'}, 'nobody knows how it ended')):
            tree, calls = self.sheet(self.UPDATE, {'run': [{'why': 'silent'}], '/action?id=code' + SHOP: [found]})
            self.assertIn(words, said(tree))
            self.assertEqual(len(self.sent(calls, 'run')), 1)

    def test_r4_a_project_that_changed_after_its_plan_leads_to_looking_again(self):
        tree, _ = self.ends(ended('x', SHOP, state='fail', why='changed', output='x'))
        self.assertIn('changed after what you saw', said(tree))
        self.assertIn('act-project', [one[1]['data-do'] for one in under(tree, 'button')])

if __name__ == '__main__':
    unittest.main()
