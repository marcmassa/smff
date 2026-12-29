"""The plan of a run (.agents/lib/check_plan.py): what is refused, the order, what goes together and what does not run."""
import sys
import unittest

from m1_support import ROOT

sys.path.insert(0, str(ROOT / '.agents/lib'))

import check_plan  # noqa: E402
from check_plan import FAILED, NOT_RUN, PASSED  # noqa: E402

MEMORY = 1000
EDIT, PHASE, FULL = {'when': ['edit']}, {'when': ['phase']}, {'when': ['full']}


def check(name, **members):
    return dict({'id': name, 'command': ['run', name]}, **members)


def split(name, parts, **members):
    return check(name, parts=parts, command=['run', '{part}/{parts}', 'of-{parts}'], **members)


def plan(*checks, times=None, cores=4, **options):
    return check_plan.plan(list(checks), times or {}, cores, MEMORY, **options)


def names(items):
    return [item.name for item in items]


class RefusedTests(unittest.TestCase):
    def refused(self, message, *checks):
        for run in check_plan.RUNS:  # every run refuses it, also one that the check is not part of
            with self.assertRaises(ValueError) as refused:
                plan(*checks, run=run)
            self.assertEqual(str(refused.exception), message)

    def test_r13_a_member_outside_its_kind(self):
        whole, name = 'a whole number from {} to {}', 'an array of {}'
        for member, kind, wrong, right in (
                ('heavy', 'true or false', (None, 1, 'yes', []), (True, False)),
                ('required', 'true or false', (None, 0, 'no'), (True, False)),
                ('cache', 'true or false', (None, 'false', 0), (True, False)),
                ('timeout_seconds', 'a number of seconds over 0', (None, True, 0, -1, '60', float('nan')), (1, 0.5)),
                ('cores', whole.format(1, 64), (None, True, 0, 65, -1, 1.0, '2'), (1, 64)),
                ('parts', whole.format(2, 16), (None, True, 0, 1, 17, 2.0, '2'), (2, 16)),
                ('uses', name.format('names'), (None, 'cargo', [1], [''], [' '], {'a': 1}), ([], ['cargo', 'a b'])),
                ('needs', name.format('check ids'), (None, 'first', [None], ['']), ([], ['first'])),
                ('group', 'a name', (None, '', ' ', 1, ['web']), ('web',))):
            for value in wrong:
                self.refused('bad: `{}` must be {}'.format(member, kind), check('first'), dict(split('bad', 2), **{member: value}))
            for value in right:
                plan(check('first'), dict(split('good', 2), **{member: value}))
        for command in (None, 'run', [], ['run', 1]):
            self.refused('bad: `command` must be a nonempty array of strings', {'id': 'bad', 'command': command})
        self.refused('bad: when must be a nonempty array of edit, phase, delivery, full', check('bad', when='phase'))
        self.refused('bad: paths must be a nonempty array of glob strings', check('bad', paths=[]))

    def test_r13_a_check_without_an_id_of_its_own(self):
        for wrong in ('run', None, {'command': ['run']}, check(''), check(3)):
            self.refused('check number 2: it must be an object with an `id`', check('first'), wrong)
        self.refused('twin: another check has the same id', check('twin'), check('twin', **PHASE))
        self.refused('a: its part a 2/3 has the id of another check', split('a', 3), check('a 2/3'))
        with self.assertRaisesRegex(ValueError, '^pytest: SMFF discovers a check with the same id$'):
            plan(check('pytest'), discovered=[check('pytest')])

    def test_r13_what_a_command_must_and_cannot_have(self):
        for command in (['run'], ['run', '{parts}']):
            self.refused('a: it has `parts`, and its command has no {part}', check('a', parts=2, command=command))
        reason = 'a: its command has {file}, which is only for a check whose `when` is `edit` alone'
        for when in ({}, PHASE, FULL, {'when': ['edit', 'phase']}):
            self.refused(reason, check('a', command=['lint', '--on={file}'], **when))
        plan(check('a', command=['lint', '{file}'], **EDIT))

    def test_r13_a_need_that_cannot_be_met(self):
        self.refused('b: it needs a, which `quality_checks` does not declare', check('b', needs=['a']))
        self.refused('b: it needs a, which is not part of the delivery', check('a', **PHASE), check('b', needs=['a']))
        self.refused('b: it needs a, which is not part of the delivery', check('a', **EDIT), check('b', needs=['a']))
        also = 'which is not part of the end of a phase, where the light checks of `delivery` with `paths` also run'
        self.refused('b: it needs a, ' + also, check('a'), check('b', needs=['a'], **PHASE))
        self.refused('b: it needs a, ' + also, check('a'), check('b', needs=['a'], paths=['src/**']))
        self.refused('b: it needs a, which is not part of the full verification',
                     check('a', **PHASE), check('b', needs=['a'], **FULL))
        plan(check('a', paths=['src/**']), check('b', needs=['a'], paths=['src/**']))
        plan(check('a'), check('b', needs=['a'], paths=['src/**'], heavy=True))
        plan(check('a'), check('b', needs=['a'], **FULL))

    def test_r13_a_light_check_never_needs_a_heavy_one(self):
        for heavy in ({'heavy': True}, {'stack': 'services'}):
            self.refused('b: it is light and needs a, which is heavy and runs later', check('a', **heavy), check('b', needs=['a']))
            plan(check('a', **heavy), check('b', needs=['a'], heavy=True))

    def test_r13_a_circle_names_its_checks_and_not_those_that_wait_for_it(self):
        self.refused('a: its `needs` form a circle: a -> a', check('a', needs=['a']))
        self.refused('b: its `needs` form a circle: b -> c -> d -> b', check('a', needs=['free', 'b']), check('free'),
                     check('b', needs=['c']), check('c', needs=['free', 'd']), check('d', needs=['b']))
        plan(check('a', needs=['b', 'c']), check('b', needs=['d']), check('c', needs=['d']), check('d'))


