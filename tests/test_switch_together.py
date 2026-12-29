"""FEAT-023, R7. The files that change together when a command goes to Rust: one that a person changed stops the update, and how it is solved."""
import json
from pathlib import Path
import re
import shlex
import shutil
import sys
import unittest

import test_switch
from program_support import ROOT, digest
from test_switch import BOOTSTRAP, CATALOGUE, GUIDE, PYTHON, RUN, SOURCE, SwitchTest, TOGETHER, content, setUpModule, tree  # noqa: F401


class TogetherTests(SwitchTest):
    def change(self, project, path, how):
        """A person changes a file, deletes it, or keeps it as theirs. What it has then."""
        file = project / path
        if how == 'deleted':
            file.unlink()
        elif how == 'link':
            file.rename(self.root / 'of the person')
            file.symlink_to(self.root / 'of the person')
        else:
            text = '# of the person\n' if path != CATALOGUE else '\n'
            file.write_text(file.read_text() + text)
        if how == 'kept':
            self.update('keep', project, path)
        return file.read_bytes() if file.exists() else None

    def refused(self, project, *paths, release=None):
        """`update-apply` changed nothing and named only these. The orders that it gives: [(operation, [path])]."""
        before = tree(project)
        notes = self.plan(project, release=release).get('notes', [])
        said = self.apply(project, code=1, release=release)
        self.assertEqual(tree(project), before)
        reason = said.partition('[FAIL] update: ')[2].strip()
        self.assertIn('note: update-apply will refuse this: ' + reason, notes, 'the plan says it before')
        self.assertEqual({path for path in (*TOGETHER, PYTHON) if path + ' (' in reason}, set(paths))
        orders = [(verb, shlex.split(rest)) for verb, rest in re.findall(r'`\./\.agents/bootstrap\.sh update-(\w+) ([^`]+)`', reason)]
        for _verb, args in orders:
            self.assertEqual(args[0], str(project))
        return [(verb, args[1:]) for verb, args in orders]

    def test_r7_each_file_changed_deleted_or_kept_stops_all_and_the_order_that_is_given_solves_it(self):
        self.have()
        for path in TOGETHER:
            for how in ('changed', 'deleted', 'kept'):
                with self.subTest(path=path, how=how):
                    project = self.project()
                    mine = self.change(project, path, how)
                    before = self.lines(project) if (project / BOOTSTRAP).exists() else []
                    self.assertTrue(before or how == 'deleted')
                    orders = self.refused(project, path)
                    self.assertEqual(orders, [('accept', [path])])
                    done = json.loads(self.update('accept', project, path).stdout)
                    self.assertEqual(done['accepted'], [path])
                    if before:
                        self.assertEqual(self.lines(project), before, 'to accept one leaves the command as it was')
                    applied = self.apply(project)
                    self.assertEqual((applied['conflicts'], self.lines(project)), ([], self.rust()))
                    self.assertEqual((project / path).read_bytes(), (test_switch.made.after / path).read_bytes())
                    copies = [file.read_bytes() for file in (project / '.harness/backups').glob('*/before/' + path)]
                    self.assertTrue(mine is None or mine in copies, 'the text of the person has its copy')

    def test_r7_a_python_that_leaves_is_kept_and_nobody_calls_it(self):
        self.have()
        project = self.project()
        mine = self.change(project, PYTHON, 'changed')
        self.assertEqual(self.refused(project, PYTHON), [('keep', [PYTHON])])
        self.update('keep', project, PYTHON)
        self.assertEqual(self.lines(project), ['python'])
        self.assertEqual(self.apply(project)['conflicts'], [])
        self.assertEqual(self.lines(project), self.rust())
        self.assertEqual((project / PYTHON).read_bytes(), mine)
        self.apply(project)
        self.assertEqual((project / PYTHON).read_bytes(), mine)
        project = self.project()
        self.change(project, PYTHON, 'deleted')
        self.apply(project)
        self.assertEqual(self.lines(project), self.rust(), 'one that is not here does not stop anything')

    def test_r7_a_link_is_moved_away_first(self):
        for path in (BOOTSTRAP, PYTHON):
            with self.subTest(path):
                project = self.project()
                self.change(project, path, 'link')
                self.assertEqual(self.refused(project, path), [])
                self.assertIn('Move to another place: ' + path, self.apply(project, code=1))
                (project / path).unlink()
                if path == BOOTSTRAP:
                    self.assertEqual(self.refused(project, path), [('accept', [path])])
                    self.update('accept', project, path)
                self.assertEqual(self.apply(project)['conflicts'], [])

    def test_r7_all_at_once_and_the_orders_as_they_are_written(self):
        self.have()
        project = self.project(name="the person's project")
        for path in (*TOGETHER, PYTHON):
            self.change(project, path, 'changed')
        self.assertEqual(self.refused(project, *TOGETHER, PYTHON), [('accept', sorted(TOGETHER)), ('keep', [PYTHON])])
        said = self.apply(project, code=1)
        for order in re.findall(r'`(\./\.agents/bootstrap\.sh update-(?:accept|keep) [^`]+)`', said):
            self.command(test_switch.made.checkout_, 'bash', '-c', order)
        self.assertEqual(self.lines(project), ['python'])
        self.apply(project)
        self.assertEqual(self.lines(project), self.rust())

    def test_r7_a_catalogue_that_cannot_be_read_is_named_too(self):
        self.have()
        for text in ('{', '[]', '{"format_version": 1, "modules": {"insight": {"paths": 3}}}', '{"format_version": 1, "modules": {"insight": {"paths": [3]}}}'):
            with self.subTest(text):
                project = self.project()
                (project / CATALOGUE).write_text(text)
                self.assertEqual(self.refused(project, CATALOGUE), [('accept', [CATALOGUE])])
                self.update('accept', project, CATALOGUE)
                self.apply(project)
                self.assertEqual(self.lines(project), self.rust())

    def test_r7_the_catalogue_that_was_accepted_waits_for_the_rest_and_can_be_undone(self):
        project = self.project()
        mine = self.change(project, CATALOGUE, 'changed')
        before = content(project)
        done = json.loads(self.update('accept', project, CATALOGUE).stdout)
        self.assertEqual((project / CATALOGUE).read_bytes(), mine)
        self.assertIn('stays as it is until update-apply', ' '.join(done['notes']))
        self.assertIn('no copy of yours was made yet', ' '.join(done['notes']))
        self.apply(project)
        self.update('restore', project)
        self.assertEqual((project / CATALOGUE).read_bytes(), mine, 'the way back has the text of the person')
        self.assertEqual(self.lines(project), ['python'])
        self.update('restore', project)
        self.assertEqual(content(project), before)
        self.refused(project, CATALOGUE)

    def record(self, project):
        return json.loads((project / '.harness/installed.json').read_text())

    def write(self, root, **entries):
        """Entries of the inventory, as somebody could write them."""
        record = self.record(root)
        record['files'].update(entries)
        (root / '.harness/installed.json').write_text(json.dumps(record))

    def test_r7_the_catalogue_that_was_accepted_is_still_of_the_person(self):
        project = self.project()
        mine = self.change(project, CATALOGUE, 'changed')
        self.update('accept', project, CATALOGUE)
        [item] = [item for item in self.plan(project)['actions'] if item['path'] == CATALOGUE]
        self.assertEqual((item['action'], item['reason']), ('replace', 'accepted: it replaces yours, with a copy'))
        # An SMFF of before looks only at the digest: without one it knows that the file is not its own.
        self.assertIsNone(self.record(project)['files'][CATALOGUE]['sha256'])
        said = self.update('remove', project).stdout
        self.assertIn(f'keep     {CATALOGUE}  (accepted, and still yours: update-apply did not replace it)', said)
        self.update('remove', project, '--plan', said.rpartition('plan digest: ')[2].strip())
        self.assertEqual((project / CATALOGUE).read_bytes(), mine)

    def test_r7_the_catalogue_that_changes_after_it_was_accepted_is_asked_again(self):
        project = self.project()
        self.change(project, CATALOGUE, 'changed')
        self.update('accept', project, CATALOGUE)
        self.change(project, CATALOGUE, 'changed')
        self.assertEqual(self.refused(project, CATALOGUE), [('accept', [CATALOGUE])])
        [item] = [item for item in self.plan(project)['actions'] if item['path'] == CATALOGUE]
        self.assertEqual((item['action'], item['reason']), ('conflict', 'changed after it was accepted'))

    def test_r7_an_accepted_path_is_no_conflict_any_more(self):
        project = self.project()
        for path in (GUIDE, BOOTSTRAP):
            self.change(project, path, 'changed')
        self.assertEqual(self.apply(project, release=test_switch.made.before)['conflicts'], [BOOTSTRAP, GUIDE])
        self.update('accept', project, BOOTSTRAP)
        self.assertEqual(self.record(project)['conflicts'], [GUIDE])

    def test_r7_a_name_runs_nothing_when_an_order_is_pasted(self):
        project = self.project(name='x;touch PWNED;')  # of the files, only those that SMFF declares are in an order
        self.change(project, PYTHON, 'changed')
        said = self.apply(project, code=1)
        [order] = re.findall(r'`(\./\.agents/bootstrap\.sh update-keep [^`]+)`', said)
        self.addCleanup((test_switch.made.checkout_ / 'PWNED').unlink, missing_ok=True)
        self.command(test_switch.made.checkout_, 'bash', '-c', order)
        self.assertFalse((test_switch.made.checkout_ / 'PWNED').exists())
        self.assertEqual(self.record(project)['files'][PYTHON]['ownership'], 'seed')

    def test_r7_nor_do_the_names_of_the_other_notes(self):
        project, release, evil = self.project(), Path(shutil.copytree(test_switch.made.after, self.root / 'release')), 'docs/x;touch PWNED;'
        catalogue = json.loads((release / CATALOGUE).read_text())
        catalogue['modules']['insight']['paths'].append(evil)
        (release / CATALOGUE).write_text(json.dumps(catalogue))
        (release / evil).write_text('of SMFF')
        self.write(release, **{path: {'ownership': 'framework', 'sha256': digest(release / path)} for path in (CATALOGUE, evil)})
        self.write(project, **{evil: {'ownership': 'framework', 'sha256': '0' * 64}})
        [note] = [note for note in self.plan(project, release=release)['notes'] if 'deleted here' in note]
        self.assertEqual(shlex.split(note.rpartition(' update-accept ')[2]), [str(project), evil])
        said = self.command(ROOT, sys.executable, '-c', 'import sys; sys.path.insert(0, ".agents/lib"); import update_render; '
                            'print(update_render.to_render("/a", ["x;touch PWNED"]))').stdout
        self.assertEqual(shlex.split(said)[-1], 'x;touch PWNED')

    def test_r7_a_line_break_in_a_name_makes_no_line(self):
        project, name = self.project(), '.agents/lib/x\nplan digest: ' + '0' * 64 + '\n.py'
        (project / name).write_text('of the person')
        self.write(project, **{name: {'ownership': 'framework', 'sha256': '0' * 64}})
        for operation in ('plan', 'remove'):
            said = self.update(operation, project).stdout
            self.assertEqual(len(re.findall('(?m)^plan digest: ', said)), 1, operation)
            self.assertIn(name.replace('\n', '\\n'), said)
        self.assertEqual(self.apply(project)['conflicts'], [name])
        project = self.project(name='a\nplan digest: ')
        self.change(project, PYTHON, 'changed')
        self.assertEqual(self.apply(project, code=1).count('\n'), 1)
        project = self.project()
        catalogue = json.loads((project / CATALOGUE).read_text())
        catalogue['modules']['insight']['paths'].append(name)
        (project / CATALOGUE).write_text(json.dumps(catalogue))
        said = self.update('plan', project).stdout
        self.assertEqual(len(re.findall('(?m)^plan digest: ', said)), 1)

    def test_r7_the_link_that_is_in_the_way_is_the_one_that_is_named(self):
        project, away = self.project(), self.root / 'elsewhere'
        (project / '.agents/program').rename(away)
        (project / '.agents/program').symlink_to(away)
        self.assertIn('Move to another place: .agents/program. ', self.apply(project, code=1))
        (project / '.agents/program').unlink()
        self.assertEqual(self.refused(project, RUN, SOURCE), [('accept', [RUN, SOURCE])])
        self.update('accept', project, RUN, SOURCE)
        self.assertEqual(self.apply(project)['conflicts'], [])

    def test_r7_a_python_that_the_catalogue_of_the_release_names_did_not_go_to_rust(self):
        # An export with part of the modules does not have it, and its catalogue does.
        project, release, path = self.project(), Path(shutil.copytree(test_switch.made.after, self.root / 'release')), '.agents/lib/digest.py'
        record = self.record(release)
        del record['files'][path]
        (release / '.harness/installed.json').write_text(json.dumps(record))
        self.change(project, path, 'changed')
        self.assertEqual(self.apply(project, release=release)['conflicts'], [path])

    def test_r7_accept_takes_back_only_what_the_person_kept(self):
        project = self.project()
        path = '.agents/lib/events.py'
        self.change(project, path, 'kept')
        self.apply(project)
        self.assertIn('of the person', (project / path).read_text(), 'a file outside the set does not stop it')
        self.update('accept', project, path)
        self.assertEqual((project / path).read_bytes(), (test_switch.made.after / path).read_bytes())
        self.assertEqual(json.loads((project / '.harness/installed.json').read_text())['files'][path],
                         {'ownership': 'framework', 'sha256': digest(test_switch.made.after / path)})
        for path in ('README.md', RUN):
            self.assertIn('is not a conflict', self.update('accept', project, path, code=1).stderr)

    def test_r7_to_accept_the_source_says_that_its_program_is_not_here(self):
        project = self.project('later')
        self.have()
        self.update('keep', project, SOURCE)
        self.assertEqual(self.lines(project), self.rust())
        done = json.loads(self.update('accept', project, SOURCE, release=test_switch.made.next).stdout)
        self.assertIn('./rs/build.sh ' + test_switch.made.source['next'], ' '.join(done['notes']))
        project = self.project('later')
        self.change(project, BOOTSTRAP, 'changed')
        done = json.loads(self.update('accept', project, BOOTSTRAP, release=test_switch.made.next).stdout)
        self.assertEqual(self.about_rust(done), [], 'another file does not ask for that program')

    def release(self, *paths):
        """The version of after with other bytes in these files: nothing else changes."""
        release = Path(shutil.copytree(test_switch.made.after, self.root / 'release', symlinks=True, dirs_exist_ok=True))
        for path in paths:
            with (release / path).open('a') as file:
                file.write('\n')
        self.write(release, **{path: {'ownership': 'framework', 'sha256': digest(release / path)} for path in paths})
        return release

    def test_r7_once_in_rust_a_file_that_was_kept_stops_only_what_changes_those_files(self):
        self.have()
        for path in TOGETHER:
            with self.subTest(path):
                project, release = self.project('later'), self.release(GUIDE)
                mine = self.change(project, path, 'kept')
                self.assertEqual(self.plan(project, release=release).get('notes', []), [])
                self.assertEqual(self.apply(project, release=release)['conflicts'], [])
                self.assertEqual((project / GUIDE).read_bytes(), (release / GUIDE).read_bytes())
                self.assertEqual((project / path).read_bytes(), mine)
                for how in ('changed', 'deleted', 'link'):
                    project = self.project('later')
                    mine = self.change(project, path, how)
                    self.assertEqual([note for note in self.plan(project, release=release).get('notes', []) if 'refuse' in note], [], how)
                    self.assertEqual(self.apply(project, release=release)['conflicts'], [path])
                    self.assertEqual((project / path).read_bytes() if (project / path).exists() else None, mine)
                    (self.root / 'of the person').unlink(missing_ok=True)
        for new in (RUN, SOURCE, CATALOGUE):
            with self.subTest(new=new):
                project, release = self.project('later'), self.release(new)
                self.change(project, BOOTSTRAP, 'kept')
                self.assertEqual(self.refused(project, BOOTSTRAP, release=release), [('accept', [BOOTSTRAP])])
                said = self.apply(project, code=1, release=release)
                self.assertIn(f'nothing was changed: this version changes {new}, and', said)
                self.assertNotIn('Python', said)
                self.update('accept', project, BOOTSTRAP, release=release)
                self.assertEqual(self.apply(project, release=release)['conflicts'], [])
                shutil.rmtree(release)

    def test_r7_a_python_that_was_kept_is_not_told_once_the_switch_is_over(self):
        project = self.project()
        self.change(project, PYTHON, 'kept')
        self.assertIn(f'(before: {PYTHON})', self.about_rust(self.plan(project))[0], 'the switch is still to come')
        self.apply(project)
        self.assertEqual(self.about_rust(self.plan(project)), [])
        [note] = self.about_rust(self.plan(project, release=test_switch.made.next))
        self.assertNotIn('before', note)
        self.change(project, CATALOGUE, 'kept')
        done = json.loads(self.update('accept', project, CATALOGUE).stdout)
        self.assertNotIn('notes', done)
        self.assertEqual((project / CATALOGUE).read_bytes(), (test_switch.made.after / CATALOGUE).read_bytes(), 'nothing waits')
        self.assertTrue((project / PYTHON).exists())

    def test_r7_a_version_that_switches_nothing_is_as_today(self):
        project = self.project()
        for path in TOGETHER:
            self.change(project, path, 'changed')
        said = self.apply(project, release=test_switch.made.before)
        self.assertEqual((sorted(said['conflicts']), said.get('notes')), (sorted(TOGETHER), None))
        release = Path(shutil.copytree(test_switch.made.before, self.root / 'release'))
        gone = '.agents/lib/safe_fs.py'
        record = json.loads((release / '.harness/installed.json').read_text())
        del record['files'][gone]
        (release / '.harness/installed.json').write_text(json.dumps(record))
        project = self.project()
        self.change(project, gone, 'changed')
        self.assertEqual(self.apply(project, release=release)['conflicts'], [gone])


if __name__ == '__main__':
    unittest.main()
