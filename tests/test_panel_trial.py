"""What the last trial of the panel found (FEAT-014, T22): notices that said too much or too little, and a press that did nothing."""
import json
import unittest

import test_panel_drawing as drawing
import test_panel_markdown as documents
from panel_page import PageTest, said, under
from panel_sheet import SHOP, SheetTest, applied, differs, done, ended, look, now, ready
from panel_support import NOON
from test_panel_first import DOCUMENT, FirstTest, checked, project, ran
from test_panel_page import rules

ARRIVES = 'note: modules that arrive: panel. The project has no "modules" in .agents/agentic.json, so an update brings them all. To leave them out, plan and apply with --modules=team'
GONE = "note: the module 'factory' is not complete without a.md, b.md, deleted here. In the SMFF checkout, run after this: ./.agents/bootstrap.sh update-accept /p/shop a.md b.md"


class SayTests(SheetTest):
    def test_r4_what_only_arrives_is_said_before_and_after_and_leaves_nothing_to_do(self):
        plan, after = self.sheet("await open('/p/shop'); const plan = drawn(); await push('act-update'); await push('act-send'); say([plan, drawn()]);",
                                 {'/plan?project=' + SHOP: [look(SHOP, notes=[ARRIVES])], '/action?id=code' + SHOP: [ended('x', SHOP, result=applied(notes=[ARRIVES]))]})
        for tree in (plan, after):
            self.assertIn('Modules that arrive: panel. This project has no list of modules', said(tree))
        self.assertIn('accepts its version', said(after))
        self.assertNotIn('something is left', said(after))

    def there(self, different=(), notes=(GONE,), later=None):
        actions = [ended('1', SHOP, since=NOON, result=applied(notes=list(notes)))['said']] + ([later] if later else [])
        return self.sheet("await push('act-project', { root: '/p/shop' }, flat(act.offer(data.projects[0], true))); say(drawn());", dict(
            {'/plan?project=' + SHOP: [look(SHOP, files={'change': []})], '/update?project=' + SHOP: [now(SHOP, done(), [differs(one) for one in different])]},
            **{'/action?id=' + one['id']: [{'said': one}] for one in actions}), actions=[dict(one, result=None) for one in actions[::-1]])

    def test_r7_up_to_date_does_not_repeat_the_deleted_files_that_are_listed_below(self):
        self.assertNotIn('Left to do', said(self.there(['a.md', 'b.md'])))
        self.assertIn('Missing: a.md, b.md', said(self.there(['a.md'])), 'one of them is not')
        self.assertNotIn('Left to do', said(self.there(notes=[ARRIVES])))

    def test_r7_deciding_about_one_file_of_a_note_leaves_the_others(self):
        for action in ('take', 'keep'):
            later = ended('2', SHOP, action, since=NOON + 1, command='bash x update /p/shop a.md', result={'files': 1, 'backup': 'b', 'notes': []})['said']
            tree = self.there(later=later)
            self.assertIn('Missing: b.md', said(tree))
            self.assertNotIn('Missing: a.md, b.md', said(tree))
            self.assertIn('./.agents/bootstrap.sh update-accept /p/shop b.md', [said(one) for one in under(tree, 'code')])

    def test_r5_what_git_ignores_is_said_to_be_in_the_list_of_the_last_change(self):
        for action, there in (('update', True), ('take', True), ('undo', False)):
            result = applied() if action == 'update' else {'files': 1, 'backup': 'b'}
            tree = self.sheet("await push('act-all', {}, flat(act.button())); say(drawn());", {'/action?id=x': [ended('x', SHOP, action, result=result)]}, actions=[ended('x', SHOP, action, 'running')['said']])
            self.assertEqual('What Git ignores is not in git diff' in said(tree), there, action)
            self.assertIn('look at it with git diff', said(tree))

    def test_r4_completing_a_plan_says_that_it_ended(self):
        for state, there in (('pass', True), ('fail', False)):
            tree = self.sheet("await open('/p/shop'); await push('act-plan'); await push('act-send'); say(drawn());", {
                '/plan?project=' + SHOP: [look(SHOP, plan=None, clis=['codex']), look(SHOP)], 'plan ' + SHOP: [ready('p')], '/action?id=p': [ended('p', SHOP, 'plan', state)]})
            self.assertEqual('The plan is complete' in said(tree), there, state)


