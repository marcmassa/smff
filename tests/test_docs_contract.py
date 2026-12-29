"""Documentation and authored-file contract (T23): size limit, links, and documented commands."""
from pathlib import Path
import re
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
COMMON = ROOT / '.agents/adapters/_common'
sys.path.insert(0, str(ROOT / '.githooks'))
from token_limit import MAX_BYTES, feature_records
sys.path.pop(0)
LOCKFILES = ('.lock', 'package-lock.json')
LINK = re.compile(r'(?<!\!)\[[^\]]+\]\(([^)\s]+)\)')
COMMAND = re.compile(r'bootstrap\.sh\s+((?:--)?[a-z][a-z-]*)')


def tracked():
    names = subprocess.run(['git', '-C', str(ROOT), 'ls-files', '-z'], stdout=subprocess.PIPE,
                           check=True).stdout.decode('utf-8').split('\0')
    return [name for name in names if name]


def documents():
    return [name for name in tracked() if name.endswith('.md') and not name.startswith(
        ('progress/', 'specs/', 'examples/'))]


class AuthoredFileLimitTests(unittest.TestCase):
    def test_no_tracked_authored_file_exceeds_the_limit(self):
        oversized = [(name, (ROOT / name).stat().st_size) for name in tracked()
                     if (ROOT / name).is_file() and not name.endswith(LOCKFILES)
                     and (ROOT / name).stat().st_size > MAX_BYTES
                     and not feature_records(name.encode(), (ROOT / name).read_bytes())]
        self.assertEqual(oversized, [])

    def test_navigation_entry_stays_short(self):
        self.assertLessEqual(len((ROOT / 'AGENTS.md').read_text().splitlines()), 120)


class RendererStructureTests(unittest.TestCase):
    def test_entry_point_reexports_the_split_modules(self):
        sys.path.insert(0, str(COMMON))
        try:
            import render
            import render_adapters
            import render_core
        finally:
            sys.path.remove(str(COMMON))
        self.assertIs(render.RENDERERS, render_adapters.RENDERERS)
        self.assertIs(render.load_manifest, render_core.load_manifest)
        for name in ('build_context', 'validate_init', 'export_template', 'profile_project',
                     '_merge_unique_ordered', 'load_soul_content', 'main'):
            self.assertTrue(callable(getattr(render, name)), name)

    def test_modules_do_not_import_the_entry_point(self):
        for module in sorted(COMMON.glob('render_*.py')):
            text = module.read_text()
            self.assertNotRegex(text, r'(?m)^(?:from render import|import render$)', module.name)


class LinkTests(unittest.TestCase):
    def test_sponsors_link_matches_funding_account(self):
        funding = (ROOT / '.github/FUNDING.yml').read_text(encoding='utf-8')
        self.assertIn('github: marcmassa', funding.splitlines())
        links = LINK.findall((ROOT / 'README.md').read_text(encoding='utf-8'))
        self.assertEqual(links.count('https://github.com/sponsors/marcmassa'), 1)

    def test_relative_links_resolve(self):
        broken = []
        for name in documents():
            base = (ROOT / name).parent
            for target in LINK.findall((ROOT / name).read_text(encoding='utf-8')):
                if re.match(r'^(?:[a-z]+:|#)', target):
                    continue
                path = target.split('#', 1)[0]
                if path and not (base / path).exists():
                    broken.append('{} -> {}'.format(name, target))
        self.assertEqual(broken, [])

    def test_anchors_into_other_documents_exist(self):
        def anchors(path):
            slugs = set()
            for line in path.read_text(encoding='utf-8').splitlines():
                if line.startswith('#'):
                    title = line.lstrip('#').strip().lower()
                    slugs.add(re.sub(r'[^a-z0-9 _-]', '', title).replace(' ', '-'))
            return slugs
        broken = []
        for name in documents():
            base = (ROOT / name).parent
            for target in LINK.findall((ROOT / name).read_text(encoding='utf-8')):
                if re.match(r'^[a-z]+:', target) or '#' not in target:
                    continue
                path, anchor = target.split('#', 1)
                document = (base / path) if path else (ROOT / name)
                if document.suffix == '.md' and document.is_file() and anchor not in anchors(document):
                    broken.append('{} -> {}'.format(name, target))
        self.assertEqual(broken, [])

    def test_contributing_covers_the_required_topics(self):
        text = (ROOT / 'CONTRIBUTING.md').read_text()
        for topic in ('core.hooksPath', 'docs/team-policy.md', 'docs/maintenance.md', 'rollback',
                      '## Releases', 'explicit authorization'):
            self.assertIn(topic, text)
        self.assertIn('CONTRIBUTING.md', (ROOT / 'README.md').read_text())


