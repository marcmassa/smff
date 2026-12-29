"""The measures and the architecture of the page (measures.js, chart.js and modules.js of .agents/panel/), and the core and the modules
that they are drawn from (panel_modules.py). What the page draws runs with node, and is skipped without it."""
import json
from pathlib import Path
import random
import tempfile
import time
import unittest
from unittest import mock

from panel_page import PageTest, VIEWS, answers, drawing, said, under
from panel_support import NOON, item, raw, told
from test_panel_measures import A, B, DAY, IDS, S, merge, moved, result, tests, verified

import optional  # noqa: E402
import panel_measures  # noqa: E402
import panel_modules  # noqa: E402


def full(root='/p', shift=0, **more):
    """A project with a record of every measure."""
    at = NOON + shift
    phases = [told(at + 20, 'phase checked', feature='F-1', phase=1, phases=2, result='checks_failed')]
    log = [moved(at, 'F-1', 'spec_ready'), told(at + 10, 'approval recorded', feature='F-1'), *phases,
           told(at + 30, 'review recorded', feature='F-1', round=1, result='approve'), told(at + 40, 'agent started', session=S, id='a', type='builder'),
           told(at + 100, 'agent finished', session=S, id='a', type='builder'), told(at + 200, 'faults finished', caught=3, missed=1)]
    return raw(**dict({'root': root, 'name': root[1:], 'log': root + '/log', 'events': log, 'features': [
        item('F-1', 'done', requirements=[1, 2], tested=[1]), item('F-2', 'done', requirements=[1], tested=None)],
        'commits': [{'id': A, 'parents': [], 'at': at, 'on': 'main', 'text': 'x', 'names': []}],
        'merges': [merge(at + 900, B, branch='fix/x', first=at + 800), merge(at + 500, A, ['F-1'], first=at + 60)],
        'verifications': verified(result(at + 400, A, 'feat/x', 'fail'), result(at + 500, B, 'feat/x', 'pass')),
        'tests': [tests(at, failures=['test_a'], slowest=[('slow', 3)]), tests(at + 60, seconds=9, slowest=[('slow', 8), ('other', 1)])]}, **more))


def cards(tree):
    return {one[1]['class'].split()[1]: one for one in under(tree, name='measure')}


