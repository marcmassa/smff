"""Where there is work, and which one is of a feature: branches, worktrees and the folders that are no worktree any more
(.agents/lib/proof_places.py)."""
import shutil
import subprocess
from unittest import main, mock

from proofs_support import SPEC, ProofTest, WorkTest, proof_code, proof_places


class LostWorkTests(ProofTest):
    def test_git_paths_keep_a_trailing_newline(self):
        import git_state
        project = self.root / 'shop\n'
        self.command('git', 'init', '-q', project)
        git_state.require_repository(project)

    def test_the_common_git_folder_keeps_a_trailing_newline(self):
        import git_state
        result = subprocess.CompletedProcess([], 0, b'data\n\n', b'')
        with mock.patch.object(git_state, '_git', return_value=result):
            self.assertEqual(git_state.common_folder(self.root), self.root / 'data\n')

    def test_r9_many_merges_still_include_a_first_part_older_than_the_search_for_squashes(self):
        # The feature is still separate, but the oldest merge took one of its earlier commits.
        merges = ['m{} m{} side{}'.format(i, i - 1, i) for i in range(800, 0, -1)]
        sides = ['side' + str(i) for i in range(2, 801)]

        def history(root, *args):
            if 'work' in args:
                return ''
            return '\n'.join(merges if '--merges' in args else sides)

        with mock.patch.object(proof_places, '_said', history), mock.patch.object(
                proof_places, 'is_ancestor', side_effect=lambda root, a, b: a == 'side1') as asks:
            self.assertEqual(proof_places._joins(self.shop, 'work', ['m800']), [(True, 'm0', 'side1', 'm1')])
        self.assertLess(asks.call_count, 10, 'a separate Git process for every merge')

    def test_r9_after_a_fast_forward_only_a_side_without_the_work_can_have_left_it_out(self):
        # Of the two branches merged after work, only one branched before it.
        def history(root, *args):
            if '--merges' in args:
                return 'tip m later\nm work early'
            return 'tip m later' + ('' if '--ancestry-path' in args else ' early')

        with mock.patch.object(proof_places, '_said', history), mock.patch.object(proof_places, '_came', return_value=('work', None)), \
                mock.patch.object(proof_places, 'is_ancestor', side_effect=lambda root, a, b: a == 'work' and b in ('tip', 'later')):
            self.assertEqual(proof_places._joins(self.shop, 'work', ['tip']), [(False, 'early', 'work', 'm')])

    def test_r13_the_owner_is_told_where_the_merge_setting_goes(self):
        lost = ({'code.py'}, ('b' * 40, 'a' * 40))
        with mock.patch.object(proof_places, 'main_line', return_value='main'), \
                mock.patch.object(proof_places, '_tips', return_value={'main': 'tip'}), \
                mock.patch.object(proof_places, 'left_out', return_value=lost):
            [reason], files = proof_places.lost(self.shop, 'work', 'total', 'feat/total')
        self.assertIn('"merged": false', reason)
        self.assertIn('"proofs" in .agents/agentic.json', reason)
        self.assertEqual(files, {'code.py'})


