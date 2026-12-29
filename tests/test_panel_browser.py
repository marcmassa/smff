"""What a person's look at the page in a browser found (T24), each defect with the test that shows it. The page runs with node."""
import re
import unittest
from unittest import mock

from panel_page import PageTest, VIEWS, answers, said, under
from panel_support import NOON, feature, item, raw, told
from test_panel_measures import A, B, C, DAY, merge, moved
from test_panel_server import ServedTest

import panel_measures  # noqa: E402
import panel_model  # noqa: E402
import panel_read  # noqa: E402

HOUR = 3600


class PastTests(PageTest):
    OWN = VIEWS

    def project(self):
        """F-1 is in main and nothing says when; F-2 is, and it is said; F-3 left its spec without a date; F-4 has no date at all."""
        approved = {'by': None, 'reference': None, 'commit': A, 'at': NOON, 'digest': None}
        return raw(features=[item('F-1', 'done', approval=approved), item('F-2', 'done'), item('F-3', 'in_progress'), item('F-4', 'done'), item('F-5', 'pending')],
                   events=[moved(NOON, 'F-2', 'in_progress', 'spec_ready'), told(NOON + 50, 'review started', feature='F-2'), moved(NOON + 100, 'F-2', 'done', 'in_progress'),
                           told(NOON + 20, 'spec started', feature='F-3')])

    def test_r8_r9_one_that_reached_a_later_stage_without_a_date_is_not_under_way_in_the_past(self):
        found = self.run_page('''const all = place.pieces(input.data.projects[0], input.line.projects[0].timeline, input.now);
          say([-1, 0, 10, 20, 60, 100, 3000].map((at) => all.map((one) => place.placed(one, NOON + at).stage)));'''.replace('NOON', str(NOON)),
                              answers(NOON + HOUR, self.project()))
        self.assertEqual(found, [
            [None, None, None, None, None], ['building', 'building', None, None, None], [None, 'building', None, None, None],
            [None, 'building', 'spec', None, None], [None, 'review', None, None, None], [None, 'main', None, None, None],
            [None, 'main', None, None, None]])

    def test_r8_r9_every_feature_is_in_one_place_at_any_moment_and_the_title_says_how_many_have_none(self):
        project = self.project()
        for language, words in (('en', r'(\d+) without a recorded place'), ('es', r'(\d+) sin un lugar registrado')):
            trees = self.run_page('''const all = [await show('line')];
              for (const step of [-Infinity, 1, 1, 1, 1]) all.push(await show('line', ['line-slide', { step }])); say(all);''',
                                  answers(NOON + HOUR, project, language=language))
            for tree, lost in zip(trees, (0, 3, 3, 4, 4, 0)):
                title = said(under(tree, name='say')[0])
                self.assertEqual([int(one) for one in re.findall(words, title)], [lost] if lost else [], title)
                placed = sum(int(said(under(under(one, 'h3')[0], 'b')[0])) for one in under(tree, name='station'))
                self.assertEqual(placed + sum(len(under(one, 'li')) for one in under(tree, name='unplaced')), len(project['features']), title)


class KindTests(PageTest):
    OWN = VIEWS

    def test_r16_r17_the_kind_of_a_branch_is_known_in_any_case_and_a_hotfix_is_a_fix(self):
        names = ('fix/a', 'FIX/b', 'hotfix/c', 'HOTFIX/F-1-d', 'Fix/e', 'prefix/f', 'fixes', 'SPEC/F-2', None)
        found = raw(features=[item('F-1', 'done'), item('F-2', 'in_progress')], merges=[
            merge(NOON + DAY + number, '{:040x}'.format(number), ['F-1'] if name and 'F-1' in name else ['F-2'] if name and 'F-2' in name else [], branch=name)
            for number, name in enumerate(names)][::-1] + [merge(NOON, C, ['F-1'], branch='feat/x', first=NOON - DAY)])
        self.assertEqual([one['kind'] for one in panel_model.timeline(found)], ['feature'] + ['fix'] * 5 + ['other', 'other', 'feature', 'other'])
        self.assertEqual(panel_model.moments(found)['F-1'][-1]['from'], NOON)
        escaped = next(one for one in panel_measures.measures(found) if one['id'] == 'escaped')
        self.assertEqual(escaped['value'], {'fixes': 5, 'features': 1})
        shipped = raw(features=[item('F-2', 'shipped')], merges=[merge(NOON, B, ['F-2'], branch='Spec/F-2')])
        self.assertIsNone(panel_model.present(shipped)['F-2']['stage'], 'the spec alone takes nothing to main')

    def test_r8_an_open_branch_has_the_same_kind_as_its_merge(self):
        names = ['fix/a', 'FIX/b', 'hotfix/c', 'HotFix/d', 'prefix/e', 'docs']
        kinds = self.run_page("say(place.pieces(input.data.projects[0], [], input.now).map((one) => one.kind));", answers(NOON + 50, raw(
            branches=[{'name': name, 'tip': 'e' * 40, 'at': NOON, 'commits': 1, 'first': NOON, 'feature': None} for name in names])))
        self.assertEqual(kinds, ['fix'] * 4 + ['other'] * 2)


class CostTests(ServedTest):
    """H5: an open page kept the processor busy."""

    def test_r15_what_a_view_asks_after_the_data_looks_at_no_project_again(self):
        with mock.patch.object(panel_read, 'stamp', side_effect=panel_read.stamp) as stamp:
            for number, path in enumerate(('/agents', '/line', '/measures'), 1):
                self.write('new-{}'.format(number), 'x')
                self.assertEqual(self.data()[0]['overview']['uncommitted'], number)
                self.data(path)
                self.assertEqual(stamp.call_count, number, path)
            self.server.projects.told -= 3
            self.data('/agents')
            self.assertEqual(stamp.call_count, 4, 'but later it does')

    def test_r15_what_comes_from_the_records_is_worked_out_once_for_each_reading(self):
        with mock.patch.object(panel_model, 'timeline', side_effect=panel_model.timeline) as work:
            first = self.data()[0]
            asked = work.call_count
            self.assertEqual(self.data()[0]['moments'], first['moments'])
            self.assertEqual(work.call_count, asked)
            self.features(feature(1, 'store', 'done'))
            self.assertEqual(self.data()[0]['moments']['F-1'][-1]['stage'], 'main')
            self.assertEqual(work.call_count, 2 * asked)

    def test_r8_r15_a_verification_that_ends_without_a_word_moves_its_feature_with_no_new_reading(self):
        self.features(feature(1, 'store', 'in_progress'))
        self.data()
        [raw_] = [known[1] for known in self.server.projects.known.values()]
        raw_['branches'] = [{'name': 'feat/store', 'feature': 'F-1', 'commits': 1, 'first': NOON, 'at': NOON, 'tip': A}]
        raw_['features'][0]['phases'] = [{'title': 'P', 'tasks': 1, 'done': 1, 'open': 0, 'closing': 0}]
        one = {'run': 'r', 'commit': A, 'branch': 'feat/store', 'from': NOON, 'pid': None, 'since': None}
        for alive, stage in ((True, 'verification'), (False, 'review')):
            raw_['verifications'] = dict(raw_['verifications'], open=[dict(one, alive=alive)])
            with mock.patch.object(panel_read, '_running', side_effect=lambda said: said):
                self.assertEqual(self.data()[0]['moments']['F-1'][-1]['stage'], stage)


if __name__ == '__main__':
    unittest.main()
