"""What an update says of the modules that arrive, of the files that change of module, and of the files of a module that somebody deleted (.agents/lib/update_modules.py)."""
import json
import unittest

from test_update_modules import CATALOGUE, FIX, MANIFEST, NAMES, OF, VERIFY
from test_update_notes import ArriveTests as Arrive, NotesTest

import install_record  # noqa: E402
import inventory  # noqa: E402
import optional  # noqa: E402

KEPT = ','.join(name for name in NAMES if name != 'factory')


class ArrivalTests(NotesTest):
    without_factory = Arrive.without_factory

    def test_r4_a_project_without_a_list_is_told_which_modules_arrive_and_how_to_choose(self):
        self.without_factory()
        self.assertEqual(self.notes()[0], 'note: modules that arrive: factory. The project has no "modules" in {}, so an update brings them all. '
                         'To leave them out, plan and apply with --modules={}'.format(MANIFEST, KEPT))
        self.assertEqual(self.notes(), [], 'it is said when it comes')

    def test_r4_nothing_of_that_is_said_to_who_chose(self):
        self.without_factory(modules=NAMES)
        self.assertEqual([note for note in self.notes() if 'that arrive' in note], [])
        self.without_factory()
        self.assertEqual([note for note in self.notes(*NAMES) if 'that arrive' in note], [])

    def test_r5_the_deleted_files_of_a_module_are_one_note_with_one_command(self):
        self.start()
        gone = sorted(OF['factory'])
        self.assertLessEqual({FIX, VERIFY}, set(gone))
        for path in gone:
            (self.project / path).unlink()
        [note] = self.notes()
        self.assertIn(' without {}, deleted here'.format(', '.join(gone)), note)
        self.assertTrue(note.endswith(' update-accept {} {}'.format(self.project, ' '.join(gone))), note)
        done = self.run_main('accept', self.project, *note.partition(' update-accept {} '.format(self.project))[2].split())
        self.assertNotIn('notes', done)
        self.assertEqual(self.notes(), [])


class MovedTests(NotesTest):
    def moved(self, *names, had=CATALOGUE):
        """A project with these modules, and a release that gives a file of the core to `pace`."""
        self.start(modules=NAMES)
        self.to(*names)
        for folder, catalogue in ((self.project, had), (self.release, json.loads(json.dumps(CATALOGUE)))):
            if folder == self.release:
                catalogue['modules']['pace']['paths'].append('.agents/lib/links.py')
            for path, text in ((optional.CATALOGUE, json.dumps(catalogue)), ('.agents/lib/links.py', 'v1\n')):
                (folder / path).write_text(text)
            (folder / inventory.INVENTORY).unlink()
            install_record.create(folder)

    def test_r9_a_file_that_goes_to_a_module_that_was_never_here_is_no_module_that_leaves(self):
        self.moved('team')
        for names in ((), ('team',), ('team', 'insight')):
            plan = self.planned(*names) if names else self.plan()
            self.assertEqual([(item['action'], item['reason']) for item in plan['actions'] if item['path'] == '.agents/lib/links.py'],
                             [('remove', 'not needed here: the module pace has it now')], names)
            self.assertEqual(plan.get('modules', {}).get('leave', []), [], names)
        self.assertEqual(self.notes(), [])
        self.assertFalse((self.project / '.agents/lib/links.py').exists())

    def test_r9_it_leaves_when_it_was_here_or_nobody_knows(self):
        self.moved('team', 'pace')
        self.manifest(json.dumps(dict(json.loads(self.now()), modules=['team'])))
        self.assertIn("note: the module 'pace' leaves", self.notes()[0])
        for had in ({'broken': True}, None):
            self.moved('team', had=had)
            if had is None:  # from before there were modules
                (self.project / optional.CATALOGUE).unlink()
            self.assertIn("note: the module 'pace' leaves", self.notes()[0])


if __name__ == '__main__':
    unittest.main()
