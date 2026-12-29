"""The limits of the machine for a run with a plan, and what is measured of each check (.agents/lib/check_groups.py)."""
import json
import os
import unittest

from check_stop_support import PATIENCE, StopTest, check_resources

GOOD = {'paths': ['src/**']}


class LimitTests(StopTest):
    def over(self, check, **options):
        run = self.launch(self.work('quick', **GOOD), dict(check, needs=['quick'], stack='services', heavy=False), **options)
        self.assert_clean(run, 125, ['quick'])
        self.assertEqual(self.stack_log(), ['up', 'down', 'stopped'])

    def test_r4_too_many_cores(self):
        self.over(self.work('greedy', 'burners=4', 'linger=300', **GOOD), patch='check_resources.BUSY = 2', HARNESS_CHECK_CORES='1')
        self.assertIn('[FAIL] group CPU above 1.5 cores for 2 s; checks that were running: greedy\n', self.said())

    def test_r4_too_much_memory(self):
        self.over(self.work('fat', 'eat=400', 'linger=300', **GOOD), HARNESS_CHECK_RSS_MIB='250')
        self.assertRegex(self.said(), r'\[FAIL\] group RSS \d+ MiB exceeds 250 MiB; checks that were running: fat\n')

    def test_r4_busy_checks_as_many_as_the_cores_are_not_stopped(self):
        cores = min(4, (os.cpu_count() or 2) // 2)
        names = ['busy{}'.format(number) for number in range(cores)]
        run = self.launch(*[self.work(name, *['until=+' + other for other in names], 'burn=8', **GOOD) for name in names],
                          patch='check_resources.BUSY = 3')
        self.assert_clean(run, 0, names)

    def test_r4_the_memory_that_is_kept_is_of_the_whole_group(self):
        run = self.launch(self.work('family', 'eaters=3', 'linger=5', **GOOD), self.work('small', **GOOD))
        self.assertEqual(run.wait(timeout=PATIENCE), 0, self.said())
        times = self.kept('check-times.json')
        self.assertGreater(times['family']['mib'], 180, 'three of 60 MiB, none of which has more')
        self.assertTrue(1 <= times['small']['mib'] < 60, times)

    def test_r1_only_a_project_with_a_plan_has_this_supervisor(self):
        manifest = self.root / '.agents/agentic.json'
        for text, planned in (('{}', False), ('{', False), (json.dumps({'check_plan': {'enabled': False}}), False),
                              (json.dumps({'check_plan': {'enabled': True}}), True)):
            manifest.write_text(text)
            self.assertEqual(bool(check_resources.planned(self.root)), planned, text)


if __name__ == '__main__':
    unittest.main()
