"""What the page says of one project before anything is done (.agents/panel/act.js): undoing, its different files, what is open in it, what
runs when the page is opened again, and why there is no plan."""
import unittest

from panel_page import said, under
from panel_sheet import BANK, CLINIC, RELEASE, SHOP, SheetTest, applied, differs, done, ended, look, now, project, ready
from panel_support import NOON


class ChoiceTests(SheetTest):
    def test_r6_undoing_lists_every_file_and_everything_that_was_accepted(self):
        files = ['docs/{}.md'.format(number) for number in range(40)]
        last = done(files=files, generated=['.codex/hooks.json'], accepted=['docs/taken.md'], through='accept-b')
        tree, calls = self.sheet("await open('/p/shop'); await push('act-undo'); const tree = drawn(); await push('act-send'); say([tree, calls]);", {
            '/update?project=' + SHOP: [now(SHOP, last)], 'undo ' + SHOP: [ready('u', 'update-restore')], '/action?id=u': [ended('u', SHOP, 'undo', result={'restored': 'x', 'files': 42})]})
        shown = [said(one) for one in under(tree, 'li')]
        self.assertEqual(shown, files + ['.codex/hooks.json', 'docs/taken.md'])
        self.assertEqual(under(tree, 'details'), [], 'none of it is folded')
        self.assertEqual(self.sent(calls, 'confirm')[0], {'action': 'undo', 'project': SHOP, 'update': '1.1-aaa', 'through': 'accept-b'})

    def test_r6_a_file_edited_after_the_update_gives_the_whole_command_for_the_terminal(self):
        tree = self.sheet("await open('/p/shop'); await push('act-undo'); await push('act-send'); say(drawn());", {
            '/update?project=' + SHOP: [now(SHOP, done())], 'undo ' + SHOP: [ready('u')], '/action?id=u': [
                ended('u', SHOP, 'undo', 'fail', command='bash /s/bootstrap.sh update-restore /p/shop --id=1.1-aaa --through=1.1-aaa',
                      output='[FAIL] update: edited after the update, restore would overwrite: docs/a.md. Rerun with --overwrite-edits to discard those edits.')]})
        self.assertIn('bash /s/bootstrap.sh update-restore /p/shop --id=1.1-aaa --through=1.1-aaa --overwrite-edits', [said(one) for one in under(tree, 'code')])
        self.assertIn('is as it was before', said(tree))

    DIFFERENT = {'/plan?project=' + SHOP: [look(SHOP, files={'change': [], 'different': [differs('docs/my file.md')]})],
                 '/update?project=' + SHOP: [now(SHOP, done(), [differs('docs/my file.md'), differs('docs/gone.md', 'no longer shipped, but changed locally', take=False)])],
                 '/difference?project=/p/shop&file=docs/my file.md': [{'said': {'path': 'docs/my file.md', 'shown': 'docs/my file.md', 'take': True, 'kind': 'text', 'cut': False, 'ours': True, 'smff': True,
                                                                                'current': 'd' * 64, 'text': '@@ -1 +1 @@\n-<img src=x> ours\n+theirs\n'}}],
                 '/difference?project=/p/shop&file=docs/gone.md': [{'said': {'path': 'docs/gone.md', 'shown': 'x', 'take': False, 'kind': 'binary', 'cut': False, 'ours': True, 'smff': False, 'current': 'e' * 64, 'text': None}}],
                 'take ' + SHOP: [ready('t', 'update-accept')], 'keep ' + SHOP: [ready('k', 'update-keep')],
                 '/action?id=t': [ended('t', SHOP, 'take', result={'accepted': ['docs/my file.md'], 'backup': '.harness/backups/accept-b'})]}

    def test_r7_a_file_is_taken_after_its_difference_and_the_text_of_the_project_has_a_copy(self):
        script = '''await open('/p/shop'); const before = drawn(); await push('act-file', { path: 'docs/my file.md' }); const seen = drawn();
          await push('act-take'); const sure = drawn(); await push('act-send'); say([before, seen, sure, drawn(), calls]);'''
        before, seen, sure, after, calls = self.sheet(script, self.DIFFERENT)
        self.assertNotIn('act-take', [one[1]['data-do'] for one in under(before, 'button')])
        lines = under(under(seen, name='diff')[0], 'span')
        self.assertEqual([(one[1].get('class'), said(one)) for one in lines][:3], [('place', '@@ -1 +1 @@'), ('ours', '-<img src=x> ours'), ('smff', '+theirs')])
        self.assertEqual(under(seen, 'img'), [])
        self.assertIn("The project’s text is replaced", said(sure))
        self.assertIn('.harness/backups', said(sure))
        self.assertEqual(self.sent(calls, 'confirm')[0], {'action': 'take', 'project': SHOP, 'release': RELEASE, 'file': 'docs/my file.md', 'current': 'd' * 64})
        self.assertIn('.harness/backups/accept-b/before', said(under(after, name='part')[0]))
        self.assertIn('act-undo', [one[1]['data-do'] for one in under(after, 'button')], 'and it is back in the project')

    def test_r7_only_what_can_be_done_is_offered_and_a_file_without_a_choice_stays(self):
        tree = self.sheet("await open('/p/shop'); await push('act-file', { path: 'docs/gone.md' }); say(drawn());", self.DIFFERENT)
        inside = under(tree, name='inside')[0]
        self.assertEqual([one[1]['data-do'] for one in under(inside, 'button')], ['act-keep'])
        self.assertIn('will be here again', said(tree))
        waits = dict(self.DIFFERENT, **{'/plan?project=' + SHOP: [look(SHOP, files={'different': [differs('docs/my file.md')]})]})
        tree = self.sheet("await open('/p/shop'); await push('act-file', { path: 'docs/my file.md' }); say(drawn());", waits)
        self.assertEqual(under(under(tree, name='inside')[0], 'button'), [], 'a choice before the update would change its plan')

    def test_r7_when_main_moved_a_difference_says_to_look_again(self):
        tree = self.sheet("await open('/p/shop'); await push('act-file', { path: 'docs/my file.md' }); say(drawn());",
                          dict(self.DIFFERENT, **{'/difference?project=/p/shop&file=docs/my file.md': [{'why': 'moved'}]}))
        self.assertIn('The main line of SMFF has moved', said(under(tree, name='choices')[0]))


