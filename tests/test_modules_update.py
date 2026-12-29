"""Update by selection: the plan of a project that lists its modules (.agents/lib/update.py, update_modules.py)."""
import contextlib
import hashlib
import io
import json
import re
import shutil
from unittest import main, mock

from m1_support import ROOT
from test_modules import LEFT_OUT, LIB, NAMES, NOT_INSTALLED, owners
from test_modules_install import BOOTSTRAP, MANIFEST, OWN, VALID, InstallTest
from test_modules_missing import ON

import install_record  # noqa: E402
import inventory  # noqa: E402
import optional  # noqa: E402
import update  # noqa: E402

NOTE = 'note: {} is on in .agents/agentic.json and needs the module {!r}, which this plan removes: check.sh would fail'
# What the code before FEAT-011 gives for the two trees of the test that uses it.
BEFORE = '4777039282db9e4657588e94c7629ac9022c23550973d22ae2c640d3e4ad1711'


class UpdateTest(InstallTest):
    def plan(self, project, release=None):
        return update.plan_update(project, release or self.release)

    def actions(self, project, release=None):
        """What the plan does beyond keeping what is there."""
        return {item['path']: (item['action'], item['reason']) for item in self.plan(project, release)['actions']
                if item['action'] not in ('current', 'keep')}

    def apply(self, project):
        return update.apply_update(project, self.release, self.plan(project)['plan_digest'])

    def another_release(self, change):
        """The same files with a changed catalogue; without one when `change` leaves None."""
        release = self.copy('release')
        path = release / optional.CATALOGUE
        catalogue = json.loads(path.read_text(encoding='utf-8'))
        path.unlink() if change(catalogue['modules']) is None else path.write_text(json.dumps(catalogue))
        shutil.rmtree(str(release / '.harness'))
        install_record.create(release)
        return release


