"""Approving a spec and starting its feature from the panel (.agents/lib/panel_decide.py), with the real commands of a small project: only
the text that a person read, with their name and their answers, and what stops it."""
import json
import time
from unittest import main, mock

from panel_decisions import ANSWERS, DESIGN, REQUIREMENTS, SPEC, TASKS, DecideTest

import approval  # noqa: E402
import panel_list  # noqa: E402

TEAM = '.agents/team-policy.json'


class ReadTests(DecideTest):
    def test_r10_emoji_do_not_hide_the_warning_for_invisible_or_directional_text(self):
        emoji = '⚙️ 👩‍💻 1️⃣ 🏳️‍🌈'
        for extra, count in (('', 0), ('一\u3000二 5\u2009000\u2003x', 0), ('a\ufe0fb\u202ec\u200b\U000e0041', 4)):
            with self.subTest(count=count):
                self.texts_of(self.shop, requirements=REQUIREMENTS + emoji, design=DESIGN + emoji + extra)
                self.assertEqual(self.look()['decision']['hidden'], count)

    def test_r10_the_page_gets_the_digest_of_the_texts_that_it_draws_and_a_name_to_propose(self):
        said = self.look()
        found = said['decision']
        self.assertEqual(said['texts']['design'], DESIGN)
        self.assertEqual((found['can'], found['why'], found['status'], found['approval']), ('approve', None, 'spec_ready', None))
        self.assertEqual(found['digest'], approval.digest_from_spec_dir(self.shop / SPEC))
        self.assertEqual((found['name'], found['hidden']), ('Ana Pérez', 0))

    def test_r10_what_is_not_seen_in_the_texts_is_counted(self):
        self.texts_of(self.shop, requirements=REQUIREMENTS + 'a\u200bb\u202ec\U000e0041\r\n\tend\n', design=DESIGN + '\x1b[8m')
        self.assertEqual(self.look()['decision']['hidden'], 4)


