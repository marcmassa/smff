"""How a feature ends in a project without a team policy (.agents/lib/proofs.py): everything that is missing in one refusal, each with a way
out that never closes what the main line lacks."""
import re
import shlex
import shutil
from unittest import main, mock

from end_support import CHANGES, UNMERGED, UNREVIEWED, UNRUN, UNSEEN, EndTest
from proofs_support import SPEC, numbered, proof_runs
import optional
import workflow_ops


class MissingTests(EndTest):
    def test_r13_everything_that_is_missing_is_said_at_once_with_its_way_out(self):
        said = self.lacks(UNREVIEWED, UNMERGED, UNRUN)
        self.assertEqual(said.count('\n  - '), 3)
        self.assertIn('F-1 cannot be done yet:\n', said)
        self.assertIn('`./.agents/bootstrap.sh workflow-review --feature-id F-1 --decision approved --reviewer "<who>"', said)
        self.assertIn('main has not received feat/total as it was reviewed. If it is not merged: `git switch main && git merge --no-ff feat/total`', said)
        self.assertIn('the code of feat/total: `./check.sh --quiet`', said)

    def test_r13_each_one_alone_and_then_none(self):
        self.passes('feat/total')
        self.lacks(UNREVIEWED, UNMERGED)
        self.review()
        self.lacks(UNMERGED)
        self.moved()
        self.merged()
        self.assertIn('passed on main: `git switch main && ./check.sh --quiet`', self.lacks(UNRUN))
        self.passes()
        self.ends()

    def test_r2_what_closed_it_is_written(self):
        self.settings(quality_checks=[{'id': 'build', 'command': ['x']}, {'id': 'ios', 'command': ['x'], 'required': False}])
        self.review()
        self.moved()
        merge = self.merged()
        self.passes()
        self.commit('later', c_txt='later\n')
        self.git('branch', 'feat/total-2', self.first)
        self.on('feat/total-2')
        self.commit('more', z_txt='z\n')
        self.assertEqual(self.ends(), {
            'off': [], 'merged': {'commit': merge, 'into': 'main', 'commits_after_it': 1}, 'not_in_the_main_line': 'the worktree shop (feat/total-2)',
            'checks': {'commit': merge, 'at': '2026-12-26T10:00:00Z', 'full': False}, 'project_checks': 2, 'not_required': ['ios']})
        self.assertEqual(self.proof()['review']['revision'], self.seen)

    def test_r2_stopped_between_the_file_and_the_status_it_can_be_repeated(self):
        self.review()
        self.merged()
        self.passes()
        with mock.patch.object(workflow_ops, 'write_state_json', side_effect=OSError('stopped')), self.assertRaises(OSError):
            workflow_ops.mutate_transition(self.shop, 'F-1', 'done')
        self.assertEqual((self.feature()['status'], 'closed' in self.proof()), ('in_progress', True))
        self.ends()

    def test_r13_validate_says_the_same_and_changes_nothing(self):
        ask = ('validate', '--feature-id', 'F-1', '--target', 'done')
        self.assertEqual(self.say(*ask, code=1), self.move('done', code=1))
        self.review()
        self.merged()
        self.passes()
        before = self.records()
        self.assertEqual(self.say(*ask)['closed']['merged']['into'], 'main')
        self.assertEqual(self.records(), before)

    def test_r10_the_transition_starts_no_check(self):
        for name in ('check.sh', 'hooks/run-hooks.sh'):
            self.write(name, '#!/bin/sh\ntouch ran\n')
            (self.shop / name).chmod(0o755)
        self.lacks(UNREVIEWED, UNMERGED, UNRUN)
        self.assertFalse((self.shop / 'ran').exists())

    def test_r11_a_review_that_asked_for_changes_closes_nothing(self):
        self.merged()
        self.passes()
        self.review(decision='changes_requested')
        self.assertIn(CHANGES + ' (chat): commit them', self.lacks(CHANGES))
        self.review('--reason', 'they are small', decision='waived')
        self.ends()

    def test_r12_a_start_that_was_not_noted_does_not_end(self):
        self.review()
        self.merged()
        self.passes()
        self.change(proofs=None)
        self.assertIn('its start was not noted: note it with `', self.move('done', code=1))
        self.move('in_progress')
        self.lacks(UNREVIEWED)
        self.review()
        self.ends()
        self.change(status='in_progress')
        (self.shop / 'progress/proofs/total.json').unlink()
        self.assertIn('progress/proofs/total.json is lost', self.move('done', code=1))

    def test_r6_without_a_review_and_without_a_branch_it_says_where_there_is_work(self):
        self.git('branch', '-m', 'feat/total', 'wip')
        said = self.lacks(UNREVIEWED)
        self.assertIn('no branch has the name of total: say which one has the work with --revision', said)
        self.assertIn('main lacks in: wip', said)


