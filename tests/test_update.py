"""Update plan, apply, and restore (T21): three-way rule, backups, interruption, containment."""
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / '.agents/lib'))

import install_record  # noqa: E402
import inventory  # noqa: E402
import pending  # noqa: E402
import update  # noqa: E402

BASE = {'check.sh': '#!/bin/sh\necho v1\n', '.agents/lib/tool.py': 'VERSION = 1\n',
        '.agents/lib/old.py': 'gone in v2\n', 'docs/guide.md': 'guide v1\n',
        'feature_list.json': '{"features": []}\n', 'README.md': 'starter readme\n'}
NEXT = {'check.sh': '#!/bin/sh\necho v2\n', '.agents/lib/tool.py': 'VERSION = 2\n',
        '.agents/lib/new.py': 'added in v2\n', 'docs/guide.md': 'guide v1\n',
        'feature_list.json': '{"features": ["template"]}\n', 'README.md': 'new starter readme\n',
        'docs/extra.md': 'a new framework doc\n', 'steering/sample.md': 'starter steering\n',
        '.agents/subagents/reviewer/SUBAGENT.md': 'scaffold role\n'}
# An update whose process is killed at the call number argv[3] of the function argv[2] of update_journal.py.
KILLED = '''
import os, signal, sys
sys.path.insert(0, sys.argv[1])
import update, update_journal
real, left = getattr(update_journal, sys.argv[2]), [int(sys.argv[3])]
def killed(*args, **options):
    left[0] -= 1
    if not left[0]:
        os.kill(os.getpid(), signal.SIGKILL)
    return real(*args, **options)
setattr(update_journal, sys.argv[2], killed)
sys.exit(update.main(sys.argv[4:]))
'''


class UpdateTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='harness-update-')
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        self.project = self.tree('project', BASE)
        self.release = self.tree('release', NEXT)

    def tree(self, name, files):
        root = self.base / name
        for relative, content in files.items():
            path = root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)
        install_record.create(root)
        return root

    def write(self, relative, content, root=None):
        path = (root or self.project) / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)

    def read(self, relative):
        return (self.project / relative).read_text()

    def plan(self):
        return update.plan_update(self.project, self.release)

    def actions(self):
        return {item['path']: item['action'] for item in self.plan()['actions']}

    def apply(self):
        return update.apply_update(self.project, self.release, self.plan()['plan_digest'])

    def killed(self, function, call, *args):
        """Run update.py in a process that is killed there."""
        result = subprocess.run([sys.executable, '-c', KILLED, str(ROOT / '.agents/lib'), function, str(call),
                                 '--release', str(self.release)] + [str(arg) for arg in args], text=True, capture_output=True)
        self.assertEqual(result.returncode, -signal.SIGKILL, result.stdout + result.stderr)

    def snapshot(self):
        return {path.relative_to(self.project).as_posix(): path.read_bytes()
                for path in sorted(self.project.rglob('*'))
                if path.is_file() and '.harness/backups' not in path.as_posix()}

    def set_version(self, root, version):
        path = root / inventory.INVENTORY
        document = json.loads(path.read_text())
        document['framework_version'] = version
        path.write_text(json.dumps(document))


class PlanTests(UpdateTest):
    def test_plan_classifies_every_path_and_changes_nothing(self):
        self.write('notes/mine.md', 'not part of the framework\n')
        before = self.snapshot()
        self.assertEqual(self.actions(), {
            'check.sh': 'replace', '.agents/lib/tool.py': 'replace', '.agents/lib/old.py': 'remove',
            '.agents/lib/new.py': 'add', 'docs/guide.md': 'current', 'docs/extra.md': 'add',
            'feature_list.json': 'keep', 'README.md': 'keep', 'steering/sample.md': 'keep',
            '.agents/subagents/reviewer/SUBAGENT.md': 'keep'})
        self.assertEqual(self.snapshot(), before)
        self.assertFalse((self.project / '.harness/backups').exists())

    def test_local_changes_deletions_and_foreign_files_are_conflicts(self):
        self.write('check.sh', '#!/bin/sh\necho customized\n')
        (self.project / '.agents/lib/tool.py').unlink()
        self.write('.agents/lib/old.py', 'still used here\n')
        self.write('.agents/lib/new.py', 'the project already had a file here\n')
        reasons = {item['path']: item['reason'] for item in self.plan()['actions']
                   if item['action'] == 'conflict'}
        self.assertEqual(reasons, {
            'check.sh': 'changed locally', '.agents/lib/tool.py': 'deleted locally',
            '.agents/lib/old.py': 'no longer shipped, but changed locally',
            '.agents/lib/new.py': 'a file of the project occupies this path'})

    def test_plan_digest_is_stable_and_tracks_the_project(self):
        first = self.plan()['plan_digest']
        self.assertEqual(self.plan()['plan_digest'], first)
        self.write('check.sh', 'edited\n')
        self.assertNotEqual(self.plan()['plan_digest'], first)

    def test_downgrade_and_missing_inventory_are_refused(self):
        self.set_version(self.release, '0.8.0')
        with self.assertRaisesRegex(ValueError, 'refusing to downgrade'):
            self.plan()
        (self.project / inventory.INVENTORY).unlink()
        with self.assertRaisesRegex(ValueError, 'update-adopt'):
            self.plan()

    def test_traversal_in_an_inventory_is_refused(self):
        outside = self.base / 'outside.txt'
        outside.write_text('untouched')
        for root in (self.project, self.release):
            path = root / inventory.INVENTORY
            original = path.read_text()
            document = json.loads(original)
            document['files']['../outside.txt'] = {'sha256': 'a' * 64, 'ownership': 'framework'}
            path.write_text(json.dumps(document))
            with self.assertRaisesRegex(ValueError, 'plain relative path'):
                self.plan()
            path.write_text(original)
        self.assertEqual(outside.read_text(), 'untouched')


