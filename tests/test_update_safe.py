"""An update that fails, that is killed or that is undone loses nothing (.agents/lib/update_journal.py)."""
import contextlib
import fcntl
import io
import json
import os
import unittest
from unittest import mock

from test_update import BASE, NEXT, UpdateTest

import inventory  # noqa: E402
import update  # noqa: E402
import update_journal  # noqa: E402

MINE = 'ours\n'


class SafeTest(UpdateTest):
    def everything(self):
        """{path: (mode, content or target)} of the project, folders included and the backups left out."""
        return {path.relative_to(self.project).as_posix(): (
            path.lstat().st_mode, os.readlink(str(path)) if path.is_symlink() else path.is_file() and path.read_bytes())
            for path in self.project.rglob('*') if '.harness/backups' not in path.as_posix()}

    def backups(self):
        return sorted(path.name for path in (self.project / '.harness/backups').iterdir())

    def fails_at(self, function, call, error=OSError('the disk is full'), after=None):
        """A patch of update_journal.py: that call of the function fails, once `after` has run."""
        real, calls = getattr(update_journal, function), []

        def failing(*args, **options):
            calls.append(args)
            if len(calls) == call:
                if after:
                    after()
                raise error
            return real(*args, **options)
        return mock.patch.object(update_journal, function, failing)

    def run_main(self, *args, code=0):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            found = update.main(['--release', str(self.release)] + [str(arg) for arg in args])
        self.assertEqual(found, code, err.getvalue())
        return out.getvalue() if code == 0 else err.getvalue()

    def meanwhile(self, change):
        """A patch: `change` happens when a command asks for its turn, and before it has it."""
        real, pending = update_journal._turn, [change]

        def turn(root):
            if pending:
                pending.pop()()
            return real(root)
        return mock.patch.object(update_journal, '_turn', turn)

    def next_release(self, name, **files):
        self.release = self.tree(name, dict(NEXT, **files))


class FailureTests(SafeTest):
    def test_r4_a_write_that_fails_in_the_middle_leaves_the_project_as_it_was(self):
        (self.project / 'check.sh').chmod(0o755)
        before, digest = self.everything(), self.plan()['plan_digest']
        writes = len([item for item in self.plan()['actions'] if item['action'] in update.MUTATING])
        for call in range(1, writes + 1):
            with self.fails_at('_mutate', call):
                said = self.run_main('apply', self.project, '--plan', digest, code=1)
            self.assertIn('the disk is full; nothing was applied: the project is as it was', said)
            self.assertEqual(self.everything(), before, call)
        for call in (2, 3):  # the inventory, and the journal at the end
            with self.fails_at('_write_json', call), self.assertRaisesRegex(ValueError, 'the project is as it was'):
                self.apply()
            self.assertEqual(self.everything(), before, call)
        self.assertEqual(self.plan()['plan_digest'], digest, 'nothing is left to restore')
        self.assertEqual(self.apply()['state'], 'complete')

    def test_r4_a_backup_that_fails_changes_nothing_and_leaves_no_folder(self):
        before = self.everything()
        with self.fails_at('_back_up', 2), self.assertRaisesRegex(OSError, 'the disk is full'):
            self.apply()
        self.assertEqual((self.everything(), self.backups()), (before, []))

    def test_r4_what_somebody_edits_while_it_runs_is_theirs(self):
        for path in ('check.sh', '.agents/lib/new.py'):  # before its turn, and once it was written
            self.project = self.tree('with-' + path.rsplit('/')[-1], BASE)
            before = self.everything()
            with self.fails_at('_mutate', 4, after=lambda: self.write(path, MINE)), \
                    self.assertRaisesRegex(ValueError, 'what somebody edited, or may have edited, meanwhile: ' + path) as caught:
                self.apply()
            self.assertEqual(self.read(path), MINE)
            after = self.everything()
            self.assertEqual({name for name in set(before) | set(after) if before.get(name) != after.get(name)}, {path})
            copies = self.project / str(caught.exception).rsplit(' ', 1)[-1]
            self.assertTrue((copies / 'journal.json').is_file())
            self.assertEqual(self.actions()[path], 'conflict')

    def test_r4_a_restore_that_fails_too_keeps_the_copies_and_can_be_repeated(self):
        before = self.everything()
        real, broken = update_journal._copy, []

        def copy(source, target):
            if broken and 'backups' in str(source) and 'backups' not in str(target):
                raise OSError('the disk is gone')
            real(source, target)
        with mock.patch.object(update_journal, '_copy', copy), self.fails_at('_mutate', 5, after=lambda: broken.append(1)), \
                self.assertRaisesRegex(ValueError, 'the disk is full; and what had changed could not be restored: the disk '
                                                   'is gone. The copies are in .harness/backups/.*: run update-restore'):
            self.apply()
        self.assertNotEqual(self.everything(), before)
        with self.assertRaisesRegex(ValueError, 'interrupted update'):
            self.plan()
        update.restore_update(self.project)
        self.assertEqual(self.everything(), before)

    def test_r4_a_person_who_stops_it_gets_the_project_as_it_was(self):
        before, said = self.everything(), io.StringIO()
        with self.fails_at('_mutate', 3, KeyboardInterrupt()), contextlib.redirect_stderr(said), \
                self.assertRaises(KeyboardInterrupt):
            self.apply()
        self.assertIn('nothing was applied', said.getvalue())
        self.assertEqual(self.everything(), before)

    def test_r7_accepting_that_fails_changes_nothing(self):
        self.write('check.sh', MINE)
        self.write('.agents/lib/tool.py', MINE)
        before = self.everything()
        with self.fails_at('_mutate', 2), self.assertRaisesRegex(ValueError, 'the project is as it was'):
            update.accept(self.project, self.release, ['check.sh', '.agents/lib/tool.py'])
        self.assertEqual(self.everything(), before)


