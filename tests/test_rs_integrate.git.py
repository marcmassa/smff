"""R2/R3/R4. Git settings and obstructions before the first check."""
import os
import unittest

from factory_support import commit, head, results
from test_rs_integrate import PY, Repo, setUpModule
from twins.seed import put


class Git(Repo):
    def test_r3_merge_driver_identity_environment_hooks(self):
        put(self.root / '.gitattributes', b'one merge=combine\n')
        commit(self.world, '.gitattributes')
        tip = self.topic('topic', ('one', 'side\n'))
        put(self.root / 'one', b'main\n')
        self.head = commit(self.world, 'one')
        hook = b'#!/bin/sh\necho "$PWD $*" >>"$HOME/merged"\n'
        put(self.root / '.git/hooks/post-merge', hook, True)
        args = dict(GIT_AUTHOR_NAME='the author', GIT_COMMITTER_NAME='the committer', GIT_CONFIG_COUNT='1',
                    GIT_CONFIG_KEY_0='merge.combine.driver', GIT_CONFIG_VALUE_0='cat %B >>%A',
                    GIT_INDEX_FILE='/not/the/index', GIT_DIR='/not/the/repo', GIT_WORK_TREE='/wrong')
        self.call('topic', **args)
        self.merged(tip)
        self.assertEqual(self.git('show', '-s', '--format=%an %cn'), 'the author the committer')
        self.assertEqual((self.root / 'one').read_text(), 'main\nside\n')
        self.assertEqual((self.world / 'home/merged').read_text().splitlines(), [f'{self.tree} 0', f'{self.root} 0'])

    def test_r2_r3_hooks_refuse(self):
        self.topic()
        for hook in ('pre-merge-commit', 'commit-msg'):
            with self.subTest(hook=hook):
                file = self.root / '.git/hooks' / hook
                put(file, b'#!/bin/sh\necho "$PWD" >"$HOME/refused"\nexit 1\n', True)
                self.assertIn('does not merge cleanly', self.call('topic', code=1))
                self.assertEqual((self.world / 'home/refused').read_text().strip(), str(self.tree))
                self.assertEqual(head(self.world), self.head)
                self.assertEqual(results(self.world), {})
                file.unlink()
        self.call('topic')

    def test_r3_r4_detached(self):
        self.topic()
        self.git('branch', 'kept')
        put(self.root / '.git/hooks/post-checkout', b'#!/bin/sh\ngit symbolic-ref HEAD refs/heads/kept\n', True)
        self.assertIn('no longer detached at the tip', self.call('topic', code=2))
        self.assertEqual(head(self.world, 'kept'), self.head)
        self.assertEqual(results(self.world), {})

    def test_r3_r4_tip(self):
        self.topic()
        put(self.root / '.git/hooks/post-checkout', b'#!/bin/sh\ngit update-ref HEAD HEAD^\n', True)
        self.assertIn('no longer detached at the tip', self.call('topic', code=2))
        self.assertEqual(head(self.world), self.head)
        self.assertEqual(results(self.world), {})

    def test_r3_r4_parents(self):
        self.topic()
        put(self.root / '.git/hooks/post-merge', b"""#!/bin/sh
if test "$PWD" != "$HOME/../project" && ! git symbolic-ref -q HEAD; then
    extra=$(git commit-tree -m extra HEAD^{tree})
    git update-ref HEAD "$(git commit-tree -m extra -p HEAD^ -p HEAD^2 -p "$extra" HEAD^{tree})"
fi
""", True)
        self.assertIn('requested two parents', self.call('topic', code=2))
        self.assertEqual(head(self.world), self.head)
        self.assertEqual(results(self.world), {})

    def test_r3_merged_attributes(self):
        tip = self.topic('topic', ('.gitattributes', 'a.txt filter=up\n'))
        self.git('config', 'filter.up.smudge', 'tr a-z A-Z')
        self.git('config', 'filter.up.clean', 'tr A-Z a-z')
        self.call('topic')
        self.assertEqual((self.tree / 'a.txt').read_bytes(), b'A\n')
        self.assertIn('A\n', self.log())
        self.merged(tip)

    def test_r3_signing(self):
        self.topic()
        self.git('config', 'commit.gpgSign', 'true')
        self.git('config', 'gpg.program', 'false')
        self.assertIn('does not merge cleanly', self.call('topic', code=1))
        self.assertEqual(head(self.world), self.head)
        self.assertEqual(results(self.world), {})

    def test_r2_conflict(self):
        self.topic('topic', ('a.txt', 'other'))
        put(self.root / 'a.txt', b'local')
        old = commit(self.world, 'a.txt')
        self.assertIn('rebase it on main', self.call('topic', code=1))
        self.assertEqual(head(self.world), old)
        self.assertEqual(self.git('-C', str(self.tree), 'status', '--porcelain'), '')
        self.assertEqual(results(self.world), {})

    def test_r3_ref_transaction_refuses(self):
        self.topic()
        put(self.root / '.git/hooks/reference-transaction',
            b'#!/bin/sh\nif [ "$1" = prepared ] && grep -q " refs/heads/main$"; then exit 1; fi\n', True)
        said = self.call('topic', code=2)
        for part in ('could not fast-forward', 'git status', 'git diff --cached', 'git restore', 'Save your changes'):
            self.assertIn(part, said)
        self.assertEqual(head(self.world), self.head)
        self.assertEqual((self.root / 'topic').read_bytes(), b'theirs')
        self.assertEqual(self.git('show', ':topic'), 'theirs')
        self.assertEqual(self.events()[-1]['result'], 'refused')

    def test_r2_r3_linked_checkout(self):
        tip = self.topic()
        other = self.world / 'other'
        self.git('worktree', 'add', '-q', '--detach', str(other))
        out = self.call('--root', str(other), 'topic')
        self.assertIn('fast-forwarded in ' + str(self.root), out)
        self.merged(tip)

    def test_r4_r7_linked_submodule_main(self):
        # The primary checkout has a .git file pointing into its superproject.
        self.topic()
        self.git('-C', '..', 'init', '-q', '--template=', '-b', 'outer')
        put(self.world / '.gitmodules', b'[submodule "project"]\npath = project\nurl = ./child\n')
        self.git('-C', '..', 'add', '.gitmodules', 'project')
        self.git('-C', '..', 'submodule', 'absorbgitdirs', 'project')
        other = self.world / 'other'
        self.git('worktree', 'add', '-q', '--detach', str(other))
        out = self.call('--root', str(other), 'topic', code=2)
        self.assertIn('worktree', out)
        self.assertEqual(head(self.world), self.head)
        self.assertEqual(results(self.world), {})

    def test_r4_wrong_case(self):
        other = self.root.with_name('ProJect')
        self.topic()
        self.call('--root', str(other), 'topic', code=2)
        self.assertEqual(head(self.world), self.head)


