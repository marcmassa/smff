"""Where each feature is, now and before, and what waits for a person (.agents/lib/panel_model.py), made only from what
`read` gives: the table of stages on small repositories, the sources of a past stage and their order on made-up ones."""
import json
import subprocess
import time
from unittest import TestCase, main

from panel_support import NOON, PanelTest, feature, item, raw, told, where

import git_state  # noqa: E402
import panel_model  # noqa: E402

DAY, A, B, C = 24 * 3600, 'a' * 40, 'b' * 40, 'c' * 40
RUN = {'v': 1, 'at': '2025-12-21T12:00:00Z', 'feature': None, 'agent': 'verify'}


def path(found):
    return [(one['stage'], one['from'], one['to'], one['source']) for one in found]


def merge(at, commit, names, branch='feat/x', first=None):
    return {'commit': commit, 'at': at, 'text': 'Merge', 'tip': commit, 'commits': 1, 'branch': branch, 'first': first,
            'names': names}


def moved(at, key, status, before='pending'):
    return told(at, 'feature transitioned', feature=key, **{'from': before, 'to': status})


class StageTests(PanelTest):
    def test_r8_each_row_of_the_table_of_stages(self):
        self.features(feature(1, 'idea'), feature(2, 'specced'), feature(3, 'ready', 'spec_ready'),
                      feature(4, 'open', 'in_progress'), feature(5, 'bare', 'in_progress'), feature(6, 'closing', 'in_progress'),
                      feature(7, 'queued', 'in_progress'), feature(8, 'running', 'in_progress'), feature(9, 'closed', 'done'),
                      feature(10, 'shipped', 'shipped'), feature(11, 'odd', 'shipped'))
        self.spec('F-2-specced')
        self.spec('F-4-open', 'x  ')
        for name in ('F-6-closing', 'F-7-queued', 'F-8-running'):
            self.spec(name, 'xx ')
        self.start()
        place = git_state.verification_place(self.project)
        tips = {}
        for name in ('queued', 'running', 'shipped'):
            self.git('checkout', '-q', '-b', 'feat/' + name, 'main')
            tips[name] = self.commit('work on ' + name)
        self.git('checkout', '-q', 'main')
        self.git('merge', '-q', '--no-ff', '-m', 'Merge: shipped (F-10)', 'feat/shipped')
        self.write('queue.json', json.dumps([{'commit': tips['queued']}]), place)
        runs = subprocess.Popen(['sleep', '60'])
        self.addCleanup(runs.wait)
        self.addCleanup(runs.kill)
        began = dict(RUN, event='verification started', run='r1', commit=tips['running'], pid=runs.pid,
                     since=git_state.process_start(runs.pid))
        self.write('.git/smff/activity.jsonl', json.dumps(began) + '\n')
        found = panel_model.present(self.read())
        self.assertEqual({key: (one['stage'], one['blocked']) for key, one in found.items()}, {
            'F-1': ('pending', False), 'F-2': ('spec', False), 'F-3': ('approval', False), 'F-4': ('building', False),
            'F-5': ('building', False), 'F-6': ('review', False), 'F-7': ('verification', False),
            'F-8': ('verification', False), 'F-9': ('main', False), 'F-10': ('main', False), 'F-11': (None, False)})

    def test_r8_work_without_a_spec_is_building_and_has_neither_spec_nor_approval(self):
        self.features(feature(1, 'quick', 'in_progress', sdd=False), feature(2, 'later', 'in_progress'))
        self.start()
        raw_ = self.read()
        self.assertEqual([one['stage'] for one in panel_model.present(raw_).values()], ['building', 'building'])
        found = panel_model.moments(raw_)
        self.assertEqual(path(found['F-1']), [('pending', None, None, None), ('building', None, None, None)])
        self.assertEqual([one['stage'] for one in found['F-2']], ['pending', 'spec', 'approval', 'building'])

    def test_r6_the_parts_of_a_made_up_project_are_those_that_read_gives(self):
        self.features(feature(1, 'login'))
        found = self.read()
        self.assertEqual(set(raw()), set(found))
        self.assertEqual(set(item('F-1')), set(found['features'][0]))


