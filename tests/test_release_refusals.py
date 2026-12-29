"""Each fault in isolation, with every expected gap, limit, state and exit code."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_release import CAPABILITIES, NO_PILOT, TASKS, ReadinessTest, capabilities, fixture_pilot, release  # noqa: E402

COMBINATIONS = ('ubuntu-latest/3.10', 'ubuntu-latest/3.13', 'macos-latest/3.10', 'macos-latest/3.13')
EXERCISES = ('installation', 'approved_change', 'code_review', 'handoff', 'upgrade', 'recovery')
METRICS = ('onboarding_minutes', 'approval_wait_minutes', 'rework_count', 'post_close_defects', 'false_blocks')
CATEGORIES = ('data-loss', 'incorrect-gating', 'authentication-bypass-claim', 'matrix-test-failure',
              'broken-install-update-recovery')
PILOT, CI, DEFECTS = 'docs/pilots/small.json', 'releases/1.0.0/ci.json', 'releases/1.0.0/defects.json'
INVALID = 'pilot report small.json is invalid: '
CANDIDATE = ('approved_change', 'upgrade', 'recovery')
MALFORMED = 'defects.json has a malformed entry'


class RefusalTests(ReadinessTest):
    def changed(self, relative, keys, value):
        """The file with one value changed, or taken away with None; the file itself with no keys."""
        whole = json.loads((self.root / relative).read_text())
        part = whole
        for key in keys[:-1]:
            part = part[key]
        if not keys:
            whole = value
        elif value is None:
            del part[keys[-1]]
        else:
            part[keys[-1]] = value
        return whole

    def assert_pilot(self, report, code, message):
        path = self.root / 'docs/pilots/small.json'
        self.write_json(path, report)
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            result = release.main(['--root', str(self.root), 'pilot', str(path)])
        self.assertEqual(result, code, out.getvalue() + err.getvalue())
        self.assertIn(message, err.getvalue() if code else out.getvalue())
        self.assertNotIn('counts as a real pilot', out.getvalue())

    def test_pilot_validation_checks_versions_without_promising_release_credit(self):
        for step in CANDIDATE:
            for version in (None, [], 'v1.0.0', '1.0.0-rc.1', '0.9.0', '1.0.0'):
                with self.subTest(step=step, version=version):
                    pilot = fixture_pilot('small-one', 'small-team', 'Importer feature.')
                    exercise = pilot['exercises'][step]
                    if version is None:
                        del exercise['framework_version']
                    else:
                        exercise['framework_version'] = version
                    if version in ('0.9.0', '1.0.0'):
                        self.assert_pilot(pilot, 0, 'release-readiness')
                    else:
                        self.assert_pilot(pilot, 1, f'exercise {step} framework_version must be MAJOR.MINOR.PATCH')

    def refuses(self, relative, cases):
        """One change per case. Restore even when an assertion fails."""
        before = (self.root / relative).read_text()
        for keys, value, *gaps in cases:
            with self.subTest(keys=keys, value=value):
                self.write_json(relative, self.changed(relative, keys, value))
                limits = ['small-team'] if any(gap.startswith(NO_PILOT) for gap in gaps) else []
                self.assert_readiness(*gaps, limits=limits)
            self.write(relative, before)
        self.assert_readiness()

    def test_a_pilot_that_does_not_count(self):
        unreviewed = 'the report has not been reviewed by a human'
        invalid = [(('human_review', 'reviewed'), value, unreviewed) for value in (None, False, 'yes')]
        invalid += [(('human_review', 'reviewer_role'), '', 'human_review.reviewer_role is required'),
                    (('human_review', 'evidence_ref'), None, 'human_review.evidence_ref is required'),
                    (('participants', 0, 'consent'), False, 'every human participant must have given consent')]
        invalid += [(('human_review', 'reviewer_role'), role, 'reviewer_role must match a human participant')
                    for role in ('implementer', 'stranger')]
        invalid += [(('exercises', name), None, f'exercise {name} was not carried out') for name in EXERCISES]
        for name in METRICS:
            requirement = 'finite and non-negative' if name.endswith('_minutes') else 'a non-negative integer'
            invalid.append((('metrics', name), None, f'metric {name} must be {requirement}'))
        invalid += [(('format_version',), True, 'pilot report must be an object with format_version 1'),
                    (('date_range',), [1], 'date_range.from must be YYYY-MM-DD'),
                    (('exercises',), [1], 'exercise installation was not carried out'),
                    (('metrics',), [1], 'metric onboarding_minutes must be finite and non-negative'),
                    (('human_review',), [1], unreviewed),
                    (('kind',), [1], 'kind must be real or synthetic'),
                    (('context',), [1], 'context must be one of small-team, team, one-cli-team, several-computers'),
                    ((), [], 'pilot report must be an object with format_version 1')]
        invalid += [(('exercises', name, 'framework_version'), value,
                     f'exercise {name} framework_version must be MAJOR.MINOR.PATCH')
                    for name in CANDIDATE for value in (None, [], 'v1.0.0', '1.0.0-rc.1')]
        cases = [(keys, value, INVALID + reason, NO_PILOT) for keys, value, reason in invalid]
        cases += [(('kind',), 'synthetic', NO_PILOT)]
        cases += [(('exercises', name, 'framework_version'), '0.9.0',
                   NO_PILOT + f' that ended on 1.0.0: small-one did {name} on another') for name in CANDIDATE]
        cases += [(('unresolved_issues',), [{'summary': 'it lost a file', 'severity': 'blocker'}],
                   'unresolved release blocker: pilot small-one: it lost a file')]
        self.refuses(PILOT, cases)

    def test_judged_adapters_determine_which_clis_are_supported(self):
        data = capabilities.load()
        data['adapters']['another-cli'] = data['adapters'].pop('antigravity')
        self.write_json(CAPABILITIES, data)
        self.write(capabilities.DOCUMENT, capabilities.render(data))
        self.ci(self.commit('different adapters and matching matrix'))
        pilot = fixture_pilot('small-one', 'small-team', 'Importer feature.')
        with self.subTest('added'):
            pilot['participants'][0]['cli'] = 'another-cli'
            self.write_json(PILOT, pilot)
            self.assert_readiness()
        with self.subTest('removed'):
            pilot['participants'][0]['cli'] = 'antigravity'
            self.write_json(PILOT, pilot)
            self.assert_readiness(INVALID + 'unknown CLI: antigravity', NO_PILOT, limits=['small-team'])

    def test_calendar_dates_and_finite_measurements(self):
        self.write_json(PILOT, self.changed(PILOT, ('date_range',), {'from': '2026-01-01', 'to': '2026-03-01'}))
        for edge in ('from', 'to'):
            self.refuses(PILOT, [(('date_range', edge), f'2026-02-{day}', INVALID +
                                  f'date_range.{edge} must be YYYY-MM-DD', NO_PILOT) for day in (29, 30, 31)])
        before = (self.root / PILOT).read_text()
        for name in METRICS:
            minutes = name.endswith('_minutes')
            requirement = 'finite and non-negative' if minutes else 'a non-negative integer'
            literals = ['NaN', '1e400', 'true', '-1']
            if not minutes:
                literals.extend(('0.5', '1.0'))
            for literal in literals:
                with self.subTest(metric=name, literal=literal):
                    report = self.changed(PILOT, ('metrics', name), 'NUMBER')
                    self.write(PILOT, json.dumps(report).replace('"NUMBER"', literal))
                    self.assert_readiness(INVALID + f'metric {name} must be {requirement}', NO_PILOT,
                                          limits=['small-team'])
                self.write(PILOT, before)
        pilot = fixture_pilot('small-one', 'small-team', 'Importer feature.')
        pilot['date_range'] = {'from': '2024-02-29', 'to': '2024-03-01'}
        pilot['metrics']['approval_wait_minutes'] = 1.5
        self.write_json(PILOT, pilot)
        self.assert_readiness()

    def test_surrounding_spaces_do_not_change_evidence(self):
        fields = [('date_range', 'from'), ('date_range', 'to'), ('framework_version',)]
        fields += [('exercises', name, 'framework_version') for name in CANDIDATE]
        for keys in fields:
            with self.subTest(keys=keys):
                pilot = fixture_pilot('small-one', 'small-team', 'Importer feature.')
                field = pilot
                for key in keys[:-1]:
                    field = field[key]
                field[keys[-1]] = ' ' + field[keys[-1]] + ' '
                self.write_json(PILOT, pilot)
                self.assert_readiness()
        self.write_json(PILOT, fixture_pilot('small-one', 'small-team', 'Importer feature.'))
        for name in COMBINATIONS:
            with self.subTest(system=name):
                self.ci(self.code)
                system = ' Ubuntu 24.04 ' if name.startswith('ubuntu') else ' macOS 15 '
                self.write_json(CI, self.changed(CI, ('ran_on', name, 'system'), system))
                self.assert_readiness()

    def test_an_older_pilot_neither_counts_nor_hides_its_blocker(self):
        older = fixture_pilot('older-one', 'small-team', 'An older feature.')
        older['exercises']['upgrade']['framework_version'] = '0.9.0'
        self.write_json('docs/pilots/older.json', older)
        self.assert_readiness()
        older['unresolved_issues'] = [{'summary': 'still open', 'severity': 'blocker'}]
        self.write_json('docs/pilots/older.json', older)
        self.assert_readiness('unresolved release blocker: pilot older-one: still open')

    def test_ci_that_does_not_count(self):
        def where(name):
            return f'CI evidence does not name where {name} ran, its system and its architecture'

        twin = self.git('commit-tree', 'HEAD^{tree}', '-m', 'the same files, in no line of the candidate')
        revision = 'CI evidence: CI revision '
        head = self.git('rev-parse', 'HEAD')
        cases = [(('revision',), '0' * 40, revision + 'is not a commit in this repository: ' + '0' * 40),
                 (('revision',), twin, revision + 'is not an ancestor of candidate ' + head),
                 (('revision',), [], revision + 'must be a full Git object id'),
                 (('revision',), None, revision + 'must be a full Git object id'),
                 ((), [], 'mandatory CI evidence: ci.json must be an object'),
                 (('results',), [], *('CI did not succeed on ' + name for name in COMBINATIONS)),
                 (('ran_on',), [], *(where(name) for name in COMBINATIONS))]
        cases += [(('run_reference',), value, 'CI evidence names no run') for value in (None, '', ' ', True, 7)]
        for name in COMBINATIONS:
            other = 'Ubuntu 24.04' if name.startswith('macos') else 'macOS 15'
            cases += [(('results', name), value, 'CI did not succeed on ' + name) for value in (None, 'failure', True)]
            cases += [(('ran_on', name), None, where(name)), (('ran_on', name, 'where'), None, where(name))]
            cases += [(('ran_on', name, 'system'), value, where(name)) for value in (True, ' ', 'Windows 11', other)]
            cases += [(('ran_on', name, 'architecture'), value, where(name)) for value in (64, '')]
        self.refuses(CI, cases)

    def test_defects_that_block(self):
        def defect(**fields):
            return [dict({'id': 'D-1', 'summary': 'a fault', 'status': 'open', 'severity': 'minor'}, **fields)]

        cases = [((), defect(category=name), f'unresolved release blocker: a fault ({name})') for name in CATEGORIES]
        blocker = 'unresolved release blocker: a fault (other)'
        missing = 'resolved defect without a disposition: a fault'
        cases += [((), defect(category='other', severity=value), blocker) for value in ('blocker', 'blocker ')]
        cases += [((), {}, MALFORMED), ((), [[]], MALFORMED), ((), defect(category=[]), MALFORMED)]
        cases += [((), defect(category='other', severity=value), MALFORMED) for value in ('', 'blockr', True, [], None)]
        cases += [((), [{'category': 'other', 'summary': 'fault', 'status': 'open'}], MALFORMED)]
        cases += [((), defect(category='other', status='resolved', disposition=value), missing)
                  for value in (True, ['fixed'], 7, ' ')]
        cases += [((), defect(category='other', status='resolved', summary=value), MALFORMED)
                  for value in (['fault'], True, 7, ' ')]
        self.refuses(DEFECTS, cases)
        (self.root / DEFECTS).unlink()
        with self.subTest('missing register'):
            self.assert_readiness(f'register of defects: {DEFECTS} not found')
        self.write(DEFECTS, '{not json')
        with self.assertRaises(ValueError) as error:
            json.loads('{not json')
        self.assert_readiness(f'register of defects: {DEFECTS} is not valid JSON: {error.exception}')

    def test_valid_other_defects_can_stay_open_below_blocker_severity(self):
        for severity in ('minor', 'major'):
            with self.subTest(severity=severity):
                self.write_json(DEFECTS, [{'category': 'other', 'summary': 'a fault', 'status': 'open',
                                           'severity': severity}])
                self.assert_readiness()

    def test_a_milestone_task_that_is_open_or_absent(self):
        for number in (1, 19, 25, 26, 27):
            line = '- [x] **T{0}** — task {0}\n'.format(number)
            for text, gap in ((line.replace('[x]', '[ ]'), 'not checked: T'), ('', 'not found in tasks.md: T')):
                with self.subTest(number=number, text=text):
                    self.assertIn(line, TASKS)
                    self.write(release.SPEC_TASKS, TASKS.replace(line, text))
                    self.assert_readiness(f'milestone tasks {gap}{number}')

    def test_a_root_that_says_no_version(self):
        for text in ('[]', '{}', '{not json'):
            with self.subTest(text=text):
                self.write(release.VERSIONS, text)
                self.ci(self.commit('no version'))
                self.assert_readiness('framework_version is None, not 1.0.0')


if __name__ == '__main__':
    unittest.main()