class FirstViewTests(FirstTest):
    def test_r6_a_result_of_an_earlier_commit_is_not_that_of_the_last_one(self):
        rows = self.draw(*(dict(project('/' + name, verifications=checked(ran(result))), checks=checks) for name, result, checks in (
            ('now', 'pass', True), ('old', 'pass', False), ('bad', 'fail', False), ('unknown', 'pass', None))))[0]
        told = {name: (said(self.fact(row, 'verified')), under(self.fact(row, 'verified'), 'svg')[0][1]['class'].split()[1:]) for name, row in rows.items()}
        self.assertEqual(told, {'now': ('Verificationpassed5 min. ago', ['good']), 'old': ('Verificationpassed, for an earlier commit5 min. ago', []),
                                'bad': ('Verificationfailed, for an earlier commit5 min. ago', ['bad']), 'unknown': ('Verificationpassed5 min. ago', ['good'])})

    def test_r20_the_buttons_of_several_do_not_touch(self):
        self.assertEqual(dict(rules())['.several'].get('gap'), '8px')

    def test_r20_the_paragraph_of_the_side_sheet_does_not_touch_the_list(self):
        self.assertEqual(dict(rules())['.aside p + .facts'].get('margin-top'), '14px')


class LeftOutTests(PageTest):
    OWN = documents.OWN

    def test_r10_what_is_after_a_fence_is_drawn_as_text_and_so_it_is_not_listed(self):
        for info in ('js', 'APPROVED.by.owner', 'js and delete all', '<b>x</b>'):
            tree, left = self.run_page("console.log(JSON.stringify([['div', {}, await draw(input)], markdown(input).left]));", '```{}\nx\n```\n'.format(info))
            self.assertEqual([said(one) for one in under(tree, name='lang')], [info])
            self.assertEqual((under(under(tree, name='md')[0], 'b'), left), ([], []))
        self.assertEqual(under(self.run_page("console.log(JSON.stringify(await draw(input)));", '```\nx\n```\n'), name='lang'), [])

    def test_r23_who_left_a_report_from_a_terminal_is_said_as_that(self):
        for by, words in (('unknown', 'from a terminal'), ('codex', 'codex')):
            tree = self.run_page("data.projects[0].reports[0].by = input; await draw('x'); console.log(JSON.stringify(['div', {}, ...reading(data, 60).map(flat)]));", by)
            self.assertIn(words, said(tree))
            self.assertNotIn('unknown', said(tree))


class DragTests(drawing.DrawingTest):
    def test_r9_dragging_a_module_that_a_setting_needs_says_why_as_pressing_it_does(self):
        needs = {'shop': {'factory': {'by': ['merge.enabled'], 'more': 0}}}
        over, after, calls = self.run_page("await down('factory'); move('take'); const over = await now(); feel('pointerup'); await settled(); say([over, await now(), calls]);", drawing.given(shop=drawing.ALL, needs=needs))
        [ghost] = under(over, name='ghost')
        self.assertIn('shop needs it: merge.enabled', said(ghost))
        self.assertNotIn('over', under(over, name='shelf')[0][1]['class'].split())
        [aside] = under(after, name='aside')
        self.assertIn('shop needs it: merge.enabled', said(aside))
        self.assertEqual(calls, [])


class FocusTests(PageTest):
    OWN = DOCUMENT

    def test_r20_what_had_the_focus_and_goes_leaves_it_to_the_title_and_never_takes_it_from_another(self):
        for moves, there in ((True, ['title']), (False, [])):
            self.assertEqual(self.focus(moves), there)

    def focus(self, moves):
        return self.run_page('''Object.defineProperty(globalThis, 'navigator', { value: { languages: ['en'] }, configurable: true });
          const told = []; let held = null; document.body = { closest: () => null };
          Object.defineProperty(document, 'activeElement', { get: () => held, set() {} });
          const view = document.getElementById('view'); view.querySelector = (what) => (what === '.title' ? { focus: () => told.push('title') } : null);
          Object.defineProperty(view, 'firstChild', { get() { if (input.moves) held = document.body; return this.c[0] ?? null; } });
          await import('./app.js'); await settled(); told.length = 0; held = { closest: () => null }; await next(); console.log(JSON.stringify(told));''',
                             {'moves': moves, 'now': NOON, 'answers': [{'body': {'projects': [json.loads(json.dumps(project('/shop')))], 'actions': []}}]})


if __name__ == '__main__':
    unittest.main()