class PlanTests(unittest.TestCase):
    def test_r2_the_stage_of_a_check(self):
        cases = ((check('a'), False), (check('a', heavy=True), True), (check('a', stack='s'), True), (check('a', **FULL), True),
                 (check('a', stack='s', heavy=False), False), (check('a', heavy=False, **FULL), False),
                 (check('a', when=['delivery', 'full']), False), (check('a', when=['phase', 'full']), False))
        for one, heavy in cases:
            self.assertEqual([item.heavy for item in plan(one, run='full').items], [heavy], one)

    def test_r11_the_checks_of_each_run(self):
        checks = (check('edit', **EDIT), check('phase', **PHASE), check('phase-heavy', heavy=True, **PHASE), check('plain'),
                  check('paths', paths=['a']), check('paths-heavy', paths=['a'], heavy=True), check('both', when=['delivery', 'full']),
                  check('full', **FULL), check('full-light', heavy=False, paths=['a'], **FULL))
        for run, found in (('phase', ['phase', 'paths', 'phase-heavy']), ('delivery', ['plain', 'paths', 'both', 'paths-heavy']),
                           ('full', ['plain', 'paths', 'both', 'full-light', 'paths-heavy', 'full'])):
            self.assertEqual(names(plan(*checks, run=run).items), found, run)

    def test_r6_a_check_in_parts_is_a_check_for_each(self):
        found = plan(split('a', 3, cores=2, required=False, paths=['a']), check('b', needs=['a']),
                     times={'a': {'seconds': 9, 'mib': 9}, 'a 2/3': {'seconds': 5, 'mib': 70}}).items
        self.assertEqual(names(found), ['a 2/3', 'a 1/3', 'a 3/3', 'b'])
        self.assertEqual(found[0].check, {'id': 'a 2/3', 'command': ['run', '2/3', 'of-3'], 'cores': 2, 'required': False,
                                          'paths': ['a']})
        self.assertEqual([(item.cores, item.required, item.seconds, item.memory) for item in found[:2]],
                         [(2, False, 5, 70), (2, False, None, MEMORY / 4)])
        self.assertEqual(found[3].needs, ('a 1/3', 'a 2/3', 'a 3/3'))

    def test_r7_the_longest_first_then_those_without_a_time_as_declared(self):
        times = {'b': {'seconds': 1.5}, 'c': {'seconds': 30}, 'd': {'seconds': 1.5}, 'h': {'seconds': 99}}
        checks = [check('h', heavy=True)] + [check(name) for name in 'zabcdy']
        self.assertEqual(names(plan(*checks, times=times, discovered=[check('found')]).items),
                         ['c', 'b', 'd', 'found', 'z', 'a', 'y', 'h'])

    def test_r7_a_broken_record_only_loses_it(self):
        for times in ([], 'x', {'a': 3}, {'a': {}}, {'a': {'seconds': 'x', 'mib': None}}, {'a': {'seconds': True, 'mib': True}},
                      {'a': {'seconds': float('nan'), 'mib': float('inf')}}, {'a': {'seconds': -1, 'mib': 0}}):
            item, = plan(check('a'), times=times).items
            self.assertEqual((item.seconds, item.memory), (None, MEMORY / 4), times)

    def test_r10_a_group_and_what_it_needs(self):
        checks = (check('install', paths=['a']), check('types', group='web', needs=['install'], paths=['a']), check('lint', group='api'),
                  split('e2e', 2, group='web', needs=['build'], heavy=True), check('build', needs=['install']),
                  check('late', group='night', **FULL))
        found = plan(*checks, group='web', discovered=[check('pytest')])
        self.assertEqual(names(found.items), ['install', 'types', 'build', 'e2e 1/2', 'e2e 2/2'])
        self.assertEqual(names(plan(*checks, group='night', run='full').items), ['late'])
        for group, reason in (('nope', 'no check says it'), ('', 'no check says it'),
                              ('night', 'none of its checks is part of the delivery')):
            with self.assertRaises(ValueError) as refused:
                plan(*checks, group=group)
            self.assertEqual(str(refused.exception), 'group {}: {}'.format(group, reason))