class ApplyTests(UpdateTest):
    def test_apply_updates_owned_files_and_preserves_everything_else(self):
        self.write('notes/mine.md', 'mine\n')
        self.write('.cursor/rules/user.mdc', 'foreign tool configuration\n')
        journal = self.apply()
        self.assertEqual(journal['state'], 'complete')
        self.assertEqual(self.read('check.sh'), NEXT['check.sh'])
        self.assertEqual(self.read('.agents/lib/new.py'), NEXT['.agents/lib/new.py'])
        self.assertFalse((self.project / '.agents/lib/old.py').exists())
        self.assertEqual(self.read('feature_list.json'), BASE['feature_list.json'])
        self.assertEqual(self.read('README.md'), BASE['README.md'])
        self.assertEqual(self.read('docs/extra.md'), NEXT['docs/extra.md'])
        self.assertFalse((self.project / 'steering/sample.md').exists())
        self.assertFalse((self.project / '.agents/subagents/reviewer').exists())
        self.assertEqual(self.read('notes/mine.md'), 'mine\n')
        self.assertEqual(self.read('.cursor/rules/user.mdc'), 'foreign tool configuration\n')
        self.assertTrue(all(action in ('current', 'keep') for action in self.actions().values()))
        self.assertNotIn('.agents/lib/old.py', inventory.load(self.project)['files'])

    def test_conflicts_are_left_alone_and_the_incoming_copy_is_saved(self):
        self.write('check.sh', '#!/bin/sh\necho customized\n')
        journal = self.apply()
        self.assertEqual([item['path'] for item in journal['conflicts']], ['check.sh'])
        self.assertEqual(self.read('check.sh'), '#!/bin/sh\necho customized\n')
        saved = self.project / '.harness/backups' / journal['id'] / 'incoming/check.sh'
        self.assertEqual(saved.read_text(), NEXT['check.sh'])
        self.assertEqual(inventory.load(self.project)['conflicts'], ['check.sh'])
        self.assertEqual(self.actions()['check.sh'], 'conflict')
        update.keep(self.project, ['check.sh'])
        self.assertEqual(self.actions()['check.sh'], 'keep')
        self.assertNotIn('conflicts', {k: v for k, v in inventory.load(self.project).items() if v})

    def test_apply_refuses_a_stale_or_unreviewed_plan(self):
        reviewed = self.plan()['plan_digest']
        self.write('check.sh', 'edited after review\n')
        before = self.snapshot()
        with self.assertRaisesRegex(ValueError, 'changed since the plan was reviewed'):
            update.apply_update(self.project, self.release, reviewed)
        with self.assertRaisesRegex(ValueError, 'changed since the plan was reviewed'):
            update.apply_update(self.project, self.release, 'f' * 64)
        self.assertEqual(self.snapshot(), before)

    def test_symlinks_are_never_followed(self):
        outside = self.base / 'outside.py'
        outside.write_text('external file\n')
        (self.project / '.agents/lib/tool.py').unlink()
        (self.project / '.agents/lib/tool.py').symlink_to(outside)
        (self.project / 'docs').rename(self.project / 'real-docs')
        (self.project / 'docs').symlink_to(self.base)
        actions = self.actions()
        self.assertEqual(actions['.agents/lib/tool.py'], 'conflict')
        self.assertEqual(actions['docs/extra.md'], 'conflict')
        self.apply()
        self.assertEqual(outside.read_text(), 'external file\n')
        self.assertFalse((self.base / 'extra.md').exists())
        self.assertTrue((self.project / '.agents/lib/tool.py').is_symlink())

    def test_symlinked_backup_directory_is_refused(self):
        (self.project / '.harness/backups').symlink_to(self.base)
        before = self.snapshot()
        with self.assertRaises(ValueError):
            self.apply()
        self.assertEqual(self.snapshot(), before)