class ApproveTests(DecideTest):
    def test_r10_the_approval_has_the_name_the_day_the_digest_and_the_answers_and_the_feature_waits_to_begin(self):
        before, given = self.of(), self.given()
        first = self.everything(self.shop)
        ready = self.confirm('approve', **given)
        self.same(self.shop, first)
        self.assertIn('--spec-digest=' + given['digest'], ready['command'])
        self.assertIn(str(self.shop / '.agents/bootstrap.sh'), ready['command'], 'the project approves with its own SMFF')
        self.assertTrue(ready['runs'])
        self.accept(ready['code'])
        self.assertEqual(self.end(ready['code'])['state'], 'pass')
        found = self.of()
        said = found.pop('spec_approval')
        self.assertEqual(found, before, 'it is approved, and nothing else')
        day = time.strftime('%Y-%m-%d')
        self.assertEqual((said['reviewer'], said['spec_digest'], said['evidence_ref'], said['assurance']), (
            'Ana Pérez', given['digest'], 'panel, {}: requirements and design read to the end; Q1: as proposed; Q2: Only its owner, after a day'.format(day), 'declared-unmanaged-no-roles'))
        now = self.look()['decision']
        self.assertEqual((now['can'], now['approval']), ('start', {'by': 'Ana Pérez', 'stands': True}))
        self.assertEqual({name for name, one in self.everything(self.shop).items() if one != first.get(name)} - {'.git/smff'}, {'feature_list.json'} | {
            name for name in self.everything(self.shop) if name.startswith('progress/work')})

    def test_r19_its_line_in_the_log_has_no_text_of_the_person(self):
        self.approved(reviewer='Ana Secret')
        limit = time.time() + 10
        while not self.lines('action finished') and time.time() < limit:
            time.sleep(0.05)
        [one] = self.lines('action finished')
        self.assertEqual((one['action'], one['result'], one['feature']), ('approve', 'pass', 'F-1'))
        self.assertEqual(len(self.lines('approval recorded')), 1)
        text = (self.shop / '.git/smff/activity.jsonl').read_text()
        for word in ('Secret', 'owner', 'proposed'):
            self.assertNotIn(word, text)

    def test_r10_the_name_is_kept_for_the_next_time_and_the_list_of_projects_stays(self):
        listed = panel_list.projects(self.shop)
        self.approved(reviewer='  Marta \n Ruiz ')
        self.assertEqual(self.of()['spec_approval']['reviewer'], 'Marta Ruiz')
        self.assertEqual((panel_list.name(), panel_list.projects(self.shop)), ('Marta Ruiz', listed))
        self.texts_of(self.shop, requirements=REQUIREMENTS + 'more\n')
        self.assertEqual(self.look()['decision']['name'], 'Marta Ruiz')

    def test_r10_a_name_is_kept_only_when_something_was_approved(self):
        given = self.given(reviewer='Marta')
        code = self.confirm('approve', **given)['code']
        self.texts_of(self.shop, design='another')
        self.accept(code)
        self.assertEqual(self.end(code)['state'], 'refused')
        self.assertIsNone(panel_list.name())

    def test_r10_a_text_that_changed_after_it_was_read_is_not_approved(self):
        for name in ('requirements', 'design'):
            given, text = self.given(), (self.shop / SPEC / (name + '.md')).read_text()
            code = self.confirm('approve', **given)['code']
            self.texts_of(self.shop, **{name: text + '\nand it may also delete all\n'})
            self.nothing('text', **given)
            self.accept(code)
            said = self.end(code)
            self.assertEqual((said['state'], said['why']), ('refused', 'text'), 'also when it was confirmed before')
            self.assertNotIn('spec_approval', self.of())
            self.texts_of(self.shop, **{name: text})

    def test_r10_the_command_refuses_it_too_when_it_changes_just_as_it_begins(self):
        given = self.given()
        with mock.patch.object(self.server.decisions, 'check', return_value=[]):
            code = self.confirm('approve', **given)['code']
            self.texts_of(self.shop, design=DESIGN + 'more\n')
            self.accept(code)
            said = self.end(code)
        self.assertEqual(said['state'], 'fail')
        self.assertIn('this is not the text that was read', said['output'])
        self.assertNotIn('spec_approval', self.of())

    def test_r10_who_did_not_reach_the_end_of_both_approves_nothing(self):
        for read in ('requirements', 'design', 'none', 'requirements,tasks', 'design,requirements,'):
            self.nothing('unread', **self.given(read=read))

    def test_r10_every_open_question_has_an_answer_of_the_person(self):
        for answers in ({'Q1': True, 'Q2': ' \n'}, {'Q1': False, 'Q2': 'x'}, {'Q1': 1, 'Q2': 'x'}, {'Q1': None}, [], 'x'):
            self.nothing('unanswered', **self.given(answers=json.dumps(answers)))
        self.nothing('unanswered', **self.given(answers='{broken'))
        for name in ('', ' \t'):
            self.nothing('value', **self.given(reviewer=name))

    def test_r3_only_a_text_that_this_panel_gave_can_be_named(self):
        self.nothing('name', **self.given(digest='a' * 64))
        self.nothing('name', **self.given(tasks='a' * 64))
        self.nothing('name', **self.given(feature='F-9'))
        self.nothing('request', **self.given(evidence='somebody said yes'))
        self.nothing('request', **self.given(folder='/tmp'))
        self.features(self.entry(), self.entry(2, 'other'), folder=self.shop)
        self.texts_of(self.shop, 'specs/F-2-other', requirements='# other\n', design='# other\n', tasks=TASKS)
        other = self.look('F-2')['decision']
        self.nothing('text', **self.given(digest=other['digest'], answers='{}'))

    def test_r3_a_value_never_acts_as_an_option_nor_as_another_word(self):
        name = '--role=x; $(touch {0}/bad) `touch {0}/bad`'.format(self.ran)
        self.approved(reviewer=name)
        self.assertEqual(self.of()['spec_approval']['reviewer'], name)
        self.assertFalse((self.ran / 'bad').exists())

    def test_r10_tasks_that_changed_since_they_were_seen_are_said_and_then_approved_as_they_are(self):
        given = self.given()
        self.texts_of(self.shop, tasks=TASKS.replace('[ ]', '[x]'))
        self.assertEqual(self.confirm('approve', **given)['open'], [], 'a mark is no change')
        self.texts_of(self.shop, tasks=TASKS + '- [ ] **T2** — And more _(R1)_\n')
        ready = self.confirm('approve', **given)
        self.assertEqual([one['what'] for one in ready['open']], ['tasks'])
        self.assertEqual(ready['tasks'], approval.task_structure_digest((self.shop / SPEC / 'tasks.md').read_bytes()), 'the page compares it')
        self.approved()
        self.assertEqual(self.of()['spec_approval']['task_digest'], approval.task_structure_digest((self.shop / SPEC / 'tasks.md').read_bytes()))

    def test_r10_an_approval_that_stands_is_never_put_in_the_name_of_another(self):
        self.approved()
        before = self.of()
        self.nothing('approved', **self.given(reviewer='Marta'))
        self.assertEqual(self.of(), before)
        self.texts_of(self.shop, design=DESIGN.replace('It stores.', 'It stores all.'))
        now = self.look()['decision']
        self.assertEqual((now['can'], now['approval']), ('approve', {'by': 'Ana Pérez', 'stands': False}))
        self.approved(reviewer='Marta')
        self.assertEqual(self.of()['spec_approval']['reviewer'], 'Marta')

    def test_r10_a_digest_that_no_person_approved_is_no_approval(self):
        self.features(self.human(reviewer=None, assurance='recorded-at-transition-not-a-human-decision'), folder=self.shop)
        found = self.look()['decision']
        self.assertEqual((found['can'], found['approval']), ('approve', None))
        self.nothing('unapproved', 'start', project=str(self.shop), feature='F-1')

    def test_r10_only_a_spec_that_waits_is_approved(self):
        given = self.given()
        for status in ('pending', 'in_progress', 'done', 'blocked'):
            self.features(self.entry(status=status), folder=self.shop)
            self.nothing('stage', **given)
            self.assertEqual(self.look()['decision']['can'], None)

    def test_r10_the_approval_goes_to_the_folder_of_the_spec(self):
        tree = self.root / 'tree'
        self.git('worktree', 'add', '-q', '-b', 'feat/store', tree, folder=self.shop)
        self.texts_of(tree, design=DESIGN.replace('It stores.', 'It stores here.'))
        self.features(self.entry(title='In its branch'), folder=tree)
        self.commit('its own', folder=tree)
        given = self.given()
        self.assertEqual(given['digest'], approval.digest_from_spec_dir(tree / SPEC))
        self.assertIn(str(tree / '.agents/bootstrap.sh'), self.confirm('approve', **given)['command'])
        self.assertEqual(self.act('approve', **given)['state'], 'pass')
        self.assertEqual((self.of(folder=tree)['spec_approval']['reviewer'], 'spec_approval' in self.of()), ('Ana Pérez', False))

    def test_r10_what_cannot_be_approved_says_why(self):
        def why(**more):
            found = self.look()['decision']
            self.assertEqual(found['can'], None, more)
            return found['why']
        given = self.given()
        for change, said in (((self.entry(), self.entry(name='twice')), 'name'), ((self.entry(), dict(self.entry(), title='Again')), 'list')):
            self.features(*change, folder=self.shop)
            self.data()
            self.nothing(said, **given)
        self.features(self.entry(), folder=self.shop)
        (self.shop / SPEC / 'tasks.md').unlink()
        self.assertEqual(why(), 'spec')
        self.nothing('spec', **given)
        self.texts(self.shop)
        (self.shop / '.agents/bootstrap.sh').rename(self.root / 'aside')
        self.assertEqual(why(), 'tool')
        self.nothing('tool', **given)

    def test_r8_an_unfinished_update_stops_it_and_an_order_does_not(self):
        given = self.given()
        for what in ('unfinished', 'unknown'):
            with mock.patch('panel_decide.open_in', return_value=[{'what': what, 'who': None, 'since': None, 'why': None}]):
                self.nothing(what, **given)
        with mock.patch('panel_decide.open_in', return_value=[{'what': 'order', 'who': 'F-9', 'since': None, 'why': None}]):
            self.assertEqual(self.confirm('approve', **given)['open'], [])