class MomentTests(TestCase):
    def test_r8_each_source_and_their_order_log_then_git_then_deduced(self):
        approval = {'by': 'Ana', 'reference': 'meeting of 2025-12-15', 'commit': B, 'at': NOON + 250, 'digest': None}
        lines = [told(NOON + 100, 'spec started', feature='F-1'), moved(NOON + 200, 'F-1', 'spec_ready'),
                 moved(NOON + 300, 'F-1', 'in_progress', 'spec_ready'), handed(NOON + 400, 'F-1', 'done'),
                 moved(NOON + 500, 'F-1', 'done', 'in_progress')]
        commits = [{'id': C, 'parents': [A], 'at': NOON + 450, 'on': 'main', 'text': 'The F-1 review asks for less', 'names': ['F-1']},
                   {'id': C[:-1] + 'd', 'parents': [A], 'at': NOON + 460, 'on': 'main', 'text': 'F-2 review round 1', 'names': ['F-2']}]
        merges = [merge(NOON + 600, A, ['F-1', 'F-2'], first=NOON)]
        found = panel_model.moments(raw(
            events=lines, commits=commits, merges=merges, features=[
                item('F-1', 'done', approval=approval), item('F-2', 'done', approval=approval),
                item('F-3', 'done', approval=dict(approval, commit=None, at=None))]))
        self.assertEqual(path(found['F-1']), [
            ('pending', None, NOON + 100, None), ('spec', NOON + 100, NOON + 200, 'log'), ('approval', NOON + 200, NOON + 300, 'log'),
            ('building', NOON + 300, NOON + 400, 'log'), ('review', NOON + 400, NOON + 500, 'log'), ('main', NOON + 500, None, 'log')])
        self.assertEqual(path(found['F-2']), [
            ('pending', None, NOON, None), ('spec', NOON, None, 'git'), ('approval', None, NOON + 250, None),
            ('building', NOON + 250, NOON + 460, 'git'), ('review', NOON + 460, NOON + 600, 'deduced'), ('main', NOON + 600, None, 'git')])
        fifteenth = int(time.mktime((2025, 12, 15, 0, 0, 0, 0, 0, -1)))  # the page shows the day of this machine
        self.assertEqual(path(found['F-3']), [
            ('pending', None, None, None), ('spec', None, None, None), ('approval', None, fifteenth, None),
            ('building', fifteenth, None, 'deduced'), ('review', None, None, None), ('main', None, None, None)])

    def test_r9_a_gap_stays_not_recorded_and_a_stage_before_the_records_is_not_placed(self):
        found = panel_model.moments(raw(features=[item('F-1', 'done', sdd=False, approval={
            'by': None, 'reference': None, 'commit': A, 'at': NOON, 'digest': None})], merges=[merge(NOON + DAY, B, ['F-1'])]))
        self.assertEqual(path(found['F-1']), [('pending', None, NOON, None), ('building', NOON, None, 'git'),
                                              ('review', None, NOON + DAY, None), ('main', NOON + DAY, None, 'git')])
        self.assertEqual([where(found['F-1'], at) for at in (NOON - 1, NOON, NOON + 5, NOON + DAY, NOON + 2 * DAY)], [
            (None, None), ('building', 'git'), (None, None), ('main', 'git'), ('main', 'git')])

    def test_r9_a_merge_or_a_commit_without_a_time_places_nothing(self):
        approval = {'by': None, 'reference': None, 'commit': A, 'at': NOON, 'digest': None}
        found = raw(features=[item('F-1', 'done', approval=approval)], merges=[merge(None, B, ['F-1'])], commits=[
            {'id': B, 'parents': [A], 'at': None, 'on': 'main', 'text': 'F-1 review', 'names': ['F-1']}])
        self.assertEqual(path(panel_model.moments(found)['F-1'])[-3:],
                         [('building', NOON, None, 'git'), ('review', None, None, None), ('main', None, None, None)])
        self.assertEqual([one['event'] for one in panel_model.timeline(found)], ['approval recorded'])

    def test_r9_a_branch_that_seems_to_begin_after_its_merge_has_no_beginning(self):
        found = raw(features=[item('F-1', 'done', sdd=False)], merges=[merge(NOON, B, ['F-1'], first=NOON + 60)])
        self.assertEqual([one['from'] for one in panel_model.moments(found)['F-1']], [None, None, None, NOON])

    def test_r8_the_path_ends_where_the_feature_is_also_when_it_says_it_needs_no_spec_and_has_one(self):
        found = panel_model.moments(raw(features=[item('F-1', sdd=False, spec='specs/F-1'), item('F-2', 'spec_ready', sdd=False)]))
        self.assertEqual([[one['stage'] for one in found[key]][-1] for key in ('F-1', 'F-2')], ['spec', 'approval'])

    def test_r8_an_amendment_after_closing_leaves_the_feature_where_it_was(self):
        merges = [merge(NOON + 3 * DAY, C, ['F-1'], branch='fix/crash'), merge(NOON + 2 * DAY, B, ['F-1'], branch='feat/x-again'),
                  merge(NOON + DAY, A, ['F-1']), merge(NOON + DAY - 60, 'd' * 40, [], branch='chore'),
                  merge(NOON + 30, 'e' * 40, ['F-2'])]
        found = raw(merges=merges, features=[item('F-1', 'done', sdd=False), item('F-2', 'in_progress', sdd=False)],
                    events=[moved(NOON + DAY - 10, 'F-1', 'done', 'in_progress')])
        self.assertEqual(path(panel_model.moments(found)['F-1'])[-1], ('main', NOON + DAY - 10, None, 'log'))
        self.assertEqual([(one['commit'][0], one['kind']) for one in panel_model.timeline(found) if one['event'] == 'merge'],
                         [('e', 'feature'), ('d', 'other'), ('a', 'feature'), ('b', 'amendment'), ('c', 'fix')])
        self.assertEqual(path(panel_model.moments(found)['F-2'])[-1], ('building', None, None, None),
                         'a merge of a feature at work does not place it in main')

    def test_r8_the_log_takes_a_feature_back_and_a_stage_is_placed_by_where_the_records_say_it_was(self):
        lines = [moved(NOON, 'F-1', 'in_progress', 'spec_ready'), handed(NOON + 100, 'F-1', 'done'),
                 told(NOON + 150, 'review started', feature='F-1'), handed(NOON + 200, 'F-1', 'checks_failed'),
                 moved(NOON + 300, 'F-1', 'done', 'in_progress'), moved(NOON + 400, 'F-1', 'in_progress', 'done')]
        found = panel_model.moments(raw(events=lines, features=[item('F-1', 'in_progress', phases=[
            {'title': 'P', 'tasks': 1, 'done': 0, 'open': 1, 'closing': 0}])]))['F-1']
        self.assertEqual([(one['stage'], one['from']) for one in found][-5:], [
            ('building', NOON), ('review', NOON + 100), ('building', NOON + 200), ('main', NOON + 300), ('building', NOON + 400)])
        self.assertEqual(where(found, NOON + 250), ('building', 'log'))

    def test_r8_a_verification_places_its_feature_by_the_branch_of_its_commit(self):
        lines = [moved(NOON, 'F-1', 'in_progress', 'spec_ready'),
                 told(NOON + 100, 'verification started', run='r1', commit=B), told(NOON + 200, 'verification finished', run='r1', commit=B, result='fail')]
        found = panel_model.moments(raw(events=lines, features=[item('F-1', 'in_progress')],
                                        commits=[{'id': B, 'parents': [A], 'at': NOON, 'on': 'feat/one', 'text': 'x', 'names': []}],
                                        branches=[{'name': 'feat/one', 'tip': B, 'at': NOON, 'commits': 1, 'first': NOON, 'feature': 'F-1'}]))
        self.assertEqual([(one['stage'], one['from']) for one in found['F-1']][-3:],
                         [('verification', NOON + 100), ('review', NOON + 200), ('building', None)])


