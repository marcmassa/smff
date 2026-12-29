"""The commit of what was shown, and only of that: `changes --save` (R8, R9, R10)."""
import os
import re
from unittest import main

from test_changes_support import SavingTest

PLACE = 'progress/changes'


class SaveTest(SavingTest):
    def test_r8_the_files_that_were_shown_are_the_commit(self):
        """Modes, links, renames, names with accents, a file that is not text and one that is gone."""
        start = self.commit(cwd=self.work)
        self.write('a.txt', 'one\nTWO\n', self.work)
        self.write('ñandú é.txt', 'accents\n', self.work)
        self.write('$(x) *.txt', 'odd\n', self.work)
        self.write('run.sh', 'true\n', self.work).chmod(0o755)
        self.write('picture.bin', b'\0\1\2', self.work)
        (self.work / 'link').symlink_to('a.txt')
        (self.work / 'b.txt').rename(self.work / 'c.txt')
        said = self.changes('total', '--diff')
        self.assertIn('NOT TEXT, and saved with the others: picture.bin (3 bytes).', said)
        self.assertIn('To save it as it was shown, 8 files:', said)
        tree = self.told()
        said = self.keep(tree, text='Sums\n\n# not a comment\nñ\n')
        made = self.commit(cwd=self.work)
        self.assertIn(f'Saved: 8 files, in the commit {made} of feat/total.', said)
        self.assertEqual(self.commit('HEAD^{tree}', cwd=self.work), tree)
        self.assertEqual(self.commit('HEAD^', cwd=self.work), start)
        self.assertEqual(self.status(), [])
        self.assertEqual(self.commit('feat/total'), made)
        self.assertEqual(self.git('log', '-1', '--format=%an %B', cwd=self.work).strip(), 'Eva Sums\n\n# not a comment\nñ')
        self.assertFalse(self.own().joinpath('smff-index').exists())
        self.git('fsck', '--strict')
        self.assertIn('there is nothing to save', self.refuse(tree=tree))

    def test_r8_what_changed_after_it_was_shown_is_not_saved(self):
        self.write('a.txt', 'mine\n', self.work)
        tree = self.told()
        self.write('a.txt', 'other\n', self.work)
        self.assertIn('it is not what was shown, so nothing was saved. Look at it again', self.refuse(tree=tree, code=3))
        self.write('a.txt', 'mine\n', self.work)
        self.write('new.txt', 'new\n', self.work)
        self.refuse(tree=tree, code=3)
        (self.work / 'new.txt').unlink()
        (self.work / 'a.txt').chmod(0o755)
        self.refuse(tree=tree, code=3)
        (self.work / 'a.txt').chmod(0o644)
        self.keep(tree)

    def test_r8_a_file_that_changes_while_it_is_saved(self):
        """After it was compared: the Git of the test writes the file when the index of the commit is made."""
        self.write('a.txt', 'mine\n', self.work)
        tree, was = self.told(), self.commit(cwd=self.work)
        real = self.command('/usr/bin/which', 'git').stdout.strip()
        fake = self.write('bin/git', f'''#!/bin/sh
case "$*" in *"update-index --add"*) [ -z "$GIT_OBJECT_DIRECTORY" ] && echo late >'{self.work}/a.txt' ;; esac
exec '{real}' "$@"
''', self.root)
        fake.chmod(0o755)
        self.assertIn('a file changed while it was saved', self.keep(tree, code=3, env={'PATH': f'{fake.parent}:{self.env["PATH"]}'}))
        self.assertEqual(self.commit(cwd=self.work), was)
        self.assertFalse(self.own().joinpath('smff-index').exists())
        self.assertEqual(self.status(), [' M a.txt'])

    def test_r8_a_hook_that_fails_leaves_all_as_it_was(self):
        self.write('a.txt', 'mine\n', self.work)
        self.write('b.txt', 'prepared\n', self.work)
        self.git('add', 'b.txt', cwd=self.work)
        self.write('b.txt', 'later\n', self.work)
        for hook in ('pre-commit', 'commit-msg'):
            self.hook(hook, 'echo "a line is too long" >&2; printf "\\033[31mred\\n" >&2; git add -A; exit 1\n')
            said = self.refuse()
            self.assertIn('nothing was saved, and what was prepared is as it was', said)
            self.assertIn('    > a line is too long\n', said)
            self.assertNotIn('\033', said)
            (self.shop / '.git/hooks' / hook).unlink()

    def test_r8_a_hook_that_changes_what_is_saved_is_said(self):
        self.write('a.txt', 'mine\n', self.work)
        self.hook('pre-commit', 'echo made >made.txt; echo more >>a.txt; git add made.txt a.txt\n')
        said = self.keep(self.told(), code=3)
        self.assertIn('is not only what was shown: a hook of the project changed a.txt, made.txt.', said)
        self.assertEqual(self.files(), ['a.txt', 'made.txt'])
        self.assertEqual(self.status(), [], 'what is prepared has them too')

    def test_r8_a_hook_that_fails_after_the_commit(self):
        """And one that makes another commit."""
        self.write('a.txt', 'mine\n', self.work)
        self.hook('post-commit', 'exit 1\n')
        self.keep(self.told())
        self.assertEqual(self.status(), [])
        self.write('a.txt', 'more\n', self.work)
        self.hook('post-commit', 'rm "$0"; git update-ref HEAD "$(git commit-tree "HEAD^{tree}" -p HEAD -m second)"\n')
        self.git('config', 'core.hooksPath', str(self.shop / '.git/hooks'))
        self.assertIn('it does not come right after the commit that was shown', self.keep(self.told(), code=3))

    def test_r9_what_is_not_in_it_stays_prepared(self):
        self.write('.env', 'KEY=1\n', self.work)
        self.write('a.txt', 'mine\n', self.work)
        self.git('add', '.env', cwd=self.work)
        self.write('.env', 'KEY=2\n', self.work)
        self.write('b.txt', 'half\n', self.work)
        self.git('add', 'b.txt', cwd=self.work)
        self.write('b.txt', 'other\n', self.work)  # as in the last commit
        self.git('update-index', '--assume-unchanged', 'b.txt', cwd=self.work)
        said = self.changes('total', '--diff')
        self.assertIn('b.txt: what is prepared is neither what the last commit has nor what the folder has', said)
        said = self.keep(self.told())
        self.assertIn('.env: it has the name of a secret', said)
        self.assertIn('b.txt: what is prepared', said)
        self.assertEqual(self.files(), ['a.txt'])
        self.assertEqual(self.git('show', ':.env', cwd=self.work), 'KEY=1\n')
        self.assertEqual((self.work / '.env').read_text(), 'KEY=2\n')
        self.assertEqual(self.status(), ['AM .env', 'M  b.txt'])

    def test_r9_a_secret_is_saved_only_when_it_is_named(self):
        self.write('.env', 'KEY=1\n', self.work)
        self.assertNotIn('--save', self.changes('total', '--diff'))
        said = self.changes('total', '--diff', '--with=.env')
        self.assertIn('+KEY=1', said)
        self.assertIn('--with=.env --save=', said)
        self.assertIn('.env', self.changes('total', '--with=.env'))
        tree = self.told('--with=.env')
        self.refuse(tree=tree, code=3)
        self.write('.env', 'KEY=2\n', self.work)
        self.refuse('--with=.env', tree=tree, code=3)
        self.write('.env', 'KEY=1\n', self.work)
        self.keep(tree, '--with=.env')
        self.assertEqual(self.files(), ['.env'])
        self.assertIn('no.txt is no file that changed', self.changes('total', '--with=no.txt', code=1))
        self.changes('--with=.env', code=1)
        self.changes('total', '--ask', '--with=.env', code=1)

    def test_r9_what_was_not_looked_at_is_left_out(self):
        self.write('.gitattributes', '*.big filter=big\n')
        self.save()
        self.git('merge', '-q', '--ff-only', 'main', cwd=self.work)
        self.git('config', 'filter.big.clean', 'cat')
        self.write('one.big', 'x\n', self.work)
        self.git('init', '-q', str(self.work / 'inside'))
        self.write('inside/x.txt', 'x\n', self.work)
        self.write('a.txt', 'mine\n', self.work)
        said = self.keep(self.told())
        self.assertIn('Saved: 1 file,', said)
        self.assertIn('one.big: the filter big', said)
        self.assertIn('inside: it is another repository', said)
        self.assertEqual(self.files(), ['a.txt'])
        self.assertEqual((self.work / 'one.big').read_text(), 'x\n')

    def test_r9_what_is_half_done_is_not_saved(self):
        self.write('a.txt', 'of main\n')
        other = self.save()
        self.write('a.txt', 'mine\n', self.work)
        self.save(cwd=self.work)
        for what, args in {'a merge': ['merge'], 'a cherry-pick': ['cherry-pick'], 'a rebase': ['rebase'], 'a revert': ['revert', '--no-commit']}.items():
            self.git(*args, other if what != 'a revert' else 'HEAD', cwd=self.work, ok=False)
            self.write('new.txt', what, self.work)
            self.assertIn(what + ' is half done', self.refuse(tree='0' * 40, name=str(self.work) if what == 'a rebase' else 'total'))
            self.git(args[0], '--abort', cwd=self.work)
            (self.work / 'new.txt').unlink(missing_ok=True)
        self.git('bisect', 'start', cwd=self.work)
        self.assertIn('a bisect is half done', self.refuse(tree='0' * 40))
        self.git('bisect', 'reset', cwd=self.work)
        self.write('a.txt', 'kept\n', self.work)
        self.git('stash', cwd=self.work)
        self.write('a.txt', 'later\n', self.work)
        self.save(cwd=self.work)
        self.git('stash', 'pop', cwd=self.work, ok=False)
        self.assertIn('there is a conflict in a.txt', self.refuse(tree='0' * 40))

    def test_r9_without_a_branch_or_a_folder(self):
        self.git('switch', '-q', '--detach', cwd=self.work)
        self.write('a.txt', 'mine\n', self.work)
        self.assertIn('switch -c feat/<name>', self.changes(str(self.work), '--diff'))
        self.assertIn('it has no branch', self.refuse(tree='0' * 40, name=str(self.work)))
        self.branch('feat/away', {'x.txt': 'x\n'})
        self.assertIn('no folder has feat/away now', self.keep('0' * 40, name='away', code=1))

    def test_r9_the_lock_of_git(self):
        self.write('a.txt', 'mine\n', self.work)
        tree = self.told()
        self.own().joinpath('index.lock').touch()
        self.assertIn('index.lock', self.refuse(tree=tree))
        self.own().joinpath('index.lock').unlink()
        # Taken in the middle: the commit is made, and the next one says what to do.
        self.write('b.txt', 'half\n', self.work)
        self.git('add', 'b.txt', cwd=self.work)
        self.write('b.txt', 'whole\n', self.work)
        self.write('.env', 'KEY=1\n', self.work)
        self.git('add', '.env', cwd=self.work)
        settles = f"""[ -z "$GIT_OBJECT_DIRECTORY" ] && touch '{self.own()}/index.lock' || rmdir '{self.root}/once'"""
        said = self.keep(self.told(), code=1, env=self.fake('*"update-index -z --index-info"*', settles))
        self.assertIn('index.lock', said)
        self.own().joinpath('index.lock').unlink()
        self.recover(['A  .env'])

    def test_r9_killed_before_the_commit(self):
        was = self.commit(cwd=self.work)
        self.cut('pre-commit')
        self.assertEqual(self.commit(cwd=self.work), was)
        said = self.changes()
        [command] = re.findall(r'To go on:\n  (rm -f .*)', said, re.M)
        self.assertIn('It is not saved in the last commit here, and no file changed', said)
        self.command('sh', '-c', command, cwd=self.root)
        self.assertEqual(self.status(), ['A  .env', ' M a.txt'])
        self.keep(self.told())
        self.assertEqual(self.status(), ['A  .env'])

    def test_r9_killed_after_the_commit(self):
        self.cut('post-commit')
        self.assertEqual(self.files(), ['a.txt'])
        self.recover(['A  .env'])

    def test_r9_cut_before_its_index_is_whole(self):
        self.write('a.txt', 'mine\n', self.work)
        self.own().joinpath('smff-index').touch()
        self.assertIn('It made no commit, and no file changed', self.changes())
        self.assertIn('It made no commit', self.refuse(tree='0' * 40))
        self.own().joinpath('smff-index').unlink()
        self.own().joinpath('smff-index.lock').touch()
        self.assertIn('It made no commit', self.changes('total'))

    def test_r9_a_signature_without_a_terminal(self):
        self.write('a.txt', 'mine\n', self.work)
        program = self.write('sign', '#!/bin/sh\n( : </dev/tty ) 2>/dev/null && exit 0\necho no terminal >&2; exit 2\n', self.root)
        program.chmod(0o755)
        self.git('config', 'gpg.program', str(program))
        self.git('config', 'commit.gpgSign', 'true')
        self.assertIn('no terminal', self.refuse())

    def test_r9_an_order(self):
        """One that works there, one that left something, one of the folder around, and what an order itself asks."""
        import order_record
        self.write('a.txt', 'mine\n', self.work)
        tree = self.told()
        self.assertIn('inside an order', self.refuse(tree=tree, env={'SMFF_ORDER': 'o-1'}))
        orders = order_record.place(self.shop / '.git', make=True)
        turn = order_record.lock(orders, self.work, 'o-0000000000001-abcdef', 'write', [])
        self.assertIn('o-0000000000001-abcdef works in', self.refuse(tree=tree))
        self.assertIn('order --stop=', self.refuse(tree=tree))
        order_record.free(turn)
        os.close(turn)
        # While it saves, none begins.
        self.hook('pre-commit', f"touch '{self.root}/waiting'; while [ -e '{self.root}/waiting' ]; do sleep 0.05; done\n")
        message = self.write('message', 'Sums\n', self.root)
        with message.open() as text:
            child = self.begin('total', '--save=' + tree, stdin=text)
            self.assertTrue(self.until((self.root / 'waiting').exists))
            with self.assertRaisesRegex(ValueError, 'an order already runs in .*: save'):
                order_record.lock(orders, self.work, 'o-2', 'write', [])
            (self.root / 'waiting').unlink()
            self.assertEqual(child.wait(timeout=20), 0)
        os.close(order_record.lock(orders, self.work, 'o-2', 'write', []))
        inner = self.shop / 'inner'
        self.git('worktree', 'add', '-q', '-b', 'feat/inner', str(inner), 'main')
        self.write('a.txt', 'mine\n', inner)
        tree = self.told(name='inner')
        turn = order_record.lock(orders, self.shop, 'o-3', 'write', [])
        self.addCleanup(os.close, turn)
        self.assertIn('o-3 works in', self.refuse(tree=tree, name='inner', folder=inner))

    def test_r10_in_the_main_line_only_the_records(self):
        self.write('specs/F-1/design.md', 'design\n')
        self.write('feature_list.json', '{}\n')
        self.write('progress/proofs/total.json', '{}\n')
        self.write('a.txt', 'mine\n')
        self.write('.env', 'KEY=1\n')
        self.git('add', '.env', 'a.txt')
        self.changes('total', '--say', '--by=Eva', text='why?')
        self.assertIn('--diff of the main line says how', self.changes('main'))
        said = self.changes('main', '--diff')
        self.assertIn('+{"id": ', said)
        self.assertIn('To save it as it was shown, 3 files:', said)
        self.assertIn(f'git --literal-pathspecs -C {self.shop} add -- feature_list.json specs/F-1/design.md && ', said)
        self.assertRegex(said, r'The rest goes in a branch, .*: a.txt\n  git -C .* switch -c feat/<name>')
        self.keep(self.told(name='main'), name='main')
        names = self.files(folder=self.shop)
        self.assertEqual(names, [f'{PLACE}/.gitattributes', f'{PLACE}/{names[1].rpartition("/")[2]}', 'progress/proofs/total.json'])
        [command] = re.findall(r"  (git --literal.*)", said)
        self.command('sh', '-c', command.replace("'<what>'", 'specs'))
        self.assertEqual(self.files(folder=self.shop), ['feature_list.json', 'specs/F-1/design.md'])
        self.assertEqual(self.status(self.shop), ['A  .env', 'M  a.txt'])
        self.assertNotIn('--save', self.changes('main', '--diff'))

    def test_r10_the_remarks_that_were_shown(self):
        self.changes('total', '--say', '--by=Eva', text='why?')
        said = self.changes('main', '--diff')
        self.assertIn('"text": "why?"', said)
        tree = self.told(name='main')
        self.changes('total', '--say', '--by=Eva', text='another')
        self.refuse(tree=tree, name='main', code=3, folder=self.shop)

    def test_r8_no_message_no_commit(self):
        self.write('a.txt', 'mine\n', self.work)
        tree = self.told()
        self.assertIn('the message of a commit is a text', self.refuse(tree=tree, text=' \n'))
        self.assertIn('Usage', self.refuse('--file=a.txt', tree=tree))


if __name__ == '__main__':
    main()
