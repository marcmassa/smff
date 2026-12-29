"""What the panel says when the records are not enough or do not agree: verifications of branches that were merged, amended or
lost, on small repositories; and the path of a feature with several merges and a log that starts late, on a table of cases."""
import json
import os
import time
from unittest import TestCase, main, mock

from panel_support import NOON, PanelTest, feature, item, raw, told

import activity  # noqa: E402
import git_state  # noqa: E402
import panel_git  # noqa: E402
import panel_measures  # noqa: E402
import panel_model  # noqa: E402

DAY, A, S = 86400, 'a' * 40, 's' * 12


def measure(found, name):
    return next(one for one in panel_measures.measures(found, NOON + 99 * DAY) if one['id'] == name)


def iso(at):
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(at))


class BranchTests(PanelTest):
    """The clock of the verifications is the one of the commits."""

    def setUp(self):
        super().setUp()
        self.ran = []

    def verified(self, commit, result, record=True):
        """One of ours: our record keeps the last one of each commit, and the log each one."""
        self.clock += 60
        self.ran.append((commit, result, self.clock))
        self.write('verified.json', json.dumps({one: {'result': said, 'started': iso(at - 30), 'finished': iso(at)} for one, said, at in self.ran if record}),
                   git_state.verification_place(self.project))
        self.write('.git/smff/activity.jsonl', ''.join(json.dumps(dict(
            v=1, at=iso(at), event='verification finished', feature=None, agent='verify', run=str(at), commit=one, result=said, seconds=30)) + '\n'
            for one, said, at in self.ran))

    def branch(self, name, start='main'):
        self.git('checkout', '-q', '-b', name, start)

    def merge(self, name):
        self.git('checkout', '-q', 'main')
        self.git('merge', '-q', '--no-ff', '-m', "Merge branch '{}'".format(name), name)
        return self.git('rev-parse', 'HEAD')

    def test_r16_r9_right_the_first_time_is_of_each_branch_also_once_it_is_merged(self):
        self.features(*[feature(n, 'f{}'.format(n), 'done') for n in range(1, 6)])
        self.start()
        for n in range(1, 6):
            self.branch('feat/f{}'.format(n))
            self.verified(self.commit('one'), 'fail')
            self.verified(self.commit('two'), 'pass')
            self.merge('feat/f{}'.format(n))
        found = self.read()
        value = measure(found, 'verification')['value']
        self.assertEqual((value['first'], value['branches'], value['unknown']), (0, 5, 0))
        self.assertEqual([one['features'] for one in panel_model.timeline(found) if one['event'] == 'verification'],
                         [['F-{}'.format(n)] for n in range(1, 6) for _ in 'ab'], 'and each one keeps its feature')
        self.assertEqual({row['branch'] for row in measure(found, 'verification')['rows']}, {'feat/f{}'.format(n) for n in range(1, 6)})

    def test_r16_a_failure_before_a_pass_of_the_same_commit_is_not_right_the_first_time(self):
        self.start()
        for name in ('feat/same', 'feat/good'):
            self.branch(name)
            tip = self.commit(name)
            for result in ('fail', 'pass') if name == 'feat/same' else ('pass',):
                self.verified(tip, result)
            self.git('checkout', '-q', 'main')
        value = measure(self.read(), 'verification')['value']
        self.assertEqual((value['first'], value['branches'], value['passed'], value['failed']), (1, 2, 2, 1))

    def test_r16_r6_a_candidate_of_a_merge_that_failed_and_was_lost_counts_for_its_branch_and_waits(self):
        self.features(feature(1, 'shop', 'in_progress'))
        self.start()
        self.branch('feat/F-1-shop')
        self.commit('work')
        self.git('checkout', '-q', '--detach', 'main')
        self.git('merge', '-q', '--no-ff', '-m', "Merge branch 'feat/F-1-shop'", 'feat/F-1-shop')
        self.verified(self.git('rev-parse', 'HEAD'), 'fail')
        self.git('checkout', '-q', 'main')
        [waits] = panel_model.waiting(self.read())
        self.assertEqual((waits['kind'], waits['feature'], waits['branch']), ('verification', 'F-1', 'feat/F-1-shop'))
        self.git('checkout', '-q', 'feat/F-1-shop')
        self.verified(self.commit('mended'), 'pass')
        self.assertEqual(panel_model.waiting(self.read()), [], 'a later one of its branch passed')
        self.merge('feat/F-1-shop')
        value = measure(self.read(), 'verification')['value']
        self.assertEqual((value['first'], value['branches'], value['unknown']), (0, 1, 0))

    def test_r6_a_failed_verification_still_waits_after_its_commit_was_amended(self):
        self.features(feature(1, 'shop', 'in_progress'))
        self.start()
        self.branch('feat/F-1-shop')
        lost = self.commit('work')
        self.verified(lost, 'fail')
        self.assertEqual([one['feature'] for one in panel_model.waiting(self.read())], ['F-1'])
        self.git('commit', '-q', '--amend', '--allow-empty', '-m', 'work again')
        found = self.read()
        [waits] = panel_model.waiting(found)
        self.assertEqual((waits['kind'], waits['commit'], waits['branch'], waits['feature']), ('verification', lost, None, None))
        self.assertEqual((measure(found, 'verification')['value']['branches'], measure(found, 'verification')['value']['unknown']), (0, 1),
                         'nobody knows of which branch it was')

    def test_r8_r9_a_spec_that_was_merged_first_does_not_take_its_feature_to_the_main_line(self):
        approved = {'reviewer': 'Ana', 'spec_digest': 'a' * 64}
        self.features(feature(1, 'shop', 'spec_ready'))
        self.start()
        self.branch('spec/F-1-shop')
        self.commit('spec')
        self.merge('spec/F-1-shop')
        self.features(feature(1, 'shop', 'in_progress', spec_approval=approved))
        self.commit('approve')
        asked = self.clock - 60
        self.branch('feat/F-1-shop')
        self.clock += 20 * DAY
        self.features(feature(1, 'shop', 'done', spec_approval=approved))
        self.commit('done')
        self.merge('feat/F-1-shop')
        found = self.read()
        path = {one['stage']: (one['from'], one['source']) for one in panel_model.moments(found)['F-1']}
        self.assertEqual((path['building'], path['main']), ((asked, 'git'), (self.clock - 60, 'git')))
        self.assertEqual([(one['kind'], one['closes']) for one in panel_model.timeline(found) if one['event'] == 'merge'],
                         [('feature', False), ('feature', True)])

    def test_r9_a_history_that_cannot_be_read_is_not_zero_commits(self):
        self.features(feature(1, 'shop', 'in_progress', spec_approval={'reviewer': 'Ana', 'spec_digest': 'a' * 64}))
        self.start()
        late = mock.Mock(side_effect=TimeoutError('git log took more than 20 seconds'))
        with mock.patch.object(panel_git, '_approvals', late):
            found = self.read()
        self.assertEqual((self.codes(found), len(found['commits']), found['retry']), (['approvals'], 1, True), 'only the approvals are missing')
        panel_git._READ.clear()
        with mock.patch.object(panel_git, '_history', late):
            found = self.read()
        self.assertEqual((self.codes(found), panel_model.overview(found)['commits']), (['history'], None))

    def test_r5_r9_two_projects_of_one_repository_take_only_their_own_lines_of_its_log(self):
        whole = self.root / 'mono'
        for name in 'ab':
            self.manifest(whole / name)
            self.features(feature(1, 'x'), folder=whole / name)
        self.git('init', '-q', '-b', 'main', folder=whole)
        self.commit('start', folder=whole)
        for event in ('spec started', 'approval recorded'):
            activity.receive(whole / 'b', event, None, {'feature': 'F-1'})
        activity.receive(whole / 'b', 'tests finished', None, {'suite': 'unit', 'tests': 1})
        found = [self.read(whole / name) for name in 'ab']
        self.assertEqual([(len(one['events']), len(one['tests'])) for one in found], [(0, 0), (2, 1)])

    def test_r9_a_history_that_was_cut_does_not_say_when_a_branch_began(self):
        self.start()
        self.branch('feat/x')
        for name in ('one', 'two', 'three'):
            self.commit(name)
        copy = self.root / 'copy'
        self.git('clone', '-q', '--depth', '2', '--no-single-branch', self.project.as_uri(), copy)
        self.git('branch', 'main', 'origin/main', folder=copy)
        self.manifest(copy)
        found = self.read(copy)
        self.assertEqual((found['cut'], {one['name']: one['first'] for one in found['branches']}['feat/x']), (True, None))


