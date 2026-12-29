"""Which branch is the main line, and what the branch has after its review (.agents/lib/proof_code.py)."""
import os
from unittest import main, mock

from proofs_support import SPEC, ProofTest, WorkTest, numbered, proof_code, proof_places


class MainLineTests(ProofTest):
    def setUp(self):
        super().setUp()
        self.git('init', '-q', '-b', 'main')
        self.commit('start', a_txt='one\n')
        clean = mock.patch.dict(os.environ)
        clean.start()
        self.addCleanup(clean.stop)
        os.environ.pop('HARNESS_MAIN_BRANCH', None)

    def refused(self, why):
        with self.assertRaises(ValueError) as refused:
            proof_code.main_line(self.shop)
        self.assertEqual(str(refused.exception), why + ': write "main_line", the branch that receives finished work, in "proofs" in .agents/agentic.json')

    def test_r18_the_only_one_that_there_is(self):
        for name in ('main', 'master', 'trunk', 'develop'):
            self.git('branch', '-q', '-M', name)
            self.git('branch', '-q', '-f', 'feat/main')
            self.assertEqual(proof_code.main_line(self.shop), name)

    def test_r18_with_several_the_settings_say_it_or_the_variable(self):
        self.git('branch', 'develop')
        self.refused('more than one branch can be the main line: main, develop')
        with mock.patch.dict(os.environ, {'HARNESS_MAIN_BRANCH': 'main'}):
            self.assertEqual(proof_code.main_line(self.shop), 'main')
            self.settings(proofs={'main_line': 'develop'})
            self.assertEqual(proof_code.main_line(self.shop), 'develop')
        self.assertEqual(proof_code.main_line(self.shop), 'develop')

    def test_r18_one_that_is_only_in_origin_counts(self):
        self.git('update-ref', 'refs/remotes/origin/main', 'HEAD')
        self.git('symbolic-ref', 'refs/remotes/origin/HEAD', 'refs/remotes/origin/main')
        self.assertEqual(proof_code.main_line(self.shop), 'main')
        self.git('update-ref', 'refs/remotes/origin/develop', 'HEAD')
        self.refused('more than one branch can be the main line: main, develop')
        self.settings(proofs={'main_line': 'develop'})
        self.assertEqual(proof_code.main_line(self.shop), 'develop')

    def test_r18_none_and_one_that_is_not_there(self):
        self.git('branch', '-q', '-M', 'product')
        self.refused('no branch is called main, master, trunk, develop')
        self.settings(proofs={'main_line': 'production'})
        self.refused('there is no branch production')
        self.settings(proofs={'main_line': 'product'})
        self.assertEqual(proof_code.main_line(self.shop), 'product')


