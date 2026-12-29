"""What the page leaves (.agents/panel/act.js): a project that is newer is not updated from it, what a command says that is still to be done is
shown while it is, and whoever leaves a confirmation has left it."""
import json
import unittest

from panel_page import said, under
from panel_sheet import BANK, CLINIC, SHOP, SheetTest, applied, differs, done, ended, look, now, project, ready
from panel_support import NOON
from test_panel_page import FILES
from test_panel_sure import SURE

RENDER = ('note: the generated files of claude-code, codex are not rendered again, and check.sh would fail if a render writes them in another way. '
          "Run after this: cd '/p/my shop' && ./.agents/bootstrap.sh claude-code && ./.agents/bootstrap.sh codex")
COMMAND = RENDER.split('Run after this: ')[1]
# (a note, what is said of it in Spanish, its command)
NOTES = (
    (RENDER, ('claude-code, codex', 'check.sh'), COMMAND),
    ('note: codex has nothing generated here, as after `clean`, so this does not render it. If you want it, run after this: cd /p/a && ./.agents/bootstrap.sh codex',
     ('codex no tiene nada generado',), 'cd /p/a && ./.agents/bootstrap.sh codex'),
    ('note: docs/a.md is not here, and no update will bring it: copy it from the SMFF checkout if it is needed', ('Falta docs/a.md',), None),
    ("note: the module 'factory' is not complete: a.py, b.py is not here", ('Falta a.py, b.py',), None),
    ("note: the module 'factory' is not complete without a.py, deleted here. In the SMFF checkout, run after this: ./.agents/bootstrap.sh update-accept /p/a a.py",
     ('Falta a.py', 'repositorio de SMFF'), './.agents/bootstrap.sh update-accept /p/a a.py'),
    ("note: the module 'factory' is not complete without a.py, which update-keep made the project's: copy it from the SMFF checkout", ('Falta a.py', 'repositorio de SMFF'), None),
    ("note: the module 'factory' is not complete without a.py, b.py, deleted here. In the SMFF checkout, run after this: ./.agents/bootstrap.sh update-accept /p/a a.py b.py",
     ('Falta a.py, b.py',), './.agents/bootstrap.sh update-accept /p/a a.py b.py'),
    ('note: modules that arrive: panel, orders. The project has no "modules" in .agents/agentic.json, so an update brings them all. To leave them out, plan and apply with --modules=team',
     ('Módulos que llegan: panel, orders', 'Arquitectura'), None),
    ("note: x.enabled is on in .agents/agentic.json and needs the module 'insight', which this plan removes: check.sh would fail", ('x.enabled', 'insight'), None),
    ("note: the check 'text' uses the module 'factory', which leaves: it would fail. Change it in .agents/agentic.json", ("the check 'text'", 'factory'), None),
    ("note: a.py stays, though its module 'factory' leaves: update-keep made it the project's", ('a.py', 'factory'), None),
    ("note: the module 'factory' comes without its command /fix: only --modules writes in .agents/agentic.json. Plan and apply with --modules=team,factory",
     ('factory', '/fix', 'Arquitectura'), None))


DOTS = 'M6 12v.1M12 12v.1M18 12v.1'  # its icon, in draw.js


def does(tree):
    return [one[1]['data-do'] for one in under(tree, 'button')]


def codes(tree):
    return [said(one) for one in under(tree, 'code')]


