"""Changing the modules of a project from the panel (.agents/lib/panel_update.py), with small projects: the plan of the change, what cannot
leave, the confirmation of one list only, and its undoing."""
import json
import os
from unittest import main, mock

from panel_page import PageTest, said, under
from panel_support import picture
from panel_updates import CHANGED, NEW, UpdateTest
from test_panel_button import SERVED

import optional  # noqa: E402
import panel_modules  # noqa: E402

VERIFY, FIX, MANIFEST = '.agents/lib/verify.py', '.agents/commands/fix.md', optional.MANIFEST
NAMES = list(optional.catalogue())
LEFT = [name for name in NAMES if name != 'factory']


class PutTest(UpdateTest):
    def list_of(self, project):
        return json.loads((project / MANIFEST).read_text()).get('modules')

    def wanted(self, project, **change):
        """The plan of a change, completed where a program of the project has to say it."""
        said = self.get('/plan', project=project, **change)
        if said['why'] is None and said['plan'] is None:
            self.assertEqual(self.do('modules-plan', project, release=said['release'], modules=said['modules']['list'])['state'], 'pass')
            said = self.get('/plan', project=project, **change)
        self.assertEqual((said['why'], said['plan'] is None), (None, False), said)
        return said

    def put(self, project, **change):
        plan = self.wanted(project, **change)
        code = self.confirm('modules', project=str(project), release=plan['release'], modules=plan['modules']['list'], plan=plan['plan'])['code']
        self.accept(code)
        said = self.end(code)
        self.assertEqual(said['state'], 'pass', said)
        return self.told(code)['result']