class Obstructions(Repo):
    def blocked(self, name):
        out = self.call('topic', code=1)
        self.assertIn('nothing was checked', out)
        self.assertIn(name, out)
        self.assertEqual(head(self.world), self.head)
        self.assertEqual(results(self.world), {})
        self.assertFalse((self.world / 'verify/logs').exists())

    def test_r2_r3_staged_tracked_hidden(self):
        self.topic('topic', ('a.txt', 'theirs'))
        put(self.root / 'a.txt', b'mine')
        for flag in ('', '--assume-unchanged', '--skip-worktree'):
            if flag:
                self.git('update-index', flag, 'a.txt')
            self.blocked('a.txt')
            self.assertEqual((self.root / 'a.txt').read_bytes(), b'mine')
            if flag:
                self.git('update-index', flag.replace('--', '--no-'), 'a.txt')
        self.git('add', 'a.txt')
        self.blocked('a.txt')
        self.assertEqual(self.git('show', ':a.txt'), 'mine')

    def test_r2_r3_untracked_ignored_sparse(self):
        self.topic()
        put(self.root / 'topic', b'mine')
        for sparse in (False, True):
            if sparse:
                self.git('sparse-checkout', 'set', '--no-cone', '/*', '!/missing/')
            for ignore in (b'', b'topic\n'):
                put(self.root / '.git/info/exclude', ignore)
                self.blocked('topic')
                self.assertEqual((self.root / 'topic').read_bytes(), b'mine')
        (self.root / 'topic').unlink()
        self.call('topic')
        self.assertEqual((self.root / 'topic').read_bytes(), b'theirs')

    def test_r3_other_case(self):
        self.topic()
        put(self.root / 'ToPiC', b'mine')
        if not (self.root / 'topic').exists():
            self.skipTest('the volume distinguishes case')
        put(self.root / '.git/info/exclude', b'ToPiC\n')
        self.blocked('topic')
        self.assertEqual((self.root / 'ToPiC').read_bytes(), b'mine')

    def test_r2_r3_parent_and_child(self):
        self.topic('topic', ('d/x', 'one'), ('z', 'two'))
        put(self.root / 'd', b'mine')
        put(self.root / 'z/ignored', b'mine')
        put(self.root / '.git/info/exclude', b'z/\n')
        self.blocked('d, z/ignored')
        self.git('add', 'd')
        self.blocked('d, z/ignored')
        self.assertEqual((self.root / 'z/ignored').read_bytes(), b'mine')

    def test_r2_unrelated_and_identical(self):
        self.topic('topic', ('a.txt', 'new'), ('same', 'same'), ('one', 'one'))
        put(self.root / 'same', b'same')
        self.git('add', 'same')
        put(self.root / 'other', b'mine')
        put(self.root / 'unrelated', b'mine')
        (self.root / 'one').unlink()
        os.utime(self.root / 'a.txt', (1, 1))
        self.call('topic')
        for name in ('other', 'unrelated'):
            self.assertEqual((self.root / name).read_bytes(), b'mine')
        self.assertEqual((self.root / 'one').read_bytes(), b'one')
        self.assertEqual((self.root / 'a.txt').read_bytes(), b'new')

    def test_r4_new_obstruction_during_check(self):
        self.topic(check=b'#!/bin/sh\necho mine > "$HOME/../project/topic"\n')
        said = self.call('topic', code=2)
        self.assertIn('could not fast-forward', said)
        self.assertIn('topic', said)
        self.assertNotIn('Files of the merge', said)
        self.assertEqual((self.root / 'topic').read_text(), 'mine\n')
        self.assertEqual(head(self.world), self.head)

    def test_r4_r7_checkout_during_check(self):
        self.topic(check=b'#!/bin/sh\ngit -C "$HOME/../project" switch -q main\n')
        self.git('switch', '-q', '--detach')
        self.assertIn('checkout of main changed', self.call('topic', code=2))
        self.assertEqual(self.git('symbolic-ref', 'HEAD'), 'refs/heads/main')
        self.assertEqual(head(self.world), self.head)
        self.assertFalse((self.root / 'topic').exists())


