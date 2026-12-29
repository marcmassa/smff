"""Adapter capability matrix (T22): every claim is checked against a real render."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from install_support import complete

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / '.agents/lib'))

import capabilities  # noqa: E402
import evidence  # noqa: E402

PERMISSION = {'edit': {'specs/**': 'deny', 'src/**': 'allow', '*': 'ask'}}


def clean_env():
    return {key: value for key, value in os.environ.items()
            if not key.startswith('GIT_') and key != 'ROOT_DIR'}


class RenderedProject(unittest.TestCase):
    """One exported project with a role that denies edits to specs, rendered for every CLI."""

    @classmethod
    def setUpClass(cls):
        cls.data = capabilities.load()
        cls.temp = tempfile.TemporaryDirectory(prefix='harness-capabilities-')
        cls.root = Path(cls.temp.name).resolve() / 'project'
        cls.run_tool(ROOT / '.agents/bootstrap.sh', 'export', cls.root, cwd=ROOT)
        complete(cls.root)
        path = cls.root / '.agents/agentic.json'
        manifest = json.loads(path.read_text())
        manifest['subagents'] = [{
            'name': 'fixture-engineer', 'mode': 'subagent', 'default': True,
            'description': 'Maintains the fixture application.',
            'role_file': '.agents/subagents/fixture-engineer/SUBAGENT.md', 'permission': PERMISSION}]
        manifest['target_clis'] = list(cls.data['adapters'])
        role = cls.root / '.agents/subagents/fixture-engineer'
        role.mkdir()
        (role / 'SUBAGENT.md').write_text('# Fixture engineer\nMaintain the fixture.\n')
        (role / 'SOUL.md').write_text('# Identity\nCareful.\n')
        path.write_text(json.dumps(manifest, indent=2) + '\n')
        cls.before = cls.files()
        for name in cls.data['adapters']:
            cls.run_tool(cls.root / '.agents/bootstrap.sh', name, cwd=cls.root)
        # What a render keeps for itself in .harness/, which is not versioned, is no output of an adapter.
        cls.generated = {name for name in cls.files() - cls.before if not name.startswith('.harness/')}

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    @classmethod
    def run_tool(cls, *args, cwd):
        result = subprocess.run([str(arg) for arg in args], cwd=str(cwd), env=clean_env(),
                                text=True, capture_output=True)
        assert result.returncode == 0, result.stdout + result.stderr

    @classmethod
    def files(cls):
        return {path.relative_to(cls.root).as_posix() for path in cls.root.rglob('*')
                if path.is_file() and '.git/' not in path.as_posix()
                and '__pycache__' not in path.parts}

    def text(self, relative):
        return (self.root / relative).read_text(encoding='utf-8')


class AdapterClaimTests(RenderedProject):
    def test_matrix_covers_exactly_the_adapters_the_renderer_knows(self):
        listed = subprocess.run(
            [sys.executable, str(ROOT / '.agents/adapters/_common/render.py'), '--list-renderers',
             '--root', str(ROOT)], text=True, capture_output=True, env=clean_env())
        self.assertEqual(listed.returncode, 0, listed.stderr)
        self.assertEqual(sorted(listed.stdout.split()), sorted(self.data['adapters']))

    def test_generated_files_match_the_declared_outputs(self):
        declared = set()
        for adapter in self.data['adapters'].values():
            for pattern in adapter['generates']:
                names = [item['name'] for item in json.loads(self.text('.agents/agentic.json'))['commands']]
                if '<name>' not in pattern:
                    declared.add(pattern)
                elif '/agents/' in pattern:
                    declared.add(pattern.replace('<name>', 'fixture-engineer'))
                else:
                    declared.update(pattern.replace('<name>', name) for name in names)
        self.assertEqual(self.generated, declared)
        record = json.loads(self.text('.harness/generated.json'))['clis']
        self.assertEqual({name for files in record.values() for name in files}, declared)

    def test_opencode_writes_permissions_into_native_config(self):
        agent = json.loads(self.text('opencode.json'))['agent']['fixture-engineer']
        self.assertEqual(agent['permission'], PERMISSION)
        self.assertEqual(self.data['adapters']['opencode']['edit_permissions']['level'], 'native-config')

    def test_claude_code_permissions_are_instruction_only(self):
        settings = json.loads(self.text('.claude/settings.json'))['permissions']
        self.assertEqual(settings['deny'], [])
        self.assertTrue(all(rule.startswith('Read(') for rule in settings['allow']))
        self.assertIn('"specs/**": "deny"', self.text('.claude/agents/fixture-engineer.md'))
        self.assertEqual(self.data['adapters']['claude-code']['edit_permissions']['level'],
                         'instruction-only')
        self.assertFalse((self.root / 'CLAUDE.md').exists())
        self.assertIn('does not block edits', self.text('.claude/agents/fixture-engineer.md'))

    def test_gemini_declares_its_permissions_soft(self):
        text = self.text('GEMINI.md')
        self.assertIn('Permission contract (soft', text)
        self.assertIn('"specs/**": "deny"', text)
        self.assertEqual(self.data['adapters']['gemini-cli']['edit_permissions']['level'],
                         'instruction-only')

    def test_cursor_does_not_render_the_permission_map(self):
        rule = self.text('.cursor/rules/harness-sdd.mdc')
        self.assertNotIn('"specs/**"', rule)
        self.assertNotIn('src/**', rule)
        self.assertIn('Never edit the approved spec', rule)
        self.assertFalse((self.root / '.cursor/hooks.json').exists())
        self.assertEqual(self.data['adapters']['cursor']['edit_permissions']['level'], 'not-rendered')

    def test_codex_generates_only_the_hooks_that_record_agents(self):
        self.assertEqual(self.data['adapters']['codex']['generates'], ['.codex/hooks.json'])
        hooks = json.loads(self.text('.codex/hooks.json'))['hooks']
        commands = {entry['hooks'][0]['command'] for entries in hooks.values() for entry in entries}
        self.assertEqual(len(commands), 1)
        self.assertIn('on-agent --hook-input --agent codex', commands.pop())
        self.assertNotIn('AGENTS.md', self.generated)

    def test_the_table_says_which_adapters_record_sessions_and_sub_agents(self):
        levels = {name: adapter['agent_activity']['level'] for name, adapter in self.data['adapters'].items()}
        self.assertEqual(levels, dict.fromkeys(levels, 'not-rendered') | {
            'claude-code': 'native-config', 'codex': 'manual-setup'})
        rendering = {name for name in self.generated if 'on-agent --hook-input' in self.text(name)}
        self.assertEqual(rendering, {'.claude/settings.json', '.codex/hooks.json'})

    def test_antigravity_renders_only_the_edit_hook(self):
        self.assertEqual(self.data['adapters']['antigravity']['generates'], ['.agents/hooks.json'])
        template = json.loads((ROOT / '.agents/adapters/antigravity/hooks.json.tmpl').read_text())
        self.assertEqual(list(template), ['PostToolUse'])
        entry = template['PostToolUse'][0]
        self.assertEqual(entry['matcher'], 'write_file|edit_file|run_command')
        self.assertIn('on-edit --hook-input --reply-json', entry['hooks'][0]['command'])

    def test_claude_code_gets_the_build_loop_as_a_saved_workflow(self):
        script = self.text('.claude/workflows/implement-phases.js')
        self.assertEqual(script, (ROOT / '.agents/adapters/claude-code/claude-workflows/implement-phases.js').read_text())
        self.assertTrue(script.startswith("export const meta = {\n  name: 'implement-phases',"))
        for needed in ("next-phase --feature-id", "--json --no-brief", "model: 'haiku'", "repeats >= 2"):
            self.assertIn(needed, script)
        for banned in ('Date.now()', 'Math.random()', 'new Date()', 'import '):
            self.assertNotIn(banned, script, 'saved workflows must replay deterministically and load no module')

    def test_no_adapter_registers_a_native_lifecycle_hook(self):
        for name, adapter in self.data['adapters'].items():
            self.assertEqual(adapter['lifecycle_hooks']['level'], 'instruction-only', name)
        hooks = json.loads(self.text('.claude/settings.json'))['hooks']
        agents = ['SessionStart', 'SessionEnd', 'SubagentStart', 'SubagentStop', 'UserPromptSubmit', 'StopFailure', 'Interrupt',
                  'Stop']
        self.assertEqual(set(hooks), {'PostToolUse', *agents},
                         'only the advisory edit checks, the run-end digest refresh and the record of agents are native')
        self.assertEqual({event for event, entries in hooks.items()
                          if 'on-agent --hook-input' in entries[-1]['hooks'][0]['command']}, set(agents))
        self.assertIn('on-edit --hook-input', hooks['PostToolUse'][0]['hooks'][0]['command'])
        for event in ('Stop', 'SubagentStop'):
            self.assertIn('on-run-end --hook-input', hooks[event][0]['hooks'][0]['command'])
        self.assertIn('workflow-transition', (ROOT / '.agents/commands/done.md').read_text())


class OwnHooksFileTests(RenderedProject):
    """A project's own .agents/hooks.json is neither overwritten nor reported as drift."""

    def test_a_hand_written_antigravity_hooks_file_is_left_alone(self):
        own = '{"lint": {"PostToolUse": [{"matcher": "write_to_file", "hooks": []}]}}\n'
        path = self.root / '.agents/hooks.json'
        generated = path.read_text()
        self.addCleanup(path.write_text, generated)
        path.write_text(own)
        bootstrap = self.root / '.agents/bootstrap.sh'
        run = lambda *args: subprocess.run([str(bootstrap)] + list(args), cwd=str(self.root), env=clean_env(),
                                           text=True, capture_output=True)
        rendered = run('antigravity')
        self.assertEqual((rendered.returncode, path.read_text()), (0, own), rendered.stderr)
        self.assertIn("is the project's own file", rendered.stdout)
        checked = run('--check')
        self.assertNotIn('hooks.json', checked.stdout + checked.stderr)


