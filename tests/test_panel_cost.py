"""An open page is cheap, and nothing goes unseen for that (R15, H5 of T24): git looks at a worktree again only when something that it
looks at is another. Each change that git can tell is made here, and what the panel gives is compared with what git says."""
import os
import subprocess
import unittest
from unittest import mock

from panel_support import NOON, PanelTest

import panel  # noqa: E402
import panel_git  # noqa: E402
import panel_read  # noqa: E402


class SeenTests(PanelTest):
    def setUp(self):
        super().setUp()
        for kept in (panel_git._KEPT, panel_git._FACTS):
            kept.clear()
        for name in ('src/one.txt', 'src/deep/two.txt', 'three.txt'):
            self.write(name, name)
        self.write('.gitignore', '*.log\nbuild/\n')
        self.write('build/.gitignore', '*\n')
        self.write('build/out', 'x')
        self.start()

    def git_says(self, folder):
        said = subprocess.run(['git', 'status', '--porcelain', '-z', '-uall', '--no-renames'], cwd=str(folder), env=dict(os.environ, GIT_OPTIONAL_LOCKS='0'),
                              stdout=subprocess.PIPE, check=True).stdout
        return {os.fsdecode(one[3:]) for one in said.split(b'\0') if one}

    def quiet(self, folder, head=None):
        """Looks until git is not asked any more, which takes two times. The clock stands: every AGAIN seconds git is asked all the same."""
        with mock.patch.object(panel_git.time, 'monotonic', return_value=panel_git.time.monotonic()), \
                mock.patch.object(panel_git, 'run', side_effect=panel_git.run) as run:
            for _ in range(3):
                run.reset_mock()
                found = panel_git.changes(str(folder), (), head)
            self.assertEqual(run.call_count, 0, 'git was asked, and nothing changed')
        return found

    def test_r15_git_is_not_asked_of_a_worktree_where_nothing_changed(self):
        self.quiet(self.project)
        with mock.patch.object(panel_git.time, 'monotonic', return_value=panel_git.time.monotonic() + panel_git.AGAIN), \
                mock.patch.object(panel_git, 'run', side_effect=panel_git.run) as run:
            panel_git.changes(str(self.project))
            self.assertGreater(run.call_count, 0, 'but from time to time it is, all the same')

    def test_r15_every_change_that_git_can_tell_is_seen_the_next_time(self):
        for folder in (self.project, self.worktree('other', 'feat/other')):
            size = (folder / 'three.txt').stat().st_size

            def same_size_and_time():
                before = (folder / 'three.txt').stat()
                self.write('three.txt', 'y' * size, folder)
                os.utime(str(folder / 'three.txt'), ns=(before.st_atime_ns, before.st_mtime_ns))
            steps = [
                ('a file changes', lambda: self.write('src/one.txt', 'other', folder)), ('and again', lambda: self.write('src/one.txt', 'src/one.txt', folder)),
                ('with its size and its time', same_size_and_time), ('a new file', lambda: self.write('src/deep/new.txt', 'x', folder)),
                ('an empty folder', lambda: (folder / 'empty/in').mkdir(parents=True)), ('a file in it', lambda: self.write('empty/in/x', 'x', folder)),
                ('a file beside a file that git does not know', lambda: self.write('empty/in/y', 'x', folder)),
                ('a folder with only what is ignored', lambda: self.write('logs/a.log', 'x', folder)), ('and what is not', lambda: self.write('logs/a.txt', 'x', folder)),
                ('what is ignored, no more', lambda: self.write('.gitignore', 'build/\n', folder)),
                ('a file goes', lambda: (folder / 'src/deep/two.txt').unlink()), ('a file moves', lambda: (folder / 'three.txt').rename(folder / 'four.txt')),
                ('its mode', lambda: (folder / 'src/one.txt').chmod(0o755)),
                ('a rule of the repository', lambda: self.write('.git/info/exclude', '*.txt\n')), ('and without it', lambda: self.write('.git/info/exclude', '')),
                ('a setting', lambda: self.git('config', 'core.fileMode', 'false', folder=folder)), ('back', lambda: self.git('config', 'core.fileMode', 'true', folder=folder)),
                ('a folder that hides itself', lambda: (self.write('own/x', 'x', folder), self.write('own/.gitignore', '*\n', folder))),
                ('and no more', lambda: self.write('own/.gitignore', '.gitignore\n', folder)),
                ('what the index says to leave', lambda: self.git('update-index', '--assume-unchanged', 'src/one.txt', folder=folder)),
                ('and not', lambda: self.git('update-index', '--no-assume-unchanged', 'src/one.txt', folder=folder)), ('the index', lambda: self.git('add', '-A', folder=folder)),
                ('out of the index', lambda: self.git('rm', '-q', '--cached', 'src/one.txt', folder=folder)),
                ('another repository', lambda: subprocess.run(['git', 'init', '-q', str(folder / 'nested/repo')], check=True)),
                ('all is undone', lambda: self.git('reset', '-q', '--hard', folder=folder))]
            for name, change in steps:
                self.quiet(folder)
                change()
                with self.subTest(name, folder=folder.name):
                    self.assertEqual(panel_git.changes(str(folder))[0], self.git_says(folder))

    def test_r6_a_file_that_moved_is_one_file(self):
        self.write('long.txt', 'line of text\n' * 50)
        self.git('add', '-A')
        self.git('commit', '-q', '-m', 'long')
        self.git('mv', 'long.txt', 'moved.txt')
        self.write('src/one.txt', 'other')
        self.assertEqual(panel_git.changes(str(self.project))[0], {'moved.txt', 'src/one.txt'})
        self.git('config', 'status.renames', 'false')
        self.assertEqual(panel_git.changes(str(self.project))[0], {'moved.txt', 'src/one.txt'}, 'whatever the project says')
        self.quiet(self.project)
        self.write('long.txt', 'back')
        self.assertIn('long.txt', panel_git.changes(str(self.project))[0])

    def test_r15_what_changes_while_git_looks_is_seen_the_next_time(self):
        for late in ('status', 'ls-files'):
            self.quiet(self.project)
            run = panel_git.run

            def slow(root, *args):
                said = run(root, *args)
                if args[0] == late:
                    self.write('during-{}'.format(late), 'x')
                return said
            self.write('src/one.txt', late)
            with mock.patch.object(panel_git, 'run', side_effect=slow):
                panel_git.changes(str(self.project))
            self.assertEqual(panel_git.changes(str(self.project))[0], self.git_says(self.project), late)

    def test_r6_r15_the_last_edit_is_the_one_of_now(self):
        for name in ('src/one.txt', 'new.txt'):
            self.write(name, 'x')
            self.quiet(self.project)
            os.utime(str(self.project / name), (NOON, NOON + 5))
            self.assertEqual(panel_git.changes(str(self.project))[1], NOON + 5)

    def test_r15_a_commit_that_leaves_the_index_as_it_was_is_seen(self):
        self.write('src/one.txt', 'other')
        self.git('add', '-A')
        head = self.git('rev-parse', 'HEAD')
        after = self.git('commit-tree', self.git('write-tree'), '-p', head, '-m', 'x')
        self.assertEqual(self.quiet(self.project, head)[0], {'src/one.txt'})
        self.git('update-ref', 'HEAD', after)
        self.assertEqual(self.read()['worktrees'][0]['uncommitted'], 0)

    def test_r15_a_worktree_with_a_submodule_or_with_too_much_is_always_asked_to_git(self):
        other = self.root / 'other-repo'
        other.mkdir()
        self.git('init', '-q', folder=other)
        self.commit('x', folder=other)
        self.git('-c', 'protocol.file.allow=always', 'submodule', '--quiet', 'add', str(other), 'sub')
        self.commit('with a submodule')
        for _ in range(3):
            self.assertEqual(panel_git.changes(str(self.project))[0], set())
        self.commit('another', folder=self.project / 'sub')
        self.assertEqual(panel_git.changes(str(self.project))[0], {'sub'})
        self.git('reset', '-q', '--hard', 'HEAD~1')
        with mock.patch.object(panel_git, 'WATCHED', 3), mock.patch.object(panel_git, 'run', side_effect=panel_git.run) as run:
            for _ in range(4):
                panel_git.changes(str(self.project))
            self.assertGreaterEqual(run.call_count, 4)