class KilledTests(SafeTest):
    def test_r6_a_killed_update_is_undone_wherever_it_was(self):
        before = self.everything()
        for function, call in (('_mutate', 1), ('_mutate', 5), ('_write_json', 2), ('_write_json', 3)):
            self.killed(function, call, 'apply', self.project, '--plan', self.plan()['plan_digest'])
            with self.assertRaisesRegex(ValueError, 'interrupted update'):
                self.plan()
            update.restore_update(self.project)
            self.assertEqual(self.everything(), before, (function, call))

    def test_r6_a_copy_that_was_cut_is_cleaned_and_a_link_in_its_place_is_not_followed(self):
        outside, before = self.base / 'outside', self.everything()
        outside.write_text(MINE)
        self.killed('_mutate', 3, 'apply', self.project, '--plan', self.plan()['plan_digest'])
        self.write('check.sh.harness-update', 'half of a fi')
        update.restore_update(self.project)
        self.assertEqual(self.everything(), before)
        (self.project / 'check.sh.harness-update').symlink_to(outside)
        self.apply()
        self.assertEqual((outside.read_text(), self.read('check.sh')), (MINE, NEXT['check.sh']))

    def test_r6_an_edit_after_a_killed_update_is_named(self):
        self.killed('_mutate', 3, 'apply', self.project, '--plan', self.plan()['plan_digest'])
        self.write('check.sh', MINE)
        before = self.everything()
        with self.assertRaisesRegex(ValueError, 'edited after the update, restore would overwrite: check.sh'):
            update.restore_update(self.project)
        self.assertEqual(self.everything(), before)

    def test_r4_a_folder_that_was_cut_before_the_first_change_is_discarded(self):
        before = self.everything()
        self.killed('_write_json', 1, 'apply', self.project, '--plan', self.plan()['plan_digest'])
        (cut,) = self.backups()
        self.assertEqual(self.everything(), before)
        self.assertRaisesRegex(ValueError, 'no update to restore', update.restore_update, self.project)
        self.assertEqual(self.apply()['id'], cut)
        self.assertEqual(self.backups(), [cut])

    def test_r6_undoing_that_is_killed_goes_on_where_it_was(self):
        self.write('check.sh', MINE)
        before = self.everything()
        first = self.apply()['id']
        update.accept(self.project, self.release, ['check.sh'])
        update.keep(self.project, ['docs/guide.md'])
        self.killed('_copy', 2, 'restore', self.project, '--id', first)
        self.assertRaisesRegex(ValueError, 'interrupted update', self.plan)
        update.restore_update(self.project)
        self.assertEqual(self.actions()['docs/guide.md'], 'keep')
        after = self.everything()
        self.assertEqual({name for name in before if before[name] != after.get(name)}, {inventory.INVENTORY})
        self.assertEqual(set(after), set(before))


