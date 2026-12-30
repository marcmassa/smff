"""Whether the main line received the work that was reviewed (.agents/lib/proof_code.py): a mistake towards `yes` loses the work of a
colleague, so what is in doubt is not received."""
import subprocess
from unittest import main, mock

from proofs_support import SPEC, WorkTest, numbered, proof_code


class ReceivedTest(WorkTest):
    def received(self, commit=None, after=0, into='main'):
        """The main line has received the work, with this commit."""
        self.assertEqual(proof_code.received(self.shop, self.seen), {'commit': commit or self.tip('main'), 'into': into, 'commits_after_it': after})

    def refused(self):
        """It has not, nor after what comes later: records, nothing, and code of somebody else in the same file and in another."""
        self.assertIsNone(proof_code.received(self.shop, self.seen))
        self.on('main')
        for files in ({'progress/current_md': 'later\n'}, {}, {'c_txt': 'more\n'}, {'a_txt': (self.shop / 'a.txt').read_text() + 'more\n'}):
            self.commit('later', **files)
            self.assertIsNone(proof_code.received(self.shop, self.seen), files)

    def squash(self, **more):
        self.on('main')
        self.git('merge', '-q', '--squash', 'feat/total')
        return self.commit('squashed', **more)

    def rebased(self, onto='main', name='again'):
        self.on(name, new=True, at=('feat/total',))
        self.git('rebase', '-q', onto)
        return self.tip()

    def conflict(self, *how):
        """Merge a branch that is in conflict, and leave it for the caller to solve."""
        self.on('main')
        self.assertEqual(self.command('git', *(how or ('merge', '--no-ff', 'feat/total')), cwd=self.shop, env=self.env, ok=False).returncode, 1)