class ReleaseEvidenceDocsTests(unittest.TestCase):
    def test_pilot_versions_and_the_limits_of_validation_are_explicit(self):
        text = (ROOT / 'docs/pilots/README.md').read_text()
        for term in ('MAJOR.MINOR.PATCH', 'v1.0.0', '1.0.0-rc.1', 'deliberate lie'):
            with self.subTest(term=term):
                self.assertIn(term, text)

    def test_commit_messages_distinguish_testing_from_committing(self):
        text = (ROOT / 'docs/pilots/two-tools-one-person.md').read_text()
        claims = ' '.join(text.split('## What it shows')[1].split('##')[0].split())
        self.assertRegex(claims, r'Seven .*Claude Code committed')
        self.assertRegex(claims, r'96d80e7.*dc88f5f.*tests.*who committed')

    def test_r30_separates_fixture_checks_from_real_evidence(self):
        table = (ROOT / 'releases/1.0.0/requirements.md').read_text()
        row = next(line for line in table.splitlines() if line.startswith('| R30 |'))
        self.assertIn('**Missing**', row)
        self.assertNotIn('the validator works', row.lower())
        self.assertIn('fixtures', row)
        self.assertIn('reviewed', row)
        self.assertIn('small-team', row)


class DocumentedCommandTests(unittest.TestCase):
    def test_maintenance_explains_how_to_keep_shared_context(self):
        text = (ROOT / 'docs/maintenance.md').read_text(encoding='utf-8')
        self.assertIn('update-keep ../my-project .agents/harness/context/shared-context.md', text)

    def test_maintenance_lists_the_cursor_rules_for_earlier_installs(self):
        text = (ROOT / 'docs/maintenance.md').read_text(encoding='utf-8')
        for rule in ('/.cursor/rules/harness-*.mdc', '/.cursor/commands/harness-*.md'):
            self.assertIn(rule, text.splitlines())

    def test_every_documented_bootstrap_command_exists(self):
        script = (ROOT / '.agents/bootstrap.sh').read_text()
        dispatch = script[script.index('case "${1:-}" in'):]
        known = set(re.findall(r'(?m)^\s{4}([a-z|*-]+|--[a-z|-]+(?:\|[a-z|-]+)*)\)', dispatch))
        names = {part for pattern in known for part in pattern.split('|')}
        sys.path.insert(0, str(COMMON))
        try:
            import render
        finally:
            sys.path.remove(str(COMMON))
        names |= set(render.RENDERERS)
        missing = []
        for name in documents() + ['.agents/bootstrap.sh']:
            for command in COMMAND.findall((ROOT / name).read_text(encoding='utf-8').replace('../smff-old/.agents/bootstrap.sh', '')):  # another version
                if command.endswith('-'):
                    continue  # a shell variable completes it (usage text)
                if command in names or (command.startswith('workflow-') and 'workflow-*' in names):
                    continue
                missing.append('{}: {}'.format(name, command))
        self.assertEqual(sorted(set(missing)), [])

    def test_the_page_of_maintenance_has_every_option_of_an_update(self):
        taken = set(re.findall(r"add_argument\('(--[a-z-]+)'", (ROOT / '.agents/lib/update.py').read_text(encoding='utf-8')))
        self.assertIn('--through', taken)
        said = set(re.findall(r'--[a-z][a-z-]*', (ROOT / 'docs/maintenance.md').read_text(encoding='utf-8')))
        self.assertEqual(taken - said, {'--source'})  # bootstrap.sh gives it, never a person

    def test_the_pages_tell_the_same_of_the_hook_in_rust(self):
        for name in ('README.md', 'docs/framework-overview.md', 'docs/maintenance.md'):
            said = ' '.join((ROOT / name).read_text(encoding='utf-8').split())
            with self.subTest(name=name):
                self.assertRegex(said, r'(?i)\ball else works')
                self.assertRegex(said, r'Going back\b[^.]* returns the hook in Python[^|]{0,30} needs? no program')

    def test_workflow_commands_named_in_docs_are_real(self):
        sys.path.insert(0, str(ROOT / '.agents/lib'))
        try:
            import workflow_cli
            actions = workflow_cli.parser()._actions  # it loads the commands of `team` too
        finally:
            sys.path.remove(str(ROOT / '.agents/lib'))
        choices = set()
        for action in actions:
            if getattr(action, 'choices', None):
                choices |= set(action.choices)
        named = set()
        for name in documents():
            named |= set(re.findall(r'(?<![\w/-])workflow-([a-z]+(?:-[a-z]+)*)(?![\w.-])',
                                    (ROOT / name).read_text()))
        self.assertTrue(named)
        self.assertEqual(sorted(named - choices), [])


if __name__ == '__main__':
    unittest.main()