class DuplicateTemplateTests(RenderedProject):
    """A copy such as "_template.toml 2.tmpl" (left by a file sync) renders nothing and is not drift."""

    def test_a_duplicated_gemini_command_template_is_ignored(self):
        source = self.root / '.agents/adapters/gemini-cli/gemini-commands/_template.toml.tmpl'
        copy = source.with_name('_template.toml 2.tmpl')
        copy.write_text(source.read_text())
        self.addCleanup(copy.unlink)
        bootstrap = self.root / '.agents/bootstrap.sh'
        run = lambda *args: subprocess.run([str(bootstrap)] + list(args), cwd=str(self.root), env=clean_env(),
                                           text=True, capture_output=True)
        rendered = run('gemini-cli')
        self.assertEqual(rendered.returncode, 0, rendered.stderr)
        self.assertEqual(list((self.root / '.gemini/commands').glob('*.toml 2')), [])
        checked = run('--check')
        self.assertNotIn('.gemini/commands', checked.stdout + checked.stderr)


class MatrixDocumentTests(unittest.TestCase):
    def test_document_is_generated_from_the_data_file(self):
        self.assertEqual((ROOT / capabilities.DOCUMENT).read_text(encoding='utf-8'),
                         capabilities.render())
        self.assertEqual(capabilities.main(['--root', str(ROOT), '--check']), 0)

    def test_drift_is_detected(self):
        with tempfile.TemporaryDirectory() as temp:
            (Path(temp) / 'docs').mkdir()
            self.assertEqual(capabilities.main(['--root', temp, '--check']), 1)
            self.assertEqual(capabilities.main(['--root', temp, '--write']), 0)
            self.assertEqual(capabilities.main(['--root', temp, '--check']), 0)

    def test_every_evidence_reference_exists(self):
        data = capabilities.load()
        references = [ref for adapter in data['adapters'].values() for ref in adapter['evidence']]
        references += [item['evidence'] for item in data['cli_independent_controls']]
        for reference in references:
            relative, _, symbol = reference.partition('::')
            path = ROOT / relative
            self.assertTrue(path.is_file(), reference)
            if symbol:
                self.assertTrue(evidence._symbol_exists(relative, path.read_text(), symbol), reference)

    def test_every_element_states_a_level_and_plugin_packaging_is_not_offered(self):
        data = capabilities.load()
        text = capabilities.render(data)
        for name in data['adapters']:
            self.assertIn('## `{}`'.format(name), text)
        self.assertIn('Not shipped and not planned', data['native_plugin_packaging'])