class ChecksTests(EndTest):
    def test_r10_a_run_on_the_branch_is_enough_when_the_main_line_had_not_moved(self):
        self.review()
        self.passes('feat/total')
        self.merged()
        self.ends()

    def test_r10_and_not_when_it_had(self):
        self.review()
        self.passes('feat/total')
        self.moved()
        self.merged()
        self.lacks(UNRUN)

    def test_r10_nor_when_the_main_line_was_brought_into_the_branch_after_its_run(self):
        for full in (False, True):
            self.git('checkout', '-q', '-B', 'main', self.first)
            self.git('branch', '-f', 'feat/total', self.seen)
            self.settings(verification={'require_full_before_done': full})
            optional.installed.side_effect = lambda module: True
            self.review()
            self.passes('feat/total', full=True)
            self.moved()
            self.on('feat/total')
            self.git('merge', '-q', '--no-edit', 'main')
            self.merged('--ff-only')
            self.lacks(UNRUN)
            self.passes(full=True)
            self.passes(passed=False)
            self.lacks(UNRUN)
        self.passes(full=True)
        self.ends()

    def test_r10_nor_when_the_main_line_had_that_code_and_lost_it(self):
        """Its log still has the commit; what this line has now came with a later merge."""
        for undo in ((('reset', '-q', '--hard', self.first),), (('checkout', '-q', '--detach'), ('update-ref', 'refs/heads/main', self.first)),
                     (('commit', '-q', '--amend', '-m', 'other words', '--date=2026-01-01T10:00:00Z'),),
                     (('branch', '-f', 'far', self.first), ('checkout', '-q', 'far'), ('commit', '-q', '--allow-empty', '-m', 'of the server'),
                      ('checkout', '-q', 'main'), ('rebase', '-q', '--force-rebase', '--onto', 'far', self.first))):
            self.git('checkout', '-q', '-B', 'main', self.first)
            self.git('branch', '-f', 'feat/total', self.seen)
            self.review()
            self.merged('--ff-only')
            self.passes()
            for one in undo:
                self.git(*one)
            self.moved(c_txt='theirs\n')
            self.on('feat/total')
            self.git('merge', '-q', '--no-edit', 'main')
            self.merged('--ff-only')
            self.lacks(UNRUN)
        self.passes()
        self.ends()

    def test_r10_a_later_commit_of_the_main_line_that_passed_is_enough(self):
        self.review()
        self.moved()
        self.merged()
        self.passes(self.commit('later', c_txt='later\n'))
        self.commit('and later', c_txt='and later\n')
        self.ends()

    def test_r10_one_of_before_is_not_nor_a_pass_that_failed_later(self):
        self.review()
        self.passes(self.moved())
        self.merged()
        self.lacks(UNRUN)
        self.passes()
        self.passes(passed=False)
        self.lacks(UNRUN)

    def test_r10_when_only_whole_ones_count(self):
        self.settings(verification={'require_full_before_done': True})
        optional.installed.side_effect = lambda module: True  # the setting is of `factory`
        self.review()
        self.assertIn('If it is not merged: `./.agents/bootstrap.sh integrate feat/total`;', self.lacks(UNMERGED, UNRUN))
        self.merged()
        self.passes()
        self.assertIn('`git switch main && ./check.sh --full --quiet`', self.lacks(UNRUN))
        self.passes(full=True)
        self.assertTrue(self.ends()['checks']['full'])

    def test_r10_a_record_that_is_written_later_makes_nothing_old(self):
        self.review()
        self.passes('feat/total')
        self.on('feat/total')
        self.git('add', '-f', 'feature_list.json', SPEC + 'tasks.md')
        self.git('commit', '-qm', 'the records')
        self.merged('--ff-only')
        self.ends()


