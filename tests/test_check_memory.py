"""Memory and concurrency bounds for the test runners."""
import hashlib
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import time
import tracemalloc
import unittest

from m1_support import ROOT, RepositoryTest

sys.path.insert(0, str(ROOT / '.agents/lib'))

import check_run  # noqa: E402
import quality  # noqa: E402


SOURCED = '. "$(dirname "$0")/isolated.sh"\n'


class BoundedChecksTest(RepositoryTest):
    def write(self, relative, content):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding='utf-8')

    def suite(self, body):
        self.write('tests/isolated.sh', (ROOT / 'tests/isolated.sh').read_text())
        self.write('tests/test_a.sh', 'set -euo pipefail\n' + SOURCED + body)
        return ['bash', 'tests/test_a.sh']

    def test_no_suite_sees_the_programs_of_the_person(self):
        suite = self.suite('echo "${SMFF_PROGRAMS-none} ${XDG_DATA_HOME-none}"\n')
        said = self.command(*suite, env=dict(self.env, SMFF_PROGRAMS='/of/the/person', XDG_DATA_HOME='/of/the/person')).stdout
        self.assertEqual(said, 'none none\n')

    def test_an_inherited_place_does_not_skip_isolation(self):
        suite = self.suite('echo "$SMFF_TEST_PLACE|$HOME|$TMPDIR|$1"\nexit 7\n')
        result = self.command(*suite, 'two words', env=dict(self.env, SMFF_TEST_PLACE=str(self.root)), ok=False)
        self.assertEqual(result.returncode, 7, result.stderr)
        place, home, temp, arg = result.stdout.strip().split('|')
        self.assertNotEqual(place, str(self.root))
        self.assertEqual((home, temp, arg), (place + '/home', place + '/tmp', 'two words'))
        self.assertFalse(Path(place).exists())
        self.assertTrue(self.root.is_dir())

    def test_term_stops_the_suite_before_removing_its_home(self):
        suite = self.suite("""trap 'test -d "$HOME" && echo stopped > ended; exit 0' TERM
bash -c 'echo "$SMFF_TEST_PLACE" > ready; exec sleep 10'
""")
        env = {k: v for k, v in self.env.items() if k not in ('SMFF_TEST_PLACE', 'HARNESS_CHECK_SESSION')}
        with subprocess.Popen(suite, cwd=self.root, env=env, start_new_session=True) as outer:
            try:
                ready = self.root / 'ready'
                for _ in range(200):
                    if ready.exists() and ready.stat().st_size:
                        break
                    time.sleep(0.01)
                place = Path(ready.read_text().strip())
                outer.terminate()
                self.assertEqual(outer.wait(timeout=3), 143)
                self.assertTrue((self.root / 'ended').exists(), 'the suite was left running')
                self.assertFalse(place.exists())
            finally:
                try:
                    os.killpg(outer.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass

    def test_a_suite_stays_in_the_group_that_the_check_measures_and_alone_has_its_own(self):
        suite = self.suite('ps -o pgid= -p $$\n')
        for session, same in (('1', True), ('', False)):
            env = dict(self.env, HARNESS_CHECK_SESSION=session)
            with subprocess.Popen(suite, cwd=self.root, env=env, start_new_session=True, stdout=subprocess.PIPE, text=True) as outer:
                said = outer.communicate(timeout=20)[0]
            self.assertEqual(int(said) == outer.pid, same, session)

    def test_a_child_that_ends_late_or_never_does_not_outlive_the_home_of_its_suite(self):
        suite = self.suite("""bash -c 'trap "" TERM; echo $$ > ready; for _ in 1 2 3 4 5 6 7 8; do sleep 1; done'
""")
        env = {key: value for key, value in self.env.items() if key not in ('SMFF_TEST_PLACE', 'HARNESS_CHECK_SESSION')}
        with subprocess.Popen(suite, cwd=self.root, env=env, start_new_session=True) as outer:
            ready = self.root / 'ready'
            for _ in range(500):
                if ready.exists() and ready.stat().st_size:
                    break
                time.sleep(0.01)
            outer.terminate()
            self.assertEqual(outer.wait(timeout=7), 143)
            with self.assertRaises(ProcessLookupError):
                os.kill(int(ready.read_text()), 0)

    def test_large_input_and_command_output_use_bounded_parent_memory(self):
        source = self.root / 'large'
        chunk = b'a' * 65536
        digest = hashlib.sha256()
        with source.open('wb') as stream:
            for _ in range(128):
                stream.write(chunk)
                digest.update(chunk)
        command = [sys.executable, '-c', 'import sys; sys.stdout.buffer.write(b"z" * 8388608); '
                   'print("tail-☃"); sys.exit(7)']
        tracemalloc.start()
        try:
            self.assertEqual(quality.file_digest(source), digest.hexdigest())
            result = check_run.run_check({'id': 'large', 'command': command}, self.root, shown=32)
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        self.assertLess(peak, 3 * 1024 * 1024)
        output = '\n'.join(result.lines)
        self.assertFalse(result.passed)
        self.assertIn('tail-☃', output)
        self.assertLess(len(output), 128)

    def test_timeout_keeps_diagnostic_and_does_not_cache_success(self):
        cache = {}
        check = {'id': 'slow', 'timeout_seconds': 0.1,
                 'command': [sys.executable, '-c', 'import time; time.sleep(10)']}
        result = check_run.run_check(check, self.root, cache, 'abc')
        self.assertFalse(result.passed)
        self.assertIn('timed out', '\n'.join(result.lines))
        self.assertIn('exit 124', result.lines[0])
        self.assertEqual(cache, {})

    def runner(self, suites, script):
        """The runner of the suites with others: `test_a` and `test_b` write to the root."""
        path = 'tests/run-suites.sh'
        lines = (ROOT / path).read_text().splitlines()
        for i, line in enumerate(lines):
            if line.startswith('SUITES='):
                lines[i] = 'SUITES="' + suites + '"'
            if line.startswith('ROOT_SUITES='):
                lines[i] = 'ROOT_SUITES=" test_a test_b "'
        self.write(path, '\n'.join(lines) + '\n')
        for name in suites.split():
            self.write('tests/' + name + '.sh', SOURCED + script(name))
        self.write('tests/isolated.sh', '')
        env = dict(os.environ, HARNESS_CHECK_SERIAL='0')
        env.pop('HARNESS_CHECK_JOBS', None)
        return path, env

    def test_no_suite_waits_behind_a_slow_one_while_a_lane_is_free(self):
        others = ['test_a', 'test_b', 'test_d', 'test_e', 'test_f', 'test_g']

        def script(name):
            if name != 'test_c':
                return 'touch ' + name + '.done\n'
            return ('for i in $(seq 200); do\n  [ "$(ls *.done 2>/dev/null | wc -l)" -eq 6 ] && exit 0\n  sleep 0.05\ndone\n'
                    'echo "the others waited for this one"; exit 1\n')
        path, env = self.runner(' '.join(['test_c'] + others), script)
        result = subprocess.run(['bash', path], cwd=str(self.root), env=dict(env, HARNESS_CHECK_JOBS='2'), text=True,
                                capture_output=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout.count('[PASS]'), 7)

    def test_a_suite_that_fails_or_never_ran_fails_the_run(self):
        path, env = self.runner('test_a test_b test_c test_d', lambda name: 'seq 1001 1040\nexit 3\n' if name == 'test_c' else 'exit 0\n')
        for lanes in ('1', '2', '4'):
            result = subprocess.run(['bash', path], cwd=str(self.root), env=dict(env, HARNESS_CHECK_JOBS=lanes), text=True,
                                    capture_output=True)
            self.assertEqual((result.returncode, result.stdout.count('[PASS]')), (1, 3), result.stdout)
            self.assertIn('[FAIL] test_c', result.stdout)
            self.assertNotIn('1001', result.stdout)
            whole = Path(re.search(r'whole log: (.*)', result.stdout).group(1))
            self.addCleanup(shutil.rmtree, str(whole.parent), True)
            self.assertEqual(len(whole.read_text().splitlines()), 40)
        (self.root / 'tests/test_d.sh').unlink()
        result = subprocess.run(['bash', path], cwd=str(self.root), env=env, text=True, capture_output=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn('[FAIL] Missing required tests/test_d.sh', result.stdout)

    def test_a_suite_that_is_not_isolated_from_the_settings_of_the_person_fails_the_run(self):
        path, env = self.runner('test_a test_b', lambda name: 'exit 0\n')
        self.write('tests/test_b.sh', 'exit 0\n')
        result = subprocess.run(['bash', path], cwd=str(self.root), env=env, text=True, capture_output=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn('[FAIL] tests/test_b.sh does not source tests/isolated.sh', result.stdout)

    def test_an_isolated_suite_has_a_home_and_check_locks_of_its_own_and_settings_that_break_what_reads_them(self):
        self.write('tests/isolated.sh', (ROOT / 'tests/isolated.sh').read_text())
        self.write('tests/test_a.sh', SOURCED + 'echo "$HOME|$TMPDIR|${XDG_CONFIG_HOME-none}|${GIT_CONFIG_GLOBAL-none}"\n'
                   'grep -c one "$HOME/.config/smff/panel.json"\n'
                   'git init -q . && git -c user.name=t -c user.email=t@t commit -q --allow-empty -m x 2>/dev/null && echo done\nexit 7\n')
        env = {key: value for key, value in os.environ.items() if key != 'SMFF_TEST_PLACE'}
        env.update(XDG_CONFIG_HOME='/of/the/person', GIT_CONFIG_GLOBAL='/of/the/person')
        result = subprocess.run(['bash', 'tests/test_a.sh'], cwd=str(self.root), env=env, text=True, capture_output=True)
        self.assertEqual(result.returncode, 7, result.stderr)
        first, *rest = result.stdout.splitlines()
        home, temporary, *others = first.split('|')
        self.assertEqual((others, rest), (['none', 'none'], ['1']), 'a commit that uses the settings of the person fails')
        self.assertNotIn(env['HOME'], (home, temporary))
        self.assertNotEqual(temporary, env.get('TMPDIR'))
        self.assertFalse(os.path.exists(home) or os.path.exists(temporary), 'nothing is left')

    def test_a_lane_that_dies_fails_the_run(self):
        path, env = self.runner('test_a test_b test_c test_d', lambda name: 'kill -9 $PPID\n' if name == 'test_c' else 'exit 0\n')
        result = subprocess.run(['bash', path], cwd=str(self.root), env=dict(env, HARNESS_CHECK_JOBS='4'), text=True,
                                capture_output=True)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn('[FAIL] test_c', result.stdout)

    def test_a_machine_that_cannot_say_its_cores_still_runs_the_suites(self):
        path, env = self.runner('test_a test_b test_c', lambda name: 'exit 3\n' if name == 'test_c' else 'exit 0\n')
        fake = self.root / 'bin/getconf'
        for said in ('echo undefined', 'echo', 'echo 08', 'echo 0', 'echo 4; exit 1', 'exit 1', 'echo -1'):
            self.write('bin/getconf', '#!/bin/sh\n' + said + '\n')
            fake.chmod(0o755)
            result = subprocess.run(['bash', path], cwd=str(self.root), text=True, capture_output=True,
                                    env=dict(env, PATH=str(fake.parent) + os.pathsep + env['PATH']))
            self.assertEqual((result.returncode, result.stdout.count('[PASS]')), (1, 2), said + result.stdout + result.stderr)

    def test_a_suite_runs_once_also_where_two_lanes_can_make_the_same_folder(self):
        """The `mkdir` in Rust of Ubuntu asks first and then makes it: of two at the same moment both end well."""
        suites = 'test_a test_b test_c test_d test_e test_f'
        path, env = self.runner(suites, lambda name: 'echo ' + name + ' >> events\n')
        self.write('bin/mkdir', '#!/bin/sh\n/bin/mkdir "$@" 2>/dev/null\nexit 0\n')
        (self.root / 'bin/mkdir').chmod(0o755)
        result = subprocess.run(['bash', path], cwd=str(self.root), text=True, capture_output=True,
                                env=dict(env, HARNESS_CHECK_JOBS='4', PATH=str(self.root / 'bin') + os.pathsep + env['PATH']))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertCountEqual((self.root / 'events').read_text().split(), suites.split())

    def test_suite_limits_and_root_ownership(self):
        suites = 'test_a test_b test_c test_d test_e test_f test_g'
        path, env = self.runner(suites, lambda name: 'echo "+ ' + name + '" >> events\nsleep 0.08\necho "- ' + name + '" >> events\n')
        for jobs, serial, cap in ((None, '0', max(1, min(4, (os.cpu_count() or 4) // 2))), ('3', '0', 3), ('3', '1', 1), ('0', '0', 0), ('abc', '0', 0)):
            if jobs is not None:
                env['HARNESS_CHECK_JOBS'] = jobs
            env['HARNESS_CHECK_SERIAL'] = serial
            self.write('events', '')
            result = subprocess.run(['bash', path], cwd=str(self.root), env=env, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0 if cap else 2, result.stdout + result.stderr)
            live, seen, most = set(), [], 0
            for line in (self.root / 'events').read_text().splitlines():
                action, name = line.split()
                if action == '+':
                    live.add(name)
                    seen.append(name)
                else:
                    live.remove(name)
                self.assertLessEqual(len(live), cap)
                most = max(most, len(live))
                self.assertLessEqual(len(live & {'test_a', 'test_b'}), 1)
            self.assertFalse(live)
            if jobs is None:
                self.assertEqual(most, cap, 'the default uses the lanes it says')
            self.assertCountEqual(seen, suites.split() if cap else [])


    def test_rust_limits_respect_user_settings(self):
        from unittest.mock import patch

        self.write('Cargo.toml', '[workspace]')
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(quality.environment(self.root)['CARGO_BUILD_JOBS'], '2')
            self.assertEqual(quality.environment(self.root)['RUST_TEST_THREADS'], '2')
        with patch.dict(os.environ, CARGO_BUILD_JOBS='4', RUST_TEST_THREADS='1'):
            self.assertEqual(quality.environment(self.root)['CARGO_BUILD_JOBS'], '4')
            self.assertEqual(quality.environment(self.root)['RUST_TEST_THREADS'], '1')


if __name__ == '__main__':
    unittest.main()
