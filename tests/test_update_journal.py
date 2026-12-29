"""What an update leaves in .harness/backups is checked before anything is undone with it (.agents/lib/update_journal.py)."""
import json
import os
import subprocess
import sys
import unittest
from unittest import mock

from test_update import BASE, NEXT, ROOT, UpdateTest
from test_update_safe import MINE, SafeTest

import inventory  # noqa: E402
import update  # noqa: E402
import update_journal  # noqa: E402


class JournalTest(SafeTest):
    def folder(self, name=None):
        return self.project / '.harness/backups' / (name or self.backups()[-1])

    def change(self, name=None, **fields):
        path = self.folder(name) / 'journal.json'
        path.write_text(json.dumps(dict(json.loads(path.read_text()), **fields)))

    def outside(self, content=MINE):
        path = self.base / 'outside'
        path.write_text(content)
        return path


class OutsideTests(JournalTest):
    def test_r4_a_link_where_a_json_file_is_written_is_not_followed(self):
        outside = self.outside()
        for name in ('installed.json.tmp', 'installed.json.harness-update'):
            (self.project / '.harness' / name).symlink_to(outside)
        name = self.apply()['id']
        for link in ('journal.json.tmp', 'journal.json.harness-update'):
            (self.folder(name) / link).symlink_to(outside)
        update.keep(self.project, ['check.sh'])
        update.restore_update(self.project)
        self.assertEqual(outside.read_text(), MINE)
        self.assertFalse((self.project / inventory.INVENTORY).is_symlink())

    def test_r6_edits_are_not_copied_through_a_link(self):
        there = self.base / 'there'
        there.mkdir()
        (there / 'check.sh').write_text('precious\n')
        (self.folder(self.apply()['id']) / 'edited').symlink_to(there)
        self.write('check.sh', MINE)
        applied = self.everything()
        with self.assertRaisesRegex(ValueError, 'nothing was restored: .*edited/check.sh.*symlink'):
            update.restore_update(self.project, True)
        self.assertEqual(((there / 'check.sh').read_text(), self.everything()), ('precious\n', applied))

    def test_r6_a_folder_below_a_link_is_not_deleted(self):
        there = self.base / 'there'
        (there / 'deep').mkdir(parents=True)
        self.apply()
        self.change(folders=['link/deep', 'link'])
        (self.project / 'link').symlink_to(there)
        update.restore_update(self.project)
        self.assertTrue((there / 'deep').is_dir())

    def test_r6_what_a_killed_copy_left_is_not_deleted_below_a_link(self):
        there = self.base / 'there'
        self.apply()
        (self.project / 'docs').rename(there)
        (self.project / 'docs').symlink_to(there)
        (there / 'extra.md.harness-update').write_text('precious\n')
        (there / 'extra.md').unlink()
        with self.assertRaisesRegex(ValueError, r'nothing was restored: docs/extra.md \(symlink in path\) is in the way'):
            update.restore_update(self.project)
        # The failure of an update takes the same way, and leaves what it cannot undo.
        update_journal._undo(self.project, [(self.folder(), json.loads((self.folder() / 'journal.json').read_text()))], leave=True)
        self.assertEqual((there / 'extra.md.harness-update').read_text(), 'precious\n')

    def test_r6_a_folder_of_an_update_that_is_a_link_is_refused(self):
        name, moved = self.apply()['id'], self.base / 'moved'
        self.folder(name).rename(moved)
        (self.project / '.harness/backups' / name).symlink_to(moved)
        journal, applied = (moved / 'journal.json').read_bytes(), self.everything()
        self.assertRaisesRegex(ValueError, 'symlink in path', update.restore_update, self.project)
        self.assertEqual(((moved / 'journal.json').read_bytes(), self.everything()), (journal, applied))

    def test_r6_nothing_is_undone_through_a_link_in_the_place_of_harness(self):
        self.apply()
        moved, applied = self.base / 'moved', self.everything()
        (self.project / '.harness').rename(moved)
        (self.project / '.harness').symlink_to(moved)
        self.assertRaisesRegex(ValueError, 'no update to restore', update.restore_update, self.project)
        self.assertEqual(self.read('check.sh'), NEXT['check.sh'])
        (self.project / '.harness').unlink()
        moved.rename(self.project / '.harness')
        self.assertEqual(self.everything(), applied)


