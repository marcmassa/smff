"""Install by selection: `export --modules`, and what check.sh says of a module in part (.agents/lib/export.py)."""
import hashlib
import json
import shutil
import subprocess
import sys
from unittest import main, mock

from m1_support import ROOT
from test_modules import LIB, NAMES, ExportTest, owners
from test_modules_missing import ON

import export  # noqa: E402
import inventory  # noqa: E402
import optional  # noqa: E402
import update  # noqa: E402

MANIFEST = '.agents/agentic.json'
BOOTSTRAP = ROOT / '.agents/bootstrap.sh'
VALID = 'valid modules: ' + ', '.join(NAMES)
IN_PART = '  [WARN] modules: {!r} has only some of its files, so it is not installed; missing files: {}'
OWN = 'docs/team-policy/our-decision.md'


class InstallTest(ExportTest):
    def run_export(self, dest, *options):
        return subprocess.run([str(BOOTSTRAP), 'export', str(dest)] + list(options), cwd=str(self.root), env=self.env,
                              text=True, capture_output=True)

    def tree(self, root):
        """{path: (bytes, mode)} of every file but what the tools leave at run time; a symlink gives its target."""
        files = {path.relative_to(root).as_posix(): str(path.readlink()) if path.is_symlink()
                 else (path.read_bytes(), path.stat().st_mode)
                 for path in sorted(root.rglob('*')) if path.is_file() or path.is_symlink()}
        return {name: entry for name, entry in files.items() if '__pycache__' not in name
                and (name == inventory.INVENTORY or not name.startswith('.harness/'))}

    def differ(self, before, after):
        """The files that are not in both with the same bytes and mode."""
        return {name for name in set(before) | set(after) if before.get(name) != after.get(name)}

    def of_modules(self, *names):
        return {name for name in inventory.payload(self.release) if set(owners(name)) & set(names)}

    def manifest(self, project, **changes):
        manifest = json.loads((self.release / MANIFEST).read_text(encoding='utf-8'))
        self.save_manifest(project, dict(manifest, **changes))

    def check(self, project):
        """The exit code of the whole check.sh and its lines that are a warning or worse, one of them aside: a fresh
        export has no adapter yet."""
        result = self.command('./check.sh', '--no-color', cwd=project, ok=False,
                              env=dict(self.env, PYTHONDONTWRITEBYTECODE='1'))
        return result.returncode, [line for line in result.stdout.splitlines()
                                   if '[PASS]' not in line and line.startswith('  [') and '[INFO]' not in line
                                   and '[SKIP]' not in line and 'No CLI adapter generated' not in line]