class PlanTests(UpdateTest):
    def test_a_project_without_a_list_gets_the_plan_of_before(self):
        catalogue = {'format_version': 1, 'on_by_default': [], 'modules': {
            'factory': {'paths': [LIB + 'verify.py', LIB + 'new.py'], 'settings': []},
            'team': {'paths': ['docs/team-policy/'], 'settings': []}}}
        trees = {'before': {'check.sh': 'v1', LIB + 'verify.py': 'v1', LIB + 'old.py': 'v1', MANIFEST: '{}',
                            'docs/team-policy/example.json': '{}', 'docs/guide.md': 'v1'},
                 'after': {'check.sh': 'v2', LIB + 'verify.py': 'v2', LIB + 'new.py': 'v2', MANIFEST: '{"version": 1}',
                           'docs/team-policy/example.json': '[]', 'docs/guide.md': 'v1',
                           optional.CATALOGUE: json.dumps(catalogue)}}
        for (name, files), version in zip(trees.items(), (inventory.LEGACY, '0.9.0')):
            for path, content in files.items():
                (self.root / name / path).parent.mkdir(parents=True, exist_ok=True)
                (self.root / name / path).write_text(content)
            install_record.create(self.root / name)
            document = json.loads((self.root / name / inventory.INVENTORY).read_text())
            (self.root / name / inventory.INVENTORY).write_text(json.dumps(dict(document, framework_version=version)))
        project, release = self.root / 'before', self.root / 'after'
        (project / 'docs/team-policy/example.json').write_text('changed')
        plan = self.plan(project, release)
        self.assertEqual({item['path']: item['action'] for item in plan['actions']}, {
            'check.sh': 'replace', LIB + 'verify.py': 'replace', LIB + 'old.py': 'remove', LIB + 'new.py': 'add',
            'docs/team-policy/example.json': 'conflict', 'docs/guide.md': 'current', MANIFEST: 'keep',
            optional.CATALOGUE: 'add'})
        self.assertEqual(plan['plan_digest'], BEFORE)

    def test_the_files_of_a_module_left_out_are_removed_or_conflicts(self):
        project = self.copy('project')
        self.manifest(project, modules=['fleet'])
        (project / OWN).write_text('ours\n')
        (project / LIB / 'verify.py').write_text('changed here\n')
        (project / LIB / 'telemetry.py').unlink()
        (project / LIB / 'digest.py').rename(project / 'digest.py')
        (project / LIB / 'digest.py').symlink_to(project / 'digest.py')
        (project / 'docs/team-policy/scenarios.json').write_text('{"reviewed": true}\n')
        update.keep(project, ['docs/team-policy/scenarios.json'])
        document = json.loads((project / inventory.INVENTORY).read_text())
        document['files']['docs/trusted-review.md']['sha256'] = None  # adopted, and nobody knows from which release
        (project / inventory.INVENTORY).write_text(json.dumps(document))
        expected = {name: ('remove', 'module {} not selected'.format(owners(name)[0]))
                    for name in self.of_modules(*set(NAMES) - {'fleet'})}
        expected.update({LIB + 'verify.py': ('conflict', 'module factory not selected'),
                         'docs/trusted-review.md': ('conflict', 'module team not selected'),
                         LIB + 'telemetry.py': ('forget', 'already absent'),
                         LIB + 'digest.py': ('conflict', 'symlink in path')})
        del expected['docs/team-policy/scenarios.json']
        before = self.tree(project)
        self.assertEqual(self.actions(project), expected)
        planned = {item['path']: item['action'] for item in self.plan(project)['actions']}
        self.assertEqual(planned['docs/team-policy/scenarios.json'], 'keep')
        self.assertNotIn(OWN, planned)
        self.assertEqual(self.differ(before, self.tree(project)), set())

        self.apply(project)
        after = self.tree(project)
        gone = {name for name, (action, _reason) in expected.items() if action == 'remove'}
        self.assertEqual(self.differ(before, after), gone | {inventory.INVENTORY})
        self.assertFalse(gone & set(after))
        self.assertEqual({action for action, _reason in self.actions(project).values()}, {'conflict'})

    def test_the_catalogue_of_the_release_decides(self):
        def moved(modules):
            modules['team']['paths'].remove('docs/trusted-review.md')
            modules['extra'] = {'purpose': 'x', 'paths': ['docs/framework-map.md'], 'settings': [], 'commands': []}
            return modules
        project, release = self.copy('project', NAMES[1:]), self.another_release(moved)
        own = json.loads((project / optional.CATALOGUE).read_text(encoding='utf-8'))
        own['modules']['factory']['paths'] = ['check.sh']
        (project / optional.CATALOGUE).write_text(json.dumps(own))
        self.manifest(project, modules=['team'])
        actions = self.actions(project, release)
        self.assertEqual(actions.pop('docs/framework-map.md'), ('remove', 'not needed here: the module extra has it now'))
        self.assertEqual(actions.pop(optional.CATALOGUE), ('conflict', 'changed locally'))
        self.assertEqual({action for action, _reason in actions.values()}, {'forget'})
        self.manifest(project, modules=['team', 'extra'])
        self.assertNotIn('docs/framework-map.md', self.actions(project, release))
        self.manifest(project, modules=[])
        self.assertNotIn('docs/trusted-review.md', self.actions(project, release), 'core in that release')

    def test_a_selection_the_release_cannot_read_stops_the_plan(self):
        project, old = self.copy('project'), self.another_release(lambda modules: None)
        digest = self.plan(project)['plan_digest']
        for value, problem in ((['factory', 'nope'], "names no module with 'nope'; " + VALID), (None, 'is not a list'),
                               ('factory', 'is not a list'), (['team', 'team'], 'repeats a module'),
                               ([['team']], "names no module with ['team']; " + VALID)):
            self.manifest(project, modules=value)
            before = self.tree(project)
            for args in (('plan', project), ('apply', project, '--plan', digest), ('accept', project, 'check.sh')):
                self.assertEqual(self.updated(*args, code=1), '')
                self.assertIn('[FAIL] update: "modules" in .agents/agentic.json ' + problem, self.errors)
            self.assertEqual(self.differ(before, self.tree(project)), set())
        self.manifest(project, modules=['factory'])
        self.assertEqual(self.updated('plan', project, release=old, code=1), '')
        self.assertIn('has no .agents/schemas/modules.json: it is from before the framework had modules', self.errors)
        part = self.copy('part', ('factory',))
        self.assertEqual(self.updated('plan', project, release=part, code=1), '')
        self.assertIn("the release does not have the module 'factory', which the project selects", self.errors)
        self.manifest(project)
        self.assertEqual(self.actions(project, old), {optional.CATALOGUE: ('remove', 'no longer shipped')})

    def updated(self, *args, release=None, code=0):
        """The output of update.py; its errors are in `self.errors`."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            found = update.main(['--release', str(release or self.release)] + [str(arg) for arg in args])
        self.errors = err.getvalue()
        self.assertEqual(found, code, self.errors)
        return out.getvalue()

    def test_the_plan_says_which_setting_still_needs_a_module_it_removes(self):
        project = self.copy('project')
        for module, setting, manifest in (
                ('team', 'team_policy, team_policy_scenarios', dict(ON['team_policy'], **ON['team_policy_scenarios'])),
                ('factory', 'verification.require_full_before_done', ON['verification.require_full_before_done']),
                ('insight', 'context_digest.enabled', ON['context_digest.enabled'])):
            self.manifest(project, modules=[name for name in NAMES if name != module], **manifest)
            plan, lines = self.plan(project), self.updated('plan', project).splitlines()
            goes, needed = notes = [line for line in lines if line.startswith('note')]
            self.assertRegex(goes, "^note: the module '{}' leaves: .* --modules={}$".format(module, ','.join(NAMES)))
            self.assertEqual(needed, NOTE.format(setting, module))
            body = {key: plan[key] for key in ('from', 'to', 'actions')}
            digest = hashlib.sha256(json.dumps(body, sort_keys=True).encode('utf-8')).hexdigest()
            self.assertEqual((set(plan) - set(body), lines[-1]), ({'plan_digest'}, 'plan digest: ' + digest))
            self.assertEqual(json.loads(self.updated('plan', project, '--json')),
                             dict(plan, notes=notes))
        for modules, manifest in ((['insight'], ON['telemetry']), (['insight'], {}), (NAMES, ON['team_policy'])):
            self.manifest(project, modules=modules, **manifest)
            plan = json.loads(self.updated('plan', project, '--json'))
            notes = plan.pop('notes', [])
            self.assertEqual([re.match("note: the module '(.+)' leaves: ", note).group(1) for note in notes],
                             [name for name in NAMES if name not in modules and name != 'program'], 'that one has no files')
            self.assertEqual(plan, self.plan(project))


class ApplyTests(UpdateTest):
    def test_apply_and_restore_bring_back_every_byte(self):
        project = self.copy('project')
        (project / OWN).write_text('ours\n')
        with (project / LIB / 'verify.py').open('a') as stream:
            stream.write('# changed here\n')
        self.manifest(project, modules=['insight'])
        before = self.tree(project)
        planned = self.command(BOOTSTRAP, 'update-plan', project).stdout
        self.assertIn('  remove   .agents/lib/integrate.py  (module factory not selected)\n', planned)
        self.assertIn('  conflict .agents/lib/verify.py  (module factory not selected)\n', planned)
        self.command(BOOTSTRAP, 'update-apply', project, '--plan', planned.split()[-1])
        after = self.tree(project)
        self.assertEqual(self.differ(before, after), self.of_modules(*set(NAMES) - {'insight'}) - {LIB + 'verify.py'}
                         | {inventory.INVENTORY})
        code, lines = self.check(project)
        self.assertEqual((code, len(lines), "'factory' has only some of its files" in lines[0]), (0, 1, True), lines)
        self.command(BOOTSTRAP, 'update-restore', project)
        self.assertEqual(self.differ(before, self.tree(project)), set())

    def test_a_selection_and_back_ends_with_the_same_files(self):
        project = self.copy('project')
        (project / OWN).write_text('ours\n')
        before = self.tree(project)
        for names in ([], ['factory', 'insight']):
            out = self.of_modules(*set(NAMES) - set(names))
            self.manifest(project, modules=names)
            self.apply(project)
            self.assertEqual(set(before) - set(self.tree(project)), out)
            self.assertEqual(self.actions(project), {}, 'nothing is left to do')
            self.assertEqual(self.check(project), (0, []))
            shutil.copy2(str(self.release / MANIFEST), str(project / MANIFEST))
            self.assertEqual(self.actions(project), {name: ('add', 'new file') for name in out})
            self.apply(project)
            self.assertEqual(self.differ(before, self.tree(project)), set())

    def test_what_is_said_of_a_missing_module_brings_it_back(self):
        files, part = sorted(self.of_modules('factory')), [LIB + 'integrate.py']

        def says(project, message, lacking=()):
            result = self.command(project / '.agents/bootstrap.sh', 'verify', ok=False)
            self.assertEqual((result.returncode, result.stderr), (2, '[FAIL] modules: {}{}\n'.format(
                message.format('verify', 'factory'), '; missing files: ' + ', '.join(lacking) if lacking else '')))

        def installed(project):
            with mock.patch.object(optional, 'ROOT', project):
                return optional.installed('factory')
        for names in ({}, {'modules': ['factory', 'team']}):
            for deleted in (part, files):
                project = self.copy('-'.join(['deleted', str(len(deleted))] + list(names)))
                self.manifest(project, **names)
                for name in deleted:
                    (project / name).unlink()
                says(project, NOT_INSTALLED, deleted if deleted == part else ())
                planned = {path: action for path, action in self.actions(project).items() if path in files}
                self.assertEqual(planned, {name: ('conflict', 'deleted locally') for name in deleted})
                update.accept(project, self.release, deleted)
                self.assertTrue(installed(project))
        late = self.root.resolve() / 'late'
        self.assertEqual(self.run_export(late, '--modules', 'insight').returncode, 0)
        kept = self.copy('kept')
        (kept / part[0]).write_text('# changed here\n')
        self.manifest(kept, modules=['insight'])
        self.apply(kept)
        for project, lacking in ((late, ()), (kept, [name for name in optional.catalogue()['factory']['paths']
                                                     if name not in part])):
            says(project, LEFT_OUT, lacking)
            self.assertRaisesRegex(ValueError, 'is not a conflict', update.accept, project, self.release, files[:1])
            self.manifest(project, modules=['insight', 'factory'])
            says(project, NOT_INSTALLED, lacking)
            planned = {path: action for path, action in self.actions(project).items() if path in files and path not in part}
            self.assertEqual({action[0] for action in planned.values()}, {'add'})  # so update-apply is the advice that works
            self.apply(project)
            self.assertTrue(installed(project))

    def test_a_module_added_to_an_export_brings_its_files_only(self):
        project = self.root.resolve() / 'project'
        self.assertEqual(self.run_export(project, '--modules', 'insight').returncode, 0)
        whole = self.tree(self.release)
        for names in (['insight', 'factory'], NAMES):
            self.manifest(project, modules=names)
            before = self.tree(project)
            added = self.of_modules(*names) - set(before)
            self.assertEqual(self.actions(project), {name: ('add', 'new file') for name in added})
            self.apply(project)
            after = self.tree(project)
            self.assertEqual(self.differ(before, after), added | {inventory.INVENTORY})
        self.assertEqual(self.differ(whole, after), {MANIFEST, inventory.INVENTORY})


if __name__ == '__main__':
    main()
