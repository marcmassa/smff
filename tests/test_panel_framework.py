"""Whether the framework of each project is the one that the main line of the checkout exports (.agents/lib/panel_framework.py):
behind, changed by the project, both, not known or without a record; one export for each commit, whatever the projects."""
import json
import os
import shutil
import subprocess
import threading
import time
from unittest import main, mock

from panel_support import PanelTest, just_read, picture
from m1_support import ROOT

import inventory  # noqa: E402
import optional  # noqa: E402
import panel_framework  # noqa: E402
import update  # noqa: E402

DOCUMENT, RULES, OURS = 'docs/sdd.md', 'docs/quality-checks.md', 'README.md'


class FrameworkTest(PanelTest):
    """One checkout for the class, from the files of this one, and the release of its main line."""

    @classmethod
    def setUpClass(cls):
        cls.case = PanelTest('run')
        cls.case.setUp()
        cls.checkout = cls.case.root / 'checkout'
        listed = subprocess.run(['git', 'ls-files', '-z', '-co', '--exclude-standard'], cwd=str(ROOT), stdout=subprocess.PIPE).stdout
        for name in filter(None, listed.decode().split('\0')):
            if (ROOT / name).is_file() and '__pycache__' not in name:
                (cls.checkout / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(str(ROOT / name), str(cls.checkout / name))
        cls.case.project = cls.checkout
        cls.first = cls.case.start()
        cls.origin = panel_framework.origin(cls.checkout)
        cls.release = cls.origin.release()[1]
        just_read(cls.case.root)

    @classmethod
    def tearDownClass(cls):
        cls.case.doCleanups()

    def install(self, name='installed'):
        """A project as an export of the release of the checkout leaves it: just updated."""
        project = self.root / name
        shutil.copytree(str(self.release), str(project), symlinks=True)
        return project

    def edit(self, folder, name, text='\nours\n'):
        with open(str(folder / name), 'a', encoding='utf-8') as file:
            file.write(text)

    def state(self, project):
        found = self.origin.state(project)
        json.dumps(found, allow_nan=False)
        return {key: found[key] for key in ('state', 'behind', 'changed', 'unknown')}


class StateTests(FrameworkTest):
    def test_r7_a_project_just_updated_is_up_to_date_also_with_a_file_that_the_export_rewrites(self):
        project = self.install()
        rewritten = 'docs/team-policy/scenarios.json'
        self.assertNotEqual((project / rewritten).read_bytes(), (self.checkout / rewritten).read_bytes())
        self.assertEqual(inventory.load(project)['files'][rewritten]['ownership'], 'framework')
        self.assertEqual(self.state(project), {'state': 'current', 'behind': 0, 'changed': 0, 'unknown': 0})
        self.assertEqual(self.origin.state(project)['version'], inventory.declared()['framework_version'])

    def test_r7_changed_by_the_project_not_known_and_without_a_record(self):
        project = self.install()
        self.edit(project, DOCUMENT)
        (project / RULES).unlink()
        self.edit(project, OURS)
        self.assertEqual(self.state(project), {'state': 'current', 'behind': 0, 'changed': 2, 'unknown': 0},
                         'a starter file that the project changed is its own')
        record = json.loads((project / inventory.INVENTORY).read_text())
        record['files'][DOCUMENT]['sha256'] = None
        (project / inventory.INVENTORY).write_text(json.dumps(record))
        self.assertEqual(self.state(project), {'state': 'not known', 'behind': 0, 'changed': 1, 'unknown': 1})
        (project / inventory.INVENTORY).unlink()
        self.assertEqual(self.state(project), {'state': 'no record', 'behind': None, 'changed': None, 'unknown': None})

    def test_r7_the_checkout_and_its_worktrees_are_the_origin_and_a_project_is_not_a_checkout(self):
        self.case.git('worktree', 'add', '-q', '-b', 'other', self.root / 'other')
        for folder in (self.checkout, self.root / 'other'):
            self.assertEqual(self.state(folder)['state'], 'origin')
        project = self.install()
        self.assertIsNone(panel_framework.origin(project), 'it has a record of its installation')
        (project / inventory.INVENTORY).unlink()
        self.assertIsNone(panel_framework.origin(project), 'it has no main line')
        self.assertIsNone(panel_framework.origin(self.root / 'nowhere'))

    def test_r4_a_project_that_is_not_trusted_is_not_known_and_nothing_changes(self):
        project = self.install()
        (project / '.harness/backups/0.1-x').mkdir(parents=True)
        (project / '.harness/backups/0.1-x/journal.json').write_text('{"state": ')
        before = picture(project)
        self.assertEqual(self.state(project)['state'], 'not known', 'a journal that is not JSON may be of an update cut halfway')
        self.assertIn('journal of .harness/backups/0.1-x cannot be used', self.origin.state(project)['why'])
        self.assertEqual(picture(project), before)
        for name, make in (('.agents/agentic.json', os.mkfifo), (inventory.INVENTORY, os.mkfifo),
                           ('.harness/backups/x/journal.json', os.mkfifo),
                           (inventory.INVENTORY, lambda path: open(path, 'w').write(' ' * 8000001)),
                           (DOCUMENT, lambda path: open(path, 'w').write(' ' * 20000001))):
            copy = self.install('copy-' + name.replace('/', '-') + str(len(os.listdir(str(self.root)))))
            (copy / name).parent.mkdir(parents=True, exist_ok=True)
            if (copy / name).exists():
                (copy / name).unlink()
            make(str(copy / name))
            found = self.origin.state(copy)
            self.assertEqual((found['state'], found['behind']), ('not known', None), name)
            self.assertTrue(found['why'], name)


class ReleaseTests(FrameworkTest):
    def test_r7_a_release_that_failed_or_whose_files_are_gone_is_made_again(self):
        project = self.install('late')
        origin = panel_framework.origin(self.checkout)
        with mock.patch.object(panel_framework.tempfile, 'mkdtemp', wraps=panel_framework.tempfile.mkdtemp) as made:
            with mock.patch.object(panel_framework.tarfile, 'open', side_effect=OSError(28, 'No space left on device')):
                for _ in range(3):
                    with self.assertRaisesRegex(ValueError, 'No space left'):
                        origin.release()
                self.assertEqual(origin.state(project)['state'], 'not known')
            self.assertEqual(made.call_count, 1, 'not at each look')
            with mock.patch.object(panel_framework, 'RETRY', 0), mock.patch.object(origin, 'retry', 0):
                folder = origin.release()[1]
            self.assertEqual((origin.state(project)['state'], made.call_count), ('current', 2))
            origin.release()
            self.assertEqual(made.call_count, 2)
            (folder / DOCUMENT).unlink()  # the machine cleans its temporary folder
            origin.release()
            self.edit(project, DOCUMENT)
            self.assertEqual((origin.state(project)['changed'], made.call_count), (1, 3))

    def test_r7_behind_and_both_with_one_export_for_each_commit_of_the_main_line(self):
        current, both, mine = self.install('current'), self.install('both'), self.install('mine')
        self.edit(both, RULES)
        self.edit(mine, DOCUMENT)
        self.case.git('checkout', '-q', '-b', 'side')
        self.edit(self.checkout, RULES, '\nnot on the main line\n')
        self.case.commit('side')
        self.origin.release()
        self.assertEqual(self.state(current)['state'], 'current', 'only the main line counts')
        self.case.git('checkout', '-q', 'main')
        self.edit(self.checkout, DOCUMENT, '\nnew in the framework\n')
        self.case.commit('new')
        with mock.patch.object(update, 'build_release', side_effect=update.build_release) as exported:
            found = []
            for project in (current, both, mine, current, both):
                self.origin.release()
                found.append(self.state(project))
        self.assertEqual(exported.call_count, 1)
        self.assertEqual(found[:3], [{'state': 'behind', 'behind': 1, 'changed': 0, 'unknown': 0},
                                     {'state': 'behind', 'behind': 1, 'changed': 1, 'unknown': 0},
                                     {'state': 'current', 'behind': 0, 'changed': 1, 'unknown': 0}])
        self.assertEqual(self.origin.state(current)['files']['behind'], [DOCUMENT])
        self.assertEqual(self.origin.state(mine)['files']['changed'], [DOCUMENT])
        manifest = json.loads((current / '.agents/agentic.json').read_text())
        catalogue = optional.catalogue(self.origin.release()[1])
        out = [name for name, module in catalogue.items() if 'fleet' in (name, *module.get('needs', ()))]
        manifest['modules'] = [name for name in catalogue if name not in out]
        (current / '.agents/agentic.json').write_text(json.dumps(manifest))
        for path in (path for name in out for path in catalogue[name]['paths']):
            shutil.rmtree(str(current / path)) if path.endswith('/') else (current / path).unlink()
        self.assertEqual(self.state(current)['behind'], 1, 'what a module that it leaves out has is not behind')
        self.case.commit('again')
        with mock.patch.object(update, 'build_release', side_effect=ValueError('could not export: broken')) as exported:
            self.assertRaisesRegex(ValueError, 'broken', self.origin.release)
            found = [self.origin.state(project) for project in (current, both)]
        self.assertEqual((exported.call_count, [one['state'] for one in found], found[0]['why']),
                         (1, ['not known'] * 2, 'could not export: broken'))


class PrivateTests(FrameworkTest):
    """The folder of the releases, which every panel of the person shares."""

    def fresh(self):
        """An Origin of another panel, in the cache of this test."""
        return panel_framework.origin(self.checkout)

    def exported(self, work):
        """What `work` gives, and how many releases were made."""
        with mock.patch.object(update, 'build_release', side_effect=update.build_release) as made:
            return work(), made.call_count

    def test_r4_a_release_is_private_and_is_named_by_its_commit(self):
        with mock.patch.dict(os.environ, {'XDG_CACHE_HOME': str(self.root / 'wide')}):
            (self.root / 'wide/smff/releases').mkdir(parents=True, mode=0o777)
            os.chmod(str(self.root / 'wide/smff/releases'), 0o777)
            commit, folder = self.fresh().release()
        self.assertEqual(folder, self.root / 'wide/smff/releases' / commit / 'release')
        self.assertEqual([path.stat().st_mode & 0o777 for path in (folder.parents[1], folder.parent)], [0o700] * 2)
        self.assertEqual([path.name for path in folder.parents[1].iterdir()], [commit], 'nothing else is left')

    def test_r4_a_folder_for_the_cache_that_is_not_whole_counts_for_nothing(self):
        for said in ('relative', ''):
            with mock.patch.dict(os.environ, {'XDG_CACHE_HOME': said, 'HOME': str(self.root)}):
                self.assertEqual(panel_framework.origin(self.checkout).base, self.root / '.cache/smff/releases')

    def test_r4_a_folder_that_is_a_link_is_not_used(self):
        (self.root / 'cache/smff').mkdir(parents=True)
        (self.root / 'away').mkdir()
        (self.root / 'cache/smff/releases').symlink_to(self.root / 'away')
        self.assertRaisesRegex(ValueError, 'is not a folder of yours', self.fresh().release)
        self.assertEqual(list((self.root / 'away').iterdir()), [])

    def test_r4_another_panel_uses_the_same_one_while_nobody_alters_it(self):
        (commit, folder), made = self.exported(self.fresh().release)
        self.assertEqual((made, self.exported(self.fresh().release)), (1, ((commit, folder), 0)))
        origin = self.fresh()
        origin.release()
        whole = (folder / DOCUMENT).read_bytes()
        for alter in (lambda: self.edit(folder, DOCUMENT), lambda: (folder / RULES).unlink(), lambda: (folder / 'check.sh').chmod(0o644),
                      lambda: (folder / 'more').write_text('x'), lambda: ((folder / RULES).unlink(), (folder / RULES).symlink_to('sdd.md'))):
            for one in (origin, self.fresh()):
                alter()
                self.assertEqual(self.exported(one.release), ((commit, folder), 1))
                self.assertEqual((folder / DOCUMENT).read_bytes(), whole)
                self.assertFalse((folder / 'more').exists())
        for alter in (lambda: (folder.parent / 'seal').write_text('x'), lambda: (folder.parent / 'seal').unlink()):
            alter()
            self.assertEqual(self.exported(self.fresh().release)[1], 1, 'nobody can say that it is whole')
        os.utime(str(folder / DOCUMENT))
        self.assertEqual(self.exported(origin.release)[1], 0, 'the same text with another date is the same')

    def test_r4_two_panels_that_make_it_at_once_end_with_one(self):
        found, together = [], [threading.Thread(target=lambda: found.append(self.fresh().release())) for _ in range(3)]
        for one in together:
            one.start()
        for one in together:
            one.join()
        self.assertEqual(len(set(found)), 1)
        self.assertEqual(len(found), 3)
        self.assertEqual(len(list(found[0][1].parents[1].iterdir())), 1)

    def test_r4_a_panel_waits_for_the_one_that_makes_a_release(self):
        with mock.patch.dict(os.environ, {'XDG_CACHE_HOME': str(self.root / 'another')}):
            one, two, inside = panel_framework.origin(self.checkout), panel_framework.origin(self.checkout), []
            real = panel_framework.Origin._make

            def make(origin, commit):
                inside.append(origin)
                time.sleep(0.5)
                self.assertEqual(inside, [origin], 'one at a time')
                real(origin, commit)
            with mock.patch.object(panel_framework.Origin, '_make', make):
                threads = [threading.Thread(target=origin.release) for origin in (one, two)]
                for thread in threads:
                    thread.start()
                for thread in threads:
                    thread.join()
            self.assertEqual((one.release(), len(inside)), (two.release(), 1))

    def test_r4_the_old_ones_go_after_a_day_without_use_and_not_while_an_action_runs(self):
        base = self.root / 'cache/smff/releases'
        now = self.fresh().release()[1].parent
        ages = {'a' * 40: 90000, 'b' * 40: 80000, '.new-x': 90000}
        for name, age in ages.items():
            (base / name / 'release').mkdir(parents=True)
            os.utime(str(base / name), (time.time() - age,) * 2)
        os.utime(str(now), (time.time() - 90000,) * 2)
        with mock.patch.object(panel_framework.panel_run, 'running', return_value=[{'id': 'x'}]):
            self.fresh().release()
        self.assertEqual({path.name for path in base.iterdir()}, {now.name, *ages})
        self.fresh().release()
        self.assertEqual({path.name for path in base.iterdir()}, {now.name, 'b' * 40})
        self.assertLess(time.time() - now.stat().st_mtime, 100, 'the one in use is marked as used')


class LaterTests(FrameworkTest):
    def test_r7_a_project_from_a_later_version_is_not_behind(self):
        """Installed from a branch, or from a main line that this checkout does not have yet."""
        old = self.install('old')
        self.case.git('checkout', '-q', '-b', 'later')
        self.edit(self.checkout, DOCUMENT, '\nof a later version\n')
        self.edit(self.checkout, RULES, '\nof a later version\n')
        self.case.commit('later')
        newer = self.root / 'newer'
        update.build_release(self.checkout, newer)
        self.case.git('checkout', '-q', 'main')
        self.origin.release()
        self.assertEqual(self.state(newer), {'state': 'ahead', 'behind': 2, 'changed': 0, 'unknown': 0})
        self.edit(self.checkout, 'docs/panel.md', '\nnew on main\n')
        self.case.commit('main goes on')
        self.origin.release()
        self.assertEqual(self.state(newer)['state'], 'ahead', 'it has what main lacks, whatever main has now')
        self.assertEqual(self.state(old), {'state': 'behind', 'behind': 1, 'changed': 0, 'unknown': 0})
        self.case.git('merge', '-q', '--no-edit', 'later')
        self.origin.release()
        self.assertEqual(self.state(newer), {'state': 'behind', 'behind': 1, 'changed': 0, 'unknown': 0}, 'main has it now')

    def test_a_checkout_without_its_whole_history_calls_an_older_project_neither_ahead_nor_behind(self):
        old = self.root / 'old'
        update.build_release(self.checkout, old)
        self.edit(self.checkout, 'docs/panel.md', '\nlater\n')
        self.case.commit('later')
        shallow = self.root / 'shallow'
        self.case.git('clone', '-q', '--depth', '1', self.checkout.as_uri(), str(shallow))
        origin = panel_framework.origin(shallow)
        origin.release()
        self.assertEqual(self.pick(origin.state(old)), {'state': 'not known', 'behind': 1, 'newer': None})

    @staticmethod
    def pick(found):
        return {name: found[name] for name in ('state', 'behind', 'newer')}


if __name__ == '__main__':
    main()