class EmbeddedBodyTests(RenderedProject):
    """Generated commands and roles carry their body, so invoking one costs no extra read."""

    COMMANDS = ('.claude/commands/approve.md', '.gemini/commands/approve.toml',
                '.cursor/commands/harness-approve.md')

    def test_command_files_embed_the_canonical_body(self):
        for relative in self.COMMANDS:
            text = self.text(relative)
            self.assertIn('Only the human may approve', text, relative)
            self.assertIn('.agents/commands/approve.md', text, relative)
            self.assertNotIn('and execute the workflow described there', text, relative)
        template = json.loads(self.text('opencode.json'))['command']['approve']['template']
        self.assertIn('Only the human may approve', template)

    def test_gemini_commands_are_valid_toml(self):
        try:
            import tomllib
        except ImportError:
            self.skipTest('tomllib needs Python 3.11')
        source = (ROOT / '.agents/commands/approve.md').read_text(encoding='utf-8').strip()
        parsed = tomllib.loads(self.text('.gemini/commands/approve.toml'))
        self.assertEqual(parsed['prompt'].strip(), source)

    def test_claude_role_embeds_the_role_card(self):
        text = self.text('.claude/agents/fixture-engineer.md')
        self.assertIn('Maintain the fixture.', text)
        self.assertNotIn('in full', text)

    def test_claude_uses_agents_md_and_retires_a_generated_claude_md(self):
        legacy = self.root / 'CLAUDE.md'
        self.assertFalse(legacy.exists())
        bootstrap = self.root / '.agents/bootstrap.sh'
        try:
            legacy.write_text('> AUTOGENERATED from `.agents/agentic.json`\n')
            drift = subprocess.run([str(bootstrap), 'claude-code', '--check'], cwd=str(self.root),
                                   env=clean_env(), text=True, capture_output=True)
            self.assertNotEqual(drift.returncode, 0, drift.stdout)
            self.run_tool(bootstrap, 'claude-code', cwd=self.root)
            self.assertFalse(legacy.exists(), 'a generated CLAUDE.md hides AGENTS.md from Claude Code')
            legacy.write_text('# My own notes\n')
            result = subprocess.run([str(bootstrap), 'claude-code'], cwd=str(self.root), env=clean_env(),
                                    text=True, capture_output=True)
            self.assertEqual(legacy.read_text(), '# My own notes\n')
            self.assertIn('@AGENTS.md', result.stdout)
        finally:
            if legacy.exists():
                legacy.unlink()

    def test_missing_body_falls_back_to_a_pointer(self):
        sys.path.insert(0, str(ROOT / '.agents/adapters/_common'))
        import render_core
        self.assertEqual(render_core._inline_file(self.root, 'missing.md', 'POINTER'), 'POINTER')
        card = self.root / 'card.md'
        card.write_text('---\nname: x\n---\n\n## Mission\nBody.\n')
        self.assertEqual(render_core._inline_file(self.root, 'card.md', 'POINTER'), '## Mission\nBody.')
        triple = self.root / '.agents/commands/quoted.md'
        triple.write_text("Uses ''' inside.\n")
        manifest = json.loads(self.text('.agents/agentic.json'))
        manifest['commands'] = [{'name': 'quoted', 'description': 'd',
                                 'body_file': '.agents/commands/quoted.md'}]
        command = render_core.build_context(self.root, manifest, [])['commands'][0]
        self.assertIn("'''", command['inline'])
        self.assertNotIn("'''", command['inline_toml'])