class NewerTests(SheetTest):
    AHEAD = {'/plan?project=' + SHOP: [look(SHOP, why='ahead', plan=None, files={'change': []})],
             '/update?project=' + SHOP: [now(SHOP, done(), [differs('docs/a.md')])]}

    def test_r4_a_newer_project_says_why_and_the_way_out_and_offers_only_what_repairs_it(self):
        for language, words in (('es', ('más antiguo', 'rama principal', 'nunca tuvo', 'update-plan')), ('en', ('older', 'main line', 'never had', 'update-plan'))):
            tree = self.sheet("await open('/p/shop'); say(drawn());", dict(self.AHEAD), language=language)
            for one in words:
                self.assertIn(one, said(tree))
            self.assertEqual({'act-plan', 'act-update'} & set(does(tree)), set())
            self.assertLessEqual({'act-undo', 'act-file'}, set(does(tree)))

    def test_r7_in_a_newer_project_a_different_file_can_be_taken_and_kept(self):
        there = dict(self.AHEAD, **{'/difference?project=/p/shop&file=docs/a.md': [{'said': dict(differs('docs/a.md'), kind='text', cut=False, ours=True, smff=True, current='d', text='-a\n+b')}]})
        tree = self.sheet("await open('/p/shop'); await push('act-file'); say(drawn());", there)
        self.assertLessEqual({'act-take', 'act-keep'}, set(does(tree)))

    def test_r4_a_newer_project_is_not_among_the_ones_to_choose_and_does_not_stop_them(self):
        three = [project(SHOP), project(CLINIC), project(BANK, 'ahead')]
        pick = self.sheet("await push('act-pick', {}, flat(act.several(data.projects))); await push('act-behind'); say(drawn());", {}, SHOP, CLINIC, projects=three)
        self.assertEqual([one[1]['data-root'] for one in under(pick, name='chip')], [SHOP, CLINIC])
        # It became newer after the list was drawn.
        tree = self.sheet("await chosen(); const tree = drawn(); await push('act-update'); say([tree, drawn()]);", {'/plan?project=' + CLINIC: self.AHEAD['/plan?project=' + SHOP]}, SHOP, CLINIC)
        self.assertEqual([said(one) for one in under(tree[1], 'h3')], ['shop'])

    def test_r4_a_refusal_in_the_last_moment_says_it_too(self):
        tree = self.sheet("await open('/p/shop'); await push('act-update'); await push('act-send'); say(drawn());", {'/action?id=code' + SHOP: [ended('x', SHOP, state='refused', why='ahead', command=None)]})
        self.assertIn('older', said(tree))
        self.assertIn('nothing was done', said(tree))

    def test_r6_undoing_that_fails_in_a_newer_project_still_says_how_it_is(self):
        tree = self.sheet("await open('/p/shop'); await push('act-undo'); await push('act-send'); say(drawn());", dict(self.AHEAD, **{
            'undo ' + SHOP: [ready('u')], '/action?id=u': [ended('u', SHOP, 'undo', 'fail', command='bash x --id=1.1-aaa --through=1.1-aaa')]}))
        self.assertIn('as it was before', said(tree))

    def test_r4_without_the_whole_history_the_doubt_is_said_before_the_yes(self):
        plans = self.sheet("await open('/p/shop'); const plan = drawn(); await push('act-update'); say([plan, drawn()]);", {'/plan?project=' + SHOP: [look(SHOP, unsure=True)]})
        for tree in plans:
            self.assertIn('in the folder of SMFF', said(tree))
        self.assertNotIn('history', said(self.sheet("await open('/p/shop'); say(drawn());", {'/plan?project=' + SHOP: [look(SHOP, unsure=False)]})))