class MeasureTests(PageTest):
    OWN = VIEWS
    TABLES = '[{}]'.format(', '.join("['measures-table', {{ id: '{}' }}]".format(name) for name in IDS))

    def test_r16_r17_each_measure_has_its_value_its_chart_its_record_and_its_table(self):
        given = answers(NOON + DAY, full())
        for language, since in (('es', 'desde el'), ('en', 'since')):
            given['language'] = language
            charts, tables = map(cards, self.run_page("say([await show('measures'), await show('measures', ...{})]);".format(self.TABLES), given))
            self.assertEqual((set(charts), set(tables)), (set(IDS), set(IDS)))
            records = {one['id']: one for one in panel_measures.measures(full(), now=NOON + DAY)}
            for name, one in charts.items():
                self.assertRegex(said(under(one, name='big')[0]), r'\d', name)
                self.assertTrue(under(one, name='chart'), name)
                self.assertTrue(all(bar[1].get('data-tip') for chart in under(one, name='chart') for bar in under(chart, 'li')), name)
                self.assertTrue(all(chart[1]['tabindex'] == '0' and chart[1]['aria-label'] for chart in under(one, name='chart')), name)
                told_ = said(under(one, name='from')[0])
                self.assertEqual(since in told_, records[name]['since'] is not None, name)
                self.assertFalse(under(one, 'table'))
                rows = [under(table, 'tr') for table in under(tables[name], 'table')]
                self.assertEqual(sum(len(some) - 1 for some in rows), len(records[name]['rows']), name)
                self.assertTrue(all(len(under(row, 'td')) == len(under(some[0], 'th')) and '' not in map(said, row[2:]) for some in rows for row in some[1:]), name)
                self.assertFalse(under(tables[name], name='chart'), name)
            self.assertEqual(len({said(under(one, 'h3')[0]) for one in charts.values()}), 12)
            self.assertEqual(under(self.run_page("say(await show('measures'));", given), name='without'), [])

    def test_r17_the_line_of_the_middle_is_where_its_value_is(self):
        merges = [merge(NOON + 100 * one, '{:040x}'.format(one), ['F-{}'.format(one)], first=NOON) for one in (1, 2, 4)]
        lead = cards(self.run_page("say(await show('measures'));", answers(NOON + DAY, full(merges=merges, features=[
            item('F-{}'.format(one), 'done') for one in (1, 2, 4)]))))['lead']
        self.assertEqual({float(one[1]['--m']) for one in under(lead, name='middle')}, {.5})

    def test_r9_r16_a_measure_without_a_record_says_why_and_is_never_zero(self):
        for language in ('es', 'en'):
            tree = self.run_page("say(await show('measures'));", answers(NOON, raw(git=False), language=language))
            self.assertEqual((cards(tree), under(tree, name='chart')), ({}, []))
            rows = [one for some in under(tree, name='without') for one in under(some, 'li')]
            self.assertEqual({one[1]['data-key'] for one in rows}, set(IDS))
            self.assertEqual(len({said(under(one, 'p')[0]) for one in rows}), 12)
            self.assertNotRegex(said(tree), r'\b0\b')

    def test_r17_no_seeded_fault_is_not_known_and_nobody_divides_by_it(self):
        found = answers(NOON + DAY, full())
        for one in found['measures']['projects'][0]['measures']:
            if one['id'] == 'faults':
                one.update(value={'caught': 0, 'all': 0}, rows=[{'at': NOON, 'caught': 3, 'all': 4}, {'at': NOON + 9, 'caught': 0, 'all': 0}])
        tree = self.run_page("say(await show('measures'));", found)
        self.assertNotIn('faults', cards(tree))
        self.assertIn('faults', {one[1].get('data-key') for one in under(tree, 'li')})
        self.assertNotIn('NaN', str(tree))

    def test_r17_what_could_not_be_read_is_not_said_as_missing_and_what_is_deduced_is_said(self):
        given = answers(NOON + DAY, full())
        tree = self.run_page("say(await show('measures', ['measures-table', { id: 'requirements' }]));", given)
        rows = [[said(cell) for cell in under(row, 'td')] for row in under(cards(tree)['requirements'], 'tr')[1:]]
        self.assertEqual(rows, [['F-1', '2', '1', 'R2'], ['F-2', '1', 'could not be read', '—']])
        self.assertEqual(said(under(cards(tree)['requirements'], name='big')[0]), '50%')
        self.assertIn('deduced', said(cards(tree)['unstable']))
        self.assertNotIn('%', said(cards(tree)['test_time']), 'the slowest can run side by side: they are no share')

    def test_r17_the_tests_that_fail_are_those_of_the_last_run(self):
        project = full(tests=[tests(NOON, failures=['test_old']), tests(NOON + 60, failures=['test_new'])])
        chart, table = (cards(one)['test_time'] for one in self.run_page(
            "say([await show('measures'), await show('measures', ['measures-table', { id: 'test_time' }])]);", answers(NOON + DAY, project)))
        self.assertEqual([said(cell) for cell in under(under(table, 'tr')[-1], 'td')][0], 'test_new')
        [marks] = under(chart, name='marks')
        self.assertEqual([said(under(one, 'span')[0])[:8] for one in under(marks, 'li')], ['test_new'])

    def test_r4_a_project_that_could_not_be_read_hides_the_measures_of_no_other(self):
        given = answers(NOON + DAY, full())
        given['data']['projects'].insert(0, {'root': '/gone', 'name': 'gone', 'problems': [{'code': 'absent', 'where': '/gone', 'why': ''}]})  # as `/data` gives it
        self.assertGreater(len(under(self.run_page("say(await show('measures'));", given), name='measure')), 5)

    def test_r16_the_measures_of_one_are_those_of_the_model_and_of_several_their_sum(self):
        chance, projects = random.Random(16), []
        for number in range(4):
            features = [item('F-{}'.format(one), 'done', requirements=[1, 2], tested=[1]) for one in range(5)]
            projects.append(full('/{}'.format(number), chance.randrange(9000), features=features, merges=[
                merge(NOON + 99999 - one, '{:040x}'.format(one), ['F-{}'.format(one)], first=NOON + chance.randrange(90000)) for one in range(5)]))
        found = [{'name': one['name'], 'log': one['log'], 'measures': panel_measures.measures(one, now=NOON + DAY)} for one in projects]
        alone, several, twice = self.run_page('say([sums.combine([input.found[0]]), sums.combine(input.found), sums.combine([input.found[0], { ...input.found[0], name: "other" }])]);',
                                              {'found': found})
        self.assertEqual({name: one['value'] for name, one in alone.items()}, {one['id']: one['value'] for one in found[0]['measures']})
        times = sorted(row['seconds'] for one in found for row in one['measures'][0]['rows'])
        self.assertEqual(several['lead']['value'], {'seconds': (times[9] + times[10]) / 2, 'merges': 20, 'unknown': 0}, 'the middle of all')
        self.assertEqual([several[name]['value'][key] for name, key in (('merges', 'feature'), ('rhythm', 'commits'), ('agents', 'agents'), ('agents', 'most'))], [20, 4, 4, 1])
        self.assertEqual((len(several['rhythm']['rows']), several['test_time']['value']['suites']), (24, 4))
        self.assertEqual(twice['merges']['value'], alone['merges']['value'], 'two folders of one repository count once')

    def test_r16_one_several_or_all_projects_and_who_has_no_record_is_named(self):
        given = answers(NOON + DAY, full('/shop'), full('/api', 50), raw(root='/new', name='new'))
        trees = self.run_page('''const all = [await show('measures')];
          for (const root of ['/shop', '/api']) all.push(await show('measures', ['measures-choose', { root }])); say(all);''', given)
        self.assertEqual([said(under(cards(tree)['merges'], name='big')[0]) for tree in trees], ['4', '2', '4'])
        self.assertEqual(['new' in said(under(cards(tree)['lead'], name='from')[0]) for tree in trees], [True, False, False])

    def test_r16_no_value_one_hundreds_and_very_large_ones_break_no_chart(self):
        def lone(count, size):
            return full(features=[item('F-{}'.format(one), 'done', requirements=list(range(60)), tested=[]) for one in range(count)],
                        merges=[merge(NOON + 1000 + one * 7 * size, '{:040x}'.format(one), ['F-{}'.format(one)], first=NOON + 1000 - size) for one in range(count)],
                        verifications=verified(*[result(NOON + one, A, 'b', 'pass', seconds=size) for one in range(count)]),
                        tests=[tests(NOON + one, suite='s{}'.format(one), seconds=size, slowest=[('t', size)], failures=['f']) for one in range(count)])
        for count, size in ((0, 1), (1, 0), (1, 10 ** 9), (400, 1), (400, 10 ** 6)):
            began = time.perf_counter()
            charts, tables = self.run_page("say([await show('measures'), await show('measures', ...{})]);".format(self.TABLES),
                                           answers(NOON + 9 * DAY, lone(count, size)))
            self.assertLess(time.perf_counter() - began, 20)
            self.assertNotRegex(json.dumps([charts, tables]), 'NaN|Infinity|undefined|null')
            for chart in under(charts, name='chart'):
                self.assertLessEqual(len(under(chart, 'li')), 60)
                shares = [float(bar[1]['--x']) for bar in under(chart, 'i')]
                self.assertTrue(all(0 <= one <= 1 for one in shares), shares)
            if count == 400:
                self.assertEqual(len(under(cards(tables)['lead'], 'tr')), 401)
                self.assertIn('6 of 400', said(cards(charts)['lead']))

    def test_r16_the_days_are_all_there_and_the_end_of_an_axis_is_round(self):
        found = self.run_page('''const day = 86400;
          say([[1, 10, 100, 700, 5000].map((days) => { const all = [0, 0, days - 1].map((at) => ({ at: input.now - (days - 1 - at) * day }));
            const said = chart.buckets(all, input.now); return [said[0].unit, said.length, said.reduce((sum, one) => sum + one.all.length, 0), said.every((one, index) => !index || one.from === said[index - 1].to)]; }),
            chart.buckets([], 5), [0, 1, 3, 7, 9, 11, 250, 1e9 + 1].map(chart.round)]);''', {'now': NOON})
        self.assertEqual([one[0] for one in found[0]], ['day', 'day', 'week', 'month', 'year'])
        self.assertTrue(all(one[1] <= 40 and one[2:] == [3, True] for one in found[0]), found[0])
        self.assertEqual((found[0][1][1], found[1]), (10, []))
        self.assertEqual(found[2], [1, 1, 4, 8, 10, 20, 400, 2 * 10 ** 9])


