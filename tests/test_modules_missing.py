"""A project with a setting or a command whose module it does not have (.agents/lib/optional.py): the gates fail and
name the setting, the command says what it needs, and no adapter gets a command without its body."""
import json
import os
import re
import subprocess
import sys
import unittest
from unittest import mock

from m1_support import ROOT
from test_modules import LIB, NOT_INSTALLED
from test_modules_policy import POLICY, PolicyTest, move, of

import activity  # noqa: E402
import digest  # noqa: E402
import optional  # noqa: E402
import team_policy  # noqa: E402
import telemetry  # noqa: E402
import test_reports  # noqa: E402
import workflow  # noqa: E402
import workflow_cli  # noqa: E402

MODULES = optional.catalogue()
ON = {'team_policy': {'team_policy': POLICY},
      'team_policy_scenarios': {'team_policy_scenarios': 'docs/team-policy/scenarios.json'},
      'verification.require_full_before_done': {'verification': {'require_full_before_done': True}},
      'check_plan.enabled': {'check_plan': {'enabled': True}},
      'telemetry': {'telemetry': {'posthog': {}}},
      'context_digest.enabled': {'context_digest': {'files': ['progress/impl_*.md']}},
      'activity.enabled': {'activity': {'enabled': True}},
      'checks.test_reports': {'checks': {'test_reports': ['target/*.xml']}}}
OFF = {'team_policy': [None, False, '', [], {}, 0],
       'team_policy_scenarios': [None, False, ''],
       'verification': [None, {}, [], {'require_full_before_done': False}, {'another': True}],
       'check_plan': [None, False, {}, {'enabled': False}, {'enabled': None}, {'another': True}],
       'telemetry': [None, False, {}, {'posthog': None}, {'posthog': False}, {'posthog': ''}],
       'context_digest': [None, {'enabled': False}, {'enabled': False, 'files': ['a.md']}],
       'activity': [None, False, {'enabled': False}],
       'checks': [None, {}, {'test_reports': None}, {'test_reports': []}, {'another': True}]}
STARTED = [{'telemetry': {'posthog': {'host': 'https://example.invalid'}}}, {'context_digest': {}},
           {'context_digest': {'enabled': True}}, {'activity': {}}]
# Every other command belongs to one module of the catalogue.
CORE = set('''--all --check --detect --help --list-adapters --list-examples --list-hooks --list-orphans --list-steering -h
    add-agent add-hook add-steering approvals archive-log brief clean detect emit export help init next-phase on-agent on-edit on-run-end
    phase-brief phase-checks profile prune remove-examples remove-hook remove-steering review-brief review-copy
    spec-check spec-digest suggest-checks trace version workflow-approve workflow-check workflow-digest
    workflow-recover workflow-review workflow-run-hook workflow-transition workflow-validate'''.split())
PASS = '  [PASS] Every setting that needs a module has it installed'
# Where each CLI gets its commands; None: it reads AGENTS.md and the skills, and no command is generated.
GENERATED = {'opencode': 'opencode.json', 'gemini-cli': '.gemini/commands/*.toml', 'claude-code': '.claude/commands/*.md',
             'cursor': '.cursor/commands/harness-*.md', 'codex': None, 'antigravity': None}


def absent(what, module, *files):
    return NOT_INSTALLED.format(what, module) + ('; missing files: ' + ', '.join(files) if files else '')


class MissingTest(PolicyTest):
    def bootstrap(self, project, *args):
        result = subprocess.run(['./.agents/bootstrap.sh'] + list(args), cwd=str(project), text=True,
                                env=dict(self.env, PYTHONDONTWRITEBYTECODE='1', TMPDIR=str(self.root)),
                                capture_output=True, stdin=subprocess.DEVNULL)
        return result.returncode, result.stdout, result.stderr

    def checked(self, project):
        """The exit code of check.sh and its line on the modules, which comes before any other check."""
        result = self.command('./check.sh', '--spec-only', '--no-color', cwd=project, ok=False)
        return result.returncode, result.stdout.splitlines()[0]


