"""What the page says to a person who presses in a hurry, whose panel stops, or whose names deceive (.agents/panel/act.js): a yes counts only
once its confirmation has been seen, and nothing is said of a project that was not looked at."""
import unittest

from panel_page import said, under
from panel_sheet import BANK, CLINIC, SHOP, SheetTest, applied, differs, done, ended, look, names, now, project, ready
from test_panel_choice import ChoiceTests
from test_panel_page import FILES, rules, words

# Time goes only with `pass`, and `press` is a whole one: what the browser says of it, and then the button.
CLOCK = '''let clock = 5000; let waits = []; const frames = [];
Object.defineProperty(globalThis, 'performance', { value: { now: () => clock }, configurable: true });
globalThis.setTimeout = (work, wait) => { const one = { work, at: clock + wait }; waits.push(one); return one; };
globalThis.clearTimeout = (one) => { waits = waits.filter((other) => other !== one); };
const pass = async (time) => { await settled(); clock += time; const due = waits.filter((one) => one.at <= clock); waits = waits.filter((one) => one.at > clock); due.forEach((one) => one.work()); await settled(); };
const press = async (more = {}) => { feel('pointerdown'); feel('pointerup'); feel('click', { detail: 1, ...more }); act.acts['act-send'](); await settled(); };
const ran = () => calls.filter(([name]) => name === 'run').length;
const waiting = () => buttons(drawn()).find(([, one]) => one['data-do'] === 'act-send')?.[1]['aria-disabled'] === 'true';
'''
SURE = CLOCK + "await open('/p/shop'); await push('act-update'); "
HALF = dict(plan=None, edited=None, clis=['codex'])