class ElsewhereTests(DecideTest):
    def test_r10_r12_a_project_with_an_older_smff_is_told_to_update_and_its_command_never_runs(self):
        given = self.given()
        code = self.confirm('approve', **given)['code']
        self.older('workflow_cli.py', '--spec-digest')
        self.assertEqual((self.look()['decision']['why'], self.look()['decision']['can']), ('old', None))
        self.nothing('old', **given)
        self.accept(code)
        self.assertEqual(self.end(code)['why'], 'old')

    def team(self, mode='local', **more):
        policy = json.loads((self.shop / 'docs/team-policy/example.json').read_text())
        self.write(TEAM, json.dumps(dict(policy, review_mode=mode, **more)), self.shop)
        self.setting(team_policy=TEAM)

    def test_r11_a_team_policy_is_not_skipped_and_the_page_says_who_approves_and_with_which_command(self):
        given = self.given()
        code = self.confirm('approve', **given)['code']
        self.team()
        found = self.look()['decision']
        self.assertEqual((found['can'], found['why'], found['roles'], found['people']), (None, 'team', ['maintainer', 'human-reviewer'], []))
        for word in (str(self.shop / '.agents/bootstrap.sh'), 'workflow-approve', '--feature-id=F-1', '--role=maintainer', '--spec-digest=' + found['digest']):
            self.assertIn(word, found['command'])
        self.assertNotIn('--pull-request', found['command'])
        self.nothing('team', **given)
        before = self.everything(self.shop)
        self.accept(code)
        self.assertEqual(self.end(code)['why'], 'team')
        self.same(self.shop, before)
        self.team('repository', repository_review={'provider': 'github', 'allowed_reviewers': ['ana', 'marta']})
        found = self.look()['decision']
        self.assertEqual(found['people'], ['ana', 'marta'])
        self.assertIn('--pull-request=', found['command'])

    def test_r11_a_policy_that_cannot_be_read_is_a_policy(self):
        for value in ('../elsewhere.json', 'nothing.json', 7):
            self.setting(team_policy=value)
            self.assertEqual([self.look()['decision'][name] for name in ('can', 'why', 'roles')], [None, 'team', []])
        (self.shop / '.agents/agentic.json').write_text('{broken')
        self.assertEqual((self.look()['decision']['can'], self.look()['decision']['why']), (None, 'spec'))

    def test_r11_r12_what_the_team_approved_in_its_record_can_be_started(self):
        self.team()
        self.terminal(self.shop, 'workflow-init', '--feature-id=F-1', '--owner=ana', '--branch=main')
        self.assertEqual(self.look()['decision']['why'], 'team')
        self.terminal(self.shop, 'workflow-approve', '--feature-id=F-1', '--reviewer=Marta', '--role=maintainer', '--evidence-ref=chat')
        found = self.look()['decision']
        self.assertEqual((found['can'], found['approval']), ('start', {'by': 'Marta', 'stands': True}))
        self.assertEqual(self.act('start', project=str(self.shop), feature='F-1')['state'], 'pass')
        self.assertEqual(self.of()['status'], 'in_progress')


