"""Removing the framework uses the journal and the turn of the updates (.agents/lib/removal.py)."""
import unittest
from unittest import mock

from test_update import NEXT, UpdateTest
from test_update_safe import SafeTest

import removal  # noqa: E402
import update  # noqa: E402
import update_journal  # noqa: E402


class RemovalTests(SafeTest):
    def setUp(self):
        super().setUp()
        self.before = self.everything()
        self.name = self.apply()['id']
        self.applied = self.everything()

    def remove(self):
        return removal.apply_removal(self.project, removal.plan_removal(self.project)['plan_digest'])

    def undo_both(self):
        """The removal goes first, and then the update that was before it."""
        self.assertTrue(update.restore_update(self.project)['restored'].startswith('remove-'))
        self.assertEqual(self.everything(), self.applied)
        self.assertEqual(update.restore_update(self.project)['restored'], self.name)
        self.assertEqual(self.everything(), self.before)

    def test_r6_a_removal_after_an_update_is_undone_first(self):
        said = self.remove()
        self.assertEqual((said['removed'], (self.project / 'check.sh').exists()), (5, False))
        self.assertTrue((self.project / said['backup'] / 'journal.json').is_file())
        with self.assertRaisesRegex(ValueError, 'is later than ' + self.name):
            update.restore_update(self.project, identifier=self.name)
        self.undo_both()

    def test_r6_a_removal_that_was_killed_is_undone_first(self):
        digest = removal.plan_removal(self.project)['plan_digest']
        self.killed('_write_json', 2, 'remove', self.project, '--plan', digest)
        self.assertNotEqual(self.everything(), self.applied)
        for look in (self.plan, lambda: removal.plan_removal(self.project)):
            self.assertRaisesRegex(ValueError, 'interrupted update remove-', look)
        self.undo_both()

    def test_r4_a_removal_that_fails_leaves_the_project_as_it_was(self):
        with mock.patch.object(removal, '_prune_empty_parents', side_effect=OSError('the disk is full')), \
                self.assertRaisesRegex(ValueError, 'the disk is full; nothing was applied: the project is as it was'):
            self.remove()
        self.assertEqual(self.everything(), self.applied)
        self.assertEqual(self.remove()['removed'], 5)

    def test_r4_a_removal_waits_for_its_turn_before_it_plans(self):
        digest = removal.plan_removal(self.project)['plan_digest']
        with update_journal._turn(self.project), self.assertRaisesRegex(ValueError, 'another update of this project is running'):
            removal.apply_removal(self.project, digest)
        with self.meanwhile(lambda: update.keep(self.project, ['check.sh'])):
            self.assertRaisesRegex(ValueError, 'changed since the removal plan', removal.apply_removal, self.project, digest)
        self.assertEqual(self.read('check.sh'), NEXT['check.sh'])
        self.assertEqual(self.remove()['removed'], 4)
        self.assertEqual(self.read('check.sh'), NEXT['check.sh'])


del SafeTest, UpdateTest
if __name__ == '__main__':
    unittest.main()
