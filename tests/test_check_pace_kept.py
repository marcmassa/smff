"""The stacks, the results and the times of a run with a plan (.agents/lib/check_pace.py), also of one that is stopped."""
import os
import signal
import subprocess
import sys
import time
import unittest

from test_check_pace import LIB, PaceTest, job
from test_full_and_affected import FAKE_CARGO


class StackTests(PaceTest):
    def ups(self):
        path = self.root / 'stack.log'
        return path.read_text().split() if path.exists() else []

    def test_r5_two_checks_with_one_stack_start_it_once_and_stop_it_once(self):
        code, out = self.go(*[job(name, 'meet=a,b', 'env=SERVICE_URL', stack='services') for name in 'ab'], job('plain', 'env=SERVICE_URL'))
        self.assertEqual((code, self.ups()), (0, ['up', 'down']), out)
        self.assertEqual([(self.root / ('env-' + name)).read_text() for name in ('a', 'b', 'plain')], ['here', 'here', '-'])

    def test_r9_one_that_cannot_start_fails_its_checks_with_all_that_is_said_of_it(self):
        for name in ('refuse', 'stuck'):
            (self.root / name).write_text('')
        code, out = self.go(job('a', stack='services'), job('b', stack='services', required=False), job('c', 'linger', heavy=True))
        self.assertEqual((code, self.ups(), self.events()), (1, ['up', 'down'], ['+c', '-c']))
        self.assertRegex(out, r'\[FAIL\] a \(required\): stack services did not start \(exit 3\):\nport taken\n+'
                              r'\[WARN\] stack \S+ stop exited 5:\ncannot stop\n')
        self.assertIn('[SKIP] b (optional): stack services did not start (exit 3):\nport taken\n', out)
        self.assertEqual(self.err, '', 'what is about a check is with the check')

    def test_r4_a_check_without_a_stack_does_not_wait_for_one_to_start(self):
        (self.root / 'patient').write_text('')  # the stack starts only when the other check has started
        code, out = self.go(job('a', stack='services'), job('plain', heavy=True))
        self.assertEqual((code, self.ups()), (0, ['up', 'down']), out)

    def test_r3_no_stack_starts_after_a_light_failure(self):
        self.assertEqual(self.go(job('a', 'exit=1'), job('b', stack='services'))[0], 1)
        self.assertEqual(self.ups(), [])


