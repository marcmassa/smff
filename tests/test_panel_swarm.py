"""The swarm of a day (.agents/lib/panel_swarm.py): the sessions and the sub-agents of a project as its log tells them,
when each one works, and the feature that a record joins to a sub-agent. Made from what `read` gives, as the model is."""
import time
from unittest import TestCase, main

from panel_support import NOON, ROOT, item, raw, told

import panel_measures  # noqa: E402
import panel_model  # noqa: E402
import panel_swarm  # noqa: E402

HOUR, MINUTE = 3600, 60
S, OTHER = 'aaaaaaaaaaaa', 'bbbbbbbbbbbb'


def day(at):
    return time.strftime('%Y-%m-%d', time.localtime(at))


def started(at, agent, session=S, kind='helper', **more):
    return told(at, 'agent started', session=session, id=agent, type=kind, **more)


def finished(at, agent, session=S, kind='helper'):
    return told(at, 'agent finished', session=session, id=agent, type=kind)


def handed(at, feature, phase=2, result='build'):
    return told(at, 'phase checked', feature=feature, phase=phase, phases=5, result=result)


class SwarmTest(TestCase):
    def swarm(self, *lines, now=NOON + HOUR, on=None, features=('F-1', 'F-2')):
        found = panel_swarm.swarm(raw(events=list(lines), features=[item(key) for key in features]), on or day(now), now)
        return [one for one in found if one['kind'] == 'agent'], [one for one in found if one['kind'] == 'session']

    def agent(self, *lines, **more):
        agents, _ = self.swarm(*lines, **more)
        self.assertEqual(len(agents), 1, agents)
        return agents[0]


