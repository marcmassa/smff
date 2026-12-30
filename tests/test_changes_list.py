"""`changes`: all that waits and nothing else (R1), from here or from the server (R2), with names that cannot take a command over (R12)."""
import shlex
from unittest import main

from test_changes_support import ChangesTest

REMOTE = 'refs/remotes/origin/'


class ListTest(ChangesTest):
    def server(self, name, commit):
        """A branch of the server, as `git fetch` leaves it."""
        self.git('update-ref', REMOTE + name, commit)

    def squashed(self, branch):
        self.git('merge', '-q', '--squash', branch)
        self.git('commit', '-q', '-m', 'squashed by the server')

    def test_r1_nothing_waits(self):
        self.assertEqual(self.changes(), 'Nothing is seen that waits to enter main.\n')

    def test_r1_r2_a_branch_of_here_and_one_that_only_the_server_has_are_shown_with_the_same_facts(self):
        here = self.branch('feat/one', {'one.txt': 'x\n'})
        self.server('two', self.branch('two', {'two.txt': 'x\n'}))
        self.git('branch', '-q', '-D', 'two')
        found = self.listed()
        self.assertEqual({name for name in found if name}, {'feat/one', 'origin/two'})
        self.assertIn(f'last commit: {here[:12]} of "T", ', found['feat/one'])
        self.assertIn('only in the server, as last fetched', found['origin/two'])
        words = [[line.split(':')[0] for line in found[name].splitlines()] for name in ('feat/one', 'origin/two')]
        self.assertEqual(words[0], words[1])
        for name in ('feat/one', 'origin/two'):
            self.assertIn('changes: 1 file, +1 -0\n', found[name])
            self.assertIn('conflicts: none', found[name])

    def test_r2_two_versions_of_a_branch(self):
        old = self.branch('feat/one', {'one.txt': 'x\n'})
        self.server('feat/one', old)
        self.assertEqual([name for name in self.listed() if name], ['feat/one'])
        self.git('switch', '-q', 'feat/one')
        self.write('more.txt', 'x\n')
        self.save()
        self.git('switch', '-q', 'main')
        self.assertEqual([name for name in self.listed() if name], ['feat/one'], 'the one of here has all of the other')
        self.server('feat/one', self.branch('theirs', {'theirs.txt': 'x\n'}, old))
        self.git('branch', '-q', '-D', 'theirs')
        found = self.listed()
        self.assertEqual({name for name in found if name}, {'feat/one', 'origin/feat/one'})
        self.assertIn('another version of it: origin/feat/one', found['feat/one'])
        self.assertIn('another version of it: feat/one', found['origin/feat/one'])
        self.assertTrue(self.changes('one').startswith('feat/one\n'), 'the end of a name is first that of here')
        self.assertTrue(self.changes('origin/feat/one').startswith('origin/feat/one\n'))

    def test_r1_files_that_nobody_saved_with_a_branch_without_one_and_in_the_main_line(self):
        self.write('new.txt', 'x\n', self.tree('with', 'feat/with'))
        self.git('worktree', 'add', '-q', '--detach', str(self.root / 'without'))
        self.write('a.txt', 'x\n', self.root / 'without')
        self.git('worktree', 'add', '-q', '--detach', str(self.root / 'clean'))
        self.write('specs/F-1-x/design.md', '# Only a new spec\n')
        found = self.listed()
        self.assertEqual({name for name in found if name}, {'feat/with', str(self.root / 'without'), 'main'})
        for name in ('feat/with', 'main'):
            self.assertIn('changes: 1 file, +1 -0; 1 not saved in a commit', found[name])
        self.assertIn(', without a branch', found[str(self.root / 'without')])
        self.assertTrue(self.changes('without').startswith(str(self.root / 'without')))

    def test_r1_the_folder_of_verify_is_never_listed_and_one_that_says_that_it_is_one_is_named(self):
        kept = self.root / 'home/.cache/harness-verify/tree'
        fake = self.root / 'fake'
        for folder in (kept, fake):
            self.git('worktree', 'add', '-q', '--detach', str(folder))
            self.write('left.txt', 'x\n', folder)
            self.write('.harness/verification-tree', '', folder)
        said = self.changes(env={'HARNESS_VERIFY_DIR': str(kept.parent)})
        self.assertIn('Nothing is seen that waits', said)
        self.assertNotIn(str(kept), said)
        self.assertIn(f'{fake} is not looked at: it has the mark of a folder of `verify`', said)

    def test_r1_work_that_is_in_the_main_line_in_any_way_does_not_wait(self):
        self.branch('merged', {'merged.txt': 'x\n'})
        self.git('merge', '-q', '--no-ff', '--no-edit', 'merged')
        self.branch('squashed', {'a.txt': 'one\ntwo\n3\nfour\n', 's.txt': 'x\n'})
        self.squashed('squashed')
        copied = self.branch('copied', {'c.txt': 'x\n'})
        self.write('other.txt', 'x\n')
        self.save()
        self.git('cherry-pick', copied)
        self.branch('empty', {})
        self.assertIn('Nothing is seen that waits', self.changes())
        self.assertIn('squashed: nothing of it is seen that waits to enter main.', self.changes('squashed'))

    def test_r1_a_squashed_branch_does_not_come_back_when_the_main_line_goes_on(self):
        self.branch('squashed', {'a.txt': 'one\ntwo\n3\nfour\n'})
        self.squashed('squashed')
        self.write('a.txt', 'one\ntwo\nthe third\nfour\n')
        self.save()
        self.assertIn('Nothing is seen that waits', self.changes())
        self.branch('waits', {'a.txt': 'one\ntwo\nanother\nfour\n'}, self.first)
        self.assertEqual({name for name in self.listed() if name}, {'waits'}, 'one in conflict that nobody received')

    def test_r1_r2_work_that_only_the_main_line_of_the_server_has_does_not_wait(self):
        for name in ('merged', 'squashed'):
            self.branch(name, {name + '.txt': 'x\n'})
        self.git('switch', '-q', '-c', 'there')
        self.git('merge', '-q', '--no-ff', '--no-edit', 'merged')
        self.squashed('squashed')
        self.server('main', self.commit())
        self.git('switch', '-q', 'main')
        self.git('branch', '-q', '-D', 'there')
        said = self.changes()
        self.assertIn('Nothing is seen that waits', said)
        self.assertNotIn('\norigin/main', said)
        self.bring(said, 'is ahead of the one of here')

    def bring(self, said, how):
        """The printed command brings the main line of the server, as it is."""
        lines = said.splitlines()
        [at] = [at for at, line in enumerate(lines) if 'main of the server' in line]
        self.assertIn(how, lines[at])
        self.assertTrue(lines[at].endswith('To bring it:'))
        words = shlex.split(lines[at + 1])
        self.assertEqual(words[0], 'git')
        self.git(*words[1:])
        self.assertEqual(self.git('merge-base', 'main', REMOTE + 'main').strip(), self.commit(REMOTE + 'main'))
        self.assertNotIn('of the server', self.changes())

    def test_r2_the_main_line_of_the_server_apart_from_that_of_here_or_without_a_folder(self):
        self.server('main', self.branch('there', {'there.txt': 'x\n'}))
        self.git('branch', '-q', '-D', 'there')
        self.git('switch', '-q', '-c', 'elsewhere')
        self.bring(self.changes(), 'is ahead')
        self.git('switch', '-q', 'main')
        self.server('main', self.branch('there', {'more.txt': 'x\n'}))
        self.git('branch', '-q', '-D', 'there')
        self.write('mine.txt', 'x\n')
        self.save()
        said = self.changes()
        self.assertIn('have each something that the other lacks. A merge joins them. Without a word, it writes over what Git ignores', said)
        self.assertNotIn('To bring it', said)

    def test_r1_the_head_of_the_server_is_a_name_and_hides_nothing(self):
        self.server('feat/x', self.branch('feat/x', {'x.txt': 'x\n'}))
        self.git('branch', '-q', '-D', 'feat/x')
        self.git('symbolic-ref', REMOTE + 'HEAD', REMOTE + 'feat/x')
        self.assertEqual({name for name in self.listed() if name}, {'origin/feat/x'})
        self.git('update-ref', '--no-deref', REMOTE + 'HEAD', self.branch('y', {'y.txt': 'x\n'}))
        self.git('branch', '-q', '-D', 'y')
        self.assertEqual({name for name in self.listed() if name}, {'origin/feat/x', 'origin/HEAD'})

    def test_r12_names_of_others_are_seen_and_quoted(self):
        ran = self.root / 'ran'
        names = ['x;id', 'a$(touch${IFS}ran)', "it's", 'mark-\u202egnp']
        for name in names:
            self.branch(name, {'n.txt': name})
        self.git('update-ref', 'refs/heads/-rf', self.branch('dash', {'n.txt': 'x\n'}))
        self.git('branch', '-q', '-D', 'dash')
        said = self.changes()
        self.assertNotIn('\u202e', said)
        self.assertIn('mark-<U+202E>gnp', said)
        for name in [*names, '-rf']:
            told = self.changes('--change=' + name)
            [line] = [line for line in told.splitlines() if line.startswith('To read what')]
            order = line.split(': ', 1)[1]
            words = self.command('bash', '-c', f'printf "%s\\0" {order}').stdout.split('\0')[:-1]
            self.assertEqual(words, ['./.agents/bootstrap.sh', 'changes', '--change=-rf' if name == '-rf' else name, '--diff'])
            self.assertIn('n.txt', self.changes(*words[2:]))
        self.assertFalse(ran.exists())
        self.assertIn('Usage:', self.changes('-rf', code=1))

    def test_r12_a_text_of_a_commit_and_a_name_of_a_file_are_seen(self):
        self.git('switch', '-q', '-c', 'feat/x')
        self.write('a\x1b[31m\n  new  b.txt', 'red \x1b[31m\u200b\n')
        self.git('add', '-A')
        self.git('commit', '-q', '-m', 'say \x1b[2J')
        self.git('switch', '-q', 'main')
        for said in (self.changes(), self.changes('x'), self.changes('x', '--diff')):
            self.assertNotIn('\x1b', said)
            self.assertNotIn('\u200b', said)
        self.assertIn('new  a␛[31m␊  new  b.txt', self.changes('x'))
        self.assertIn('+red ␛[31m<U+200B>', self.changes('x', '--diff'))

    def test_r1_two_things_never_have_the_same_name(self):
        self.branch('origin/x', {'here.txt': 'x\n'})
        self.server('x', self.branch('other', {'there.txt': 'x\n'}))
        self.git('branch', '-q', '-D', 'other')
        self.assertEqual({name for name in self.listed() if name}, {'refs/heads/origin/x', REMOTE + 'x'})
        self.assertIn('there.txt', self.changes(REMOTE + 'x'))
        self.branch('one/y', {'y.txt': 'x\n'})
        self.branch('two/y', {'y.txt': 'y\n'})
        said = self.changes('y', code=1)
        self.assertIn('one/y', said)
        self.assertIn('two/y', said)
        self.assertIn('there is no change z', self.changes('z', code=1))

    def test_r1_what_cannot_be_looked_at_is_named_and_the_rest_is_shown(self):
        self.branch('feat/x', {'x.txt': 'x\n'})
        gone, stolen, broken = self.tree('gone', 'one'), self.tree('stolen', 'two'), self.tree('broken', 'three')
        gone.rename(self.root / 'moved')
        (stolen / '.git').unlink()
        self.command('git', 'init', '-q', stolen)
        (broken / 'closed').mkdir()
        self.write('closed/x', 'x', broken)
        (broken / 'closed').chmod(0)
        self.addCleanup((broken / 'closed').chmod, 0o700)
        self.git('worktree', 'add', '-q', '--orphan', '-b', 'new', str(self.root / 'orphan'))
        found = self.listed()
        self.assertEqual({name for name in found if name}, {'feat/x', 'three'})
        self.assertIn('NOT LOOKED AT, its folder: git ls-files', found['three'])
        self.assertIn(f'{gone} is not looked at: it is not there', found[''])
        self.assertIn(f'{stolen} is not looked at: it is no more a folder of this repository', found[''])
        self.assertIn(f'{self.root / "orphan"} is not looked at: its branch has no commit yet', found[''])

    def test_r1_which_is_the_main_line(self):
        self.branch('develop', {'x.txt': 'x\n'})
        self.assertIn('more than one branch can be the main line: main, develop', self.changes(code=1))
        self.write('.agents/agentic.json', '{"proofs": {"main_line": "develop"}}')
        self.assertIn('wait to enter develop', self.changes().replace('waits', 'wait'))
        self.write('.agents/agentic.json', '{"proofs": {"main_line": "none"}}')
        self.assertIn('there is no branch none', self.changes(code=1))
        self.command('git', 'init', '-q', '-b', 'main', self.root / 'new')
        self.assertIn('no commit yet: make the first one', self.changes(root=self.root / 'new', code=1))

    def test_r1_what_nobody_read_is_said_also_when_nothing_waits(self):
        self.git('config', 'filter.large.clean', 'false')
        self.write('.gitattributes', '*.bin filter=large\n')
        self.git('-c', 'filter.large.clean=cat', 'add', '-A')
        self.write('big.bin', 'x\n')
        self.git('-c', 'filter.large.clean=cat', 'add', '-A')
        self.git('-c', 'filter.large.clean=cat', 'commit', '-q', '-m', 'big')
        self.git('update-index', '--add', '--cacheinfo', '160000,' + self.first + ',vendor')
        self.git('commit', '-q', '-m', 'a submodule')
        (self.shop / 'vendor').mkdir()
        found = self.listed()
        self.assertIn('vendor: its files were not looked at', found['main: nothing is seen that waits, but'])
        self.assertIn('nobody read them', found['main: nothing is seen that waits, but'])
        self.assertIn('  big.bin', found['main: nothing is seen that waits, but'])
        self.write('big.bin', 'y\n')
        self.assertIn('NOT LOOKED AT:\n    big.bin: the filter large', self.listed()['main'])

    def test_r1_a_copy_with_part_of_the_history_says_that_it_is_not_certain(self):
        self.branch('feat/x', {'x.txt': 'x\n'})
        self.write('more.txt', 'x\n')
        self.save()
        part = self.root / 'part'
        self.git('clone', '-q', '--depth', '1', '--no-single-branch', f'file://{self.shop}', str(part))
        said = self.changes(root=part)
        self.assertIn('This copy has only a part of the history: what is in the main line can be shown', said)
        self.assertIn('conflicts with main: not known: this copy has only a part of the history', said)


if __name__ == '__main__':
    main()
