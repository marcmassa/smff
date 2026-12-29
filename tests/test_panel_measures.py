"""The measures of a project (.agents/lib/panel_measures.py): each one with its record, and with none."""
import json
import time
from unittest import TestCase, main

from panel_support import NOON, item, raw, told

import panel_measures  # noqa: E402

DAY, A, B, C, T1, T2 = 24 * 3600, 'a' * 40, 'b' * 40, 'c' * 40, '1' * 40, '2' * 40
S = 'aaaaaaaaaaaa'
IDS = ['lead', 'approval', 'rounds', 'verification', 'merges', 'rhythm', 'agents', 'test_time', 'unstable', 'requirements',
       'escaped', 'faults']


def merge(at, commit, names=(), branch='feat/x', first=None):
    return {'commit': commit, 'at': at, 'text': 'Merge', 'tip': commit, 'commits': 1, 'branch': branch, 'first': first,
            'names': list(names)}


def moved(at, key, status, before='pending'):
    return told(at, 'feature transitioned', feature=key, **{'from': before, 'to': status})


def tests(at, suite='unit', tree=T1, failures=(), total=10, failed=None, seconds=4, slowest=(), skipped=0):
    return told(at, 'tests finished', suite=suite, tree=tree, tests=total, failed=len(failures) if failed is None else failed,
                skipped=skipped, seconds=seconds, slowest=[list(pair) for pair in slowest], failures=list(failures))


def result(at, commit, branch, said, seconds=60):
    return {'commit': commit, 'branch': branch, 'result': said, 'from': at - seconds, 'to': at, 'tree': None}


def verified(*results):
    return {'results': list(results), 'open': [], 'queued': [], 'merging': []}


class MeasureTest(TestCase):
    def one(self, name, **parts):
        found = panel_measures.measures(raw(**parts), now=NOON + 10 * DAY)
        json.dumps(found, allow_nan=False)
        self.assertEqual([one['id'] for one in found], IDS)
        return next(one for one in found if one['id'] == name)


