"""Spec directories named `<ID>-<name>`: the resolver, and the briefs and other readers in each form.

Each reader runs with the new form alone, the legacy form alone, and both present (the legacy directory
then holds a decoy that must never be read). The workflow gates and the trusted-candidate checks are in
test_spec_dir_gates.py.
"""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from workflow_support import ROOT, clean_env

sys.path.insert(0, str(ROOT / '.agents/lib'))

import continuous  # noqa: E402
import session_brief  # noqa: E402
import spec_check  # noqa: E402
import spec_paths  # noqa: E402
import trace  # noqa: E402
import work_brief  # noqa: E402

FEATURE = {'id': 'F-1', 'name': 'sample', 'status': 'in_progress', 'sdd': True, 'title': 'Sample'}
NEW, LEGACY = 'specs/F-1-sample', 'specs/sample'
REQUIREMENTS = ('# Requirements\n\n### R1 — Accept\n- WHEN a file arrives, the service SHALL store it.\n\n'
                '### R2 — Refuse\n- IF the file is too large, THEN the service SHALL answer 413.\n')
DESIGN = '# Design\n\n## Affected Files\n\n| File | Change |\n|---|---|\n| `src/intake.py` | create |\n'
TASKS = ('# Tasks\n\n## Phase 1 — Intake\n\n- [x] **T1** — Store the file _(R1)_\n'
         '- [ ] **T2** — Refuse large files _(R2)_\n')
DECOY = {'requirements.md': '### R9 — Decoy\n- The service SHALL be the decoy.\n',
         'design.md': '# Decoy design\n', 'tasks.md': '## Phase 1 — Decoy\n\n- [ ] **T9** — Decoy work _(R9)_\n'}


def write(root, relative, content):
    path = Path(root) / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding='utf-8')
    return path


class Fixture(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='harness-specdirs-')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def write(self, relative, content):
        return write(self.root, relative, content)


class ResolverTests(Fixture):
    def spec(self, relative):
        (self.root / relative).mkdir(parents=True)

    def test_the_name_is_the_id_a_hyphen_and_the_name(self):
        self.assertEqual(spec_paths.spec_dir_name({'id': 'FEAT-010', 'name': 'web-foundation'}),
                         'FEAT-010-web-foundation')
        self.assertEqual(spec_paths.spec_dir_relative({'id': 'S7-036', 'name': 'license-use-verdict'},
                                                      '.kiro/specs'), '.kiro/specs/S7-036-license-use-verdict')
        with self.assertRaisesRegex(ValueError, 'id and name'):
            spec_paths.spec_dir_name({'name': 'no-id'})

    def test_new_form_only(self):
        self.spec(NEW)
        self.assertEqual(spec_paths.find_spec_dir(self.root, FEATURE), self.root / NEW)
        self.assertEqual(spec_paths.gate_spec_dir(self.root, FEATURE), NEW)
        self.assertEqual(spec_paths.accepted_spec_dirs(self.root, FEATURE), (NEW,))

    def test_legacy_form_only_is_still_found_and_accepted(self):
        self.spec(LEGACY)
        self.assertEqual(spec_paths.find_spec_dir(self.root, FEATURE), self.root / LEGACY)
        self.assertEqual(spec_paths.gate_spec_dir(self.root, FEATURE), LEGACY)
        self.assertEqual(spec_paths.accepted_spec_dirs(self.root, FEATURE), (NEW, LEGACY))

    def test_with_both_the_new_form_wins_and_the_legacy_one_is_no_longer_accepted(self):
        self.spec(NEW)
        self.spec(LEGACY)
        self.assertEqual(spec_paths.find_spec_dir(self.root, FEATURE), self.root / NEW)
        self.assertEqual(spec_paths.gate_spec_dir(self.root, FEATURE), NEW)
        self.assertEqual(spec_paths.accepted_spec_dirs(self.root, FEATURE), (NEW,))

    def test_with_neither_a_new_spec_goes_to_the_new_form(self):
        self.assertIsNone(spec_paths.find_spec_dir(self.root, FEATURE))
        self.assertEqual(spec_paths.resolve_spec_dir(self.root, FEATURE), self.root / NEW)
        self.assertEqual(spec_paths.gate_spec_dir(self.root, FEATURE), NEW)

    def test_other_bases_and_markers(self):
        self.spec('.kiro/specs/F-1-sample')
        self.spec(LEGACY)
        self.assertEqual(spec_paths.find_spec_dir(self.root, FEATURE), self.root / '.kiro/specs/F-1-sample')
        self.write(LEGACY + '/tasks.md', TASKS)
        self.assertEqual(spec_paths.find_spec_dir(self.root, FEATURE, marker='tasks.md'), self.root / LEGACY)
        self.assertEqual(spec_paths.find_spec_dir(self.root, FEATURE, bases=('specs',)), self.root / LEGACY)

    def test_a_directory_name_leads_back_to_its_feature_in_either_form(self):
        features = [FEATURE, {'id': 'F-2', 'name': 'other'}]
        self.assertIs(spec_paths.feature_for_dir(features, 'F-1-sample'), FEATURE)
        self.assertIs(spec_paths.feature_for_dir(features, 'sample'), FEATURE)
        self.assertIsNone(spec_paths.feature_for_dir(features, 'F-9-unknown'))

    def test_the_command_prints_the_directory_relative_to_the_root(self):
        self.write('feature_list.json', json.dumps({'features': [FEATURE]}))
        script = ROOT / '.agents/lib/spec_paths.py'
        run = lambda *args: subprocess.run(['python3', str(script), '--root', str(self.root)] + list(args),
                                           capture_output=True, text=True)
        self.assertEqual(run('F-1').stdout.strip(), NEW)
        self.spec(LEGACY)
        self.assertEqual(run('sample').stdout.strip(), LEGACY)
        self.assertEqual(run('F-9').returncode, 1)