class WaitingTests(TestCase):
    def test_r6_specs_without_approval_blocked_features_and_a_last_verification_that_failed_wait(self):
        features = [item('F-1', 'spec_ready'), item('F-2', 'blocked', blocked_from='in_progress', phases=[]),
                    item('F-3', 'blocked'), item('F-4', 'in_progress')]
        results = [{'commit': A, 'branch': 'feat/four', 'result': 'fail', 'from': NOON, 'to': NOON + 60, 'tree': None},
                   {'commit': B, 'branch': 'main', 'result': 'fail', 'from': NOON, 'to': NOON + 70, 'tree': None},
                   {'commit': C, 'branch': 'main', 'result': 'pass', 'from': NOON + 80, 'to': NOON + 90, 'tree': None},
                   {'commit': 'd' * 40, 'branch': 'gone', 'result': 'fail', 'from': NOON, 'to': NOON + 95, 'tree': None}]
        branches = [{'name': name, 'tip': A, 'at': NOON, 'commits': 1, 'first': NOON, 'feature': feature}
                    for name, feature in (('main', None), ('feat/four', 'F-4'))]
        found = raw(features=features, events=[moved(NOON + 10, 'F-1', 'spec_ready'), moved(NOON + 20, 'F-2', 'blocked', 'in_progress')],
                    verifications={'results': results, 'open': [], 'queued': [], 'merging': []}, branches=branches)
        self.assertEqual([(one['kind'], one['feature'], one['since'], one['source']) for one in panel_model.waiting(found)], [
            ('approval', 'F-1', NOON + 10, 'log'), ('blocked', 'F-2', NOON + 20, 'log'), ('blocked', 'F-3', None, None),
            ('verification', 'F-4', NOON + 60, 'verifications'), ('verification', None, NOON + 95, 'verifications')], 'the last of all, of no branch')
        stages = panel_model.present(found)
        self.assertEqual([(stages[key]['stage'], stages[key]['blocked']) for key in ('F-2', 'F-3')],
                         [('building', True), (None, True)], 'one blocked by hand has no origin: its stage is not known')

    def test_r6_a_spec_that_somebody_approved_and_that_has_not_begun_does_not_wait(self):
        approved = {'by': 'Ana', 'reference': 'yes', 'commit': None, 'at': None, 'digest': None}
        found = raw(features=[item('F-1', 'spec_ready', approval=approved), item('F-2', 'spec_ready')])
        self.assertEqual([one['feature'] for one in panel_model.waiting(found)], ['F-2'])

    def test_r15_an_interrupted_verification_is_said_and_leaves_its_feature_in_review(self):
        opened = [{'run': run, 'commit': A, 'branch': 'feat/one', 'from': NOON + number, 'pid': 7, 'since': NOON, 'alive': alive}
                  for number, (run, alive) in enumerate((('gone', False), ('mute', None)))]
        found = raw(features=[item('F-1', 'in_progress', phases=[{'title': 'P', 'tasks': 2, 'done': 1, 'open': 0, 'closing': 1}])],
                    verifications={'results': [], 'open': opened, 'queued': [], 'merging': []},
                    branches=[{'name': 'feat/one', 'tip': A, 'at': NOON, 'commits': 1, 'first': NOON, 'feature': 'F-1'}])
        self.assertEqual(panel_model.present(found)['F-1']['stage'], 'review')
        said = panel_model.overview(found, now=NOON + 600)['verification']
        self.assertEqual(([one['run'] for one in said['interrupted']], [one['run'] for one in said['unknown']], said['running']),
                         (['gone'], ['mute'], []))
        found['verifications']['open'][1]['alive'] = True
        self.assertEqual(panel_model.present(found)['F-1']['stage'], 'verification')
        said = panel_model.overview(found, now=NOON + 600)['verification']
        self.assertEqual([(one['run'], one['feature'], one['seconds']) for one in said['running']], [('mute', 'F-1', 599)])