class StateTests(SheetTest):
    HALF = {'/plan?project=' + SHOP: [look(SHOP, why='plan', said='the update 1.1-aaa did not end', plan=None, release=None, open=[{'what': 'unfinished', 'who': '1.1-aaa', 'since': None, 'why': None}])],
            '/update?project=' + SHOP: [now(SHOP, done(state='started'), open=[{'what': 'unfinished', 'who': '1.1-aaa', 'since': None, 'why': None}])]}

    def test_r8_an_unfinished_update_runs_now_or_was_cut_and_the_button_says_which_one_it_repairs(self):
        tree = self.sheet("await open('/p/shop'); say(drawn());", self.HALF)
        words = said(tree)
        self.assertIn('1.1-aaa was left halfway', words)
        [undo] = [one for one in under(tree, 'button') if one[1]['data-do'] == 'act-undo']
        self.assertEqual(said(undo), 'Repair it by undoing…')
        running = [ended('x', SHOP, state='running')['said']]
        tree = self.sheet("act.acts['act-project']({ root: '/p/shop' }); await settled(); say(drawn());", self.HALF, actions=running)
        self.assertIn('Update: running', said(tree))
        self.assertNotIn('left halfway', said(tree))
        self.assertNotIn('act-undo', [one[1]['data-do'] for one in under(tree, 'button')])

    def test_r8_after_a_reload_or_in_another_tab_what_runs_is_there_and_nothing_is_sent(self):
        there = [ended('a', SHOP, state='running')['said'], ended('b', CLINIC, state='waiting')['said']]
        row, bar, tree, calls = self.sheet('''const [row, bar] = [flat(act.offer(data.projects[0])), flat(act.button())]; await push('act-all', {}, bar); say([row, bar, drawn(), calls]);''',
                                           {'/action?id=a': [ended('a', SHOP, state='running'), ended('a', SHOP, result=applied())], '/action?id=b': [ended('b', CLINIC, result=applied())]}, SHOP, CLINIC, actions=there)
        self.assertEqual((row[1]['data-do'], said(bar)), ('act-all', '2 changes running'))
        self.assertIn('2 of 2', said(under(tree, 'h2')[0]))
        self.assertEqual(self.sent(calls, 'run') + self.sent(calls, 'confirm'), [])

    def test_r8_what_is_open_is_said_and_what_cannot_be_known_too(self):
        there = [{'what': 'session', 'who': 'codex', 'since': NOON - 60, 'why': None}, {'what': 'log', 'who': None, 'since': None, 'why': 'insight'},
                 {'what': 'unknown', 'who': None, 'since': None, 'why': '/x/order.json cannot be used. Delete it if no order runs'}]
        for language, words in (('en', ('codex', 'the module insight is missing', 'Delete it if no order runs')), ('es', ('codex', 'le falta el módulo insight', 'Delete it if no order runs'))):
            tree = self.sheet("await open('/p/shop'); say(drawn());", {'/update?project=' + SHOP: [now(SHOP, open=there)]}, language=language)
            for one in words:
                self.assertIn(one, said(tree))

    def test_r2_r4_a_project_without_a_plan_says_why_and_the_command_where_one_solves_it(self):
        for why, more, words in (('record', {'command': 'bash /smff/bootstrap.sh update-adopt /p/shop'}, 'bash /smff/bootstrap.sh update-adopt /p/shop'), ('checkout', {}, './.agents/bootstrap.sh panel'),
                                 ('release', {'said': 'the export failed'}, 'the export failed'), ('origin', {}, 'SMFF itself')):
            for language in ('en', 'es'):
                tree = self.sheet("await open('/p/shop'); say(drawn());", {'/plan?project=' + SHOP: [look(SHOP, why=why, plan=None, **more)]}, language=language)
                if language == 'en' or why != 'origin':
                    self.assertIn(words, said(tree))
                self.assertNotIn('act-update', [one[1]['data-do'] for one in under(tree, 'button')])

    def test_r4_a_plan_that_is_too_large_gives_the_commands(self):
        tree = self.sheet("await open('/p/shop'); await push('act-plan'); await push('act-send'); say(drawn());", {
            '/plan?project=' + SHOP: [look(SHOP, plan=None, edited=None, clis=['codex'])], 'plan ' + SHOP: [ready('p')],
            '/action?id=p': [ended('p', SHOP, 'plan', 'fail', why='large', command='bash /s/bootstrap.sh update-plan /p/shop --release=/r --render --json')]})
        self.assertIn('bash /s/bootstrap.sh update-plan /p/shop --release=/r --render', [said(one) for one in under(tree, 'code')])
        self.assertIn('update-apply', said(tree))

    def test_r20_a_project_that_is_smff_or_is_not_compared_has_no_button_and_the_others_say_their_name(self):
        rows, inside = self.sheet("say([false, true].map((yes) => data.projects.map((one) => act.offer(one, yes)).map((one) => one && flat(one))));", {},
                          projects=[project(SHOP), project(CLINIC, 'current'), project(BANK, 'origin'), dict(project('/p/new'), framework=None)])
        self.assertEqual([one is not None for one in rows], [True, False, False, False], 'in the row, only what there is to update')
        self.assertEqual([one and (said(one), one[1]['aria-label']) for one in inside], [('Update…', 'Update… shop'), ('Review', 'Review clinic'), None, None])


