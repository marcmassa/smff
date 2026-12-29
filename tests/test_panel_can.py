"""What putting and taking each module does in a project (`can` of .agents/lib/panel_modules.py), with small projects, and how much is said
of what needs one."""
import json
import os
from unittest import main

import test_panel_put
from test_panel_put import LEFT, MANIFEST, NAMES, VERIFY

import inventory  # noqa: E402
import optional  # noqa: E402
import panel_modules  # noqa: E402

WITH = [name for name in NAMES if optional.catalogue()[name]['paths']]  # `program` has no file to take
LAST = [name for name in WITH if name != 'panel']


class CanTests(test_panel_put.PutTest):
    """What putting and taking do in a project, the same for the drawing and for the sheet."""

    def can(self, project, **change):
        drawn = {one['root']: one['can'] for one in self.get('/modules')['projects']}[str(project)]
        self.assertEqual(self.get('/plan', project=project, **(change or {'put': 'team'}))['modules']['can'], drawn, 'one truth')
        return drawn

    def forget(self, project, *names, record=True):
        """Without the files of these modules; and without them in its record, as one that was installed before there were any."""
        path = project / inventory.INVENTORY
        document, modules = json.loads(path.read_text()), optional.catalogue()
        for name in [name for name in document['files'] if optional.owner(name, modules) in names]:
            (project / name).unlink()
            if record:
                del document['files'][name]
        path.write_text(json.dumps(document))

    def test_r9_a_module_that_a_project_without_a_list_never_had_is_put_and_not_taken(self):
        project = self.small('old', rendered=False)
        self.forget(project, 'panel')
        self.assertEqual(self.can(project), {'put': ['panel'], 'take': LAST, 'part': []})
        self.assertEqual(self.get('/plan', project=project, put='panel')['modules']['come'], ['panel'], 'and that is what happens')

    def test_r9_one_whose_files_are_all_there_is_not_put_though_the_record_does_not_know_them(self):
        project = self.small('mine', rendered=False)
        files = {name: (project / name).read_bytes() for name in optional.catalogue()['factory']['paths']}
        self.forget(project, 'factory')
        for name, text in files.items():
            (project / name).write_bytes(text)
        self.assertEqual(self.can(project)['put'], [])
        self.assertEqual(self.get('/plan', project=project, put='factory')['modules']['come'], [])

    def test_r9_one_that_lacks_files_is_completed_by_an_update_and_putting_it_would_do_nothing(self):
        project = self.small('part', rendered=False)
        (project / VERIFY).unlink()
        self.assertEqual(self.can(project), {'put': [], 'take': WITH, 'part': ['factory']})
        self.assertEqual(self.get('/plan', project=project, put='factory')['modules']['come'], [])
        self.forget(project, 'panel', record=False)
        self.assertEqual(self.can(project), {'put': [], 'take': LAST, 'part': ['factory', 'panel']}, 'nor where all of them were deleted')

    def test_r9_one_outside_of_the_list_is_put_and_taken_only_while_the_record_has_files_of_it(self):
        project = self.small('list', rendered=False)
        manifest = json.loads((project / MANIFEST).read_text())
        (project / MANIFEST).write_text(json.dumps(dict(manifest, modules=LEFT)))
        self.assertEqual(self.can(project), {'put': ['factory'], 'take': WITH, 'part': []})
        self.assertEqual(self.get('/plan', project=project, take='factory')['modules']['leave'], ['factory'])
        self.forget(project, 'factory')
        (project / VERIFY).write_text('of the project')
        self.assertEqual(self.can(project), {'put': ['factory'], 'take': [name for name in WITH if name != 'factory'], 'part': []}, 'its own file with that name is of no module')

    def test_r9_the_modules_are_those_of_the_release_that_is_asked_about(self):
        project, source = self.small('new', rendered=False), self.root / 'source'
        catalogue = json.loads((optional.ROOT / optional.CATALOGUE).read_text())
        catalogue['modules']['another'] = dict(catalogue['modules']['factory'], paths=['.agents/lib/another.py'])
        (source / optional.CATALOGUE).parent.mkdir(parents=True)
        (source / optional.CATALOGUE).write_text(json.dumps(catalogue))
        self.assertEqual(panel_modules.can(str(project), source)['put'], ['another'])
        manifest = json.loads((project / MANIFEST).read_text())
        (project / MANIFEST).write_text(json.dumps(dict(manifest, modules=['another'])))
        self.assertIn('factory', panel_modules.can(str(project), source)['put'])
        self.assertIsNone(panel_modules.can(str(project)), 'a list that this panel does not understand')

    def test_r9_nothing_is_said_of_a_project_whose_record_cannot_be_read(self):
        project = self.small('bad', rendered=False)
        path = project / inventory.INVENTORY
        whole = path.read_text()
        path.unlink()
        self.assertIsNone(panel_modules.can(str(project)))
        os.mkfifo(str(path))  # it would hold whoever reads it
        self.assertIsNone(panel_modules.can(str(project)))
        path.unlink()
        path.write_text('[]')
        self.assertIsNone(panel_modules.can(str(project)))
        self.assertIsNone(panel_modules.can(str(self.root)))
        path.unlink()
        path.parent.rename(self.root / 'outside')
        (self.root / 'outside' / path.name).write_text(whole)
        path.parent.symlink_to(self.root / 'outside')
        self.assertIsNone(panel_modules.can(str(project)), 'nothing is read outside of the project')
        path.parent.unlink()
        (self.root / 'outside').rename(path.parent)
        self.assertIsNotNone(panel_modules.can(str(project)))
        (project / MANIFEST).unlink()
        os.mkfifo(str(project / MANIFEST))
        self.assertIsNone(panel_modules.can(str(project)))

    def test_r9_what_needs_a_module_is_said_with_a_limit_and_long_names_are_cut(self):
        project = self.small('big', rendered=False)
        manifest = json.loads((project / MANIFEST).read_text())
        checks = [{'id': 'x' * 5000 if not at else 'check {}'.format(at), 'command': ['{affected:cargo}'] * 20} for at in range(8000)]
        (project / MANIFEST).write_text(json.dumps(dict(manifest, quality_checks=checks)))
        [drawn] = [one['needs']['pace'] for one in self.get('/modules')['projects'] if one['root'] == str(project)]
        self.assertEqual((len(drawn['by']), drawn['more'], drawn['by'][1]), (5, 7995, 'check 1: {affected:cargo}'), 'each check once')
        self.assertLess(len(json.dumps(drawn)), 1000)
        self.assertTrue(drawn['by'][0].endswith('…'))
        said = self.get('/plan', project=project, take='pace')
        self.assertEqual(said['modules']['needs'], [dict(drawn, module='pace')])


if __name__ == '__main__':
    main()
