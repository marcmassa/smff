"""Memory and concurrency bounds for the test runners."""
import contextlib
import hashlib
import io
import os
import subprocess
import sys
import tracemalloc
import unittest

from m1_support import ROOT, RepositoryTest

sys.path.insert(0, str(ROOT / '.agents/lib'))

import quality  # noqa: E402


class BoundedChecksTest(RepositoryTest):
    def write(self, relative, content):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding='utf-8')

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
        output = io.StringIO()
        tracemalloc.start()
        try:
            self.assertEqual(quality.file_digest(source), digest.hexdigest())
            with contextlib.redirect_stdout(output):
                self.assertFalse(quality.run_check({'id': 'large', 'command': command}, self.root, shown=32))
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        self.assertLess(peak, 3 * 1024 * 1024)
        self.assertIn('tail-☃', output.getvalue())
        self.assertLess(len(output.getvalue()), 128)

    def test_timeout_keeps_diagnostic_and_does_not_cache_success(self):
        cache = {}
        output = io.StringIO()
        check = {'id': 'slow', 'timeout_seconds': 0.1,
                 'command': [sys.executable, '-c', 'import time; time.sleep(10)']}
        with contextlib.redirect_stdout(output):
            self.assertFalse(quality.run_check(check, self.root, cache, 'abc'))
        self.assertIn('timed out', output.getvalue())
        self.assertIn('exit 124', output.getvalue())
        self.assertEqual(cache, {})

    def test_suite_limits_and_root_ownership(self):
        suites = 'test_a test_b test_c test_d test_e test_f test_g'
        path = 'tests/run-suites.sh'
        lines = (ROOT / path).read_text().splitlines()
        for i, line in enumerate(lines):
            if line.startswith('SUITES='):
                lines[i] = 'SUITES="' + suites + '"'
            if line.startswith('ROOT_SUITES='):
                lines[i] = 'ROOT_SUITES=" test_a test_b "'
        self.write(path, '\n'.join(lines) + '\n')
        for name in suites.split():
            self.write('tests/' + name + '.sh', 'echo "+ ' + name + '" >> events\nsleep 0.08\necho "- ' + name + '" >> events\n')
        env = dict(os.environ, HARNESS_CHECK_SERIAL='0')
        env.pop('HARNESS_CHECK_JOBS', None)
        for jobs, serial, cap in ((None, '0', 2), ('3', '0', 3), ('3', '1', 1), ('0', '0', 0), ('abc', '0', 0)):
            if jobs is not None:
                env['HARNESS_CHECK_JOBS'] = jobs
            env['HARNESS_CHECK_SERIAL'] = serial
            self.write('events', '')
            result = subprocess.run(['bash', path], cwd=str(self.root), env=env, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0 if cap else 2, result.stdout + result.stderr)
            live, seen = set(), []
            for line in (self.root / 'events').read_text().splitlines():
                action, name = line.split()
                if action == '+':
                    live.add(name)
                    seen.append(name)
                else:
                    live.remove(name)
                self.assertLessEqual(len(live), cap)
                self.assertLessEqual(len(live & {'test_a', 'test_b'}), 1)
            self.assertFalse(live)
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