class AgentTests(SwarmTest):
    def test_r14_without_a_record_the_role_says_what_an_agent_does_and_no_word_inside_another(self):
        roles = {'build': ('implementer', 'backend-implementer', 'frontend_implementer', 'implementer-2', 'implementer-agent', 'team:Implementer', 'AppDeveloper', 'QACoder', 'builder',
                           'worker', 'build', 'implementer-backend'),
                 'review': ('reviewer', 'code-reviewer', 'codeReviewer', 'pr-review-toolkit:code-reviewer', 'build-reviewer', 'security-review', 'auditor', 'reviewer-security', 'implementer-reviewer'),
                 None: ('general-purpose', 'Explore', 'Plan', 'explorer', 'default', 'claude', 'architect-qa', 'harness', 'spec-author', 'templates', 'agent-template', 'previewer', 'rebuilder',
                        'web-worker-expert', 'review-planner', 'reviewer-picker', 'reviewer:notes', 'reviewers-guide', 'builder-tools:writer', 'developer-docs-writer', 'review-notes', 'build-planner', 'código', '-', None)}
        for work, names in roles.items():
            for name in names:
                with self.subTest(role=name):
                    self.assertEqual(self.agent(started(NOON, 'a', kind=name))['work'], work)

    def test_r14_every_role_that_smff_installs_is_known_or_does_another_task(self):
        found = {path.name: self.agent(started(NOON, 'a', kind=path.name))['work'] for path in (ROOT / '.agents/subagents').iterdir() if path.is_dir()}
        self.assertEqual({name: work for name, work in found.items() if work}, {'implementer': 'build', 'reviewer': 'review'})

    def test_r14_what_the_log_says_wins_over_the_role_and_the_role_joins_nothing(self):
        for result, kind, work in (('build', 'reviewer', 'build'), ('checks_failed', 'implementer', 'fix')):
            self.assertEqual(self.agent(handed(NOON, 'F-1', result=result), started(NOON + 9, 'a', kind=kind))['work'], work)
        one = self.agent(started(NOON, 'a', kind='implementer', feature='F-2'))
        self.assertEqual((one['feature'], one['source'], one['phase'], one['work']), ('F-2', 'log', None, 'build'))
        review = told(NOON + 60, 'review started', feature='F-1')
        first, second = self.swarm(started(NOON, 'a', kind='reviewer', feature='F-1'), review, started(NOON + 90, 'b', kind='reviewer'))[0]
        self.assertEqual((second['feature'], second['source']), ('F-1', 'deduced'), 'the brief is of the second one, whatever the role of the first')

    def test_r14_each_sub_agent_is_joined_to_its_session_also_when_another_sub_agent_started_it(self):
        agents, sessions = self.swarm(told(NOON, 'session started', session=S), started(NOON + 60, 'a1', kind='Explore'),
                                      started(NOON + 120, 'a2'), finished(NOON + 900, 'a2'), finished(NOON + 960, 'a1', kind='Explore'))
        self.assertEqual([(a['session'], a['id'], a['type'], a['from'], a['to'], a['ended'], a['working']) for a in agents],
                         [(S, 'a1', 'Explore', NOON + 60, NOON + 960, 'log', False), (S, 'a2', 'helper', NOON + 120, NOON + 900, 'log', False)])
        self.assertEqual([(s['session'], s['from'], s['to'], s['started']) for s in sessions], [(S, NOON, None, True)])

    def test_r14_a_sub_agent_without_an_end_leaves_with_its_session_or_after_12_hours(self):
        start = started(NOON, 'a1')
        ended = self.agent(told(NOON - 60, 'session started', session=S), start, told(NOON + 600, 'session finished', session=S))
        self.assertEqual((ended['to'], ended['ended'], ended['working']), (NOON + 600, 'session', False))
        late = self.agent(start, now=NOON + 13 * HOUR)
        self.assertEqual((late['to'], late['ended'], late['working']), (NOON + 12 * HOUR, 'limit', False))
        working = self.agent(start, now=NOON + HOUR)
        self.assertEqual((working['to'], working['ended'], working['working']), (None, None, True))
        resumed = self.agent(told(NOON - 60, 'session started', session=S), start, told(NOON + 600, 'session finished', session=S),
                             told(NOON + 900, 'session started', session=S), now=NOON + HOUR)
        self.assertEqual((resumed['to'], resumed['working']), (NOON + 600, False), 'a resumed session does not bring it back')

    def test_r14_the_last_end_counts_more_work_starts_again_and_an_end_without_a_start_is_no_agent(self):
        agents, _ = self.swarm(started(NOON, 'a1'), started(NOON + 5, 'a1'), finished(NOON + 10, 'a1'), finished(NOON + 50, 'a1'),
                               started(NOON + 100, 'a1'), finished(NOON + 120, 'a1'), finished(NOON + 130, 'helper', kind='claude'))
        self.assertEqual([(a['id'], a['from'], a['to']) for a in agents], [('a1', NOON, NOON + 50), ('a1', NOON + 100, NOON + 120)])

    def test_r14_the_feature_written_in_its_event_is_taken_from_the_log(self):
        found = self.agent(handed(NOON - 60, 'F-2'), started(NOON, 'a1', feature='F-1'))
        self.assertEqual((found['feature'], found['source'], found['phase']), ('F-1', 'log', None))

    def test_r14_a_phase_handed_out_in_the_5_minutes_before_joins_the_first_sub_agent_that_starts_as_deduced(self):
        agents, _ = self.swarm(handed(NOON, 'F-1', phase=3), started(NOON + 60, 'worker'), started(NOON + 120, 'explorer'),
                               handed(NOON + 1000, 'F-2'), started(NOON + 1000 + 301, 'late'))
        self.assertEqual([(a['id'], a['feature'], a['phase'], a['work'], a['source']) for a in agents], [
            ('worker', 'F-1', 3, 'build', 'deduced'), ('explorer', None, None, None, None), ('late', None, None, None, None)])

    def test_r9_two_hand_outs_in_the_5_minutes_before_join_no_sub_agent(self):
        found = self.agent(handed(NOON, 'F-1'), handed(NOON + 10, 'F-2'), started(NOON + 30, 'a1'))
        self.assertEqual((found['feature'], found['source']), (None, None))

    def test_r14_a_fix_and_a_review_are_handed_out_and_the_end_of_the_phases_is_not(self):
        agents, _ = self.swarm(handed(NOON, 'F-1', phase=2, result='checks_failed'), started(NOON + 10, 'fixer'),
                               told(NOON + 1000, 'review started', feature='F-2'), started(NOON + 1010, 'reviewer'),
                               handed(NOON + 2000, 'F-1', phase=5, result='done'), started(NOON + 2010, 'other'))
        self.assertEqual([(a['feature'], a['phase'], a['work']) for a in agents],
                         [('F-1', 2, 'fix'), ('F-2', None, 'review'), (None, None, None)])

    def test_r14_r16_r24_a_builder_that_asks_for_its_own_brief_does_not_hand_the_phase_out_again(self):
        lines = [started(NOON, 'step'), handed(NOON + 5, 'F-1'), finished(NOON + 8, 'step'), started(NOON + 10, 'builder'),
                 handed(NOON + 12, 'F-1'), started(NOON + 20, 'inner', kind='Explore'), finished(NOON + 30, 'inner'), finished(NOON + 600, 'builder'),
                 started(NOON + 610, 'step 2'), handed(NOON + 615, 'F-1', result='checks_failed'), finished(NOON + 618, 'step 2'),
                 started(NOON + 620, 'fixer'), handed(NOON + 622, 'F-1', result='checks_failed'), started(NOON + 630, 'other')]
        work = {one['id']: (one['work'], one['source']) for one in self.swarm(*lines)[0]}
        self.assertEqual(work, {'step': (None, None), 'builder': ('build', 'deduced'), 'inner': (None, None), 'step 2': (None, None),
                                'fixer': ('fix', 'deduced'), 'other': (None, None)})
        [rounds] = [one for one in panel_measures.measures(raw(events=lines, features=[item('F-1')])) if one['id'] == 'rounds']
        self.assertEqual(rounds['value']['repeated'], 1, 'its phase failed once')
        lines += [handed(NOON + 900, 'F-1', result='checks_failed')]
        [rounds] = [one for one in panel_measures.measures(raw(events=lines, features=[item('F-1')])) if one['id'] == 'rounds']
        self.assertEqual(rounds['value']['repeated'], 2, 'the fixer checked it, and it failed again')

    def test_r9_r14_a_reviewer_that_asks_for_its_own_brief_does_not_give_the_review_to_the_next_one(self):
        asks = told(NOON + 5, 'review started', feature='F-1')
        found = self.swarm(started(NOON, 'reviewer'), asks, started(NOON + 60, 'next'))[0]
        self.assertEqual([(one['id'], one['work']) for one in found], [('reviewer', None), ('next', None)], 'nobody knows which')
        found = self.swarm(started(NOON - 400, 'long'), asks, started(NOON + 60, 'reviewer'))[0]
        self.assertEqual([one['work'] for one in found], [None, 'review'], 'the first one was at something else')

    def test_r14_an_end_that_the_clock_puts_before_its_start_ends_it(self):
        found = self.swarm(finished(NOON - 60, 'back'), started(NOON, 'back'), finished(NOON - 900, 'long ago'), started(NOON, 'long ago'))[0]
        self.assertEqual([(one['id'], one['ended'], one['working']) for one in found], [('back', 'log', False), ('long ago', None, True)])

    def test_r16_two_that_start_and_end_in_one_second_were_at_work_at_once(self):
        lines = [started(NOON, 'long')] + [make(NOON + 5, name) for make in (started, finished) for name in ('one', 'two')]
        [found] = [one for one in panel_measures.measures(raw(events=lines), NOON + 60) if one['id'] == 'agents']
        self.assertEqual(found['value']['most'], 3)

    def test_r14_a_feature_that_the_log_names_by_another_form_or_two_features_share_is_kept_or_left(self):
        features = [item('F-1'), item('X-1-a', id='X-1', name='a'), item('X-1-b', id='X-1', name='b')]
        found = panel_swarm.swarm(raw(events=[started(NOON, 'a1', feature='X-1'), started(NOON + 1, 'a2', feature='G-9')],
                                      features=features), day(NOON), NOON + 60)
        self.assertEqual([one['feature'] for one in found if one['kind'] == 'agent'], [None, 'G-9'],
                         'an identifier of two features joins neither; one of no feature that was read is kept')

    def test_r14_a_day_holds_what_worked_in_it_and_the_others_do_not(self):
        midnight = int(time.mktime(time.strptime(day(NOON), '%Y-%m-%d')))
        lines = [started(midnight - 10 * HOUR, 'before'), finished(midnight - 9 * HOUR, 'before'),
                 started(midnight - 30 * MINUTE, 'across'), finished(midnight + 30 * MINUTE, 'across'),
                 started(midnight + HOUR, 'today')]
        self.assertEqual([a['id'] for a in self.swarm(*lines, now=midnight + 2 * HOUR)[0]], ['across', 'today'])
        self.assertEqual([a['id'] for a in self.swarm(*lines, now=midnight + 2 * HOUR, on=day(midnight - HOUR))[0]],
                         ['before', 'across'])
        self.assertEqual(self.swarm(*lines, now=midnight + 2 * HOUR, on=day(midnight + 25 * HOUR)), ([], []), 'not yet')


