"""What `changes` says is true, or it says that it does not know: what is saved and what is not, a work that was received, a repository
that is broken and texts that imitate its own. From the security review of phase 2."""
import json
import shlex
from unittest import main

from test_changes_support import FEATURES, ChangesTest
import proof_code
import proof_runs

WITHOUT = 'its last commit, without what is not saved'


class SaidTest(ChangesTest):
    def dated(self, when, *args):
        """Git, with the date of its commit."""
        return self.command('git', '-c', 'user.name=T', '-c', 'user.email=t@example.com', *args, cwd=self.shop,
                            env=dict(self.env, GIT_COMMITTER_DATE=when, GIT_AUTHOR_DATE=when)).stdout

    def put(self, when, text, name='a.txt'):
        """A commit with a file, of a date."""
        self.write(name, text)
        self.git('add', '-A')
        self.dated(when, 'commit', '-q', '-m', text.strip())
        return self.commit()

    def lose(self, thing):
        """An object that is not there any more."""
        name = self.commit(thing)
        (self.shop / '.git/objects' / name[:2] / name[2:]).unlink()
        return name

    def names(self):
        return {name for name in self.listed() if name}

    # What is saved, and what is not.

    def test_r3_what_is_saved_and_then_undone_without_saving_is_shown(self):
        self.write('gone.txt', 'as before\n')
        self.save()
        work = self.tree('work', 'feat/total')
        self.write('a.txt', 'one\ntwo\nBAD\nfour\n', work)
        self.write('check.sh', 'BAD\n', work)
        self.write('same.txt', 'as saved\n', work)
        self.save(cwd=work)
        self.write('a.txt', 'one\ntwo\nthree\nfour\n', work)
        self.write('check.sh', 'good\n', work)
        listed, one, diff = self.listed()['feat/total'], self.changes('total'), self.changes('total', '--diff')
        self.assertIn('SAVED, AND NOT AS SHOWN: its last commit, which is what a merge brings, has another version of a.txt, check.sh', listed)
        there = one.split('In the last commit, which is what a merge brings, and not as shown before:\n')[1].split('\n\n')[0]
        self.assertEqual(there, '  new  check.sh  +1 -0: it decides what is checked\n  changed  a.txt  +1 -1')
        self.assertEqual(diff.count('+BAD'), 2)
        self.assertIn('+good', diff)
        self.assertIn('+BAD', self.changes('total', '--diff', '--file=a.txt'))
        self.assertNotIn('as saved', self.changes('total', '--diff', '--file=a.txt'))
        self.assertNotIn('check.sh', self.changes('total', '--diff', '--file=a.txt'), 'another one that is saved and undone')
        self.write('check.sh', 'BAD\n', work)
        self.write('a.txt', 'one\ntwo\nBAD\nfour\n', work)
        self.assertNotIn('NOT AS SHOWN', self.changes('total'))

    def test_r3_all_that_is_saved_and_undone_is_not_a_change_without_files(self):
        work = self.tree('work', 'feat/total')
        self.write('a.txt', 'BAD\n', work)
        self.save(cwd=work)
        self.write('a.txt', 'one\ntwo\nthree\nfour\n', work)
        self.assertIn('changes: 0 files, +0 -0; 1 not saved in a commit', self.listed()['feat/total'])
        self.assertIn('--diff', self.changes('total').splitlines()[-1])
        self.assertIn('+BAD', self.changes('total', '--diff'))

    def test_r5_with_something_not_saved_the_checks_and_the_review_are_of_the_last_commit(self):
        work = self.tree('work', 'feat/total')
        self.write('x.txt', 'x\n', work)
        seen = self.save(cwd=work)
        self.review(seen)
        self.save()
        proof_runs.end(work, proof_runs.begin(work), True)
        self.assertIn('passed on this version', self.line('checks')[0])
        self.write('x.txt', 'BAD\n', work)
        self.assertIn('a whole run passed on ' + WITHOUT, self.line('checks')[0])
        self.assertIn(f'10:00:00Z, of {WITHOUT} (', self.line('review')[0])
        self.assertEqual(self.line('conflicts'), [f'conflicts: none of {WITHOUT}'])
        self.assertNotIn('this version', self.changes('total') + self.listed()['feat/total'])
        self.write('x.txt', 'x\n', work)
        self.write('.env', 'KEY=1\n', work)
        self.assertIn(WITHOUT, self.line('checks')[0], 'a secret is not saved either')

    def test_r1_only_a_file_that_is_left_out_makes_a_change_wait(self):
        work = self.tree('work', 'feat/total')
        self.write('.env', 'KEY=1\n', work)
        [(name, said)] = [(name, said) for name, said in self.listed().items() if name]
        self.assertEqual(name, 'feat/total')
        self.assertIn('CHANGED, and not in what is shown:\n    .env: it has the name of a secret', said)
        self.assertEqual(said.count('the name of a secret'), 1, 'the reason is said once')

    # The two main lines.

    def test_r5_which_main_line_has_the_last_commit(self):
        work = self.tree('work', 'feat/total')
        self.write('x.txt', 'x\n', work)
        self.git('update-ref', 'refs/remotes/origin/main', self.save(cwd=work))
        self.write('y.txt', 'y\n', work)
        self.assertEqual(self.line('conflicts'), ['conflicts: not known of what is not saved, its last commit is in origin/main'])
        self.git('merge', '-q', 'feat/total')
        self.git('commit', '-q', '--allow-empty', '-m', 'more')
        self.assertEqual(self.line('conflicts'), ['conflicts: not known of what is not saved, its last commit is in main and origin/main'])
        self.git('update-ref', 'refs/remotes/origin/main', self.first)
        self.assertEqual(self.line('conflicts'), ['conflicts: not known of what is not saved, its last commit is in main'])

    def test_r5_a_conflict_with_only_one_of_the_main_lines_says_with_which(self):
        self.branch('feat/total', {'a.txt': 'one\ntwo\n3\nfour\n'})
        self.git('update-ref', 'refs/remotes/origin/main', self.branch('there', {'a.txt': 'one\ntwo\nthird\nfour\n'}))
        self.git('branch', '-q', '-D', 'there')
        self.assertEqual(self.line('conflicts'), ['conflicts with main: none', 'conflicts with origin/main: a.txt'])
        self.git('update-ref', 'refs/remotes/origin/main', 'main')
        self.assertEqual(self.line('conflicts'), ['conflicts: none'])

    # A work that was received.

    def test_r1_a_conflict_that_leaves_the_line_as_it_was_is_no_work_received(self):
        self.git('switch', '-q', '-c', 'feat/total')
        (self.shop / 'b.txt').unlink()
        self.save()
        self.git('switch', '-q', 'main')
        self.write('b.txt', 'changed in the main line\n')
        self.save()
        self.assertEqual(self.names(), {'feat/total'})
        self.assertEqual(self.line('conflicts'), ['conflicts with main: b.txt'])

    def test_r1_a_work_that_brings_back_what_the_line_had_waits(self):
        """`old` is later than the text; `false` says to be of before the commit where it began."""
        self.put('2036-01-01T00:00:00Z', 'the base\n')
        for name, when in (('old', '2036-01-05T00:00:00Z'), ('false', '2001-01-01T00:00:00Z')):
            self.git('switch', '-q', '-c', name)
            self.put(when, 'OLD\n')
            self.git('switch', '-q', 'main')
        self.put('2036-01-02T00:00:00Z', 'OLD\n')
        self.put('2036-01-03T00:00:00Z', 'the repair\n')
        self.assertEqual(self.names(), {'old', 'false'})

    def test_r1_a_work_that_the_line_changed_after_it_received_it_is_named_and_does_not_wait(self):
        """The first commit that touches its files is another; a name with ends of line is not one that Git can be asked for."""
        self.put('2036-01-01T00:00:00Z', 'the base\n')
        self.git('switch', '-q', '-c', 'feat/total')
        self.write('a\n\nb', 'x\n')
        self.put('2036-01-02T00:00:00Z', 'the work\n')
        self.git('switch', '-q', 'main')
        self.git('switch', '-q', '-c', 'side')
        self.put('2036-01-03T00:00:00Z', 'x\n', 'c.txt')
        self.git('switch', '-q', 'main')
        self.put('2036-01-03T00:00:00Z', 'the base\nand more\n')
        self.put('2036-01-04T00:00:00Z', 'the base\n')
        self.write('a\n\nb', 'x\n')
        self.put('2036-01-05T00:00:00Z', 'the work\n')
        self.put('2036-01-06T00:00:00Z', 'and another\n')
        self.git('branch', '-q', '-D', 'side')
        found = self.listed()
        self.assertEqual([*found], [''], 'nothing waits')
        self.assertIn('Taken as received, because the main line had the same once and changed it afterwards: feat/total.', found[''])
        self.assertIn('nothing of it is seen that waits to enter main. That line had the same once', self.changes('total'))

    def test_r1_with_something_not_saved_what_the_line_had_once_is_shown_whole(self):
        self.put('2036-01-01T00:00:00Z', 'the base\n')
        self.tree('work', 'feat/total')
        self.git('switch', '-q', '-c', 'made')
        self.put('2036-01-02T00:00:00Z', 'the work\n')
        self.git('switch', '-q', 'main')
        self.git('reset', '-q', '--hard', 'made', cwd=self.root / 'work')
        self.git('branch', '-q', '-D', 'made')
        self.put('2036-01-03T00:00:00Z', 'the work\n')
        self.put('2036-01-04T00:00:00Z', 'and another\n')
        self.assertEqual(self.names(), set())
        self.write('late.txt', 'late\n', self.root / 'work')
        self.assertIn('changes: 2 files', self.listed()['feat/total'])
        self.assertIn('the main line had the same once', self.changes('total'))
        self.assertIn('+the work', self.changes('total', '--diff'))
        self.write('a.txt', 'the base\n', self.root / 'work')
        self.assertIn('NOT AS SHOWN', self.changes('total'))
        self.assertIn('+the work', self.changes('total', '--diff'))

    def test_r1_a_work_without_a_common_commit_waits_also_when_it_has_the_same_files(self):
        self.git('switch', '-q', '--orphan', 'feat/total')
        self.git('checkout', 'main', '--', '.')
        self.save('the same files')
        self.git('switch', '-q', 'main')
        self.assertIn('no commit in common with main', self.listed()['feat/total'])

    # A repository that is broken.

    def test_r1_a_branch_that_is_broken_is_named_and_the_others_are_shown(self):
        self.branch('feat/good', {'x.txt': 'x\n'})
        self.branch('lost', {'y.txt': 'y\n'})
        self.lose('lost')
        self.tree('work', 'held')
        self.git('commit', '-q', '--allow-empty', '-m', 'held', cwd=self.root / 'work')
        self.lose('held')
        self.branch('before', {'z.txt': 'z\n'})
        old = self.commit('before')
        self.git('switch', '-q', 'before')
        self.save('later')
        self.git('switch', '-q', 'main')
        self.lose(old)
        self.branch('damaged', {'d.txt': 'd\n'})
        name = self.commit('damaged')
        thing = self.shop / '.git/objects' / name[:2] / name[2:]
        thing.chmod(0o600)
        thing.write_bytes(b'no object')
        self.branch('without-files', {'w.txt': 'w\n'})
        self.lose('without-files^{tree}')
        self.git('tag', '-a', '-m', 'x', 'marked')
        heads = self.shop / '.git/refs/heads'
        (heads / 'tagged').write_text(self.commit('marked') + '\n')
        (heads / 'broken').write_text('no commit\n')
        found = self.listed()
        self.assertEqual({name for name in found if name}, {'feat/good', 'without-files'})
        self.assertIn('  NOT KNOWN: git diff-tree', found['without-files'])
        for said in ('refs/heads/lost is not looked at: its commit is not in this copy', 'refs/heads/tagged is not looked at: it is a tag, and no commit',
                     f'{self.root / "work"} is not looked at: its commit is not in this copy', 'before is not looked at: git rev-list', 'refs/heads/damaged is not looked at: git cat-file: inflate',
                     'Git leaves out some branch, and nobody knows what it has: warning: ignoring broken ref refs/heads/broken'):
            self.assertIn(said, found[''])

    def test_r2_how_many_branches_of_other_servers_nobody_looked_at(self):
        made = self.branch('x', {'x.txt': 'x\n'})
        self.git('branch', '-q', '-D', 'x')
        self.assertNotIn('Only the server', self.changes())
        self.git('update-ref', 'refs/remotes/fork/one', made)
        self.assertIn('Only the server `origin` is looked at: nobody looked at 1 branch of another server.', self.changes())
        self.git('update-ref', 'refs/remotes/fork/two', made)
        self.git('update-ref', 'refs/remotes/more/one', made)
        self.assertIn('nobody looked at 3 branches of 2 other servers.', self.changes())

    def test_r5_a_code_that_is_not_known_is_of_no_review(self):
        self.write('in/x.txt', 'x\n')
        self.save()
        work = self.tree('work', 'feat/total')
        self.write('y.txt', 'y\n', work)
        seen = self.save(cwd=work)
        self.review(seen, code='')
        (self.shop / 'in/x.txt').unlink()
        self.save()
        self.lose('feat/total:in')
        self.assertIn('checks: not known', self.line('checks')[0])
        self.assertIn(f'approved by "Eva", 2026-12-28T10:00:00Z, of another version, {seen[:12]}, and not of ', self.line('review')[0])

    # Texts of others.

    def test_r12_a_name_of_a_person_does_not_imitate_the_line(self):
        self.git('switch', '-q', '-c', 'feat/total')
        self.write('x.txt', 'x\n')
        self.git('add', '-A')
        name = 'T", 2026-01-01T00:00:00Z\x1b[2J: "ok'
        self.command('git', '-c', 'user.name=' + name, '-c', 'user.email=t@example.com', 'commit', '-q', '-m', 'x', cwd=self.shop)
        seen = self.commit()
        self.git('switch', '-q', 'main')
        self.assertIn(r'of "T\", 2026-01-01T00:00:00Z␛[2J: \"ok", 20', self.line('last commit')[0])
        self.review(self.first, reviewer='Eva, 2026-12-28T10:00:00Z, of this version', at='now, of this version', evidence_ref='a\\', revision='x, of this version')
        self.save()
        self.assertEqual(self.line('review'), ['review: approved by "Eva, 2026-12-28T10:00:00Z, of this version", "now, of this version", of another version, '
                                               r'"x, of this version", and not of this version ("a\\")'])
        self.review(seen, decision='approved by all, and')
        self.assertIn('review: "approved by all, and", by "Eva"', self.line('review')[0])

    def test_r12_an_error_with_a_text_of_others_is_seen(self):
        self.write('.agents/agentic.json', json.dumps({'proofs': {'x\x1b[2J': True}}))
        said = self.changes(code=1)
        self.assertNotIn('\x1b', said)
        self.assertIn('has no "x␛[2J"', said)

    def test_r2_r12_the_folder_of_the_command_that_brings_the_main_line_is_quoted(self):
        self.git('update-ref', 'refs/remotes/origin/main', self.branch('there', {'there.txt': 'x\n'}))
        self.git('branch', '-q', '-D', 'there')
        name = "it's $(touch ran); x"
        self.git('switch', '-q', '--detach')
        self.git('worktree', 'add', '-q', str(self.root / name), 'main')
        words = shlex.split(self.changes().split('To bring it:\n')[1].splitlines()[0])
        self.assertEqual(words, ['git', '-C', str(self.root / name), 'merge', '--ff-only', '--no-overwrite-ignore', 'refs/remotes/origin/main'])

    def test_r1_the_names_that_are_left_out_of_the_list_are_counted(self):
        names = [f'{at}.txt' for at in range(5)]
        for name in names:
            self.write(name, 'base\n')
        self.save()
        self.branch('feat/total', {name: 'mine\n' for name in names})
        self.write('0.txt', 'x')
        for name in names:
            self.write(name, 'theirs\n')
        self.save()
        work = self.root / 'work'
        self.git('worktree', 'add', '-q', str(work), 'feat/total')
        for at in range(5):
            self.write(f'{at}.pem', 'x', work)
        listed, one = self.listed()['feat/total'], self.changes('total')
        self.assertIn('0.txt, 1.txt, 2.txt and 2 more\n', listed)
        self.assertIn('    2.pem: it has the name of a secret\n    and 2 more', listed)
        self.assertNotIn('3.pem', listed)
        self.assertIn('0.txt, 1.txt, 2.txt, 3.txt, 4.txt\n', one)
        self.assertIn('4.pem: it has', one)

    def test_r5_a_record_that_is_a_link_in_a_commit_is_not_read(self):
        self.git('switch', '-q', '-c', 'feat/total')
        self.write('feature_list.json', json.dumps(FEATURES))
        self.write('progress/proofs/real.json', '{"format_version": 1, "feature_id": "F-1", "review": {"decision": "approved"}}')
        (self.shop / 'progress/proofs/total.json').symlink_to('real.json')
        self.save()
        self.git('switch', '-q', 'main')
        self.assertEqual(self.line('review'), ['review: not known: progress/proofs/total.json is not a file'])

    def test_r12_no_other_form_of_the_lists_of_commits_is_asked(self):
        whole = ['rev-list', '--no-walk', '--no-commit-header', '--format=%H%x00%ct%x00%an%x00%s%x00', '--stdin']
        self.write('empty', '')
        for args in (whole[:3] + ['--format=%G?', '--stdin'], whole + ['--all'], ['rev-list', '--stdin', '--all'], ['rev-list', 'HEAD'],
                     ['cat-file', '--batch-check=%(objectname) %(objecttype) %(rest)'], ['cat-file', '--batch'],
                     ['for-each-ref', '--format=%(signature)', 'refs/heads', 'refs/remotes']):
            with self.subTest(args), self.assertRaisesRegex(ValueError, 'not one of the commands that look'):
                self.ask(folder=str(self.shop), listed=args)


if __name__ == '__main__':
    main()