def catalogue(**more):
    """The answer of `/modules` with the real catalogue and what is added to it."""
    with mock.patch.object(optional, 'catalogue', return_value=dict(optional.catalogue(), **more)):
        return dict(panel_modules.drawn(), projects=[])


INVENTED = {'purpose': 'Something that nobody has thought of', 'paths': ['AGENTS.md'], 'commands': ['invent'], 'settings': ['invented.on']}


class ModuleTests(PageTest):
    OWN = VIEWS

    def test_r18_the_sizes_are_those_of_the_disk_and_every_file_is_of_one(self):
        with tempfile.TemporaryDirectory() as there:
            root = Path(there)
            for name, size in (('.agents/lib/core.py', 700), ('.agents/lib/new.py', 300), ('.agents/new/a.js', 50), ('.agents/new/b/c.js', 5), ('docs/x.md', 90), ('AGENTS.md', 4),
                               ('src/own.py', 9999), ('.agents/skills/README.md', 1), ('.agents/skills/mine/SKILL.md', 9999), ('.agents/lib/__pycache__/x.pyc', 9999)):
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_bytes(b'x' * size)
            (root / optional.CATALOGUE).parent.mkdir(parents=True)
            (root / optional.CATALOGUE).write_text(json.dumps({'format_version': 1, 'modules': {'new': dict(INVENTED, paths=['.agents/lib/new.py', '.agents/new/'])}}))
            listed, found = (root / optional.CATALOGUE).stat().st_size, panel_modules.drawn(root)
            [new] = found['modules']
            self.assertEqual((new['name'], new['size'], new['files'], new['purpose'], new['commands']), ('new', 355, 3, INVENTED['purpose'], ['invent']))
            self.assertEqual((found['core']['size'], found['core']['files']), (795 + listed, 5))
            self.assertEqual({one['name']: one['size'] for one in found['core']['parts']}, {'.agents/lib': 700, 'docs': 90, '.agents/schemas': listed, '.': 4, '.agents/skills': 1})
        real = panel_modules.drawn()
        self.assertEqual([one['name'] for one in real['modules']], list(optional.catalogue()))
        self.assertTrue(all((one['size'] or one['name'] == 'program') and one['files'] >= len(optional.catalogue()[one['name']]['paths'])-1 for one in real['modules']))

    def test_r18_a_module_that_is_added_to_the_catalogue_is_drawn_with_its_size_and_who_has_it(self):
        given = answers(NOON, *(raw(root='/' + name, name=name) for name in ('all', 'part', 'none', 'bare')), modules=catalogue(invented=INVENTED))
        given['modules']['projects'] = [{'root': '/all', 'has': {'invented': [1, 1]}}, {'root': '/part', 'has': {'invented': [1, 3]}}, {'root': '/none', 'has': {'invented': [0, 1]}}, {'root': '/bare', 'has': None}]
        tree, alone, picked = self.run_page('''say([await show('modules'), await show('modules', ['modules-choose', { root: '/none' }]),
          await show('modules', ['modules-choose', {}], ['modules-pick', { id: 'invented' }])]);''', given)
        tiles = {one[1]['data-key']: one for one in under(tree, name='module')}
        self.assertEqual(set(tiles), set(optional.catalogue()) | {'invented'})
        self.assertTrue(under(tiles['invented'], 'path')[0][1]['d'], 'an icon for one that nobody drew')
        core = given['modules']['core']['size']
        for one in given['modules']['modules']:
            self.assertAlmostEqual(float(tiles[one['name']][1]['--s']) ** 2, one['size'] / core, places=6)
        self.assertIn('in 1 of 4 projects, and in part in 1', said(tiles['invented']))
        self.assertEqual([next(one[1]['class'] for one in under(some, name='module') if one[1]['data-key'] == 'invented') for some in (tree, alone)], ['module', 'module out'])
        [aside] = under(picked, name='aside')
        self.assertEqual([one[1]['data-id'] for one in under(picked, 'button') if one[1]['data-do'] == 'modules-pick' and one[1].get('aria-pressed') == 'true'], ['invented'])
        for one in (INVENTED['purpose'], 'invent', 'invented.on', '1 of 3 pieces'):
            self.assertIn(one, said(aside))
        rows = under(aside, 'li')
        self.assertEqual((len(rows), len({drawing(one) for one in rows}), len({said(one) for one in rows})), (4, 3, 4), 'an icon and a word for each state')
        [table] = under(tree, 'table')
        self.assertEqual(len(under(table, 'tr')), len(tiles) + 2, 'the same as text, with the core')
        self.assertIn('all', said(next(row for row in under(table, 'tr') if 'invented' in said(row))))

    def test_r18_no_module_is_drawn_from_a_list_of_the_page_and_the_largest_have_room(self):
        given = answers(NOON, raw(), modules=dict(catalogue(), modules=[dict(INVENTED, name='m{}'.format(one), size=1000 * 2 ** one, files=1) for one in range(9)]))
        tree = self.run_page("say(await show('modules'));", given)
        self.assertEqual({one[1]['data-key'] for one in under(tree, name='module')}, {'m{}'.format(one) for one in range(9)})
        self.assertTrue(all(len(one) > 2 for one in under(tree, 'ul') if one[1].get('class') in ('left', 'right', 'top', 'bottom')))
        self.assertNotIn('factory', said(under(tree, name='net')[0]), 'one that the catalogue does not have')
        given['modules'] = dict(catalogue(), modules=[dict(INVENTED, name='m{}'.format(one), size=1000 * 2 ** one, files=1) for one in range(9)])
        self.assertIn('m8', said(self.run_page("say(await show('modules'));", answers(NOON, modules=given['modules']))))

    def test_r18_the_five_moments_go_step_by_step_and_light_who_works(self):
        for language in ('es', 'en'):
            given = answers(NOON, raw(), modules=catalogue(), language=language)
            seen = set()
            for moment in ('feature', 'phase', 'review', 'merge', 'fix'):
                first, second = self.run_page('''const one = ['modules-moment', { id: '%s' }]; say([await show('modules', one), await show('modules', one, ['modules-step', { id: '1' }])]);''' % moment, given)
                steps = under(under(first, name='steps')[0], 'li')
                self.assertGreaterEqual(len(steps), 4)
                self.assertEqual(len(under(first, name='tie')), len(steps))
                self.assertTrue(all(len(set(said(under(one, 'small')[0]).split(' → '))) == 2 for one in steps), moment)
                seen |= {said(one) for one in steps}
                for tree, at in ((first, 0), (second, 1)):
                    self.assertEqual([index for index, one in enumerate(steps) if 'aria-current' in under(under(under(tree, name='steps')[0], 'li')[index], 'button')[0][1]], [at])
                    names = said(under(steps[at], 'small')[0]).split(' → ')
                    lit = [said(one) for one in under(tree, name='who-is') if 'on' in one[1]['class'].split()]
                    self.assertEqual(sorted(lit), sorted(names))
                    self.assertLess(len(lit), len([one for one in under(tree, name='who-is') if 'in' in one[1]['class'].split()]))
            self.assertGreaterEqual(len(seen), 19)

    def test_r18_a_project_without_the_module_of_a_moment_is_told(self):
        given = answers(NOON, raw(), modules=catalogue())
        trees = []
        for have in (0, 4):
            given['modules']['projects'] = [{'root': '/p', 'has': {'factory': [have, 4]}}]
            trees.append(said(self.run_page("say(await show('modules', ['modules-moment', { id: 'merge' }]));", given)))
        self.assertEqual(['by hand after check.sh' in one for one in trees], [True, False])


if __name__ == '__main__':
    unittest.main()