class OverviewTests(PanelTest):
    def test_r6_each_project_says_its_stages_blocked_verification_last_commit_uncommitted_and_commits_of_14_days(self):
        self.features(feature(1, 'a'), feature(2, 'b', 'blocked', blocked_from='spec_ready'), feature(3, 'c', 'done'))
        self.start()
        for number in range(3):
            self.commit('more {}'.format(number))
        last = self.commit('the last one')
        self.write('loose.txt', 'x')
        found = self.read()
        found['commits'][-1]['at'] = self.clock - 20 * DAY
        found['verifications']['results'] = [{'commit': last, 'branch': 'main', 'result': 'pass', 'from': NOON, 'to': NOON + 9, 'tree': None}]
        said = panel_model.overview(found, now=self.clock + 60)
        self.assertEqual(said['stages'], {'pending': 1, 'spec': 0, 'approval': 1, 'building': 0, 'review': 0, 'verification': 0,
                                          'main': 1, 'unknown': 0})
        self.assertEqual((said['blocked'], said['verification']['last']['result'], said['commit']['id'], said['commit']['text']),
                         (1, 'pass', last, 'the last one'))
        self.assertEqual((said['uncommitted'], sum(said['commits']), len(said['commits']), said['commits'][-1]), (1, 4, 14, 4))
        found['worktrees'][0]['uncommitted'] = None
        self.assertEqual(panel_model.overview(found, now=self.clock)['uncommitted'], None, 'one worktree not known')
        self.assertEqual(panel_model.overview(raw(git=False), now=NOON)['commits'], None)


def handed(at, key, result):
    return told(at, 'phase checked', feature=key, phase=1, phases=1, result=result)


if __name__ == '__main__':
    main()