class RoomTests(unittest.TestCase):
    def test_r15_several_tabs_that_open_at_once_are_all_answered(self):
        self.assertGreaterEqual(panel.Server.request_queue_size, 100, 'five tabs, of some twenty files each')


class RefsTests(PanelTest):
    def test_r15_branches_and_worktrees_are_asked_to_git_only_when_the_git_folder_changed(self):
        panel_git._FACTS.clear()
        self.start()
        root = str(self.project)
        trees = {}

        def says():
            return panel_git.repository(root), panel_git.tips(root), panel_git.worktrees(root)
        steps = [
            ('a commit', lambda: self.commit('two')), ('a branch', lambda: self.git('branch', 'feat/a/b')), ('it moves', lambda: self.git('branch', '-f', 'feat/a/b', 'HEAD~1')),
            ('a worktree', lambda: trees.update(one=self.worktree('one', 'feat/one'))), ('a commit in it', lambda: self.commit('three', folder=trees['one'])),
            ('without a branch', lambda: self.git('checkout', '-q', '--detach', folder=trees['one'])), ('a commit there', lambda: self.commit('four', folder=trees['one'])),
            ('it moves', lambda: self.git('worktree', 'move', trees['one'], self.root / 'two')), ('its folder is taken away', lambda: (self.root / 'two').rename(self.root / 'three')),
            ('and git is told where', lambda: self.git('worktree', 'repair', self.root / 'three')), ('all in one file', lambda: self.git('pack-refs', '--all')),
            ('a branch goes', lambda: self.git('branch', '-D', 'feat/a/b')), ('the worktree goes', lambda: self.git('worktree', 'remove', '--force', self.root / 'three')),
            ('another branch here', lambda: self.git('checkout', '-q', '-b', 'fix/x')), ('and the first again', lambda: self.git('checkout', '-q', 'main')), ('no git', lambda: (self.project / '.git').rename(self.root / 'kept'))]
        for name, change in steps:
            panel_git.facts(root)
            with mock.patch.object(panel_git, 'run', side_effect=AssertionError(name)):
                self.assertEqual(panel_git.facts(root), panel_git.facts(root))
            change()
            with self.subTest(name):
                self.assertEqual(panel_git.facts(root), says() if name != 'no git' else (None, {}, []))

    def test_r15_a_setting_of_the_repository_is_seen_too(self):
        self.start()
        panel_git.facts(str(self.project))
        self.git('config', 'core.bare', 'true')
        self.assertRaises(ValueError, panel_git.facts, str(self.project))

    def test_r15_what_is_given_can_be_changed_without_harm(self):
        self.start()
        first = panel_read._state(str(self.project))
        first['trees'][0]['name'] = 'x'
        first['branches'].clear()
        self.assertEqual(panel_read._state(str(self.project))['trees'][0]['name'], 'project')


if __name__ == '__main__':
    unittest.main()
