"""What the panel says of an approval and of a start once their command ended (.agents/lib/panel_decide.py and .agents/panel/act-decide.js): only
what the list of the project says; and what stops an approval at the last moment."""
import json
from unittest import main, mock

from panel_decisions import ANSWERS, DESIGN, REQUIREMENTS, SPEC, TASKS, DecideTest
from panel_page import said
from panel_sheet import NOON, SHOP, SheetTest, ended, ready
from test_panel_verifying import A, GIVEN, spec, tip

import panel_list  # noqa: E402

MORE = TASKS + '- [ ] **T2** — Send all outside _(R1)_\n'


class RecordedTests(DecideTest):
    def done(self, action, given):
        code = self.confirm(action, **given)['code']
        self.accept(code)
        self.end(code)
        return self.told(code)

    def lies(self, words):
        """A command of the project that ends well and does something else."""
        self.write('.agents/bootstrap.sh', '#!/bin/bash\n' + words + '\n', self.shop)

    def test_r10_an_approval_counts_only_when_the_list_of_the_project_has_it(self):
        self.assertIs(self.done('approve', self.given())['recorded'], True)
        self.texts_of(self.shop, design=DESIGN + '\nmore\n')
        self.lies('echo \'{"approved": "F-1"}\'')
        said = self.done('approve', self.given(reviewer='Marta'))
        self.assertEqual((said['state'], said['recorded']), ('pass', False), 'the old approval is of another text')
        self.assertEqual(panel_list.name(), 'Ana Pérez', 'nor is the name kept')

    def test_r10_nor_one_in_the_name_of_another_nor_one_that_cannot_be_read(self):
        given = self.given()
        self.features(self.human(), folder=self.shop)
        other = (self.shop / 'feature_list.json').read_text()
        self.features(self.entry(), folder=self.shop)
        for text, found in ((other, False), ('{broken', None)):
            (self.root / 'list').write_text(text)
            self.lies("cp '{}' feature_list.json".format(self.root / 'list'))
            self.assertIs(self.done('approve', given)['recorded'], found)
            self.features(self.entry(), folder=self.shop)

    def test_r12_a_start_counts_only_when_the_list_says_in_progress(self):
        self.features(self.human(), folder=self.shop)
        given = {'project': str(self.shop), 'feature': 'F-1'}
        real = (self.shop / '.agents/bootstrap.sh').read_text()
        self.lies('echo \'{"status": "in_progress"}\'')
        said = self.done('start', given)
        self.assertEqual((said['state'], said['recorded']), ('pass', False))
        self.write('.agents/bootstrap.sh', real, self.shop)
        self.data()
        self.assertIs(self.done('start', given)['recorded'], True)

    def test_r10_tasks_that_change_while_the_approval_waits_its_turn_stop_it(self):
        code = self.confirm('approve', **self.given())['code']
        self.texts_of(self.shop, tasks=MORE)
        self.accept(code)
        said = self.end(code)
        self.assertEqual((said['state'], said['why']), ('refused', 'tasks'))
        self.assertNotIn('spec_approval', self.of())

    def test_r10_tasks_that_change_as_it_is_written_are_said_in_the_result(self):
        real = (self.shop / '.agents/bootstrap.sh').read_text()
        self.write('.agents/bootstrap.sh', real.replace('\n', "\nprintf '%s\\n' '- [ ] **T2** — Late _(R1)_' >> {}/tasks.md\n".format(self.shop / SPEC), 1), self.shop)
        said = self.done('approve', self.given())
        self.assertEqual((said['state'], said['recorded'], self.of()['spec_approval']['reviewer']), ('pass', 'tasks', 'Ana Pérez'))

    def test_r10_a_feature_that_moves_to_another_folder_after_the_confirmation_is_not_approved(self):
        code = self.confirm('approve', **self.given())['code']
        tree = self.root / 'tree'
        self.git('worktree', 'add', '-q', '-b', 'feat/store', tree, folder=self.shop)
        self.features(self.entry(title='In its branch'), folder=tree)
        self.commit('its own', folder=tree)
        self.assertEqual(self.look()['decision']['folder'], str(tree))
        self.accept(code)
        said = self.end(code)
        self.assertEqual((said['state'], said['why']), ('refused', 'stage'))
        self.assertEqual([one for one in (self.of(), self.of(folder=tree)) if 'spec_approval' in one], [])

    def test_r10_a_spec_in_another_folder_than_its_list_is_apart(self):
        given = self.given()
        tree = self.root / 'tree'
        self.git('worktree', 'add', '-q', '-b', 'feat/store', tree, folder=self.shop)
        self.features(folder=tree)
        for name in ('requirements', 'design', 'tasks'):
            (self.shop / SPEC / (name + '.md')).unlink()
        (self.shop / SPEC).rmdir()
        found = self.look()['decision']
        self.assertEqual((found['can'], found['why']), (None, 'apart'))
        self.nothing('apart', **given)

    def test_r10_without_a_digest_of_what_was_shown_there_is_no_approving(self):
        real = self.server.projects.spec
        with mock.patch.object(self.server.projects, 'spec', lambda root, key: dict(real(root, key), digest=None, tasks=None)):
            found = self.look()['decision']
        self.assertEqual((found['can'], found['why'], found['digest']), (None, 'spec', None))

    def test_r10_a_name_that_is_not_seen_as_it_is_signs_nothing(self):
        for name in ('Ana\u202egnP', 'Ana\u200b', 'Ana\u2060 P', 'Ana\ufe0f', 'Ana\U000e0041', 'Ana\u3164'):
            self.nothing('sign', **self.given(reviewer=name))
        for name in ('Ana Pe\u0301rez', 'Ana\u00a0Pérez', '山田太郎'):
            self.confirm('approve', **self.given(reviewer=name))

    def test_r3_an_answer_that_no_command_can_take_is_refused_as_a_value(self):
        for bad in ('a\0b', 'a\ud800b'):
            self.nothing('value', **self.given(answers=json.dumps(dict(ANSWERS, Q2=bad))))

    def test_r10_every_character_that_nobody_sees_is_counted(self):
        for one in ('\ufe0e', '\U000e0101', '\u034f', '\u180b', '\ufff9', '\U0001d173', '\U000e0fff', '\u3164', '\u2800', '\u115f'):
            self.texts_of(self.shop, requirements=REQUIREMENTS + 'a{0}b{0}\n'.format(one))
            self.assertEqual(self.look()['decision']['hidden'], 2, ascii(one))


