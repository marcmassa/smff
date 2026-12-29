"""How a feature starts in a project without a team policy (.agents/lib/proofs.py): with the approval of a person, one main line and a note
of where its work left it; and the place that it holds while it is in progress."""
import json
import shutil
from unittest import main

from proofs_support import CheckTest, FeatureTest, read

UNAPPROVED = 'nobody has approved the spec of F-1'
COMMAND = './.agents/bootstrap.sh workflow-'


class ApprovalTests(FeatureTest):
    def test_r1_a_start_needs_the_approval_of_a_person(self):
        said = self.move('in_progress', code=1)
        self.assertIn(UNAPPROVED, said)
        self.assertIn('`' + COMMAND + 'approve --feature-id F-1 --reviewer "<who>" --evidence-ref "<where they said it>"`', said)
        self.assertIn(UNAPPROVED, self.say('validate', '--feature-id', 'F-1', '--target', 'in_progress', code=1))
        self.approve()
        self.assertEqual(self.move('in_progress')['status'], 'in_progress')
        self.assertEqual((self.feature()['status'], self.feature()['proofs']), ('in_progress', 1))

    def test_r1_one_that_smff_noted_without_a_person_is_not_an_approval(self):
        self.approve()
        found = self.feature()['spec_approval']
        for reviewer in (None, '', '  '):
            self.change(spec_approval=dict(found, reviewer=reviewer, assurance='recorded-at-transition-not-a-human-decision'))
            self.assertIn(UNAPPROVED, self.move('in_progress', code=1))

    def test_r1_the_approval_of_another_text_is_not_one(self):
        self.approve()
        self.write('specs/F-1-total/design.md', '# Another design\n')
        self.assertIn('approved requirements/design changed', self.move('in_progress', code=1))

    def test_r1_a_feature_without_a_spec_asks_for_no_approval_and_its_start_is_noted(self):
        self.move('in_progress', 'F-3')
        self.assertEqual((self.feature('F-3')['proofs'], self.proof('small')['since']), (1, self.first))

    def test_r17_without_the_gate_a_start_asks_for_no_approval_and_is_noted(self):
        self.settings(proofs={'approval': False})
        self.move('in_progress')
        self.assertEqual(self.feature()['spec_approval']['assurance'], 'recorded-at-transition-not-a-human-decision')
        self.assertEqual(self.proof()['since'], self.first)


class NoteTests(FeatureTest):
    def test_r2_a_start_writes_where_the_work_left_the_main_line(self):
        self.begin()
        self.assertEqual(self.proof(), {'format_version': 1, 'feature_id': 'F-1', 'since': self.first})

    def test_r2_code_written_before_the_start_is_work(self):
        self.moved()
        self.on('feat/total')
        self.git('merge', '-q', '--no-edit', 'main')
        self.begin()
        self.assertEqual(self.proof()['since'], self.tip('main'), 'the main line was brought into the branch')

    def test_r2_without_a_branch_it_is_where_the_folder_left_the_main_line(self):
        self.moved()
        self.on('feat/third', new=True, at=(self.first,))
        self.commit('of another', z_txt='z\n')
        self.begin('F-2')
        self.assertEqual(self.proof('other')['since'], self.first)

    def test_r2_a_feature_that_starts_again_needs_its_proofs_again(self):
        self.begin()
        self.review()
        self.change(status='done')
        self.move('in_progress', 'F-1', '--reason', 'a fault')
        self.assertEqual(set(self.proof()), {'format_version', 'feature_id', 'since'})

    def test_r2_one_that_was_blocked_keeps_what_it_had(self):
        self.begin()
        self.review()
        before = self.proof()
        self.move('blocked', 'F-1', '--reason', 'waiting')
        self.move('in_progress')
        self.assertEqual(self.proof(), before)

    def test_r2_stopped_between_the_file_and_the_status_it_can_be_repeated(self):
        self.approve()
        self.write('progress/proofs/total.json', '{"half": ')
        self.move('in_progress')
        self.assertEqual(self.proof()['since'], self.first)

    def test_r2_two_features_with_one_name_do_not_share_a_file(self):
        self.begin()
        self.review()
        before = self.proof()
        self.change('F-3', name='total')
        for command in ((lambda: self.move('in_progress', 'F-3', code=1)), (lambda: self.move('blocked', 'F-3', '--reason', 'x') and self.change(
                'F-3', status='in_progress') or self.move('in_progress', 'F-3', code=1))):
            self.assertIn('progress/proofs/total.json is of F-1, which has the same name: give F-3 another name in feature_list.json, or delete '
                          'that file if F-1 is no more', command())
            self.assertEqual(self.proof(), before)
        self.change('F-3', proofs=1)
        self.assertIn('total.json is of F-1, which has the same name', self.review(feature='F-3', code=1))
        self.change('F-3', name='small', status='pending', proofs=None)
        self.change('F-1', status='blocked')
        self.move('in_progress', 'F-3')

    def test_r2_without_git_a_start_is_noted_with_nothing_known(self):
        shutil.rmtree(str(self.shop / '.git'))
        self.begin()
        self.assertEqual((self.proof()['since'], self.feature()['proofs']), (None, 1))

    def test_r2_in_a_folder_of_a_larger_repository(self):
        inside = self.shop / 'apps/one'
        self.write('a.txt', 'one\n', inside)
        self.commit('a project')
        self.features(inside)
        self.begin(root=inside)
        self.assertEqual(read(inside / 'progress/proofs/total.json')['since'], self.first, 'of the branch that has the name')