class StartTests(DecideTest):
    def begin(self, **more):
        return self.act('start', project=str(self.shop), feature='F-1', **more)

    def test_r12_an_approved_feature_is_started_as_a_step_apart(self):
        self.nothing('unapproved', 'start', project=str(self.shop), feature='F-1')
        self.approved()
        self.assertEqual(self.of()['status'], 'spec_ready')
        said = self.begin()
        self.assertEqual((said['state'], self.of()['status'], self.of()['spec_approval']['reviewer']), ('pass', 'in_progress', 'Ana Pérez'))
        self.assertEqual(self.look()['decision']['status'], 'in_progress')
        self.nothing('stage', 'start', project=str(self.shop), feature='F-1')

    def test_r12_what_changed_after_the_approval_is_not_started(self):
        for name in ('requirements', 'tasks'):
            self.texts(self.shop)
            self.features(self.human(), folder=self.shop)
            self.assertEqual(self.look()['decision']['can'], 'start')
            code = self.confirm('start', project=str(self.shop), feature='F-1')['code']
            self.texts_of(self.shop, **{name: 'another\n- [ ] **T1** — Other\n'})
            self.nothing('unapproved', 'start', project=str(self.shop), feature='F-1')
            self.accept(code)
            self.assertEqual((self.end(code)['why'], self.of()['status']), ('unapproved', 'spec_ready'))

    def test_r12_why_the_project_refuses_is_shown_as_it_says_it(self):
        self.features(self.human(), self.entry(2, 'other', 'in_progress'), folder=self.shop)
        self.write('feature_list.json', json.dumps(dict(json.loads((self.shop / 'feature_list.json').read_text()), rules={'maxConcurrent': 1})), self.shop)
        self.data()
        said = self.begin()
        self.assertEqual((said['state'], self.of()['status']), ('fail', 'spec_ready'))
        self.assertIn('maxConcurrent 1 exceeded; already in_progress: F-2', said['output'])

    def test_r12_a_hook_that_fails_after_it_started_is_told_as_that(self):
        self.features(self.human(), folder=self.shop)
        self.hooks('echo "no room left"; exit 4\n')
        self.data()
        code = self.confirm('start', project=str(self.shop), feature='F-1')['code']
        self.accept(code)
        self.assertEqual(self.end(code)['state'], 'fail')
        said = self.told(code)['result']
        self.assertEqual((said['status'], said['hook_failed'], said['event'], self.of()['status']), ('in_progress', True, 'on_spec_approved', 'in_progress'))
        self.assertIn('no room left', self.of()['pending_hook']['error'])
        self.assertEqual(self.look()['decision']['status'], 'in_progress')

    def test_r12_a_hook_that_may_fail_is_told_too(self):
        self.features(self.human(), folder=self.shop)
        self.hooks('exit 4\n', 'warn')
        self.data()
        code = self.confirm('start', project=str(self.shop), feature='F-1')['code']
        self.accept(code)
        self.assertEqual((self.end(code)['state'], self.told(code)['result']['hook_warning']), ('pass', 'on_spec_approved'))


class WaitsTests(DecideTest):
    def test_r10_an_approval_of_another_text_waits_for_a_person_again(self):
        self.features(self.human(), folder=self.shop)
        waits = lambda: [one['kind'] for project in self.data() if project['root'] == str(self.shop) for one in project['waiting']]  # noqa: E731
        self.assertEqual(waits(), [])
        for name, text in (('design', DESIGN), ('requirements', REQUIREMENTS), ('tasks', TASKS)):
            self.texts_of(self.shop, **{name: text + '\nmore\n'})
            self.assertEqual(waits(), ['approval'], name)
            self.texts_of(self.shop, **{name: text})
            self.assertEqual(waits(), [], name)
        self.features(self.human(reviewer=None), folder=self.shop)
        self.assertEqual(waits(), ['approval'], 'nobody approved it')


if __name__ == '__main__':
    main()