class RecordTests(MeasureTest):
    def test_r9_r16_a_project_without_records_has_every_measure_without_a_value(self):
        for parts in ({'git': False}, {}):
            for one in panel_measures.measures(raw(**parts), now=NOON):
                self.assertEqual((one['value'], one['rows'], one['since']), (None, [], None), one['id'])
                self.assertIn(one['record'], ('git', 'log', 'verifications', 'specs'), one['id'])

    def test_r16_from_the_first_commit_to_main_counts_only_the_merges_that_say_both(self):
        found = self.one('lead', features=[item('F-1', 'done'), item('F-2', 'done'), item('F-3', 'done')], commits=[
            {'id': A, 'parents': [], 'at': NOON - DAY, 'on': 'main', 'text': 'x', 'names': []}], merges=[
            merge(NOON + 900, C, ['F-3']), merge(NOON + 700, B, ['F-2'], first=NOON + 600), merge(NOON + 500, A, ['F-1'], first=NOON)])
        self.assertEqual((found['value'], found['record'], found['since']), ({'seconds': 300, 'merges': 2, 'unknown': 1}, 'git', NOON - DAY))
        self.assertEqual([(row['features'], row['seconds']) for row in found['rows']], [(['F-1'], 500), (['F-2'], 100)])

    def test_r16_the_wait_for_approval_goes_from_each_spec_ready_to_its_approval(self):
        lines = [moved(NOON, 'F-1', 'spec_ready'), told(NOON + 100, 'approval recorded', feature='F-1'),
                 told(NOON + 150, 'approval recorded', feature='F-1'), told(NOON + 200, 'approval recorded', feature='F-2'),
                 moved(NOON + 300, 'F-2', 'spec_ready')]
        found = self.one('approval', events=lines, features=[item('F-1'), item('F-2')])
        self.assertEqual((found['value'], found['record'], found['since']), ({'seconds': 100, 'approvals': 1}, 'log', NOON))
        self.assertEqual([(row['feature'], row['seconds']) for row in found['rows']], [('F-1', 100)],
                         'an amendment and an approval without its start have no wait')

    def test_r16_rounds_and_repeated_phases_of_each_feature(self):
        lines = [told(NOON, 'review started', feature='F-1'), told(NOON + 1, 'review recorded', feature='F-1', round=1, result='changes'),
                 told(NOON + 2, 'review started', feature='F-1'), told(NOON + 2, 'review started', feature='F-3'), told(NOON + 3, 'phase checked', feature='F-2', phase=1, result='checks_failed'),
                 told(NOON + 4, 'phase checked', feature='F-2', phase=1, result='build')]
        found = self.one('rounds', events=lines, features=[item('F-1'), item('F-2')])
        self.assertEqual(found['rows'], [{'feature': 'F-1', 'rounds': 1, 'repeated': 0}, {'feature': 'F-2', 'rounds': 0, 'repeated': 1}])
        self.assertEqual(found['value'], {'rounds': 1, 'repeated': 1, 'features': 2})

    def test_r16_the_full_verification_and_how_many_branches_were_right_the_first_time(self):
        found = self.one('verification', verifications=verified(
            result(NOON, A, 'feat/one', 'fail', 100), result(NOON + 9, B, 'feat/one', 'pass', 300), result(NOON + 20, C, 'feat/two', 'pass', 200),
            dict(result(NOON + 30, T1, None, 'pass'), **{'from': None})))
        self.assertEqual(found['value'], {'seconds': 200, 'first': 1, 'branches': 2, 'passed': 3, 'failed': 1, 'unknown': 1})
        self.assertEqual((found['record'], found['since'], [row['seconds'] for row in found['rows']]),
                         ('verifications', NOON - 291, [100, 300, 200, None]))

    def test_r16_merges_by_kind_and_escaped_defects_after_the_first_closed_feature(self):
        parts = dict(features=[item('F-1', 'done', sdd=False), item('F-2', 'done', sdd=False)], merges=[
            merge(NOON + 500, C, ['F-1'], branch='fix/b'), merge(NOON + 400, B, ['F-1'], branch='feat/again'), merge(NOON + 300, T2, ['F-2']),
            merge(NOON + 200, A, ['F-1']), merge(NOON + 100, T1, [], branch='fix/a'), merge(NOON + 50, 'd' * 40, [], branch='chore')])
        self.assertEqual(self.one('merges', **parts)['value'], {'feature': 2, 'amendment': 1, 'fix': 2, 'other': 1, 'deduced': 2},
                         'no record says which of the two merges of F-1 closed it')
        found = self.one('escaped', **parts)
        self.assertEqual((found['value'], [row['commit'] for row in found['rows']]), ({'fixes': 1, 'features': 2}, [C]))
        parts['merges'] = parts['merges'][:1]
        self.assertEqual(self.one('escaped', **parts)['value'], None, 'nothing says when the first one was closed')

    def test_r16_the_rhythm_has_the_24_hours_of_this_machine(self):
        found = self.one('rhythm', commits=[{'id': A, 'parents': [], 'at': NOON + 60 * n, 'on': None, 'text': '', 'names': []} for n in (2, 1)]
                         + [{'id': B, 'parents': [], 'at': None, 'on': None, 'text': '', 'names': []}])
        self.assertEqual([row['commits'] for row in found['rows']], [2 if hour == time.localtime(NOON).tm_hour else 0 for hour in range(24)])
        self.assertEqual(found['value'], {'commits': 2})

    def test_r16_the_work_of_the_agents_by_day_most_at_once_and_time_by_type(self):
        def agent(at, name, how='started', kind='worker'):
            return told(at, 'agent ' + how, session=S, id=name, type=kind)
        lines = [agent(NOON, 'a'), agent(NOON + 10, 'b', kind='Explore'), agent(NOON + 50, 'a', 'finished'), agent(NOON + 50, 'c'),
                 agent(NOON + 60, 'b', 'finished', 'Explore'), agent(NOON + 80, 'c', 'finished'), agent(NOON + DAY, 'd')]
        found = self.one('agents', events=lines)
        self.assertEqual(found['value'], {'agents': 4, 'most': 2, 'unended': 1})
        self.assertEqual([row for row in found['rows'] if 'type' in row],
                         [{'type': 'worker', 'agents': 3, 'seconds': 80}, {'type': 'Explore', 'agents': 1, 'seconds': 50}],
                         'one whose end is not recorded adds no time')
        self.assertEqual([row['agents'] for row in found['rows'] if 'day' in row], [3, 1])
        brief = self.one('agents', events=[agent(NOON, 'a'), agent(NOON, 'a', 'finished')])
        self.assertEqual(brief['value'], {'agents': 1, 'most': 1, 'unended': 0}, 'one that began and ended in the same second')

    def test_r16_an_approval_of_no_feature_is_joined_to_nothing(self):
        lines = [told(NOON, 'feature transitioned', **{'from': 'pending', 'to': 'spec_ready'}), told(NOON + 125, 'approval recorded')]
        self.assertEqual([line['feature'] for line in lines], [None, None])
        self.assertEqual(self.one('approval', events=lines)['value'], None)

    def test_r17_the_last_faults_that_a_tool_wrote(self):
        lines = [told(NOON, 'faults finished', tree=T1, caught=1, missed=9), told(NOON + 9, 'faults finished', tree=T2, caught=3, missed=1)]
        found = self.one('faults', events=lines)
        self.assertEqual((found['value'], len(found['rows'])), ({'caught': 3, 'all': 4}, 2))
        found = self.one('faults', events=lines + [told(NOON + 20, 'faults finished', tree=T2, caught=0, missed=0)])
        self.assertEqual((found['value'], len(found['rows'])), ({'caught': 0, 'all': 0}, 2), 'the last run, that had nothing to catch')

    def test_r17_the_requirements_of_closed_features_that_a_log_joins_to_a_test(self):
        found = self.one('requirements', features=[
            item('F-1', 'done', requirements=[1, 2, 3], tested=[1, 3]), item('F-2', 'done', requirements=[1], tested=None),
            item('F-3', 'in_progress', requirements=[1, 2], tested=[]), item('F-4', 'done')])
        self.assertEqual((found['value'], found['record']), ({'tested': 2, 'all': 4, 'unread': 1}, 'specs'))
        self.assertEqual(found['rows'], [{'feature': 'F-1', 'all': 3, 'tested': 2, 'missing': [2]}, {'feature': 'F-2', 'all': 1, 'tested': None, 'missing': []}])


