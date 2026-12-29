"""Random plans of a run (.agents/lib/check_plan.py) followed to their end, and real runs of a project with the plan and
without it."""
import random
import shutil
import subprocess
import sys
import unittest

from m1_support import ROOT, RepositoryTest
from test_check_plan import FULL, check, names, plan, split

import check_plan  # noqa: E402
from check_plan import FAILED, NOT_RUN, PASSED  # noqa: E402

LIB = ROOT / '.agents/lib'


def random_checks(rng):
    """Checks that may need a later one, one of the other stage or one that is not there."""
    ids = ['c{}'.format(n) for n in range(rng.randint(1, 12))]
    wild = rng.random() < 0.3
    checks = []
    for place, name in enumerate(ids):
        one = check(name)
        if rng.random() < 0.3:
            one = split(name, rng.randint(2, 4))
        for member, chance, value in (('heavy', 0.4, rng.random() < 0.7), ('cores', 0.4, rng.randint(1, 6)),
                                      ('uses', 0.4, rng.sample(['x', 'y', 'z'], rng.randint(1, 2))), ('required', 0.3, False),
                                      ('stack', 0.1, 's'), ('when', 0.2, rng.choice([['full'], ['delivery', 'full'], ['phase']])),
                                      ('paths', 0.2, ['src/**'])):
            if rng.random() < chance:
                one[member] = value
        others = ids + ['ghost'] if wild else ids[:place]
        if others and rng.random() < 0.5:
            one['needs'] = rng.sample(others, min(len(others), rng.randint(1, 3)))
        checks.append(one)
    return checks


def reason_to_refuse(checks):
    """The rules on `needs`, written again in the slowest way: every path of them is walked."""
    by_id = {one['id']: one for one in checks}

    def heavy(one):
        return one.get('heavy', 'stack' in one or one.get('when') == ['full'])

    def runs(one):
        when = one.get('when', ['delivery'])
        phase = 'phase' in when or 'delivery' in when and 'paths' in one and not heavy(one)
        return {run for run, there in (('phase', phase), ('delivery', 'delivery' in when),
                                       ('full', 'delivery' in when or 'full' in when)) if there}

    def circle(name, path):
        return name in path or any(circle(need, path + [name]) for need in by_id[name].get('needs', ()))
    pairs = [(one, need) for one in checks for need in one.get('needs', ())]
    return (any(need not in by_id for _one, need in pairs)
            or any(heavy(by_id[need]) and not heavy(one) or runs(one) - runs(by_id[need]) for one, need in pairs)
            or any(circle(name, []) for name in by_id))


class RandomPlanTests(unittest.TestCase):
    def follow(self, rng, found):
        """Run a plan with no process: any check that runs may be the next to end. What it says is checked at each step."""
        by_name = {item.name: item for item in found.items}
        running, ended, started = [], {}, []
        self.assertEqual(len(by_name), len(found.items))
        while len(ended) < len(by_name):
            step = check_plan.step(found, running, ended)
            for left in step.not_run:
                self.assertNotIn(left.item.name, list(ended) + running)
                ended[left.item.name] = NOT_RUN
                light_failed = any(ended.get(one.name) != PASSED for one in found.items if one.required and not one.heavy)
                self.assertTrue(any(ended.get(need, PASSED) != PASSED for need in left.item.needs)
                                or left.item.heavy and light_failed, left)
            for item in step.start:
                self.assertNotIn(item.name, list(ended) + running)
                self.assertTrue(all(ended.get(need) == PASSED for need in item.needs), item)
                if item.heavy:
                    self.assertTrue(all(one.name in ended for one in found.items if not one.heavy))
                    self.assertTrue(all(ended[one.name] == PASSED for one in found.items if one.required and not one.heavy))
                running.append(item.name)
                started.append(item.name)
            self.assertTrue(running or step.not_run, 'a step that does nothing would never end')
            active = [by_name[name] for name in running]
            if len(active) > 1:
                self.assertLessEqual(sum(item.cores for item in active), found.cores)
                self.assertLessEqual(sum(item.memory for item in active), found.memory)
                uses = [use for item in active for use in set(item.uses)]
                self.assertEqual(len(uses), len(set(uses)))
            if running:
                again = check_plan.step(found, running, ended)
                self.assertEqual((again.start, again.not_run), ([], []), 'a step takes all that there is to take')
                ended[running.pop(rng.randrange(len(running)))] = PASSED if rng.random() < 0.85 else FAILED
        self.assertEqual(running, [])
        self.assertCountEqual(started + [name for name, how in ended.items() if how == NOT_RUN], by_name)
        self.assertEqual(check_plan.passed(found, ended), all(ended[item.name] == PASSED for item in found.items if item.required))
        return ended

    def test_r2_r4_r5_r13_random_plans_are_refused_or_run_each_check_once_and_end(self):
        rng, count, outcomes = random.Random(16), {True: 0, False: 0}, set()
        for _ in range(4000):
            checks = random_checks(rng)
            bad = reason_to_refuse(checks)
            count[bad] += 1
            for run in check_plan.RUNS:
                times = {name: {'seconds': rng.randint(1, 50), 'mib': rng.choice([10, 200, 400, 1500])}
                         for one in checks for name in check_plan.names_of(one) if rng.random() < 0.6}
                found_too = [check('found-{}'.format(n)) for n in range(rng.randint(0, 2))]
                options = {'times': times, 'cores': rng.randint(1, 4), 'run': run, 'discovered': found_too}
                if bad:
                    with self.assertRaises(ValueError, msg=checks):
                        plan(*checks, **options)
                    continue
                found = plan(*checks, **options)
                expected = [name for one in checks if check_plan.in_run(one, run) for name in check_plan.names_of(one)]
                self.assertCountEqual(names(found.items), expected + [one['id'] for one in found_too])
                outcomes |= set(self.follow(rng, found).values())
        self.assertGreater(min(count.values()), 400, 'both kinds are tried')
        self.assertEqual(outcomes, {PASSED, FAILED, NOT_RUN})


