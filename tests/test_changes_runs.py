"""Looking at a change runs nothing that another wrote (R12). Each program is planted, seen to run with a usual command of Git, and
then the folder, each difference and the merge are looked at."""
import shutil
from unittest import main

from test_changes_support import ChangesTest


class RunsTest(ChangesTest):
    def setUp(self):
        super().setUp()
        self.ran = self.root / 'ran'

    def program(self, name='planted', body='exit 0'):
        """A program that leaves a mark when it runs."""
        path = self.write(name + '.sh', '#!/bin/sh\necho "$0 $*" >>"{}"\n{}\n'.format(self.ran, body), self.root)
        path.chmod(0o755)
        return str(path)

    def runs(self, *usual, cwd=None):
        """It is planted well: a usual command runs it."""
        self.git(*usual, cwd=cwd, ok=False)
        self.assertTrue(self.ran.exists(), usual)
        self.ran.unlink()

    def look(self, folder=None, **more):
        folder = folder or self.shop
        found = self.read(folder, **dict(dict(before=self.first, onto=self.commit('main'), commit=self.commit(cwd=folder)), **more))
        self.assertFalse(self.ran.exists(), self.ran.read_text() if self.ran.exists() else '')
        return found

    def test_r12_a_monitor_of_files(self):
        self.git('config', 'core.fsmonitor', self.program(body='exit 1'))
        self.runs('status')
        self.write('a.txt', 'another\n')
        self.assertIn('+another', self.look()['files']['a.txt']['text'])

    def test_r12_a_hook_of_the_folder(self):
        hook = self.shop / '.git/hooks/post-index-change'
        hook.parent.mkdir(exist_ok=True)
        shutil.copy(self.program(), hook)
        self.command('git', 'read-tree', 'HEAD', cwd=self.shop)
        self.assertTrue(self.ran.exists())
        self.ran.unlink()
        self.look()
        self.git('config', 'core.hooksPath', str(hook.parent))
        self.look()

    def test_r12_a_hook_of_the_settings_which_the_folder_of_hooks_does_not_stop(self):
        self.git('config', 'hook.a.b=c.command', self.program())
        self.git('config', 'hook.a.b=c.event', 'post-index-change')
        self.runs('read-tree', 'HEAD')
        self.look()

    def test_r12_what_shows_a_file_otherwise(self):
        self.write('.gitattributes', '* diff=shown\n')
        self.save('attributes')
        self.write('a.txt', 'another\n')
        for name in ('diff.shown.textconv', 'diff.shown.command', 'diff.external'):
            with self.subTest(name):
                self.git('config', name, self.program())
                self.runs('diff')
                self.assertIn('+another', self.look()['files']['a.txt']['text'])
                self.git('config', '--unset', name)

    def test_r12_a_merge_driver_also_of_a_change_that_is_in(self):
        self.write('.gitattributes', '*.txt merge=ours-only\n')
        self.save('attributes')
        self.git('config', 'merge.ours-only.driver', self.program())
        made = self.branch('feat/x', {'a.txt': 'zero\none\ntwo\nthree\nfour\n'})
        self.write('a.txt', 'one\ntwo\nthree\nfour\nfive\n')
        self.save()
        self.runs('merge-tree', '--write-tree', 'main', 'feat/x')
        self.git('switch', '-q', 'feat/x')
        self.assertIn('merge driver', self.look()['not known'])
        self.git('switch', '-q', 'main')
        self.git('merge', '-q', '--squash', 'feat/x', ok=False)
        self.save('in, by a server that squashed it')
        self.ran.unlink()
        self.runs('merge-tree', '--write-tree', 'main', 'feat/x')
        self.assertIn('merge driver', self.look(commit=made)['not known'])
        self.git('merge', '-q', '-m', 'in', 'feat/x', ok=False)
        self.save('in')
        self.ran.unlink()
        self.assertEqual(self.look(commit=made)['merged'], [self.commit('main^{tree}'), []])

    def test_r12_a_driver_with_the_name_of_one_of_git(self):
        self.write('.gitattributes', '*.txt merge=union\n')
        self.save('attributes')
        self.git('config', 'merge.union.driver', self.program())
        made = self.branch('feat/x', {'a.txt': 'x\n'})
        self.write('a.txt', 'y\n')
        self.save()
        self.runs('merge-tree', '--write-tree', 'main', 'feat/x')
        self.assertIn('merge driver', self.look(commit=made)['not known'])

    def test_r12_a_filter_that_reads_or_that_stays_open(self):
        self.write('.gitattributes', '*.big filter=kept\n')
        for name, body in (('filter.kept.clean', 'exit 0'), ('filter.kept.process', 'exit 1')):
            with self.subTest(name):
                self.git('config', name, self.program(body=body))
                self.git('config', 'filter.kept.required', 'true')
                self.write('x.big', 'text of ' + name)
                self.runs('add', '-A')
                self.assertEqual([*self.look()['unknown']], ['x.big'])
                self.git('config', '--unset', name)

    def test_r12_a_filter_with_an_equals_sign_in_its_name(self):
        self.write('.gitattributes', '*.big filter=a=b\n')
        self.write('x.big', 'text\n')
        self.git('config', 'filter.a=b.clean', self.program())
        self.runs('-c', 'filter.a=b.clean=', 'add', '-A')
        self.assertEqual([*self.look()['unknown']], ['x.big'])

    def test_r12_a_filter_is_also_off_for_a_file_that_would_be_read(self):
        """The attributes can be others a moment after they were asked."""
        self.write('.gitattributes', '*.big filter=a=b\n*.huge filter=kept\n')
        for name in ('a=b.clean', 'kept.process'):
            self.git('config', 'filter.' + name, self.program(body='exit 1'))
            self.git('config', 'filter.{}.required'.format(name.partition('.')[0]), 'true')
        for name in ('x.big', 'x.huge'):
            self.write(name, 'text\n')
            self.runs('hash-object', name)
            said = self.ask(folder=str(self.shop), inside=['hash-object', name])
            self.assertEqual((said, self.ran.exists()), (self.git('hash-object', '--no-filters', name), False))

    def test_r12_a_filter_of_the_settings_of_the_person(self):
        self.write('.gitattributes', '*.big filter=kept\n')
        self.write('x.big', 'text\n')
        self.write('.gitconfig', '[filter "kept"]\n\tclean = {}\n'.format(self.program()), self.home)
        self.command('git', 'add', '-A', cwd=self.shop, env=dict(self.env, HOME=str(self.home), GIT_CONFIG_GLOBAL=str(self.home / '.gitconfig')))
        self.assertTrue(self.ran.exists())
        self.ran.unlink()
        self.assertEqual([*self.look()['unknown']], ['x.big'])

    def test_r12_the_settings_of_a_submodule_and_of_a_repository_inside(self):
        made = self.root / 'part'
        made.mkdir()
        self.git('init', '-q', '-b', 'main', cwd=made)
        self.write('.gitattributes', '* filter=kept\n', made)
        self.write('inside.txt', 'text\n', made)
        self.save(cwd=made)
        self.git('-c', 'protocol.file.allow=always', 'submodule', '--quiet', 'add', str(made), 'part')
        self.first = self.save('part')
        shutil.copytree(made, self.shop / 'apart')
        for folder in (self.shop / 'part', self.shop / 'apart'):
            self.git('config', 'filter.kept.clean', self.program(), cwd=folder)
            self.git('config', 'core.fsmonitor', self.program(body='exit 1'), cwd=folder)
            self.write('inside.txt', 'texts\n', folder)
        self.runs('status')
        found = self.look()
        self.assertEqual((found['submodules'], [*found['unknown']], found['files']), (['part'], ['apart'], {}))

    def test_r12_r13_an_object_that_is_missing_is_not_asked_of_the_server(self):
        for name, value in (('remote.origin.url', 'ssh://nowhere/x'), ('remote.origin.promisor', 'true'),
                            ('core.repositoryFormatVersion', '1'), ('extensions.partialClone', 'origin'),
                            ('core.sshCommand', self.program(body='exit 1'))):
            self.git('config', name, value)
        self.runs('cat-file', '-p', '1' * 40)
        with self.assertRaisesRegex(ValueError, 'git diff-tree: '):
            self.ask(before=self.first, after='1' * 40)
        with self.assertRaisesRegex(ValueError, 'git cat-file: '):
            self.ask(folder=str(self.shop), inside=['cat-file', '-p', '1' * 40])
        self.assertFalse(self.ran.exists())
        blob = self.commit('HEAD:b.txt')
        (self.shop / '.git/objects' / blob[:2] / blob[2:]).unlink()
        self.runs('cat-file', '-p', blob)
        self.write('a.txt', 'x\n')
        self.assertEqual([*self.look()['files']], ['a.txt'])
        self.write('b.txt', 'x\n')
        with self.assertRaisesRegex(ValueError, 'git diff-tree: '):
            self.look()
        self.assertFalse(self.ran.exists())

    def test_r11_a_tree_is_the_one_of_its_commit_and_no_replacement(self):
        """Needs `core.useReplaceRefs` off: in Git 2.39 a project that sets it wins over GIT_NO_REPLACE_OBJECTS."""
        self.write('a.txt', 'another\n')
        other, tree = self.save('other'), self.commit(self.first + '^{tree}')
        listed = self.git('ls-tree', '-r', tree)
        self.git('config', 'core.useReplaceRefs', 'true')
        self.git('replace', tree, self.commit(other + '^{tree}'))
        self.assertNotEqual(self.git('ls-tree', '-r', tree), listed)  # planted well
        self.assertEqual(self.ask(folder=str(self.shop), inside=['ls-tree', '-r', tree]), listed)

    def test_r12_the_folder_that_is_looked_at_is_not_another_that_the_settings_name(self):
        self.git('config', 'core.worktree', str(self.root))
        with self.assertRaisesRegex(ValueError, 'core.worktree'):
            self.ask(folder=str(self.shop), head=self.first)

    def test_r12_what_the_environment_says_of_git_is_not_heard(self):
        self.write('a.txt', 'another\n')
        env = dict(GIT_EXTERNAL_DIFF=self.program(), GIT_DIR='/nowhere', GIT_INDEX_FILE='/nowhere', GIT_TRACE=str(self.ran))
        self.assertIn('+another', self.look(env=env)['files']['a.txt']['text'])


if __name__ == '__main__':
    main()
