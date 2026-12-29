"""The slash commands' own texts: the gates each one names, in order, and what it forbids."""
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
COMMANDS = ROOT / '.agents/commands'


class CanonicalCommandTests(unittest.TestCase):
    def text(self, name):
        return (COMMANDS / (name + '.md')).read_text(encoding='utf-8')

    def test_commands_use_the_shared_gates(self):
        for name, phrases in (('spec', ['workflow-init', 'workflow-transition', '--target spec_ready']),
                              ('approve', ['workflow-approve', 'workflow-transition', '--target in_progress']),
                              ('implement', ['workflow-validate', '--target in_progress']),
                              ('done', ['workflow-evidence', 'workflow-run-checks', 'workflow-review',
                                        '--target done']),
                              ('status', ['workflow-check'])):
            for phrase in phrases:
                self.assertIn(phrase, self.text(name), '{}: {}'.format(name, phrase))

    def test_a_fix_reaches_the_main_line_only_through_the_verified_merge(self):
        text = self.text('fix')
        self.assertIn('bootstrap.sh integrate fix/<item>', text)
        self.assertLess(text.index('write a test that fails'), text.index('Make the smallest change'))
        self.assertLess(text.index('Remove the item'), text.index('bootstrap.sh integrate'))
        self.assertIn('propose `/spec`', text)
        for guard in ('Never merge by hand', 'Never edit an approved spec', 'Never push'):
            self.assertIn(guard, text)
        self.assertNotIn('git push', text)
        self.assertNotIn('git merge', text)

    def test_every_command_file_is_declared_in_the_manifest(self):
        declared = {item['body_file'] for item in json.loads((ROOT / '.agents/agentic.json').read_text())['commands']}
        self.assertEqual(declared, {'.agents/commands/' + path.name for path in COMMANDS.glob('*.md')})

    def test_human_gates_are_retained(self):
        self.assertIn('Only the human may approve', self.text('approve'))
        self.assertIn('not authentication', self.text('approve'))
        self.assertIn('Never invent reviewer names', self.text('done'))
        self.assertIn('external documents', self.text('implement').lower())

    def test_commands_do_not_edit_status_directly(self):
        for name in ('spec', 'approve', 'done'):
            self.assertNotRegex(self.text(name), r'[Ss]et `status: "(in_progress|done)"`')
            self.assertNotIn('status: "done"`.', self.text(name))

    def test_generated_adapter_delegates_to_canonical_body(self):
        generated = ROOT / '.claude/commands/approve.md'
        if not generated.exists():
            self.skipTest('claude-code adapter is not rendered in this checkout')
        self.assertIn('.agents/commands/approve.md', generated.read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