class HomeTests(TestCase):
    def raws(self, **features):
        return {'/' + name: raw(root='/' + name, log='/log/' + name, features=[item(key) for key in keys], events=[
            told(NOON, 'turn started', session=S), started(NOON + 60, name, feature='F-9'), finished(NOON + 120, name)])
            for name, keys in features.items()}

    def test_r24_a_sub_agent_is_of_the_project_that_has_its_feature_and_only_when_it_is_one(self):
        for features, homes in (({'a': ['F-1'], 'b': ['F-9']}, ['/b', '/b']), ({'a': ['F-1'], 'b': ['F-2']}, ['/a', '/b']),
                                ({'a': ['F-9'], 'b': ['F-9']}, ['/a', '/b']), ({'a': [], 'b': ['F-9'], 'c': ['F-9']}, ['/a', '/b', '/c'])):
            found = panel_swarm.daily(self.raws(**features), day(NOON), NOON + HOUR)
            agents = [[(one['kind'], one['home']) for one in found[root]['agents']] for root in found]
            self.assertEqual(agents, [[('session', root), ('agent', home)] for root, home in zip(found, homes)])
            self.assertEqual([found[root]['days'][-1] for root in found], [1 + homes.count(root) for root in found])

    def test_r24_an_agent_stays_in_its_project_when_nobody_could_read_the_features_of_it(self):
        broken = [{'code': 'features', 'where': '/a', 'why': 'it is not valid JSON'}]
        raws = {'/a': raw(root='/a', log='/la', problems=broken, events=[started(NOON, 'x', feature='F-1')]), '/b': raw(root='/b', log='/lb', features=[item('F-1')])}
        self.assertEqual(panel_swarm.daily(raws, None, NOON + 60)['/a']['agents'][0]['home'], '/a')
        raws['/a']['problems'] = []
        self.assertEqual(panel_swarm.daily(raws, None, NOON + 60)['/a']['agents'][0]['home'], '/b')

    def test_r9_the_days_before_the_log_began_are_not_known(self):
        checked = told(NOON - 9 * 24 * HOUR, 'phase checked', feature='F-1', result='build')  # by hand: it says nothing of agents
        lines = [checked, started(NOON - 25 * HOUR, 'x'), finished(NOON - 24 * HOUR, 'x')]
        self.assertEqual(panel_swarm.daily({'/p': raw(events=lines)}, None, NOON)['/p']['days'], [None] * 12 + [1, 0])

    def test_r14_the_last_14_days_count_who_worked_in_each_one(self):
        lines = [started(NOON - 13 * 24 * HOUR, 'first'), finished(NOON - 13 * 24 * HOUR + 60, 'first'), started(NOON - 15 * 24 * HOUR, 'before'),
                 finished(NOON - 15 * 24 * HOUR + 60, 'before'), started(NOON, 'last')]
        found = panel_swarm.daily({'/p': raw(events=sorted(lines, key=lambda one: one['at']), log=None)}, day(NOON - 13 * 24 * HOUR), NOON + 60)['/p']
        self.assertEqual(found['days'], [1] + [0] * 12 + [1])
        self.assertEqual([one['id'] for one in found['agents']], ['first'])


