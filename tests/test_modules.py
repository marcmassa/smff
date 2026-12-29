"""Framework modules: the catalogue against a real export, the project's selection, and the one way from the
core to a module (.agents/lib/optional.py)."""
import ast
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import unittest
from unittest import mock

from m1_support import ROOT, RepositoryTest

sys.path.insert(0, str(ROOT / '.agents/lib'))

import install_record  # noqa: E402
import inventory  # noqa: E402
import optional  # noqa: E402

NAMES = ['team', 'factory', 'pace', 'insight', 'fleet', 'panel', 'measures', 'orders', 'create', 'program', 'changes']  # the one list of them in the tests
LIB = '.agents/lib/'
# A project with no list, or with the module in it; and one whose list leaves the module out.
NOT_INSTALLED = ('{} needs the module {!r}, which is not installed: in the SMFF checkout run update-plan <project>, then '
                 'update-apply for the files it adds and update-accept for its conflicts, or restore them from git')
LEFT_OUT = ('{} needs the module {!r}, which is not installed: add it to "modules" in .agents/agentic.json '
            'and run update-plan from the SMFF checkout')


def owners(relative):
    """Every module whose catalogue entry covers a path."""
    return [module for module, entry in optional.catalogue().items() for path in entry['paths']
            if relative == path or path.endswith('/') and relative.startswith(path)]