class PressTests(SheetTest):
    def test_r1_no_action_takes_the_end_of_a_double_press_as_a_yes(self):
        there = dict(ChoiceTests.DIFFERENT, **{'undo ' + SHOP: [ready('u')], 'plan ' + SHOP: [ready('p')]})
        shows = "await push('act-file', { path: 'docs/my file.md' }); "
        for action, before, more in (('update', '', {'/plan?project=' + SHOP: [look(SHOP)]}), ('plan', '', {'/plan?project=' + SHOP: [look(SHOP, **HALF)]}),
                                     ('undo', '', {}), ('take', shows, {}), ('keep', shows, {})):
            for gap in (0, 200, 600, 900):
                early, late = self.sheet(CLOCK + "await open('/p/shop'); " + before + "await push('act-{}'); await pass({}); await press(); const early = [ran(), waiting()]; "
                                         "await pass(5000); await press(); say([early, ran()]);".format(action, gap), dict(there, **more))
                self.assertEqual((early, late), ([0, True], 1), (action, gap))

    def test_r1_whoever_goes_on_pressing_never_confirms(self):
        for more in ('', '{ detail: 7 }'):
            self.assertEqual(self.sheet(SURE + 'for (let turn = 0; turn < 20; turn += 1) { await pass(700); await press(' + more + '); } say(ran());', {}), 0)

    def test_r1_the_last_press_of_a_slow_double_one_does_not_count(self):
        self.assertEqual(self.sheet(SURE + 'await pass(3000); await press({ detail: 2 }); const first = ran(); await pass(3000); await press(); say([first, ran()]);', {}), [0, 1])

    def test_r1_a_press_that_began_before_never_counts_with_a_finger_a_pen_or_a_key(self):
        for down, up in (("'pointerdown'", "'pointerup'"), ("'pointerdown'", "'pointercancel'"), ("'keydown', { key: ' ' }", "'keyup', { key: ' ' }"), ("'keydown', { key: 'Enter' }", "'blur'")):
            held, freed, then = self.sheet(SURE + "feel({}); await pass(9000); const held = waiting(); feel({}); act.acts['act-send'](); await settled(); const freed = ran(); "
                                           "await pass(3000); await press(); say([held, freed, ran()]);".format(down, up), {})
            self.assertEqual((held, freed, then), (True, 0, 1), down)

    def test_r1_a_press_that_a_slow_machine_delivers_late_counts_from_when_it_was_made(self):
        for kind in ("'pointerdown', { ", "'keydown', { key: 'Enter', ", "'click', { detail: 0, "):
            first = self.sheet(SURE + "await pass(3000); feel({}timeStamp: 5500 }}); act.acts['act-send'](); await settled(); say([ran(), waiting()]);".format(kind), {})
            self.assertEqual(first, [0, True], kind)

    def test_r1_the_wait_begins_when_the_confirmation_is_drawn_and_again_when_it_moves(self):
        frames = "const held = []; globalThis.requestAnimationFrame = (work) => held.push(work); "
        before, after = self.sheet(CLOCK + frames + "await open('/p/shop'); await push('act-update'); await pass(9000); const before = waiting(); while (held.length) held.shift()(); await pass(3000); say([before, waiting()]);", {})
        self.assertEqual((before, after), (True, False), 'a page that is not drawn is not read')
        self.assertEqual(self.sheet(SURE + "await pass(3000); const before = waiting(); feel('resize'); await press(); say([before, ran()]);", {}), [False, 0])
        busy = [{'what': 'session', 'who': 'codex', 'since': 1, 'why': None}]
        self.assertEqual(self.sheet(SURE + "await pass(3000); await press(); const news = waiting(); await press(); say([news, ran()]);",
                                    {'update ' + SHOP: [ready('one'), ready('two', open=busy)]}), [True, 0], 'what is shown again is read again')

    def test_r1_what_arrives_of_a_project_that_is_refused_moves_the_confirmation_too(self):
        slow = "const tell = page.tell; let free = null; const wait = async () => { await push('act-update'); await pass(3000); }; "
        first, then = self.sheet(CLOCK + slow + '''await chosen(); page.tell = async (path, body) => { if (path.startsWith('/plan')) await new Promise((done) => { free = done; }); return tell(path, body); };
          await wait(); const first = waiting(); free(); await settled(); say([first, waiting()]);''', {'update ' + CLINIC: [{'why': 'verification'}]}, SHOP, CLINIC)
        self.assertEqual((first, then), (False, True))

    def test_r20_the_button_waits_in_reach_of_the_keyboard_and_its_other_keys_do_not_delay_it(self):
        button, waits = self.sheet(SURE + "const button = buttons(drawn()).find(([, one]) => one['data-do'] === 'act-send'); await pass(900); feel('keydown', { key: 'Tab' }); feel('keyup', { key: 'Tab' }); await pass(900); "
                                   "feel('keydown', { key: 'Enter' }); feel('click', { detail: 0 }); act.acts['act-send'](); await settled(); say([button, ran()]);", {})
        self.assertEqual((said(button), 'disabled' in button[1], button[1]['aria-disabled'], waits), ('Update', False, 'true', 1))