def merged(day, branch='feat/x', first=0):
    commit = '{:040x}'.format(day * 100 + len(branch))
    return {'commit': commit, 'at': NOON + day * DAY, 'text': "Merge branch '{}'".format(branch), 'tip': commit[::-1], 'commits': 1, 'branch': branch,
            'first': None if first is None else NOON + first * DAY, 'names': ['F-1']}


def moved(day, status, before):
    return told(NOON + day * DAY, 'feature transitioned', feature='F-1', **{'from': before, 'to': status})


def check(day, result='build'):
    return told(NOON + day * DAY, 'phase checked', feature='F-1', phase=1, phases=2, result=result)


# What happened: the status now, the day of the approval in git, the merges and the log. What is said: when it was being built and when
# it got to main, each as (day, source); the kinds of the merges; and the days of the time to main, or None when it is not known.
CASES = {
    'the spec first, and no log': (
        ('done', 2, [merged(1, 'spec/x'), merged(20, first=3)], []), ((2, 'git'), (20, 'git'), ['feature', 'feature'], 17)),
    'a merge before the approval is not the one': (
        ('done', 2, [merged(1, 'docs/x'), merged(20, first=3)], []), ((2, 'git'), (20, 'git'), ['feature', 'feature'], 17)),
    'several merges, and nothing says which': (
        ('done', 0, [merged(5, first=1), merged(9, 'feat/more', 6)], []), ((0, 'git'), (5, 'deduced'), ['feature', 'amendment'], None)),
    'the log says which, and the next one is an amendment': (
        ('done', 0, [merged(5, first=1), merged(9, 'feat/more', 6), merged(12, 'feat/again', 11)],
         [moved(1, 'in_progress', 'spec_ready'), moved(8, 'done', 'in_progress')]),
        ((1, 'log'), (8, 'log'), ['feature', 'feature', 'amendment'], 3)),
    'the log begins late, with a sign of being there': (
        ('in_progress', 0, [], [check(10)]), ((0, 'git'), None, [], None)),
    'the log begins with the change itself': (
        ('in_progress', 0, [], [moved(3, 'in_progress', 'spec_ready')]), ((3, 'log'), None, [], None)),
    'the log was cut while it was at work': (
        ('done', 0, [merged(12, first=1)], [check(10), moved(11, 'done', 'in_progress')]), ((0, 'git'), (11, 'log'), ['feature'], 11)),
    'a part is merged while the log has it at work': (
        ('done', 0, [merged(4, 'feat/part', 1), merged(12, first=5)], [check(2), check(10, 'done')]),
        ((0, 'git'), (12, 'git'), ['feature', 'feature'], 7)),
    'it is still at work after a merge': (
        ('in_progress', 0, [merged(4, 'feat/part', 1)], []), ((0, 'git'), None, ['feature'], None)),
    'a merge without a beginning': (
        ('done', 0, [merged(4, first=None)], []), ((0, 'git'), (4, 'git'), ['feature'], None)),
}


