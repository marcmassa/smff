"""init --apply: one deterministic command shapes a fresh project (MAINT-004)."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from install_support import complete

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / '.agents/lib'))
sys.path.append(str(ROOT / '.agents/adapters/_common'))

import continuous  # noqa: E402
import render_core  # noqa: E402


def clean_env():
    return {key: value for key, value in os.environ.items()
            if not key.startswith('GIT_') and key != 'ROOT_DIR'}


class FreshProject(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='harness-init-apply-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve() / 'project'
        self.run_tool(ROOT / '.agents/bootstrap.sh', 'export', self.root, cwd=ROOT)
        complete(self.root)

    def run_tool(self, *args, cwd=None, ok=True):
        result = subprocess.run([str(arg) for arg in args], cwd=str(cwd or self.root), env=clean_env(),
                                text=True, capture_output=True)
        if ok:
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def init(self, *args, ok=True):
        return self.run_tool(self.root / '.agents/bootstrap.sh', 'init', '--apply', *args, ok=ok)

    def manifest(self):
        return json.loads((self.root / '.agents/agentic.json').read_text(encoding='utf-8'))


class ApplyTests(FreshProject):
    def test_one_command_completes_init_and_passes_the_gates(self):
        result = self.init('--clis', 'claude-code')
        self.assertIn('init: COMPLETE', result.stdout)
        self.assertLess(len(result.stdout), 400, 'the report is paid for in tokens')
        manifest = self.manifest()
        self.assertEqual([a['name'] for a in manifest['subagents']], ['architect-qa', 'implementer'])
        self.assertEqual(manifest['default_agent'], 'architect-qa')
        self.assertEqual([a['name'] for a in manifest['subagents'] if a['mode'] == 'primary'],
                         ['architect-qa'])
        for pruned in ('harness', 'spec-author', 'reviewer'):
            self.assertFalse((self.root / '.agents/subagents' / pruned).exists(), pruned)
        self.assertEqual(manifest['target_clis'], ['claude-code'])
        self.assertNotIn('_template_subagents_examples', manifest)
        self.assertNotIn('_template_lifecycle', manifest)
        for agent in manifest['subagents']:
            self.assertFalse({'_lifecycle', '_intent', 'category'} & set(agent), agent['name'])
            self.assertIn('specs/**', agent['permission']['edit'], agent['name'])
            soul = (self.root / agent['soul']).read_text(encoding='utf-8')
            self.assertNotIn('[', soul, agent['name'] + ' SOUL has a placeholder')
            self.assertTrue((self.root / '.claude/agents' / (agent['name'] + '.md')).is_file())
        self.assertFalse((self.root / 'opencode.json').exists())
        self.run_tool(self.root / '.agents/bootstrap.sh', 'init', '--validate')
        self.run_tool(self.root / 'check.sh', '--quiet')
        brief = self.run_tool(self.root / '.agents/bootstrap.sh', 'brief').stdout
        self.assertNotIn('init:', brief)
        self.assertNotIn('context budget exceeded', brief)
        self.assertNotIn('/init', brief)

    def test_a_role_nobody_uses_leaves_only_what_smff_did_not_write(self):
        roles = self.root / '.agents/subagents'
        (roles / 'reviewer/NOTES.md').write_text('of the team\n')
        (roles / 'reviewer/NOTES.md').chmod(0)
        (roles / 'spec-author/SUBAGENT.md').write_text('changed by the team\n')
        elsewhere = self.root / 'elsewhere'
        shutil.move(str(roles / 'implementer'), str(elsewhere))
        (roles / 'implementer').symlink_to(elsewhere)
        linked = sorted(path.name for path in elsewhere.iterdir())
        self.init('--clis', 'claude-code', '--implementer', 'python=src/**')
        self.assertEqual([path.name for path in (roles / 'reviewer').iterdir()], ['NOTES.md'])
        self.assertEqual([(path.name, path.read_text()) for path in (roles / 'spec-author').iterdir()],
                         [('SUBAGENT.md', 'changed by the team\n')])
        self.assertFalse((roles / 'harness').exists(), 'all of it was ours and as it came')
        self.assertEqual(sorted(path.name for path in elsewhere.iterdir()), linked, 'a link is not followed')
        self.assertNotIn('spec-author', self.run_tool(self.root / '.agents/bootstrap.sh', 'claude-code').stdout,
                         'a render that removes nothing says nothing')
        said = self.run_tool(self.root / '.agents/bootstrap.sh', 'prune').stdout
        self.assertIn('.agents/subagents/spec-author/SUBAGENT.md', said)
        self.assertNotIn('reviewer', said, 'a folder without its role file is not a role')

    def test_a_role_stays_when_nothing_records_what_was_installed(self):
        shutil.rmtree(str(self.root / '.harness'))  # as in a clone or a worktree, where it is ignored
        role = self.root / '.agents/subagents/reviewer/SUBAGENT.md'
        role.write_text('changed by the team\n')
        self.init('--clis', 'claude-code')
        self.assertEqual(role.read_text(), 'changed by the team\n')
        self.run_tool(ROOT / '.agents/bootstrap.sh', 'export', self.root.parent / 'release', cwd=ROOT)
        self.run_tool(self.root / '.agents/bootstrap.sh', 'inventory-adopt', self.root.parent / 'release')
        self.run_tool(self.root / '.agents/bootstrap.sh', 'claude-code')
        self.assertEqual(role.read_text(), 'changed by the team\n', 'nor is it ours after the adoption')
        self.assertFalse((self.root / '.agents/subagents/harness').exists(), 'that one is as it came')

    def test_a_linked_folder_of_roles_belongs_to_someone_else(self):
        roles, elsewhere = self.root / '.agents/subagents', self.root.parent / 'shared'
        shutil.move(str(roles), str(elsewhere))
        roles.symlink_to(elsewhere)
        before = sorted(str(path) for path in elsewhere.rglob('*'))
        self.run_tool(self.root / '.agents/bootstrap.sh', 'remove-examples', ok=False)
        self.run_tool(self.root / '.agents/bootstrap.sh', 'prune')
        self.assertEqual(sorted(str(path) for path in elsewhere.rglob('*')), before)

    def test_plan_proposes_the_command_from_the_project(self):
        (self.root / 'pyproject.toml').write_text('[project]\nname = "x"\n')
        before = (self.root / '.agents/agentic.json').read_text(encoding='utf-8')
        env = dict(clean_env(), CLAUDECODE='1')
        result = subprocess.run([str(self.root / '.agents/bootstrap.sh'), 'init', '--plan'],
                                cwd=str(self.root), env=env, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("proposed: ./.agents/bootstrap.sh init --apply --clis claude-code "
                      "--implementer 'python=**/*.py'", result.stdout)
        self.assertLess(len(result.stdout), 500)
        self.assertEqual((self.root / '.agents/agentic.json').read_text(encoding='utf-8'), before)

    def test_plan_sees_every_stack_that_suggest_checks_knows_also_one_folder_down(self):
        languages = {'Cargo.toml': 'rust=**/*.rs', 'pyproject.toml': 'python=**/*.py', 'go.mod': 'go=**/*.go',
                     'package.json': 'typescript=**/*.ts,**/*.tsx'}
        self.assertEqual({marker for marker, _checks in continuous.SUGGESTIONS}, set(languages))
        for marker, implementer in languages.items():
            for place in (self.root, self.root / 'part'):
                place.mkdir(exist_ok=True)
                (place / marker).write_text('{}')
                said = self.run_tool(self.root / '.agents/bootstrap.sh', 'init', '--plan').stdout
                (place / marker).unlink()
                self.assertIn("--implementer '{}'".format(implementer), said, place / marker)
                self.assertEqual(said.count('--implementer'), 1 + said.count('adjust --clis, --implementer'), said)

    def test_a_folder_that_is_not_there_matches_no_role(self):
        # What `glob` gave for `dags/**` in Python before 3.11: the folder, also when it does not exist.
        with mock.patch.object(render_core, 'glob', lambda pattern, recursive: [pattern[:-2]]):
            self.assertFalse(render_core.matches_condition(self.root, {'file_glob': ['dags/**']}))
            (self.root / 'dags').mkdir()
            self.assertTrue(render_core.matches_condition(self.root, {'file_glob': ['dags/**']}))

    def test_an_older_python_is_refused_with_a_clear_message(self):
        old = self.root.parent / 'old'
        old.mkdir()
        (old / 'python3').write_text('#!/bin/sh\n[ "$1" = --version ] && echo "Python 3.9.6" && exit 0\nexit 1\n')
        (old / 'python3').chmod(0o755)
        env = dict(clean_env(), PATH='{}:{}'.format(old, os.environ['PATH']))
        env.pop('HARNESS_CHECK_SESSION', None)
        for command in (['./.agents/bootstrap.sh', 'init', '--plan'], ['./check.sh']):
            said = subprocess.run(command, cwd=str(self.root), env=env, text=True, capture_output=True)
            self.assertEqual((said.returncode, said.stdout), (2, ''), command)
            self.assertEqual(said.stderr, 'SMFF needs Python 3.10 or later, first in PATH; {} is Python 3.9.6\n'.format(old / 'python3'))
        for quiet in ('on-agent', 'on-run-end', 'on-edit'):  # inside the session of a person: never an error
            said = subprocess.run(['./.agents/bootstrap.sh', quiet], cwd=str(self.root), env=env, text=True, capture_output=True)
            self.assertEqual(said.returncode, 0, quiet)

    def test_a_folder_whose_name_is_code_or_has_a_quote_is_only_a_folder(self):
        odd = self.root.parent / "its '+str(open('ran', 'w'))+' $(touch ran) \"here\""
        shutil.copytree(str(self.root), str(odd))
        said = {}
        for root in (self.root, odd):
            said[root] = []
            for command in (['init'], ['--list-steering'], ['--list-hooks'], ['init', '--apply', '--clis', 'claude-code'],
                            ['init'], ['--list-steering'], ['--list-hooks'], ['--all', '--yes']):
                if command[0] == '--all':  # without these, a render writes the examples again
                    shutil.rmtree(str(root / 'steering'))
                    (root / 'PROJECT.md').unlink()
                result = subprocess.run(['./.agents/bootstrap.sh'] + command, cwd=str(root), env=clean_env(), text=True, capture_output=True)
                self.assertEqual((result.returncode, result.stderr), (0, ''), command)
                said[root].append(result.stdout.replace(str(root), 'ROOT'))
            said[root].append(sorted(str(path.relative_to(root)) for path in root.rglob('*') if '__pycache__' not in path.parts))
        self.assertEqual(said[odd], said[self.root])
        self.assertFalse(list(self.root.parent.rglob('ran')))

    def test_check_passes_in_a_project_with_its_own_tests_directory(self):
        (self.root / 'tests').mkdir()
        (self.root / 'tests/test_app.py').write_text('def test_ok():\n    assert True\n')
        self.init('--clis', 'claude-code')
        result = self.run_tool(self.root / 'check.sh', '--quiet')
        self.assertNotIn('Missing required', result.stdout)
        current = (self.root / 'progress/current.md').read_text(encoding='utf-8')
        self.assertNotIn('{YYYY-MM-DD}', current)

    def test_language_implementers_replace_the_generic_one(self):
        self.init('--clis', 'claude-code,opencode', '--implementer', 'python=**/*.py,tests/**',
                  '--implementer', 'ts=**/*.ts')
        agents = {a['name']: a for a in self.manifest()['subagents']}
        self.assertEqual(list(agents), ['architect-qa', 'python-implementer', 'ts-implementer'])
        python = agents['python-implementer']
        self.assertEqual(python['permission']['edit'], {
            'specs/**': 'deny', 'feature_list.json': 'ask', '**/*.py': 'allow', 'tests/**': 'allow',
            '*': 'ask'})
        card = (self.root / python['role_file']).read_text(encoding='utf-8')
        self.assertIn('name: python-implementer', card)
        self.assertIn('## Mission', card)
        self.assertFalse((self.root / '.agents/subagents/implementer').exists())
        self.assertTrue((self.root / 'opencode.json').is_file())
        self.run_tool(self.root / 'check.sh', '--quiet')

    def test_optional_scaffold_reports_the_files_to_customize(self):
        result = self.init('--clis', 'claude-code', '--add', 'cloud-architect')
        self.assertIn('.agents/subagents/cloud-architect/SOUL.md', result.stdout)
        self.assertIn('cloud-architect', [a['name'] for a in self.manifest()['subagents']])

    def test_split_duties_are_optional_and_never_a_second_primary(self):
        self.init('--clis', 'claude-code', '--add', 'reviewer', '--add', 'spec-author',
                  '--add', 'harness')
        agents = {a['name']: a for a in self.manifest()['subagents']}
        self.assertEqual(list(agents), ['architect-qa', 'implementer', 'reviewer', 'spec-author', 'harness'])
        self.assertEqual([n for n, a in agents.items() if a['mode'] == 'primary'], ['architect-qa'])
        self.assertEqual(agents['reviewer']['permission']['edit']['specs/**'], 'deny')
        self.run_tool(self.root / 'check.sh', '--quiet')

    def test_dry_run_writes_nothing(self):
        before = (self.root / '.agents/agentic.json').read_text(encoding='utf-8')
        result = self.init('--clis', 'cursor', '--implementer', 'go=**/*.go', '--dry-run')
        self.assertIn('sub-agents: architect-qa, go-implementer |', result.stdout)
        self.assertEqual((self.root / '.agents/agentic.json').read_text(encoding='utf-8'), before)
        self.assertFalse((self.root / '.agents/subagents/go-implementer').exists())

    def test_plan_sees_that_codex_is_used(self):
        env = {name: value for name, value in clean_env().items()
               if name not in ('OPENCODE', 'GEMINI_CLI', 'CLAUDECODE', 'CURSOR_TRACE_ID', 'ANTIGRAVITY_AGENT')}
        (self.root / '.codex').mkdir()
        result = subprocess.run([str(self.root / '.agents/bootstrap.sh'), 'init', '--plan'],
                                cwd=str(self.root), env=env, text=True, capture_output=True)
        self.assertIn('CLIs seen: codex |', result.stdout)
        self.assertIn('--clis codex', result.stdout)

    def test_bad_plans_are_refused_without_changes(self):
        before = (self.root / '.agents/agentic.json').read_text(encoding='utf-8')
        for args, message in ((('--clis', 'nope'), 'unknown CLI'),
                              ((), '--clis is required'),
                              (('--clis', 'cursor', '--implementer', 'python'), 'is not <language>=<glob>'),
                              (('--clis', 'cursor', '--add', 'architect-qa'), 'not an optional scaffold'),
                              (('--clis', 'cursor', '--implementer', 'go=*.go', '--implementer', 'go=x/**'),
                               'duplicate')):
            result = self.init(*args, ok=False)
            self.assertEqual(result.returncode, 1, args)
            self.assertIn(message, result.stderr, args)
        self.assertEqual((self.root / '.agents/agentic.json').read_text(encoding='utf-8'), before)

    def test_refuses_a_project_that_is_already_shaped(self):
        self.init('--clis', 'claude-code')
        result = self.init('--clis', 'claude-code', ok=False)
        self.assertEqual(result.returncode, 1)
        self.assertIn('only runs on a FRESH manifest', result.stderr)



class ExtensionCommandTests(FreshProject):
    """add-hook, remove-hook and add-steering accept their documented options."""

    def bootstrap(self, *args, ok=True):
        return self.run_tool(self.root / '.agents/bootstrap.sh', *args, ok=ok)

    def test_add_and_remove_hook_with_every_option(self):
        self.init('--clis', 'claude-code')
        script = self.root / 'hooks/on-implementation-complete_tests.sh'
        script.write_text('#!/bin/bash\nexit 0\n')
        script.chmod(0o755)
        self.bootstrap('add-hook', '--event', 'on_implementation_complete', '--script',
                       'hooks/on-implementation-complete_tests.sh', '--description', 'Run the tests',
                       '--on-failure', 'error', '--yes')
        self.assertEqual(self.manifest()['hooks'], [{
            'event': 'on_implementation_complete', 'script': 'hooks/on-implementation-complete_tests.sh',
            'description': 'Run the tests', 'on_failure': 'error'}])
        self.bootstrap('remove-hook', '--event', 'on_implementation_complete', '--script',
                       'hooks/on-implementation-complete_tests.sh', '--yes')
        self.assertEqual(self.manifest()['hooks'], [])

    def test_add_hook_takes_any_description_and_says_what_it_added(self):
        self.init('--clis', 'claude-code')
        said = "Don't \\ break: \"quotes\", $HOME and `date`"
        result = self.bootstrap('add-hook', '--event', 'on_run_end', '--script', 'hooks/it.sh', '--description', said)
        self.assertEqual(result.stderr, '')
        self.assertIn('Added hook: on_run_end -> hooks/it.sh', result.stdout)
        self.assertEqual(self.manifest()['hooks'], [{
            'event': 'on_run_end', 'script': 'hooks/it.sh', 'description': said, 'on_failure': 'warn'}])
        removed = self.bootstrap('remove-hook', '--event', 'on_run_end', '--script', 'hooks/it.sh', '--yes')
        self.assertEqual(removed.stderr, '')
        self.assertEqual(self.manifest()['hooks'], [])

    def test_add_hook_fails_when_the_manifest_cannot_be_changed(self):
        self.init('--clis', 'claude-code')
        manifest = self.root / '.agents/agentic.json'
        manifest.write_text('{')
        result = self.bootstrap('add-hook', '--event', 'on_run_end', '--script', 'hooks/it.sh', ok=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn('Done.', result.stdout)

    def test_help_prints_the_whole_file(self):
        help_text = (self.root / '.agents/lib/help.txt').read_text(encoding='utf-8')
        self.assertGreater(len(help_text.splitlines()), 60)
        self.assertIn('./.agents/bootstrap.sh program --version', help_text)
        self.assertEqual(self.bootstrap('--help').stdout, help_text)

    def test_add_steering_with_options(self):
        self.init('--clis', 'claude-code')
        self.bootstrap('add-steering', 'api-rules', '--description', 'API conventions',
                       '--applies-to', 'implementer', '--yes')
        entry = [s for s in self.manifest()['steering'] if s['name'] == 'api-rules'][0]
        self.assertEqual(entry['description'], 'API conventions')
        self.assertEqual(entry['applies_to'], ['implementer'])

    def test_add_steering_takes_any_description(self):
        self.init('--clis', 'claude-code')
        said = "Don't \\ break: \"quotes\" and $HOME"
        result = self.bootstrap('add-steering', 'odd-rules', '--description', said, '--yes')
        self.assertEqual(result.stderr, '')
        entry = [s for s in self.manifest()['steering'] if s['name'] == 'odd-rules'][0]
        self.assertEqual(entry['description'], said)
        self.assertIn('Removed steering entry: odd-rules', self.bootstrap('remove-steering', 'odd-rules').stdout)
        self.assertNotIn('odd-rules', [s['name'] for s in self.manifest()['steering']])

if __name__ == '__main__':
    unittest.main()