class CheckedTests(SheetTest):
    def test_r4_a_project_is_looked_at_when_its_own_action_ends_and_not_before(self):
        """Its last look was before the action: nothing is said from it."""
        script = CLOCK + '''const tell = page.tell; let free = null; const wait = async () => { await push('act-update'); await pass(3000); await press(); };
          await chosen(); page.tell = async (path, body) => { if (path.startsWith('/update')) await new Promise((done) => { free = done; }); return tell(path, body); };
          await wait(); const during = drawn(); free(); await settled(); say([during, drawn()]);'''
        during, after = self.sheet(script, {'/action?id=code' + SHOP: [ended('a', SHOP, state='lost')], '/action?id=code' + CLINIC: [ended('b', CLINIC, state='running')],
                                            '/update?project=' + SHOP: [now(SHOP), now(SHOP, done(at=2 * 10 ** 9))]}, SHOP, CLINIC)
        self.assertIn('Checking how the project is', said(during))
        self.assertNotIn('Checked now', said(during))
        self.assertIn('1 of 2 ended', said(under(after, 'h2')[0]), 'the other still runs')
        self.assertIn('the change was made all the same', said(after))

    def test_r4_what_the_panel_forgot_is_compared_with_when_it_began_or_was_sent(self):
        """The list of the page no longer has it, or never knew when it began: neither says that nothing changed, nor that something did."""
        runs, waits = ended('x', SHOP, state='running', since=1000, command=None), ended('x', SHOP, state='waiting', since=None, pid=None)  # without its command: of another panel
        send = "await open('/p/shop'); await push('act-update'); await push('act-send'); say(drawn());"
        for script, before, at, words_ in ((send, [runs], 1001, 'the change was made'), (send, [waits], 1000, 'as it was before'), (send, [], 1000, 'as it was before'), (send, [], 9 * 10 ** 9, 'the change was made'),
                                           ("await push('act-all', {}, flat(act.button())); say(drawn());", [], 1000, 'could not be checked'),
                                           ("await push('act-all', {}, flat(act.button())); say(drawn());", [runs], 1001, 'could not be checked')):
            tree = self.sheet(script, {'/action?id=code' + SHOP: before + [{'why': 'gone'}], '/action?id=y': before + [{'why': 'gone'}], '/update?project=' + SHOP: [now(SHOP, done(at=at))]},
                              actions=[dict((before or [waits])[0]['said'], id='y')] if 'act-all' in script else [])
            self.assertIn(words_, said(tree), (before, at))

    def test_r4_an_older_look_that_arrives_late_does_not_replace_a_newer_one(self):
        tree = self.sheet('''const tell = page.tell; const free = []; let slow = true;
          page.tell = async (path, body) => { const said = await tell(path, body); if (slow && path.startsWith('/update')) { slow = false; await new Promise((done) => { free.push(done); }); } return said; };
          act.acts['act-project']({ root: '/p/shop' }); await settled(); await push('act-look'); free[0](); await settled(); say(drawn());''',
                          {'/update?project=' + SHOP: [now(SHOP, done('old')), now(SHOP, done('new', state='started'))]})
        self.assertIn('new was left halfway', said(tree))

    def test_r6_only_undoing_leads_to_its_own_option_whatever_the_project_prints(self):
        tree = self.sheet("await open('/p/shop'); await push('act-update'); await push('act-send'); say(drawn());",
                          {'/action?id=code' + SHOP: [ended('x', SHOP, state='fail', output='use --overwrite-edits')]})
        self.assertIn('use --overwrite-edits', said(tree))
        self.assertNotIn('Somebody edited files afterwards', said(tree))
        self.assertEqual([said(one) for one in under(tree, 'code') if said(one).endswith('update --overwrite-edits')], [])


