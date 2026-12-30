"""What the panel looks at to know that git has something new to say (R15): what an independent review of the marks found."""
import os
import subprocess
import unittest
from unittest import mock

from panel_support import PanelTest

import panel_git  # noqa: E402
import panel_read  # noqa: E402


class MarksTest(PanelTest):
    def setUp(self):
        super().setUp()
        panel_git._KEPT.clear()
        panel_git._FACTS.clear()
        self.home = self.root / 'home'
        self.home.mkdir()
        mine = mock.patch.dict(os.environ, {'HOME': str(self.home), 'XDG_CONFIG_HOME': str(self.home / '.config')})
        mine.start()
        self.addCleanup(mine.stop)
        same = mock.patch.object(panel_git, 'AGAIN', 10 ** 9)  # Git is also asked every so often, and a test can fall on that moment
        same.start()
        self.addCleanup(same.stop)
        self.start()

    def git_says(self, folder):
        env = {key: value for key, value in os.environ.items() if not key.startswith('GIT_')}
        said = subprocess.run(['git', 'status', '--porcelain', '-z', '-uall'], cwd=str(folder), env=dict(env, GIT_OPTIONAL_LOCKS='0'),
                              stdout=subprocess.PIPE, check=True).stdout
        return {os.fsdecode(one[3:]) for one in said.split(b'\0') if one}

    def asked(self, *folders, rounds=1, others=()):
        """How many git commands so many rounds of questions cost."""
        with mock.patch.object(panel_git, 'run', side_effect=panel_git.run) as run:
            for _ in range(rounds):
                for folder in folders:
                    panel_git.changes(str(folder), others)
        return run.call_count

    def seen(self, name, change, folder=None):
        folder = folder or self.project
        self.asked(folder, rounds=3)
        self.assertEqual(self.asked(folder), 0, 'it was not quiet before: ' + name)
        before = self.git_says(folder)
        change()
        self.assertNotEqual(self.git_says(folder), before, 'the case changes nothing: ' + name)
        self.assertEqual(panel_git.changes(str(folder))[0], self.git_says(folder), name)


class PersonTests(MarksTest):
    def test_r15_the_rules_and_settings_of_the_person_are_looked_at(self):
        self.write('n.tmp', 'x')
        self.seen('their rules', lambda: self.write('.config/git/ignore', '*.tmp', self.home))
        self.seen('and without them', lambda: (self.home / '.config/git/ignore').unlink())
        self.write('rules', '', self.home)
        self.seen('a file of rules that their settings name', lambda: self.write('.gitconfig', '[core]\nexcludesFile = ~/other\n', self.home)
                  if self.write('other', '*.tmp', self.home) else None)
        self.seen('and what it says', lambda: self.write('other', '', self.home))
        self.write('more', '[core]\nexcludesFile = {}\n'.format(self.home / 'rules'), self.home)
        self.git('config', 'include.path', str(self.home / 'more'))
        self.write('rules', '*.tmp', self.home)
        self.seen('a file that the settings of the project bring', lambda: self.write('more', '[core]\nexcludesFile = /none\n', self.home))


class PlaceTests(MarksTest):
    def test_r15_the_settings_of_one_worktree_are_looked_at(self):
        self.git('config', 'extensions.worktreeConfig', 'true')
        other = self.worktree('other', 'feat/other')
        (other / '.agents/agentic.json').chmod(0o755)
        self.seen('its mode', lambda: self.git('config', '--worktree', 'core.fileMode', 'false', folder=other), other)

    def test_r15_a_project_in_a_folder_called_worktrees_is_looked_at_like_any_other(self):
        folder = self.root / 'worktrees'
        folder.mkdir()
        self.git('init', '-q', folder=folder)
        self.write('n.tmp', 'x', folder)
        self.seen('a rule of the repository', lambda: self.write('.git/info/exclude', '*.tmp', folder), folder)

    @unittest.skipIf(os.geteuid() == 0, 'nothing is closed to root')
    def test_r15_a_folder_that_was_closed_is_looked_at(self):
        inner = self.write('new/in/f', 'x').parent
        self.write('new/g', 'x')
        inner.chmod(0)
        self.addCleanup(inner.chmod, 0o755)
        self.seen('it opens', lambda: inner.chmod(0o755))

    def test_r15_an_empty_folder_made_while_git_looks_is_looked_at(self):
        self.write('src/a', 'x')
        self.commit('src')
        run = panel_git.run

        def late(root, *args):
            said = run(root, *args)
            if '-o' in args:
                (self.project / 'src/late').mkdir(exist_ok=True)
            return said
        with mock.patch.object(panel_git, 'run', side_effect=late):
            panel_git.changes(str(self.project))
        self.seen('a file in it', lambda: self.write('src/late/x', 'x'))


