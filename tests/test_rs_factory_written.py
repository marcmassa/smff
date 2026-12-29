"""FEAT-024 T39. A tree that is there is written as a new one: attributes, filters, flags and sparse checkouts."""
import os
import shutil
import subprocess as sp
import time
import unittest

import factory_support as fs
from factory_support import One, ask, commit
from program_support import script
from twins import observe
from twins.seed import put


class Ways(One):
    """What changes how Git writes a file, and not its bytes in Git."""
    kind = 'moving-main'
    LF, CR = b'a\nb\n', b'a\r\nb\r\n'

    def setUp(self):
        super().setUp()
        put(self.root / 'docs/one.txt', self.LF)
        put(self.root / 'target/old.txt', self.LF)
        put(self.root / 'check.sh', fs.CHECK, True)
        commit(self.world, 'docs', 'target', 'check.sh')
        self.file = self.tree / 'docs/one.txt'
        self.env = {}

    def verify(self, *args, **more):
        return super().verify(*args, **self.env, **more)

    def judged(self, body):
        index = self.root / '.git/worktrees/tree/index'
        if index.exists():  # or Git looks again at what is as new as its index
            os.utime(index, (time.time() + 9,) * 2)
        self.verify()
        self.assertEqual(self.file.read_bytes(), body)
        self.assertNotIn('\n M ', '\n' + self.log())

    def test_r3_each_of_them_and_back(self):
        self.judged(self.LF)
        names = '.gitattributes', 'docs/.gitattributes'
        for name in names:
            put(self.root / name, b'*.txt text eol=crlf\n')
            commit(self.world, name)
            self.judged(self.CR)
            fs.quiet(self.world, 'rm', '-q', '-f', name)
            commit(self.world)
            self.judged(self.LF)
        for file in self.root / '.git/info/attributes', self.world / 'home/.config/git/attributes':
            put(file, b'*.txt text eol=crlf\n')
            self.judged(self.CR)
            file.unlink()
            self.judged(self.LF)
        fs.quiet(self.world, 'config', 'core.autocrlf', 'true')
        self.judged(self.CR)

    def old(self):
        """As a Git before 2.42, which has no name for the files of the attributes."""
        path = observe.environment(self.world)['PATH']
        script(self.world / 'old/git', f'#!/bin/sh\ncase "$*" in "var GIT_ATTR"*) echo "usage: git var" >&2; exit 129 ;; esac\n'
                                       f'exec "{shutil.which("git", path=path)}" "$@"\n')
        self.env = dict(PATH=f'{self.world}/old:{path}')

    def test_r3_an_older_git(self):
        self.old()
        self.test_r3_files_are_not_written_again_for_nothing()
        fs.quiet(self.world, 'rm', '-q', '.gitattributes')
        commit(self.world)
        self.judged(self.LF)
        for file in self.world / 'home/.config/git/attributes', self.world / 'home/more':
            put(file, b'*.txt text eol=crlf\n')
            self.judged(self.CR)
            put(file, b'')
            self.judged(self.LF)
            fs.quiet(self.world, 'config', 'core.attributesFile', '~/more')

    def test_r3_attributes_of_another_tree(self):
        put(self.root / '.gitattributes', b'*.txt text eol=crlf\n')
        two = commit(self.world, '.gitattributes')
        fs.quiet(self.world, 'rm', '-q', '.gitattributes')
        one = commit(self.world)
        fs.quiet(self.world, 'update-ref', 'refs/attributes', one)
        fs.quiet(self.world, 'config', 'attr.tree', 'refs/attributes')
        self.judged(self.LF)
        fs.quiet(self.world, 'update-ref', 'refs/attributes', two)
        if fs.quiet(self.world, 'check-attr', 'eol', 'docs/one.txt').endswith(': crlf'):
            return self.judged(self.CR)
        self.judged(self.LF)
        self.skipTest('SKIPPED attr.tree: this Git does not know it, and takes no attributes from there')

    def test_r3_attributes_in_a_repository_that_a_run_left(self):
        self.verify()
        put(self.tree / 'new/.gitattributes', b'*.txt text eol=crlf\n')
        sp.run(['git', 'init', '-q', self.tree / 'new'], check=True)
        put(self.root / 'new/two.txt', self.LF)
        commit(self.world, 'new')
        self.judged(self.LF)
        self.assertEqual((self.tree / 'new/two.txt').read_bytes(), self.LF)

    def test_r3_files_are_not_written_again_for_nothing(self):
        self.verify()
        before = self.file.stat()
        put(self.root / 'a.txt', b'other\n')
        commit(self.world, 'a.txt')
        self.judged(self.LF)
        self.assertEqual((self.file.stat().st_ino, self.file.stat().st_mtime_ns), (before.st_ino, before.st_mtime_ns))
        # What a commit had in a folder that is kept goes away also when all is written again.
        put(self.root / '.gitattributes', b'*.txt text eol=crlf\n')
        fs.quiet(self.world, 'rm', '-rq', 'target')
        commit(self.world, '.gitattributes')
        self.judged(self.CR)
        self.assertFalse((self.tree / 'target/old.txt').exists())

    def test_r3_a_flag_and_attributes_that_a_run_left(self):
        for flag in '--skip-worktree', '--assume-unchanged':
            self.verify()
            sp.run(['git', 'update-index', flag, 'docs/one.txt'], cwd=self.tree, check=True)
            self.file.write_bytes(b'a lie\n')
            self.judged(self.LF)
        put(self.tree / 'docs/.gitattributes', b'*.txt text eol=crlf\n')
        put(self.root / 'docs/one.txt', b'c\n')
        commit(self.world, 'docs')
        self.judged(b'c\n')

    def test_r3_python_wrote_the_tree_meanwhile(self):
        self.verify()
        put(self.root / '.gitattributes', b'*.txt text eol=crlf\n')
        put(self.root / 'docs/one.txt', b'c\n')
        commit(self.world, '.gitattributes', 'docs')
        self.assertEqual(ask(self.world, fs.PYTHON)[0], 0)
        self.assertEqual(self.file.read_bytes(), b'c\r\n')
        fs.quiet(self.world, 'rm', '-q', '.gitattributes')
        commit(self.world)
        self.judged(b'c\n')