class SettingTests(MissingTest):
    def test_each_setting_without_its_module_fails_in_check_and_in_a_transition(self):
        self.assertEqual(set(ON), {setting for entry in MODULES.values() for setting in entry['settings']})
        project = self.project(without=MODULES)
        self.assertEqual(self.checked(project), (0, PASS))
        for module, entry in MODULES.items():
            for setting in entry['settings']:
                self.manifest(project, **ON[setting])
                for args in (move('spec_ready'), move('blocked'), move('in_progress', 'F-2')):
                    self.refused(project, '[FAIL] workflow: ' + absent(setting, module) + '\n', *args)
                self.assertEqual(self.checked(project), (1, '  [FAIL] modules: ' + absent(setting, module)))
        self.manifest(project)
        self.accepted(project, *move('spec_ready'))

    def test_a_setting_asks_for_its_module_only_where_the_code_that_reads_it_is_on(self):
        reads = {'team_policy': lambda: team_policy.load_active_policy(self.root),
                 'verification': lambda: workflow._full_required(self.root),
                 'check_plan': lambda: optional.settings_on(self.root, 'pace'),
                 'telemetry': lambda: telemetry._settings(self.root),
                 'context_digest': lambda: digest.config(self.root)['enabled'],
                 'activity': lambda: activity.enabled(self.root),
                 'checks': lambda: test_reports.declared(self.root)}
        cases = [({name: value}, False) for name, values in OFF.items() for value in values]
        cases += [(manifest, True) for manifest in list(ON.values()) + STARTED]
        bare = self.copy('bare', MODULES)
        (self.root / POLICY).parent.mkdir()
        (self.root / POLICY).write_text((ROOT / 'docs/team-policy/example.json').read_text(encoding='utf-8'))
        environment = {key: value for key, value in os.environ.items() if key != 'HARNESS_TELEMETRY'}
        for manifest, on in cases:
            self.save_manifest(self.root, manifest)
            name = list(manifest)[0]
            with mock.patch.dict(os.environ, dict(environment, POSTHOG_API_KEY='key'), clear=True), \
                    mock.patch.object(optional.gate('factory', 'verify'), 'passed', return_value=(False, 'not verified')):
                try:
                    found = bool(reads[name]()) if name in reads else on
                except ValueError as error:
                    self.assertEqual(str(error), 'not verified', manifest)
                    found = True
            self.assertEqual(found, on, manifest)
            optional.require_configured(self.root)
            with mock.patch.object(optional, 'ROOT', bare):
                if on:
                    self.assertRaisesRegex(ValueError, '^' + name, optional.require_configured, self.root)
                else:
                    optional.require_configured(self.root)

    def test_a_setting_whose_object_is_something_else_counts_as_on(self):
        project = self.project(without=MODULES)
        for key, setting, module in (('verification', 'verification.require_full_before_done', 'factory'),
                                     ('context_digest', 'context_digest.enabled', 'insight')):
            for value in ('yes', True, 1, ['require_full_before_done']):
                self.manifest(project, **{key: value})
                self.refused(project, '[FAIL] workflow: ' + absent(setting, module) + '\n', *move('spec_ready'))
                self.assertEqual(self.checked(project), (1, '  [FAIL] modules: ' + absent(setting, module)))

    def test_the_settings_are_every_key_the_code_of_a_module_reads(self):
        reads = re.compile(r"(?:manifest|agentic\.json'\)|manifest_path\.read_text\(encoding='utf-8'\)\))\.get\('(\w+)'")
        for module, entry in MODULES.items():
            keys = {setting.split('.')[0] for setting in entry['settings']}
            for path in entry['paths']:
                source = (ROOT / path).read_text(encoding='utf-8') if path.endswith('.py') else ''
                self.assertLessEqual(set(reads.findall(source)), keys, path)
                if re.search(r"/ '\.agents/agentic\.json'", source):
                    self.assertTrue(reads.findall(source), path + ' reads the manifest in a way this test does not see')

    def test_a_manifest_that_cannot_be_read_never_means_nothing_configured(self):
        project = self.project(without=())
        manifest = project / '.agents/agentic.json'
        for content in (b'{broken', b'', b'["telemetry"]', b'null', b'{"telemetry": "\xff"}', None):
            manifest.unlink()
            manifest.mkdir() if content is None else manifest.write_bytes(content)
            reason = 'Is a directory' if content is None else '.agents/agentic.json '
            with self.assertRaises((ValueError, OSError)) as refused:
                optional.require_configured(project)
            self.assertIn(reason, str(refused.exception))
            # bootstrap.sh checks the manifest too; the transition must not depend on it.
            self.refused(project, '[FAIL] workflow: ' + str(refused.exception), LIB + 'workflow_cli.py', 'transition',
                         *move('blocked')[1:])
            code, line = self.checked(project)
            self.assertEqual((code, line[:18], reason in line), (1, '  [FAIL] modules: ', True), line)
        manifest.rmdir()
        optional.require_configured(project)

    def test_a_malformed_selection_fails_in_check_and_in_a_transition(self):
        project = self.project(without=())
        self.manifest(project, modules=['factory', 'nope'])
        message = '"modules" in .agents/agentic.json names no module with \'nope\'; valid modules: ' + ', '.join(MODULES)
        self.refused(project, '[FAIL] workflow: ' + message + '\n', *move('spec_ready'))
        self.assertEqual(self.checked(project), (1, '  [FAIL] modules: ' + message))

    def test_a_module_with_one_file_missing_is_not_installed_and_the_file_is_named(self):
        for module, setting, command, path in (
                ('team', 'team_policy', 'workflow-claim', 'docs/trusted-review.md'),
                ('factory', 'verification.require_full_before_done', 'integrate', '.agents/lib/verify.py'),
                ('insight', 'telemetry', 'digest', '.agents/lib/digest_md.py'),
                ('fleet', None, 'capabilities', '.agents/schemas/capabilities.json')):
            project = self.project(module, ())
            (project / path).unlink()
            self.assertEqual(self.bootstrap(project, command),
                             (2, '', '[FAIL] modules: ' + absent(command, module, path) + '\n'))
            self.assertEqual(self.checked(project), (0, PASS), 'nothing asks for it')
            if setting:
                self.manifest(project, **ON[setting])
                self.refused(project, '[FAIL] workflow: ' + absent(setting, module, path) + '\n', *move('spec_ready'))
                self.assertEqual(self.checked(project), (1, '  [FAIL] modules: ' + absent(setting, module, path)))
            if module == 'insight':
                self.assertEqual(self.bootstrap(project, 'emit', 'review recorded'), (0, '', ''))

    def test_the_gate_refuses_a_required_full_verification_on_its_own(self):
        project = self.project(without=('factory',))
        self.accepted(project, *move('in_progress', 'F-2'))
        self.assertEqual(self.checked(project), (0, PASS))
        self.manifest(project, **ON['verification.require_full_before_done'])
        self.refused(project, 'no whole run of the checks passed on the files that are here: `./check.sh --full --quiet`',
                     *of('validate', 'F-2', '--target', 'done'))
        self.refused(project, absent('verification.require_full_before_done', 'factory'), *move('done', 'F-2'))