class NoteTests(SheetTest):
    def ends(self, action, notes, language='en'):
        result = applied(notes=notes) if action == 'update' else {'files': 1, 'backup': 'b', 'notes': notes}
        return self.sheet("await push('act-all', {}, flat(act.button())); say(drawn());", {'/action?id=x': [ended('x', SHOP, action, result=result)]}, actions=[ended('x', SHOP, action, 'running')['said']], language=language)

    def test_r5_r6_r7_every_action_shows_its_notes_with_the_command_and_does_not_say_that_all_is_well(self):
        for action in ('update', 'take', 'keep', 'undo'):
            tree = self.ends(action, [RENDER, 'note: something new. Run after this: cd /x && make'])
            self.assertEqual([one for one in codes(tree) if one in (COMMAND, 'cd /x && make')], [COMMAND, 'cd /x && make'], action)
            self.assertIn('something new', said(tree), 'one that the page does not know')
            self.assertIn('something is left', said(under(tree, name='strong')[0]))
            self.assertEqual([one for one in ('accepts its version', 'Update: done.') if one in said(tree)], [], action)
            self.assertEqual(under(under(tree, name='strong')[0], name='good'), [], action)
            self.assertNotIn('something is left', said(self.ends(action, [])), action)

    def test_r20_each_known_note_is_in_the_language_of_the_person(self):
        for note, words, command in NOTES:
            tree = said(self.ends('keep', [note], 'es'))
            for one in words:
                self.assertIn(one, tree)
            self.assertNotRegex(tree, 'is not|would fail|update-keep made|comes without|Run after|run after', note)
            self.assertEqual([one for one in codes(self.ends('keep', [note], 'es')) if 'bootstrap' in one and 'smff/' not in one], [command] if command else [], note)

    def test_r5_of_several_one_with_a_note_ended_well_and_its_own_line_says_what_is_left(self):
        tree = self.sheet("await chosen(); await push('act-update'); await push('act-send'); say(drawn());", {'/action?id=code' + SHOP: [ended('x', SHOP, result=applied(notes=[RENDER]))]}, SHOP, CLINIC)
        self.assertIn('2 of 2 well', said(under(tree, 'h2')[0]))
        self.assertEqual(['something is left' in said(one) for one in under(tree, name='strong')], [True, False])

    MISSING = ("note: the module 'factory' is not complete without docs/a.md, deleted here. In the SMFF checkout, run after this: "
               './.agents/bootstrap.sh update-accept /p/shop docs/a.md')

    def test_r7_a_command_of_smff_says_that_it_runs_in_the_folder_of_smff(self):
        for language, words in (('es', 'carpeta de SMFF'), ('en', 'folder of SMFF')):
            self.assertIn(words, said(self.ends('update', [self.MISSING], language)))
            self.assertNotIn(words, said(self.ends('update', [RENDER], language)), 'this one says its folder')

    def test_r7_what_is_decided_about_a_file_ends_the_older_note_about_it(self):
        gone = 'note: docs/a.md is not here, and no update will bring it: copy it from the SMFF checkout if it is needed'
        for action, path, notes, left in (('keep', 'docs/a.md', [gone], 0), ('take', 'docs/a.md', [], 0), ('keep', 'docs/b.md', [], 1), ('keep', 'my docs/a.md', [], 1)):
            actions = [ended('1', SHOP, since=NOON, result=applied(notes=[self.MISSING, RENDER]))['said'],
                       ended('2', SHOP, action, since=NOON + 1, command="bash x update-{} /p/shop {}".format(action, "'%s'" % path if ' ' in path else path), result={'files': 1, 'notes': notes})['said']]
            tree = self.sheet("await push('act-project', { root: '/p/shop' }, flat(act.offer(data.projects[0], true))); say(drawn());", dict(self.TAKEN, **{'/update?project=' + SHOP: [now(SHOP, done())]}, **{'/action?id=' + one['id']: [{'said': one}] for one in actions}),
                              actions=[dict(one, result=None) for one in actions[::-1]])
            self.assertEqual((codes(tree).count(self.MISSING.split('run after this: ')[1]), codes(tree).count(COMMAND)), (left, 1), (action, path))
            self.assertEqual(said(tree).count('Missing: docs/a.md'), max(left, len(notes)))

    def test_r5_the_notes_of_a_plan_are_said_before_the_yes(self):
        for step in ('', "await push('act-update');"):
            tree = self.sheet("await open('/p/shop'); {} say(drawn());".format(step), {'/plan?project=' + SHOP: [look(SHOP, notes=[NOTES[1][0]])]}, language='es')
            self.assertIn('codex no tiene nada generado', said(tree))
            self.assertIn(NOTES[1][2], codes(tree))

    TAKEN = {'/plan?project=' + SHOP: [look(SHOP, files={'change': []})], '/update?project=' + SHOP: [now(SHOP, done(), [differs('docs/a.md')])]}

    def test_r7_the_project_says_what_is_left_while_it_is_and_not_that_it_is_well(self):
        """Also when the page is opened again, and until the update is undone or another one renders."""
        def shows(*all_):
            actions = [ended(str(at), SHOP, action, since=NOON + at, result=dict(applied(), files=1, **{'notes': notes} if notes else {}))['said'] for at, (action, notes) in enumerate(all_)]
            return self.sheet("await push('act-project', { root: '/p/shop' }, flat(act.offer(data.projects[0], true))); say(drawn());", dict(self.TAKEN, **{'/action?id=' + one['id']: [{'said': one}] for one in actions}),
                              actions=[dict(one, result=None) for one in actions[::-1]])
        for all_, left in (((('update', None), ('take', [RENDER])), True), ((('take', [RENDER]), ('keep', None)), True), ((('take', [RENDER]), ('take', [RENDER])), True),
                           ((('update', None), ('take', [RENDER]), ('undo', None)), False), ((('take', [RENDER]), ('update', None)), False),
                           ((('take', [RENDER]), ('update', None), ('undo', None)), True), ((('take', None),), False)):
            tree = shows(*all_)
            self.assertEqual(codes(tree).count(COMMAND), int(left), all_)
            [well] = [one for one in under(tree, 'p') if 'nothing to update' in said(one)]
            self.assertEqual(json.dumps(well).count(DOTS) > 0, left, 'the mark of what is well')

    def test_r7_just_after_taking_it_the_note_is_there_once(self):
        there = dict(self.TAKEN, **{'/difference?project=/p/shop&file=docs/a.md': [{'said': dict(differs('docs/a.md'), kind='text', cut=False, ours=True, smff=True, current='d', text='-a\n+b')}],
                                    'take ' + SHOP: [ready('t')], '/action?id=t': [ended('t', SHOP, 'take', result={'backup': 'b', 'notes': [RENDER]})]})
        tree = self.sheet("await open('/p/shop'); await push('act-file'); await push('act-take'); await push('act-send'); say(drawn());", there)
        self.assertEqual(codes(tree).count(COMMAND), 1)
        self.assertEqual(json.dumps(tree).count('nothing to update'), 1)