class ProjectTests(RepositoryTest):
    """Real runs of a project that asks for the plan, and of one that does not."""
    PARTS = {'id': 'a', 'command': ['sh', '-c', 'echo "$0" >> ran; exit 3', '{part} of {parts}'], 'parts': 3}

    def says(self, script, *checks, lib=LIB, options=(), **settings):
        (self.root / '.agents').mkdir(exist_ok=True)
        self.save_manifest(self.root, dict(settings, quality_checks=list(checks)))
        (self.root / 'ran').unlink(missing_ok=True)
        env = dict(self.env, HARNESS_CHECK_SESSION='1', TMPDIR=str(self.root))
        args = [str(lib / script)] + list(options) + ['--root', str(self.root)]
        result = subprocess.run([sys.executable] + args, cwd=str(self.root), env=env, text=True, capture_output=True)
        ran = self.root / 'ran'
        return result.returncode, result.stdout, result.stderr, ran.read_text().splitlines() if ran.exists() else []

    def without_the_module(self):
        """The core alone, as an installation without `pace` has it."""
        shutil.copytree(str(LIB), str(self.root / 'core/.agents/lib'), ignore=shutil.ignore_patterns('__pycache__'))
        shutil.copytree(str(ROOT / '.agents/schemas'), str(self.root / 'core/.agents/schemas'))
        lib = self.root / 'core/.agents/lib'
        for name in ('check_plan.py', 'check_pace.py', 'check_groups.py', 'check_work.py'):
            (lib / name).unlink()
        return lib

    def test_r1_without_the_plan_a_check_with_parts_runs_once(self):
        lib = self.without_the_module()
        for where in (LIB, lib):
            for settings in ({}, {'check_plan': {'enabled': False}}):
                code, out, err, ran = self.says('quality.py', self.PARTS, lib=where, **settings)
                self.assertEqual((code, ran, err), (1, ['1 of 1'], ''))
                self.assertIn('[FAIL] a (required): exit 3\n', out)
            for when, script, options in (('phase', 'continuous.py', ['phase']),
                                          ('edit', 'continuous.py', ['on-edit', '--file', 'x.txt'])):
                (self.root / 'x.txt').write_text('x\n')
                code, _out, err, ran = self.says(script, dict(self.PARTS, when=[when]), lib=where, options=options)
                self.assertEqual((code, ran), (2, ['1 of 1']), err)

    def test_r1_without_the_plan_its_members_are_not_looked_at(self):
        odd = check('odd', command=['sh', '-c', 'echo "$0" >> ran', '{part}'], cores='many', needs=['odd', 'none'], uses=3)
        self.assertEqual(self.says('quality.py', odd)[::3], (0, ['{part}']))

    def test_r13_a_plan_that_cannot_work_is_refused_before_the_first_check(self):
        first = check('first', command=['sh', '-c', 'echo first >> ran'])
        for options in ((), ('--full',), ('--mode', 'ts')):
            self.assertEqual(self.says('quality.py', first, check('b', needs=['b'], **FULL), options=options,
                                       check_plan={'enabled': True}),
                             (1, '', '[FAIL] check plan: b: its `needs` form a circle: b -> b\n', []))
        self.assertEqual(self.says('quality.py', first, dict(self.PARTS, parts=99), check_plan={'enabled': True})[2:],
                         ('[FAIL] check plan: a: `parts` must be a whole number from 2 to 16\n', []))
        self.assertEqual(self.says('quality.py', first, check_plan={'enabled': True})[::3], (0, ['first']))

    def test_r1_the_setting_without_the_module_fails_and_says_what_it_needs(self):
        code, out, err, ran = self.says('quality.py', self.PARTS, lib=self.without_the_module(), check_plan={'enabled': True})
        self.assertEqual((code, out, ran), (1, '', []))
        self.assertIn("[FAIL] check plan: check_plan needs the module 'pace', which is not installed: ", err)


if __name__ == '__main__':
    unittest.main()
