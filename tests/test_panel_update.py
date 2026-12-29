"""Updating from the panel (.agents/lib/panel_update.py), with small projects: the plan of each one, applying it to one and to several,
what stops one and not the next, undoing, and the choice about each different file."""
import json
import os
import shutil
import subprocess
import time
from unittest import main, mock

from panel_support import ROOT, picture
from panel_updates import CHANGED, GONE, NEW, SETTINGS, UpdateTest

import panel  # noqa: E402
import panel_actions  # noqa: E402

OURS, KEPT = 'docs/quality-checks.md', 'docs/factory.md'


class PlanTests(UpdateTest):
    def test_the_cleaning_of_the_system_finds_nothing_old_in_what_the_tests_share(self):
        """macOS deletes each night what nobody has read in three days in the temporary folder: also in the middle of a suite."""
        for folder in (self.checkout, self.release, self.first_release, self.rendered):
            old = [str(path) for path in folder.rglob('*') if path.is_file() and path.stat().st_atime < time.time() - 86400]
            self.assertEqual(old[:3], [], len(old))

    def test_r4_the_plan_shows_what_changes_is_new_goes_is_different_and_was_edited(self):
        project = self.small('shop')
        self.edit(project, OURS)
        (project / SETTINGS).write_text('{"model": "ours"}\n')
        before = picture(project)
        said = self.plan(project)
        self.assertEqual({name: self.paths(items) for name, items in said['files'].items()}, {
            'change': ['.agents/adapters/claude-code/claude-settings.json.tmpl', CHANGED], 'new': [NEW], 'gone': [GONE], 'different': [OURS]})
        self.assertEqual(said['files']['different'], [{'path': OURS, 'shown': OURS, 'reason': 'changed locally', 'take': True, 'keep': True}])
        self.assertEqual((said['clis'], self.paths(said['edited'])), (['claude-code'], [SETTINGS]))
        self.assertEqual((said['commit'], said['release'].split('/')[-2]), (self.second, self.second))
        self.assertRegex(said['plan'], '^[0-9a-f]{64}$')
        self.assertEqual(picture(project), before, 'to look changes nothing')

    def test_r4_what_is_not_committed_on_the_main_line_does_not_travel(self):
        project = self.small('shop', rendered=False)
        first = self.plan(project)
        self.edit(self.checkout, CHANGED, 'not committed\n')
        (self.checkout / '.agents/reviews/loose.md').write_text('not committed\n')
        self.assertEqual(self.plan(project), first)
        self.case.git('reset', '-q', '--hard')
        (self.checkout / '.agents/reviews/loose.md').unlink()
        self.edit(self.checkout, CHANGED, 'third\n')
        third = self.case.commit('third')
        self.case.git('checkout', '-q', '-b', 'side')
        self.addCleanup(self.case.git, 'branch', '-q', '-D', 'side')
        self.addCleanup(self.case.git, 'checkout', '-q', '-f', 'main')
        (self.checkout / '.agents/reviews/loose.md').write_text('of another branch\n')
        self.edit(self.checkout, CHANGED, 'of another branch\n')
        self.case.commit('of another branch')
        self.assertEqual(self.plan(project)['commit'], third)
        self.updated(project)
        self.assertFalse((project / '.agents/reviews/loose.md').exists())
        self.assertTrue((project / CHANGED).read_text().endswith('new in SMFF\nthird\n'))

    def test_r4_a_project_without_a_plan_says_why(self):
        project = self.small('shop', rendered=False)
        self.listed(project, self.project, self.checkout)
        for folder, why in ((self.project, 'record'), (self.checkout, 'origin')):
            for address in ('/plan', '/update'):
                said = self.get(address, project=folder)
                self.assertEqual((said['why'], said.get('plan')), (why, None))
        self.assertEqual(self.get('/plan', project=self.project)['command'], 'bash {}/.agents/bootstrap.sh update-adopt {}'.format(ROOT, self.project))
        self.assertIsNone(self.get('/plan', project=self.checkout).get('command'))
        (project / '.harness/installed.json').write_text('{broken')
        self.assertEqual(self.get('/plan', project=project)['why'], 'plan')
        self.assertIn('not valid JSON', self.get('/plan', project=project)['said'])
        for address in ('/plan', '/update'):
            for name in (str(self.root), str(project) + '/', ''):
                self.assertIsNone(self.get(address, 404, project=name))
            self.assertEqual(self.ask(address)[0], 404)
            self.assertEqual(self.ask(address + '?project=' + str(project), secret=None)[0], 403)

    def test_r4_a_project_whose_folder_is_gone_has_a_way_out_that_works(self):
        project, gone = self.small('shop', rendered=False), self.small('gone', rendered=False)
        shutil.rmtree(str(gone))
        for address in ('/plan', '/update'):
            said = self.get(address, project=gone)
            self.assertEqual((said['why'], said['open']), ('folder', []))
        self.assertEqual(said['command'], 'bash {}/.agents/bootstrap.sh panel --remove {}'.format(ROOT, gone))
        subprocess.run(said['command'], shell=True, check=True, stdout=subprocess.PIPE)
        self.assertEqual([one['root'] for one in self.get('/data')['projects']], [str(project)])

    def test_r4_a_panel_that_was_not_opened_from_a_checkout_offers_no_update(self):
        project = self.small('shop', rendered=False)
        self.server.projects.source = False
        self.assertEqual([self.get(address, project=project)['why'] for address in ('/plan', '/update')], ['checkout'] * 2)
        self.no('name', 'update', project, release='x', plan='y')

    def test_r4_the_settings_the_attributes_and_the_hooks_of_a_project_run_nothing(self):
        project = self.small('shop')
        self.edit(project, OURS)
        planted = self.root / 'planted'
        trap = self.write('trap', '#!/bin/sh\ntouch {}\ncat\n'.format(planted), self.root)
        trap.chmod(0o755)
        for name in ('core.fsmonitor', 'core.sshCommand', 'core.pager', 'diff.external', 'filter.x.clean', 'filter.x.smudge', 'filter.x.process',
                     'diff.x.textconv', 'diff.x.command', 'core.editor', 'gpg.program'):
            self.git('config', name, trap, folder=project)
        (project / '.gitattributes').write_text('* filter=x diff=x\n')
        (project / '.git/hooks').mkdir(exist_ok=True)
        for name in ('post-checkout', 'pre-commit', 'post-index-change', 'reference-transaction'):
            (project / '.git/hooks' / name).symlink_to(trap)
        self.plan(project)
        self.get('/update', project=project)
        self.assertIn('ours', self.get('/difference', project=project, file=OURS)['text'])
        self.updated(project)
        self.assertFalse(planted.exists())

    def test_r4_what_is_no_file_or_is_huge_holds_nothing(self):
        for name, make in (('.agents/agentic.json', os.mkfifo), ('.harness/generated.json', os.mkfifo), (CHANGED, os.mkfifo),
                           (OURS, lambda path: open(path, "w").close() or os.truncate(path, 20000001))):
            project = self.small('shop-' + name.replace('/', '-'))
            (project / name).unlink()
            make(str(project / name))
            began = time.monotonic()
            for address in ('/plan', '/update'):
                self.get(address, project=project)
            self.assertLess(time.monotonic() - began, 10, name)