class LaterTests(FeatureTest):
    """A start that was not noted: by hand, or by a version of before."""

    def setUp(self):
        super().setUp()
        self.change(status='in_progress')
        self.write('hooks/run-hooks.sh', '#!/bin/sh\necho "$1" >>hooks.log\n')
        (self.shop / 'hooks/run-hooks.sh').chmod(0o755)
        self.settings(hooks=[{'event': 'on_spec_approved', 'script': 'x', 'on_failure': 'error'}])

    def test_r12_it_is_noted_with_an_approval_and_runs_no_hook(self):
        self.assertIn(UNAPPROVED, self.move('in_progress', code=1))
        self.approve()
        self.assertEqual(self.move('in_progress')['status'], 'in_progress')
        self.assertEqual((self.proof()['since'], self.feature()['proofs']), (None, 1))
        self.assertFalse((self.shop / 'hooks.log').exists())
        self.assertIn('transition must change status', self.move('in_progress', code=1), 'once')

    def test_r12_a_review_asks_for_the_note_and_says_how(self):
        self.approve()
        said = self.review(code=1)
        self.assertIn('its start was not noted: note it with `{}transition --feature-id F-1 --target in_progress`'.format(COMMAND), said)

    def test_r12_it_holds_the_place_that_it_had(self):
        self.approve()
        self.change('F-2', status='in_progress')
        self.move('in_progress')

    def test_r12_a_blocked_one_is_noted_when_it_comes_back(self):
        self.change(status='blocked', blocked_from='in_progress')
        self.assertIn(UNAPPROVED, self.move('in_progress', code=1))
        self.begin()
        self.assertEqual((self.proof()['since'], self.feature()['proofs']), (None, 1))
        self.assertEqual((self.shop / 'hooks.log').read_text(), 'on_spec_approved\n')

    def test_r12_one_that_lost_its_file_is_noted_again_without_its_review(self):
        self.approve()
        self.move('in_progress')
        self.review()
        (self.shop / 'progress/proofs/total.json').unlink()
        self.assertIn('progress/proofs/total.json is lost: restore it from Git, or note it with', self.review(code=1))
        self.move('in_progress')
        self.assertNotIn('review', self.proof())

    def test_r12_a_broken_file_is_named_with_two_ways_out(self):
        self.begin()
        good = self.proof()
        for text in ('{broken', '[]', 'null', '{}', json.dumps(dict(good, format_version=2)), json.dumps(dict(good, feature_id=None)),
                     json.dumps(dict(good, review='yes'))):
            self.write('progress/proofs/total.json', text)
            for said in (self.review(code=1), self.move('in_progress', code=1), self.move('in_progress', 'F-3', code=1)):
                self.assertIn('progress/proofs/total.json is broken or of another version: restore it from Git, or delete it and note', said, text)
        (self.shop / 'progress/proofs/total.json').unlink()
        self.move('in_progress')


