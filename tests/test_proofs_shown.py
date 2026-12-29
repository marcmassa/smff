"""What is seen of the proofs without asking for them: the line of workflow-check, also in ./check.sh, and the one of brief
(.agents/lib/proofs.py, workflow_check.py, session_brief.py)."""
import json
import shutil
import subprocess
import time
from unittest import main, mock

from end_support import EndTest
from m1_support import ROOT
from proofs_support import SPEC, CheckTest, numbered, proof_code
import session_brief
from workflow_check import check_repository

WARN, FINISH = '  [WARN] not as usual: ', '  to finish: '
DONE = '`./.agents/bootstrap.sh workflow-{} --feature-id F-1 --target done`'


class CheckedTests(EndTest):
    def unusual(self):
        """What the line of workflow-check says that did not go as usual; empty without that line."""
        first, *more = check_repository(self.shop).splitlines()
        self.assertIn('[SKIP] strict workflow', first)
        self.assertLessEqual(len(more), 1)
        return more[0][len(WARN):] if more and more[0].startswith(WARN) else ''.join(more)

    def finished(self, **review):
        self.review('--reason', 'one line of text', **review)
        self.merged()
        self.passes()
        self.ends()

    def test_r14_nothing_is_said_when_all_went_as_usual(self):
        self.assertEqual(self.unusual(), '')
        self.finished()
        self.assertEqual(self.unusual(), '')

    def test_r14_a_waived_review_is_named_once_its_feature_is_closed(self):
        self.review('--reason', 'one line of text', decision='waived')
        self.assertEqual(self.unusual(), '')
        self.finished(decision='waived')
        self.assertEqual(self.unusual(), 'closed with a waived review: F-1')

    def test_r14_each_gate_that_is_off_is_named(self):
        self.settings(proofs={'review': False, 'approval': False, 'main_line': 'main'})
        self.assertEqual(self.unusual(), 'gates that are off: approval, review')

    def test_r14_a_start_by_hand_and_one_that_lost_its_file_are_named(self):
        self.change('F-3', status='in_progress')
        self.write('feature_list.json', json.dumps({'rules': {'maxConcurrent': 3}, **json.loads((self.shop / 'feature_list.json').read_text())}))
        self.assertEqual(self.unusual(), 'in progress without a noted start: F-3')
        (self.shop / 'progress/proofs/total.json').unlink()
        self.assertEqual(self.unusual(), 'in progress without a noted start: F-1, F-3')

    def test_r14_the_checks_that_are_not_required_are_named_and_all_is_one_line(self):
        self.settings(quality_checks=[{'id': 'unit', 'command': ['true']}, {'id': 'ios', 'required': False}, {'id': 'slow', 'required': True}],
                      proofs={'merged': False})
        self.assertEqual(self.unusual(), 'gates that are off: merged; checks that are not required: ios')

    def test_r14_the_name_of_a_check_does_not_reach_a_terminal_as_it_is(self):
        self.settings(quality_checks=[{'id': 'b\x1b[2Jx', 'required': False}])
        self.assertEqual(self.unusual(), 'checks that are not required: b?[2Jx')

    def test_r14_a_team_policy_has_its_own_rules(self):
        self.settings(proofs={'reviews': True})
        with mock.patch('workflow_check.active_policy', return_value={'max_concurrent': 1}), mock.patch('optional.gate') as gate:
            gate.return_value.check_managed.return_value = '[PASS] of the team'
            self.assertEqual(check_repository(self.shop), '[PASS] of the team')

    def test_r16_a_done_by_hand_fails_and_says_the_way_out_which_works(self):
        self.change(status='done')
        with self.assertRaisesRegex(ValueError, 'F-1 is done, and progress/proofs/total.json does not say what closed it: restore that file from '
                                    'Git, or reopen it with `./.agents/bootstrap.sh workflow-transition --feature-id F-1 --target in_progress'):
            self.unusual()
        self.move('in_progress', 'F-1', '--reason', 'it was closed by hand')
        self.finished()
        self.assertEqual(self.unusual(), '')

    def test_r16_a_lost_a_broken_and_an_unclosed_file_fail(self):
        self.finished()
        place = self.shop / 'progress/proofs/total.json'
        proof = json.loads(place.read_text())
        place.write_text(json.dumps({name: value for name, value in proof.items() if name != 'closed'}))
        self.assertRaisesRegex(ValueError, 'does not say what closed it', self.unusual)
        place.write_text(json.dumps(dict(proof, format_version=2)))
        self.assertRaisesRegex(ValueError, 'progress/proofs/total.json is broken or of another version', self.unusual)
        place.write_text('{')
        self.assertRaisesRegex(ValueError, 'progress/proofs/total.json is broken', self.unusual)
        place.unlink()
        self.assertRaisesRegex(ValueError, 'F-1 is done, and progress/proofs/total.json does not say', self.unusual)

    def test_r16_what_closed_before_this_version_is_not_looked_at(self):
        self.finished()
        self.change(proofs=None)
        (self.shop / 'progress/proofs/total.json').unlink()
        self.assertEqual(self.unusual(), '')

    def test_r18_each_wrong_setting_fails_and_names_it(self):
        for wrong, words in ((True, 'must be an object'), ({'reviews': True}, "has no 'reviews'"), ({'review': 'no'}, 'review must be true or false'),
                             ({'main_line': ' '}, 'main_line must be the name of a branch')):
            self.settings(proofs=wrong)
            self.assertRaisesRegex(ValueError, words, self.unusual)
        self.settings(proofs={'checks': False}, verification={'require_full_before_done': True})
        self.assertRaisesRegex(ValueError, 'turns "checks" off', self.unusual)


