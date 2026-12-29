"""What comes next of a change under a team policy, whose work is proved and reviewed with the operations of today (R11)."""
import json
from unittest import main

from changes_steps import StepsTest
from test_changes_support import ROOT
import workflow_support


class TeamTest(StepsTest):
    def setUp(self):
        super().setUp()
        self.team = workflow_support.WorkflowTest()
        self.team.root, self.team.policy = self.shop, json.loads((ROOT / 'docs/team-policy/example.json').read_text())
        self.team.build()
        self.team.ready()
        self.save()
        self.team.root = self.work = self.tree('work', 'feat/feat-a')

    def proved(self):
        """Only the review and the transition are left."""
        self.team.finish_tasks()
        self.write('a.txt', 'mine\n', self.work)
        commit = self.save(cwd=self.work)
        for requirement, symbol in (('R1', 'Sample::test_one'), ('R2', 'test_two')):
            workflow_support.ops.add_evidence(self.work, 'FEAT-A', {
                'requirement_id': requirement, 'kind': 'automated', 'source': 'tests/test_sample.py::' + symbol, 'result': 'passed',
                'check_command': 'python3 -m unittest'})
        workflow_support.ops.run_checks(self.work, 'FEAT-A')
        return commit

    def test_r11_done_is_of_the_code_that_was_reviewed(self):
        """Its records can come afterwards. More code cannot."""
        self.proved()
        self.do(self.changes('feat-a'), '--decision=approved')
        workflow_support.ops.mutate_transition(self.work, 'FEAT-A', 'done')
        commit = self.save(cwd=self.work)
        said = self.changes('feat-a')
        self.assertIn('NEXT: the review of the feature FEAT-A lets this version in.', said)
        self.assertIn(f' integrate {commit} ', said)
        self.write('a.txt', 'more\n', self.work)
        self.save(cwd=self.work)
        said = self.changes('feat-a')
        self.assertIn('nobody has approved this version of the feature FEAT-A', said)
        self.assertIn('Its review cannot be recorded now: it is done.', said)

    def test_r11_what_was_proved_is_done_before_it_is_saved(self):
        """A save makes another last commit, and what was proved is of the one before."""
        self.proved()
        for word in ('--decision=approved', ' workflow-transition '):
            for more in ((), ('--diff',)):
                said = self.changes('feat-a', *more)
                self.assertIn('What proves it is of its last commit, and of no later one', said)
                self.assertNotIn('--save=', said)
                self.assertNotIn('NEXT, to save it', said)
            self.do(said, word)
        self.assertEqual(self.team.record()['status'], 'done')
        self.saves('feat-a')
        self.assertIn('lets this version in', self.changes('feat-a'))

    def test_r11_code_that_is_not_saved_is_saved_first(self):
        self.proved()
        self.write('a.txt', 'more\n', self.work)
        self.assertIn('NEXT, to save it', self.changes('feat-a'))
        self.assertIn('--save=', self.changes('feat-a', '--diff'))

    def test_r11_only_a_person_reviews_what_has_a_spec(self):
        self.write('a.txt', 'mine\n', self.work)
        self.save(cwd=self.work)
        said = self.changes('feat-a')
        self.assertIn('who reviews it is one of: human-reviewer. When they approve it:', said)
        self.assertNotIn('--acceptance-evidence', said)

    def test_r11_light_work_says_what_was_seen(self):
        """And an agent can review it."""
        listed = json.loads((self.shop / 'feature_list.json').read_text())
        listed['features'].append({'id': 'FIX-1', 'name': 'fix-1', 'status': 'pending', 'sdd': False})
        listed['rules']['maxConcurrent'] = 2
        self.write('feature_list.json', json.dumps(listed))
        workflow_support.ops.create_record(self.shop, 'FIX-1', 'agent', 'fix/fix-1', None, (), {
            'scope': 'a word', 'risk_rationale': 'it is text', 'author_role': 'implementing-agent', 'classified_by': 'maintainer',
            'classification_ref': 'chat'})
        workflow_support.ops.mutate_transition(self.shop, 'FIX-1', 'in_progress')
        self.save()
        work = self.tree('fix', 'fix/fix-1')
        self.write('a.txt', 'mine\n', work)
        self.save(cwd=work)
        said = self.changes('fix-1')
        self.assertIn('who reviews it is one of: human-reviewer, reviewing-agent.', said)
        self.assertIn(" --acceptance-evidence='<what was seen>'", said)
        self.do(said, '--decision=approved')
        self.assertEqual(json.loads((work / 'progress/work/fix-1.json').read_text())['lightweight']['acceptance_evidence'], '<what was seen>')

    def test_r11_the_review_is_of_the_commit_that_was_shown(self):
        self.write('a.txt', 'mine\n', self.work)
        self.save(cwd=self.work)
        said = self.changes('feat-a')
        self.write('a.txt', 'nobody saw it\n', self.work)
        self.save(cwd=self.work)
        self.do(said, '--decision=approved', ok=False)
        self.assertNotIn('closing_review', self.team.record())

    def test_r11_a_policy_that_is_not_the_same_in_the_main_line(self):
        """Asked from any folder, nobody knows which review it needs."""
        self.write('a.txt', 'mine\n', self.work)
        self.save(cwd=self.work)
        self.write('.agents/agentic.json', '{}\n')
        for root in (self.shop, self.work):
            said = self.changes('feat-a', root=root)
            self.assertIn('the main line and the change have another "team_policy", which says how it is reviewed', said)
            self.assertNotIn('workflow-review', said)

    def test_r11_a_change_does_not_weaken_the_policy_that_judges_it(self):
        """The setting is the same, and what its file says is not."""
        path = json.loads((self.shop / '.agents/agentic.json').read_text())['team_policy']
        self.team.policy['authority']['technical_review'] = ['implementing-agent']
        self.write(path, json.dumps(self.team.policy), self.work)
        self.save(cwd=self.work)
        said = self.changes('feat-a')
        self.assertIn('another "team_policy"', said)
        self.assertNotIn('workflow-review', said)

    def test_r11_a_refusal_of_the_same_code_in_the_main_line_counts(self):
        """Whichever is read last. The change kept its own record."""
        self.proved()
        self.do(self.changes('feat-a'), '--decision=approved')
        workflow_support.ops.mutate_transition(self.work, 'FEAT-A', 'done')
        self.save(cwd=self.work)
        self.assertIn('lets this version in', self.changes('feat-a'))
        name = 'progress/work/feat-a.json'
        record = json.loads((self.work / name).read_text())
        record['closing_review']['decision'] = 'changes_requested'
        self.write(name, json.dumps(dict(record, status='in_progress')))
        self.save()
        self.git('merge', '-q', '-s', 'ours', '--no-edit', 'main', cwd=self.work)
        self.assertIn('nobody has approved this version of the feature FEAT-A', self.changes('feat-a'))


if __name__ == '__main__':
    main()