class TurnTests(SwarmTest):
    def test_r25_a_session_works_only_while_one_of_its_turns_is_open(self):
        lines = [told(NOON, 'session started', session=S), told(NOON + 60, 'turn started', session=S),
                 told(NOON + 600, 'turn finished', session=S), told(NOON + 900, 'turn started', session=S)]
        _, (session,) = self.swarm(*lines[:3], now=NOON + 700)
        self.assertEqual((session['working'], session['turns']), (False, [[NOON + 60, NOON + 600, 'log']]))
        _, (session,) = self.swarm(*lines, now=NOON + 1000)
        self.assertEqual((session['working'], session['turns'][-1]), (True, [NOON + 900, None, None]))

    def test_r25_a_turn_without_its_end_closes_after_12_hours_and_one_that_ends_twice_keeps_the_last_end(self):
        _, (session,) = self.swarm(told(NOON, 'turn started', session=S), now=NOON + 13 * HOUR)
        self.assertEqual((session['working'], session['turns'], session['started']),
                         (False, [[NOON, NOON + 12 * HOUR, 'limit']], False))
        _, (session,) = self.swarm(told(NOON, 'turn started', session=S), told(NOON + 10, 'turn finished', session=S),
                                   told(NOON + 40, 'turn finished', session=S), told(NOON + 50, 'turn finished', session=OTHER))
        self.assertEqual(session['turns'], [[NOON, NOON + 40, 'log']], 'a turn end without any start is not a turn')

    def test_r25_a_session_whose_turns_are_not_recorded_is_not_known_to_work(self):
        _, sessions = self.swarm(told(NOON, 'session started', session=S), started(NOON + 10, 'a1', session=S))
        self.assertEqual([(s['working'], s['turns']) for s in sessions], [(None, None)])
        lines = [told(NOON - HOUR, 'turn started', session=OTHER, agent='codex'), told(NOON, 'session started', session=S, agent='codex'),
                 told(NOON, 'session started', session='cccccccccccc')]
        _, sessions = self.swarm(*lines)
        self.assertEqual([(s['session'], s['working'], s['turns']) for s in sessions],
                         [(OTHER, True, [[NOON - HOUR, None, None]]), (S, False, []), ('cccccccccccc', None, None)],
                         'its CLI already gave turns when it started: it has none open')

    def test_r25_turns_whose_session_is_the_identifier_of_a_sub_agent_make_no_session(self):
        agents, sessions = self.swarm(told(NOON, 'session started', session=S), started(NOON + 10, OTHER, session=S),
                                      told(NOON + 20, 'turn started', session=OTHER), told(NOON + 30, 'turn finished', session=OTHER))
        self.assertEqual(([s['session'] for s in sessions], [a['id'] for a in agents]), ([S], [OTHER]))

    def test_r24_the_project_says_how_many_work_now(self):
        lines = [told(NOON, 'turn started', session=S), started(NOON + 10, 'a1'), started(NOON + 20, 'a2'),
                 finished(NOON + 30, 'a2'), told(NOON, 'session started', session=OTHER)]
        found = panel_model.overview(raw(events=lines), now=NOON + 60)
        self.assertEqual(found['working'], 2, 'the session in a turn and the sub-agent at work; the idle ones do not count')


if __name__ == '__main__':
    main()
