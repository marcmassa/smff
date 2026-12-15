"""`spec-dirs` and symbolic links: spec entries that are links, links elsewhere into a spec directory,
dangling links, and a second run that changes nothing."""
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

from test_spec_dirs import DESIGN, REQUIREMENTS, TASKS, Fixture
from workflow_support import ROOT, clean_env

sys.path.insert(0, str(ROOT / '.agents/lib'))

import spec_migrate  # noqa: E402

FEATURES = [{'id': 'F-1', 'name': 'alpha', 'status': 'pending', 'sdd': True},
            {'id': 'F-2', 'name': 'beta', 'status': 'pending', 'sdd': True},
            {'id': 'F-3', 'name': 'gamma', 'status': 'pending', 'sdd': True}]


class LinkFixture(Fixture):
    def git(self, *args):
        base = ['git', '-C', str(self.root), '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
                '-c', 'commit.gpgsign=false', '-c', 'core.hooksPath=/dev/null']
        result = subprocess.run(base + list(args), env=clean_env(), capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def spec(self, relative):
        for name, content in (('requirements.md', REQUIREMENTS), ('design.md', DESIGN), ('tasks.md', TASKS)):
            self.write('{}/{}'.format(relative, name), content)

    def link(self, relative, target):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        os.symlink(target, str(path))

    def setUp(self):
        super().setUp()
        self.write('feature_list.json', json.dumps({'features': FEATURES}, indent=2) + '\n')
        self.spec('specs/alpha')
        self.spec('specs/beta')
        self.write('README.md', 'Start at .kiro/specs/alpha/tasks.md.\n')
        self.git('init', '-q')

    def commit(self):
        self.git('add', '-A')
        self.git('commit', '-q', '-m', 'start')

    def snapshot(self):
        """Every file's bytes and every link's text, without following links."""
        found = {}
        for current, folders, files in os.walk(str(self.root)):
            folders[:] = [name for name in folders if name != '.git']
            for name in folders + files:
                path = Path(current) / name
                relative = path.relative_to(self.root).as_posix()
                if path.is_symlink():
                    found[relative] = ('link', os.readlink(str(path)))
                elif path.is_file():
                    found[relative] = path.read_bytes()
        return found

    def readlink(self, relative):
        return os.readlink(str(self.root / relative))

    def migrate(self, expected=0):
        code, lines = spec_migrate.run(self.root, migrate=True)
        text = '\n'.join(lines)
        self.assertEqual(code, expected, text)
        return text


class SpecEntryLinkTests(LinkFixture):
    """`.kiro/specs/<name>` links to `specs/<name>`, next to a real directory, as in harness-manager."""

    def setUp(self):
        super().setUp()
        self.link('.kiro/specs/alpha', '../../specs/alpha')
        self.spec('.kiro/specs/beta')  # a real directory in the same base
        self.commit()
        self.link('.kiro/specs/gamma', '../../specs/gamma')  # untracked, and dangling until gamma exists
        self.spec('specs/gamma')

    def test_the_dry_run_renames_the_link_and_shows_where_it_will_point(self):
        before = self.snapshot()
        code, lines = spec_migrate.run(self.root)
        text = '\n'.join(lines)
        self.assertEqual(code, 0, text)
        self.assertEqual(self.snapshot(), before, 'a dry run changes nothing')
        self.assertNotIn('not a plain directory', text)
        self.assertIn('rename link .kiro/specs/alpha -> .kiro/specs/F-1-alpha (F-1, git mv)', text)
        self.assertIn('rename link .kiro/specs/gamma -> .kiro/specs/F-3-gamma (F-3, plain rename)', text)
        self.assertIn('rename .kiro/specs/beta/ -> .kiro/specs/F-2-beta/ (F-2, git mv)', text)
        self.assertIn('    .kiro/specs/alpha -> ../../specs/alpha becomes .kiro/specs/F-1-alpha -> ../../specs/F-1-alpha',
                      text)
        self.assertIn('; 2 links to retarget', text)

    def test_the_migration_renames_the_link_with_git_mv_and_keeps_it_relative(self):
        text = self.migrate()
        self.assertFalse(os.path.lexists(str(self.root / '.kiro/specs/alpha')))
        self.assertEqual(self.readlink('.kiro/specs/F-1-alpha'), '../../specs/F-1-alpha')
        self.assertTrue((self.root / '.kiro/specs/F-1-alpha/tasks.md').is_file(), 'the link resolves')
        self.assertEqual(self.readlink('.kiro/specs/F-3-gamma'), '../../specs/F-3-gamma')
        self.assertTrue((self.root / '.kiro/specs/F-2-beta/tasks.md').is_file())
        status = self.git('status', '--porcelain')
        self.assertIn('.kiro/specs/alpha -> .kiro/specs/F-1-alpha', status, 'tracked link: git mv')
        self.assertIn('?? .kiro/specs/F-3-gamma', status, 'untracked link: a plain rename')
        self.assertIn('  retargeted: .kiro/specs/F-1-alpha -> ../../specs/F-1-alpha', text)
        self.assertIn('; 2 links retargeted', text)
        self.assertEqual(self.read('README.md'), 'Start at .kiro/specs/F-1-alpha/tasks.md.\n')

    def test_a_second_run_changes_nothing(self):
        self.migrate()
        after = self.snapshot()
        text = self.migrate()
        self.assertEqual(self.snapshot(), after)
        self.assertIn('summary: 0 renamed, 6 already new, 0 refused; references rewritten in 0 files', text)
        self.assertNotIn('retargeted', text)
        self.assertIn('already new .kiro/specs/F-1-alpha\n', text + '\n')
        code, lines = spec_migrate.run(self.root)
        self.assertEqual(code, 0)
        self.assertNotIn('apply with', '\n'.join(lines))
        self.assertNotIn('links into', '\n'.join(lines))

    def read(self, relative):
        return (self.root / relative).read_text(encoding='utf-8')


class LinksElsewhereTests(LinkFixture):
    def setUp(self):
        super().setUp()
        self.link('docs/current-spec', '../specs/alpha')
        self.link('docs/tasks.md', '../specs/alpha/tasks.md')
        self.link('progress/absolute', str(self.root / 'specs/beta'))
        self.link('specs/alpha/peer.md', '../beta/design.md')  # moves with alpha, into beta
        self.link('docs/readme', '../README.md')  # not about specs
        self.link('docs/ghost', '../specs/ghost')  # dangling, into a spec base
        self.link('docs/node_modules/pkg/spec', '../../../specs/alpha')  # never walked
        self.commit()

    def test_links_into_a_renamed_directory_follow_it(self):
        text = self.migrate()
        self.assertEqual(self.readlink('docs/current-spec'), '../specs/F-1-alpha')
        self.assertEqual(self.readlink('docs/tasks.md'), '../specs/F-1-alpha/tasks.md')
        self.assertEqual(self.readlink('progress/absolute'), str(self.root / 'specs/F-2-beta'), 'absolute stays absolute')
        self.assertEqual(self.readlink('specs/F-1-alpha/peer.md'), '../F-2-beta/design.md')
        for relative in ('docs/current-spec/tasks.md', 'docs/tasks.md', 'progress/absolute/tasks.md',
                         'specs/F-1-alpha/peer.md'):
            self.assertTrue((self.root / relative).is_file(), relative)
        self.assertEqual(self.readlink('docs/node_modules/pkg/spec'), '../../../specs/alpha')
        self.assertIn('; 4 links retargeted', text)

    def test_a_link_whose_target_is_not_a_spec_directory_is_reported_and_left_alone(self):
        before = {name: self.readlink(name) for name in ('docs/readme', 'docs/ghost')}
        code, lines = spec_migrate.run(self.root)
        text = '\n'.join(lines)
        self.assertEqual(code, 0, text)
        self.assertIn('links into a spec base whose target is not a spec directory (left alone):\n'
                      '    docs/ghost -> ../specs/ghost', text)
        self.assertNotIn('docs/readme', text)
        text = self.migrate()
        self.assertIn('    docs/ghost -> ../specs/ghost', text)
        self.assertEqual({name: self.readlink(name) for name in before}, before)

    def test_a_second_run_changes_nothing(self):
        self.migrate()
        after = self.snapshot()
        text = self.migrate()
        self.assertEqual(self.snapshot(), after)
        self.assertNotIn('retargeted', text)


class OtherLinkShapesTests(LinkFixture):
    def test_a_spec_entry_link_to_nothing_is_refused_and_left_alone(self):
        self.link('.kiro/specs/beta', '../../nowhere/beta')
        self.commit()
        text = self.migrate(expected=1)
        self.assertIn('refused .kiro/specs/beta -> .kiro/specs/F-2-beta: a link whose target is not a spec '
                      'directory (-> ../../nowhere/beta)', text)
        self.assertEqual(self.readlink('.kiro/specs/beta'), '../../nowhere/beta')
        self.assertTrue((self.root / 'specs/F-1-alpha').is_dir(), 'the other renames still happen')

    def test_a_link_left_dangling_by_an_earlier_rename_is_repaired(self):
        (self.root / 'specs/beta').rename(self.root / 'specs/F-2-beta')
        self.link('.kiro/specs/beta', '../../specs/beta')
        self.commit()
        self.migrate()
        self.assertEqual(self.readlink('.kiro/specs/F-2-beta'), '../../specs/F-2-beta')
        self.assertTrue((self.root / '.kiro/specs/F-2-beta/tasks.md').is_file())

    def test_a_spec_base_that_is_a_link_to_another_is_planned_once(self):
        self.link('.kiro/specs', '../specs')
        self.commit()
        code, lines = spec_migrate.run(self.root)
        text = '\n'.join(lines)
        self.assertEqual(code, 0, text)
        self.assertNotIn('.kiro/specs/alpha ->', text)
        self.assertIn('    README.md (1)', text, 'references through the linked base are still rewritten')
        self.migrate()
        self.assertEqual(self.readlink('.kiro/specs'), '../specs')
        self.assertTrue((self.root / '.kiro/specs/F-1-alpha/tasks.md').is_file())


if __name__ == '__main__':
    unittest.main()