class YesTests(ReceivedTest):
    def test_r9_a_branch_that_is_not_merged_is_not_received(self):
        self.assertIsNone(proof_code.received(self.shop, self.seen))
        self.moved()
        self.assertIsNone(proof_code.received(self.shop, self.seen))

    def test_r9_a_fast_forward_a_merge_and_a_squash(self):
        for move in (False, True):
            for bring in ((lambda: self.merged('--ff-only')), self.merged, self.squash):
                self.git('reset', '-q', '--hard', self.first)
                if move:
                    self.moved()
                    if bring not in (self.merged, self.squash):
                        continue
                commit = bring()
                self.received(commit)
                self.commit('later', a_txt=numbered(l9='later'))
                self.received(commit, after=1)

    def test_r9_a_rebase_of_several_commits_and_cherry_picks(self):
        for move in (False, True):
            self.git('reset', '-q', '--hard', self.first)
            if move:
                self.moved()
            self.git('cherry-pick', '--allow-empty', self.first + '..feat/total')
            self.received()
        self.git('reset', '-q', '--hard', self.first)
        self.moved()
        commit = self.rebased()
        self.merged('--ff-only', branch='again')
        self.received(commit)
        self.git('reset', '-q', '--hard', 'main~2')
        self.received(self.merged(branch='again'))

    def test_r9_records_between_the_commits_of_a_rebase_do_not_part_them(self):
        self.moved()
        self.git('cherry-pick', self.seen + '~1')
        self.commit('record', **{'progress/current_md': 'x\n'})
        self.git('cherry-pick', self.seen)
        self.received()

    def test_r9_what_origin_received_counts_as_it_was_last_fetched(self):
        server, other = self.root / 'server.git', self.root / 'other'
        self.git('clone', '-q', '--bare', str(self.shop), str(server))
        self.git('remote', 'add', 'origin', str(server))
        self.git('fetch', '-q', 'origin')
        self.git('clone', '-q', str(server), str(other))
        self.commit('a colleague', cwd=other, c_txt='theirs\n')
        self.git('merge', '-q', '--no-ff', '--no-edit', 'origin/feat/total', cwd=other)
        self.git('push', '-q', 'origin', 'main', cwd=other)
        self.assertIsNone(proof_code.received(self.shop, self.seen))
        self.git('fetch', '-q', 'origin')
        self.received(self.tip('origin/main'), into='origin/main')
        self.git('merge', '-q', '--ff-only', 'origin/main')
        self.received()

    def test_r9_a_file_that_the_main_line_renamed(self):
        self.git('mv', 'a.txt', 'z.txt')
        self.moved(c_txt='theirs\n')
        base = self.tip()
        self.git('mv', 'z.txt', 'y.txt')
        self.commit('renamed again')
        for bring in (self.merged, self.squash):
            self.received(bring())
            self.assertIn('ours', (self.shop / 'y.txt').read_text())
            self.git('reset', '-q', '--hard', 'HEAD~1')
        self.assertNotEqual(self.tip(), base)

    def test_r9_a_conflict_only_in_records(self):
        self.on('feat/total')
        self.seen = self.commit('records', **{'progress/current_md': 'ours\n', SPEC + 'tasks_md': 'ours\n', 'feature_list.json': '1\n'})
        self.moved(**{'progress/current_md': 'theirs\n', SPEC + 'tasks_md': 'theirs\n', 'feature_list.json': '2\n', 'a_txt': numbered(l17='theirs')})
        self.conflict()
        self.git('checkout', '--ours', '.')
        self.received(self.commit('merged'))

    def test_r9_a_folder_of_a_larger_repository_and_a_conflict_in_another(self):
        self.on('feat/total')
        self.commit('ours', **{'app/a_txt': 'ours\n', 'other/a_txt': 'ours\n'})
        self.seen = self.tip()
        self.moved(**{'other/a_txt': 'theirs\n', 'app/b_txt': 'theirs\n'})
        self.conflict()
        self.git('checkout', '--theirs', '.')
        self.commit('merged')
        self.assertIsNone(proof_code.received(self.shop, self.seen), 'for the whole repository it is a conflict')
        self.assertEqual(proof_code.received(self.shop / 'app', self.seen)['commit'], self.tip())
        self.write('app/a.txt', 'another\n')
        self.git('add', '-A')
        self.git('commit', '-q', '--amend', '--no-edit')
        self.assertIsNone(proof_code.received(self.shop / 'app', self.seen))

    def test_r9_a_merge_queue(self):
        self.on('feat/other', new=True, at=(self.first,))
        other = self.commit('other', a_txt=numbered(l10='other'))
        for option in ('--no-ff', '--squash'):
            self.on('queue', new=True, at=('main',))
            commits = []
            for branch in ('feat/other', 'feat/total'):
                self.git('merge', '-q', option, *(['--no-edit'] if option == '--no-ff' else []), branch)
                commits.append(self.commit('queued') if option == '--squash' else self.tip())
            self.on('main')
            self.git('merge', '-q', '--ff-only', 'queue')
            self.received(commits[1])
            # With merges Git does not say that the first one was never the main line without the second.
            self.assertEqual(proof_code.received(self.shop, other)['commit'], commits[1 if option == '--no-ff' else 0])
            self.git('reset', '-q', '--hard', self.first)
            self.git('branch', '-q', '-D', 'queue')

    def test_r9_line_endings_and_pointers_of_lfs(self):
        self.on('feat/total')
        self.commit('ours', **{'.gitattributes': '*.win eol=crlf\n*.big filter=large diff=lfs merge=lfs -text\n', 'a.win': numbered(l3='ours'),
                               'a.big': 'oid sha256:1\nsize 1\n'})
        self.seen = self.tip()
        self.git('config', 'filter.large.clean', 'cat')
        self.git('config', 'filter.large.smudge', 'cat')
        self.git('config', 'core.autocrlf', 'true')
        self.moved()
        self.received(self.merged())
        self.assertIn(b'\r\n', (self.shop / 'a.txt').read_bytes() + (self.shop / 'a.win').read_bytes())
        self.git('reset', '-q', '--hard', 'HEAD~1')
        self.received(self.squash())

    def test_r9_the_main_line_brought_into_the_branch_before_the_merge(self):
        for times in (1, 3):
            self.git('reset', '-q', '--hard', self.first)
            self.git('branch', '-q', '-f', 'feat/total', self.seen)
            self.git('reflog', 'expire', '--expire=all', '--all')  # in the same second the second round makes a commit of the first one
            for number in range(times):
                self.moved(**{'a_txt': numbered(l17='theirs {}'.format(number))})
                self.on('feat/total')
                self.git('merge', '-q', '--no-edit', 'main')
            self.merged('--ff-only')
            self.received()  # the main line never had the code of the reviewed commit alone
            self.git('reset', '-q', '--hard', 'main^2')
            self.received(self.merged())

    def test_r10_the_first_code_that_the_main_line_had_with_the_work(self):
        """With more branches after it, Git does not say which merges are of the main line; its own log does, here."""
        self.on('feat/other', new=True, at=(self.first,))
        self.commit('other', d_txt='other\n')
        for bring in ('--ff-only', '--no-ff'):
            self.git('checkout', '-q', '-B', 'main', self.first)
            brought = self.merged(bring)
            later = self.merged(branch='feat/other')
            self.received(brought, after=1)
            self.git('reflog', 'expire', '--expire=all', '--all')
            self.received(later)

    def test_r10_a_merge_made_in_the_branch_of_a_colleague_is_not_yet_in_the_main_line(self):
        self.on('feat/other', new=True, at=(self.first,))
        self.git('merge', '-q', '--no-ff', '--no-edit', 'feat/total')
        self.moved()
        self.on('feat/other')
        self.git('merge', '-q', '--no-edit', 'main')
        self.merged('--ff-only', branch='feat/other')
        self.received()

    def test_r10_nor_a_squash_made_there(self):
        self.on('feat/other', new=True, at=(self.first,))
        self.git('merge', '-q', '--squash', 'feat/total')
        self.commit('squashed')
        self.moved()
        self.on('feat/other')
        self.git('merge', '-q', '--no-edit', 'main')
        self.merged('--ff-only', branch='feat/other')
        self.received()

    def test_r9_work_without_code_has_nothing_to_be_received(self):
        self.on('feat/records', new=True, at=(self.first,))
        self.seen = self.commit('records', **{'progress/current_md': 'x\n'})
        self.moved()
        self.received()
        self.merged(branch='feat/records')
        self.received(self.tip('main^1'), after=1)

    def test_r9_a_merge_after_a_squash_brings_nothing_and_the_squash_did(self):
        self.moved()
        commit = self.squash()
        self.merged('--no-ff')
        self.received(commit, after=1)

    def test_r9_a_title_with_any_character(self):
        self.on('feat/total')
        self.git('commit', '-q', '--amend', '-m', 'one \1 two')
        self.seen = self.tip()
        self.moved()
        self.git('cherry-pick', self.first + '..feat/total')
        self.received()

    def test_r9_a_merge_that_is_reverted_was_received(self):
        commit = self.merged()
        self.git('revert', '--no-edit', '-m', '1', 'HEAD')
        self.received(commit, after=1)


