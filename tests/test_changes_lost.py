"""What the next steps of `changes` would lose, or let in without a yes: the printed commands are run as they are (R5, R10, R11, R13)."""
import json
from unittest import main

from changes_steps import PROOF, StepsTest
from test_changes_support import FEATURES

SERVER = 'refs/remotes/origin/main'


class LostTest(StepsTest):
    def in_the_way(self, *names, name='total', place=None):
        said = self.changes(name)
        self.assertIn(f'IN THE WAY, not saved in {place or self.shop} and also in the merge: {", ".join(names)}.\n', said)
        return said

    def test_r11_a_file_in_the_place_of_a_folder_that_git_ignores(self):
        self.branch('feat/total', {'dir': 'a file\n'})
        self.write('.gitignore', '.env\n.harness/\n__pycache__/\nother/\n')
        self.write('dir/.env', 'KEY=1\n')
        self.write('other/x', 'x\n')
        self.save()
        said = self.in_the_way('dir', 'dir/.env')
        self.assertIn('nothing was checked: main cannot move', self.do(said, ' integrate ', ok=False))
        self.assertEqual((self.shop / 'dir/.env').read_text(), 'KEY=1\n')
        (self.shop / 'dir/.env').unlink()
        (self.shop / 'dir').rmdir()
        self.assertNotIn('IN THE WAY', self.changes('total'))

    def test_r11_what_only_the_main_line_of_the_server_has_enters_too(self):
        """The change was made on it: its difference does not have what came from there, and the merge writes it."""
        self.git('switch', '-q', '-c', 'there')
        self.write('build/picture.bin', b'\0\1')
        self.git('add', '-f', 'build/picture.bin')
        there = self.save()
        self.git('switch', '-q', 'main')
        self.git('update-ref', SERVER, there)
        self.branch('feat/total', {'a.txt': 'mine\n'}, start='there')
        self.git('branch', '-q', '-D', 'there')
        self.write('build/picture.bin', 'of the person\n')
        said = self.in_the_way('build/picture.bin')
        self.assertIn('changes: 1 file', said)
        self.assertIn('NOT TEXT, and it enters with the others: build/picture.bin (2 bytes).', said)

    def test_r11_a_file_that_the_main_line_renamed(self):
        self.branch('feat/total', {'a.txt': 'one\ntwo\nthree\nmine\n'})
        self.git('mv', 'a.txt', 'z.txt')
        self.save()
        self.write('a.txt', 'another with the old name\n')
        self.assertNotIn('IN THE WAY', self.changes('total'))
        self.write('z.txt', 'one\ntwo\nthree\nfour\nof the person\n')
        self.in_the_way('z.txt')

    def test_r11_what_is_only_prepared_or_was_not_looked_at_is_in_the_way(self):
        commit = self.branch('feat/total', {'b.txt': 'mine\n', 'in/file.txt': 'mine\n'})
        self.write('b.txt', 'prepared\n')
        self.git('add', 'b.txt')
        self.write('b.txt', 'other\n')  # as in the last commit
        self.in_the_way('b.txt')
        self.git('reset', '-q')
        self.command('git', 'init', '-q', self.shop / 'in')
        self.write('in/x', 'x\n')
        self.in_the_way('in')
        self.assertIn(f'integrate {commit}', self.changes('total'))

    def test_r11_by_hand_nothing_is_merged_over_a_file(self):
        """No option of Git protects what it ignores in a merge that is no fast-forward."""
        self.git('rm', '-q', 'docs/factory.md')
        self.save()
        self.git('switch', '-q', '-c', 'feat/total')
        self.write('.env', 'KEY=0\n')
        self.git('add', '-f', '.env')
        commit = self.save()
        self.git('switch', '-q', 'main')
        self.write('.env', 'KEY=1\n')
        for folder in ('main', 'other'):  # with the folder of the main line, and without one
            if folder == 'other':
                self.git('switch', '-q', '-c', folder)
            said = self.in_the_way('.env')
            self.assertIn('is given once nothing is in the way', said)
            self.assertNotIn('merge --no-ff', said)
        (self.shop / '.env').unlink()
        self.do(self.changes('total'), 'merge --no-ff')
        self.assertEqual(self.commit('main^2'), commit)

    def test_r11_a_conflict_does_not_write_over_a_file(self):
        """Neither the change of branch nor the merge that it gives."""
        self.git('switch', '-q', '-c', 'feat/total')
        self.write('.env', 'KEY=0\n')
        self.write('a.txt', 'mine\n')
        self.git('add', '-f', '.env')
        self.save()
        self.git('switch', '-q', 'main')
        self.write('a.txt', 'theirs\n')
        self.save()
        said = self.changes('total')
        self.write('.env', 'KEY=1\n')  # after it was looked at
        self.do(said, ' merge ', ok=False)
        self.assertEqual((self.shop / '.env').read_text(), 'KEY=1\n')
        self.assertEqual(self.git('branch', '--show-current').strip(), 'main')
        said = self.in_the_way('.env')
        self.assertIn('it cannot enter main with its conflict in a.txt', said)
        self.assertNotIn(' merge refs/', said)
        # In the folder of the change, what the main line brings.
        self.git('add', '-f', '.env')
        self.save()
        self.work = self.root / 'work'
        self.git('worktree', 'add', '-q', '-b', 'feat/other', str(self.work), self.first)
        self.write('.git/info/exclude', '.env\n')
        self.write('.env', 'KEY=2\n', self.work)
        self.write('a.txt', 'mine\n', self.work)
        self.save(cwd=self.work)
        self.assertNotIn(' merge refs/', self.in_the_way('.env', name='other', place=self.work))

    def test_r13_the_way_back_to_the_main_line_does_not_write_over_a_file(self):
        self.write('.env', 'KEY=0\n')
        self.git('add', '-f', '.env')
        self.save()
        self.git('switch', '-q', '-c', 'feat/late', 'main~1')
        self.write('.env', 'KEY=1\n')
        self.git('sparse-checkout', 'set', '--no-cone', '/*', '!/docs/')  # there no option of Git protects it
        self.assertNotIn('To go on in the main line', self.in_the_way('.env', name='late'))
        (self.shop / '.env').unlink()
        [line] = [line for line in self.changes('late').splitlines() if line.startswith('To go on in the main line: ')]
        self.command('sh', '-c', line.partition(': ')[2], cwd=self.root)
        self.assertEqual((self.shop / '.env').read_text(), 'KEY=0\n')

    def test_r11_what_the_server_has_does_not_write_over_a_file(self):
        """Nor after it was looked at."""
        self.write('.env', 'KEY=0\n')
        self.git('add', '-f', '.env')
        self.git('update-ref', SERVER, self.save())
        self.git('reset', '-q', '--hard', 'HEAD~1')
        said = self.changes()
        self.write('.env', 'KEY=1\n')
        self.do(said, 'merge --ff-only', ok=False)
        self.assertEqual((self.shop / '.env').read_text(), 'KEY=1\n')
        self.git('sparse-checkout', 'set', '--no-cone', '/*', '!/docs/')
        said = self.changes()
        self.assertIn('is ahead of the one of here.\nIN THE WAY, not saved in', said)
        self.assertNotIn('merge --ff-only', said)

    def test_r11_what_is_not_known_is_not_clear(self):
        """The folder where the merge runs cannot be read."""
        self.git('rm', '-q', 'docs/factory.md')
        self.save()
        self.branch('feat/total', {'dir/x': 'mine\n'})
        shut = self.shop / 'dir'
        shut.mkdir()
        (shut / 'mine').write_text('mine\n')
        shut.chmod(0)
        self.addCleanup(shut.chmod, 0o700)
        said = self.changes('total')
        self.assertIn(f'Nobody knows what a merge would lose in {self.shop}: ', said)
        self.assertNotIn(' merge --no-ff', said)

    def test_r11_by_hand_nothing_is_merged_over_what_is_prepared(self):
        """Git refuses such a merge, and first it puts back the files that it was told not to look at."""
        self.git('rm', '-q', 'docs/factory.md')
        self.write('kept.txt', 'one\n')
        self.save()
        self.branch('feat/total', {'a.txt': 'mine\n'})
        self.git('update-index', '--assume-unchanged', 'kept.txt')
        self.write('kept.txt', 'of the person\n')
        self.write('new.txt', 'x\n')
        said = self.changes('total')
        self.git('add', 'new.txt')
        self.assertIn('new.txt', self.do(said, ' merge --no-ff', ok=False))
        self.assertEqual((self.shop / 'kept.txt').read_text(), 'of the person\n')
        self.git('reset', '-q')
        self.do(said, ' merge --no-ff')
        self.assertEqual((self.shop / 'kept.txt').read_text(), 'of the person\n')

    def test_r13_a_folder_with_a_rebase_half_done_stays(self):
        """It is clean, in no branch and in the main line, and Git keeps apart what the person had."""
        self.done()
        self.write('a.txt', 'of the person\n', self.work)
        self.command('git', '-C', self.work, 'rebase', '-q', '-i', '--autostash', 'main', env=dict(self.env, GIT_SEQUENCE_EDITOR='echo break >'))
        self.assertEqual(self.status(self.work), [])
        said = self.changes(str(self.work))
        self.assertIn(f'Its folder stays: a rebase is half done in {self.work}', said)
        self.assertNotIn('worktree remove', said)

    def test_r13_a_folder_with_another_in_it_by_other_capitals_stays(self):
        self.done()
        inner = self.root / 'WORK/build/inner'
        if not inner.parents[1].exists():
            self.skipTest('here WORK is another folder')
        self.git('worktree', 'add', '-q', '--orphan', '-b', 'new', str(inner))
        # Git writes the name of the disk: the file where it keeps it can have another, as after the folder got other capitals.
        [place] = [place for place in (self.shop / '.git/worktrees').glob('*/gitdir') if 'inner' in place.read_text()]
        place.write_text(f'{inner}/.git\n')
        self.write('notes.txt', 'x\n', inner)
        self.assertNotIn('worktree remove', self.changes('total'))

    def test_r2_a_new_branch_with_work_that_nobody_saved(self):
        """Its last commit is in the main line, and its work is not."""
        self.work = self.tree('work', 'feat/total')
        self.write('a.txt', 'mine\n', self.work)
        self.assertIn('conflicts: not known of what is not saved, its last commit is in main\n', self.changes('total'))

    def done(self):
        """A change that is in the main line, with its folder."""
        self.work = self.tree('work', 'feat/total')
        self.write('a.txt', 'mine\n', self.work)
        self.write('progress/changes/said.jsonl', '{}\n', self.work)
        self.save(cwd=self.work)
        self.git('merge', '-q', '--no-ff', '-m', 'in', 'feat/total')
        said = self.changes('total')
        self.assertIn('worktree remove', said)
        return said

    def test_r13_a_folder_with_remarks_that_nobody_saved_stays(self):
        """`git worktree remove` believes `git status`, which can be told to say nothing."""
        before = self.done()
        self.git('config', 'status.showUntrackedFiles', 'no')
        draft = self.write('progress/changes/draft', 'the only copy\n', self.work)
        [last] = [line for line in before.splitlines() if 'worktree remove' in line]
        self.command('sh', '-c', last.partition(': ')[2], cwd=self.root, ok=False)
        self.assertTrue(draft.exists())
        for more in ((), ('--diff',)):
            said = self.changes('total', *more)
            self.assertIn('has remarks that nobody saved. Save them or take them away before it goes: progress/changes/draft', said)
            self.assertNotIn('worktree remove', said)
        draft.unlink()
        self.git('update-index', '--assume-unchanged', 'progress/changes/said.jsonl', cwd=self.work)
        self.write('progress/changes/said.jsonl', '{"a": 1}\n', self.work)
        self.assertNotIn('worktree remove', self.changes('total'))

    def test_r13_a_folder_with_another_of_the_project_in_it_stays(self):
        self.done()
        inner = self.work / 'build/inner'
        self.git('worktree', 'add', '-q', '--orphan', '-b', 'new', str(inner))
        self.write('notes.txt', 'x\n', inner)
        said = self.changes('total')
        self.assertIn(f'Its folder cannot go: {inner}, another one of the project, is in it.', said)
        self.assertNotIn('worktree remove', said)

    def test_r13_commits_without_a_branch_do_not_go_with_their_folder(self):
        self.work = self.root / 'loose'
        self.git('worktree', 'add', '-q', '--detach', str(self.work))
        self.write('a.txt', 'mine\n', self.work)
        commit = self.save(cwd=self.work)
        self.git('merge', '-q', '--squash', commit)
        self.save('squashed')
        said = self.changes(str(self.work))
        self.assertNotIn('worktree remove', said)
        [line] = [line for line in said.splitlines() if 'its commits would be lost with its folder' in line]
        self.command('sh', '-c', line.partition('keep them: ')[2].replace('<name>', 'kept'), cwd=self.root)
        self.assertEqual(self.commit('feat/kept'), commit)
        self.assertIn('worktree remove', self.changes('kept'))

    def test_r11_what_git_replace_gives_is_not_what_was_shown(self):
        commit = self.branch('feat/total', {'a.txt': 'mine\n'})
        other = self.branch('other', {'a.txt': 'nobody saw it\n'})
        self.git('replace', commit, other)
        said = self.changes('total')
        self.assertIn('NEXT: `git replace` gives something here another content', said)
        for word in ('integrate', 'workflow-review', ' merge '):
            self.assertNotIn(word, said.split('NEXT')[1].replace('a merge would', ''))
        self.git('replace', '-d', commit)
        self.assertIn(f'integrate {commit}', self.changes('total'))

    def test_r11_two_records_that_do_not_say_the_same(self):
        self.branch('feat/total', {'a.txt': 'mine\n'})
        self.review(self.commit('feat/total'))
        self.save()
        self.git('switch', '-q', 'feat/total')
        self.git('merge', '-q', '--no-edit', 'main')
        self.assertIn('lets this version in', self.changes('total'))
        self.review(self.commit(), decision='changes_requested')
        self.save()
        self.git('switch', '-q', 'main')
        self.review(self.commit('feat/total'))
        self.assertIn('nobody has approved this version of the feature F-1', self.changes('total'))

    def test_r11_another_feature_with_the_same_name(self):
        commit = self.branch('feat/total', {'a.txt': 'mine\n'})
        self.git('switch', '-q', 'feat/total')
        self.review(commit)
        self.write('feature_list.json', json.dumps({'features': [dict(FEATURES['features'][0], id='F-9')]}))
        self.write(PROOF, (self.shop / PROOF).read_text().replace('F-1', 'F-9'))
        self.save()
        self.git('switch', '-q', 'main')
        said = self.changes('total')
        self.assertIn('nobody knows whether it was reviewed: total is the feature F-1 in the main line, and F-9 in the change', said)
        self.assertNotIn('lets this version in', said)


if __name__ == '__main__':
    main()