class RestoreTests(UpdateTest):
    def test_restore_returns_the_project_to_its_previous_bytes(self):
        before = self.snapshot()
        self.apply()
        self.assertNotEqual(self.snapshot(), before)
        result = update.restore_update(self.project)
        self.assertEqual(result['files'], 5)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.actions()['check.sh'], 'replace')
        self.apply()
        self.assertEqual(self.read('check.sh'), NEXT['check.sh'])

    def test_restore_refuses_to_overwrite_edits_made_after_the_update(self):
        self.apply()
        self.write('check.sh', '#!/bin/sh\necho edited after update\n')
        with self.assertRaisesRegex(ValueError, 'check.sh'):
            update.restore_update(self.project)
        self.assertEqual(self.read('check.sh'), '#!/bin/sh\necho edited after update\n')
        self.assertEqual(self.read('.agents/lib/tool.py'), NEXT['.agents/lib/tool.py'])
        update.restore_update(self.project, overwrite_edits=True)
        self.assertEqual(self.read('check.sh'), BASE['check.sh'])

    def test_interrupted_update_is_detected_and_recoverable(self):
        before = self.snapshot()
        self.killed('_mutate', 3, 'apply', self.project, '--plan', self.plan()['plan_digest'])
        self.assertNotEqual(self.snapshot(), before)
        with self.assertRaisesRegex(ValueError, 'interrupted update'):
            self.plan()
        update.restore_update(self.project)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.apply()['state'], 'complete')

    def test_nothing_to_restore_is_reported(self):
        with self.assertRaisesRegex(ValueError, 'no update to restore'):
            update.restore_update(self.project)


class LegacyAndCommandTests(UpdateTest):
    def test_legacy_adoption_then_update_touches_only_matching_files(self):
        (self.project / inventory.INVENTORY).unlink()
        self.write('check.sh', '#!/bin/sh\necho heavily customized\n')
        old = self.tree('old-release', BASE)
        install_record.adopt(self.project, old)
        actions = self.actions()
        self.assertEqual(actions['check.sh'], 'conflict')
        self.assertEqual(actions['.agents/lib/tool.py'], 'replace')
        self.assertEqual(actions['steering/sample.md'], 'keep')
        self.apply()
        self.assertEqual(self.read('check.sh'), '#!/bin/sh\necho heavily customized\n')
        self.assertEqual(self.read('.agents/lib/tool.py'), NEXT['.agents/lib/tool.py'])
        self.assertEqual(inventory.load(self.project)['framework_version'],
                         inventory.declared()['framework_version'])

    def test_adoption_recognizes_untouched_earlier_releases(self):
        (self.project / inventory.INVENTORY).unlink()
        self.write('check.sh', '#!/bin/sh\necho v0, an earlier published version\n')
        self.write('.agents/lib/tool.py', 'VERSION = "customized here"\n')
        known = {'check.sh': {inventory.digest(self.project / 'check.sh')},
                 '.agents/lib/tool.py': {'0' * 64}}
        result = install_record.adopt(self.project, self.release, known)
        self.assertEqual((result['earlier_release'], result['uncertain']), (1, 1))
        actions = self.actions()
        self.assertEqual(actions['check.sh'], 'replace')
        self.assertEqual(actions['.agents/lib/tool.py'], 'conflict')
        self.assertNotIn('.agents/lib/old.py', actions)

    def test_accept_resolves_named_conflicts_and_can_be_restored(self):
        self.write('check.sh', '#!/bin/sh\necho stale copy from an old release\n')
        self.write('.agents/lib/tool.py', 'custom\n')
        before = self.snapshot()
        with self.assertRaisesRegex(ValueError, 'not a conflict'):
            update.accept(self.project, self.release, ['docs/guide.md'])
        with self.assertRaisesRegex(ValueError, 'plain relative path'):
            update.accept(self.project, self.release, ['../outside'])
        result = update.accept(self.project, self.release, ['check.sh'])
        self.assertEqual(result['accepted'], ['check.sh'])
        self.assertEqual(self.read('check.sh'), NEXT['check.sh'])
        self.assertEqual(self.read('.agents/lib/tool.py'), 'custom\n')
        actions = self.actions()
        self.assertEqual(actions['check.sh'], 'current')
        self.assertEqual(actions['.agents/lib/tool.py'], 'conflict')
        update.restore_update(self.project)
        self.assertEqual(self.snapshot(), before)

    def test_bootstrap_commands_drive_a_real_export(self):
        consumer = self.base / 'consumer'
        env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_') and k != 'ROOT_DIR'}

        def run(*args):
            return subprocess.run([str(ROOT / '.agents/bootstrap.sh')] + [str(a) for a in args],
                                  text=True, capture_output=True, env=env, cwd=str(ROOT))

        self.assertEqual(run('export', consumer).returncode, 0)
        (consumer / 'docs/quality-checks.md').write_text('local edit\n')
        planned = run('update-plan', consumer)
        self.assertEqual(planned.returncode, 0, planned.stderr)
        self.assertIn('conflict docs/quality-checks.md  (changed locally)', planned.stdout)
        digest = planned.stdout.strip().rsplit(' ', 1)[-1]
        self.assertEqual(run('update-apply', consumer).returncode, 1)
        applied = run('update-apply', consumer, '--plan', digest)
        self.assertEqual(applied.returncode, 0, applied.stderr)
        self.assertEqual(json.loads(applied.stdout)['conflicts'], ['docs/quality-checks.md'])
        self.assertEqual(run('update-restore', consumer).returncode, 0)
        self.assertEqual(run('update-plan', consumer / 'missing').returncode, 1)