class Child(Repo):
    kind = 'dirty-submodule'

    def test_r3_r4_receiving_submodule(self):
        self.git('submodule', 'absorbgitdirs', 'child')
        old = head(self.world, 'main:child')
        self.git('-C', 'child', 'commit', '-qam', 'next')
        new = self.git('-C', 'child', 'rev-parse', 'HEAD')
        self.git('switch', '-qc', 'topic')
        # Enable recursion only after the verification tree is ready.
        put(self.root / 'check.sh', b'''#!/bin/sh
git config submodule.recurse true && git config submodule.child.active true
''', True)
        commit(self.world, 'child', 'check.sh')
        self.git('switch', '-q', 'main')
        self.git('-C', 'child', 'switch', '-q', '--detach', old)
        # Some Git versions skip recursion on a fast-forward. Hooks still inherit the setting.
        put(self.root / '.git/hooks/post-merge', b'''#!/bin/sh
git symbolic-ref -q HEAD >/dev/null && git config --bool submodule.recurse >"$HOME/recurse"
''', True)
        self.call('topic')
        self.assertEqual((self.world / 'home/recurse').read_text().strip(), 'false')
        self.assertEqual(self.git('config', 'submodule.recurse'), 'true')
        self.assertEqual(head(self.world, 'main:child'), new)
        self.assertEqual(self.git('-C', 'child', 'rev-parse', 'HEAD'), old)
        self.assertEqual((self.root / 'child/a.txt').read_bytes(), b'leaf\n')

    def test_r3_submodule(self):
        self.git('config', 'submodule.recurse', 'true')
        self.git('config', 'submodule.child.active', 'true')
        self.topic()
        # Both checkouts lack an initialized child. Git cannot reset it recursively.
        for prefix in (PY, None):
            self.assertIn('submodule index', self.call('topic', prefix=prefix, code=2))
            self.assertEqual((self.root / 'child/a.txt').read_bytes(), b'dirty\n')
            self.assertEqual(head(self.world), self.head)
        self.git('config', 'submodule.child.active', 'false')
        self.call('topic')
        self.assertEqual((self.root / 'child/a.txt').read_bytes(), b'dirty\n')
        self.assertEqual(self.git('config', 'submodule.recurse'), 'true')


if __name__ == '__main__':
    unittest.main()