class ApplyTests(UpdateTest):
    def test_r2_r5_r6_one_project_from_its_plan_to_undoing_it_with_every_byte(self):
        project = self.small('shop')
        self.edit(project, OURS)
        (project / SETTINGS).write_text('{"model": "ours"}\n')
        before, head = self.everything(project), self.git('rev-parse', 'HEAD', folder=project)
        plan = self.plan(project)
        ready = self.ready(project, plan)
        self.assertEqual(ready['command'], 'bash {}/.agents/bootstrap.sh update-apply {} --release={} --plan={} --render'.format(
            panel_actions.HERE, project, plan['release'], plan['plan']))
        self.assertEqual((ready['runs'], ready['text']), (True, ''), 'the page says that it runs the program of the project')
        self.same(project, before)
        self.accept(ready['code'])
        said = self.end(ready['code'])
        self.assertEqual((said['state'], said['why']), ('pass', None), said)
        said = self.told(ready['code'])['result']
        self.assertEqual((said['changed'], said['conflicts'], said['rendered']['replaced']), (4, [OURS], [SETTINGS]))
        self.assertEqual(said['version']['accepted'], True)
        self.assertIn('installed: ', said['version']['said'])
        self.assertIn('Read(./NEW.md)', (project / SETTINGS).read_text())
        self.assertEqual(self.git('rev-parse', 'HEAD', folder=project), head, 'nothing is committed')
        self.assertIn(CHANGED, self.git('status', '--porcelain', folder=project))
        there = self.get('/update', project=project)
        self.assertEqual((there['last']['id'], there['last']['state'], self.paths(there['last']['files']), self.paths(there['different'])),
                         (said['applied'], 'complete', sorted([GONE, NEW, CHANGED, '.agents/adapters/claude-code/claude-settings.json.tmpl']), [OURS]))
        self.assertIn(SETTINGS, self.paths(there['last']['generated']))
        undo = self.confirm('undo', project=str(project), update=there['last']['id'], through=there['last']['through'])
        self.assertEqual((undo['runs'], undo['command'].split(' update-restore ')[1]), (False, '{0} --id={1} --through={1}'.format(project, said['applied'])))
        self.accept(undo['code'])
        self.assertEqual(self.end(undo['code'])['state'], 'pass')
        self.same(project, before)
        self.assertIsNone(self.get('/update', project=project)['last'])

    def test_r4_several_one_after_another_and_neither_a_failure_nor_a_change_stops_the_next(self):
        names = ('first', 'changed', 'fails', 'busy', 'last')
        projects = {name: self.small(name) for name in names}
        self.instead(projects['fails'], 'claude-code', 'echo "it cannot render"; exit 1')
        codes = {name: self.ready(projects[name])['code'] for name in names}
        self.edit(projects['changed'], CHANGED)
        before = {name: self.everything(projects[name]) for name in names}
        turn = panel_actions.panel_run.take(str(projects['busy']), panel_actions.panel_run.place(str(projects['busy'])), 'x', 1)
        self.accept(*codes.values())
        found = {name: self.end(codes[name]) for name in names}
        os.close(turn)
        self.assertEqual({name: (said['state'], said['why']) for name, said in found.items()}, {
            'first': ('pass', None), 'changed': ('fail', 'changed'), 'fails': ('fail', None), 'busy': ('refused', 'busy'), 'last': ('pass', None)})
        self.assertIn('it cannot render', found['fails']['output'])
        self.assertIn('the project is as it was', found['fails']['output'])
        for name in ('changed', 'fails', 'busy'):
            self.same(projects[name], before[name])
        for name in ('first', 'last'):
            self.assertEqual((projects[name] / CHANGED).read_bytes(), (self.release / CHANGED).read_bytes())
            self.do('undo', projects[name], update=self.get('/update', project=projects[name])['last']['id'])
            self.same(projects[name], before[name])

    def test_r4_when_main_moves_the_page_asks_for_the_new_plan(self):
        one, two = self.small('one', rendered=False), self.small('two', rendered=False)
        old, code = self.plan(one), self.ready(two)['code']
        before = self.everything(two)
        self.edit(self.checkout, CHANGED, 'later\n')
        self.case.commit('third')
        self.no('moved', 'update', one, release=old['release'], plan=old['plan'])
        self.accept(code)
        self.assertEqual(self.end(code), {'state': 'refused', 'why': 'moved', 'output': None})
        self.same(two, before)
        new = self.plan(one)
        self.assertNotEqual((new['commit'], new['plan']), (old['commit'], old['plan']))
        self.no('name', 'update', one, release=old['release'], plan=old['plan'])
        self.updated(one)
        self.assertIn('later', (one / CHANGED).read_text())

    def test_r3_only_the_last_plan_that_the_page_was_given_for_that_project(self):
        one, two = self.small('one', rendered=False), self.small('two', rendered=False)
        self.edit(two, CHANGED)
        plan, other = self.plan(one), self.plan(two)
        self.no('name', 'update', one, release=plan['release'], plan=other['plan'])
        self.no('name', 'update', one, release=str(self.root), plan=plan['plan'])
        self.no('name', 'undo', one, update='0.1.0-x', through='0.1.0-x')
        self.no('name', 'take', one, release=plan['release'], file=CHANGED, current='absent')
        self.no('name', 'keep', one, file=CHANGED)

    def test_r4_a_release_that_somebody_altered_is_made_again_before_it_is_used(self):
        project = self.small('shop', rendered=False)
        whole = (self.release / CHANGED).read_bytes()
        code = self.ready(project)['code']
        with open(str(self.release / CHANGED), 'a') as file:
            file.write('altered\n')
        self.accept(code)
        self.assertEqual(self.end(code)['state'], 'pass')
        self.assertEqual((project / CHANGED).read_bytes(), whole)

    def test_r4_an_update_whose_time_is_over_returns_the_project_and_the_next_goes_on(self):
        short = panel_actions.ACTIONS['update']._replace(minutes=0.1)
        for when in ('claude-code', 'version'):
            project, then = self.small('shop-' + when), self.small('then-' + when)
            self.hang(project, when)
            before = self.everything(project)
            with mock.patch.dict(panel_actions.ACTIONS, {'update': short}):
                code = self.ready(project)['code']
            after = self.ready(then)['code']
            self.accept(code, after)
            self.assertEqual((self.end(after)['state'], self.end(code)['state']), ('pass', 'limit'))
            self.assertTrue((self.ran / 'began').exists(), 'it was in the middle')
            self.assertIn('the project is as it was', self.end(code)['output'])
            self.assertFalse(self.running())
            self.same(project, before)
            (self.ran / 'began').unlink()

    def test_r5_a_version_that_does_not_accept_the_project_is_said(self):
        project = self.small('shop', rendered=False)
        self.instead(project, 'version', 'printf "no\\033[31m\\n"; exit 1')
        self.assertEqual(self.updated(project)['version'], {'accepted': False, 'said': 'no\u241b[31m'})