class NoTests(ReceivedTest):
    def test_r9_the_work_of_a_colleague_that_the_merge_lost(self):
        self.moved(a_txt=numbered(l3='theirs'), c_txt='theirs\n')
        before = self.tip()
        self.conflict()
        self.git('checkout', '--theirs', 'a.txt')
        self.commit('merged')
        self.refused()
        self.git('reset', '-q', '--hard', before)
        self.merged('--no-ff', '-X', 'theirs')
        self.refused()
        self.git('reset', '-q', '--hard', before)
        self.git('merge', '-q', '--squash', '-X', 'theirs', 'feat/total')
        self.commit('squashed')
        self.refused()

    def test_r9_the_branch_copied_over_the_main_line(self):
        self.moved()
        before = self.tip()
        self.git('checkout', 'feat/total', '--', '.')
        self.commit('copied')
        self.refused()
        self.git('reset', '-q', '--hard', before)
        self.git('merge', '-q', '-s', 'ours', '--no-commit', 'feat/total')
        self.git('checkout', 'feat/total', '--', '.')
        self.commit('merged')
        self.refused()

    def test_r9_a_binary_in_conflict(self):
        self.on('feat/total')
        self.seen = self.commit('ours', **{'a.bin': b'\0ours'})
        self.moved(**{'a.bin': b'\0theirs'})
        self.conflict()
        self.git('checkout', '--theirs', 'a.bin')
        self.commit('merged')
        self.refused()

    def test_r9_the_main_line_brought_into_the_branch_and_lost_there(self):
        self.moved(a_txt=numbered(l17='theirs'), c_txt='theirs\n')
        for option in ('--ff-only', '--no-ff'):
            self.git('branch', '-q', '-f', 'feat/total', self.seen)
            self.on('feat/total')
            self.git('merge', '-q', '-s', 'ours', '--no-edit', 'main')
            self.merged(option)
            self.assertFalse((self.shop / 'c.txt').exists())
            self.refused()
            self.git('reset', '-q', '--hard', self.first)
            self.moved(a_txt=numbered(l17='theirs'), c_txt='theirs\n')

    def test_r9_a_rebase_that_lost_it_in_its_first_commit(self):
        self.moved(a_txt=numbered(l3='theirs'))
        before = self.tip()
        for between in (False, True):
            self.git('cherry-pick', '-X', 'theirs', self.seen + '~1')
            if between:
                self.commit('other', c_txt='other\n')
            self.git('cherry-pick', self.seen)
            self.refused()
            self.git('reset', '-q', '--hard', before)

    def test_r9_more_code_than_the_reviewed(self):
        self.on('feat/total')
        self.commit('after the review', c_txt='more\n')
        for move in (False, True):
            self.git('checkout', '-q', '-B', 'main', self.first)
            if move:
                self.moved(a_txt=numbered(l17='theirs'))
            before = self.tip()
            for bring in (self.merged, self.squash):
                bring()
                self.refused()
                self.git('reset', '-q', '--hard', before)
        self.git('branch', '-q', '-f', 'feat/total', self.seen)
        self.squash(c_txt='more\n')
        self.refused()

    def test_r9_a_conflict_that_a_person_solved(self):
        self.moved(a_txt=numbered(l3='theirs'))
        before = self.tip()
        self.conflict()
        self.commit('merged', a_txt=numbered(l3='theirs and ours'))
        self.refused()
        self.git('reset', '-q', '--hard', before)
        self.conflict('merge', '--squash', 'feat/total')
        self.commit('squashed', a_txt=numbered(l3='theirs and ours'))
        self.refused()

    def test_r9_a_rebase_without_one_of_its_commits(self):
        self.moved()
        before = self.tip()
        for commit in (self.seen + '~1', self.seen):
            self.git('cherry-pick', commit)
            self.refused()
            self.git('reset', '-q', '--hard', before)

    def test_r9_a_folder_that_the_main_line_renamed(self):
        self.moved(**{'old/a_txt': 'a\n', 'old/b_txt': 'b\n'})
        self.git('checkout', '-q', '-B', 'feat/total')
        self.seen = self.commit('ours', **{'old/c_txt': 'ours\n'})
        self.on('main')
        self.git('mv', 'old', 'new')
        self.commit('renamed')
        self.conflict()
        self.commit('merged')
        self.refused()

    def test_r9_a_folder_that_the_main_line_parted_in_two(self):
        """Git says this conflict in words only: no file is in conflict."""
        self.git('checkout', '-q', '-B', 'feat/total', self.moved(**{'old/{}_txt'.format(name): name * 40 for name in 'abcd'}))
        self.seen = self.commit('ours', **{'old/n_txt': 'ours\n', 'progress/current_md': 'ours\n'})
        for records in ({}, {'progress/current_md': 'theirs\n'}):
            self.on('main')
            for name, new in zip('abcd', 'xxyy'):
                (self.shop / new).mkdir(exist_ok=True)
                self.git('mv', 'old/{}.txt'.format(name), new)
            self.commit('parted', **records)
            self.conflict()
            self.commit('merged')
            (self.shop / 'old').mkdir(exist_ok=True)
            for folder in (self.shop, self.shop / 'old'):
                self.assertIsNone(proof_code.received(folder, self.seen))
            self.git('reset', '-q', '--hard', 'HEAD~2')

    def test_r9_a_conflict_that_git_does_not_place(self):
        commit = self.merged()
        real, said = proof_code._git, subprocess.CompletedProcess([], 1, self.git('rev-parse', commit + '^{tree}').encode() + b'\0\0', b'')
        with mock.patch.object(proof_code, '_git', lambda root, *args: said if args[0] == 'merge-tree' else real(root, *args)):
            self.assertIsNone(proof_code.received(self.shop, self.seen))

    def test_r9_picks_that_lost_it_and_then_a_merge_that_brings_nothing(self):
        self.moved(a_txt=numbered(l3='theirs'))
        self.git('cherry-pick', '-X', 'theirs', self.first + '..feat/total')
        self.merged('--no-ff', '-X', 'theirs')
        self.refused()

    def test_r9_a_merge_of_two_branches_at_once(self):
        self.on('feat/other', new=True, at=(self.first,))
        self.commit('other', c_txt='other\n')
        self.moved(d_txt='theirs\n')
        self.git('merge', '-q', '--no-edit', 'feat/other', 'feat/total')
        self.assertEqual(self.tip('HEAD^@').count('\n'), 2, 'it has three parents')
        self.refused()

    def test_r9_a_clone_without_the_commit_or_with_a_part_of_the_history(self):
        self.merged()
        clone = self.root / 'clone'
        self.git('clone', '-q', '--depth', '1', 'file://' + str(self.shop), str(clone))
        self.assertRaisesRegex(ValueError, 'does not have the reviewed commit: run git fetch origin ' + self.seen, proof_code.received, clone, self.seen)
        self.git('fetch', '-q', '--depth', '1', 'origin', self.seen, cwd=clone)
        self.assertRaisesRegex(ValueError, 'git fetch --unshallow', proof_code.received, clone, self.seen)

    def test_r9_a_git_that_does_not_know_how_to_do_it_is_said(self):
        self.merged()
        old = subprocess.CompletedProcess([], 129, b'', b"error: unknown option `write-tree'\n")
        real = proof_code._git
        with mock.patch.object(proof_code, '_git', lambda root, *args: old if args[0] == 'merge-tree' else real(root, *args)):
            self.assertRaisesRegex(ValueError, 'needs Git 2.38 or later: update it, or write "merged": false', proof_code.received, self.shop, self.seen)


if __name__ == '__main__':
    main()