class AfterTests(WorkTest):
    """What the branch has after the commit that was reviewed, `self.seen`."""

    def left(self, branch='feat/total'):
        return proof_places.unseen(self.shop, self.seen, branch)

    def unseen(self, name='feat/total'):
        return ['{} has code that nobody reviewed: look at git diff {} {}'.format(name, self.seen[:12], name)]

    def test_r11_a_record_is_nothing_new_and_a_commit_is(self):
        self.assertEqual(self.left(), [])
        self.on('feat/total')
        self.commit('record', **{'progress/current_md': 'x\n', SPEC + 'tasks_md': 'x\n'})
        self.assertEqual(self.left(), [])
        self.commit('code', a_txt='x\n')
        self.assertEqual(self.left(), self.unseen())
        self.merged()
        self.assertEqual(self.left(), self.unseen(), 'also when it is merged')

    def test_r11_a_commit_merged_after_the_reviewed_one_was(self):
        self.moved()
        self.merged()
        self.on('feat/total')
        self.commit('code', c_txt='x\n', d_txt='x\n')
        self.git('merge', '-q', '-X', 'theirs', '--no-edit', 'main')
        self.assertEqual(self.left(), self.unseen())
        self.merged()
        self.assertEqual(self.left(), self.unseen())

    def test_r11_a_rebase_on_the_main_line(self):
        self.moved()
        self.on('feat/total')
        self.git('rebase', '-q', 'main')
        self.assertEqual(self.left(), [])
        self.merged('--ff-only')
        self.assertEqual(self.left(), [])
        self.git('update-ref', 'refs/remotes/origin/feat/total', self.seen + '~1')
        self.assertEqual(self.left(), [], 'what origin has is from before the review')
        self.on('feat/total')
        self.commit('code', d_txt='x\n')
        self.assertEqual(self.left(), self.unseen())
        self.merged('--ff-only')
        self.assertEqual(self.left(), self.unseen())

    def test_r11_the_main_line_brought_in(self):
        for number in range(3):
            self.moved(a_txt=numbered(l17='theirs {}'.format(number)))
            self.on('feat/total')
            self.git('merge', '-q', '--no-edit', 'main')
            self.assertEqual(self.left(), [])
        self.merged('--ff-only')
        self.assertEqual(self.left(), [], 'after a fast-forward')
        self.git('reset', '-q', '--hard', 'main^2')
        self.merged()
        self.assertEqual(self.left(), [], 'after a merge')

    def test_r11_without_the_gate_of_the_merge_git_is_not_asked_to_merge(self):
        self.moved()
        self.on('feat/total')
        self.git('merge', '-q', '--no-edit', 'main')
        self.on('feat/records', new=True, at=('main',))
        self.commit('records', **{'progress/current_md': 'x\n'})
        self.settings(proofs={'merged': False})
        real = proof_code._git
        with mock.patch.object(proof_code, '_git', lambda root, *args: self.fail('asked') if args[0] == 'merge-tree' else real(root, *args)):
            self.assertEqual(self.left()[:1], self.unseen(), 'the main line that was brought in is other code')
            self.assertEqual(proof_places.elsewhere(self.shop), ['the worktree shop (feat/records, not committed: .agents/agentic.json)', 'feat/total'])

    def test_r11_the_main_line_brought_in_with_a_conflict(self):
        self.moved(a_txt=numbered(l3='theirs'))
        self.on('feat/total')
        self.git('merge', '-q', '--no-edit', 'main', ok=False)
        self.commit('merged', a_txt=numbered(l3='theirs and ours'))
        self.assertEqual(self.left(), self.unseen())
        self.merged('--ff-only')
        self.assertEqual(self.left(), self.unseen())

    def test_r11_another_branch_brought_in(self):
        self.on('feat/other', new=True, at=(self.first,))
        self.commit('other', c_txt='other\n')
        self.on('feat/total')
        self.git('merge', '-q', '--no-edit', 'feat/other')
        self.assertEqual(self.left(), self.unseen())
        self.merged()
        self.assertEqual(self.left(), self.unseen())

    def test_r11_a_change_that_is_not_committed(self):
        self.write('here.txt', 'x\n')
        self.assertEqual(self.left(), [], 'the main line has it, and not the branch')
        (self.shop / 'here.txt').unlink()
        self.git('worktree', 'add', '-q', str(self.root / 'tree'), 'feat/total')
        self.write('progress/current.md', 'x\n', self.root / 'tree')
        self.assertEqual(self.left(), [])
        self.write('here.txt', 'x\n', self.root / 'tree')
        self.assertEqual(self.left(), ['the worktree tree has code that is not committed: here.txt'])
        self.git('checkout', '-q', '--detach', cwd=self.root / 'tree')
        self.assertEqual(self.left(), ['the worktree tree has code that is not committed: here.txt'], 'at the reviewed commit, without a branch')

    def test_r11_a_push_of_somebody_else(self):
        self.git('update-ref', 'refs/remotes/origin/feat/total', self.seen + '~1')
        self.assertEqual(self.left(), [])
        self.on('theirs', new=True, at=('feat/total',))
        self.git('update-ref', 'refs/remotes/origin/feat/total', self.commit('pushed', c_txt='x\n'))
        self.assertEqual(self.left(), self.unseen('origin/feat/total'))
        self.git('branch', '-q', '-D', 'feat/total')
        self.assertEqual(self.left(), self.unseen('origin/feat/total'), 'also when the one here is gone')

    def test_r11_the_branch_is_gone(self):
        self.merged('--ff-only')
        self.git('branch', '-q', '-D', 'feat/total')
        gone = ['main went on from the reviewed commit with more code, and its branch is gone: review main, or name the branch again']
        self.assertEqual((self.left(), self.left(None)), ([], []))
        self.commit('record', **{'progress/current_md': 'x\n'})
        self.assertEqual((self.left(), self.left(None)), ([], []))
        self.commit('code', c_txt='x\n')
        self.assertEqual((self.left(), self.left(None)), (gone, gone))
        self.assertEqual(self.left('main'), [], 'what was reviewed is the main line')
        self.git('reset', '-q', '--hard', self.first)
        self.moved()
        self.merged(branch=self.seen)
        self.commit('code', d_txt='x\n')
        self.assertEqual(self.left(), [], 'a merge says which part of the main line is the work')


if __name__ == '__main__':
    main()