# An answer to `/act` that the test lets go: `free[0]()` is the first that waits.
SLOW = '''const tell = page.tell; const free = []; let slow = false;
page.tell = async (path, body) => { const said = await tell(path, body); if (slow && path === '/act') await new Promise((done) => { free.push(done); }); return said; };
const heading = () => JSON.stringify(under(drawn()));
const under = (tree) => (Array.isArray(tree) ? [...(tree[0] === 'h2' ? [tree.slice(2)] : []), ...tree.slice(2).flatMap(under)] : []);
'''


class LeaveTests(SheetTest):
    WAYS = {'back': "await push('act-look');", 'close': 'closed(); await settled();', 'another': "closed(); await open('/p/clinic');"}
    SHUT = SLOW + "const closed = () => { for (const work of tray.heard.close) work({}); }; "

    def left(self, script, way, replies=None, end=''):
        return self.sheet(SURE + self.SHUT + script.replace('LEAVE', self.WAYS[way]) + end, replies or {}, SHOP, CLINIC)

    def test_r1_no_code_is_sent_once_the_person_has_left_the_confirmation(self):
        for way in self.WAYS:
            before, after, runs = self.left("await pass(3000); slow = true; await press(); LEAVE const before = heading(); slow = false; free[0](); await settled(); say([before, heading(), ran()]);", way)
            self.assertEqual((after, runs), (before, 0), way)

    def test_r1_a_confirmation_that_arrives_late_is_not_drawn_over_what_came_after(self):
        for way in self.WAYS:
            script = self.SHUT + "await open('/p/shop'); slow = true; await push('act-update'); LEAVE const before = heading(); free[0](); await settled(); say([before, heading()]);"
            before, after = self.sheet(script.replace('LEAVE', self.WAYS[way]), {}, SHOP, CLINIC)
            self.assertEqual(after, before, way)

    def test_r1_what_was_already_sent_is_said_to_run_and_does_not_move_the_sheet(self):
        for way in self.WAYS:
            script = ("await pass(3000); const real = page.tell; page.tell = async (path, body) => { if (body?.codes) slow = true; return real(path, body); }; await press(); LEAVE "
                      "const before = [heading(), said(act.button())]; slow = false; free[0](); await settled(); say([before, [heading(), said(act.button())], ran(), said(drawn())]);")
            script = 'const said = (one) => JSON.stringify(one instanceof Element ? flat(one) : one); ' + script
            before, after, runs, tree = self.left(script, way)
            self.assertEqual((before[0], runs), (after[0], 1), way)
            for bar in (before[1], after[1]):
                self.assertIn('1 change running', bar)
            if way == 'back':
                self.assertIn('waits for its turn', tree)
                self.assertNotIn('act-update', tree)

    def test_r1_what_was_refused_after_the_person_left_does_not_run_nor_seem_to(self):
        for replies in ({'run': [{'why': 'closing'}]}, {'run': [{'why': 'silent'}], '/action?id=code' + SHOP: [{'why': 'gone'}]}):
            script = "await pass(3000); const real = page.tell; page.tell = async (path, body) => { if (body?.codes) slow = true; return real(path, body); }; await press(); LEAVE slow = false; free[0](); await settled(); say(act.button());"
            self.assertFalse(self.left(script, 'back', replies))

    def test_r1_a_project_whose_work_ends_while_it_is_seen_is_looked_at_again(self):
        """What was read in the middle of an update says that it is halfway."""
        middle = now(SHOP, done(state='started'), open=[{'what': 'unfinished', 'who': 'x', 'since': None, 'why': None}])
        first, then = self.sheet("act.acts['act-project']({ root: '/p/shop' }); await settled(); const first = drawn(); data.actions = [{ ...data.actions[0], state: 'pass' }]; drawn(); await settled(); say([first, drawn()]);",
                                 {'/update?project=' + SHOP: [middle, now(SHOP, done())]}, actions=[ended('x', SHOP, state='running')['said']])
        self.assertIn('running', said(first))
        self.assertNotIn('halfway', said(then))
        self.assertNotIn('did not end', said(then))


