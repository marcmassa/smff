"""FEAT-024 R5. The installation of a project judges in its other worktrees, and in no folder that says to be one."""
import os
import shutil
import unittest

from rs_probe import Raised, ask
from test_rs_judge import JudgeTest, NEW, OLD, SOURCE, START
from test_update import BASE

KEEPS = 'does not keep it'


class Worktrees(JudgeTest):
    def setUp(self):
        super().setUp()
        self.repository()
        self.tree_ = self.base / 'a worktree'
        self.git(self.project, 'worktree', 'add', '-q', '-b', 'other', self.tree_)

    def of(self, worktree, root=None):
        return dict(root=root or self.project, running=OLD, worktree=worktree)

    def refused(self, why, worktree=None, root=None):
        return self.no(why, 'judge.for_worktree', **self.of(worktree or self.tree_, root))

    def test_r5_the_installation_of_the_root_judges_in_each_worktree(self):
        expected = dict(self.judge(), root=str(self.tree_))
        self.assertEqual(ask('judge.for_worktree', **self.of(self.tree_)), expected)
        (self.tree_ / SOURCE).write_text(NEW + '\n')
        self.assertEqual(ask('judge.for_worktree', **self.of(self.tree_)), expected)
        (self.tree_ / SOURCE).unlink()
        self.assertEqual(ask('judge.for_worktree', **self.of(self.tree_)), expected)
        self.assertEqual(ask('judge.for_worktree', **self.of(self.project)), self.judge())
        link = self.base / 'link'
        link.symlink_to(self.tree_)
        self.assertEqual(ask('judge.for_worktree', **self.of(link)), expected)

    def test_r5_a_worktree_that_is_gone(self):
        shutil.rmtree(self.tree_)
        self.refused('it is no folder')
        self.tree_.write_text('a file')
        self.refused('it is no folder')
        self.tree_.unlink()
        self.tree_.mkdir()
        self.assertRaises(Raised, ask, 'judge.for_worktree', **self.of(self.tree_))

    def test_r5_a_folder_that_lies(self):
        liar = self.base / 'liar'
        liar.mkdir()
        # It says that it is the main one, or the other worktree.
        for text in (f'gitdir: {self.project}/.git\n', (self.tree_ / '.git').read_text()):
            (liar / '.git').write_text(text)
            self.refused(KEEPS, liar)
        (liar / '.git').unlink()
        (liar / '.git').symlink_to(self.project / '.git')
        self.refused(KEEPS, liar)
        # Git takes it for a worktree, by files that are its own.
        (liar / '.git').unlink()
        fake = self.base / 'fake'
        shutil.copytree(self.project / '.git/worktrees/a-worktree', fake)
        (fake / 'commondir').write_text(f'{self.project}/.git\n')
        (fake / 'gitdir').write_text(f'{liar}/.git\n')
        (liar / '.git').write_text(f'gitdir: {fake}\n')
        self.refused(KEEPS, liar)
        # One inside of the project that lost its .git is a folder of it.
        inside = self.project / 'inside'
        self.git(self.project, 'worktree', 'add', '-q', '-b', 'third', inside)
        ask('judge.for_worktree', **self.of(inside))
        (inside / '.git').unlink()
        self.refused('another folder of this one', inside)

    def test_r5_a_worktree_with_the_git_of_another(self):
        third = self.base / 'third'
        self.git(self.project, 'worktree', 'add', '-q', '-b', 'third', third)
        mark = self.tree_ / '.git'
        own = mark.read_text()
        for text in ((third / '.git').read_text(), f'gitdir: {self.project}/.git\n'):
            mark.write_text(text)
            self.refused(KEEPS)
        mark.write_text(own)
        back = self.project / '.git/worktrees/a-worktree/gitdir'
        back.write_text(os.path.relpath(mark, back.parent) + '\n')  # as Git writes it with worktree.useRelativePaths
        ask('judge.for_worktree', **self.of(self.tree_))
        back.unlink()
        self.refused(KEEPS)

    def test_r5_two_folders_that_say_to_be_the_main_one(self):
        self.git(self.project, 'config', 'core.worktree', self.project)
        one, two = (self.tree(name, {**BASE, **START, SOURCE: OLD + '\n'}) for name in ('one', 'two'))
        for root in (one, two):
            (root / '.git').write_text(f'gitdir: {self.project}/.git\n')
        self.refused(KEEPS, two, one)

    def test_r5_another_repository_and_a_submodule(self):
        other = self.repository(self.tree('other', BASE))
        self.refused('of another repository', other)
        self.git(self.project, '-c', 'protocol.file.allow=always', 'submodule', 'add', '-q', other, 'below')
        self.refused('of another repository', self.project / 'below')

    def test_r5_an_update_that_was_cut_in_the_worktree(self):
        self.write('.harness/backups/one/journal.json', '{"state": "started"}', self.tree_)
        self.refused('was cut')

    def test_r5_a_project_that_is_a_folder_of_its_repository(self):
        above = self.base / 'above'
        shutil.copytree(self.project, above / 'app', ignore=shutil.ignore_patterns('.git'))
        self.repository(above)
        tree = self.base / 'second'
        self.git(above, 'worktree', 'add', '-q', '-b', 'other', tree)
        self.assertEqual(ask('judge.for_worktree', **self.of(tree / 'app', above / 'app'))['root'], str(tree / 'app'))
        self.refused('another folder', tree, above / 'app')


if __name__ == '__main__':
    unittest.main()