def imported(source):
    """Top-level names a Python source imports, wherever in the file the import is."""
    names = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names |= {alias.name.split('.')[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            names |= {node.module.split('.')[0]} if node.module else {alias.name for alias in node.names}
    return names


class ExportTest(RepositoryTest):
    """One export for the class; a test that changes files works on a copy."""

    @classmethod
    def setUpClass(cls):
        cls.case = RepositoryTest('run')
        cls.case.setUp()
        cls.release = cls.case.export()

    @classmethod
    def tearDownClass(cls):
        cls.case.doCleanups()

    def copy(self, name, without=(), source=None):
        project = self.root.resolve() / name
        shutil.copytree(str(source or self.release), str(project))
        for module in without:
            for path in optional.catalogue()[module]['paths']:
                shutil.rmtree(str(project / path)) if path.endswith('/') else (project / path).unlink()
        return project


class CatalogueTests(ExportTest):
    def test_every_exported_file_is_core_or_of_exactly_one_module(self):
        files = inventory.payload(self.release)
        self.assertIn('.agents/schemas/modules.json', files)
        self.assertEqual([(name, owners(name)) for name in files if len(owners(name)) > 1], [])
        for name in files:
            self.assertEqual([optional.owner(name)], owners(name) or [None], name)

    def test_every_catalogue_path_is_exported(self):
        files = inventory.payload(self.release)
        for module, entry in optional.catalogue().items():
            for path in entry['paths']:
                covered = [name for name in files if name == path or path.endswith('/') and name.startswith(path)]
                self.assertTrue(covered, '{}: {}'.format(module, path))

    def test_a_file_the_project_owns_is_core(self):
        seeds = [name for name in inventory.payload(self.release) if install_record.ownership(name) == 'seed']
        self.assertIn('.agents/agentic.json', seeds)
        self.assertEqual([name for name in seeds if optional.owner(name)], [])

    def test_an_entry_has_a_one_line_purpose_and_real_commands_of_its_own(self):
        import workflow_cli
        modules = optional.catalogue()
        self.assertEqual(list(modules), NAMES)
        script = (ROOT / '.agents/bootstrap.sh').read_text(encoding='utf-8')
        known = {name for pattern in re.findall(r'(?m)^    ([a-z|-]+)\)', script) for name in pattern.split('|')}
        for action in workflow_cli.parser()._actions:
            known |= {'workflow-' + name for name in getattr(action, 'choices', None) or ()}
        for field in ('commands', 'settings'):
            found = [name for entry in modules.values() for name in entry[field]]
            self.assertEqual(sorted(found), sorted(set(found)), field)
        for module, entry in modules.items():
            self.assertEqual(set(entry) - {'listeners', 'needs'}, {'purpose', 'paths', 'settings', 'commands'}, module)
            self.assertLessEqual(set(entry.get('listeners', ())), set(entry['paths']), module)
            self.assertLessEqual(set(entry.get('needs', ())), set(modules) - {module}, module)
            self.assertTrue(entry['purpose'].strip() and '\n' not in entry['purpose'], module)
            self.assertEqual(set(entry['commands']) - known, set(), module)

    def test_the_pages_that_present_the_modules_name_and_count_them_all(self):
        count = ['none', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten', 'eleven'][len(NAMES)]
        for path, said in (('README.md', 'a core plus {} modules: '), ('docs/framework-overview.md', '{} modules add the rest'),
                           ('docs/framework-overview.md', '| all {} |'), ('.agents/commands/init.md', 'the project has all of them')):
            text = (ROOT / path).read_text(encoding='utf-8')
            self.assertIn(said.format(count).lower(), text.lower(), path)
            self.assertEqual([name for name in NAMES if '`{}`'.format(name) not in text], [], path)


class SelectionTests(RepositoryTest):
    def select(self, **manifest):
        (self.root / '.agents').mkdir(exist_ok=True)
        self.save_manifest(self.root, manifest)
        return optional.selection(self.root)

    def test_no_list_means_every_module_and_a_list_is_taken_as_it_is(self):
        self.assertIsNone(optional.selection(self.root), 'no manifest')
        self.assertIsNone(self.select(version=1))
        for names in ([], ['factory'], ['insight', 'factory'], NAMES):
            self.assertEqual(self.select(modules=names), names)

    def test_a_malformed_selection_is_refused_and_names_the_valid_modules(self):
        for value in (None, False, 'factory', {'factory': True}, 1, ['factory', 'nope'], ['Factory'], [None],
                      [['team']], ['factory', 'insight', 'factory']):
            with self.assertRaises(ValueError, msg=repr(value)) as refused:
                self.select(modules=value)
            self.assertIn('valid modules: ' + ', '.join(NAMES), str(refused.exception))

    def test_an_unreadable_manifest_is_not_read_as_no_selection(self):
        for text in ('{broken', '[]'):
            (self.root / '.agents').mkdir(exist_ok=True)
            (self.root / '.agents/agentic.json').write_text(text)
            self.assertRaises(ValueError, optional.selection, self.root)


class InstalledTests(ExportTest):
    def test_a_module_with_any_of_its_paths_missing_is_not_installed(self):
        project = self.copy('project')
        with mock.patch.object(optional, 'ROOT', project):
            for module, entry in optional.catalogue().items():
                self.assertTrue(optional.installed(module), module)
                for path in entry['paths']:
                    (project / path).rename(project / 'aside')
                    self.assertFalse(optional.installed(module), path)
                    self.assertEqual(optional.missing(module), [path])
                    (project / 'aside').rename(project / path)

    def test_report_gives_nothing_and_gate_refuses_without_the_module(self):
        import telemetry
        import verify
        self.assertIs(optional.report('insight', 'telemetry'), telemetry)
        self.assertIs(optional.gate('factory', 'verify'), verify)
        with mock.patch.object(optional, 'ROOT', self.copy('project', ('insight', 'factory'))):
            self.assertIsNone(optional.report('insight', 'telemetry'))
            with self.assertRaises(ValueError) as refused:
                optional.gate('factory', 'verify')
        self.assertEqual(str(refused.exception), NOT_INSTALLED.format('verify', 'factory'))

    def test_a_name_the_catalogue_does_not_give_the_module_is_refused(self):
        without = self.copy('project', ('insight', 'factory'))
        for root in (ROOT, without):
            with mock.patch.object(optional, 'ROOT', root):
                for module, name in (('insight', 'verify'), ('factory', 'telemetry'), ('insight', 'spec_paths'),
                                     ('insight', 'json'), ('nope', 'verify')):
                    self.assertRaises(ValueError, optional.report, module, name)
                    self.assertRaises(ValueError, optional.gate, module, name)

    def test_the_command_line_runs_the_file_or_nothing(self):
        without = self.copy('project', ('insight',))
        for root, code in ((self.release, 2), (without, 0)):  # 2: telemetry's answer to anything but `--send`
            result = self.command(sys.executable, root / LIB / 'optional.py', '--report', 'insight', 'telemetry',
                                  'emit', 'Bad', ok=False)
            self.assertEqual((result.returncode, bool(result.stderr)), (code, code == 2), result.stderr)
        for arguments, code in ((('--report', 'insight', 'verify'), 1), (('--report', 'insight'), 2), ((), 2)):
            result = self.command(sys.executable, without / LIB / 'optional.py', *arguments, ok=False)
            self.assertEqual((result.returncode, result.stdout), (code, ''))


# What a module without `needs: panel` has for the panel alone, which is who loads it: it may use the panel, and nothing else of the module may use it.
VIEWS = {'panel_orders', 'order_shown', 'order_follow'}


class ImportGraphTests(ExportTest):
    def sources(self, suffix):
        return [(name, (self.release / name).read_text(encoding='utf-8'))
                for name in inventory.payload(self.release) if name.endswith(suffix)]

    def test_the_core_imports_no_module_and_a_module_only_one_that_it_needs(self):
        core, crossed = [], []
        for name, source in self.sources('.py'):
            for target in sorted(imported(source)):
                module, here = optional.owner(LIB + target + '.py'), Path(name).stem
                if here in VIEWS and module == 'panel':
                    continue
                if target in VIEWS and here not in VIEWS or module and module not in [optional.owner(name)] + optional.catalogue().get(optional.owner(name), {}).get('needs', []):
                    (crossed if optional.owner(name) else core).append((here, target))
        self.assertEqual((core, crossed), ([], []))

    def test_only_optional_imports_by_name(self):
        found = [name for name, source in self.sources('.py') for node in ast.walk(ast.parse(source))
                 if getattr(node, 'id', getattr(node, 'attr', None)) in ('import_module', '__import__')]
        self.assertEqual(found, [LIB + 'optional.py'])

    def test_a_shell_file_reaches_a_module_through_optional(self):
        # bootstrap.sh runs the commands the modules provide; every other shell file is a core step.
        names = '|'.join(path[len(LIB):-3] for entry in optional.catalogue().values() for path in entry['paths']
                         if path.startswith(LIB))
        direct = re.compile(r'\b(?:{0})\.py\b|^\s*(?:import|from)\s+(?:{0})\b'.format(names))
        found = [(name, line.strip()) for name, source in self.sources('.sh') if name != '.agents/bootstrap.sh'
                 for line in source.splitlines() if not line.lstrip().startswith('#') and direct.search(line)]
        self.assertEqual(found, [])


class WithoutModuleTests(ExportTest):
    """Real commands in two copies of one project, with a module and without it."""

    def project(self):
        project = self.copy('project')
        (project / 'feature_list.json').write_text(json.dumps({'rules': {'maxConcurrent': 2}, 'features': [
            {'id': 'F-1', 'name': 'sample', 'title': 'Sample', 'status': 'in_progress', 'sdd': True},
            {'id': 'F-2', 'name': 'small', 'title': 'Small', 'status': 'in_progress', 'sdd': False, 'proofs': 1}]}))
        (project / 'progress/proofs').mkdir()
        (project / 'progress/proofs/small.json').write_text(json.dumps({'format_version': 1, 'feature_id': 'F-2', 'since': None}))
        spec = project / 'specs/F-1-sample'
        spec.mkdir()
        (spec / 'requirements.md').write_text('# Requirements\n\n### R1 — Store\n- The service SHALL store.\n')
        (spec / 'design.md').write_text('# Design\n')
        (spec / 'tasks.md').write_text('# Tasks\n\n## Phase 1 — Store\n\n- [x] **T1** — Store _(R1)_\n\n'
                                       '## Phase 2 — Read\n\n- [ ] **T2** — Read _(R1)_\n')
        # Long enough for a digest, had the project asked for digests.
        (project / 'progress/impl_sample.md').write_text('# Log\n\n## Phase 1 — Store\n\n' + '- A decision.\n' * 4000)
        script = project / 'hooks/on-run-end_mark.sh'
        script.write_text('#!/bin/sh\necho ran >> progress/run-end.log\nexit 1\n')
        script.chmod(0o755)
        manifest = json.loads((project / '.agents/agentic.json').read_text())
        manifest['hooks'] = [{'event': 'on_run_end', 'script': 'hooks/on-run-end_mark.sh', 'on_failure': 'warn'}]
        manifest['proofs'] = {'review': False, 'merged': False, 'checks': False}  # they are tested in test_proofs_end.py
        self.save_manifest(project, manifest)
        return project

    def outcome(self, project, *args):
        env = {key: value for key, value in self.env.items() if not key.startswith(('HARNESS_', 'POSTHOG_'))}
        result = subprocess.run([str(arg) for arg in args], cwd=str(project), env=env, text=True, capture_output=True,
                                input='{"hook_event_name": "Stop"}')
        return [result.returncode] + [text.replace(str(project), '<root>') for text in (result.stdout, result.stderr)]

    def test_core_commands_give_the_same_result_without_insight(self):
        original = self.project()
        whole, partial = self.copy('whole', source=original), self.copy('partial', ('insight',), original)
        result_block = ('section() { echo "$1"; }; ROOT_DIR="$PWD"; EXIT_CODE=$1; quality_mode=all; FRESH=\n'
                        '. .agents/lib/checks/result.sh; exit "$EXIT_CODE"')
        bootstrap = './.agents/bootstrap.sh'
        for code, args in (
                (0, (bootstrap, 'brief')),
                (0, (bootstrap, 'next-phase', '--feature-id', 'F-1')),
                (0, (bootstrap, 'phase-brief', '--feature-id', 'F-1')),
                (0, (bootstrap, 'review-brief', '--feature-id', 'F-1')),
                (0, (bootstrap, 'workflow-check')),
                (1, (bootstrap, 'workflow-validate', '--feature-id', 'F-1', '--target', 'done')),
                (0, (bootstrap, 'workflow-transition', '--feature-id', 'F-2', '--target', 'done')),
                (1, ('hooks/run-hooks.sh', 'on_run_end')),
                (0, (bootstrap, 'on-run-end', '--hook-input')),
                (0, (bootstrap, 'emit', 'review recorded', '--feature-id', 'F-1', '--prop', 'round=1')),
                (0, ('bash', '-c', result_block, 'bash', '0')),
                (1, ('bash', '-c', result_block, 'bash', '1'))):
            expected = self.outcome(whole, *args)
            self.assertEqual(expected[0], code, (args, expected))
            self.assertEqual(self.outcome(partial, *args), expected, args)
        for name in ('feature_list.json', 'progress/run-end.log'):
            self.assertEqual((partial / name).read_text(), (whole / name).read_text(), name)
        self.assertEqual((partial / 'progress/run-end.log').read_text(), 'ran\nran\n')
        self.assertFalse((whole / 'progress/digest').exists(), 'nothing was configured')

    def test_a_run_end_can_skip_the_hooks_of_the_project(self):
        whole = self.project()
        partial = self.copy('partial', ('insight',), whole)
        skip = ('./.agents/bootstrap.sh', 'on-run-end', '--hook-input', '--no-hooks')
        for project in (whole, partial):
            self.assertEqual(self.outcome(project, *skip), [0, '', ''])
        manifest = json.loads((whole / '.agents/agentic.json').read_text())
        self.save_manifest(whole, dict(manifest, context_digest={'enabled': True}))
        self.assertEqual(self.outcome(whole, *skip), [0, '', ''])
        self.assertTrue((whole / 'progress/digest/impl_sample.md').is_file(), 'only the hooks are skipped')
        for project in (whole, partial):
            self.assertFalse((project / 'progress/run-end.log').exists())
            self.outcome(project, *skip[:3])
            self.assertEqual((project / 'progress/run-end.log').read_text(), 'ran\n')

    def test_a_required_full_verification_is_never_skipped_without_factory(self):
        project = self.copy('partial', ('factory',), self.project())
        close = ('./.agents/bootstrap.sh', 'workflow-transition', '--feature-id', 'F-2', '--target', 'done')
        manifest = json.loads((project / '.agents/agentic.json').read_text())
        self.save_manifest(project, dict(manifest, verification={'require_full_before_done': True}))
        before = (project / 'feature_list.json').read_text()
        self.assertEqual(self.outcome(project, *close),
                         [1, '', '[FAIL] workflow: ' + NOT_INSTALLED.format(
                             'verification.require_full_before_done', 'factory') + '\n'])
        self.assertEqual((project / 'feature_list.json').read_text(), before)
        self.save_manifest(project, manifest)
        self.assertEqual(self.outcome(project, *close)[0], 0)


if __name__ == '__main__':
    unittest.main()