class KeyTests(SheetTest):
    def test_r1_a_press_whose_end_never_comes_does_not_hold_the_yes_for_ever(self):
        """macOS does not tell the end of a key that was pressed with Cmd, or that is let go with it down; nor that of a press that opens a menu."""
        for lost in ("feel('keydown', { key: 'Meta', metaKey: true }); feel('keydown', { key: 'Enter', metaKey: true });",
                     "feel('keydown', { key: 'Enter' }); feel('keydown', { key: 'Meta', metaKey: true }); feel('keyup', { key: 'Meta' });",
                     "feel('pointerdown'); feel('contextmenu');"):
            for before in ('', 'await pass(3000); '):
                early, late, runs = self.sheet(SURE + before + "feel('resize'); {} await pass(900); const early = waiting(); await pass(1100); const late = waiting(); await press(); say([early, late, ran()]);".format(lost), {})
                self.assertEqual((early, late, runs), (True, False, 1), lost)

    def test_r1_a_key_that_is_kept_down_with_cmd_does_not_confirm(self):
        script = SURE + "for (let turn = 0; turn < 30; turn += 1) { feel('keydown', { key: 'Enter', metaKey: true }); await pass(100); act.acts['act-send'](); await settled(); } say([ran(), waiting()]);"
        self.assertEqual(self.sheet(script, {}), [0, True])


class LongTests(SheetTest):
    def test_r1_what_is_below_the_edge_of_a_long_confirmation_fades_so_that_it_is_seen_to_go_on(self):
        [fade] = [rule for rule in FILES['now.css'].splitlines() if '.act::after' in rule]
        for one in ('position: sticky', 'bottom: 0', 'linear-gradient(transparent', 'pointer-events: none'):
            self.assertIn(one, fade)
        self.assertRegex(FILES['act.css'], r'\.act::after \{ bottom: -20px')


if __name__ == '__main__':
    unittest.main()
