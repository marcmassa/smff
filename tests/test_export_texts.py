"""What an export says is of the project that receives it: no dead link, nothing of the repository of SMFF."""
import json
import posixpath
import re
from unittest import main

from m1_support import ROOT
from test_modules import ExportTest

import inventory  # noqa: E402

LINK = re.compile(r'(?<!!)\[[^\]]+\]\(([^)\s]+)\)')
QUOTED = re.compile(r'`((?:\.agents|\.github|\.githooks|docs|hooks|releases|specs|steering|tests)/[\w./-]+)`')
IDS = re.compile(r'\b(?:FEAT|MAINT)-\d{3}\b')
# An id in an example, or that the code needs: any other is a feature of SMFF, which a project does not have.
EXAMPLES = {
    '.agents/INSTALL.md': {'FEAT-001'}, '.agents/adapters/claude-code/README.md': {'FEAT-007'},
    '.agents/adapters/claude-code/claude-workflows/implement-phases.js': {'FEAT-007', 'FEAT-008'},
    '.agents/commands/spec.md': {'FEAT-010'}, '.agents/lib/panel_features.py': {'FEAT-013'},
    '.agents/lib/release.py': {'FEAT-010'}, '.agents/lib/spec_paths.py': {'FEAT-010'},
    '.agents/subagents/architect-qa/SUBAGENT.md': {'FEAT-010'}, 'docs/framework-overview.md': {'FEAT-001'},
    'docs/panel.md': {'FEAT-001'}, 'docs/sdd.md': {'FEAT-010', 'FEAT-003'}, 'docs/telemetry.md': {'FEAT-013'},
    'specs/README.md': {'FEAT-010'}}
# Paths that a project gets later, or examples. The files of the source that a text names as such: its tests, and one workflow.
NAMED = {'docs/previous/', '.agents/hooks.json', 'specs/FEAT-010-web-foundation/', '.github/workflows/'}
SOURCE = {'docs/trusted-review.md': '.github/workflows/trusted-review.yml', 'docs/workflow-contract.md': '.github/workflows/trusted-review.yml',
          'docs/compatibility.md': 'tests/',
          'docs/quality-checks.md': 'tests/run-suites.sh', '.githooks/README.md': 'tests/test_token_limit.sh'}
SPANISH = {'.agents/LICENSE', '.agents/panel/', '.agents/measures/', '.agents/orders/', '.agents/create/', '.agents/lib/digest', '.agents/lib/impl_log.py', '.agents/lib/panel_model.py'}


class ExportTextTests(ExportTest):
    def texts(self):
        for name in inventory.payload(self.release):
            try:
                yield name, (self.release / name).read_text(encoding='utf-8')
            except UnicodeDecodeError:
                continue

    def test_no_link_is_dead(self):
        dead = []
        for name, text in self.texts():
            if not name.endswith('.md'):
                continue
            folder = posixpath.dirname(name)
            for target in LINK.findall(text):
                path = target.split('#')[0]
                if path and not re.match(r'[a-z]+:', target) and not (self.release / folder / path).exists():
                    dead.append((name, target))
            for path in QUOTED.findall(text):
                in_source = name in SOURCE and path.startswith(SOURCE[name]) and re.search(
                    r'source\s+of\s+SMFF|not in an installed project', text)
                if path not in NAMED and not in_source and not (self.release / path).exists():
                    dead.append((name, path))
        self.maxDiff = None
        self.assertEqual(dead, [])

    def test_no_feature_of_smff_is_named(self):
        self.assertIn('FEAT-010', {item['id'] for item in json.loads((ROOT / 'feature_list.json').read_text())['features']})
        found = [(name, one) for name, text in self.texts() for one in sorted(set(IDS.findall(text)) - EXAMPLES.get(name, set()))]
        self.assertEqual(found, [])

    def test_the_repository_of_smff_is_not_named(self):
        self.assertEqual([name for name, text in self.texts() if re.search(r'harness-sdd-template|marcmassa', text, re.I)], [])

    def test_the_texts_are_in_english(self):
        self.assertEqual([name for name, text in self.texts() if re.search('[áéíóúñ¿¡]', text)
                          and not name.startswith(tuple(SPANISH))], [])


if __name__ == '__main__':
    main()
