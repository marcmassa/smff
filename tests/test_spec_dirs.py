"""Spec directories named `<ID>-<name>`: the resolver, the briefs and other readers in each form, and `spec-dirs`.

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
import spec_migrate  # noqa: E402
import spec_paths  # noqa: E402
import trace  # noqa: E402
import work_brief  # noqa: E402
import workflow  # noqa: E402

BOOTSTRAP = ROOT / '.agents/bootstrap.sh'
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


class MigrationTest(Fixture):
    """A git repository with a tracked spec, an untracked one, an already new one and references."""

    def git(self, *args):
        base = ['git', '-C', str(self.root), '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
                '-c', 'commit.gpgsign=false', '-c', 'core.hooksPath=/dev/null']
        result = subprocess.run(base + list(args), env=clean_env(), capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def setUp(self):
        super().setUp()
        features = [{'id': 'F-1', 'name': 'alpha', 'status': 'in_progress', 'sdd': True,
                     'description': 'See specs/alpha/.'},
                    {'id': 'F-2', 'name': 'beta', 'status': 'pending', 'sdd': True},
                    {'id': 'F-3', 'name': 'gamma', 'status': 'done', 'sdd': True},
                    {'id': 'F-4', 'name': 'unused', 'status': 'pending', 'sdd': True}]
        for name, design in (('specs/alpha', DESIGN + '\nThe tasks are in specs/alpha/tasks.md.\n'),
                             ('specs/F-3-gamma', DESIGN)):
            self.write(name + '/requirements.md', REQUIREMENTS)
            self.write(name + '/design.md', design)
            self.write(name + '/tasks.md', TASKS)
        digests = spec_migrate._digests(self.root / 'specs/alpha')
        features[0]['spec_approval'] = dict(digests, assurance='recorded-at-transition-not-a-human-decision')
        self.write('feature_list.json', json.dumps({'features': features}, indent=2) + '\n')
        self.write('specs/templates/tasks.md', '# Template\n')
        self.write('progress/progress.md', '\n'.join([
            'Started specs/alpha/ and specs/beta.', 'Path `specs/alpha` closed.', 'Gamma: specs/gamma/design.md.',
            'Untouched: specs/alphabet/ myspecs/alpha specs/alpha-old/ specs/alpha.md specs/betamax',
            'Templates: specs/templates/tasks.md', '']))
        self.write('docs/notes.md', 'Read ./specs/alpha/design.md and .kiro/specs/beta/x.\n')
        self.write('steering/rules.md', 'Specs live in specs/<ID>-<name>/; none named here.\n')
        self.write('README.md', 'Next: specs/beta/tasks.md\n')
        self.write('GEMINI.md', 'Generated copy: specs/alpha/\n')
        self.write('.agents/generated.md', '> AUTOGENERATED from .agents/agentic.json\nspecs/alpha/\n')
        self.write('docs/node_modules/pkg/readme.md', 'specs/alpha/\n')
        (self.root / 'docs/blob.bin').write_bytes(b'\x00\x01specs/alpha/\x00')
        self.write('tests/test_paths.py', "SPEC = 'specs/alpha/tasks.md'\n")
        self.git('init', '-q')
        self.git('add', '-A')
        self.git('commit', '-q', '-m', 'start')
        self.write('specs/beta/requirements.md', REQUIREMENTS)  # untracked

    def snapshot(self):
        return {path.relative_to(self.root).as_posix(): path.read_bytes() for path in sorted(self.root.rglob('*'))
                if path.is_file() and '.git' not in path.relative_to(self.root).parts}

    def read(self, relative):
        return (self.root / relative).read_text(encoding='utf-8')

    def test_the_dry_run_lists_each_legacy_directory_its_new_name_and_its_references(self):
        before = self.snapshot()
        code, lines = spec_migrate.run(self.root)
        text = '\n'.join(lines)
        self.assertEqual(code, 0, text)
        self.assertEqual(self.snapshot(), before, 'a dry run changes nothing')
        self.assertIn('rename specs/alpha/ -> specs/F-1-alpha/ (F-1, git mv)', text)
        self.assertIn('rename specs/beta/ -> specs/F-2-beta/ (F-2, plain rename)', text)
        self.assertIn('already new specs/F-3-gamma/; the old path is still referenced in:', text)
        for expected in ('    progress/progress.md (2)', '    docs/notes.md (1)', '    feature_list.json (1)',
                         '    specs/alpha/design.md [approved spec] (1)', '    README.md (1)'):
            self.assertIn(expected, text)
        for absent in ('GEMINI.md', 'generated.md', 'node_modules', 'blob.bin', 'templates', 'steering/rules.md'):
            self.assertNotIn(absent, text)
        self.assertIn('outside the default scope (only --everywhere rewrites these):\n    tests/test_paths.py (1)', text)
        self.assertIn('summary: 2 to rename, 1 already new, 0 refused', text)

    def test_the_migration_renames_rewrites_and_is_idempotent(self):
        untouched = {name: (self.root / name).read_bytes() for name in (
            'GEMINI.md', '.agents/generated.md', 'docs/node_modules/pkg/readme.md', 'docs/blob.bin',
            'tests/test_paths.py', 'steering/rules.md', 'specs/templates/tasks.md')}
        code, lines = spec_migrate.run(self.root, migrate=True)
        text = '\n'.join(lines)
        self.assertEqual(code, 0, text)
        self.assertFalse((self.root / 'specs/alpha').exists())
        self.assertTrue((self.root / 'specs/F-1-alpha/tasks.md').is_file())
        self.assertTrue((self.root / 'specs/F-2-beta/requirements.md').is_file())
        status = self.git('status', '--porcelain')
        self.assertIn('R  specs/alpha/tasks.md -> specs/F-1-alpha/tasks.md', status, 'tracked: git mv')
        self.assertIn('?? specs/F-2-beta/', status, 'untracked: a plain rename')
        self.assertEqual(self.read('progress/progress.md').splitlines()[:5], [
            'Started specs/F-1-alpha/ and specs/F-2-beta.', 'Path `specs/F-1-alpha` closed.',
            'Gamma: specs/F-3-gamma/design.md.',
            'Untouched: specs/alphabet/ myspecs/alpha specs/alpha-old/ specs/alpha.md specs/betamax',
            'Templates: specs/templates/tasks.md'])
        self.assertEqual(self.read('docs/notes.md'), 'Read ./specs/F-1-alpha/design.md and .kiro/specs/F-2-beta/x.\n')
        self.assertEqual(self.read('README.md'), 'Next: specs/F-2-beta/tasks.md\n')
        self.assertIn('See specs/F-1-alpha/.', self.read('feature_list.json'))
        self.assertIn('The tasks are in specs/F-1-alpha/tasks.md.', self.read('specs/F-1-alpha/design.md'))
        for name, content in untouched.items():
            self.assertEqual((self.root / name).read_bytes(), content, name)
        self.assertIn('summary: 2 renamed, 1 already new, 0 refused', text)
        approved = text.split('path updates inside approved specs')[1]
        self.assertIn('    specs/F-1-alpha/design.md', approved)
        self.assertNotIn('  rewritten: specs/F-1-alpha/design.md', text)
        self.assertIn('approval digests in feature_list.json follow the path update: F-1', text)
        feature = json.loads(self.read('feature_list.json'))['features'][0]
        self.assertIsNotNone(workflow.verify_spec_approval(feature, self.root / 'specs/F-1-alpha'))

        after = self.snapshot()
        code, lines = spec_migrate.run(self.root, migrate=True)
        self.assertEqual(code, 0)
        self.assertEqual(self.snapshot(), after, 'a second run changes nothing')
        self.assertIn('summary: 0 renamed, 3 already new, 0 refused; references rewritten in 0 files',
                      '\n'.join(lines))
        code, lines = spec_migrate.run(self.root)
        self.assertEqual(code, 0)
        self.assertNotIn('apply with', '\n'.join(lines))

    def test_a_rename_onto_an_existing_directory_is_refused(self):
        self.write('specs/F-2-beta/requirements.md', '# already there\n')
        code, lines = spec_migrate.run(self.root, migrate=True)
        text = '\n'.join(lines)
        self.assertEqual(code, 1, text)
        self.assertIn('refused specs/beta/ -> specs/F-2-beta/: the target already exists', text)
        self.assertTrue((self.root / 'specs/beta/requirements.md').is_file())
        self.assertEqual(self.read('README.md'), 'Next: specs/beta/tasks.md\n', 'a refused rename rewrites nothing')
        self.assertFalse((self.root / 'specs/alpha').exists(), 'the other renames still happen')

    def test_the_command_is_wired_with_a_root_option(self):
        before = self.snapshot()
        env = clean_env()
        result = subprocess.run([str(BOOTSTRAP), 'spec-dirs', '--root', str(self.root)], env=env, cwd=str(ROOT),
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('rename specs/alpha/ -> specs/F-1-alpha/', result.stdout)
        self.assertEqual(self.snapshot(), before)
        result = subprocess.run([str(BOOTSTRAP), 'spec-dirs', '--migrate', '--root', str(self.root)], env=env,
                                cwd=str(ROOT), capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue((self.root / 'specs/F-2-beta').is_dir())


if __name__ == '__main__':
    unittest.main()