class SaidTests(SheetTest):
    """What the page says of each of those."""

    def after(self, action, replies, **more):
        given = GIVEN if action == 'approve' else {'feature': 'F-1'} if action == 'start' else {'commit': A}
        found = dict({action + ' ' + SHOP: [ready('c', action)], '/action?id=c': [ended('c', SHOP, action, **dict({'feature': given.get('feature'), 'command': 'verify --queue --start ' + A}, **more))]}, **replies)
        return self.sheet("act.decide('{}', [{{ root: '{}', seen: {{ questions: [], commit: '{}', text: 'one', at: 1 }}, given: {} }}]); await settled(); feel({{}}); await settled(); await settled(); "
                          "await push('act-send'); await settled(); say(drawn());".format(action, SHOP, A, json.dumps(given)), found)

    def test_r10_r12_what_was_not_recorded_is_never_called_approved_nor_started(self):
        see = '/spec?project={}&feature=F-1'.format(SHOP)
        for action, output in (('approve', '{"approved": "F-1"}'), ('start', '{"status": "in_progress"}')):
            for recorded, reply, words in ((False, spec(), 'its list does not say it'), (None, {'why': 'silent'}, 'could not be checked')):
                text = said(self.after(action, {see: [reply]}, output=output, result=json.loads(output), recorded=recorded))
                self.assertIn(words, text)
                for word in (': approved', ': started', 'The approval is written', 'says in_progress'):
                    self.assertNotIn(word, text)
        text = said(self.after('start', {see: [spec()]}, state='fail', output='x', result={'status': 'in_progress', 'hook_failed': True, 'event': 'e'}, recorded=False))
        self.assertNotIn('started', text)

    def test_r10_an_approval_with_other_tasks_says_so(self):
        text = said(self.after('approve', {}, recorded='tasks'))
        self.assertIn(': approved', text)
        self.assertIn('The tasks changed while it was approved', text)

    def test_r12_the_title_of_a_verification_that_ended_says_its_result(self):
        there = '/tip?project=' + SHOP
        for result, words in (('pass', 'Verification of shop: it passed'), ('fail', 'Verification of shop: it failed')):
            found = tip(result={'result': result, 'at': NOON + 5, 'log': None})
            self.assertIn(words, said(self.after('verify', {there: [found]}, output='[QUEUED] a\n')))
            self.assertIn(words, said(self.sheet("act.acts['act-tip']({{ root: '{}' }}); await settled(); say(drawn());".format(SHOP), {there: [found]})))
        found = self.sheet("act.acts['act-tip']({{ root: '{}' }}); await settled(); say(drawn());".format(SHOP), {there: [tip(state='running', result={'result': 'pass', 'at': 1, 'log': None})]})
        self.assertNotIn('Verification of shop: it', said(found))
        for one in (tip(), tip(result={'result': 'pass', 'at': NOON - 900, 'log': None}), tip(commit='b' * 40, result={'result': 'pass', 'at': NOON + 5, 'log': None})):
            text = said(self.after('verify', {there: [dict(one, said=dict(one['said'], words={'verify': '/w'}))]}, output='[QUEUED] a\n'))
            self.assertNotIn('Verification of shop: it', text)


if __name__ == '__main__':
    main()
