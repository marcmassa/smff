"""One group of a project (`./check.sh --group NAME`): what it runs, what it says and what it never says."""
import re
import shutil
import unittest

from m1_support import ROOT
from test_check_pace import PaceTest, job

SOURCES = {'paths': ['src/**']}
WARNING = '  [WARN] partial run: only group {} and what it needs; it delivers nothing, ./check.sh does\n'
RULE = '━' * 40


class GroupTests(PaceTest):
    """A project with `check.sh` and nothing of what its other sections look for: they would fail."""
    CHECKS = [job('install', **SOURCES), job('types', group='web', needs=['install'], **SOURCES), job('api', group='api', **SOURCES),
              job('big', group='web', heavy=True), job('whole', group='web', when=['full']), job('alone')]

    def setUp(self):
        super().setUp()
        shutil.copy(str(ROOT / 'check.sh'), str(self.root))
        for name in ('lib', 'schemas'):
            shutil.copytree(str(ROOT / '.agents' / name), str(self.root / '.agents' / name),
                            ignore=shutil.ignore_patterns('__pycache__'))
        (self.root / 'docs').mkdir()  # the module is there only with all its files
        shutil.copy(str(ROOT / 'docs/check-plan.md'), str(self.root / 'docs'))
        (self.root / 'odd.py').write_text('this is no Python\n')
        self.declare(*self.CHECKS)

    def check(self, *options):
        (self.root / 'events').write_text('')
        done = self.command('./check.sh', '--no-color', *options, ok=False)
        self.said = done.stdout + done.stderr
        self.assertNotRegex(self.said, 'All checks passed|check.sh: PASS')
        return done.returncode, sorted(event[1:] for event in self.events() if event[0] == '+')

    def test_r10_it_runs_the_group_and_what_it_needs_and_no_other_section(self):
        self.assertEqual(self.check('--group', 'web'), (0, ['big', 'install', 'types']), self.said)
        self.assertEqual(re.findall('{0}\n  (.*)\n{0}'.format(RULE), self.said), ['Project Checks'])
        self.assertTrue(self.said.endswith(WARNING.format('web')), self.said)
        self.assertNotIn('python-syntax', self.said)
        self.assertEqual(self.check('--group', 'web', '--full'), (0, ['big', 'install', 'types', 'whole']), self.said)

    def test_r10_with_a_check_sh_of_before_it_is_also_partial(self):
        """One that the project changed, and that an update leaves: it goes through every section."""
        text = (self.root / 'check.sh').read_text()
        line = next(line for line in text.splitlines() if '|| continue' in line)
        (self.root / 'check.sh').write_text(text.replace(line, ''))
        self.assertEqual(self.check('--group', 'web')[0], 0)
        self.assertTrue(self.said.endswith(WARNING.format('web')), self.said)

    def test_r10_it_says_that_it_is_partial_also_when_it_is_quiet(self):
        self.assertEqual(self.check('--quiet', '--group', 'web')[0], 0)
        self.assertEqual(self.said, WARNING.format('web') + 'check.sh: PARTIAL, only group web (3 checks passed)\n')
        self.declare(job('bad', 'say=1', 'exit=3', group='web'))
        code, _ran = self.check('--group', 'web', '--quiet')
        self.assertEqual(code, 1)
        self.assertRegex(self.said, r'\n\[FAIL\] bad \(required\): exit 3 \([\d.]+ s\)\nbad 0\n')
        self.assertTrue(self.said.endswith(WARNING.format('web') + 'check.sh: FAIL (run ./check.sh --group web for the full output)\n'),
                        self.said)

    def test_r10_what_passed_in_it_is_not_repeated_at_the_delivery_and_the_rest_is(self):
        (self.root / 'odd.py').unlink()
        self.assertEqual(self.go(options=['--fresh'])[0], 0)
        self.assertEqual(sorted(self.kept('check-cache.json')), ['api', 'install', 'types'])
        self.assertEqual(self.check('--group', 'web'), (0, ['big']))
        self.assertEqual(self.check('--group', 'web', '--fresh'), (0, ['big', 'install', 'types']))
        self.assertEqual((self.go()[0], sorted(event for event in self.events() if event[0] == '+')), (0, ['+alone', '+big']))
        (self.root / 'src/a.txt').write_text('two\n')
        self.assertEqual(self.check('--group', 'api'), (0, ['api']))
        self.assertEqual((self.go()[0], sorted(event for event in self.events() if event[0] == '+')),
                         (0, ['+alone', '+big', '+install', '+types']))

    def test_r10_a_failure_of_a_fresh_run_does_not_leave_the_earlier_pass(self):
        self.declare(job('types', group='web', **SOURCES))
        self.assertEqual(self.check('--group', 'web')[0], 0)
        (self.root / 'job.py').write_text('raise SystemExit(1)\n')  # not in its `paths`
        self.assertEqual(self.check('--group', 'web', '--fresh')[0], 1)
        self.assertEqual(self.check('--group', 'web')[0], 1)

    def test_r10_a_group_that_no_check_says_fails(self):
        for options, reason in ((('--group', 'none'), 'no check says it'), (('--quiet', '--group', 'late'), 'none of its checks is part of')):
            self.declare(*self.CHECKS, job('late', group='late', when=['full']))
            self.assertEqual(self.check(*options), (1, []), self.said)
            self.assertIn('[FAIL] check plan: group {}: {}'.format(options[-1], reason), self.said)
            self.assertIn(WARNING.format(options[-1]), self.said)

    def test_r10_a_project_without_the_plan_fails(self):
        for settings in ({}, {'check_plan': {'enabled': False}}):
            self.save_manifest(self.root, dict(settings, quality_checks=self.CHECKS))
            self.assertEqual(self.check('--group', 'web'), (1, []), self.said)
            self.assertIn('[FAIL] group web: only a project with `check_plan`', self.said)
        self.save_manifest(self.root, {'check_plan': {'enabled': True}, 'quality_checks': self.CHECKS})
        (self.root / '.agents/lib/check_work.py').unlink()
        self.assertEqual(self.check('--group', 'web'), (1, []), self.said)
        self.assertIn("needs the module 'pace', which is not installed", self.said)

    def test_r10_options_that_do_not_go_with_it_run_nothing(self):
        for options in (('--group',), ('--group', ''), ('--group', '--quiet'), ('--quiet', '--group')):
            self.assertEqual(self.check(*options), (2, []))
            self.assertEqual(self.said, 'check.sh: --group needs the name of a group\n')
        for option in ('--py-only', '--ts-only', '--go-only', '--spec-only'):
            self.assertEqual(self.check(option, '--group', 'web'), (2, []))
            self.assertIn('--group does not go with', self.said)

    def test_r10_a_mode_without_project_checks_does_not_make_an_empty_run_pass(self):
        code, out = self.go(options=['--group', 'none', '--mode', 'spec'])
        self.assertEqual((code, out), (1, ''))

    def test_r10_a_group_of_the_environment_changes_nothing(self):
        done = self.command('./check.sh', '--no-color', '--spec-only', env=dict(self.env, CHECK_GROUP='web'), ok=False)
        self.assertIn('  Result\n', done.stdout)

    def test_r10_it_takes_its_turn_on_the_machine(self):
        del self.env['HARNESS_CHECK_SESSION']
        self.assertEqual(self.check('--group', 'api'), (0, ['api']), self.said)
        self.assertRegex(self.said, r'before them, \d+\.\d s waiting for the turn on the machine')


if __name__ == '__main__':
    unittest.main()