class BriefTests(EndTest):
    def line(self, root=None):
        """What brief says that F-1 lacks; None without that line."""
        found = [line for line in session_brief.brief(root or self.shop).splitlines() if line.startswith(FINISH)]
        self.assertLessEqual(len(found), 1)
        return found[0][len(FINISH):] if found else None

    def tasks(self, *lines):
        self.write(SPEC + 'tasks.md', '\n'.join(lines) + '\n')

    def test_r15_nothing_is_said_while_there_is_something_to_build(self):
        self.tasks('## Phase 1', '- [x] **T1** — Add', '- [ ] **T2** — Its test', '## Closure', '- [ ] **T3** — The table')
        with mock.patch.object(proof_code, '_git', side_effect=AssertionError('Git is not asked')):
            self.assertIsNone(self.line())

    def test_r15_everything_that_is_missing_is_in_one_line(self):
        self.assertEqual(self.line(), 'nobody has reviewed it; main has not received feat/total as it was reviewed; '
                         'no whole run of the checks passed on the code of feat/total')
        self.review()
        self.assertEqual(self.line(), 'main has not received feat/total as it was reviewed; no whole run of the checks passed on the code of feat/total')
        self.review(decision='changes_requested')
        self.assertTrue(self.line().startswith('its last review asked for changes (chat); main has not received'), self.line())

    def test_r15_nor_does_where_a_review_was_said(self):
        self.review(decision='changes_requested')
        self.write('progress/proofs/total.json', json.dumps(dict(self.proof(), review=dict(self.proof()['review'], evidence_ref='e\x1b[2J'))))
        self.assertIn('asked for changes (e?[2J)', self.line())

    def test_r15_with_every_proof_it_says_the_command_that_ends_it(self):
        self.review()
        self.merged()
        self.passes()
        self.assertEqual(self.line(), 'only ' + DONE.format('transition'))
        self.tasks('## Phase 1', '- [x] **T1** — Add', '## Closure', '- [ ] **T2** — The table')
        self.assertEqual(self.line(), 'only its last tasks, and then ' + DONE.format('transition'))

    def test_r15_a_start_that_was_not_noted_is_said_also_with_tasks_to_build(self):
        self.tasks('- [ ] **T1** — Add')
        self.change(proofs=None)
        self.assertEqual(self.line(), 'F-1: its start was not noted: note it with '
                         '`./.agents/bootstrap.sh workflow-transition --feature-id F-1 --target in_progress`')

    def test_r15_a_feature_without_a_spec_and_one_without_its_tasks(self):
        self.review()
        self.move('in_progress', 'F-3')
        self.assertIn('active: F-3 small [in_progress] — \n  to finish: nobody has reviewed it', session_brief.brief(self.shop))
        self.change('F-3', status='pending')
        (self.shop / SPEC / 'tasks.md').unlink()
        self.assertIsNone(self.line())

    def test_r15_a_wrong_setting_does_not_stop_the_brief(self):
        self.settings(proofs={'reviews': True})
        self.assertIn("has no 'reviews'", self.line())

    def test_r15_a_team_policy_has_its_own_rules(self):
        self.settings(team_policy='docs/ours.json')
        self.assertIsNone(self.line())

    def test_r15_when_git_is_slow_the_brief_takes_a_second_and_names_the_command(self):
        slow = self.root / 'bin/git'
        self.write('bin/git', '#!/bin/sh\nsleep 6\nexec {} "$@"\n'.format(shutil.which('git')), self.root)
        slow.chmod(0o755)
        shutil.copytree(str(ROOT / '.agents/lib'), str(self.shop / '.agents/lib'), ignore=shutil.ignore_patterns('__pycache__'))
        env = dict(self.env, PATH='{}:{}'.format(slow.parent, self.env['PATH']))
        began = time.monotonic()
        said = subprocess.run(['python3', str(self.shop / '.agents/lib/session_brief.py'), '--root', str(self.shop)], env=env, text=True, capture_output=True)
        self.assertLess(time.monotonic() - began, 4)
        self.assertEqual((said.returncode, said.stderr), (0, ''))
        self.assertIn(FINISH + DONE.format('validate') + ' says it\n', said.stdout)


class DeliveryTests(CheckTest):
    """In the real ./check.sh, with its section of the workflow."""

    def setUp(self):
        super().setUp()
        self.project()
        shutil.copy(str(ROOT / '.agents/lib/checks/workflow.sh'), str(self.shop / '.agents/lib/checks/workflow.sh'))
        self.manifest = json.loads((self.shop / '.agents/agentic.json').read_text())
        self.put('in_progress')
        self.git('init', '-q', '-b', 'main')
        self.commit('start', a_txt=numbered())

    def put(self, status, **more):
        self.write('feature_list.json', json.dumps({'features': [{'id': 'F-1', 'name': 'total', 'status': status, 'sdd': False, **more}]}))

    def test_r14_r16_r18_quiet_shows_what_is_not_as_usual_and_fails_for_what_is_wrong(self):
        self.save_manifest(self.shop, dict(self.manifest, proofs={'review': False}))
        self.commit('a gate off')
        self.assertEqual(self.check('--quiet'), ['[WARN] not as usual: in progress without a noted start: F-1; gates that are off: review'])
        self.put('done', proofs=1)
        self.check('--quiet', code=1)
        self.assertIn('F-1 is done, and progress/proofs/total.json does not say what closed it', self.said)
        self.put('pending')
        self.save_manifest(self.shop, dict(self.manifest, proofs={'reviews': False}))
        self.check('--quiet', code=1)
        self.assertIn("\"proofs\" in .agents/agentic.json has no 'reviews'", self.said)


if __name__ == '__main__':
    main()
