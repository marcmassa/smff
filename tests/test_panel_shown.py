"""The person confirms what they saw, and nothing else is done (.agents/lib/panel_update.py): a plan runs nothing of a project until it
is asked for, and a file, or an update to undo, that is no longer as it was shown stays as it is."""
import json
import os
import threading
import time
from unittest import main, mock

from panel_support import picture
from panel_updates import FIRST, CHANGED, NEW, SETTINGS, UpdateTest

import git_state  # noqa: E402
import panel_actions  # noqa: E402

OURS, KEPT = 'docs/quality-checks.md', 'docs/factory.md'


class AskedTests(UpdateTest):
    """The plan of a project with generated files needs its own program, and so the person."""

    def told_of(self, project):
        said = self.get('/plan', project=project)
        return said['why'], said['plan'] is not None, said['clis'], said['edited']

    def test_r1_to_look_runs_nothing_of_a_project_and_what_would_run_is_shown_before(self):
        project = self.small('shop')
        (project / SETTINGS).write_text('{"model": "ours"}\n')
        path = project / FIRST
        path.write_text('#!/bin/bash\necho "$*" >> {}/times\n{}'.format(self.ran, path.read_text()))
        before = picture(project)
        for address in ('/plan', '/update', '/plan'):
            said = self.get(address, project=project)
        self.assertEqual((said['why'], said['plan'], said['clis'], said['edited']), (None, None, ['claude-code'], None))
        self.assertIn(CHANGED, self.paths(said['files']['change']), 'what needs no program of the project is there')
        self.no('name', 'update', project, release=said['release'], plan='x')
        ready = self.confirm('plan', project=str(project), release=said['release'])
        self.assertEqual((ready['runs'], ready['command'].split('bootstrap.sh ')[1]),
                         (True, 'update-plan {} --release={} --render --json'.format(project, said['release'])))
        self.assertEqual((self.times(), picture(project)), ([], before))
        self.accept(ready['code'])
        self.assertEqual((self.end(ready['code'])['state'], self.times()), ('pass', ['claude-code', '--check']))
        said = self.get('/plan', project=project)
        self.assertEqual((said['clis'], self.paths(said['edited'])), (['claude-code'], [SETTINGS]))
        self.assertRegex(said['plan'], '^[0-9a-f]{64}$')
        self.refused('name', dict(action='update', project=str(project), release=said['release'], plan='x'))
        self.updated(project)
        self.rest(self.server)
        told = [json.loads(line) for line in (project / '.git/smff/activity.jsonl').read_text().splitlines()]
        self.assertEqual([one['action'] for one in told if one['event'] == 'action finished'], ['update'], 'a plan changes nothing')

    def test_r4_a_project_with_nothing_generated_has_its_plan_at_once_and_it_is_the_one_that_is_applied(self):
        project = self.small('shop', rendered=False)
        path = project / FIRST
        path.write_text('#!/bin/bash\necho "$*" >> {}/times\n{}'.format(self.ran, path.read_text()))
        said = self.get('/plan', project=project)
        self.assertEqual((said['clis'], said['edited'], self.times()), ([], [], []))
        self.assertEqual(self.do('update', project, release=said['release'], plan=said['plan'])['state'], 'pass')

    def test_r4_one_request_asks_for_the_plans_of_several_and_one_that_hangs_stops_no_other(self):
        slow, one, two = self.small('slow'), self.small('one'), self.small('two')
        self.hang(slow, 'claude-code --check')
        with mock.patch.dict(panel_actions.ACTIONS, {'plan': panel_actions.ACTIONS['plan']._replace(minutes=0.05)}):
            codes = [self.confirm('plan', project=str(root), release=self.get('/plan', project=root)['release'])['code'] for root in (slow, one, two)]
        self.accept(*codes)
        self.assertEqual([self.end(code)['state'] for code in codes], ['limit', 'pass', 'pass'])
        self.assertFalse(self.running())
        self.assertEqual([self.told_of(root)[1] for root in (slow, one, two)], [False, True, True])

    def test_r4_a_plan_counts_only_for_the_project_as_it_was_and_until_something_is_done_in_it(self):
        project = self.small('shop')
        self.plan(project)
        self.assertEqual(self.told_of(project), (None, True, ['claude-code'], []))
        whole = (project / KEPT).read_bytes()
        self.edit(project, KEPT)
        self.assertEqual(self.told_of(project), (None, False, ['claude-code'], None))
        (project / KEPT).write_bytes(whole)
        ready = self.ready(project)
        (project / SETTINGS).write_text('{"model": "ours"}\n')  # nothing that is seen without its program
        self.accept(ready['code'])
        self.assertEqual(self.end(ready['code'])['why'], 'changed')
        self.assertEqual(self.told_of(project)[1], False, 'the next one is new')
        self.plan(project)
        with mock.patch.object(panel_actions.panel_run, 'MINUTES', 0):
            self.assertEqual(self.told_of(project)[1], False)

    def test_r4_a_plan_that_is_too_large_is_never_taken_for_a_whole_one(self):
        project = self.small('shop')
        release = self.get('/plan', project=project)['release']
        with mock.patch.object(panel_actions, 'OUTPUT', 5000):
            said = self.do('plan', project, release=release)
        self.assertEqual((said['state'], said['why'], self.told_of(project)[1]), ('fail', 'large', False))

    def test_r4_plans_that_nobody_waits_for_hold_up_neither_another_project_nor_a_difference(self):
        slow, good = self.small('slow'), self.small('good', rendered=False)
        self.edit(good, OURS)
        self.hang(slow, 'claude-code --check')
        for _ in range(12):
            threading.Thread(target=self.ask, args=('/plan?project=' + str(slow),), daemon=True).start()
        began = time.monotonic()
        self.assertIsNotNone(self.get('/plan', project=good)['plan'])
        self.assertIn('ours', self.get('/difference', project=good, file=OURS)['text'])
        self.assertLess(time.monotonic() - began, 6)
        self.assertFalse((self.ran / 'began').exists())