class ProjectFromBeforeTests(UpdateTest):
    """A project whose export had SMFF's documents and no brief, updated to a release that has the brief."""
    OWN = {'README.md': '# Shop\n', 'DESIGN.md': '# Design of the shop\n', 'LICENSE': 'All rights reserved.\n',
           'SECURITY.md': 'Write to security@example.invalid.\n', 'examples/add-user-api/README.md': '# Example\n',
           'steering/global-conventions.md': '# Conventions\n\nNames are in English.\n'}

    def run_tool(self, source, *args):
        env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_') and k != 'ROOT_DIR'}
        result = subprocess.run([str(source / '.agents/bootstrap.sh')] + [str(arg) for arg in args], text=True,
                                capture_output=True, env=env, cwd=str(source))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout

    def setUp(self):
        super().setUp()
        self.project = self.base / 'before'
        self.run_tool(ROOT, 'export', self.project)
        self.new = ['.agents/LICENSE'] + ['.agents/skeletons/{}.md'.format(name) for name in ('DESIGN', 'PROJECT', 'README')]
        for name in self.new + ['PROJECT.md', inventory.INVENTORY]:
            (self.project / name).unlink()
        for name, content in self.OWN.items():
            self.write(name, content)
        install_record.create(self.project)

    def files(self):
        """Its files without the ones that Python or an update leaves."""
        return {name: self.read(name) for name in inventory.payload(self.project)}

    def test_r11_an_update_adds_no_brief_and_removes_nothing(self):
        before = self.files()
        planned = self.run_tool(ROOT, 'update-plan', self.project)
        self.assertEqual([line.split()[:2] for line in planned.splitlines() if line.startswith('  ')],
                         [['add', name] for name in self.new])
        self.run_tool(ROOT, 'update-apply', self.project, '--plan', planned.split()[-1])
        after = self.files()
        self.assertEqual(set(after) - set(before), set(self.new))
        self.assertEqual({name for name in before if after.get(name) != before[name]}, set())
        self.assertFalse(pending.is_new(self.project))
        self.assertIn('0 modified, 0 missing', self.run_tool(self.project, 'version'))

    def test_r11_a_project_with_fleet_plans_the_update_of_another(self):
        other = self.base / 'other'
        subprocess.run(['cp', '-R', str(self.project), str(other)], check=True)
        self.run_tool(ROOT, 'update-apply', self.project, '--plan', self.run_tool(ROOT, 'update-plan', self.project).split()[-1])
        before = self.files()
        lines = [self.run_tool(source, 'update-plan', other).splitlines()[:-1] for source in (ROOT, self.project)]
        self.assertEqual(lines[0], lines[1])
        self.assertEqual(self.files(), before)
        exported = self.base / 'exported'
        self.run_tool(self.project, 'export', exported)
        for name in ('README.md', 'DESIGN.md', 'PROJECT.md'):
            self.assertEqual((exported / name).read_bytes(), (ROOT / '.agents/skeletons' / name).read_bytes(), name)
        self.assertEqual((exported / '.agents/LICENSE').read_bytes(), (ROOT / 'LICENSE').read_bytes())
        self.assertFalse((exported / 'LICENSE').exists())


if __name__ == '__main__':
    unittest.main()