class ChangeTests(PutTest):
    def test_r9_the_plan_says_which_modules_come_and_leave_with_their_files_and_changes_nothing(self):
        project = self.small('shop')
        before = picture(project)
        said = self.wanted(project, take='factory')
        found = said['modules']
        self.assertEqual((found['list'], found['come'], found['leave'], found['commands']), (','.join(LEFT), [], ['factory'], {'add': [], 'take': ['fix'], 'kept': []}))
        self.assertEqual((list(found['about']), found['can']), (NAMES, {'put': [], 'take': [name for name in NAMES if name != 'program'], 'part': []}),
                         'a project without a list has them all, and `program` has no file to take')
        self.assertEqual(found['about']['factory'], {name: optional.catalogue()['factory'][name] for name in ('purpose', 'commands')})
        self.assertLessEqual({VERIFY, FIX}, set(self.paths(said['files']['gone'])))
        self.assertIn(MANIFEST, self.paths(said['files']['change']))
        self.assertEqual(found['also'], 4, 'what the update brings besides, as the two files that change, the new one and the one that goes')
        self.assertEqual(picture(project), before)
        self.assertNotIn('modules', self.get('/plan', project=project), 'an update has none')

    def test_r9_taking_one_and_putting_it_back_each_undone_with_the_list_and_every_byte(self):
        project = self.small('shop')
        first = self.everything(project)
        result = self.put(project, take='factory')
        self.assertEqual((result['modules']['leave'], result['version']['accepted']), (['factory'], True))
        self.assertEqual((self.list_of(project), (project / VERIFY).exists()), (LEFT, False))
        last = self.get('/update', project=project)['last']
        self.assertEqual(last['modules'], {'come': [], 'leave': ['factory']})
        second = self.everything(project)
        self.assertEqual(self.put(project, put='factory')['modules']['come'], ['factory'])
        self.assertEqual((sorted(self.list_of(project)), (project / VERIFY).exists()), (sorted(NAMES), True))
        for there in (second, first):
            last = self.get('/update', project=project)['last']
            self.assertEqual(self.do('undo', project, update=last['id'], through=last['through'])['state'], 'pass')
            self.same(project, there)

    def test_r20_the_measures_are_taken_and_put_back_alone_with_every_file_and_undone(self):
        project = self.small('shop', rendered=False)
        paths = [project / path for path in optional.catalogue()['measures']['paths']]
        first = self.everything(project)
        self.assertEqual(self.put(project, take='measures')['modules']['leave'], ['measures'])
        self.assertEqual((self.list_of(project), [path for path in paths if path.exists()]), ([name for name in NAMES if name != 'measures'], []))
        self.assertTrue((project / '.agents/lib/panel.py').is_file())
        self.assertEqual(self.put(project, put='measures')['modules']['come'], ['measures'])
        self.assertEqual((sorted(self.list_of(project)), [path for path in paths if not path.is_file()]), (sorted(NAMES), []))
        for _ in range(2):
            last = self.get('/update', project=project)['last']
            self.assertEqual(self.do('undo', project, update=last['id'], through=last['through'])['state'], 'pass')
        self.same(project, first)

    def test_r20_a_module_brings_what_it_needs_and_takes_with_it_what_needs_it(self):
        project = self.small('shop', rendered=False)
        manifest = json.loads((project / MANIFEST).read_text())
        gone = ['panel', 'measures', 'create']
        rest = [name for name in NAMES if name not in gone]
        found = self.get('/plan', project=project, take='panel')
        self.assertEqual((found['why'], found['modules']['list'], found['modules']['leave']), (None, ','.join(rest), gone))
        (project / MANIFEST).write_text(json.dumps(dict(manifest, modules=rest)))
        for name, list_ in (('measures', [name for name in NAMES if name != 'create']), ('create', [name for name in NAMES if name != 'measures'])):
            self.assertEqual(self.get('/plan', project=project, put=name)['modules']['list'], ','.join(list_))
        self.assertEqual(self.get('/plan', project=project, put='measures', take='panel')['modules']['list'], ','.join(rest), 'nor one without the other')

    def test_r9_two_projects_with_other_modules_get_each_its_own_list(self):
        shop, clinic = self.small('shop', rendered=False), self.small('clinic', rendered=False)
        manifest = json.loads((clinic / MANIFEST).read_text())
        (clinic / MANIFEST).write_text(json.dumps(dict(manifest, modules=['insight', 'fleet']), indent=2))
        found = [self.get('/plan', project=one, put='factory')['modules'] for one in (shop, clinic)]
        self.assertEqual([(one['list'], one['come']) for one in found], [(','.join(NAMES), []), ('factory,insight,fleet', ['factory'])])

    def test_r9_what_a_setting_needs_is_refused_in_the_plan_with_its_name(self):
        project = self.small('shop', rendered=False)
        manifest = json.loads((project / MANIFEST).read_text())
        (project / MANIFEST).write_text(json.dumps(dict(manifest, activity={'enabled': True})))
        self.assertIn('activity.enabled', optional.needs(project, 'insight'))
        said = self.get('/plan', project=project, take='insight')
        self.assertEqual((said['why'], said['plan'], said['modules']['needs']), ('needs', None, [{'module': 'insight', 'by': optional.needs(project, 'insight'), 'more': 0}]))
        self.no('name', 'modules', project, release=said['release'], modules='none', plan='a' * 64)
        shown = {one['root']: one['needs'] for one in self.get('/modules')['projects']}
        self.assertEqual(shown[str(project)], {'insight': {'by': optional.needs(project, 'insight'), 'more': 0}}, 'and the drawing knows it before')

    def test_r9_the_name_of_a_check_is_shown_with_what_is_not_seen_in_it(self):
        project = self.small('shop', rendered=False)
        manifest = json.loads((project / MANIFEST).read_text())
        (project / MANIFEST).write_text(json.dumps(dict(manifest, quality_checks=[{'id': 'unit\u202e', 'command': ['{affected:cargo}']}])))
        said = ['unit<U+202E>: {affected:cargo}']
        self.assertEqual(self.get('/plan', project=project, take='pace')['modules']['needs'], [{'module': 'pace', 'by': said, 'more': 0}])
        self.assertEqual({one['root']: one['needs'] for one in self.get('/modules')['projects']}[str(project)]['pace']['by'], said)

    def test_r9_looking_at_a_change_of_modules_leaves_what_can_be_done_with_each_different_file(self):
        project = self.small('shop', rendered=False)
        self.edit(project, VERIFY)
        self.get('/update', project=project)
        self.get('/plan', project=project, take='factory')
        self.assertEqual(self.server.updates.given[('take', str(project))], [VERIFY], 'where the module leaves there is no file to take')

    def test_r9_what_a_setting_needs_and_the_project_never_had_is_not_said_of_taking_it(self):
        project = self.small('shop', rendered=False)
        manifest = json.loads((project / MANIFEST).read_text())
        (project / MANIFEST).write_text(json.dumps(dict(manifest, activity={'enabled': True}, modules=[name for name in NAMES if name != 'insight'])))
        self.assertEqual(self.get('/plan', project=project, take='insight')['modules']['needs'], [], 'nothing would leave')

    def test_r9_a_check_that_needs_a_module_or_a_damaged_manifest_hides_no_other_project(self):
        shop, clinic = self.small('shop', rendered=False), self.small('clinic', rendered=False)
        manifest = json.loads((shop / MANIFEST).read_text())
        (shop / MANIFEST).write_text(json.dumps(dict(manifest, quality_checks=[{'id': 'unit', 'command': ['cargo', 'test', '{affected:cargo}']}])))
        self.assertEqual(self.get('/plan', project=shop, take='pace')['modules']['needs'], [{'module': 'pace', 'by': ['unit: {affected:cargo}'], 'more': 0}])
        (clinic / MANIFEST).write_text('{broken')
        shown = {one['root']: one['needs'] for one in self.get('/modules')['projects']}
        self.assertEqual((shown[str(shop)]['pace']['by'], shown[str(clinic)]), (['unit: {affected:cargo}'], {}))
        self.assertEqual(self.get('/plan', project=clinic, take='fleet')['why'], 'plan')
        (clinic / MANIFEST).unlink()
        os.mkfifo(str(clinic / MANIFEST))  # it would hold whoever reads it
        self.assertEqual(panel_modules.needed(str(clinic)), {})
        (clinic / MANIFEST).unlink()
        (self.root / 'outside.json').write_text(json.dumps({'activity': {'enabled': True}}))
        (clinic / MANIFEST).symlink_to(self.root / 'outside.json')
        self.assertEqual(panel_modules.needed(str(clinic)), {}, 'nothing is read outside of the project')

    def test_r9_a_name_that_is_no_module_and_a_project_that_cannot_change_say_why(self):
        project = self.small('shop', rendered=False)
        self.listed(project, self.project, self.checkout)
        for given in ({'put': 'nothing'}, {'take': '--x'}):
            said = self.get('/plan', project=project, **given)
            self.assertEqual((said['why'], said['plan']), ('plan', None))
        self.assertEqual([self.get('/plan', project=one, put='team')['why'] for one in (self.project, self.checkout)], ['record', 'origin'])


