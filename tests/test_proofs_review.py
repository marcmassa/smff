"""How the review of a feature, or that its owner waives it, is recorded in a project without a team policy (.agents/lib/proofs.py)."""
import json
import os
import shutil
from unittest import main, mock

from proofs_support import SPEC, FeatureTest, numbered, proof_code, proof_places
import proofs
import safe_fs

SAME = 'it has no other code than where it left main'


class ReviewTests(FeatureTest):
    def setUp(self):
        super().setUp()
        self.begin()

    def recorded(self, *options, branch='feat/total', commit=None, **more):
        """A review is recorded, of this commit; what the proof file has of it."""
        said = self.review(*options, **more)
        self.assertEqual((said['branch'], said['revision']), (branch, commit or self.seen))
        return self.proof()['review']

    def test_r6_the_review_is_of_the_branch_with_the_name(self):
        found = self.recorded()
        self.assertRegex(found.pop('at'), r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$')
        self.assertEqual(found, {
            'decision': 'approved', 'reviewer': 'Eva', 'evidence_ref': 'chat', 'reason': '', 'branch': 'feat/total', 'revision': self.seen,
            'code': proof_code.code(self.shop, self.seen), 'only_records': False, 'assurance': 'declared-not-authenticated'})

    def test_r6_without_a_branch_it_says_where_there_is_work_and_takes_the_one_that_is_named(self):
        self.git('branch', '-m', 'feat/total', 'wip')
        said = self.review(code=1)
        self.assertIn('no branch has the name of total: say which one has the work with --revision <branch or commit>', said)
        self.assertIn('There is work that main lacks in: wip', said)
        self.recorded('--revision', 'wip', branch='wip')
        self.recorded('--revision', self.seen, branch=None)

    def test_r6_with_several_branches_it_names_them(self):
        self.git('branch', 'fix/total', 'feat/total')
        self.assertIn('more than one branch has the name of total: feat/total, fix/total', self.review(code=1))
        self.recorded('--revision', 'fix/total', branch='fix/total')

    def test_r7_the_code_of_the_start_is_nothing_new(self):
        self.git('branch', '-f', 'feat/total', 'main')
        self.git('branch', 'wip', self.seen)
        for named in ((), ('--revision', 'main'), ('--revision', self.first)):
            said = self.review(*named, code=1)
            self.assertIn(SAME, said)
            self.assertIn('work that main lacks in: wip', said)

    def test_r7_a_commit_of_before_the_start_is_nothing_new(self):
        self.git('branch', '-D', 'feat/total')
        self.moved()
        self.change('F-2', status='in_progress', proofs=None)
        self.approve('F-2')
        self.change('F-2', status='spec_ready')
        self.change(status='spec_ready')
        self.move('in_progress', 'F-2')
        self.assertIn(SAME, self.review('--revision', self.first, feature='F-2', code=1), 'its code is not that of the start')

    def test_r7_code_that_was_written_before_the_start_is_new(self):
        self.recorded()  # as in every test here: `feat/total` is older than the start

    def test_r7_only_records_must_be_said_and_must_be_true(self):
        said = self.review('--only-records', code=1)
        self.assertIn('this work changes code: a.txt, b.txt, n.txt. Have it reviewed, and record it without --only-records', said)
        self.git('branch', '-f', 'feat/total', 'main')
        self.on('feat/total')
        seen = self.commit('a record', **{'progress/current_md': 'more\n'})
        self.git('add', '-f', SPEC + 'design.md')
        seen = self.commit('and the spec')
        self.assertIn(SAME, self.review(code=1))
        self.assertTrue(self.recorded('--only-records', commit=seen)['only_records'])
        self.moved()
        self.on('feat/total')
        self.git('merge', '-q', '--no-edit', 'main')
        self.assertIn(SAME, self.review(code=1), 'the main line was brought into it')
        self.recorded('--only-records', commit=self.tip())

    def test_r7_with_the_start_unknown_it_is_compared_with_where_it_left_the_main_line(self):
        self.change(proofs=None)
        self.move('in_progress')
        self.assertIsNone(self.proof()['since'])
        self.recorded()
        self.assertIn('this work changes code', self.review('--only-records', code=1))
        self.merged('--ff-only')
        self.assertIn('nobody knows where this work left main: record the review without --only-records', self.review('--only-records', code=1))
        self.recorded()

    def test_r7_the_main_line_is_refused_while_a_branch_of_the_feature_has_work_that_it_lacks(self):
        self.moved()
        behind = 'feat/total has work that main lacks: merge it'
        for named in ('main', 'HEAD', self.tip('main'), self.first):
            self.assertIn(behind, self.review('--revision', named, code=1))
        self.merged()
        self.recorded('--revision', 'main', branch='main', commit=self.tip('main'))
        self.on('feat/total')
        self.commit('later', n_txt='later\n')
        self.assertIn(behind, self.review('--revision', 'main', code=1))

    def test_r7_neither_does_the_branch_of_the_last_review_whatever_its_name(self):
        self.git('branch', '-m', 'feat/total', 'wip')
        self.moved()
        self.recorded('--revision', 'wip', branch='wip')
        self.assertIn('wip has work that main lacks', self.review('--revision', 'main', code=1))
        self.recorded('--revision', self.seen, branch=None)
        self.git('branch', '-D', 'wip')
        self.assertIn(self.seen + ' has work that main lacks', self.review('--revision', 'main', code=1))

    def test_r7_a_work_that_was_reviewed_without_a_branch_has_a_way_out_too(self):
        self.git('branch', '-m', 'feat/total', 'wip')
        self.moved(a_txt=numbered(l3='theirs'))
        self.review('--revision', self.seen)
        self.git('branch', '-D', 'wip')
        self.git('merge', '--squash', self.seen, ok=False)
        self.commit('squashed', a_txt=numbered(l3='both'))
        said = self.review('--revision', 'main', code=1)
        self.assertIn('(`git switch -c feat/total {} && git merge main`)'.format(self.seen), said)
        self.git('switch', '-q', '-c', 'feat/total', self.seen)
        self.git('merge', 'main', ok=False)
        self.commit('main in it', a_txt=numbered(l3='both'))
        self.review('--revision', 'main')

    def test_r7_a_conflict_that_a_squash_solved_is_reviewed_once_the_main_line_is_brought_into_the_branch(self):
        self.moved(a_txt=numbered(l3='theirs'))
        self.git('merge', '--squash', 'feat/total', ok=False)
        solved = self.commit('squashed', a_txt=numbered(l3='both'), b_txt=numbered(l3='ours'), n_txt='new\n')
        said = self.review('--revision', 'main', code=1)
        self.assertIn('bring main into it (`git switch feat/total && git merge main`) and repeat this', said)
        self.on('feat/total')
        self.git('merge', 'main', ok=False)
        self.commit('main in it', a_txt=numbered(l3='both'))
        self.recorded('--revision', 'main', branch='main', commit=solved)

    def left_out(self, first='main', second='feat/total'):
        """A merge of the two that has the files of `first`: `-s ours`, or a conflict solved with that side in each file."""
        return self.git('commit-tree', first + '^{tree}', '-p', first, '-p', second, '-m', 'merged')

    def again(self):
        """The main line is not taken for the work, and what is said to do ends with the work in it."""
        said = self.review('--revision', 'main', code=1)
        self.assertIn('left out all the code of ', said)
        for command in said.split('`')[1].split(' && '):
            self.git(*command.split()[1:], ok=False)
        if self.git('ls-files', '-u'):  # the same conflict
            self.write('a.txt', numbered(l3='ours and theirs'))
            self.git('add', '-A')
            self.git('-c', 'core.editor=true', 'rebase', '--continue')
        self.assertIn('feat/total has work that main lacks', self.review('--revision', 'main', code=1))
        self.merged()
        self.review()
        self.assertEqual(proof_code.received(self.shop, self.proof()['review']['revision'])['commit'], self.tip('main'))
        self.assertIn('ours', self.git('show', 'main:a.txt'))
        self.review('--revision', 'main')

    def test_r7_a_merge_that_left_the_work_out_is_not_the_work(self):
        for theirs in (numbered(l17='theirs'), numbered(l3='theirs')):
            self.git('checkout', '-q', '-B', 'feat/total', self.seen)
            self.git('checkout', '-q', '-B', 'main', self.first)
            self.review()
            self.moved(a_txt=theirs)
            self.git('reset', '-q', '--hard', self.left_out())
            self.again()

    def test_r7_nor_when_the_branch_is_gone(self):
        self.review()
        self.moved()
        self.git('reset', '-q', '--hard', self.left_out())
        self.git('branch', '-D', 'feat/total')
        self.again()

    def part_left_out(self, **more):
        """The main line has a merge without the first commits of the branch, which goes on and is reviewed; its last commit."""
        self.moved(a_txt=numbered(l3='theirs'))
        self.git('reset', '-q', '--hard', self.left_out())
        self.on('feat/total')
        self.commit('it goes on', **more)
        self.review()
        return self.proof()['review']['revision']

    def test_r9_a_first_part_that_a_merge_left_out_is_put_back(self):
        seen = self.part_left_out(d_txt='more\n')
        self.merged()
        for named in ((), ('--revision', 'main')):  # also when the main line is what is reviewed
            told = proof_places.lost(self.shop, seen, 'feat/total', 'feat/total')[0][0] if not named else self.review(*named, code=1)
            self.assertIn('left out all the code of feat/total', told)
        for command in told.split('`')[1].split(' && '):
            self.git(*command.split()[1:], ok=False)
        self.write('a.txt', numbered(l3='ours and theirs'))
        self.git('add', '-A')
        self.git('-c', 'core.editor=true', 'rebase', '--continue')
        self.review()
        self.merged()
        self.assertNotIn('left out', self.move('done', code=1))
        self.assertEqual(self.git('show', 'main:n.txt', 'main:d.txt'), 'new\nmore')
        self.review('--revision', 'main')

    def test_r9_not_when_the_branch_changed_it_after_that_merge_or_nobody_asks(self):
        self.part_left_out(d_txt='more\n')
        self.settings(proofs={'merged': False})
        self.assertNotIn('left out', self.move('done', code=1))
        self.settings()
        self.assertIn('left out all the code of feat/total', self.move('done', code=1), 'before the second merge too')
        self.on('feat/total')
        self.commit('it changes', a_txt=numbered(l3='another'), b_txt=numbered(), n_txt='another\n')
        self.review()
        self.assertNotIn('left out', self.move('done', code=1))

    def test_r9_not_when_a_squash_had_brought_it_before(self):
        self.review()
        self.on('main')
        self.git('merge', '-q', '--squash', 'feat/total')
        self.commit('squashed')
        self.commit('a colleague', a_txt=numbered(l3='after'))
        self.git('reset', '-q', '--hard', self.left_out())
        self.assertNotIn('left out', self.move('done', code=1))
        self.review('--revision', 'main')

    def test_r7_what_the_owner_can_decide_is_said(self):
        self.review()
        self.moved()
        self.git('reset', '-q', '--hard', self.left_out())
        for said in (self.review('--revision', 'main', code=1), self.move('done', code=1)):
            self.assertIn('if main is right without it, the owner decides it: "merged": false until this feature ends', said)
        self.settings(proofs={'merged': False})
        self.review()
        self.assertNotIn('left out', self.move('done', code=1))

    def test_r7_after_the_way_out_the_work_can_change(self):
        self.review()
        self.moved()
        self.git('reset', '-q', '--hard', self.left_out())
        for command in self.review('--revision', 'main', code=1).split('`')[1].split(' && '):
            self.git(*command.split()[1:])
        for name in self.git('diff', '--name-only', 'main').split():
            self.write(name, 'as the review asked\n')
        self.git('commit', '-qam', 'changed')
        self.merged('--no-ff')
        self.review('--revision', 'main')

    def test_r7_one_in_the_branch_is_said_to_who_reviews(self):
        """It looks the same when the main line has the work already, squashed with its conflict solved, and then it is no mistake."""
        for later in (True, False):
            self.git('checkout', '-q', '-B', 'feat/total', self.seen)
            self.git('checkout', '-q', '-B', 'main', self.first)
            self.review()
            self.moved(a_txt=numbered(l3='theirs'))
            self.git('branch', '-f', 'feat/total', self.git('commit-tree', 'main^{tree}', '-p', self.seen, '-p', 'main', '-m', 'brought in'))
            if later:
                self.merged('--ff-only')
            self.assertEqual(self.review('--revision', 'main')['left_out'], ['a.txt', 'b.txt', 'n.txt'], later)

    def test_r7_the_way_out_ends_also_when_the_main_line_had_the_work(self):
        self.moved(a_txt=numbered(l3='theirs'))
        self.git('merge', '--squash', 'feat/total', ok=False)
        self.commit('squashed', a_txt=numbered(l3='both'))
        self.git('reset', '-q', '--hard', self.left_out())
        said = self.review('--revision', 'main', code=1)
        for command in said.split('`')[1].split(' && '):
            self.git(*command.split()[1:], ok=False)
        while self.git('ls-files', '-u'):
            self.git('checkout', '--ours', 'a.txt')  # of a rebase, the main line
            self.git('add', '-A')
            self.git('-c', 'core.editor=true', 'rebase', '--continue', ok=False)
        self.review('--revision', 'main')

    def test_r7_what_a_merge_left_out_in_part_is_said(self):
        self.moved(a_txt=numbered(l3='theirs'))
        self.git('merge', '-q', '--no-ff', '--no-edit', 'feat/total', ok=False)
        self.git('checkout', '--ours', 'a.txt')
        self.commit('merged')
        said = self.review('--revision', 'main')
        self.assertEqual((said['left_out'], self.proof()['review']['left_out']), (['a.txt'], ['a.txt']))

    def test_r7_what_the_main_line_has_by_another_way_was_not_left_out(self):
        self.moved()
        self.git('merge', '-q', '--squash', 'feat/total')
        self.commit('squashed')
        self.merged()
        self.assertNotIn('left_out', self.review('--revision', 'main'))
        self.git('checkout', '-q', '-B', 'main', self.first)
        self.moved()
        self.git('merge', '-q', '-s', 'ours', '--no-edit', 'feat/total')
        self.git('cherry-pick', self.first + '..feat/total')
        self.assertNotIn('left_out', self.review('--revision', 'main'))

    def test_r7_work_done_in_the_main_line_is_recorded_when_it_is_named(self):
        self.git('branch', '-D', 'feat/total')
        commit = self.commit('here', a_txt='ours\n')
        self.assertIn('no branch has the name of total', self.review(code=1))
        self.recorded('--revision', 'main', branch='main', commit=commit)

    def test_r11_what_is_not_committed_is_not_reviewed(self):
        self.on('feat/total')
        self.write('a.txt', 'half\n')
        self.assertIn('has code that is not committed: a.txt. Commit it, and repeat this', self.review(code=1))
        self.git('checkout', '-q', 'a.txt')
        self.recorded()

    def test_r8_each_field_has_something_in_it(self):
        base = ('--feature-id', 'F-1', '--decision')
        for decision in ('approved', 'changes_requested', 'waived'):
            for who, where, words in (('', 'chat', '--reviewer'), ('Ana', ' ', '--evidence-ref'), ('\n', '', '--reviewer')):
                said = self.say('review', *base, decision, '--reviewer', who, '--evidence-ref', where, '--reason', 'x', code=1)
                self.assertIn('a review that is {} needs {}'.format(decision, words), said)

    def test_r8_a_new_review_takes_away_what_closed_it(self):
        self.write('progress/proofs/total.json', json.dumps(dict(self.proof(), closed={'off': []})))
        self.recorded()
        self.assertNotIn('closed', self.proof())

    def test_r8_a_waiver_says_why(self):
        for reason in ((), ('--reason', ''), ('--reason', ' \n')):
            self.assertIn('needs --reason, why it is waived', self.review(*reason, decision='waived', code=1))
        found = self.recorded('--reason', 'two\nlines', decision='waived')
        self.assertEqual((found['decision'], found['reason']), ('waived', 'two lines'))

    def test_r8_nobody_waives_inside_an_order(self):
        """With a team policy too, where the refusal comes before any other."""
        for policy in (False, True):
            if policy:
                self.recorded()
                self.write('.agents/agentic.json', json.dumps({'team_policy': '.agents/team-policy.json'}))
            with mock.patch.dict(os.environ, SMFF_ORDER='o-1'):
                self.assertIn('an order cannot waive a review: the owner does it outside the order', self.review('--reason', 'x', decision='waived', code=1))
                if not policy:
                    for decision in ('changes_requested', 'approved'):
                        self.assertEqual(self.recorded(decision=decision)['decision'], decision)
            self.assertNotIn('an order', self.review('--reason', 'x', decision='waived', code=int(policy)) or '')

    def test_r8_no_other_decision_exists(self):
        for decision in ('ok', 'Approved', ''):
            self.assertIn('--decision is approved, changes_requested or waived', self.review(decision=decision, code=1))

    def test_r8_only_a_feature_in_progress_is_reviewed(self):
        for status in ('pending', 'spec_ready', 'blocked', 'done'):
            self.change(status=status)
            self.assertIn('F-1 is {}: only a feature in progress is reviewed'.format(status), self.review(code=1))

    def test_r8_the_options_of_a_team_are_refused(self):
        for option in ('--role', '--acceptance-evidence'):
            self.assertIn('are for a project with a team_policy: take them out', self.review(option, 'x', code=1))

    def test_r8_a_review_waits_for_another_command(self):
        """It holds the lock of the workflow: a change of the list in between would be lost."""
        with mock.patch.object(proofs, 'review', side_effect=lambda *_args, **_said: {'held': list(safe_fs._held().values())}):
            self.assertEqual(self.review(), {'held': [1]})

    def test_r18_a_wrong_setting_stops_a_review(self):
        self.settings(proofs={'reviews': True})
        self.assertIn("has no 'reviews'", self.review(code=1))

    def test_r8_without_git_the_review_is_of_the_files_that_are_here(self):
        shutil.rmtree(str(self.shop / '.git'))
        for named in (('--revision', 'main'), ('--only-records',)):
            self.assertIn('without Git the review is of the files that are here', self.review(*named, code=1))
        self.review()
        found = self.proof()['review']
        self.assertEqual((found['branch'], found['revision'], found['code']), (None, None, proof_code.code(self.shop)))


if __name__ == '__main__':
    main()
