"""A project installed with 0.9.0 is updated to a version without `spec-dirs` and `harness.sh`: what SMFF put there and nobody changed
goes, what the person changed stays and is named, and specs in the folders of before are still read."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from test_m5_e2e import ROOT, ExportedProject, clean_env

import inventory
import update_text

# 0.9.0 before the retirement, a commit that every clone has. The Python that went to Rust and the list of the commands came after it:
# they are added by hand.
BEFORE = '857a55b'
QUEUE, SCRIPT, SCOPE = '.agents/harness/context/task-queue.json', '.agents/harness/harness.sh', '.agents/lib/spec_scope.py'
EVENTS = '.agents/lib/agent_events.py'
RETIRED = {QUEUE, SCRIPT, SCOPE, '.agents/harness/context/agent-results/.gitkeep', '.agents/lib/spec_migrate.py', '.agents/lib/spec_links.py'}
NAMES = 'spec-dirs', 'spec_migrate', 'spec_links', 'spec_scope', 'harness.sh', 'task-queue', 'agent-results', 'FEAT-009'
SPEC = {'requirements.md': '# Requirements\n\n### R1 — Greet\n- The service SHALL greet.\n', 'design.md': '# Design\n',
        'tasks.md': '# Tasks\n\n## Phase 1 — Greet\n\n- [ ] **T1** — Say hello _(R1)_\n'}


def setUpModule():
    """The project of before is exported once, and each test has a copy."""
    global made
    made = None
    if subprocess.run(['git', '-C', str(ROOT), 'cat-file', '-e', BEFORE + '^{commit}'], env=clean_env(), capture_output=True).returncode:
        return
    place = tempfile.TemporaryDirectory(prefix='harness-retired-')
    unittest.addModuleCleanup(place.cleanup)
    old, made = Path(place.name).resolve() / 'old', Path(place.name).resolve() / 'project'
    old.mkdir()
    archive = subprocess.run(['git', '-C', str(ROOT), 'archive', BEFORE], env=clean_env(), capture_output=True, check=True).stdout
    subprocess.run(['tar', '-x', '-C', str(old)], input=archive, check=True)
    for name in update_text.SWITCHED:
        (old / name).write_text('"""It listened to the agents."""\n')
    (old / '.agents/lib/help.txt').write_text('  ./.agents/bootstrap.sh spec-dirs [--migrate]\n')
    subprocess.run([str(old / '.agents/bootstrap.sh'), 'export', str(made)], cwd=str(old), env=clean_env(), capture_output=True, check=True)


class RetiredTests(ExportedProject):
    def setUp(self):
        super().setUp()
        if made is None:
            self.assertNotEqual(os.environ.get('GITHUB_ACTIONS'), 'true', 'the commit of before is missing in CI; fetch-depth must be 0')
            self.skipTest('commit {} is not in this clone (shallow history): this update was NOT tried'.format(BEFORE[:7]))
        shutil.copytree(str(made), str(self.project), symlinks=True)
        self.assertEqual(inventory.load(self.project)['framework_version'], '0.9.0')
        self.assertLessEqual(RETIRED, set(inventory.load(self.project)['files']))

    def update(self):
        """The files that the update takes out, and what it said."""
        plan = json.loads(self.source('update-plan', self.project, '--json').stdout)
        said = json.loads(self.source('update-apply', self.project, '--plan', plan['plan_digest']).stdout)
        return {item['path'] for item in plan['actions'] if item['action'] == 'remove'}, said

    def test_what_nobody_changed_goes_and_a_spec_in_the_old_folder_is_still_read(self):
        path = self.project / 'feature_list.json'
        features = json.loads(path.read_text())
        features['features'] = [{'id': 'FEAT-001', 'name': 'greeting', 'title': 'Greeting', 'description': 'It greets.', 'type': 'feat',
                                 'status': 'spec_ready', 'sdd': True, 'priority': 'P1'}]
        path.write_text(json.dumps(features))
        spec = self.project / 'specs/greeting'
        spec.mkdir()
        for name, text in SPEC.items():
            (spec / name).write_text(text)
        removed, said = self.update()
        self.assertLessEqual(RETIRED, removed)
        self.assertEqual(said['conflicts'], [])
        self.assertNotIn('spec_', str(said.get('notes')), 'nothing in Rust takes their place')
        self.assertEqual([name for name in sorted(RETIRED) if (self.project / name).exists()], [])
        self.assertFalse(RETIRED & set(inventory.load(self.project)['files']))
        self.assertIn('1 modified, 0 missing', self.local('version').stdout)  # feature_list.json
        self.assertNotIn('spec-dirs', self.local('--help').stdout)

        self.assertEqual({name: (spec / name).read_text() for name in SPEC}, SPEC)
        self.assertIn('specs/greeting', self.local('spec-check', '--feature-id', 'FEAT-001').stdout)
        self.local('workflow-approve', '--feature-id', 'FEAT-001', '--reviewer', 'Eva', '--evidence-ref', 'chat')
        self.local('workflow-validate', '--feature-id', 'FEAT-001', '--target', 'in_progress')

    def test_what_the_person_changed_stays_and_is_named_until_it_is_theirs(self):
        result = self.project / '.agents/harness/context/agent-results/mine.md'
        result.write_text('mine\n')
        changed = {}
        for name in (QUEUE, SCRIPT, SCOPE):
            changed[name] = (self.project / name).read_text() + '\n'
            (self.project / name).write_text(changed[name])
        before = self.snapshot()
        listing, _digest = self.plan_digest('update-plan')
        removed, said = self.update()
        self.assertEqual(RETIRED - removed, set(changed))
        self.assertEqual(sorted(said['conflicts']), sorted(changed))
        for name, text in changed.items():
            self.assertIn('conflict {}  (no longer shipped, but changed locally)'.format(name), listing)
            self.assertEqual((self.project / name).read_text(), text)
        self.assertEqual(result.read_text(), 'mine\n')

        self.source('update-restore', self.project)
        self.assertEqual(self.snapshot(), before)
        self.update()
        self.source('update-keep', self.project, *changed)
        removed, said = self.update()
        self.assertEqual((removed, said['conflicts']), (set(), []))
        self.assertEqual({name: (self.project / name).read_text() for name in changed}, changed)


    def test_what_was_deleted_a_link_and_what_was_kept_before(self):
        (self.project / QUEUE).unlink()
        mine = self.base / 'mine.sh'
        mine.write_text('mine')
        (self.project / SCRIPT).unlink()
        (self.project / SCRIPT).symlink_to(mine)
        (self.project / SCOPE).write_text('kept = True')
        self.source('update-keep', self.project, SCOPE)
        removed, said = self.update()
        self.assertEqual(RETIRED - removed, {QUEUE, SCRIPT, SCOPE})
        self.assertEqual(said['conflicts'], [SCRIPT])
        self.assertEqual((os.readlink(str(self.project / SCRIPT)), mine.read_text(), (self.project / SCOPE).read_text()), (str(mine), 'mine', 'kept = True'))
        self.assertFalse((self.project / QUEUE).exists())
        self.assertNotIn(QUEUE, inventory.load(self.project)['files'])
        self.source('update-keep', self.project, SCRIPT)
        self.assertEqual(self.update()[1]['conflicts'], [], 'a link that was kept is of the project')
        self.assertEqual(os.readlink(str(self.project / SCRIPT)), str(mine))

    def test_the_commands_and_the_rights_of_before_work_after_the_return(self):
        script = self.project / SCRIPT
        script.chmod(0o700)
        (self.project / 'feature_list.json').write_text(json.dumps({'features': [{'id': 'FEAT-001', 'name': 'greeting', 'status': 'pending'}]}))
        spec = self.project / 'specs/greeting'
        spec.mkdir()
        (spec / 'tasks.md').write_text(SPEC['tasks.md'])
        removed, _said = self.update()
        self.assertIn(SCRIPT, removed, 'its text is the one of SMFF')
        self.source('update-restore', self.project)
        self.assertEqual(script.stat().st_mode & 0o777, 0o700)
        self.assertIn('Total features: 1', self.run_tool(script, 'status').stdout)
        self.assertIn('rename specs/greeting/ -> specs/FEAT-001-greeting/', self.local('spec-dirs').stdout)

    def test_what_of_the_project_uses_them_is_said_before_the_update(self):
        path = self.project / '.agents/agentic.json'
        manifest = json.loads(path.read_text())
        check = {'label': 'x', 'required': True, 'paths': ['**']}
        manifest['quality_checks'] = [dict(check, id='folders', command=['./.agents/bootstrap.sh', 'spec-dirs']),
                                      dict(check, id='others', command=['./.agents/bootstrap.sh', 'spec-digest', 'specs/x']),
                                      dict(check, id='a copy', command=['bash', SCRIPT + '.bak'])]
        manifest['hooks'] = [{'event': 'on_spec_created', 'script': SCRIPT, 'on_failure': 'warn'},
                             {'event': 'on_feature_done', 'script': 'hooks/on-feature-done_notify.sh', 'on_failure': 'warn'}]
        manifest['of_the_team'] = {'route': [SCRIPT, 'route'], 'folders': ['.agents/bootstrap.sh', 'spec-dirs']}
        path.write_text(json.dumps(manifest))
        said = [line for line in self.source('update-plan', self.project).stdout.splitlines() if 'no longer has' in line]
        self.assertEqual(said, ['note: the {} uses {}, which this version no longer has: it would fail. Change it in .agents/agentic.json'.format(*one) for one in (
            ("hook of 'on_spec_created'", SCRIPT), ("setting 'of_the_team'", SCRIPT), ("check 'folders'", 'bootstrap.sh spec-dirs'),
            ("setting 'of_the_team'", 'bootstrap.sh spec-dirs'))])
        (self.project / SCRIPT).write_text('mine')
        self.assertNotIn(SCRIPT + ', which', self.source('update-plan', self.project).stdout, 'it stays, so it goes on')

    def test_a_python_that_went_to_rust_still_stops_the_update_and_is_named_alone(self):
        for name in (EVENTS, SCOPE):
            with (self.project / name).open('a') as code:
                code.write('# mine\n')
        before, (_listing, digest) = self.snapshot(), self.plan_digest('update-plan')
        refused = self.source('update-apply', self.project, '--plan', digest, ok=False)
        self.assertEqual((refused.returncode, self.snapshot()), (1, before))
        self.assertIn('Not as SMFF left them: {} (no longer'.format(EVENTS), refused.stderr)
        self.assertNotIn(SCOPE, refused.stderr)
        self.source('update-keep', self.project, EVENTS)
        self.assertEqual(self.update()[1]['conflicts'], [SCOPE])

    def test_each_python_that_left_was_replaced_by_rust_or_was_retired(self):
        """A new one goes to one of the two lists: SWITCHED, and then the update waits for it, or RETIRED of this file."""
        self.source('export', self.base / 'now')
        left = {name for name in inventory.load(self.project)['files'].keys() - inventory.load(self.base / 'now')['files'].keys() if name.endswith('.py')}
        self.assertEqual(left, {*update_text.SWITCHED} | {name for name in RETIRED if name.endswith('.py')})


class NamedTests(ExportedProject):
    def test_a_new_project_has_nothing_of_them_but_where_the_command_was(self):
        self.source('export', self.project)
        self.assertEqual([name for name in sorted(RETIRED) if (self.project / name).exists()], [])
        found = {(path.relative_to(self.project).as_posix(), name) for path in self.project.rglob('*') if path.is_file()
                 for name in NAMES if name.encode() in path.read_bytes()}
        self.assertEqual(found, {('docs/maintenance.md', 'spec-dirs')})


if __name__ == '__main__':
    unittest.main()
