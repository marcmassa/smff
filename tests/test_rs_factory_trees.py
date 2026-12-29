"""FEAT-024 T39. What is of somebody else, what a run of before left, and what cannot be looked at."""
import os
import shutil
import subprocess as sp
import unittest

import factory_support as fs
from factory_support import RUN, One, ask, commit, driver, results
from twins import observe
from twins.seed import put


class Trees(One):
    def test_r7_a_tree_of_somebody_else(self):
        put(self.tree / 'note.txt', b'mine\n')
        self.assertIn('is not a verification tree', self.verify(code=2))
        self.assertEqual((self.tree / 'note.txt').read_bytes(), b'mine\n')
        shutil.rmtree(self.tree)
        self.tree.write_text('mine')
        self.assertIn('is not a verification tree', self.verify(code=2))
        self.tree.unlink()
        # A clone has the same commits, and it is another repository.
        sp.run(['git', 'clone', '-q', self.root, self.tree], check=True, env=observe.environment(self.world))
        put(self.tree / 'a.txt', b'mine\n')
        put(self.tree / 'note.txt', b'mine\n')
        self.assertIn('is not a verification tree', self.verify(code=2))
        self.assertEqual({(self.tree / name).read_bytes() for name in ('a.txt', 'note.txt')}, {b'mine\n'})
        # The verification tree of a clone has the mark too.
        os.rename(self.tree, self.world / 'clone')
        sp.run(['git', 'worktree', 'add', '-q', '--detach', self.tree], cwd=self.world / 'clone', check=True, env=observe.environment(self.world))
        put(self.tree / '.harness/verification-tree', b'')
        put(self.tree / 'note.txt', b'mine\n')
        self.assertIn('is not a verification tree', self.verify(code=2))
        self.assertEqual((self.tree / 'note.txt').read_bytes(), b'mine\n')
        self.assertEqual(results(self.world), {})

    def test_r7_a_worktree_where_somebody_works(self):
        self.tree.parent.mkdir()
        fs.quiet(self.world, 'worktree', 'add', '-q', '--detach', str(self.tree))
        put(self.tree / 'note.txt', b'mine\n')
        said = self.verify(code=2)
        tree = f"'{self.tree}'"
        self.assertIn(f'{tree} is a worktree of this repository that verify did not make, or it lost its mark. It can have work that is '
                      f'nowhere else. Look first: git -C {tree} status and git -C {tree} log -5. To keep it: git worktree move {tree} '
                      f'<other folder>, or set HARNESS_VERIFY_DIR. Only if nothing in it is needed: git worktree remove --force {tree}, '
                      'which deletes also what has no commit.', said)
        fs.quiet(self.world, 'worktree', 'move', str(self.tree), str(self.world / 'work'))
        self.tree.symlink_to(self.world / 'work')
        self.assertIn('that verify did not make', self.verify(code=2))
        self.assertEqual((self.world / 'work/note.txt').read_bytes(), b'mine\n')
        self.tree.unlink()
        self.verify()  # a tree of its own is known without the mark
        shutil.rmtree(self.tree / '.harness')
        self.verify()
        # The note is of that folder, and not of another in its place.
        fs.quiet(self.world, 'worktree', 'remove', '--force', str(self.tree))
        fs.quiet(self.world, 'worktree', 'move', str(self.world / 'work'), str(self.tree))
        self.assertIn('that verify did not make', self.verify(code=2))
        self.assertEqual((self.tree / 'note.txt').read_bytes(), b'mine\n')

    def test_r7_what_the_note_of_a_tree_proves(self):
        self.verify()
        shutil.rmtree(self.tree / '.harness')
        file = self.world / 'verify/tree.note'
        folder, entry, *more = file.read_text().splitlines()
        for at in range(3):  # its disk, its number and when it was made
            for line in 0, 1:
                lines = [folder.split(), entry.split()]
                lines[line][at] += '1'
                file.write_text('\n'.join([*map(' '.join, lines), *more, '']))
                self.assertIn('that verify did not make', self.verify(code=2))
        file.write_text('\n'.join([folder, entry, *more, '']))
        self.verify()

    def test_r7_somebody_empties_the_folder_and_works_there(self):
        self.verify()
        for file in self.tree.iterdir():
            shutil.rmtree(file) if file.is_dir() else file.unlink()
        fs.quiet(self.world, 'worktree', 'prune')
        fs.quiet(self.world, 'worktree', 'add', '-q', '--detach', str(self.tree))
        put(self.tree / 'note.txt', b'mine\n')
        self.assertIn('that verify did not make', self.verify(code=2))
        self.assertEqual((self.tree / 'note.txt').read_bytes(), b'mine\n')

    def test_r7_a_copy_of_the_tree_is_not_the_one_that_git_knows(self):
        self.verify()
        shutil.copytree(self.world / 'verify', self.world / 'copy', symlinks=True)
        self.assertIn('is not a verification tree', self.verify(code=2, HARNESS_VERIFY_DIR=str(self.world / 'copy')))

    def test_r7_a_tree_inside_the_repository(self):
        inner = [self.root / 'inner', self.world / 'PROJECT/inner'][:2 if (self.world / 'PROJECT').exists() else 1]
        for place in inner:
            self.assertIn('must be outside the repository', self.verify(code=2, HARNESS_VERIFY_DIR=str(place)))
            self.assertFalse(place.exists())

    def test_r7_a_place_in_other_letters(self):
        self.verify()
        if not (self.world / 'VERIFY').exists():
            self.skipTest('this disk does not ignore case')
        self.verify(HARNESS_VERIFY_DIR=str(self.world / 'VERIFY'))
        self.verify(HARNESS_VERIFY_DIR=str(self.world / 'verify'))

    def test_r3_a_warning_of_git_is_no_failure(self):
        fs.quiet(self.world, 'config', 'core.fsyncObjectFiles', 'true')
        self.verify(GIT_TRACE='1')
        self.assertIn('passed for', self.passed(GIT_TRACE='1'))
        self.assertIn('not a commit: nothing', self.verify('nothing', code=2, GIT_TRACE='1'))

    def test_r3_which_reference_a_name_is(self):
        """That of a branch, here or remote, before a tag. The folder of others is none."""
        one = commit(self.world, says='another')
        fs.quiet(self.world, 'update-ref', 'refs/remotes/origin/one', one)
        fs.quiet(self.world, 'tag', 'origin/one', one + '~1')
        self.verify('origin/one')
        self.assertEqual(set(results(self.world)), {one})
        self.assertIn('not a commit: feat', self.verify('feat', code=2))
        self.verify('HEAD~1')
        self.assertEqual(set(results(self.world)), {one, self.head})

    def test_r4_a_folder_of_the_project_that_nobody_may_read(self):
        (self.root / 'pgdata').mkdir(mode=0)
        self.verify()
        (self.root / 'pgdata').chmod(0o700)

    def test_r8_nothing_is_written_or_deleted_through_a_link(self):
        self.verify()
        there = self.world / 'elsewhere'
        put(there / 'mine', b'mine\n')
        put(there / 'keep.sh', b'mine\n')
        logs = self.world / 'verify/logs'
        for name in ('.harness/.gitignore', '.harness/verification-tree', RUN, 'check.sh'):
            (self.tree / name).unlink()
            os.link(there / 'mine', self.tree / name) if name == RUN else (self.tree / name).symlink_to(there / 'mine')
        (self.tree / '.agents/skills').symlink_to(there)
        shutil.rmtree(logs / self.head, ignore_errors=True)
        (logs / self.head).symlink_to(there)
        (logs / f'{self.head}.log').unlink()
        (logs / f'{self.head}.log').symlink_to(there / 'mine')
        self.verify()
        self.assertEqual({file.name: file.read_bytes() for file in there.iterdir()}, {'mine': b'mine\n', 'keep.sh': b'mine\n'})
        shutil.rmtree(logs)
        (there / self.head).mkdir()
        put(there / self.head / 'one', b'mine\n')
        logs.symlink_to(there)
        self.assertIn('must not be a symlink', self.verify(code=2))
        self.assertTrue((there / self.head / 'one').exists())
        self.assertNotIn('smff-start', ' '.join(os.listdir(self.world / 'tmp')))

    def test_r8_a_folder_of_the_commit_that_is_a_link_is_not_written_through(self):
        there = self.world / 'elsewhere'
        there.mkdir()
        (self.root / 'docs').symlink_to(there)
        commit(self.world, 'docs')
        fs.quiet(self.world, 'rm', '-q', 'docs')
        put(self.root / 'docs/note.md', b'ignored\n')
        put(self.root / '.git/info/exclude', b'/docs/\n')
        self.assertIn('docs must not be a symlink', self.verify(code=2))
        self.assertEqual(os.listdir(there), [])

    def test_r4_a_file_of_the_harness_that_cannot_be_looked_at(self):
        fs.ignore(self.world)
        spec = self.root / 'specs/one/tasks.md'
        put(spec, b'tasks\n')
        spec.chmod(0o640)
        os.utime(spec, (1, 1))
        self.verify()
        there = self.tree / 'specs/one/tasks.md'
        self.assertEqual((there.read_bytes(), there.stat().st_mode & 0o777, there.stat().st_mtime), (b'tasks\n', 0o640, 1))
        spec.chmod(0)
        self.assertIn('Permission denied', self.verify(code=2))
        spec.chmod(0o600)
        spec.parent.chmod(0)
        said = self.verify(code=2)
        spec.parent.chmod(0o700)
        self.assertIn('ermission denied', said)
        spec.unlink()
        os.mkfifo(spec)
        self.assertIn('not a regular file', self.verify(code=2))

    def test_r3_an_unseen_reference_is_not_a_missing_one(self):
        fs.quiet(self.world, 'tag', 'feat/one', 'main')  # it has another commit than the branch
        (self.root / '.git/refs/heads/feat/one').write_text('nonsense\n')
        self.assertIn('Git cannot look for refs/heads/feat/one', self.verify('feat/one', code=2))


if __name__ == '__main__':
    unittest.main()