class UndoTests(SafeTest):
    def test_r6_undoing_returns_modes_and_takes_away_the_folders_it_made(self):
        self.next_release('deep', **{'tools/deep/er/new.sh': 'x\n'})
        (self.project / 'tools').mkdir()
        (self.project / 'check.sh').chmod(0o755)
        before = self.everything()
        self.apply()
        self.assertTrue((self.project / 'tools/deep/er/new.sh').is_file())
        update.restore_update(self.project)
        self.assertEqual(self.everything(), before)

    def test_r6_undoing_by_its_name_takes_what_was_accepted_after_and_leaves_what_was_kept(self):
        for path in ('check.sh', '.agents/lib/tool.py', '.agents/lib/new.py', '.agents/lib/old.py'):
            self.write(path, MINE)
        before = self.everything()
        name = self.apply()['id']
        self.run_main('accept', self.project, '--', '.agents/lib/tool.py')
        self.run_main('keep', self.project, '--', 'check.sh', '.agents/lib/new.py')
        said = json.loads(self.run_main('restore', self.project, '--id', name))
        self.assertEqual((said['restored'], len(said['accepted'])), (name, 1))
        after = self.everything()
        self.assertEqual({path for path in set(before) | set(after) if before.get(path) != after.get(path)},
                         {inventory.INVENTORY})
        actions = self.actions()
        self.assertEqual([actions[path] for path in ('check.sh', '.agents/lib/new.py')], ['keep', 'keep'])
        self.assertEqual([actions[path] for path in ('.agents/lib/tool.py', '.agents/lib/old.py')], ['conflict'] * 2)
        self.assertEqual({entry['ownership'] for path, entry in inventory.load(self.project)['files'].items()
                          if path in ('.agents/lib/tool.py', 'docs/guide.md')}, {'framework'})
        self.assertRaisesRegex(ValueError, 'no update', update.restore_update, self.project, False, name)

    def test_r7_a_file_that_is_only_the_projects_can_be_kept_for_good(self):
        self.write('.agents/lib/new.py', MINE)
        self.apply()
        update.keep(self.project, ['.agents/lib/new.py'])
        self.assertEqual((self.actions()['.agents/lib/new.py'], self.read('.agents/lib/new.py')), ('keep', MINE))
        self.assertRaisesRegex(ValueError, 'is not in the inventory', update.keep, self.project, ['notes.md'])

    def test_r6_without_a_name_only_the_newest_is_undone(self):
        self.write('check.sh', MINE)
        self.apply()
        applied = self.everything()
        update.accept(self.project, self.release, ['check.sh'])
        self.assertEqual(update.restore_update(self.project)['files'], 1)
        self.assertEqual(self.everything(), applied)

    def test_r6_an_older_update_is_not_undone_before_the_later_one(self):
        before = self.everything()
        first = self.apply()['id']
        self.next_release('later', **{'check.sh': 'echo v3\n'})
        second = self.apply()['id']
        applied = self.everything()
        with self.assertRaisesRegex(ValueError, 'update {} is later than {}: restore it first'.format(second, first)):
            update.restore_update(self.project, identifier=first)
        for name in ('../' + first, 'nope', ''):
            self.assertRaisesRegex(ValueError, 'no update', update.restore_update, self.project, False, name)
        self.assertEqual(self.everything(), applied)
        update.restore_update(self.project, identifier=second)
        update.restore_update(self.project, identifier=first)
        self.assertEqual(self.everything(), before)

    def test_r6_the_order_does_not_depend_on_the_dates_of_the_folders(self):
        first = self.apply()['id']
        self.next_release('later', **{'check.sh': 'echo v3\n'})
        second = self.apply()['id']
        os.utime(str(self.project / '.harness/backups' / second), (1, 1))
        self.assertEqual(update.restore_update(self.project)['restored'], second)
        self.assertEqual(update.restore_update(self.project)['restored'], first)

    def test_r6_a_file_edited_before_undoing_is_named_and_nothing_changes(self):
        self.write('.agents/lib/tool.py', MINE)
        name = self.apply()['id']
        update.accept(self.project, self.release, ['.agents/lib/tool.py'])
        edits = {'check.sh': 'after\n', '.agents/lib/tool.py': 'after too\n', '.agents/lib/old.py': 'again\n'}
        for path, text in edits.items():
            self.write(path, text)
        before = self.everything()
        with self.assertRaisesRegex(ValueError, 'overwrite: .agents/lib/old.py, .agents/lib/tool.py, check.sh. Rerun'):
            update.restore_update(self.project, identifier=name)
        self.assertEqual(self.everything(), before)
        update.restore_update(self.project, True, name)
        self.assertEqual((self.read('check.sh'), self.read('.agents/lib/tool.py')), (BASE['check.sh'], MINE))
        saved = self.project / '.harness/backups' / (name + '.restored-1') / 'edited'
        self.assertEqual({path: (saved / path).read_text() for path in edits}, edits)

    def test_r6_a_copy_that_is_missing_stops_it_before_any_change(self):
        name = self.apply()['id']
        applied, copies = self.everything(), self.project / '.harness/backups' / name / 'before'
        (copies / 'check.sh').write_text('another text\n')
        (copies / '.agents/lib/old.py').unlink()
        with self.assertRaisesRegex(ValueError, 'nothing was restored: the copy of .agents/lib/old.py, check.sh is not'):
            update.restore_update(self.project)
        self.assertEqual(self.everything(), applied)

    def test_r6_the_same_change_can_be_done_again_after_changing_it_back(self):
        other = self.tree('other', dict(BASE, **{'docs/extra.md': NEXT['docs/extra.md']}))
        digests, names = [], []
        new = self.release
        self.release = other
        self.apply()
        for release in (new, other, new, other, new):
            self.release = release
            digests.append(self.plan()['plan_digest'])
            names.append(self.apply()['id'])
        self.assertEqual((digests[2], digests[4]), (digests[0], digests[0]))
        self.assertEqual((names[2], names[4]), (names[0] + '-2', names[0] + '-3'))
        update.restore_update(self.project, identifier=names[4])
        self.assertEqual(self.read('check.sh'), BASE['check.sh'])

    def test_r4_two_updates_at_once_are_refused(self):
        self.apply()
        before = self.everything()
        handle = os.open(str(self.project / '.harness'), os.O_RDONLY)
        self.addCleanup(os.close, handle)
        fcntl.flock(handle, fcntl.LOCK_SH)  # the turn is of one alone, also against this one
        with self.assertRaisesRegex(ValueError, 'another update of this project is running'):
            update.restore_update(self.project)
        self.next_release('later', **{'check.sh': 'echo v3\n'})
        self.assertRaisesRegex(ValueError, 'another update of this project is running', self.apply)
        self.assertEqual(self.everything(), before)

    def test_r6_an_update_of_the_version_before_can_be_undone(self):
        before = self.everything()
        name = self.apply()['id']
        path = self.project / '.harness/backups' / name / 'journal.json'
        journal = json.loads(path.read_text())
        path.write_text(json.dumps({key: journal[key] for key in ('id', 'state', 'from', 'to', 'actions', 'conflicts')}))
        update.restore_update(self.project)
        self.assertEqual(self.snapshot(), {path: entry[1] for path, entry in before.items() if entry[1] is not False})

    def test_options_for_another_command_are_refused(self):
        for args in (('restore', self.project, '--render'), ('plan', self.project, '--id', 'x'), ('keep', self.project, '--render')):
            self.assertIn('--render is for update-plan and update-apply', self.run_main(*args, code=1))


if __name__ == '__main__':
    unittest.main()