class StaleGeneratedFileTests(RenderedProject):
    """A role or command removed from the manifest leaves no generated file behind."""

    def test_without_a_record_the_header_still_identifies_retired_files(self):
        (self.root / '.harness/generated.json').unlink()
        bootstrap = self.root / '.agents/bootstrap.sh'
        header = 'AUTOGENERATED from `.agents/{}` — DO NOT EDIT. Edit that file'
        role, command = header.format('subagents/retired/SUBAGENT.md'), header.format('commands/retired.md')
        stale = {'.claude/agents/retired.md': '---\nname: retired\n---\n<!-- ' + role + ' -->\n',
                 '.claude/commands/retired.md': '---\ndescription: x\n---\n\n<!-- ' + command + ' -->\n',
                 '.gemini/commands/retired.toml': '# ' + command + '\n',
                 '.cursor/commands/harness-retired.md': '---\ndescription: x\n---\n<!-- ' + command + ' -->\n',
                 # As the templates wrote them until 2026-11-24
                 '.claude/agents/older.md': '---\nname: older\n---\n# older — sub-agent\n\n> AUTOGENERATED FROM .agents/agentic.json'
                                            ' — DO NOT EDIT. Regenerate with: ./.agents/bootstrap.sh claude-code\n',
                 '.gemini/commands/older.toml': '# AUTOGENERATED FROM .agents/agentic.json — DO NOT EDIT.\n'}
        written = {'.claude/agents/mine.md': '# my own agent\n',
                   '.claude/agents/careful.md': '---\nname: careful\n---\nNever edit a file that says AUTOGENERATED.\n',
                   '.claude/commands/quoting.md': 'Look for `<!-- ' + command + ' -->` first.\n',
                   '.cursor/commands/explains.md': 'Files marked AUTOGENERATED from the manifest are rewritten.\n'}
        for relative, text in stale.items():
            (self.root / relative).write_text(text)
        for relative, text in written.items():
            (self.root / relative).write_text(text)
        try:
            drift = subprocess.run([str(bootstrap), '--check'], cwd=str(self.root), env=clean_env(),
                                   text=True, capture_output=True)
            self.assertNotEqual(drift.returncode, 0)
            self.assertEqual(sorted(line.split(' (')[0].rsplit('/', 1)[1] for line in drift.stdout.splitlines()
                                    if 'no longer in .agents/agentic.json' in line),
                             ['harness-retired.md', 'older.md', 'older.toml', 'retired.md', 'retired.md', 'retired.toml'])
            for cli in ('claude-code', 'gemini-cli', 'cursor'):
                self.run_tool(bootstrap, cli, cwd=self.root)
            for relative in stale:
                self.assertFalse((self.root / relative).exists(), relative)
            for relative, text in written.items():
                self.assertEqual((self.root / relative).read_text(), text, relative)
            self.assertTrue((self.root / '.claude/agents/fixture-engineer.md').is_file())
        finally:
            for relative in [*stale, *written]:
                path = self.root / relative
                if path.exists():
                    path.unlink()

if __name__ == '__main__':
    unittest.main()