class PlaceTests(WorkTest):
    def refused(self, feature='total'):
        """What is said when nobody can know which one is the work: (why, the places)."""
        with self.assertRaises(ValueError) as refused:
            proof_places.work(self.shop, feature)
        why, _, places = str(refused.exception).partition(': say which one has the work with --revision <branch or commit>. There is work that main lacks in: ')
        return why, places.split('; ')

    def test_r6_the_branch_with_the_name_of_the_feature(self):
        self.git('branch', 'feat/total-2')
        self.git('branch', 'subtotal')
        self.assertEqual(proof_places.work(self.shop, 'total'), ('feat/total', self.seen))
        self.git('branch', '-m', 'feat/total', 'total')
        self.assertEqual(proof_places.work(self.shop, 'total'), ('total', self.seen))
        self.git('update-ref', 'refs/remotes/origin/total', self.first)
        self.assertEqual(proof_places.work(self.shop, 'total'), ('total', self.seen), 'here and in origin it is one')
        self.git('branch', '-D', 'total')
        self.assertEqual(proof_places.work(self.shop, 'total'), ('total', self.first))

    def test_r6_none_or_several_are_refused_with_the_places(self):
        self.assertEqual(self.refused('greeting'), ('no branch has the name of greeting', ['feat/total']))
        self.git('branch', 'fix/total', self.first)
        self.assertEqual(self.refused(), ('more than one branch has the name of total: feat/total, fix/total', ['feat/total']))
        self.merged()
        self.assertEqual(self.refused()[1], ['no place that Git knows'])
        self.assertEqual(self.refused('main')[0], 'no branch has the name of main', 'the main line is not the work')

    def test_r6_one_that_is_named(self):
        self.git('branch', 'wip', self.seen + '~1')
        for named, found in (('wip', ('wip', self.tip('wip'))), ('main', ('main', self.first)), ('feat/total', ('feat/total', self.seen)),
                             (self.seen, ('feat/total', self.seen)), ('feat/total~1', ('feat/total', self.tip('wip')))):
            self.assertEqual(proof_places.work(self.shop, 'total', named), found, named)
            self.assertEqual(proof_places.work(self.shop, 'greeting', named), (found[0] if named in ('wip', 'main', 'feat/total') else None, found[1]), named)
        self.git('update-ref', 'refs/remotes/origin/far', self.seen)
        self.assertEqual(proof_places.work(self.shop, 'total', 'far'), ('far', self.seen))
        self.assertEqual(proof_places.work(self.shop, 'total', 'origin/far'), ('far', self.seen))
        self.git('tag', 'wip', self.first)
        self.assertEqual(proof_places.work(self.shop, 'total', 'wip'), ('wip', self.tip('refs/heads/wip')), 'not the tag')
        for named in ('nothing', '--all', '--since=today', 'feat', self.seen[:-1] + 'g'):
            self.assertRaisesRegex(ValueError, 'is not a branch or a commit of this repository', proof_places.work, self.shop, 'total', named)

    def test_r6_each_place_that_has_work_the_worktrees_first_and_the_newest_first(self):
        def at(day):
            self.env.update(GIT_COMMITTER_DATE='2027-01-{:02} 10:00:00 +0000'.format(day), GIT_AUTHOR_DATE='2026-01-01 10:00:00 +0000')
        trees = {name: self.root / name for name in ('old', 'loose', 'dirty', 'verified')}
        for day, (name, folder) in enumerate(trees.items(), 2):
            at(day)
            self.git('worktree', 'add', '-q', *(['-b', 'feat/old'] if name == 'old' else ['--detach']), str(folder), 'main')
            if name != 'dirty':
                self.commit(name, cwd=folder, **{name + '_txt': 'x\n'})
        self.write('new.txt', 'x\n', trees['dirty'])
        self.write('.harness/verification-tree', '', trees['verified'])
        at(8)
        self.on('wip', new=True)
        self.commit('wip', w_txt='x\n')
        self.git('update-ref', 'refs/remotes/origin/far', self.tip())
        self.git('update-ref', 'refs/remotes/origin/wip', self.first)
        self.on('main')
        self.git('branch', '-D', 'wip')
        at(9)
        self.on('z/new', new=True)
        self.commit('new', v_txt='x\n')
        at(1)
        self.on('a/oldest', new=True, at=('main',))
        self.commit('oldest', u_txt='x\n')
        self.on('main')
        self.git('branch', 'empty')
        self.git('symbolic-ref', 'refs/remotes/origin/HEAD', 'refs/remotes/origin/far')
        self.git('branch', '-D', 'feat/total')
        loose = 'the worktree loose (no branch, at {})'.format(self.git('rev-parse', '--short=12', 'HEAD', cwd=trees['loose']))
        dirty = 'the worktree dirty (no branch, at {}, not committed: new.txt)'.format(self.first[:12])
        self.assertEqual(self.refused()[1], [loose, 'the worktree old (feat/old)', dirty, 'z/new', 'origin/far', 'a/oldest'])

    def test_r6_what_the_main_line_has_with_another_commit_is_not_a_place(self):
        self.moved()
        self.git('merge', '-q', '--squash', 'feat/total')
        self.commit('squashed')
        self.on('feat/records', new=True, at=(self.first,))
        self.commit('records', **{'progress/current_md': 'x\n', SPEC + 'tasks_md': 'x\n'})
        self.on('main')
        self.assertEqual(self.refused('greeting')[1], ['no place that Git knows'])
        self.write('scratch.txt', 'x\n')
        self.assertEqual(self.refused('greeting')[1], ['the worktree shop (main, not committed: scratch.txt)'])

    def test_r6_a_worktree_of_a_folder_of_a_larger_repository_has_its_own_name(self):
        self.commit('app', **{'app/a_txt': 'x\n'})
        self.git('worktree', 'add', '-q', '-b', 'feat/app', str(self.root / 'tree'))
        self.write('app/b.txt', 'x\n', self.root / 'tree')
        self.write('b.txt', 'x\n')
        self.assertEqual(proof_places.elsewhere(self.shop / 'app'), ['the worktree tree (feat/app, not committed: b.txt)'])

    def places(self, root=None):
        return proof_places.elsewhere(root or self.shop)

    def test_r6_a_git_folder_in_another_place(self):
        apart, tree = self.root / 'apart', self.root / 'tree'
        self.git('clone', '-q', '--separate-git-dir', str(self.root / 'apart.git'), str(self.shop), str(apart))
        self.write('new.txt', 'x\n', apart)
        said = ['the worktree apart (main, not committed: new.txt)', 'origin/feat/total']
        self.assertEqual(self.places(apart), said)
        self.git('worktree', 'add', '-q', '--detach', str(tree), cwd=apart)
        self.assertEqual(self.places(apart), said)
        self.assertEqual(self.places(tree), said[1:], 'from another worktree Git does not know where the first one is')
        whole = self.root / 'whole'
        whole.mkdir()
        self.git('init', '-q', '-b', 'main', cwd=whole)
        self.git('-c', 'protocol.file.allow=always', 'submodule', '--quiet', 'add', str(self.shop), 'part', cwd=whole)
        self.write('new.txt', 'x\n', whole / 'part')
        self.assertEqual(self.places(whole / 'part')[0], 'the worktree part (main, not committed: new.txt)')

    def test_r11_a_folder_that_is_typed_with_other_capitals(self):
        typed = self.shop.with_name(self.shop.name.swapcase())
        if not typed.exists():
            self.skipTest('here it is another folder')
        self.on('feat/total')
        self.write('n.txt', 'not committed\n')
        self.assertEqual(proof_places.uncommitted(typed, self.seen, 'feat/total'), proof_places.uncommitted(self.shop, self.seen, 'feat/total'))
        self.assertEqual(len(proof_places.uncommitted(typed, self.seen, 'feat/total')), 1)

    def test_r6_a_worktree_whose_folder_is_gone(self):
        self.git('worktree', 'add', '-q', '-b', 'feat/gone', str(self.root / 'gone'), self.first)
        shutil.rmtree(str(self.root / 'gone'))
        self.assertEqual(self.refused('greeting')[1], ['feat/total'])

    def test_r6_a_folder_that_is_no_worktree_any_more(self):
        for folder in (self.root / 'old', self.shop / '.harness/old'):  # the second one is in another worktree
            self.git('worktree', 'add', '-q', '-b', folder.parent.name.strip('.') + '/old', str(folder), 'main')
            shutil.rmtree(str(folder))
            self.write('left.txt', 'x\n', folder)
        with (self.shop / '.git/info/exclude').open('a') as exclude:
            exclude.write('/.harness/\n')
        self.assertEqual(self.places(), ['feat/total'])
        self.git('init', '-q', '-b', 'main', cwd=self.root / 'old')
        self.assertEqual(self.places(), ['feat/total'], 'nor one that is of another repository now')

    def test_r6_a_line_break_in_the_folder_of_a_worktree(self):
        folder = self.root / 'a\nb\n\nc'
        self.git('worktree', 'add', '-q', '-b', 'feat/new', str(folder), 'main')
        self.write('new.txt', 'x\n', folder)
        said = ['the worktree a?b??c (feat/new, not committed: new.txt)', 'feat/total']
        self.assertEqual(self.places(), said)
        real = proof_places._git
        old = subprocess.CompletedProcess([], 129, b'', b'usage')
        with mock.patch.object(proof_places, '_git', lambda root, *args: old if args[:2] == ('worktree', 'list') and '-z' in args else real(root, *args)):
            self.assertRaisesRegex(ValueError, 'a worktree has a line break in its folder: move it, or update Git to 2.36', self.places)
            self.git('worktree', 'remove', '--force', str(folder))
            self.assertEqual(self.places(), said[1:])

    def test_r6_names_with_characters_that_a_terminal_obeys(self):
        self.git('branch', '-D', 'feat/total')
        self.on('x;touch${IFS}y;/total', new=True, at=(self.seen,))
        self.on('main')
        self.git('branch', 'z\u009b2J/total', self.seen)
        with (self.shop / '.git/packed-refs').open('wb') as packed:
            packed.write(b'# pack-refs with: peeled fully-peeled sorted \n' + self.seen.encode() + b' refs/remotes/origin/caf\xe9\n')
        why, places = self.refused()
        self.assertEqual(why, 'more than one branch has the name of total: x;touch${IFS}y;/total, z?2J/total')
        self.assertEqual(sorted(places), ['origin/caf?', 'x;touch${IFS}y;/total', 'z?2J/total'])
        said = proof_places.unseen(self.shop, self.first, 'x;touch${IFS}y;/total') + proof_places.unseen(self.shop, self.first, 'z\u009b2J/total')
        self.assertEqual([one.partition('look at ')[2] for one in said], [
            "git diff {} 'x;touch${{IFS}}y;/total'".format(self.first[:12]), 'git diff {} {}'.format(self.first[:12], self.seen)])
        self.assertTrue(all(one.isprintable() for one in said))

    def test_r6_not_more_than_ten_places(self):
        for number in range(12):
            self.on('b{}'.format(number), new=True, at=(self.first,))
            self.commit('b', a_txt='{}\n'.format(number))
        self.on('main')
        self.assertEqual(len(self.refused('greeting')[1]), 10)

    def test_r7_where_the_work_left_the_main_line(self):
        self.assertEqual(proof_code.left_at(self.shop, self.seen), self.first)
        moved = self.moved()
        self.assertEqual(proof_code.left_at(self.shop, self.seen), self.first)
        self.merged()
        self.moved(d_txt='later\n')
        self.assertEqual(proof_code.left_at(self.shop, self.seen), self.first, 'also when it is merged')
        self.assertIsNone(proof_code.left_at(self.shop, moved), 'a commit of the main line itself')
        self.git('checkout', '-q', '-B', 'feat/total', self.seen)
        self.git('merge', '-q', '--no-edit', moved)
        self.assertEqual(proof_code.left_at(self.shop, 'feat/total'), moved)

    def test_r7_with_two_places_where_it_left_the_time_of_the_commits_does_not_matter(self):
        for days in ((3, 4), (4, 3)):
            self.git('checkout', '-q', '-B', 'main', self.first)
            for day, branch in zip(days, ('main', 'feat/total')):
                self.on(branch)
                if branch == 'feat/total':
                    self.git('reset', '-q', '--hard', self.first)
                self.env['GIT_COMMITTER_DATE'] = '2027-01-0{} 10:00:00 +0000'.format(day)
                self.commit('work', **({'c_txt': 'c\n'} if branch == 'main' else {'n_txt': 'n\n'}))
            moved, seen = self.tip('main'), self.tip('feat/total')
            self.merged()
            self.on('feat/total')
            self.git('merge', '-q', '--no-edit', moved)
            self.assertEqual(proof_code.left_at(self.shop, 'feat/total'), moved, days)
            self.assertEqual(proof_places.unseen(self.shop, seen, 'feat/total'), [], days)


if __name__ == '__main__':
    main()