class SameTests(UpdateTest):
    def test_r19_an_update_that_had_said_its_result_when_its_time_was_over_was_done(self):
        for output, state in (('{"applied": "x"}\n', 'pass'), ('nothing was applied\n', 'limit')):
            said = {'state': 'limit', 'output': output}
            self.server.updates.ended('update', {'project': 'x'}, said)
            self.assertEqual(said['state'], state)

    def test_r7_text_that_was_written_after_the_difference_was_shown_is_not_replaced(self):
        project = self.small('shop', rendered=False)
        self.edit(project, OURS)
        there = self.get('/update', project=project)
        shown = self.get('/difference', project=project, file=OURS)['current']
        self.no('name', 'take', project, release=there['release'], file=OURS, current='0' * 64)
        self.no('request', 'take', project, release=there['release'], file=OURS)
        ready = self.confirm('take', project=str(project), release=there['release'], file=OURS, current=shown)
        self.edit(project, OURS, 'two hours of work\n')
        before = self.everything(project)
        self.accept(ready['code'])
        self.assertEqual((self.end(ready['code'])['state'], self.end(ready['code'])['why']), ('fail', 'changed'))
        self.same(project, before)
        self.assertEqual(self.take(project, OURS)['state'], 'pass')
        self.assertEqual((project / OURS).read_bytes(), (self.release / OURS).read_bytes())

    def test_r7_a_file_that_is_not_there_or_is_too_large_to_be_shown_is_taken_as_it_was_too(self):
        project = self.small('shop', rendered=False)
        for name, content in ((OURS, None), (KEPT, b'x' * 300000), ('docs/sdd.md', b'\0')):
            (project / name).unlink()
            if content:
                (project / name).write_bytes(content)
            self.get('/update', project=project)
            shown = self.get('/difference', project=project, file=name)
            self.assertEqual(len(shown['current']), 64 if content else len('absent'), shown['kind'])
            self.assertEqual(self.take(project, name)['state'], 'pass', name)

    def test_r6_what_was_accepted_after_the_confirmation_was_asked_is_not_undone(self):
        project = self.small('shop', rendered=False)
        self.edit(project, OURS)
        update = self.updated(project)['applied']
        last = self.get('/update', project=project)['last']
        self.assertEqual((last['id'], last['through'], last['accepted']), (update, update, []))
        undo = self.confirm('undo', project=str(project), update=update, through=update)
        self.assertEqual(self.take(project, OURS)['state'], 'pass')
        before = self.everything(project)
        self.accept(undo['code'])
        self.assertEqual((self.end(undo['code'])['state'], self.end(undo['code'])['why']), ('fail', 'changed'))
        self.same(project, before)
        last = self.get('/update', project=project)['last']
        self.assertEqual((last['id'], last['through'][:7], self.paths(last['accepted'])), (update, 'accept-', [OURS]))
        self.assertEqual(self.do('undo', project, update=update, through=last['through'])['state'], 'pass')

    def test_r6_a_file_whose_taking_was_cut_is_what_is_undone_and_not_all_the_update(self):
        project = self.small('shop', rendered=False)
        self.edit(project, OURS)
        update = self.updated(project)['applied']
        before = self.everything(project)
        self.take(project, OURS)
        cut = self.get('/update', project=project)['last']['through']
        path = project / '.harness/backups' / cut / 'journal.json'
        path.write_text(json.dumps(dict(json.loads(path.read_text()), state='started')))
        last = self.get('/update', project=project)['last']
        self.assertEqual((last['id'], last['through'], last['state'], self.paths(last['files'])), (cut, cut, 'started', [OURS]))
        self.assertEqual(self.do('undo', project, update=cut)['state'], 'pass')
        self.same(project, before)
        self.assertEqual(self.get('/update', project=project)['last']['id'], update)

    def test_r7_to_keep_a_file_is_offered_only_where_it_can_be_done(self):
        project = self.small('shop', rendered=False)
        (project / NEW).write_text('mine\n')
        self.edit(project, OURS)
        said = self.plan(project)
        self.assertEqual({one['path']: one['keep'] for one in said['files']['different']}, {NEW: False, OURS: True})
        self.no('name', 'keep', project, file=NEW)
        self.updated(project)
        self.assertEqual({one['path']: one['keep'] for one in self.get('/update', project=project)['different']}, {NEW: True, OURS: True})
        self.assertEqual(self.do('keep', project, file=NEW)['state'], 'pass')

    def test_r8_a_session_that_opened_after_the_confirmation_is_said_with_the_action(self):
        project = self.small('shop', rendered=False)
        ready = self.ready(project)
        self.assertEqual(ready['open'], [])
        os.makedirs(str(project / '.git/smff'), exist_ok=True)
        now = time.strftime(git_state.MOMENT, time.gmtime())
        (project / '.git/smff/activity.jsonl').write_text(json.dumps(
            {'v': 1, 'at': now, 'event': 'session started', 'agent': 'claude-code', 'session': 's1'}) + '\n')
        self.accept(ready['code'])
        self.assertEqual(self.end(ready['code'])['state'], 'pass')
        self.assertEqual([one['what'] for one in self.told(ready['code'])['open']], ['session'])


if __name__ == '__main__':
    main()