class CommandTests(MissingTest):
    def test_every_command_is_of_the_core_or_of_exactly_one_module(self):
        script = (ROOT / '.agents/bootstrap.sh').read_text(encoding='utf-8')
        labels = {name for pattern in re.findall(r'(?m)^    ([^\s()]+)\)', script) for name in pattern.split('|')}
        self.assertEqual({name for name in labels if '*' in name}, {'workflow-*', '*'})
        workflow_commands = [name for action in workflow_cli.parser()._actions
                             for name in getattr(action, 'choices', None) or ()]
        known = labels - {'workflow-*', '*'} | {'workflow-' + name for name in workflow_commands}
        owned = [name for entry in MODULES.values() for name in entry['commands']]
        self.assertEqual(sorted(known), sorted(list(CORE) + owned))

    def test_each_command_of_a_missing_module_says_so_and_emit_says_nothing(self):
        project = self.project(without=MODULES)
        self.manifest(project, version=99)  # refused by the inventory check, which comes later
        before = self.files(project)
        self.assertIn('No program was run: ', self.bootstrap(project, 'program', '--version')[2], 'what runs it is in every project')
        for module, entry in MODULES.items():
            for name in entry['commands'] if entry['paths'] else ():
                expected = (2, '', '[FAIL] modules: ' + absent(name, module) + '\n')
                for options in ((), ('--status',)):
                    self.assertEqual(self.bootstrap(project, name, *options), expected, name)
        # `emit` runs what `insight` has, and without it says nothing, whatever it is given.
        for options in ((), ('--status',), ('review recorded', '--log', 'round=1'), ('Bad',)):
            self.assertEqual(self.bootstrap(project, 'emit', *options), (0, '', ''), options)
        self.assertEqual(self.files(project), before)

    def test_a_core_command_is_never_refused_for_a_module(self):
        project = self.project(without=MODULES)
        for name in sorted(CORE):
            self.assertNotIn('needs the module', ''.join(self.bootstrap(project, name)[1:]), name)
        (project / '.agents/schemas/modules.json').write_text('{broken')
        for args in (('version',), ('spec-digest', 'specs/F-1-sample'), ('--list-adapters',)):
            self.assertEqual(self.bootstrap(project, *args)[0], 0, args)

    def test_with_its_module_a_command_runs_as_before(self):
        project = self.project(without=())
        for args, code, said in ((('update-plan',), 1, 'Usage: ./.agents/bootstrap.sh update-plan <project-dir>'),
                                 (('digest', '--all'), 0, 'context_digest is not enabled'),
                                 (('workflow-claim',), 2, 'usage: workflow_cli.py claim'),
                                 (('emit',), 2, 'usage: emit.py'),
                                 (('emit', 'Bad'), 2, '[FAIL] emit: event name must match')):
            found, out, err = self.bootstrap(project, *args)
            self.assertEqual((found, said in out + err), (code, True), (args, out, err))


