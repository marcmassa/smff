"""A project that is newer than the main line of the checkout is not updated from the panel, whatever the page asks, and what repairs it goes on
working (.agents/lib/panel_update.py). And the notes that the panel gives with a plan."""
import json
import shutil
from unittest import main, mock

from panel_updates import CHANGED, UpdateTest

import optional  # noqa: E402
import panel_framework  # noqa: E402
import update  # noqa: E402

OURS, KEPT, TAKEN = 'docs/quality-checks.md', 'docs/factory.md', 'docs/telemetry.md'


class NewerTest(UpdateTest):
    def later(self, name='newer'):
        """A project from a branch that the main line does not have, in the list."""
        self.case.git('checkout', '-q', '-b', 'later')
        self.addCleanup(self.case.git, 'branch', '-q', '-D', 'later')
        self.addCleanup(self.case.git, 'checkout', '-q', '-f', 'main')
        self.edit(self.checkout, CHANGED, '\nof a later version\n')
        self.edit(self.checkout, OURS, '\nof a later version\n')
        self.case.commit('later')
        project = self.root / name
        update.build_release(self.checkout, project)
        self.case.git('checkout', '-q', 'main')
        self.added = getattr(self, 'added', []) + [project]
        self.listed(*self.added)
        return project

    def instead_of(self, project, newer):
        """The project becomes the newer one, in the same folder."""
        for path in list(project.iterdir()):
            shutil.rmtree(str(path)) if path.is_dir() and not path.is_symlink() else path.unlink()
        shutil.copytree(str(newer), str(project), symlinks=True, dirs_exist_ok=True)


class RefusedTests(NewerTest):
    def test_r4_the_server_gives_no_plan_of_a_newer_project_and_refuses_whatever_is_asked(self):
        newer = self.later()
        before = self.everything(newer)
        said = self.get('/plan', project=newer)
        self.assertEqual((said['why'], said['plan'], said['files']['change'], said['files']['gone']), ('ahead', None, [], []))
        release = self.get('/update', project=newer)['release']
        plan = update.plan_update(newer, release)['plan_digest']
        self.no('ahead', 'plan', newer, release=release)
        self.no('name', 'update', newer, release=release, plan=plan)
        self.server.updates.given['plan', str(newer)] = [plan]
        self.no('ahead', 'update', newer, release=release, plan=plan)
        self.same(newer, before)

    def test_r4_one_that_became_newer_after_the_yes_is_refused_when_its_turn_comes(self):
        newer = self.later()
        for action in ('update', 'plan'):
            project = self.small('shop-' + action, rendered=False)
            plan = self.plan(project)
            code = (self.ready(project, plan) if action == 'update' else self.confirm('plan', project=str(project), release=plan['release']))['code']
            self.instead_of(project, newer)
            before = self.everything(project)
            self.accept(code)
            self.assertEqual(self.end(code), {'state': 'refused', 'why': 'ahead', 'output': None})
            self.same(project, before)

    def test_r4_a_newer_project_does_not_stop_the_others(self):
        newer, project = self.later(), self.small('shop', rendered=False)
        self.assertEqual(self.get('/plan', project=newer)['why'], 'ahead')
        self.updated(project)

    def test_r6_r7_in_a_newer_project_taking_keeping_and_undoing_go_on(self):
        newer = self.later()
        for name in (KEPT, TAKEN):
            self.edit(newer, name)
        self.assertEqual(self.get('/plan', project=newer)['why'], 'ahead')
        before = self.everything(newer)
        self.assertEqual(self.paths(self.get('/update', project=newer)['different']), [KEPT, TAKEN])
        self.assertEqual(self.do('keep', newer, file=KEPT)['state'], 'pass')
        kept = self.everything(newer)
        self.assertEqual(self.take(newer, TAKEN)['state'], 'pass')
        self.assertNotEqual((newer / TAKEN).read_bytes(), before[TAKEN][1])
        last = self.get('/update', project=newer)['last']
        self.assertEqual(self.do('undo', newer, update=last['id'])['state'], 'pass')
        now = self.everything(newer)
        self.assertEqual({name for name in {*kept, *now} if kept.get(name) != now.get(name)} - {'.harness/activity.jsonl'}, set(), 'but for the line of the log')

    def test_r6_an_update_that_was_cut_in_a_newer_project_can_be_repaired(self):
        newer = self.later()
        release = self.get('/update', project=newer)['release']
        before = self.everything(newer)
        name = update.apply_update(newer, release, update.plan_update(newer, release)['plan_digest'])['id']
        path = newer / '.harness/backups' / name / 'journal.json'
        path.write_text(json.dumps(dict(json.loads(path.read_text()), state='started')))
        self.assertEqual(self.get('/update', project=newer)['last']['state'], 'started')
        self.assertEqual(self.do('undo', newer, update=name)['state'], 'pass')
        self.same(newer, before)