class StepTests(unittest.TestCase):
    def step(self, found, start, running=(), not_run=(), **ended):
        ended = {name.replace('_', ' '): how for name, how in ended.items()}
        before = dict(ended)
        step = check_plan.step(found, running, ended)
        self.assertEqual((names(step.start), [left.line for left in step.not_run]), (list(start), list(not_run)))
        self.assertEqual(ended, before)

    def test_r4_as_many_as_the_cores_allow_and_a_smaller_one_does_not_wait_for_a_bigger_one(self):
        found = plan(check('a', cores=3), check('b', cores=2), check('c'), check('d'))
        self.step(found, 'ac')
        self.step(found, 'bd', running=['c'], a=PASSED)
        self.step(found, 'd', running=['a'], c=PASSED)
        self.step(found, 'bd', a=PASSED, c=FAILED)
        self.step(found, '', running=['a', 'c'])

    def test_r4_the_memory_of_the_last_time_counts_and_an_unknown_one_is_a_quarter(self):
        times = {'a': {'mib': 600}, 'b': {'mib': 300}, 'c': {'mib': 100}}
        self.step(plan(check('a'), check('b'), check('c'), check('d'), times=times), 'abc')
        self.step(plan(*[check(name) for name in 'abcde'], cores=9), 'abcd')

    def test_r4_one_over_a_limit_runs_alone(self):
        for big in ({'cores': 5}, {'cores': 1}):
            times = {'big': {'mib': 1001}} if big['cores'] == 1 else {}
            found = plan(check('a'), check('big', **big), check('c'), times=times)
            self.step(found, 'ac')
            self.step(found, '', running=['a'], c=PASSED)
            self.step(found, ['big'], a=PASSED, c=PASSED)
            self.step(found, '', running=['big'])
        self.step(plan(check('big', cores=5), check('a')), ['big'])

    def test_r4_one_core_is_one_at_a_time(self):
        found = plan(check('a'), check('b', cores=3), cores=1)
        self.step(found, 'a')
        self.step(found, 'b', a=PASSED)

    def test_r5_two_with_one_resource_and_two_discovered_never_together(self):
        found = plan(check('a', uses=['cargo', 'port']), check('b', uses=['port']), check('c', uses=['disk']),
                     discovered=[check('build'), check('test')])
        self.step(found, ['build', 'a', 'c'])
        self.step(found, ['test', 'b'], running=['c'], build=FAILED, a=PASSED)
        self.step(plan(split('a', 2, uses=['db'])), ['a 1/2'])

    def test_r5_a_need_must_have_passed_every_part_of_it(self):
        found = plan(split('a', 2), check('b', needs=['a']), check('c', needs=['b'], required=False), check('d'))
        self.step(found, ['d'], running=['a 1/2'], **{'a_2/2': PASSED})
        self.step(found, 'b', d=PASSED, **{'a_1/2': PASSED, 'a_2/2': PASSED})
        self.step(found, 'd', running=['a 1/2'], not_run=['[FAIL] b (required): not run, it needs a 2/2',
                                                          '[SKIP] c (optional): not run, it needs b'], **{'a_2/2': FAILED})

    def test_r3_an_optional_check_that_failed_is_no_pass_for_who_needs_it(self):
        found = plan(check('a', required=False), check('b', needs=['a']), check('h', heavy=True))
        self.step(found, '', a=FAILED, not_run=['[FAIL] b (required): not run, it needs a',
                                                '[SKIP] h: not run, the light stage failed'])
        self.assertFalse(check_plan.passed(found, {'a': FAILED, 'b': NOT_RUN, 'h': NOT_RUN}))

    def test_r2_the_heavy_stage_waits_for_all_the_light_ones(self):
        found = plan(check('h', heavy=True), check('a'), check('b', required=False))
        self.step(found, 'ab')
        self.step(found, '', running=['b'], a=PASSED)
        self.step(found, '', running=['b'], a=FAILED)  # it is said once, when the stage has ended
        self.step(found, 'h', a=PASSED, b=FAILED)
        self.step(found, '', a=FAILED, b=PASSED, not_run=['[SKIP] h: not run, the light stage failed'])
        self.step(found, '', a=FAILED, b=PASSED, h=NOT_RUN)
        self.step(plan(check('h', heavy=True)), 'h')

    def test_r3_a_heavy_failure_stops_only_who_needs_it(self):
        found = plan(check('a', heavy=True), check('b', heavy=True, needs=['a']), check('c', heavy=True), check('l', required=False),
                     check('d', heavy=True, needs=['l']))
        self.step(found, 'c', l=FAILED, a=FAILED, not_run=['[FAIL] b (required): not run, it needs a',
                                                           '[FAIL] d (required): not run, it needs l'])

    def test_r3_a_run_passes_only_when_every_required_check_passed(self):
        found = plan(split('a', 2), check('b', required=False))
        for ended, passed in (({'a 1/2': PASSED, 'a 2/2': PASSED, 'b': FAILED}, True), ({'a 1/2': PASSED, 'a 2/2': PASSED}, True),
                              ({'a 1/2': PASSED, 'a 2/2': FAILED}, False), ({'a 1/2': PASSED}, False), ({}, False),
                              ({'a 1/2': True, 'a 2/2': True}, False)):
            self.assertEqual(check_plan.passed(found, ended), passed, ended)
        self.assertTrue(check_plan.passed(plan(), {}))


if __name__ == '__main__':
    unittest.main()
