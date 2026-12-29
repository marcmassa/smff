"""What a look in a browser found hard to read or to reach (T24: H3, M1 to M9 and the low ones), as far as node shows it."""
import re
import time
import unittest

from panel_page import PageTest, VIEWS, answers, said, under
from panel_support import NOON, ROOT, item, raw, told
from test_panel_first import DOCUMENT, project
from test_panel_measures import DAY, merge

S = 'aaaaaaaaaaaa'
OPEN = [{'title': 'Phase 1', 'tasks': 2, 'done': 1, 'open': 1, 'closing': 0}]


def css(name):
    return (ROOT / '.agents/panel' / name).read_text(encoding='utf-8')


class ClearTests(PageTest):
    OWN = VIEWS

    def test_r9_a_date_of_another_year_has_its_year_and_one_of_this_year_has_not(self):
        for now, year in ((NOON, None), (NOON + 60 * DAY, '2025')):
            for language in ('es', 'en'):
                found = self.run_page("const words = await import('./text.js');\nsay([words.dateOf, words.dayOf, words.momentOf].map((one) => one(input.at)));",
                                      {'now': now, 'language': language, 'at': NOON})
                self.assertEqual([re.findall(r'\b20\d\d\b', one) for one in found], [[year] if year else []] * 3, found)

    def test_r16_dates_with_their_year_are_fewer_below_the_bars(self):
        found = self.run_page("""const { standing } = await import('./chart.js');
          say([6, 11].map((long) => flat(standing('x', 'x', Array.from({ length: 12 }, (_, at) => ({ label: 'x'.repeat(long), parts: [['fix', at]], tip: 'x' }))))));""", {'now': NOON})
        short, long = [len(under(one, 'li')) and len([1 for row in under(one, 'li') if under(row, 'small')]) for one in found]
        self.assertTrue(1 < long <= short / 2 + 1, (short, long))

    def two(self):
        """A day of three days ago with a session and two sub-agents, and today with one."""
        lines = [told(NOON, 'turn started', session=S), told(NOON + 10, 'agent started', session=S, id='a', type='x'), told(NOON + 20, 'agent started', session=S, id='b', type='x'),
                 told(NOON + 50, 'agent finished', session=S, id='a', type='x'), told(NOON + 90, 'agent finished', session=S, id='b', type='x'), told(NOON + 95, 'turn finished', session=S),
                 told(NOON + 3 * DAY - 30, 'agent started', session='c', id='c', type='x')]
        return raw(features=[item('F-1')], events=lines), time.strftime('%Y-%m-%d', time.localtime(NOON))

    def test_r14_another_day_is_not_now_and_the_keys_start_from_the_moment_that_is_shown(self):
        found, day = self.two()
        given = answers(NOON + 3 * DAY, found, day=day)
        trees = self.run_page('''const day = ['agents-day', { day: input.day }];
          say([await show('agents', day), await show('agents', day, ['agents-slide', { step: 1 }]), await show('agents', day, ['agents-slide', { step: -1 }])]);''', dict(given, day=day))
        now = [[one for one in under(under(tree, name='player')[0], 'button') if one[1]['data-do'] == 'agents-now'][0] for tree in trees]
        self.assertEqual([one[1]['aria-pressed'] for one in now], ['false'] * 3)
        self.assertEqual([under(one, 'svg') for one in now], [[]] * 3)
        moments = [float(under(tree, 'input')[0][1]['value']) for tree in trees]
        self.assertEqual([round(one * .6) for one in moments], [20, 50, 10], 'seconds of a day that lasts 600 at least')
        live = self.run_page("say(await show('agents'));", answers(NOON + 3 * DAY, found))
        self.assertEqual([one[1]['aria-pressed'] for one in under(live, 'button') if one[1]['data-do'] == 'agents-now'], ['true'])

    def test_r20_a_narrow_day_has_half_of_its_hours(self):
        lines = [told(NOON, 'agent started', session=S, id='a', type='x'), told(NOON + 5 * 3600, 'agent finished', session=S, id='a', type='x')]
        tree = self.run_page("say(await show('agents'));", answers(NOON + 6 * 3600, raw(features=[item('F-1')], events=lines)))
        kinds = [one[1].get('class', '') for one in under(under(tree, name='strip')[0], 'text')]
        self.assertGreater(len(kinds), 3)
        self.assertEqual(kinds, ['', 'few'] * (len(kinds) // 2) + [''] * (len(kinds) % 2))

    def test_r14_the_title_and_the_days_count_the_same_agents(self):
        found, day = self.two()
        for language, words in (('en', r'Agents of the day: (\d+)\. At most, (\d+) at once'), ('es', r'Agentes del día: (\d+)\. Como mucho, (\d+) a la vez')):
            tree = self.run_page("say(await show('agents', ['agents-day', { day: input.day }]));", dict(answers(NOON + 3 * DAY, found, day=day, language=language), day=day))
            self.assertEqual(re.findall(words, said(under(tree, 'h1')[0])), [('3', '3')])
            [shown] = [one for one in under(tree, 'button') if one[1].get('data-day') == day]
            self.assertTrue(shown[1]['aria-label'].endswith(', 3'), shown[1]['aria-label'])

    def test_r6_r8_what_is_blocked_is_told_apart_from_what_is_under_way(self):
        features = [item('F-1', 'in_progress', phases=OPEN), item('F-2', 'blocked', blocked_from='in_progress', phases=OPEN), item('F-3', 'blocked', blocked_from='spec_ready')]
        for language, first, line in (('en', 'with 2 features in progress, 1 of them blocked', '2 under way (1 blocked) and'), ('es', 'con 2 funcionalidades en marcha, 1 de ellas parada', '2 en marcha (1 parada) y')):
            given = answers(NOON, raw(features=features), language=language)
            given['first'] = {'projects': [project('/p', features=features)]}
            sentence, tree = self.run_page('''const { projects } = await import('./projects.js');
              say([['div', {}, ...projects(input.first, input.now).map(flat)], await show('line')]);''', given)
            self.assertIn(first, said(under(sentence, 'h1')[0]))
            self.assertIn(line, said(under(tree, 'h1')[0]))
        calm = self.run_page("say(await show('line'));", answers(NOON, raw(features=features[:1])))
        self.assertIn('1 under way and', said(under(calm, 'h1')[0]))

    def test_r18_with_a_part_of_a_module_a_project_does_not_have_it(self):
        def tile(*has, language='en'):
            given = answers(NOON, *[raw(root='/' + str(number), name=str(number)) for number in range(len(has))], language=language, modules={
                'core': {'size': 100, 'files': 1, 'parts': [{'name': 'docs', 'size': 100, 'files': 1}]},
                'modules': [{'name': 'insight', 'purpose': 'x', 'commands': [], 'settings': [], 'size': 10, 'files': 1}],
                'projects': [{'root': '/' + str(number), 'has': {'insight': one}} for number, one in enumerate(has)]})
            tree = self.run_page("say(await show('modules'));", given)
            [one] = under(tree, name='module')
            return one[1]['class'], said(under(one, 'small')[1]), tree
        self.assertEqual([tile([14, 14])[:2], tile([8, 14])[:2], tile([0, 14])[:2]], [('module', 'has it'), ('module out', 'in part'), ('module out', 'does not have it')])
        self.assertEqual(tile([14, 14], [8, 14], [9, 14], [0, 14])[:2], ('module', 'in 1 of 4 projects, and in part in 2'))
        self.assertEqual(tile([8, 14], [9, 14], language='es')[1], 'en 0 de 2 proyectos, y en parte en 2')
        tree = tile([14, 14], [8, 14])[2]
        self.assertEqual(said(under(tree, 'td')[-1]), '0', 'the table names only who has it whole')

    def test_r20_the_core_has_a_name_for_who_listens(self):
        given = answers(NOON, raw(), modules={'core': {'size': 2000, 'files': 1, 'parts': [{'name': 'docs', 'size': 2000, 'files': 1}]}, 'modules': [], 'projects': []})
        [core] = [one for one in under(self.run_page("say(await show('modules'));", given), 'button') if one[1].get('class') == 'core']
        self.assertEqual(core[1]['aria-label'], 'Core, 2 KB')

    def test_r9_a_status_that_is_no_stage_is_named(self):
        features = [item('F-1', 'cancelled'), item('F-2', 'cancelled'), item('F-3', 'done'), item('F-4', 'frozen')]
        for language, words in (('en', 'The stage of 3 features is not known: its list says "cancelled", "frozen".'), ('es', 'La etapa de 3 funcionalidades no se sabe: su lista dice "cancelled", "frozen".')):
            view = self.run_page("const { projects } = await import('./projects.js');\nsay(['div', {}, ...projects(input.first, input.now).map(flat)]);",
                                 {'now': NOON, 'language': language, 'first': {'projects': [project('/p', features=features)]}})
            self.assertIn(words, [said(one) for one in under(view, name='remark')])

    def test_r20_a_narrow_scale_has_a_few_dates_and_none_at_its_end(self):
        merges = [merge(NOON + number * DAY, '{:040x}'.format(number), branch='docs/{}'.format(number)) for number in range(24)][::-1]
        tree = self.run_page("say(await show('line'));", answers(NOON + 24 * DAY, raw(merges=merges)))
        texts = [(float(one[1]['x'][:-1]), one[1].get('class', '').split()) for one in under(under(tree, name='strip')[0], 'text')]
        self.assertGreater(len(texts), 6)
        few = [at for at, kind in texts if 'few' not in kind]
        self.assertTrue(few and max(few) < 65 and all(b - a > 30 for a, b in zip(few, few[1:])), few)
        self.assertRegex(css('now.css'), r'(?s)@media \(max-width: 700px\) \{[^@]*\.strip \.few \{ display: none \}')


class ReachTests(PageTest):
    OWN = DOCUMENT

    def page(self, script, *replies, **given):
        return self.run_page("globalThis.cancelAnimationFrame = () => {};\nawait import('./measures/measures.js');\nawait import('./app.js');\nawait settled();\n" + script, dict({'now': NOON, 'language': 'en', 'answers': list(replies)}, **given))

    def test_r20_after_a_view_that_is_gone_the_focus_is_in_the_bar_and_not_at_the_start_of_the_page(self):
        body = {'body': {'projects': [project('/one')]}}
        found = self.page('''let focused = 0;
          places.bar.querySelector = (what) => (what === '[aria-current]' ? { focus() { focused += 1; } } : null);
          const seen = [];
          const go = (view, active) => { document.activeElement = active; location.hash = `#secret/${view}`; heard.hashchange[0](); seen.push(focused); };
          go('line', document.body); go('line', document.body); go('projects', { closest: () => null });
          console.log(JSON.stringify(seen));''', body)
        self.assertEqual(found, [1, 1, 1], 'once, when the view is another and nothing has it')

    def test_r20_escape_closes_the_row_of_the_focus_or_what_is_picked(self):
        found = self.page('''const done = [];
          const what = (name) => ({ focus: () => done.push(`focus ${name}`), click: () => done.push(name) });
          let back = null;
          document.querySelector = (asked) => (asked === '.aside .back' ? back : null);
          const inRow = { closest: () => ({ querySelector: () => what('row') }) };
          const outside = { closest: () => null };
          const press = (key, target) => { for (const work of heard.keydown) work({ key, target, preventDefault() {} }); done.push('|'); };
          press('Escape', inRow); press('Escape', outside); back = what('back'); press('Escape', outside); press('Enter', inRow);
          places.tray.open = true; press('Escape', inRow);
          console.log(JSON.stringify(done.join(' ')));''', {'body': {'projects': [project('/one')]}})
        self.assertEqual(found, 'focus row row | | back | | |')

    def test_r15_a_view_that_never_had_its_data_says_so_when_the_panel_has_stopped(self):
        body = {'body': {'projects': [project('/one')]}}
        for view in ('measures', 'modules', 'agents'):
            found = self.page('''await next();
              location.hash = `#secret/${input.view}`; heard.hashchange[0](); await settled();
              console.log(JSON.stringify(shown('view')));''', body, None, view=view)
            self.assertIn('could not be read', said(found), view)


class OrderTests(PageTest):
    OWN = VIEWS

    def test_r6_what_stops_work_goes_first_and_then_the_oldest(self):
        def waits(kind, since, title):
            return {'kind': kind, 'feature': None, 'title': title, 'since': since, 'source': 'log', 'branch': None, 'commit': None}
        one = dict(project('/one'), waiting=[waits('approval', NOON - 900, 'old spec'), waits('approval', NOON - 5, 'new spec'), waits('blocked', None, 'no date')])
        two = dict(project('/two'), waiting=[waits('verification', NOON - 50, 'failed'), waits('blocked', NOON - 60, 'blocked')],
                   reports=[{'id': 'r', 'title': 'question', 'at': NOON - 100, 'ask': 'Which?'}])
        view = self.run_page("const { projects } = await import('./projects.js');\nsay(['div', {}, ...projects(input.first, input.now).map(flat)]);",
                             {'now': NOON, 'first': {'projects': [one, two]}})
        self.assertEqual([said(under(row, 'b')[0]) for row in under(under(view, name='waiting')[0], 'li')], ['blocked', 'failed', 'no date', 'old spec', 'question', 'new spec'])

    def test_r20_r23_the_button_that_marks_a_question_keeps_its_place(self):
        script = '''const read = await import('./read.js');
          const data = { projects: [{ root: '/p', name: 'p', features: [], reports: [{ id: 'r', title: 'T', at: 1, by: 'x', ask: 'Which?' }] }] };
          read.connect({ get: async () => ({ text: 'x' }), draw() {}, last: () => data });
          const asked = () => read.reading(data, 2).map(flat);
          read.acts.read({ id: 'r' }); await new Promise((done) => { setTimeout(done, 5); });
          const first = asked(); read.acts.answer({ id: 'r' });
          say([['div', {}, ...first], ['div', {}, ...asked()]]);'''
        before, after = [under(tree, name='asked')[0] for tree in self.run_page(script, {})]
        self.assertEqual([one[0] for one in before[2:]], [one[0] for one in after[2:]])
        self.assertEqual([(one[-1][1]['data-do'], said(one[-1])) for one in (before, after)], [('answer', 'Mark as answered'), ('answer', 'It still waits for an answer')])


class StyleTests(unittest.TestCase):
    def test_r20_what_has_the_focus_is_not_behind_the_bar_of_the_time(self):
        found = re.findall(r'\.player\.line\) :is\(button, summary\):not\(\.player \*\) \{ scroll-margin-bottom: (\d+)px \}', css('now.css'))
        self.assertEqual([int(one) for one in found], [130, 170], 'wide, and narrow, where the bar is taller')

    def test_r20_a_table_that_scrolls_shows_that_there_is_more(self):
        self.assertRegex(css('now.css'), r'\.time \.wide::after \{[^}]*position: sticky;[^}]*bottom: 0;')

    def test_r20_the_name_that_opens_a_spec_looks_as_one_that_can_be_pressed(self):
        self.assertRegex(css('now.css'), r':is\(\.aside h2, \.facts, \.feed\) button \{ min-height: 24px; text-decoration: underline')
        self.assertRegex(css('style.css'), r'(?m)^\.live \{[^}]*white-space: nowrap', 'the state of the panel is one line of the bar, also beside Changes')


if __name__ == '__main__':
    unittest.main()