class HistoryTests(NewerTest):
    """A checkout without its whole history cannot say which one is newer."""

    def shallow(self):
        folder = self.root / 'shallow'
        self.case.git('clone', '-q', '--depth', '1', self.checkout.as_uri(), str(folder))
        self.server.projects.source = panel_framework.origin(folder)
        return folder

    def test_r4_without_the_whole_history_the_plan_says_that_nobody_knows_and_the_person_decides(self):
        project = self.small('shop', rendered=False)
        self.assertIs(self.plan(project)['unsure'], False)
        folder = self.shallow()
        self.assertIs(self.plan(project)['unsure'], True)
        state = self.server.projects.source.state(project)
        self.assertEqual((state['state'], state['behind'] > 0), ('not known', True), 'it is not said to be behind')
        self.case.git('fetch', '-q', '--unshallow', folder=folder)
        self.assertEqual((self.plan(project)['unsure'], self.server.projects.source.state(project)['state']), (False, 'behind'), 'its history came')

    def test_r4_and_it_can_be_updated_after_the_yes(self):
        project = self.small('shop', rendered=False)
        self.shallow()
        self.updated(project)
        said = self.plan(project)
        self.assertEqual((said['unsure'], self.server.projects.source.state(project)['state']), (False, 'current'), 'nothing is left to doubt')

    def test_r4_a_history_that_cannot_be_read_says_it_too(self):
        project = self.small('shop', rendered=False)
        with mock.patch.object(panel_framework.Origin, '_ahead', side_effect=ValueError('fatal: missing blob object')):
            self.assertIs(self.plan(project)['unsure'], True)


class NoteTests(NewerTest):
    def test_r20_an_update_that_takes_a_view_says_so_before_and_after_and_its_list_keeps_it(self):
        project = self.small('shop', rendered=False)
        path, names = project / '.agents/agentic.json', list(optional.catalogue())
        path.write_text(json.dumps(dict(json.loads(path.read_text()), modules=[name for name in names if name != 'measures'])))
        self.commit('a list from before the module was one', folder=project)
        [note] = self.plan(project)['notes']
        self.assertRegex(note, "^note: the module 'measures' leaves: .*twelve measures.* with --modules=" + ','.join(names) + '$')
        [drawn] = self.get('/modules')['projects']
        self.assertIn('measures', drawn['can']['put'], 'the drawing can keep it before the update')
        kept = self.get('/plan', project=project, put='measures')
        self.assertEqual((kept['modules']['list'], kept['notes'], [one for one in self.paths(kept['files']['gone']) if 'measures' in one]), (','.join(names), [], []))
        self.assertEqual(self.updated(project)['notes'], [note])

    def test_r5_the_plan_has_every_note_that_its_result_will_have(self):
        project = self.small('shop')
        path = project / '.agents/agentic.json'
        path.write_text(json.dumps(dict(json.loads(path.read_text()), target_clis=['claude-code', 'codex'])))
        record = project / '.harness/generated.json'
        said = json.loads(record.read_text())
        said['clis']['codex'] = {}  # as `clean` leaves it
        record.write_text(json.dumps(said))
        for plan in (self.get('/plan', project=project), self.plan(project)):
            [note] = plan['notes']
            self.assertIn('codex has nothing generated here', note)
        self.assertEqual(self.updated(project)['notes'], [note])

    def test_r7_what_is_taken_and_not_rendered_has_its_note_in_the_result(self):
        project = self.small('shop')
        self.edit(project, '.agents/commands/implement.md')
        self.updated(project)
        there = self.get('/update', project=project)
        code = self.confirm('take', project=str(project), release=there['release'], file='.agents/commands/implement.md', current=self.get(
            '/difference', project=project, file='.agents/commands/implement.md')['current'])['code']
        self.accept(code)
        self.end(code)
        [note] = self.told(code)['result']['notes']
        self.assertTrue(note.endswith('Run after this: cd {} && ./.agents/bootstrap.sh claude-code'.format(project)), note)


if __name__ == '__main__':
    main()