class CostTests(MarksTest):
    def test_r15_the_order_of_the_other_worktrees_changes_nothing(self):
        self.asked(self.project, rounds=3, others=('/a', '/b'))
        self.assertEqual(self.asked(self.project, others=('/b', '/a')), 0)

    def test_r15_many_worktrees_are_all_kept_and_those_not_asked_for_are_left(self):
        with mock.patch.object(panel_git, 'WORKTREES', 0):
            folders = [self.project, self.worktree('one', 'feat/one'), self.worktree('two', 'feat/two')]
            self.asked(*folders, rounds=3)
            self.assertEqual(self.asked(*folders), 0)
        later = panel_git.time.monotonic() + 3 * panel_git.AGAIN
        with mock.patch.object(panel_git.time, 'monotonic', return_value=later):
            panel_git.changes(str(folders[1]))
        self.assertEqual(list(panel_git._KEPT), [str(folders[1])])

    def test_r15_what_is_kept_has_a_limit_and_beyond_it_git_is_asked(self):
        with mock.patch.object(panel_git, 'ROOM', 5):
            self.asked(self.project, rounds=3)
            self.assertFalse(panel_git._KEPT[str(self.project)]['watched'])
            self.write('new', 'x')
            self.assertEqual(panel_git.changes(str(self.project))[0], {'new'})

    def test_r15_a_worktree_that_is_too_much_costs_one_question(self):
        with mock.patch.object(panel_git, 'WATCHED', 0):
            self.asked(self.project, rounds=2)
            self.assertEqual(self.asked(self.project, rounds=5), 5)

    def test_r15_what_was_copied_inside_the_place_of_a_worktree_is_not_walked(self):
        self.worktree('one', 'feat/one')
        (self.project / '.git/worktrees/one/deep/er').mkdir(parents=True)
        with mock.patch.object(panel_git, '_state', side_effect=list) as state:
            panel_git._refs(self.project / '.git')
        self.assertFalse([path for path in state.call_args[0][0] if 'deep' in str(path)])


class RefsTests(MarksTest):
    def test_r15_another_branch_in_the_main_worktree_is_seen_from_a_linked_one(self):
        self.git('branch', 'fix/x')
        root = str(self.worktree('one', 'feat/one'))
        panel_git.facts(root)
        self.git('checkout', '-q', 'fix/x')
        self.assertEqual(panel_git.facts(root)[2], panel_git.worktrees(root))

    def test_r15_the_rest_of_the_history_of_a_clone_is_seen_when_it_comes(self):
        self.commit('two')
        self.commit('three')
        self.git('clone', '-q', '--depth', '1', 'file://{}'.format(self.project), str(self.root / 'clone'))
        clone = self.root / 'clone'
        before, raw = panel_read.stamp(clone), self.read(clone)
        self.assertEqual((len(raw['commits']), raw['cut']), (1, True))
        self.git('fetch', '-q', '--unshallow', folder=clone)
        self.assertNotEqual(panel_read.stamp(clone), before)
        raw = self.read(clone)
        self.assertEqual((len(raw['commits']), raw['cut']), (3, False))


if __name__ == '__main__':
    unittest.main()