class SettingTests(FeatureTest):
    def test_r18_with_two_main_lines_nothing_starts_until_one_is_named(self):
        self.approve()
        self.git('branch', 'develop')
        said = self.move('in_progress', code=1)
        self.assertIn('more than one branch can be the main line: main, develop: write "main_line"', said)
        self.settings(proofs={'main_line': 'main'})
        self.move('in_progress')

    def test_r18_a_wrong_setting_stops_a_start(self):
        self.approve()
        for wrong in ({'review': 'no'}, {'reviews': True}, [], {'main_line': 'nope'}):
            self.settings(proofs=wrong)
            self.assertIn('"proofs" in .agents/agentic.json', self.move('in_progress', code=1))
        self.settings(proofs={'checks': False}, verification={'require_full_before_done': True})
        self.assertIn('take one out', self.move('in_progress', code=1))

    def test_r18_a_repository_without_a_commit_asks_for_one(self):
        shutil.rmtree(str(self.shop / '.git'))
        self.git('init', '-q', '-b', 'main')
        self.approve()
        self.assertIn('this repository has no commit yet: make the first one', self.move('in_progress', code=1))
        self.commit('the first one')
        self.move('in_progress')


class PlaceTests(FeatureTest):
    FULL = 'maxConcurrent 1 exceeded; already in_progress: '

    def test_r3_a_reviewed_feature_leaves_its_place_to_the_next_one_and_no_more(self):
        self.approve('F-2')
        self.begin()
        self.assertIn(self.FULL + 'F-1', self.move('in_progress', 'F-2', code=1))
        for decision in ('approved', 'waived'):
            self.review('--reason', 'small', decision=decision)
            self.move('in_progress', 'F-2')
            self.assertIn(self.FULL + 'F-2', self.move('in_progress', 'F-3', code=1))
            self.change('F-2', status='spec_ready')

    def test_r3_when_changes_are_asked_for_it_takes_its_place_back(self):
        self.approve('F-2')
        self.begin()
        self.review()
        self.move('in_progress', 'F-2')
        self.assertEqual(self.checked(), 0)
        self.review(decision='changes_requested')
        self.change('F-2', status='spec_ready')
        self.assertIn(self.FULL + 'F-1', self.move('in_progress', 'F-3', code=1))
        self.change('F-2', status='in_progress')
        self.assertEqual(self.checked(), 0, 'or the fix could not be checked')
        self.change('F-3', status='in_progress')
        self.assertEqual(self.checked(), 1, 'one by hand has no place')

    def checked(self):
        return self.command('python3', self.library / 'workflow_cli.py', '--root', self.shop, 'check', ok=False).returncode


class WholeTests(CheckTest):
    def test_r3_check_passes_while_changes_are_asked_for_in_one_and_the_next_is_built(self):
        self.start()
        shutil.copy(str(self.library / 'checks/workflow.sh'), str(self.shop / '.agents/lib/checks'))
        features = [{'id': 'F-' + str(number), 'name': name, 'status': 'in_progress', 'sdd': False, 'proofs': 1}
                    for number, name in ((1, 'one'), (2, 'two'))]
        self.write('feature_list.json', json.dumps({'features': features}))
        proof = {'format_version': 1, 'feature_id': 'F-1', 'since': None, 'review': {'decision': 'changes_requested'}}
        self.write('progress/proofs/one.json', json.dumps(proof))
        self.check()
        self.write('progress/proofs/one.json', json.dumps(dict(proof, review={})))
        self.check(code=1)
        self.assertIn('maxConcurrent 1 exceeded: F-1, F-2', self.said)


if __name__ == '__main__':
    main()