class StoppedTests(SheetTest):
    def stops(self, why, *after):
        # Three projects: one ended, one runs and one waits when the panel stops answering.
        run = ended('b', CLINIC, state='running')
        return self.sheet(CLOCK + 'await chosen(); await push(\'act-update\'); await pass(3000); await press(); await pass(700); const first = drawn(); const before = calls.length; await pass(700); const more = calls.length - before; await pass(9000); say([first, drawn(), more]);', {
            '/action?id=code' + CLINIC: [run, {'why': why}, *after], '/action?id=code' + BANK: [ended('c', BANK, state='waiting', pid=None), *(after or [{'why': why}])]}, SHOP, CLINIC, BANK)

    def test_r1_r4_a_panel_that_stops_says_what_is_known_of_each_one_and_what_to_do(self):
        for why, way in (('silent', './.agents/bootstrap.sh panel'), ('refused', 'Open the last address')):
            tree = self.stops(why)[0]
            parts = [said(one) for one in under(tree, name='part')]
            self.assertIn('done, and the project accepts', parts[0])
            self.assertIn('Update: it was running', parts[1])
            self.assertIn('nothing says that it began', parts[2])
            for one in (way, 'Review each project at the new address', 'Changes will not remember'):
                self.assertIn(one, said(tree))
            self.assertIn('Not connected to the panel: 1 of 3', said(under(tree, 'h2')[0]))
            self.assertIn('Not connected', said(under(tree, name='heard')[0]))
            for one in ('it goes on, and you find it above', 'turning', 'data-since'):
                self.assertNotIn(one, str(tree))

    def test_r4_what_had_no_process_yet_is_not_said_to_run(self):
        run = ended('a', SHOP, state='running', pid=None)
        tree = self.sheet(CLOCK + "await open('/p/shop'); await push('act-update'); await pass(3000); await press(); await pass(700); say(drawn());", {'/action?id=code' + SHOP: [run, {'why': 'silent'}]})
        self.assertIn('nothing says that it began', said(under(tree, name='part')[0]))

    def test_r1_when_it_answers_again_it_goes_on_from_there(self):
        first, last, more = self.stops('silent', ended('x', CLINIC, result=applied()))
        self.assertIn('Not connected', said(first))
        self.assertEqual(more, 0, 'and it asks less often meanwhile')
        self.assertIn('3 of 3 well', said(under(last, 'h2')[0]))
        self.assertNotIn('it goes on, and you find it above', said(last))


class NameTests(SheetTest):
    TWINS = [project(SHOP), project('/q/shop'), project('/r/Sh0p'), project(BANK), dict(project('/p/b\u202enk'), name='b nk'), dict(project('/p/\u0455hop'), name='\u0455hop')]

    def test_r1_the_confirmation_of_a_file_has_its_name_as_it_can_be_read(self):
        strange = dict(differs('docs/a\u202eb.md'), shown='docs/a<U+202E>b.md')
        there = {'/plan?project=' + SHOP: [look(SHOP, files={'change': []})], '/update?project=' + SHOP: [now(SHOP, None, [strange])], 'keep ' + SHOP: [ready('k')], 'take ' + SHOP: [ready('t')],
                 '/difference?project=/p/shop&file=' + strange['path']: [{'said': dict(ChoiceTests.DIFFERENT['/difference?project=/p/shop&file=docs/my file.md'][0]['said'], **strange)}]}
        for action in ('keep', 'take'):
            tree, calls = self.sheet("await open('/p/shop'); await push('act-file'); await push('act-{}'); say([drawn(), calls]);".format(action), there)
            self.assertIn(strange['shown'], [said(one) for one in under(tree, 'code')])
            self.assertNotIn('\u202e', said(tree))
            self.assertEqual(self.sent(calls, 'confirm')[0]['file'], strange['path'], 'and it is sent as it is')

    def test_r1_a_folder_or_a_reason_that_is_drawn_hides_nothing(self):
        tree = self.sheet("await push('act-all', {}, flat(act.button())); say(drawn());", {'/action?id=x': [ended('x', '/p/a\u202e\u200b /b ', 'keep')]}, actions=[ended('x', '/p/a\u202e\u200b /b ', state='running')['said']])
        self.assertEqual(said(under(tree, 'h3')[0]), '/p/a<U+202E><U+200B><U+0020>/b<U+0020>', 'one that is no longer in the list')
        tree = self.sheet("await open('/p/shop'); await push('act-update'); say(drawn());", {'update ' + SHOP: [{'why': 'x\u202ey'}]})
        self.assertIn('x<U+202E>y', said(tree))

    def test_r1_names_that_look_the_same_have_their_folder_in_each_step(self):
        roots = [one['root'] for one in self.TWINS]
        trees = self.sheet('''const trees = []; await push('act-pick', {}, flat(act.several(data.projects))); await push('act-behind'); trees.push(drawn()); await push('act-look'); trees.push(drawn());
          await push('act-update'); trees.push(drawn()); await push('act-send'); trees.push(drawn()); await push('act-project', { root: '/q/shop' }); trees.push(drawn());
          say([trees, data.projects.map((one) => flat(act.offer(one))[1]['aria-label'])]);''', {}, *roots, projects=self.TWINS)
        trees, labels = trees
        for tree in trees[:4]:
            self.assertEqual([said(one) for one in under(tree, name='where')], ['/p/shop', '/q/shop', '/r/Sh0p', '/p/\u0455hop'])
        self.assertEqual([said(one) for one in under(trees[4], name='where')], ['/q/shop'], 'also alone')
        self.assertEqual(labels[1], 'Update\u2026 shop /q/shop')
        self.assertEqual(labels[3], 'Update\u2026 bank')