class ToldTests(SheetTest):
    def test_r7_a_refusal_says_its_reason_and_what_to_do(self):
        tree = self.sheet("await open('/p/shop'); await push('act-update'); say(drawn());", {'update ' + SHOP: [{'why': 'moved'}]})
        self.assertIn('The main line of SMFF has moved. Look again', said(tree))
        self.assertEqual([one[1]['data-do'] for one in under(under(tree, 'footer')[0], 'button')], ['act-look'])

    def test_r5_the_plan_says_which_generated_files_somebody_edited(self):
        edited = [{'path': '.codex/hooks.json', 'shown': '.codex/hooks.json'}]
        for step in ('', "await push('act-update');"):
            tree = self.sheet("await open('/p/shop'); {} say(drawn());".format(step), {'/plan?project=' + SHOP: [look(SHOP, clis=['codex'], edited=edited)]})
            self.assertIn('.codex/hooks.json', said(under(tree, name='asked')[0]))

    def test_r1_the_name_of_a_file_is_drawn_with_its_hidden_characters_and_sent_as_it_is(self):
        strange = {'path': 'docs/a\u202eb.md', 'shown': 'docs/a\\u202eb.md'}
        tree, calls = self.sheet("await open('/p/shop'); await push('act-file'); say([drawn(), calls]);", {
            '/plan?project=' + SHOP: [look(SHOP, files={'change': [strange]})], '/update?project=' + SHOP: [now(SHOP, None, [dict(differs('x'), **strange)])]})
        self.assertNotIn('\u202e', said(tree))
        self.assertEqual(said(tree).count(strange['shown']), 2)
        self.assertIn('/difference?project=/p/shop&file=' + strange['path'], [one[0] for one in calls])

    def test_r7_smff_s_file_is_not_offered_where_it_cannot_be_put(self):
        asked = '/difference?project=/p/shop&file=docs/my file.md'
        there = dict(ChoiceTests.DIFFERENT[asked][0]['said'], take=False)
        tree = self.sheet("await open('/p/shop'); await push('act-file', { path: 'docs/my file.md' }); say(drawn());", dict(ChoiceTests.DIFFERENT, **{asked: [{'said': there}]}))
        self.assertEqual([one[1]['data-do'] for one in under(under(tree, name='inside')[0], 'button')], ['act-keep'])

    def test_r7_a_difference_that_arrives_late_is_not_drawn_below_another_file(self):
        tree = self.sheet("""const tell = page.tell; let free = null; page.tell = async (path, body) => { if (path.includes('my+file')) await new Promise((done) => { free = done; }); return tell(path, body); };
          await open('/p/shop'); await push('act-file', { path: 'docs/my file.md' }); await push('act-file', { path: 'docs/gone.md' }); free(); await settled(); say(drawn());""", ChoiceTests.DIFFERENT)
        self.assertEqual(under(tree, name='diff'), [])
        self.assertIn('It is not text', said(under(tree, name='inside')[0]))

    def test_r8_while_something_runs_in_a_project_its_update_is_not_offered(self):
        tree = self.sheet("act.acts['act-project']({ root: '/p/shop' }); await settled(); say(drawn());", {}, actions=[ended('x', SHOP, state='running')['said']])
        self.assertNotIn('act-update', [one[1]['data-do'] for one in under(tree, 'button')])

    def test_r1_what_the_panel_no_longer_knows_keeps_its_name_and_its_project(self):
        tree = self.sheet("await push('act-all', {}, flat(act.button())); say(drawn());", {}, actions=[ended('x', SHOP, state='running')['said']])
        self.assertEqual(said(under(tree, 'h3')[0]), 'shop')
        self.assertIn('Update: ', said(tree))
        self.assertIn('nobody knows how it ended', said(tree))


if __name__ == '__main__':
    unittest.main()