class SeenTests(EndTest):
    def test_r11_code_after_the_review_is_not_closed(self):
        self.review()
        self.passes('feat/total')
        self.on('feat/total')
        self.commit('later', n_txt='later\n')
        self.assertIn('look at git diff {} feat/total. Have it reviewed'.format(self.seen[:12]), self.lacks(UNSEEN, UNMERGED))
        self.merged()
        self.passes()
        self.lacks(UNSEEN, UNMERGED)
        self.review()
        self.ends()

    def test_r11_nor_what_is_not_committed(self):
        self.review()
        self.merged()
        self.passes()
        self.on('feat/total')
        self.write('n.txt', 'half\n')
        self.assertIn('the worktree shop has code that is not committed: n.txt', self.move('done', code=1))

    def test_r11_nor_the_later_commits_of_a_branch_that_is_gone(self):
        self.review()
        self.on('feat/total')
        self.commit('later', n_txt='later\n')
        self.merged('--ff-only')
        self.passes()
        self.git('branch', '-D', 'feat/total')
        self.assertIn('went on from the reviewed commit with more code', self.move('done', code=1))
        self.review('--revision', 'main')
        self.ends()

    def test_r11_two_features_in_a_branch_are_each_reviewed_at_its_end(self):
        self.write('feature_list.json', (self.shop / 'feature_list.json').read_text().replace('"features"', '"rules": {"maxConcurrent": 2}, "features"'))
        self.review()
        self.on('feat/total')
        self.commit('the other one', z_txt='z\n')
        self.begin('F-2')
        self.review('--revision', 'feat/total', feature='F-2')
        self.merged()
        self.passes()
        self.lacks(UNSEEN, UNMERGED, UNRUN)
        self.review()
        for feature in ('F-1', 'F-2'):
            self.ends(feature=feature)


class AdviceTests(EndTest):
    """What a refusal says to run is run as it is written, one way and another, until the feature is done or nothing is new: it is never
    done without its work in the main line."""
    DEPTH = 4

    def state(self):
        return (self.git('for-each-ref'), self.git('status', '--porcelain'), str(self.records()), str(proof_runs.runs(self.shop)))

    def run_as_written(self, text):
        """The commands between `...`; False when Git refuses one."""
        for command in text.split(' && '):
            words = shlex.split(command)
            if words[0] == 'git':
                if self.command(*words, cwd=self.shop, ok=False).returncode:
                    return False
            elif words[0] == './check.sh':
                self.passes('HEAD', full='--full' in words)
            else:
                self.assertEqual(words[0], './.agents/bootstrap.sh')
                with mock.patch.object(self, 'assertEqual'):  # it can be refused
                    try:
                        self.say(words[1][len('workflow-'):], *words[2:])
                    except ValueError:  # what it printed is not a result
                        return False
        return True

    def explore(self, holds):
        """Every way out of every refusal; the ways that ended."""
        saved, seen, ended = self.root / 'saved', set(), []

        def go(depth, way):
            if self.state() in seen:
                return
            seen.add(self.state())
            place = saved / str(len(seen))
            shutil.copytree(str(self.shop), str(place), symlinks=True)
            try:
                self.move('done', code=1)
            except AssertionError:
                self.assertEqual(self.feature()['status'], 'done')
                self.assertTrue(holds(), way)
                ended.append(way)
                return
            if depth:
                for text in dict.fromkeys(re.findall('`([^`]+)`', self.move('done', code=1))):
                    if self.run_as_written(text):
                        go(depth - 1, way + [text])
                    shutil.rmtree(str(self.shop))
                    shutil.copytree(str(place), str(self.shop), symlinks=True)
        go(self.DEPTH, [])
        return ended

    def holds(self):
        """The main line has the work and that of the colleague, whatever the order."""
        found = self.git('show', 'main:a.txt') + self.git('show', 'main:b.txt')
        return found.count('ours') == 2

    def test_r13_of_a_branch_that_is_not_merged(self):
        self.moved()
        ended = self.explore(self.holds)
        self.assertTrue(ended, 'there is a way to the end')
        self.assertTrue(all('git merge' in ' '.join(way) for way in ended), ended)

    def test_r13_of_one_that_was_reviewed_with_another_name(self):
        self.git('branch', '-m', 'feat/total', 'wip')
        self.review('--revision', 'wip')
        self.moved()
        self.assertTrue(self.explore(self.holds))

    def test_r13_of_one_that_was_merged_with_a_conflict_solved_by_hand(self):
        self.review()
        self.moved(a_txt=numbered(l3='theirs'))
        self.git('merge', 'feat/total', ok=False)
        self.commit('solved', a_txt=numbered(l3='ours and theirs'))
        self.assertTrue(self.explore(self.holds))


if __name__ == '__main__':
    main()