class GivenTests(PutTest):
    """Only the list that the page was shown, with the plan of that list."""

    def test_r9_no_list_that_was_not_shown_and_no_plan_of_another(self):
        project = self.small('shop', rendered=False)
        update = self.plan(project)
        given = dict(release=update['release'], plan=update['plan'])
        self.no('name', 'modules', project, modules=','.join(LEFT), **given)
        plan = self.wanted(project, take='factory')
        self.assertNotEqual(plan['plan'], update['plan'])
        for modules, digest in (('none', plan['plan']), (plan['modules']['list'], update['plan']), (plan['modules']['list'] + ',--render', plan['plan'])):
            self.no('name', 'modules', project, release=plan['release'], modules=modules, plan=digest)
        self.no('name', 'update', project, release=plan['release'], plan=plan['plan'])
        ready = self.confirm('modules', project=str(project), release=plan['release'], modules=plan['modules']['list'], plan=plan['plan'])
        self.assertIn('--modules=' + plan['modules']['list'], ready['command'])
        self.assertTrue(ready['runs'])
        self.wanted(project, take='team')
        self.wanted(project, take='pace')
        self.no('other', 'modules', project, release=plan['release'], modules=plan['modules']['list'], plan=plan['plan'])
        self.no('name', 'modules', project, release=plan['release'], modules='none', plan=plan['plan'])

    def test_r9_a_plan_that_was_completed_is_of_its_list_and_of_no_other(self):
        project = self.small('shop')
        self.wanted(project, take='factory')
        self.assertIsNone(self.get('/plan', project=project)['plan'])
        self.assertIsNone(self.get('/plan', project=project, take='team')['plan'])
        self.assertIsNotNone(self.get('/plan', project=project, take='factory')['plan'])

    def test_r9_completing_a_plan_is_no_change_of_the_project(self):
        project = self.small('shop')
        with mock.patch.object(self.server.projects, 'changed') as changed:
            self.wanted(project, take='factory')
        changed.assert_not_called()

    def test_r9_a_project_that_changed_after_its_plan_is_left_as_it_is(self):
        project = self.small('shop', rendered=False)
        plan = self.wanted(project, take='factory')
        code = self.confirm('modules', project=str(project), release=plan['release'], modules=plan['modules']['list'], plan=plan['plan'])['code']
        self.edit(project, CHANGED)
        before = self.everything(project)
        self.accept(code)
        said = self.end(code)
        self.assertEqual((said['state'], said['why']), ('fail', 'changed'))
        self.same(project, before)
        self.assertFalse((project / NEW).exists())

    def test_r9_a_newer_project_is_refused_for_its_modules_too(self):
        project = self.small('shop', rendered=False)
        plan = self.wanted(project, take='factory')
        given = dict(release=plan['release'], modules=plan['modules']['list'])
        origin = self.server.projects.origin()
        with mock.patch.object(type(origin), 'state', return_value={'newer': True}):
            self.no('ahead', 'modules', project, plan=plan['plan'], **given)
            self.assertEqual(self.get('/plan', project=project, take='insight')['why'], 'ahead', 'before what its settings need')
            self.no('ahead', 'modules-plan', project, **given)
        self.wanted(project, take='factory')
        with mock.patch('panel_update.open_in', return_value=[{'what': 'verification', 'who': None, 'since': None, 'why': None}]):
            self.no('verification', 'modules', project, plan=self.get('/plan', project=project, take='factory')['plan'], **given)