class RendererTests(MissingTest):
    def generated(self, project, cli):
        """{command: text} of what one CLI gets."""
        pattern = GENERATED[cli]
        if cli == 'opencode':
            commands = json.loads((project / pattern).read_text(encoding='utf-8'))['command']
            return {name: command['template'] for name, command in commands.items()}
        return {path.stem.replace('harness-', ''): path.read_text(encoding='utf-8')
                for path in (project.glob(pattern) if pattern else ())}

    def test_no_adapter_gets_a_command_without_its_body(self):
        project = self.project(without=())
        manifest = json.loads((project / '.agents/agentic.json').read_text(encoding='utf-8'))
        bodies = {command['name']: command['body_file'] for command in manifest['commands']}
        optional_ones = {name for name, path in bodies.items() if optional.owner(path)}
        self.assertEqual(optional_ones, {'fix'})
        listed = re.findall(r'(?m)^  - (\S+)', self.bootstrap(project, '--list-adapters')[1])
        self.assertEqual(sorted(listed), sorted(GENERATED))
        for cli, pattern in GENERATED.items():
            self.assertEqual(self.bootstrap(project, cli)[0], 0, cli)
            self.assertEqual(set(self.generated(project, cli)), set(bodies) if pattern else set(), cli)
        (project / LIB / 'verify.py').unlink()  # the body of /fix is there, and its module is not installed
        for cli, pattern in GENERATED.items():
            if pattern:
                self.assertEqual(self.bootstrap(project, cli, '--check')[0], 1, cli)
            self.assertEqual(self.bootstrap(project, cli)[0], 0, cli)
            self.assertEqual(self.bootstrap(project, cli, '--check')[0], 0, cli)
            commands = self.generated(project, cli)
            self.assertEqual(set(commands), set(bodies) - optional_ones if pattern else set(), cli)
            for name, text in commands.items():
                self.assertNotIn('and execute the workflow described there', text, (cli, name))
        fix = [command['description'] for command in manifest['commands'] if command['name'] in optional_ones][0]
        for name in ('GEMINI.md', '.cursor/rules/harness-sdd.mdc'):
            self.assertNotIn(fix, (project / name).read_text(encoding='utf-8'), name)

    def test_a_command_of_the_project_at_the_path_of_a_module_is_skipped_with_a_line(self):
        project = self.project(without=('factory',))
        body = project / '.agents/commands/fix.md'
        body.write_text('# Our own fix\n')
        said = ("Skipped /fix: .agents/commands/fix.md belongs to the module 'factory', which is not installed; "
                'a command of your own needs another file')
        for cli, pattern in GENERATED.items():
            code, out, err = self.bootstrap(project, cli)
            self.assertEqual((code, err, out.splitlines().count(said), out.count('Skipped')), (0, '', 1, 1), cli)
            self.assertNotIn('fix', self.generated(project, cli), cli)
        body.rename(body.with_name('ours.md'))
        commands = json.loads((project / '.agents/agentic.json').read_text(encoding='utf-8'))['commands']
        for command in commands:
            command['body_file'] = command['body_file'].replace('/fix.md', '/ours.md')
        self.manifest(project, commands=commands)
        self.assertNotIn('Skipped', self.bootstrap(project, 'claude-code')[1])
        self.assertIn('# Our own fix', self.generated(project, 'claude-code')['fix'])

    def test_the_renderers_load_the_file_of_the_framework_and_hide_no_other(self):
        project, packages = self.project(without=()), self.root / 'packages'
        common = project / '.agents/adapters/_common'
        packages.mkdir()
        for name in ('optional', 'inventory', 'safe_fs'):
            (packages / (name + '.py')).write_text('raise SystemExit("an installed package")\n')
        env = dict(self.env, PYTHONPATH=str(packages))
        self.command(sys.executable, common / 'render.py', '--cli', 'claude-code', '--root', project, env=env)
        self.assertIn('fix', self.generated(project, 'claude-code'))
        code = 'import sys; sys.path.insert(0, sys.argv[1]); import render_core, trace; print(trace.__file__)'
        self.assertNotIn(str(project), self.command(sys.executable, '-c', code, common, env=env).stdout)


if __name__ == '__main__':
    unittest.main()