class ExportSelectionTests(InstallTest):
    def test_an_export_holds_the_core_and_the_modules_named_only(self):
        whole = self.tree(self.release)
        for names in [[]] + [optional.catalogue()[name].get('needs', []) + [name] for name in NAMES] + [['insight', 'factory'], NAMES]:
            dest = self.root.resolve() / ('with-' + '-'.join(names))
            result = self.run_export(dest, '--modules', ','.join(names) or 'none')
            self.assertEqual((result.returncode, result.stderr), (0, ''))
            self.assertIn('\nModules: {}\n'.format(', '.join(names) or 'none, the core alone'), result.stdout)
            files, out = self.tree(dest), self.of_modules(*set(NAMES) - set(names))
            self.assertEqual(len(out) == 0, names == NAMES)
            self.assertEqual(set(files), set(whole) - out, names)
            self.assertEqual(self.differ(whole, files), out | {MANIFEST, inventory.INVENTORY})
            self.assertEqual([path for path in dest.rglob('*') if path.is_dir() and not any(path.iterdir())], [])

            manifest, original = [json.loads((root / MANIFEST).read_text(encoding='utf-8'))
                                  for root in (dest, self.release)]
            self.assertEqual(manifest.pop('modules'), names)
            fix = [command for command in original['commands'] if command['name'] == 'fix']
            if 'factory' not in names:
                original['commands'].remove(fix[0])
            self.assertEqual(manifest, original)
            self.assertEqual(result.stdout.endswith(': /fix\n'), 'factory' not in names)

            installed = inventory.load(dest)['files']
            self.assertEqual({name: entry['sha256'] for name, entry in installed.items()},
                             {name: hashlib.sha256(content).hexdigest() for name, (content, _mode) in files.items()
                              if name != inventory.INVENTORY})
            actions = {item['action'] for item in update.plan_update(dest, self.release)['actions']}
            self.assertEqual(actions, {'current', 'keep'}, 'a new install is up to date')
            self.assertEqual(self.check(dest), (0, []), names)

    def test_without_the_option_every_module_comes_and_no_selection_is_recorded(self):
        dest = self.root.resolve() / 'plain'
        result = self.run_export(dest)
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (0, 'Exported portable template to {}\n'.format(dest), ''))
        self.assertEqual((dest / MANIFEST).read_bytes(), (ROOT / MANIFEST).read_bytes())
        self.assertIsNone(optional.selection(dest))
        for module in NAMES:
            self.assertTrue(self.of_modules(module) <= set(self.tree(dest)), module)

    def test_a_refused_selection_writes_nothing(self):
        used = self.root / 'used'
        used.mkdir()
        (used / 'mine.txt').write_text('mine\n')
        for value, problem in (('nope', "names no module with 'nope'"), ('factory,nope', "names no module with 'nope'"),
                               ('factory,insight,factory', 'repeats a module'), ('', "names no module with ''"),
                               ('factory,', "names no module with ''"), ('none,factory', "names no module with 'none'"),
                               ('none,none', "names no module with 'none', 'none'"),
                               ('Factory', "names no module with 'Factory'"),
                               ('factory,measures', "has 'measures' without 'panel', which it needs")):
            for dest in (self.root / 'new', used):
                result = self.run_export(dest, '--modules', value)
                self.assertEqual((result.returncode, result.stdout, result.stderr),
                                 (1, '', '[FAIL] modules: --modules {}; {}\n'.format(problem, VALID)))
        for options in (('--modules',), ('--module', 'none'), ('--modules=none',), ('none',),
                        ('--modules', 'none', '--modules', 'factory')):
            result = self.run_export(self.root / 'new', *options)
            self.assertEqual((result.returncode, result.stdout, result.stderr[:6]), (1, '', 'Usage:'), options)
        self.assertFalse((self.root / 'new').exists())
        self.assertEqual({path.name: path.read_text() for path in used.iterdir()}, {'mine.txt': 'mine\n'})

    def export_from(self, source, *options):
        """What the export of another checkout gives, and its destination, which is new each time."""
        self.exports = getattr(self, 'exports', 0) + 1
        dest = self.root.resolve() / 'export-{}'.format(self.exports)
        return self.command(source / '.agents/bootstrap.sh', 'export', dest, *options, ok=False), dest

    def test_the_list_of_the_source_must_be_valid_and_is_not_copied(self):
        source = self.copy('source')
        for value, problem in ((['factory', 'nope'], "names no module with 'nope'"), ('factory', 'is not a list'),
                               (['factory', 'factory'], 'repeats a module'), (None, 'is not a list'), ([['panel']], "names no module with ['panel']"),
                               (['measures'], "has 'measures' without 'panel', which it needs")):
            self.manifest(source, modules=value)
            for options in ((), ('--modules', 'insight')):
                result, dest = self.export_from(source, *options)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (
                    1, '', '[FAIL] modules: "modules" in {} {}; {}\n'.format(MANIFEST, problem, VALID)))
                self.assertFalse(dest.exists())
        for value in (['factory'], [], NAMES):
            self.manifest(source, modules=value)
            result, dest = self.export_from(source)
            self.assertEqual((result.returncode, result.stdout, result.stderr),
                             (0, 'Exported portable template to {}\n'.format(dest), ''))
            self.assertLessEqual(self.differ(self.tree(self.release), self.tree(dest)), {MANIFEST, inventory.INVENTORY})
            self.assertEqual(*[json.loads((root / MANIFEST).read_text(encoding='utf-8')) for root in (dest, self.release)])
            result, dest = self.export_from(source, '--modules', 'insight')
            self.assertEqual((result.returncode, optional.selection(dest)), (0, ['insight']))

    def test_a_module_that_the_source_lacks_cannot_be_exported(self):
        source = self.copy('source', ('factory',))
        (source / LIB / 'digest.py').unlink()
        lacks = "this checkout does not have the module '{}'"
        for options, message in (
                (('--modules', 'team,factory'), '--modules: ' + lacks.format('factory')),
                (('--modules', 'insight'), '--modules: ' + lacks.format('insight') + '; missing files: .agents/lib/digest.py'),
                ((), 'an export without --modules carries every module, and ' + lacks.format('factory'))):
            result, dest = self.export_from(source, *options)
            self.assertEqual((result.returncode, result.stdout, result.stderr), (1, '', '[FAIL] modules: ' + message + '\n'))
            self.assertFalse(dest.exists())
        self.assertEqual(self.export_from(source, '--modules', 'team,fleet')[0].returncode, 0)

    def test_the_scenarios_of_a_source_without_team_stay_there(self):
        for name, without in (('absent', ('team',)), ('in-part', ())):
            source = self.copy(name, without)
            (source / 'docs/team-policy').mkdir(exist_ok=True)
            shutil.copy2(str(self.release / 'docs/team-policy/scenarios.json'), str(source / 'docs/team-policy'))
            if not without:
                (source / LIB / 'evidence.py').unlink()
            result, dest = self.export_from(source, '--modules', 'factory')
            self.assertEqual((result.returncode, result.stderr), (0, ''))
            self.assertFalse((dest / 'docs/team-policy').exists())
            self.assertEqual({module for path in self.tree(dest) for module in owners(path)}, {'factory'})
            self.assertEqual(self.check(dest), (0, []))