class DamagedTests(JournalTest):
    def test_r6_a_journal_with_something_wrong_changes_nothing(self):
        wrong = {'path': '../x', 'before': None, 'after': 'a'}
        cases = [{'order': 'a'}, {'order': None}, {'actions': None}, {'actions': [5]}, {'actions': [wrong]},
                 {'actions': [dict(wrong, path='/etc/x')]}, {'actions': [dict(wrong, path='.')]},
                 {'actions': [dict(wrong, path='check.sh', before=5)]}, {'folders': ['../..']}, {'folders': 5},
                 {'generated': [wrong]}, {'generated': 5}, {'snapshot': {'../x': 'a'}, 'clis': ['codex']},
                 {'snapshot': 5, 'clis': []}, {'snapshot': {}, 'clis': 5}, {'state': ['started']}, {'state': 'other'}]
        name = self.apply()['id']
        applied, whole = self.everything(), (self.folder(name) / 'journal.json').read_bytes()
        for fields in cases:
            self.change(name, **fields)
            damaged = (self.folder(name) / 'journal.json').read_bytes()
            result = subprocess.run([sys.executable, str(ROOT / '.agents/lib/update.py'), '--release', str(self.release),
                                     'restore', str(self.project)], text=True, capture_output=True)
            self.assertEqual((result.returncode, result.stdout), (1, ''), fields)
            self.assertRegex(result.stderr, r'^\[FAIL\] update: the journal of .harness/backups/{} cannot be used'.format(name))
            self.assertEqual((self.everything(), self.backups()), (applied, [name]), fields)
            self.assertEqual((self.folder(name) / 'journal.json').read_bytes(), damaged)
            (self.folder(name) / 'journal.json').write_bytes(whole)
        update.restore_update(self.project)
        self.assertEqual(self.read('check.sh'), BASE['check.sh'])

    def test_r4_an_empty_journal_of_a_killed_update_stops_everything(self):
        self.killed('_mutate', 3, 'apply', self.project, '--plan', self.plan()['plan_digest'])
        (name,) = self.backups()
        before = self.everything()
        for text in ('', '{"state": ', '[]', '\udcff'):
            (self.folder(name) / 'journal.json').write_text(text, errors='surrogateescape')
            for order in (self.plan, lambda: update.restore_update(self.project), lambda: update.keep(self.project, ['check.sh']),
                          lambda: update.restore_update(self.project, identifier=name)):
                self.assertRaisesRegex(ValueError, 'journal of .harness/backups/' + name + ' cannot be used', order)
        self.assertEqual(self.everything(), before)
        self.folder(name).rename(self.folder(name + '.restored-1'))  # what is no longer waited for is not read
        self.assertIn('replace', self.actions().values())

    def test_r6_an_inventory_of_before_that_cannot_be_used_stops_it_before_any_change(self):
        def absent(path):
            path.unlink()
        for number, damage in enumerate((absent, lambda path: path.write_text('{'), lambda path: path.write_text('{"files": 5}'),
                                         lambda path: (path.unlink(), path.symlink_to(self.outside('{"files": {}}'))))):
            for named in (False, True):
                self.project = self.tree('{}-{}'.format(number, named), BASE)
                name = self.apply()['id']
                damage(self.folder(name) / 'installed.json')
                applied = self.everything()
                with self.assertRaisesRegex(ValueError, 'nothing was restored: the inventory of before .* cannot be used'):
                    update.restore_update(self.project, identifier=name if named else None)
                self.assertEqual(self.everything(), applied)
                self.assertIn('current', self.actions().values(), 'the update is still a finished one')

    def test_r6_what_is_in_the_way_is_named_and_not_skipped(self):
        outside, name = self.outside('x'), self.apply()['id']
        (self.project / 'check.sh').unlink()
        (self.project / 'check.sh').symlink_to(outside)
        applied = self.everything()
        for overwrite in (False, True):
            with self.assertRaisesRegex(ValueError, r'nothing was restored: check.sh \(symlink in path\) is in the way'):
                update.restore_update(self.project, overwrite)
            self.assertEqual((self.everything(), self.backups()), (applied, [name]))
        (self.project / 'check.sh').unlink()
        update.restore_update(self.project, True)
        self.assertEqual((self.read('check.sh'), outside.read_text()), (BASE['check.sh'], 'x'))


