"""Static CI contract; actual runner evidence is recorded separately."""
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class CIContractTests(unittest.TestCase):
    def test_four_supported_combinations_and_read_only_permissions(self):
        workflow = (ROOT / '.github/workflows/ci.yml').read_text()
        for required in ('ubuntu-latest', 'macos-latest', "'3.10'", "'3.13'",
                         'contents: read', 'persist-credentials: false',
                         'fetch-depth: 0', 'run: ./check.sh', '--base', '--candidate',
                         '--initial', '--direct'):
            self.assertIn(required, workflow)
        self.assertNotIn('pull_request_target', workflow)
        self.assertNotIn('write-all', workflow)

    def test_the_parts_of_each_system_run_every_suite_once(self):
        workflow = (ROOT / '.github/workflows/ci.yml').read_text()
        self.assertIn('HARNESS_CHECK_PART: ${{ matrix.part }}', workflow)
        parts = re.search(r'part: \[(.+)\]', workflow)[1].split(', ')
        runner = (ROOT / 'tests/run-suites.sh').read_text()
        choice = runner.split('\ncpus=')[0] + '\nprintf "%s\\n" "CHOSEN $SUITES"\n'

        def chosen(part, **env):
            return subprocess.run(['bash', '-c', choice, ROOT / 'tests/run-suites.sh'], capture_output=True, text=True,
                                  env=dict(PATH='/usr/bin:/bin', HARNESS_CHECK_PART=part, **env))
        whole = sorted(re.search(r'^SUITES="([^"]+)"$', runner, re.M)[1].split())
        for system in ('ubuntu-latest', 'macos-latest'):
            left = [part for part in parts if '{os: %s, part: %s}' % (system, part) not in workflow]
            count = left[0].split('/')[1]
            self.assertEqual(left, ['{}/{}'.format(n, count) for n in range(1, int(count) + 1)])
            ran = [name for part in left for name in chosen(part, CI='true').stdout.split('CHOSEN ')[1].split()]
            self.assertEqual(sorted(ran), whole)
        for part, env in (('1/4', {}), ('5/4', dict(CI='true')), ('0/4', dict(CI='true')), ('2', dict(CI='true'))):
            self.assertEqual(chosen(part, **env).returncode, 2, part)

    def test_new_branch_push_is_compared_with_the_default_branch(self):
        workflow = (ROOT / '.github/workflows/ci.yml').read_text()
        new_branch = workflow.index('--base "origin/$DEFAULT_BRANCH"')
        self.assertLess(new_branch, workflow.index('--initial'))
        self.assertIn('DEFAULT_BRANCH: ${{ github.event.repository.default_branch }}', workflow)

    def test_every_action_is_pinned_to_a_full_commit(self):
        pinned = re.compile(r'^[\w.-]+/[\w./-]+@[0-9a-f]{40}$')
        for workflow in sorted((ROOT / '.github/workflows').glob('*.yml')):
            uses = re.findall(r'^\s*(?:-\s*)?uses:\s*(\S+)', workflow.read_text(), re.MULTILINE)
            self.assertTrue(uses, workflow.name)
            for reference in uses:
                self.assertRegex(reference, pinned, '{}: {}'.format(workflow.name, reference))