class TestTimeTests(MeasureTest):
    def test_r17_the_time_of_each_suite_and_the_ten_slowest_of_its_last_run(self):
        slow = [('t{}'.format(n), 1) for n in range(8)]
        found = self.one('test_time', tests=[tests(NOON, slowest=[('old', 90)], seconds=100), tests(NOON + 10, seconds=20, slowest=slow),
                                             tests(NOON + 10, suite='web', seconds=20, slowest=[('w', 5)] + slow[:2])])
        self.assertEqual((found['value']['seconds'], found['value']['slowest'], found['value']['suites'], found['since']), (40, 14, 2, NOON))
        self.assertEqual([row['seconds'] for row in found['rows'] if 'at' in row], [100, 20, 20])
        self.assertEqual([(row['suite'], row['test']) for row in found['rows'] if 'test' in row][0], ('web', 'w'))
        self.assertEqual(len([row for row in found['rows'] if 'test' in row]), 10)

    def test_r17_a_test_with_two_results_on_the_same_code_is_unstable(self):
        found = self.one('unstable', tests=[tests(NOON, failures=['a', 'b']), tests(NOON + 10, failures=['b']), tests(NOON + 20, failures=['a', 'b'])])
        self.assertEqual((found['value'], found['rows']), ({'tests': 1, 'compared': 1}, [
            {'suite': 'unit', 'test': 'a', 'failed': 2, 'passed': 1, 'at': NOON + 20}]))

    def test_r9_r17_runs_that_only_look_like_the_same_make_no_unstable_test(self):
        many = ['t{}'.format(n) for n in range(50)]
        for why, runs in (('uncommitted changes', [tests(NOON, tree=None, failures=['a']), tests(NOON + 1, tree=None)]),
                          ('other code', [tests(NOON, failures=['a']), tests(NOON + 1, tree=T2)]),
                          ('other suite', [tests(NOON, failures=['a']), tests(NOON + 1, suite='web')]),
                          ('a part of the suite', [tests(NOON, failures=['a']), tests(NOON + 1, total=4)]),
                          ('others skipped', [tests(NOON, failures=['a']), tests(NOON + 1, skipped=1)]),
                          ('names cut', [tests(NOON, failures=['a'] + many[:49], failed=60, total=90), tests(NOON + 1, failures=many, failed=60, total=90)])):
            self.assertEqual(self.one('unstable', tests=runs)['rows'], [], why)
        self.assertEqual(self.one('unstable', tests=runs[:1])['value'], None, 'one run compares with none')


if __name__ == '__main__':
    main()