class FormMixin(object):
    """Writes the sample spec in one form; with both, the legacy directory holds a decoy."""
    FORM = 'new'

    def expected(self):
        return LEGACY if self.FORM == 'legacy' else NEW

    def setUp(self):
        super().setUp()
        self.write('feature_list.json', json.dumps({'features': [FEATURE, {'id': 'F-2', 'name': 'other',
                                                                            'status': 'pending'}]}))
        self.write('.agents/agentic.json', json.dumps({'steering': []}))
        for name, content in (('requirements.md', REQUIREMENTS), ('design.md', DESIGN), ('tasks.md', TASKS)):
            self.write('{}/{}'.format(self.expected(), name), content)
            if self.FORM == 'both':
                self.write('{}/{}'.format(LEGACY, name), DECOY[name])

    def assert_no_decoy(self, text):
        self.assertNotIn('Decoy', text)
        self.assertNotIn('R9', text)


class ConsumerChecks(FormMixin):
    def test_session_brief(self):
        text = session_brief.brief(self.root)
        self.assertIn('spec: {}/ · tasks 1/2 · next: T2 — Refuse large files'.format(self.expected()), text)

    def test_phase_brief(self):
        text = work_brief.phase_brief(self.root)
        self.assertIn('`{}/tasks.md`'.format(self.expected()), text)
        self.assertIn('### R2 — Refuse', text)
        self.assert_no_decoy(text)

    def test_review_brief(self):
        text = work_brief.review_brief(self.root, 'F-1')
        self.assertIn(self.expected() + '/requirements.md', text)
        self.assertIn('R2 — Refuse', text)
        self.assert_no_decoy(text)

    def test_spec_check_brief(self):
        text = spec_check.spec_check_brief(self.root, 'F-1')
        self.assertIn(self.expected(), text)
        self.assert_no_decoy(text)

    def test_trace_reads_the_requirements_of_the_resolved_spec(self):
        self.write('tests/test_intake.py', 'def test_r1_stores():\n    pass\n\ndef test_r2_refuses():\n    pass\n')
        report, missing = trace.trace(self.root, 'F-1')
        self.assertEqual(missing, [])
        self.assertIn('2 requirements, 2 with a named test', report)

    def test_a_finished_phase_is_reported_for_the_feature_not_the_directory(self):
        path = self.root / self.expected() / 'tasks.md'
        path.write_text(TASKS.replace('[ ]', '[x]'), encoding='utf-8')
        feature, new = continuous.finished_phases(self.root, self.expected() + '/tasks.md')
        self.assertEqual((feature, new), ('sample', ['Phase 1 — Intake']))

    def test_the_on_spec_created_hook_finds_the_spec(self):
        env = dict(clean_env(), ROOT_DIR=str(self.root), FEATURE_ID='F-1', FEATURE_NAME='sample')
        shutil.copytree(str(ROOT / '.agents/lib'), str(self.root / '.agents/lib'),
                        ignore=shutil.ignore_patterns('__pycache__'))
        result = subprocess.run(['bash', str(ROOT / 'hooks/on-spec-created_validate.sh')], env=env,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn('not found', result.stdout)
        self.assertNotIn('WARN', result.stdout)


class NewFormConsumerTests(ConsumerChecks, Fixture):
    FORM = 'new'


class LegacyFormConsumerTests(ConsumerChecks, Fixture):
    FORM = 'legacy'


class BothFormsConsumerTests(ConsumerChecks, Fixture):
    FORM = 'both'


if __name__ == '__main__':
    unittest.main()