class ChooseTests(SheetTest):
    def test_r4_nothing_is_chosen_until_the_person_does_and_the_button_has_the_number(self):
        trees = self.sheet('''const trees = []; const see = () => trees.push(drawn()); await push('act-pick', {}, flat(act.several(data.projects))); see(); await push('act-behind'); see();
          await push('act-choose', { root: '/p/shop' }); see(); await push('act-none'); see(); say(trees);''', {}, SHOP, CLINIC, projects=[project(SHOP), project(CLINIC), project(BANK, 'current')])
        self.assertEqual([[one[1]['data-root'] for one in under(tree, name='chip') if one[1].get('aria-pressed') == 'true'] for tree in trees], [[], [SHOP, CLINIC], [CLINIC], []])
        self.assertEqual([said(under(tree, 'footer')[0]) for tree in trees], ['', 'See the plans (2)', 'See the plans (1)', ''])
        self.assertIn('All those behind (2)', said(trees[0]))

    def test_r20_the_end_of_reading_the_plans_is_told(self):
        script = "await chosen(); say(drawn());"
        for slow, words_ in (('never', 'Reading'), (look(CLINIC, files={'change': []}), 'Plans read: 1 of 2 to update')):
            told = under(self.sheet(script, {'/plan?project=' + CLINIC: [slow]}, SHOP, CLINIC), name='heard')
            self.assertEqual([(one[1]['role'], said(one)) for one in told], [('status', words_)])

    def test_r4_a_project_whose_folder_is_gone_has_a_way_out(self):
        tree = self.sheet("await open('/p/shop'); say(drawn());", {'/plan?project=' + SHOP: [look(SHOP, why='folder', plan=None, command='bash /s/bootstrap.sh panel --remove /p/shop')]})
        self.assertIn('bash /s/bootstrap.sh panel --remove /p/shop', [said(one) for one in under(tree, 'code')])
        self.assertIn('panel --add', words()['es']['act.why.folder'])

    def test_r20_long_names_and_commands_keep_what_is_beside_them(self):
        found = {}
        for selector, given in rules():
            found.setdefault(selector, {}).update(given)
        self.assertEqual(found['#act .round']['flex'], 'none', 'Close keeps its size')
        self.assertEqual((found['.chip > span']['overflow-wrap'], found['.chip small']['flex']), ('anywhere', 'none'), 'and so does the state')
        self.assertNotIn('break-all', FILES['act.css'])
        tree = self.sheet("await open('/p/shop'); await push('act-update'); say(drawn());", {'update ' + SHOP: [ready('u', 'update-apply --plan=a-b')]})
        self.assertEqual([said(one) for one in under(under(tree, name='typed')[0], 'span')], ['bash', '/smff/bootstrap.sh', 'update-apply', '--plan=a-b'])
        self.assertEqual(found['.typed span']['display'], 'inline-block', 'a command is cut at its spaces, and not at its hyphens')
        self.assertEqual(found['.act :is(.by, .asked)']['margin'], '0')
        self.assertEqual((found['.act']['overflow-wrap'], found['.part pre']['white-space']), ('anywhere', 'pre-wrap'), 'and in a word only when it does not fit')


if __name__ == '__main__':
    unittest.main()
