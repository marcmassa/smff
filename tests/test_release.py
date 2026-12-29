"""Pilot report validation and offline release readiness (T25)."""
import copy
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / '.agents/lib'))

import capabilities  # noqa: E402
import release  # noqa: E402

EXAMPLE = json.loads((ROOT / 'docs/pilots/example-synthetic.json').read_text())
CAPABILITIES = '.agents/schemas/capabilities.json'
OPTIONAL_CONTEXTS = {'team': 'team', 'one-cli': 'one-cli-team', 'computers': 'several-computers'}
NO_PILOT = 'no reviewed real pilot report for the small-team context'
TASKS = ''.join('- [x] **T{}** — task {}\n'.format(n, n) for n in range(1, 28)) + '- [ ] **T28** — later\n'


def fixture_pilot(identifier, context, summary):
    """Fixture data for the validator. Made inside a temporary directory, never shipped."""
    report = copy.deepcopy(EXAMPLE)
    report.update(id=identifier, kind='real', context=context, work_summary=summary)
    report['human_review'] = {'reviewed': True, 'reviewer_role': 'maintainer', 'evidence_ref': 'fixture review'}
    for name in ('approved_change', 'upgrade', 'recovery'):
        report['exercises'][name]['framework_version'] = '1.0.0'
    if context != 'small-team':
        report['participants'] = [
            {'role': 'maintainer', 'kind': 'human', 'cli': 'claude-code', 'consent': True},
            {'role': 'developer', 'kind': 'human', 'cli': 'cursor', 'consent': True},
            {'role': 'implementer', 'kind': 'agent', 'cli': 'cursor'}]
    if context == 'one-cli-team':
        report['participants'][1]['cli'] = 'claude-code'
    if context == 'several-computers':
        report['computers'] = 2
    return report


class PilotReportTests(unittest.TestCase):
    def invalid(self, message, **changes):
        report = copy.deepcopy(EXAMPLE)
        for key, value in changes.items():
            target = report
            parts = key.split('__')
            for part in parts[:-1]:
                target = target[part]
            if value is None:
                target.pop(parts[-1], None)
            else:
                target[parts[-1]] = value
        with self.assertRaisesRegex(ValueError, message):
            release.validate_pilot(report)

    def test_shipped_example_is_valid_and_labeled_synthetic(self):
        self.assertEqual(release.validate_pilot(copy.deepcopy(EXAMPLE))['kind'], 'synthetic')
        self.assertIn('SYNTHETIC', EXAMPLE['work_summary'])
        kinds = {name: report and report['kind'] for name, report, _error in release.pilot_reports(ROOT)}
        self.assertEqual(kinds['example-synthetic.json'], 'synthetic')

    def test_every_report_of_this_repository_is_valid(self):
        self.assertEqual([(name, error) for name, _report, error in release.pilot_reports(ROOT) if error], [])

    def test_missing_or_invalid_fields_are_rejected(self):
        self.invalid('kind must be', kind='pilot')
        self.invalid('context must be', context='solo')
        self.invalid('context must be', context=['team'])
        for day in ('yesterday', '20261210', '2026-W50-4'):
            self.invalid('YYYY-MM-DD', date_range__from=day)
        self.invalid('ends before it starts', date_range__to='2020-01-01')
        self.invalid('framework_version', framework_version='latest')
        self.invalid('work_summary is required', work_summary=' ')
        self.invalid('baseline is required', baseline=None)
        self.invalid('exercise handoff was not carried out', exercises__handoff__done=False)
        self.invalid('exercise recovery was not carried out', exercises__recovery=None)
        self.invalid('exercise upgrade notes', exercises__upgrade__notes='')
        self.invalid('metric false_blocks', metrics__false_blocks=None)
        self.invalid('metric rework_count', metrics__rework_count=-1)
        self.invalid('unresolved_issues must be a list', unresolved_issues=None)
        self.invalid('needs a severity', unresolved_issues=[{'summary': 'x', 'severity': 'tiny'}])
        self.invalid('not been reviewed by a human', kind='real')

    def test_participants_must_fit_the_context_and_consent(self):
        human = {'role': 'maintainer', 'kind': 'human', 'cli': 'claude-code', 'consent': True}
        agent = {'role': 'implementer', 'kind': 'agent', 'cli': 'claude-code'}
        self.invalid('at least one human and one agent', participants=[human])
        self.invalid('must have given consent', participants=[dict(human, consent=False), agent])
        self.invalid('unknown CLI', participants=[dict(human, cli='notepad'), agent])
        self.invalid('two humans and two supported CLIs', context='team', participants=[human, agent])
        self.invalid('two humans and two supported CLIs', context='team',
                     participants=[human, dict(human, role='developer'), dict(agent, cli='cursor')])
        self.invalid('two humans who use one CLI', context='one-cli-team', participants=[
            {'role': role, 'kind': 'human', 'consent': True} for role in ('maintainer', 'developer')])
        self.invalid('two humans who use one CLI', context='one-cli-team',
                     participants=[human, dict(human, cli='cursor'), agent])
        self.invalid('two computers or more', context='several-computers', computers=1)
        self.invalid('two humans and two supported CLIs', context='team',
                     participants=[human, dict(human, role='developer'), agent])
        release.validate_pilot(fixture_pilot('team-ok', 'team', 'x'))


class ReadinessTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='harness-release-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve() / 'repo'
        self.write(release.SPEC_TASKS, TASKS)
        self.write(CAPABILITIES, (ROOT / CAPABILITIES).read_text())
        self.write(capabilities.DOCUMENT, capabilities.render())
        self.write('src/app.py', 'print(1)\n')
        self.framework('1.0.0')
        self.git('init', '-q')
        self.code = self.commit('candidate code')
        self.write_json('docs/pilots/small.json', fixture_pilot('small-one', 'small-team', 'Importer feature.'))
        self.write_json('docs/pilots/team.json', fixture_pilot('team-one', 'team', 'Billing migration.'))
        self.write_json('docs/pilots/one-cli.json', fixture_pilot('one-cli', 'one-cli-team', 'Search page.'))
        self.write_json('docs/pilots/computers.json', fixture_pilot('computers', 'several-computers', 'Reports.'))
        self.write_json('releases/1.0.0/defects.json', [])
        self.ci(self.code)
        self.commit('evidence')

    def framework(self, version):
        self.write_json(release.VERSIONS, {'framework_version': version})

    def git(self, *args):
        env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
        result = subprocess.run(['git', '-C', str(self.root), '-c', 'user.name=Fixture',
                                 '-c', 'user.email=fixture@example.invalid', '-c', 'commit.gpgsign=false',
                                 '-c', 'core.hooksPath=/dev/null'] + list(args), env=env, text=True,
                                capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def commit(self, message):
        self.git('add', '-A')
        self.git('commit', '-q', '-m', message)
        return self.git('rev-parse', 'HEAD')

    def write(self, relative, text):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def write_json(self, relative, value):
        self.write(relative, json.dumps(value, indent=2) + '\n')

    def ci(self, revision, places=None, **results):
        matrix = {name: 'success' for name in release.schema()['release']['ci_matrix']}
        systems = {'ubuntu': 'Ubuntu 24.04', 'macos': 'macOS 15'}
        ran_on = {name: {'where': 'hosted', 'system': systems[name.split('-')[0]], 'architecture': 'arm64'}
                  for name in matrix}
        matrix.update(results)
        ran_on.update(places or {})
        self.write_json('releases/1.0.0/ci.json', {'revision': revision, 'results': matrix, 'ran_on': ran_on,
                                                   'run_reference': 'fixture run'})

    def assert_readiness(self, *gaps, limits=()):
        """Judge one snapshot through the command, including the exact diagnostics it writes."""
        path = self.root / 'releases/1.0.0/readiness.json'
        path.unlink(missing_ok=True)
        with redirect_stdout(io.StringIO()) as output:
            code = release.main(['--root', str(self.root), 'readiness', '1.0.0', '--write'])
        report = json.loads(path.read_text())
        self.assertEqual(report['status'], 'release-candidate' if gaps else 'ready', report)
        self.assertEqual(code, 1 if gaps else 0, output.getvalue())
        self.assertCountEqual(report['missing'], gaps)
        blockers = sum(gap.startswith('unresolved release blocker: ') for gap in gaps)
        self.assertEqual(report['unresolved_blockers'], blockers)
        contexts = release.schema()['pilot']['contexts']
        expected = [f'no real pilot covered the {name} context: {contexts[name]}' for name in limits]
        self.assertCountEqual(report['limits'], expected)
        return report


class ReadinessTests(ReadinessTest):
    def test_complete_evidence_is_ready_and_nothing_is_published(self):
        report = release.readiness(self.root, '1.0.0')
        self.assertEqual((report['status'], report['missing']), ('ready', []))
        self.assertEqual(report['limits'], [])
        self.assertIn('explicit authorization', report['publication'])
        self.assertEqual(self.git('tag'), '')
        code = release.main(['--root', str(self.root), 'readiness', '1.0.0', '--write'])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads((self.root / 'releases/1.0.0/readiness.json').read_text())['status'], 'ready')
        self.assertEqual(self.git('tag'), '')
        self.assertEqual(release.readiness(self.root, '1.0.0')['status'], 'ready')

    def test_a_missing_small_team_pilot_leaves_a_release_candidate_with_the_gap_named(self):
        (self.root / 'docs/pilots/small.json').unlink()
        self.assert_readiness(NO_PILOT, limits=['small-team'])

    def test_a_context_that_is_not_required_is_a_limit_and_never_a_gap(self):
        self.assertEqual(release.schema()['pilot']['required_contexts'], ['small-team'])
        for name, context in OPTIONAL_CONTEXTS.items():
            path = self.root / f'docs/pilots/{name}.json'
            before = path.read_text()
            with self.subTest(context=context):
                path.unlink()
                report = self.assert_readiness(limits=[context])
                self.assertIn('  limits: ' + report['limits'][0], release.render(report).splitlines())
            path.write_text(before)

    def test_older_optional_reports_leave_each_context_uncovered(self):
        for name, context in OPTIONAL_CONTEXTS.items():
            path = self.root / f'docs/pilots/{name}.json'
            before = path.read_text()
            for step in ('approved_change', 'upgrade', 'recovery'):
                with self.subTest(context=context, step=step):
                    report = json.loads(before)
                    report['exercises'][step]['framework_version'] = '0.9.0'
                    self.write_json(path, report)
                    self.assert_readiness(limits=[context])
            path.write_text(before)

    def test_one_cli_needs_a_cli_from_each_human(self):
        for index in (0, 1):
            with self.subTest(index=index):
                pilot = fixture_pilot('one-cli', 'one-cli-team', 'Search page.')
                del pilot['participants'][index]['cli']
                self.write_json('docs/pilots/one-cli.json', pilot)
                self.assert_readiness('pilot report one-cli.json is invalid: a one-cli-team pilot needs '
                                      'at least two humans who use one CLI', limits=['one-cli-team'])

    def test_matrix_comes_from_the_judged_root(self):
        data = capabilities.load()
        data['native_validation'] = 'Different validation in this project.'
        self.write_json(CAPABILITIES, data)
        self.ci(self.commit('capabilities changed'))
        with self.subTest('stale'):
            self.assert_readiness('compatibility matrix document is out of date')
        self.write(capabilities.DOCUMENT, capabilities.render(data))
        self.ci(self.commit('matrix regenerated'))
        with self.subTest('current'):
            self.assert_readiness()

    def test_pilots_accept_the_adapters_in_capabilities(self):
        pilot = fixture_pilot('small-one', 'small-team', 'Importer feature.')
        adapters = capabilities.load()['adapters']
        self.assertIn('antigravity', adapters)
        for cli in adapters:
            with self.subTest(cli=cli):
                pilot['participants'][0]['cli'] = cli
                self.write_json('docs/pilots/small.json', pilot)
                self.assert_readiness()

    def test_another_framework_version_of_the_root_that_is_judged_is_refused(self):
        self.framework('0.9.0')
        self.ci(self.commit('another version'))
        self.assert_readiness('framework_version is 0.9.0, not 1.0.0')

    def test_synthetic_and_invalid_reports_never_count(self):
        for name, context in (('small', 'small-team'), ('team', 'team')):
            self.write_json('docs/pilots/{}.json'.format(name),
                            dict(fixture_pilot(name + '-one', context, 'x'), kind='synthetic'))
        limits = ['small-team', 'team']
        self.assert_readiness(NO_PILOT, limits=limits)
        broken = fixture_pilot('team-one', 'team', 'x')
        broken['human_review']['reviewed'] = False
        self.write_json('docs/pilots/team.json', broken)
        self.assert_readiness(NO_PILOT, 'pilot report team.json is invalid: the report has not been reviewed by a human',
                              limits=limits)
        self.write('docs/pilots/team.json', '{not json')
        with self.assertRaises(ValueError) as error:
            json.loads('{not json')
        self.assert_readiness(NO_PILOT, f'pilot report team.json is invalid: team.json is not valid JSON: {error.exception}',
                              limits=limits)

    def test_two_pilots_must_describe_distinct_work(self):
        self.write_json('docs/pilots/team.json', fixture_pilot('team-one', 'team', ' importer  Feature. '))
        self.assert_readiness('pilot reports must describe distinct work')

    def test_unchecked_milestone_task_blocks(self):
        self.write(release.SPEC_TASKS, TASKS.replace('- [x] **T19**', '- [ ] **T19**'))
        self.assert_readiness('milestone tasks not checked: T19')

    def test_ci_must_be_green_on_every_combination_for_the_candidate(self):
        self.ci(self.code, **{'macos-latest/3.10': 'failure'})
        self.assert_readiness('CI did not succeed on macos-latest/3.10')
        (self.root / 'releases/1.0.0/ci.json').unlink()
        self.assert_readiness('mandatory CI evidence: releases/1.0.0/ci.json not found')
        self.ci('0' * 40)
        self.assert_readiness('CI evidence: CI revision is not a commit in this repository: ' + '0' * 40)
        self.ci(self.code)
        self.write('src/app.py', 'print(2)\n')
        self.commit('code changed after CI')
        self.assert_readiness(f'code changed after the CI run ({self.code[:12]}): src/app.py')

    def test_ci_evidence_names_where_each_combination_ran(self):
        own = {'where': 'maintainer', 'system': 'Ubuntu 24.04 in a container', 'architecture': 'arm64'}
        self.ci(self.code, {'ubuntu-latest/3.10': own})
        self.assert_readiness()
        for wrong in (None, 'hosted', dict(own, where='somewhere'), dict(own, where=['hosted']),
                      dict(own, system=' '), dict(own, architecture=None)):
            with self.subTest(wrong):
                self.ci(self.code, {'ubuntu-latest/3.10': wrong})
                self.assert_readiness('CI evidence does not name where ubuntu-latest/3.10 ran, '
                                      'its system and its architecture')

    def test_stale_matrix_and_uncommitted_code_block(self):
        self.write(capabilities.DOCUMENT, 'stale\n')
        self.assert_readiness('compatibility matrix document is out of date',
                              'uncommitted changes outside evidence paths: docs/compatibility.md')
        self.write(capabilities.DOCUMENT, capabilities.render())
        self.write('src/new.py', 'x = 1\n')
        self.assert_readiness('uncommitted changes outside evidence paths: src/new.py')

    def test_open_blocker_is_not_waived_by_its_severity_label(self):
        defect = {'id': 'D-1', 'summary': 'update overwrote a user file', 'category': 'data-loss',
                  'status': 'open', 'severity': 'minor'}
        self.write_json('releases/1.0.0/defects.json', [defect])
        report = release.readiness(self.root, '1.0.0')
        self.assertEqual(report['unresolved_blockers'], 1)
        self.assert_readiness('unresolved release blocker: update overwrote a user file (data-loss)')
        self.write_json('releases/1.0.0/defects.json', [dict(defect, status='resolved')])
        self.assert_readiness('resolved defect without a disposition: update overwrote a user file')
        self.write_json('releases/1.0.0/defects.json',
                        [dict(defect, status='resolved', disposition='fixed in abc123, test added')])
        self.assert_readiness()
        self.write_json('releases/1.0.0/defects.json', [{'summary': 'x', 'status': 'unknown'}])
        self.assert_readiness('defects.json has a malformed entry')

    def test_pilot_blocker_issue_blocks(self):
        report = fixture_pilot('team-one', 'team', 'Billing migration.')
        report['unresolved_issues'] = [{'summary': 'rollback left a stale file', 'severity': 'blocker'}]
        self.write_json('docs/pilots/team.json', report)
        self.assert_readiness('unresolved release blocker: pilot team-one: rollback left a stale file')


class RepositoryStateTests(unittest.TestCase):
    def test_ready_and_missing_agree_whatever_this_repository_has(self):
        report = release.readiness(ROOT, '1.0.0')
        self.assertEqual(report['status'], 'release-candidate' if report['missing'] else 'ready')
        self.assertFalse([item for item in report['missing'] if 'the team context' in item])

    def test_commands_are_dispatched(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_') and k != 'ROOT_DIR'}
        ok = subprocess.run([str(ROOT / '.agents/bootstrap.sh'), 'pilot-validate',
                             'docs/pilots/example-synthetic.json'], text=True, capture_output=True,
                            env=env, cwd=str(ROOT))
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertIn('never counts as a real pilot', ok.stdout)
        ready = subprocess.run([str(ROOT / '.agents/bootstrap.sh'), 'release-readiness', '1.0.0'],
                               text=True, capture_output=True, env=env, cwd=str(ROOT))
        lines = ready.stdout.splitlines()
        missing = any(line.startswith('  missing: ') for line in lines)
        self.assertEqual((ready.returncode, lines[0]),
                         (1, 'release 1.0.0 — release-candidate') if missing else (0, 'release 1.0.0 — ready'))


if __name__ == '__main__':
    unittest.main()
