"""What comes between the look and the commit of `changes --save`, and what runs in it (R8, R9, R10)."""
import json
import re
import shlex
from unittest import main

from test_changes_support import SavingTest

# Of a colleague, in the folder of the change: with an index of its own, as from another computer.
THEIRS = '''(for name in $(env | sed -n 's/^\\(GIT_[A-Z_]*\\)=.*/\\1/p'); do unset "$name"; done; cd '{work}' && {more}
printf 'theirs\\n' >theirs.txt && "$real" add theirs.txt && "$real" -c core.hooksPath=/dev/null commit -q -m theirs -- theirs.txt) >&2'''

# The same without the lock that every other command of Git takes: only one that writes the branch itself does so.
QUIET = '''(for name in $(env | sed -n 's/^\\(GIT_[A-Z_]*\\)=.*/\\1/p'); do unset "$name"; done; cd '{work}'
export GIT_INDEX_FILE='{work}/../theirs' && "$real" read-tree HEAD && {change}
"$real" update-ref HEAD "$("$real" commit-tree "$("$real" write-tree)" -p HEAD -m theirs)") >&2'''
NEW = """printf 'theirs\\n' >theirs.txt && "$real" add theirs.txt &&"""


class BetweenTest(SavingTest):
    def theirs(self, more=''):
        return THEIRS.format(work=self.work, more=more)

    def quiet(self, change=NEW):
        return QUIET.format(work=self.work, change=change)

    def last(self):
        return self.git('log', '-1', '--format=%s', cwd=self.work).strip()

    def test_r8_a_commit_of_another_is_not_undone(self):
        """One that comes before the folder is compared, and one while the index of the commit is made."""
        self.write('a.txt', 'mine\n', self.work)
        for when in ('*"ls-files --others --exclude-standard"*', '*"update-index --add"*'):
            with self.subTest(when):
                tree = self.told()
                # The second one is of the index that has objects in the project, and not that of the look.
                then = self.theirs() if 'ls-files' in when else f'[ -z "$GIT_OBJECT_DIRECTORY" ] && {self.theirs()} || rmdir "{self.root}/once"'
                said = self.keep(tree, code=3, env=self.fake(when, then))
                self.assertIn('its last commit is another now, so nothing was saved. Look at it again', said)
                self.assertEqual((self.last(), self.files()), ('theirs', ['theirs.txt']))
                self.assertFalse(self.own().joinpath('smff-index').exists())
                self.assertEqual(self.status(), [' M a.txt'])
                self.git('reset', '-q', '--hard', 'HEAD^', cwd=self.work)
                self.write('a.txt', 'mine\n', self.work)

    def test_r8_one_that_comes_in_the_last_moment_is_named_as_undone(self):
        self.write('a.txt', 'mine\n', self.work)
        said = self.keep(self.told(), code=3, env=self.fake('*" commit -q "*', self.quiet()))
        self.assertIn('it does not come right after the commit that was shown, and undoes what the one before it has in theirs.txt.', said)
        self.assertEqual(self.files(), ['a.txt', 'theirs.txt'])
        self.assertEqual((self.work / 'theirs.txt').read_text(), 'theirs\n')

    def test_r8_ours_fails_and_another_made_a_commit(self):
        self.write('a.txt', 'mine\n', self.work)
        self.hook('pre-commit', 'real=git\n' + self.quiet() + '\nexit 1\n')
        self.assertIn('nothing was saved', self.keep(self.told(), code=1))
        self.assertEqual(self.last(), 'theirs')
        self.assertFalse(self.own().joinpath('smff-index').exists())
        self.assertFalse(self.own().joinpath('index.lock').exists())
        self.assertEqual(self.status(), [' M a.txt', 'D  theirs.txt', '?? theirs.txt'])

    def test_r8_no_other_git_works_in_the_folder_until_the_commit_is_made(self):
        """One that goes to another branch would take the commit there, and one that commits would be undone."""
        self.git('branch', 'other', self.branch('there', {'b.txt': 'x\n'}))
        for other in ('"$real" switch -q other', self.theirs()[:-len(' >&2')]):
            with self.subTest(other):
                self.write('a.txt', other + '\n', self.work)
                tree = self.told()
                # In a shell of its own: what a Git of ours gives to its programs is not in it.
                other = f"""env -u GIT_INDEX_FILE -u GIT_OBJECT_DIRECTORY real="$real" sh -c 'cd "$1"; '{shlex.quote(other)} - '{self.work}' 2>'{self.root}/heard'"""
                self.keep(tree, env=self.fake('*" commit -q "*', other))
                self.assertIn('index.lock', (self.root / 'heard').read_text())
                self.assertEqual((self.last(), self.files('feat/total')), ('Sums', ['a.txt']))
                self.assertEqual(self.git('branch', '--show-current', cwd=self.work).strip(), 'feat/total')
                self.assertFalse(self.own().joinpath('index.lock').exists())
                (self.work / 'theirs.txt').unlink(missing_ok=True)

    def test_r8_a_branch_at_the_same_commit_gets_the_commit_and_it_is_said(self):
        """Git goes to it without a lock."""
        self.write('a.txt', 'mine\n', self.work)
        for more, name in (('-c other', 'refs/heads/other'), ('--detach', 'no branch')):
            with self.subTest(more):
                said = self.keep(self.told(), code=3, env=self.fake('*" commit -q "*', f"\"$real\" -C '{self.work}' switch -q {more}"))
                self.assertIn(f'it is in {name}, where its folder went meanwhile', said)
                self.assertEqual(self.commit('feat/total'), self.first)
                self.git('switch', '-q', 'feat/total', cwd=self.work)
                self.write('a.txt', 'mine\n', self.work)

    def test_r8_a_branch_that_comes_before_the_lock_gets_nothing(self):
        """It is at the same commit: only its name says that it is another."""
        self.write('a.txt', 'mine\n', self.work)
        other = f"""[ -z "$GIT_OBJECT_DIRECTORY" ] && "$real" -C '{self.work}' switch -q -c other || rmdir '{self.root}/once'"""
        said = self.keep(self.told(), code=3, env=self.fake('*"update-index --add"*', other))
        self.assertIn('its last commit is another now, so nothing was saved', said)
        self.assertEqual({self.commit('other'), self.commit('feat/total')}, {self.first})

    def test_r8_a_lock_that_cannot_be_made_says_why(self):
        self.write('a.txt', 'mine\n', self.work)
        there = f"""[ -z "$GIT_OBJECT_DIRECTORY" ] && : > '{self.own()}/index.lock' || rmdir '{self.root}/once'"""
        said = self.keep(self.told(), code=1, env=self.fake('*"update-index --add"*', there))
        self.assertIn('or its lock cannot be made: File exists', said)

    def test_r8_no_command_to_save_while_something_is_half_done(self):
        self.save(cwd=self.work)
        self.write('a.txt', 'theirs\n')
        self.save()
        self.write('a.txt', 'mine\n', self.work)
        self.save(cwd=self.work)
        self.git('merge', '-q', 'main', cwd=self.work, ok=False)
        said = self.changes('total', '--diff')
        self.assertIn('Before it can be saved: a merge is half done in ', said)
        self.assertNotIn('--save=', said)

    def test_r8_another_that_commits_the_same_files_is_no_save(self):
        """What is prepared, in a third version, stays."""
        self.write('a.txt', 'third\n', self.work)
        self.git('add', 'a.txt', cwd=self.work)
        self.write('a.txt', 'mine\n', self.work)
        same = f'[ -z "$GIT_OBJECT_DIRECTORY" ] && {self.quiet(chr(34) + "$real" + chr(34) + " add a.txt &&")} || rmdir "{self.root}/once"'
        said = self.keep(self.told(), code=3, env=self.fake('*"update-index --add"*', same))
        self.assertIn('its last commit is another now, so nothing was saved', said)
        self.assertEqual(self.last(), 'theirs')
        self.assertEqual(self.git('show', ':a.txt', cwd=self.work), 'third\n')

    def test_r10_no_commit_says_that_another_branch_is_the_main_line(self):
        """Asked from its folder, the real one would be a change as any other."""
        self.write('.agents/agentic.json', json.dumps({'proofs': {'main_line': 'feat/total'}}), self.work)
        self.save(cwd=self.work)
        self.write('a.txt', 'mine\n')
        said = self.changes('main', '--diff', root=self.work)
        said = self.keep(re.search('--save=([0-9a-f]+)', said)[1], name='main', root=self.work, code=1)
        self.assertIn(f'its last commit says that it is the main line, and here it is feat/total. Ask from {self.shop}', said)
        self.assertEqual(self.commit(), self.first)

    def test_r8_git_ends_badly_after_the_commit(self):
        self.write('a.txt', 'mine\n', self.work)
        said = self.keep(self.told(), code=3, env=self.fake('*" commit -q "*', '"$real" "$@"; echo "a late error" >&2; exit 1'))
        self.assertIn('it was made, and Git did not end well', said)
        self.assertIn('a late error', said)
        self.assertEqual((self.files(), self.status()), (['a.txt'], []))

    def test_r9_two_that_save_at_once(self):
        """The other one makes its index after this one looked for it."""
        self.write('a.txt', 'mine\n', self.work)
        tree, index = self.told(), self.own() / 'smff-index'
        said = self.keep(tree, code=1, env=self.fake('*"ls-files --others --exclude-standard"*', f"printf 'of the other' >'{index}'"))
        self.assertIn('another save works in', said)
        self.assertEqual(index.read_text(), 'of the other')

    def test_r9_after_a_cut_only_the_lock_of_ours_goes(self):
        """That of another Git can be of one that still works."""
        self.write('a.txt', 'mine\n', self.work)
        tree, lock = self.told(), self.own() / 'index.lock'
        for text, ours in (('smff', True), ('DIRC', False)):
            with self.subTest(text):
                self.own().joinpath('smff-index').write_text('')
                lock.write_text(text)
                [command] = re.findall(r'It made no commit, and no file changed. To go on:\n  (rm -f .*)', self.changes('total'))
                self.command('sh', '-c', command, cwd=self.root)
                self.assertEqual(lock.exists(), not ours)
        self.assertIn('another Git works in', self.keep(tree, code=1))
        lock.unlink()
        self.keep(tree)

    def test_r9_after_a_cut_the_last_commit_is_of_another(self):
        self.cut('pre-commit')
        self.command('sh', '-c', 'real=git\n' + self.theirs(), env=dict(self.env, GIT_AUTHOR_NAME='T'))
        said = self.changes()
        self.assertIn('It is not saved in the last commit here, and no file changed. To go on:\n  rm -f ', said)
        self.assertNotIn('git --literal-pathspecs', said)

    def test_r9_the_command_after_a_cut_takes_each_name_as_it_is(self):
        self.write('[ab].txt', 'odd\n', self.work)
        self.write('b.txt', 'half\n', self.work)
        self.git('add', 'b.txt', cwd=self.work)
        self.write('b.txt', 'other\n', self.work)  # as in the last commit
        self.cut('post-commit')
        self.assertEqual(self.files(), ['[ab].txt', 'a.txt'])
        self.recover(['A  .env', 'MM b.txt'])

    def test_r8_what_git_is_told_by_who_asks(self):
        """A Git in whose hook this is called has its own index and folder. Only the author and the committer count."""
        self.write('a.txt', 'mine\n', self.work)
        self.keep(self.told(), env={'GIT_DIR': '/nowhere', 'GIT_INDEX_FILE': str(self.root / 'none'), 'GIT_AUTHOR_NAME': 'Ana'})
        self.assertEqual(self.files(), ['a.txt'])
        self.assertEqual(self.git('log', '-1', '--format=%an, %cn', cwd=self.work).strip(), 'Ana, Eva')
        self.assertFalse((self.root / 'none').exists())

    def test_r8_one_file_is_not_all_that_is_saved(self):
        self.write('a.txt', 'mine\n', self.work)
        self.write('b.txt', 'mine\n', self.work)
        self.assertNotIn('--save', self.changes('total', '--diff', '--file=a.txt'))
        self.assertIn('Usage', self.changes('total', '--save=' + self.told(), '--file=a.txt', text='x', code=1))

    def test_r8_what_the_commit_runs_is_said_before(self):
        """Also when the change itself writes it, in a folder that only the settings of the project name."""
        self.write('a.txt', 'mine\n', self.work)
        runs = 'It runs the hooks{}, the signature and the filters that this project has now, as any commit.'
        said = self.changes('total', '--diff')
        self.assertIn(runs.format(''), said)
        self.assertLess(said.index('It runs the hooks'), said.index('--save='))
        self.write('tools/git/pre-commit', '#!/bin/sh\n', self.work)
        self.write('tools/gitk', 'x\n', self.work)
        for place in ('tools/git', './tools/git/', str(self.work / 'tools/git')):
            with self.subTest(place):
                self.git('config', 'core.hooksPath', place)
                said = self.changes('total', '--diff')
                self.assertIn(runs.format(' of ' + place), said)
                self.assertIn('THIS CHANGE WRITES THOSE HOOKS, and to save it runs them: tools/git/pre-commit.\n', said)
        # Also one that a commit of before has, or whose folder is written with other capitals.
        self.save(cwd=self.work)
        self.write('a.txt', 'more\n', self.work)
        names = ['tools/git'] + (['Tools/GIT'] if (self.shop / 'A.TXT').exists() else [])
        for place in names:
            with self.subTest(place):
                self.git('config', 'core.hooksPath', place)
                self.assertIn('runs them: tools/git/pre-commit.\n', self.changes('total', '--diff'))
        self.git('config', 'core.hooksPath', 'tools/other')
        self.assertNotIn('THIS CHANGE WRITES', self.changes('total', '--diff'))

    def test_r10_the_main_line_with_other_capitals(self):
        """Where the disk takes `Main` as `main`, it is the same branch."""
        if not (self.shop / 'A.TXT').exists():
            self.skipTest('here Main is another branch')
        self.git('switch', '-q', 'Main')
        self.write('a.txt', 'mine\n')
        self.write('progress/proofs/total.json', '{}\n')
        self.assertEqual([name for name in self.listed() if name.lower() == 'main'], ['main'])
        self.assertIn('there is no change Main', self.changes('Main', '--diff', code=1))
        self.assertIn('The rest goes in a branch, where it can be looked at and saved: a.txt', self.changes('main', '--diff'))
        self.keep(self.told(name='main'), name='main')
        self.assertEqual(self.files(folder=self.shop), ['progress/proofs/total.json'])

    def test_r10_a_branch_that_is_another_with_other_capitals(self):
        if (self.shop / 'A.TXT').exists():
            self.skipTest('here Main is the same branch')
        self.git('switch', '-q', '-c', 'Main')
        self.write('a.txt', 'mine\n')
        self.keep(self.told(name='Main'), name='Main')
        self.assertEqual(self.files(folder=self.shop), ['a.txt'])

    def test_r10_the_command_for_the_lists_after_git_rm(self):
        self.write('specs/x.md', 'x\n')
        self.write('specs/y.md', 'y\n')
        self.save()
        for more, names in (({'feature_list.json': '{}\n'}, ['feature_list.json', 'specs/x.md']), ({}, ['specs/y.md'])):
            self.git('rm', '-q', names[-1])
            for name, text in more.items():
                self.write(name, text)
            [command] = re.findall(r'  (git --literal.*)', self.changes('main', '--diff'))
            self.command('sh', '-c', command.replace("'<what>'", 'specs'))
            self.assertEqual((self.files(folder=self.shop), self.status(self.shop)), (names, []))

    def test_r10_a_folder_in_the_place_of_a_file_of_the_specs(self):
        """Its name in a command would take what was left out."""
        self.write('specs/x', 'x\n')
        self.write('specs/y.md', 'y\n')
        self.save()
        (self.shop / 'specs/x').unlink()
        self.write('specs/x/hidden.key', 'KEY\n')
        self.write('specs/y.md', 'more\n')
        said = self.changes('main', '--diff')
        self.assertIn('A folder is in the place of specs/x: that is saved by hand.', said)
        [command] = re.findall(r'  (git --literal.*)', said)
        self.command('sh', '-c', command.replace("'<what>'", 'specs'))
        self.assertEqual(self.files(folder=self.shop), ['specs/y.md'])
        self.assertEqual(self.status(self.shop), [' D specs/x', '?? specs/x/hidden.key'])

    def test_r10_only_a_setting_that_is_saved_says_which_is_the_main_line(self):
        place = '.agents/agentic.json'
        self.write(place, '{}\n')
        self.save()
        self.git('branch', 'develop')
        self.git('branch', '-q', '-m', 'develop', 'feat/later')
        self.write(place, json.dumps({'proofs': {'main_line': 'feat/later'}}))
        said = self.changes('main', '--diff')
        self.assertIn('The rest goes in a branch', said)
        self.assertNotIn('--save=', said)
        self.assertIn('of the folder is not that of its last commit, and only that one says here which is the main line', self.changes())
        self.save()
        said = self.changes()
        self.assertIn('1 change waits to enter feat/later', said)
        self.assertNotIn('is not that of its last commit', said)
        # A project can keep the file out of Git.
        self.git('rm', '-q', '--cached', place)
        self.git('commit', '-q', '-m', 'out')
        self.write('.git/info/exclude', '/.agents/\n')
        self.write(place, json.dumps({'proofs': {'main_line': 'feat/later'}}))
        self.assertIn('says it, in no commit: the main line is feat/later', self.changes())


if __name__ == '__main__':
    main()
