"""A run with a plan that a signal stops, wherever it is: no process, no stack, and the results of what had ended well."""
import signal
import unittest

from check_stop_support import StopTest

GOOD = {'paths': ['src/**']}


class InterruptedTests(StopTest):
    def stopped(self, signum, *checks, wait, kept=('quick',), **options):
        run = self.launch(self.work('quick', **GOOD), *checks, **options)
        self.wait_for(*wait)
        self.wait('result of the quick one', lambda: 'quick' in self.kept('check-times.json'))
        run.send_signal(signum)
        self.assert_clean(run, 128 + signum, kept)

    def in_the_light_stage(self, signum, **options):
        self.stopped(signum, self.work('polite', 'polite', 'linger=300', **GOOD),
                     self.work('deaf', 'stubborn', 'child=1', 'linger=300', **GOOD), self.work('big', heavy=True),
                     wait=['+polite', '+deaf.0'], **options)
        self.assertNotIn('+big', self.events())
        self.assertIn('[INFO] stopped before they ended: ', self.said())

    def in_the_heavy_stage(self, signum):
        self.stopped(signum, self.work('big', 'child=1', 'linger=300', stack='services', **GOOD), wait=['+big.0'])
        self.assertEqual(self.stack_log(), ['up', 'down', 'stopped'])

    def while_a_stack_starts(self, signum):
        (self.root / 'wait').write_text('')
        self.stopped(signum, self.work('big', stack='services'), self.work('plain', 'child=1', 'linger=300', heavy=True),
                     wait=['+up', '+plain.0'])
        self.assertEqual(self.stack_log(), ['up', 'down', 'stopped'])
        self.assertNotIn('+big', self.events())

    def test_r12_sigint_in_the_light_stage(self):
        self.in_the_light_stage(signal.SIGINT)

    def test_r12_sigterm_in_the_light_stage(self):
        self.in_the_light_stage(signal.SIGTERM)

    def test_r12_sighup_in_the_light_stage(self):
        self.in_the_light_stage(signal.SIGHUP)

    def test_r12_sigint_in_the_heavy_stage(self):
        self.in_the_heavy_stage(signal.SIGINT)

    def test_r12_sigterm_in_the_heavy_stage(self):
        self.in_the_heavy_stage(signal.SIGTERM)

    def test_r12_sighup_in_the_heavy_stage(self):
        self.in_the_heavy_stage(signal.SIGHUP)

    def test_r12_sigint_while_a_stack_starts(self):
        self.while_a_stack_starts(signal.SIGINT)

    def test_r12_sigterm_while_a_stack_starts(self):
        self.while_a_stack_starts(signal.SIGTERM)

    def test_r12_sighup_while_a_stack_starts(self):
        self.while_a_stack_starts(signal.SIGHUP)

    def test_r12_quality_alone_stops_as_clean(self):
        for signum in (signal.SIGINT, signal.SIGTERM):
            with self.subTest(signum):
                (self.root / 'events').write_text('')
                for name in ('check-cache.json', 'check-times.json'):
                    if (self.root / '.harness' / name).exists():
                        (self.root / '.harness' / name).unlink()
                self.in_the_light_stage(signum, alone=True)

    def test_r12_what_had_ended_well_while_a_stack_started_is_kept(self):
        (self.root / 'wait').write_text('')
        run = self.launch(self.work('big', stack='services'), self.work('good', heavy=True, **GOOD),
                          self.work('bad', 'nested=/no/such/file', heavy=True, **GOOD))
        self.wait_for('+up', '-good', '-bad')
        self.wait('end of both', lambda: not any(' good' in line or ' bad ' in line for line in self.marked().values()))
        run.send_signal(signal.SIGTERM)
        self.assert_clean(run, 143, ['good'])


if __name__ == '__main__':
    unittest.main()