class KeptTests(PaceTest):
    def test_r11_the_inputs_are_those_of_when_the_check_starts(self):
        checks = job('make', 'write=src/made.txt', paths=['job.py']), job('use', needs=['make'], paths=['src/**'])
        self.assertEqual(self.go(*checks)[0], 0)
        code, out = self.go()
        self.assertEqual((code, self.events()), (0, []), out)

    def test_r11_what_passed_is_kept_and_what_failed_is_not(self):
        code, _out = self.go(job('good', paths=['src/**']), job('bad', 'exit=1', paths=['src/**']))
        self.assertEqual((code, list(self.kept('check-cache.json'))), (1, ['good']))
        times = self.kept('check-times.json')
        self.assertEqual(sorted(times), ['bad', 'good'])
        self.assertTrue(all(entry['seconds'] > 0 and sorted(entry) == ['mib', 'seconds'] for entry in times.values()), times)
        self.assertEqual(sorted(path.name for path in (self.root / '.harness').iterdir()),
                         ['.gitignore', 'check-cache.json', 'check-times.json'])

    def test_r11_a_run_does_not_bring_back_what_another_one_took_away_meanwhile(self):
        full = 'import json; p = ".harness/check-cache.json"; d = json.load(open(p)); d.pop("a"); d["c"] = "1"; json.dump(d, open(p, "w"))'
        for when, options in ((['delivery'], None), (['edit'], ('on-edit', '--file', 'src/a.txt'))):
            self.go(job('a', paths=['src/**']))
            self.assertIn('a', self.kept('check-cache.json'))
            other = {'id': 'b', 'command': [sys.executable, '-c', full], 'when': when, 'paths': ['src/**', 'job.py']}
            if options:
                self.declare(job('a', paths=['src/**']), other)
                subprocess.run([sys.executable, str(LIB / 'continuous.py'), *options, '--root', str(self.root)], env=self.env, check=True)
            else:
                self.assertEqual(self.go(job('a', paths=['src/**']), other)[0], 0)
            self.assertEqual(sorted(self.kept('check-cache.json')), ['b', 'c'], when)
            (self.root / '.harness/check-cache.json').unlink()

    def test_r11_a_fresh_run_that_is_stopped_leaves_no_earlier_pass(self):
        self.go(job('a', paths=['src/**']), job('b', paths=['src/**'], heavy=True))
        self.assertEqual(sorted(self.kept('check-cache.json')), ['a', 'b'])
        (self.root / 'job.py').write_text('raise SystemExit(1)\n')
        self.assertEqual(self.go(options=['--fresh'])[0], 1)
        self.assertEqual(self.kept('check-cache.json'), {})

    def test_r11_the_full_verification_uses_no_earlier_result_and_keeps_its_own(self):
        check = job('a', paths=['src/**'])
        self.assertEqual(self.go(check, options=['--full'])[0], 0)
        self.assertEqual((self.go()[0], self.events()), (0, []), 'the delivery uses what the full verification kept')
        self.assertEqual((self.go(options=['--full'])[0], self.events()), (0, ['+a', '-a']))
        (self.root / 'job.py').write_text('raise SystemExit(1)\n')  # not in its `paths`, so the inputs are the same
        self.assertEqual(self.go()[0], 0)
        self.assertEqual(self.go(options=['--full'])[0], 1)
        self.assertEqual(self.go()[0], 1, 'an earlier pass does not outlive a failure with the same inputs')

    def test_r11_only_the_packages_that_changed_but_all_of_them_in_the_full_verification(self):
        for name, text in (('bin/cargo', FAKE_CARGO), ('.gitignore', '*\n!crates/\n!crates/**\n')) + tuple(
                ('crates/{}/lib.rs'.format(name), '1\n') for name in 'abc'):
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        (self.root / 'bin/cargo').chmod(0o755)
        self.command('git', 'init', '-q')
        self.command('git', 'add', '.')
        self.command('git', '-c', 'user.name=t', '-c', 'user.email=t@example.invalid', 'commit', '-q', '-m', 'start')
        self.env['PATH'] = str(self.root / 'bin') + os.pathsep + self.env['PATH']
        self.assertEqual(self.go({'id': 'tests', 'command': ['cargo', 'test', '{affected:cargo}']})[0], 0)
        (self.root / 'crates/c/lib.rs').write_text('2\n')
        self.assertIn('[INFO] tests: 1 affected package(s): c\n[PASS] tests (required): exit 0 (', self.go()[1])
        self.assertIn('no package it covers changed since it last passed', self.go()[1])
        self.assertEqual(self.go(options=['--full'])[0], 0)
        self.assertEqual((self.root / 'runs.log').read_text().split(), ['test_--workspace', 'test_-p_c', 'test_--workspace'])

    def test_r4_a_run_that_nobody_supervises_takes_one_turn_for_all_its_checks(self):
        self.declare(job('a'), job('b'))
        del self.env['HARNESS_CHECK_SESSION']
        out = self.command(sys.executable, LIB / 'quality.py', '--root', self.root).stdout
        self.assertRegex(out, r'before them, \d+\.\d s waiting for the turn on the machine')

    def test_r12_a_run_that_is_stopped_ends_and_keeps_what_had_passed(self):
        self.declare(job('quick', 'env=HARNESS_CHECK_SESSION', paths=['src/**']),
                     job('slow', 'env=HARNESS_CHECK_SESSION', 'linger=300', needs=['quick']))
        del self.env['HARNESS_CHECK_SESSION']  # so it takes its own turn: one for all of its checks
        run = subprocess.Popen([sys.executable, str(LIB / 'quality.py'), '--root', str(self.root)], cwd=str(self.root),
                               env=self.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        try:
            for line in run.stdout:
                if line.startswith('[PASS] quick'):
                    break
            self.assertEqual(list(self.kept('check-cache.json')), ['quick'], 'kept when it ended, not when the run ends')
            limit = time.monotonic() + 60
            slow = self.root / 'env-slow'
            while not (slow.exists() and slow.read_text()) and time.monotonic() < limit:
                time.sleep(0.01)
            run.send_signal(signal.SIGTERM)
            run.communicate(timeout=60)  # it reads to the end: nobody that had this output is left
        finally:
            run.kill()
            run.wait()
        self.assertEqual(run.returncode, 128 + signal.SIGTERM)
        self.assertEqual(list(self.kept('check-cache.json')), ['quick'])
        self.assertEqual(list(self.kept('check-times.json')), ['quick'])
        sessions = {(self.root / ('env-' + name)).read_text() for name in ('quick', 'slow')}
        self.assertEqual(sessions, {str(run.pid)}, 'its checks share the turn of the run')


if __name__ == '__main__':
    unittest.main()