class DrawingTests(PutTest, PageTest):
    OWN = SERVED

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        PageTest.setUpClass.__func__(cls)

    def press(self, script, **more):
        return self.run_page(script, dict(more, now=0, address='http://' + self.server.address, hash='#{}/modules'.format(self.server.secret)))

    def test_r9_from_the_drawing_of_two_projects_to_undoing_each_with_every_byte(self):
        shop, clinic = self.small('shop'), self.small('clinic', rendered=False)
        manifest = json.loads((clinic / MANIFEST).read_text())
        (clinic / MANIFEST).write_text(json.dumps(dict(manifest, modules=LEFT), indent=2))
        before, still = [self.everything(one) for one in (shop, clinic)], [picture(one) for one in (shop, clinic)]
        plan, sent = self.press('''await push('modules-pick', { id: 'team' }, 'view'); await push('modules-change', { kind: 'take' }, 'view'); const plan = await push('act-plan');
          await push('act-send'); await push('act-update'); end([plan, sent]);''')
        self.assertIn('1 module goes away: team', said(plan))
        self.assertEqual([one.get('action', 'run') for one in sent], ['modules-plan', 'modules-plan', 'run', 'modules', 'modules'], 'the last press only asks')
        self.assertEqual([picture(one) for one in (shop, clinic)], still, 'nothing changed until now')
        result, sent = self.press('''await push('modules-pick', { id: 'team' }, 'view'); await push('modules-change', { kind: 'take' }, 'view'); await push('act-update'); await push('act-send');
          end([await push('act-project', { root: input.shop }, 'act', '2 of 2'), sent]);''', shop=str(shop))
        self.assertEqual({one['project']: one['modules'] for one in sent if one.get('action') == 'modules'}, {
            str(shop): ','.join(name for name in NAMES if name != 'team'), str(clinic): ','.join(name for name in LEFT if name != 'team')}, 'each one its own list')
        self.assertEqual([said(one).count('accepts its version') for one in under(result, name='part')], [1, 1])
        self.assertEqual([self.list_of(one) for one in (shop, clinic)], [[name for name in NAMES if name != 'team'], [name for name in LEFT if name != 'team']])
        for one, there in ((shop, before[0]), (clinic, before[1])):
            undo = self.press('''await push('act-all', {}, 'bar'); await push('act-project', { root: input.root }); await push('act-undo'); const undo = await push('act-send'); await push('act-project'); end(undo);''', root=str(one))
            self.assertIn('Undoing brings back: team', said(undo))
            self.same(one, there)


if __name__ == '__main__':
    main()