class ChoiceTests(UpdateTest):
    def test_r6_r7_one_is_taken_and_one_is_kept_and_undoing_leaves_the_kept_one(self):
        project = self.small('shop')
        for name in (OURS, KEPT, 'docs/sdd.md'):
            self.edit(project, name)
        before = self.everything(project)
        update = self.updated(project)['applied']
        there = self.get('/update', project=project)
        self.assertEqual(self.paths(there['different']), [KEPT, OURS, CHANGED])
        shown = self.get('/difference', project=project, file=OURS)['current']
        ready = self.confirm('take', project=str(project), release=there['release'], file=OURS, current=shown)
        self.assertTrue(ready['command'].endswith(' update-accept {} --release={} --current={} -- {}'.format(project, there['release'], shown, OURS)))
        self.accept(ready['code'])
        self.assertEqual(self.end(ready['code'])['state'], 'pass')
        self.assertEqual((project / OURS).read_bytes(), (self.release / OURS).read_bytes())
        self.assertEqual(self.do('keep', project, file=KEPT)['state'], 'pass')
        there = self.get('/update', project=project)
        self.assertEqual((self.paths(there['different']), there['last']['id'], len(there['last']['accepted'])), ([CHANGED], update, 1))
        self.assertEqual(self.paths(self.plan(project)['files']['different']), [CHANGED], 'without a choice it appears again')
        self.assertEqual(self.do('undo', project, update=update, through=there['last']['through'])['state'], 'pass')
        now = self.everything(project)
        self.assertEqual({name for name in {*before, *now} if before.get(name) != now.get(name)}, {'.harness/installed.json'})
        self.assertNotIn(KEPT, self.paths(self.plan(project)['files']['different']), 'it is kept for good')

    def test_r6_a_file_edited_after_the_update_stops_undoing_and_is_named(self):
        project = self.small('shop')
        update = self.updated(project)['applied']
        self.get('/update', project=project)
        self.edit(project, CHANGED)
        before = self.everything(project)
        said = self.do('undo', project, update=update)
        self.assertEqual(said['state'], 'fail')
        self.assertIn('edited after the update, restore would overwrite: ' + CHANGED, said['output'])
        self.same(project, before)

    def test_r7_what_smff_no_longer_has_can_be_kept_and_not_taken(self):
        project = self.small('shop', rendered=False)
        self.edit(project, GONE)
        said = self.plan(project)
        self.assertEqual([(one['path'], one['take']) for one in said['files']['different']], [(GONE, False)])
        self.no('name', 'take', project, release=said['release'], file=GONE, current=self.get('/difference', project=project, file=GONE)['current'])
        self.assertEqual(self.do('keep', project, file=GONE)['state'], 'pass')

    def test_r6_what_was_only_accepted_can_be_undone(self):
        project = self.small('shop', rendered=False)
        self.edit(project, OURS)
        before = self.everything(project)
        self.assertEqual(self.take(project, OURS)['state'], 'pass')
        last = self.get('/update', project=project)['last']
        self.assertEqual((last['id'][:7], last['accepted'], self.do('undo', project, update=last['id'])['state']), ('accept-', [], 'pass'))
        self.same(project, before)


class TerminalTests(UpdateTest):
    def test_r2_the_command_that_is_shown_does_the_same_in_a_terminal_also_when_the_panel_closed(self):
        project = self.small('shop')
        command = self.ready(project)['command']
        self.rest(self.server)
        done = subprocess.run(['bash', '-c', command], stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=str(self.root))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual((project / CHANGED).read_bytes(), (self.release / CHANGED).read_bytes())
        self.assertIsInstance(self.server, panel.Server)


if __name__ == '__main__':
    main()