class Sparse(One):
    kind = 'moving-main'

    def setUp(self):
        super().setUp()
        put(self.root / 'docs/one.txt', b'well\n')
        put(self.root / 'check.sh', b'#!/bin/sh\n! grep broken docs/one.txt\n', True)
        commit(self.world, 'docs', 'check.sh')

    def broken(self):
        put(self.root / 'docs/one.txt', b'broken\n')
        fs.quiet(self.world, 'add', '--sparse', 'docs')
        commit(self.world)
        self.verify(code=1)
        self.assertEqual((self.tree / 'docs/one.txt').read_bytes(), b'broken\n')
        own = self.root / '.git/worktrees/tree'
        self.assertFalse((own / 'info/sparse-checkout').exists())
        if (own / 'config.worktree').exists():
            self.assertNotIn('sparse', (own / 'config.worktree').read_text().lower())

    def test_r3_a_run_of_before_left_a_sparse_checkout(self):
        self.verify()
        sp.run(['git', 'sparse-checkout', 'set', '--no-cone', '/*', '!/docs/'], cwd=self.tree, check=True)
        self.assertFalse((self.tree / 'docs').exists())
        self.broken()

    def test_r3_the_checkout_of_the_person_is_sparse(self):
        fs.quiet(self.world, 'sparse-checkout', 'set', '--no-cone', '/*', '!/docs/')
        self.broken()
        self.assertTrue((self.root / '.git/info/sparse-checkout').exists())
        self.assertEqual(fs.quiet(self.world, 'config', 'core.sparseCheckout'), 'true')

    def test_r3_a_sparse_checkout_of_an_older_git(self):
        fs.quiet(self.world, 'config', 'core.sparseCheckout', 'true')
        put(self.root / '.git/info/sparse-checkout', b'/*\n!/docs/\n')
        self.broken()

    def test_r8_settings_that_a_run_left_as_a_link(self):
        self.verify()
        mine = b'[core]\n\tsparseCheckout = true\n'
        put(self.world / 'home/mine', mine)
        (self.root / '.git/worktrees/tree/config.worktree').symlink_to(self.world / 'home/mine')
        self.verify()
        self.assertEqual((self.world / 'home/mine').read_bytes(), mine)


class Filters(One):
    kind = 'lfs'

    def test_r3_a_tree_that_is_there_is_written_with_the_filters_too(self):
        self.verify()
        self.assertEqual((self.tree / 'a.txt').read_bytes(), b'a\n')
        (self.tree / 'a.txt').unlink()
        self.verify()
        self.assertEqual((self.tree / 'a.txt').read_bytes(), b'a\n')
        self.assertNotIn('\n M ', '\n' + self.log())


if __name__ == '__main__':
    unittest.main()