class PathTests(TestCase):
    def test_r8_r9_r16_the_path_of_a_feature_with_several_merges_and_a_log_that_is_not_whole(self):
        for name, ((status, asked, merges, log), expected) in CASES.items():
            approval = {'by': 'Ana', 'reference': 'yes', 'commit': A, 'at': NOON + asked * DAY, 'digest': None}
            found = raw(features=[item('F-1', status, approval=approval)], merges=merges[::-1], events=log)
            path = {one['stage']: one for one in panel_model.moments(found)['F-1']}
            built, closed = [path.get(stage) and ((path[stage]['from'] - NOON) / DAY, path[stage]['source']) for stage in ('building', 'main')]
            lead = measure(found, 'lead')
            kinds = [one['kind'] for one in panel_model.timeline(found) if one['event'] == 'merge']
            days = lead['value'] and lead['value']['seconds'] / DAY
            self.assertEqual((built, closed, kinds, days), expected, name)
            if name.startswith('several'):
                self.assertEqual([one.get('source') for one in panel_model.timeline(found) if one['event'] == 'merge'], ['deduced'] * 2)
                self.assertEqual(measure(found, 'merges')['value']['deduced'], 2)

    def test_r16_a_time_to_main_that_is_not_known_is_counted_apart(self):
        found = raw(features=[item('F-1', 'done'), item('F-2', 'done')], merges=[
            dict(merged(9, first=2), names=['F-2']), merged(5, 'feat/more', 1), merged(4, first=0)])
        self.assertEqual(measure(found, 'lead')['value'], {'seconds': 7 * DAY, 'merges': 1, 'unknown': 1})

    def test_r8_r9_the_day_of_an_approval_is_that_day_on_the_clock_of_the_page(self):
        self.addCleanup(time.tzset)
        for zone in ('America/New_York', 'Asia/Tokyo'):
            with mock.patch.dict(os.environ, {'TZ': zone}):
                time.tzset()
                found = raw(features=[item('F-1', 'in_progress', approval={'by': 'Ana', 'reference': 'approved on 2025-12-15', 'commit': None, 'at': None, 'digest': None})])
                [at] = [one['from'] for one in panel_model.moments(found)['F-1'] if one['stage'] == 'building']
                self.assertEqual(time.strftime('%Y-%m-%d %H:%M', time.localtime(at)), '2025-12-15 00:00', zone)

    def test_r6_a_commit_whose_clock_is_far_off_is_in_none_of_the_14_days(self):
        def commit(day):
            return {'id': str(day), 'parents': [], 'at': NOON + day * DAY, 'on': 'main', 'text': '', 'names': []}
        found = panel_model.overview(raw(commits=[commit(day) for day in (400, 10 ** 10, 0, -1, -13, -14, -5000)]), now=NOON)
        self.assertEqual(found['commits'], [1] + [0] * 11 + [1, 1])


if __name__ == '__main__':
    main()