class OrderTests(JournalTest):
    def test_r6_journals_of_the_version_before_keep_their_order_when_undoing_is_killed(self):
        tool = '.agents/lib/tool.py'
        for call in (1, 2, 3, 4):  # writes of journals: the two before undoing, and the one that ends each
            self.project = self.tree('old-{}'.format(call), BASE)
            self.write(tool, MINE)
            before, first = self.everything(), self.apply()['id']
            second = update.accept(self.project, self.release, [tool])['backup'].split('/')[-1]
            for number, name in enumerate((first, second)):
                path = self.folder(name) / 'journal.json'
                journal = json.loads(path.read_text())
                path.write_text(json.dumps({key: journal[key] for key in ('id', 'state', 'from', 'to', 'actions', 'conflicts')}))
                os.utime(str(self.folder(name)), (1000 + number, 1000 + number))
            self.killed('_write_json', call, 'restore', self.project, '--id', first)
            while any('.restored-' not in name for name in self.backups()):
                update.restore_update(self.project)
            after = self.everything()
            self.assertEqual({path for path in set(before) | set(after) if before.get(path) != after.get(path)}, set(), call)

    def test_r6_an_update_of_the_version_before_done_after_one_of_this_is_undone_first(self):
        start = self.everything()
        first = self.apply()['id']
        middle = self.everything()
        self.next_release('third', **{'.agents/lib/third.py': 'third\n'})
        second = self.apply()['id']
        path = self.folder(second) / 'journal.json'
        journal = json.loads(path.read_text())
        path.write_text(json.dumps({key: journal[key] for key in ('id', 'state', 'from', 'to', 'actions', 'conflicts')}))
        (self.folder(second) / '.gitignore').unlink()  # that version did not write it
        for name, when in ((first, 1000), (second, 2000)):
            for part in (self.folder(name) / '.gitignore', self.folder(name)):
                if part.exists():
                    os.utime(str(part), (when, when))
        os.utime(str(self.folder(first)), (3000, 3000))  # something was written in it later
        self.assertRaisesRegex(ValueError, 'is later than', update.restore_update, self.project, identifier=first)
        self.killed('_write_json', 2, 'restore', self.project)
        self.assertEqual(update.restore_update(self.project)['restored'], second)
        self.assertEqual(self.everything(), middle)
        self.assertEqual(update.restore_update(self.project)['restored'], first)
        self.assertEqual(self.everything(), start)

    def test_r6_undoing_that_fails_halfway_says_how_to_finish(self):
        before = self.everything()
        self.apply()
        with self.fails_at('_copy', 1):
            self.assertIn('the disk is full. Some files may be back and others not: run update-restore again',
                          self.run_main('restore', self.project, code=1))
        update.restore_update(self.project)
        self.assertEqual(self.everything(), before)


class RecheckTests(JournalTest):
    def test_r4_a_file_edited_just_before_its_turn_is_not_replaced(self):
        for path in ('check.sh', '.agents/lib/old.py', 'docs/extra.md'):  # replaced, removed and added
            self.project = self.tree('with-' + path.rsplit('/')[-1], BASE)
            real = update_journal._mutate

            def mutate(root, release, item):
                if item['path'] == path:
                    self.write(path, MINE)
                real(root, release, item)
            with mock.patch.object(update_journal, '_mutate', mutate), \
                    self.assertRaisesRegex(ValueError, path + ' changed after planning; nothing was applied'):
                self.apply()
            self.assertEqual(self.read(path), MINE)

    def test_r6_a_file_edited_while_undoing_is_not_replaced(self):
        self.apply()
        real, done = update_journal._copy, []

        def copy(source, target):
            if not done and target.name == 'old.py':
                done.append(self.write('check.sh', MINE))
            real(source, target)
        with mock.patch.object(update_journal, '_copy', copy), \
                self.assertRaisesRegex(ValueError, 'check.sh changed while it was being restored'):
            update.restore_update(self.project)
        self.assertEqual(self.read('check.sh'), MINE)
        self.assertRaisesRegex(ValueError, 'interrupted update', self.plan)
        update.restore_update(self.project, True)
        self.assertEqual(self.read('check.sh'), BASE['check.sh'])
        self.assertEqual((self.folder() / 'edited/check.sh').read_text(), MINE)

    def test_r4_a_file_edited_while_it_is_copied_stops_it(self):
        before, real = self.everything(), update_journal._copy

        def copy(source, target):
            if target.parent.name == 'before':
                self.write('check.sh', MINE)
            real(source, target)
        with mock.patch.object(update_journal, '_copy', copy), \
                self.assertRaisesRegex(ValueError, 'check.sh changed after planning'):
            self.apply()
        self.assertEqual((self.read('check.sh'), self.backups()), (MINE, []))
        self.write('check.sh', BASE['check.sh'])
        self.assertEqual(self.everything(), before)

    def test_r4_a_person_who_stops_it_twice_is_told_what_is_left(self):
        before = self.everything()
        with self.fails_at('_mutate', 3, KeyboardInterrupt()), self.fails_at('_undo', 1, KeyboardInterrupt()), \
                mock.patch('sys.stderr') as said, self.assertRaises(KeyboardInterrupt):
            self.apply()
        self.assertIn('run update-restore', ''.join(call.args[0] for call in said.write.call_args_list))
        update.restore_update(self.project)
        self.assertEqual(self.everything(), before)


class GitTests(JournalTest):
    def test_r4_git_does_not_show_the_copies(self):
        def shown():
            return subprocess.run(['git', '-C', str(self.project), 'status', '--short', '-uall', '--', '.harness'], text=True,
                                  capture_output=True, check=True, env={'PATH': os.environ['PATH']}).stdout.split()
        subprocess.run(['git', 'init', '-q', str(self.project)], check=True, env={'PATH': os.environ['PATH']})
        self.write('check.sh', MINE)
        self.apply()
        self.assertEqual(shown(), ['??', '.harness/installed.json'])
        update.restore_update(self.project)
        self.assertEqual(shown(), ['??', '.harness/installed.json'])


del SafeTest, UpdateTest, JournalTest
if __name__ == '__main__':
    unittest.main()