class SelectTests(InstallTest):
    def fresh(self, name='fresh', mark=True):
        """A copy as `export` leaves it before its last step."""
        copy = self.copy(name)
        shutil.rmtree(str(copy / '.harness'))
        if mark:
            (copy / export.MARK).touch()
        return copy

    def test_only_the_files_of_the_catalogue_go(self):
        fresh = self.fresh()
        near = ('.agents/lib/verify.py.orig', '.agents/lib/verify_ours.py', 'docs/team-policy-ours.md', 'verify.py',
                'docs/lib/verify.py', '.agents/prompts/ours.md')
        for name in near:
            (fresh / name).parent.mkdir(exist_ok=True)
            (fresh / name).write_text('ours\n')
        before = self.tree(fresh)
        export.select(fresh, ['insight'])
        self.assertEqual(self.differ(before, self.tree(fresh)),
                         self.of_modules(*set(NAMES) - {'insight'}) | {MANIFEST, export.MARK})
        self.assertFalse((fresh / 'docs/team-policy').exists())

    def test_nothing_goes_through_a_symlink(self):
        fresh, outside = self.fresh(), self.root.resolve() / 'outside'
        (fresh / 'docs/team-policy').rename(outside)
        (fresh / 'docs/team-policy').symlink_to(outside, target_is_directory=True)
        (fresh / LIB / 'verify.py').rename(outside / 'verify.py')
        (fresh / LIB / 'verify.py').symlink_to(outside / 'verify.py')
        before = self.tree(outside)
        export.select(fresh, [])
        self.assertEqual(self.differ(before, self.tree(outside)), set())
        self.assertEqual([name for name in self.tree(fresh) if owners(name)], [LIB + 'verify.py'])
        self.assertTrue((fresh / 'docs/team-policy').is_symlink())

    def test_only_a_copy_that_was_just_made_is_changed(self):
        project, cloned, source, other = self.copy('project'), self.fresh('cloned'), self.fresh('source'), \
            self.root.resolve() / 'other'
        (project / export.MARK).touch()
        (cloned / '.git').mkdir()
        (other / LIB).mkdir(parents=True)
        (other / LIB / 'verify.py').write_text('not the framework\n')
        (other / export.MARK).touch()
        old, linked = self.fresh('old', mark=False), self.fresh('linked', mark=False)  # from before the inventories
        (linked / export.MARK).symlink_to(other / export.MARK)
        with mock.patch.object(optional, 'ROOT', source):
            for place in (project, cloned, source, other, old, linked):
                before = self.tree(place)
                self.assertRaisesRegex(ValueError, 'is not a copy that export has just made', export.select, place, [])
                self.assertEqual(self.differ(before, self.tree(place)), set())

    def test_the_last_step_run_by_hand_deletes_nothing(self):
        project = self.fresh(mark=False)
        (project / LIB / 'verify.py').write_text('ours\n')
        before = self.tree(project)
        for names in (('none',), ()):
            result = self.command(sys.executable, ROOT / LIB / 'optional.py', '--select', project, *names, ok=False)
            self.assertEqual((result.returncode, result.stdout, result.stderr), (
                1, '', '[FAIL] modules: {} is not a copy that export has just made\n'.format(project)))
        self.assertEqual(self.differ(before, self.tree(project)), set())

    def test_the_mark_of_an_export_never_stays(self):
        source = self.copy('source')
        for options in ((), ('--modules', 'none')):
            dest = self.root.resolve() / 'done{}'.format(len(options))
            self.command(source / '.agents/bootstrap.sh', 'export', dest, *options)
            self.assertFalse((dest / export.MARK).exists())
        script = source / LIB / 'export.py'
        text = script.read_text(encoding='utf-8')
        unlink = '    safe_fs.unlink(dest, MARK)\n'
        self.assertEqual(text.count(unlink), 1)
        script.write_text(text.replace(unlink, "    raise ValueError('stopped')\n"), encoding='utf-8')
        dest = self.root.resolve() / 'stopped'
        result = self.command(source / '.agents/bootstrap.sh', 'export', dest, '--modules', 'none', ok=False)
        self.assertEqual((result.returncode, result.stderr), (1, '[FAIL] modules: stopped\n'))
        self.assertFalse(dest.exists(), 'only the last step writes there')
        self.assertEqual([path.name for path in dest.parent.iterdir() if path.name.startswith('.')], [])

    def test_the_manifest_loses_only_what_needs_a_missing_module(self):
        settings = {key: value for manifest in ON.values() for key, value in manifest.items()}
        for names, lost in (([], ['team_policy', 'team_policy_scenarios', 'verification.require_full_before_done',
                                  'check_plan.enabled', 'telemetry', 'context_digest.enabled', 'activity.enabled',
                                  'checks.test_reports', '/fix']),
                            (['factory', 'pace', 'insight'], ['team_policy', 'team_policy_scenarios']),
                            (['team'], ['verification.require_full_before_done', 'check_plan.enabled', 'telemetry',
                                        'context_digest.enabled', 'activity.enabled', 'checks.test_reports', '/fix']),
                            (NAMES, [])):
            fresh = self.fresh('-'.join(['lost'] + names))
            self.manifest(fresh, **settings)
            before = json.loads((fresh / MANIFEST).read_text(encoding='utf-8'))
            self.assertEqual(export.select(fresh, names), lost)
            after = json.loads((fresh / MANIFEST).read_text(encoding='utf-8'))
            keys = {name.split('.')[0] for name in lost if name[0] != '/'}
            self.assertEqual(set(before) - set(after), keys)
            changed = {'commands'} if '/fix' in lost else set()
            self.assertEqual({key for key in before if key in after and after[key] != before[key]}, changed)
            with mock.patch.object(optional, 'ROOT', fresh):
                optional.require_configured(fresh)

    def test_a_module_in_part_is_a_warning_and_a_failure_only_when_a_setting_needs_it(self):
        project, hollow = self.copy('project', ('team',)), self.copy('hollow')
        self.assertEqual(self.check(project), (0, []), 'whole or absent')
        (project / 'docs/team-policy').mkdir()
        self.assertEqual(self.check(project), (0, []), 'the folder an update leaves empty')
        (project / OWN).write_text('ours\n')
        self.assertEqual(self.check(project), (0, []), 'a file of the project in the folder of the module')
        for name in ('verify.py', 'digest_md.py', 'telemetry.py'):
            (project / LIB / name).unlink()
        for path in (hollow / 'docs/team-policy').iterdir():
            path.unlink()
        self.assertEqual(self.check(hollow), (0, [IN_PART.format('team', 'docs/team-policy/')]))
        warnings = [IN_PART.format('factory', LIB + 'verify.py'),
                    IN_PART.format('insight', LIB + 'telemetry.py, ' + LIB + 'digest_md.py')]
        self.assertEqual(self.check(project), (0, warnings))
        self.manifest(project, **ON['telemetry'])
        code, lines = self.check(project)
        self.assertEqual((code, lines[1:]), (1, warnings))
        self.assertIn('[FAIL] modules: telemetry needs the module', lines[0])


if __name__ == '__main__':
    main()
