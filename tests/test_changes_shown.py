"""What is shown of a change is all that it has (R3), what is not known is said (R5), and looking leaves everything as it was (R13)."""
import os
import shutil
import socket
from unittest import main

from test_changes_support import ChangesTest

KEPT = 'the filter kept reads and writes it, and it changed, or may have'
DRIVER = 'a merge driver of the project decides a file, and looking runs no program'


class ShownTest(ChangesTest):
    def test_r3_the_attributes_and_the_marks_of_git_hide_nothing(self):
        self.write('.gitattributes', '* -diff\n')
        self.write('.git/info/attributes', '* -diff\n')
        self.write('.config/git/attributes', '* -diff\n', self.home)
        self.save('attributes')
        self.git('update-index', '--assume-unchanged', 'a.txt')
        self.git('update-index', '--skip-worktree', 'b.txt')
        self.write('a.txt', 'one\ntwo\n3\nfour\n')
        self.write('b.txt', 'hidden\n')
        self.assertEqual(self.git('status', '--porcelain'), '')
        found = self.read()['files']
        self.assertEqual({name: (one['more'], one['less']) for name, one in found.items()}, {'a.txt': (1, 1), 'b.txt': (1, 1)})
        self.assertIn('-three\n+3\n', found['a.txt']['text'])

    def test_r3_the_settings_that_leave_a_file_out_hide_nothing(self):
        self.write('.git/info/sparse-checkout', '/a.txt\n')
        for name in ('core.sparseCheckout', 'core.ignoreStat'):
            self.git('config', name, 'true')
        self.write('b.txt', 'hidden\n')
        self.assertEqual([*self.read()['files']], ['b.txt'])

    def test_r3_the_ends_of_line_of_the_project_are_not_a_change(self):
        self.git('config', 'core.autocrlf', 'input')
        self.write('b.txt', 'other\r\n')
        self.write('a.txt', 'one\r\n')
        found = self.read()['files']
        self.assertEqual({name: (one['more'], one['less']) for name, one in found.items()}, {'a.txt': (0, 3)})

    def test_r3_a_file_that_git_left_out_of_the_folder_is_not_gone(self):
        self.git('update-index', '--skip-worktree', 'b.txt')
        (self.shop / 'b.txt').unlink()
        (self.shop / 'a.txt').unlink()
        found = self.read()
        self.assertEqual(({name: one['kind'] for name, one in found['files'].items()}, found['unknown']), ({'a.txt': 'D'}, {}))
        blob = self.git('rev-parse', 'HEAD:a.txt').strip()
        self.git('update-index', '--cacheinfo', '100644,{},b.txt'.format(blob))
        self.git('update-index', '--skip-worktree', 'b.txt')
        self.assertEqual([*self.read()['unknown']], ['b.txt'], 'another one is prepared')

    def test_r3_a_replaced_commit_shows_what_it_really_has(self):
        made = self.branch('feat/x', {'a.txt': 'one\nBAD\n'})
        self.git('replace', made, self.branch('other', {'a.txt': 'one\ngood\n', 'b.txt': 'good\n'}))
        self.assertIn('+good', self.git('diff', 'main', made))
        [one] = self.ask(before=self.first, after=made)['files']
        self.assertIn('+BAD', one['text'])
        with self.assertRaisesRegex(ValueError, 'Git shows no difference of b.txt'):
            self.ask(before=self.first, after=made, text='b.txt')
        self.git('switch', '-q', '--detach', made)
        self.write('a.txt', 'one\nBAD\n')
        self.git('update-index', '--skip-worktree', 'b.txt')
        (self.shop / 'b.txt').unlink()
        self.assertEqual(self.read()['files'], {})

    def test_r3_the_same_size_in_the_same_second(self):
        self.git('config', 'core.trustctime', 'false')
        path, at = self.shop / 'a.txt', self.shop / '.git/index'
        said = path.stat()
        self.write('a.txt', 'one\ntwo\nthree\nFOUR\n')
        for one in (path, at):
            os.utime(one, ns=(said.st_atime_ns, said.st_mtime_ns + 10 ** 9 * (one == at)))  # the index is of the second after
        self.assertEqual(self.git('diff', '--stat'), '', 'Git trusts its index')
        self.assertEqual([*self.read()['files']], ['a.txt'])

    def test_r3_what_is_not_text_has_its_size(self):
        self.write('gone.png', b'\0' * 7)
        self.save()
        (self.shop / 'gone.png').unlink()
        self.write('new.png', b'\x89PNG\0' + bytes(995))
        self.write('b.txt', b'\0')
        self.write('a.txt', 'one\n' * 100000 + '\0')  # Git looks for it only at the beginning
        found = self.read()['files']
        self.assertIn('+\0', found['b.txt']['text'])
        self.assertEqual(found['a.txt']['text'].count('+one\n'), 99999, 'it is not cut')
        self.assertEqual({name: (one['kind'], one['more'], one['size']) for name, one in found.items()}, {
            'gone.png': ('D', None, 7), 'new.png': ('A', None, 1000), 'b.txt': ('M', None, 1), 'a.txt': ('M', 100000, None)})

    def test_r3_every_kind_of_file_and_of_change(self):
        for name in ('gone.txt', 'link', 'folder', 'run.sh', 'kept/in.txt', 'out.txt'):
            self.write(name, 'x\n')
        self.save()
        for name in ('gone.txt', 'link', 'folder'):
            (self.shop / name).unlink()
        (self.shop / 'link').symlink_to('/etc')
        self.write('folder/in.txt', 'y\n')
        (self.shop / 'run.sh').chmod(0o755)
        shutil.rmtree(self.shop / 'kept')
        self.write('elsewhere/in.txt', 'x\n', self.root)
        (self.shop / 'kept').symlink_to(self.root / 'elsewhere')
        self.write('ñandú “x”\n.txt', 'y\n')
        self.write('.gitignore', 'out.txt\nleft.txt\n')
        self.write('left.txt', 'ignored\n')
        self.git('rm', '-q', '--cached', 'out.txt')
        self.assertEqual({name: one['kind'] for name, one in self.read()['files'].items()}, {
            'gone.txt': 'D', 'link': 'T', 'folder': 'D', 'folder/in.txt': 'A', 'run.sh': 'M', 'kept/in.txt': 'D', 'kept': 'A',
            'ñandú “x”\n.txt': 'A', '.gitignore': 'A', 'out.txt': 'D'})

    def test_r9_one_with_the_name_of_a_secret_stays_as_it_was(self):
        self.write('kept.pem', 'old\n')
        self.save()
        for name in ('.env', 'web/.env.local', 'kept.pem', '.env.example', 'id_generator.py'):
            self.write(name, 'x\n')
        found = self.read()
        self.assertEqual(([*found['changed']], {*found['files']}), (['.env', 'kept.pem', 'web/.env.local'], {'.env.example', 'id_generator.py'}))
        found = self.read(asked=['.env'])
        self.assertEqual(([*found['changed']], {*found['files']}), (['kept.pem', 'web/.env.local'], {'.env', '.env.example', 'id_generator.py'}))
        (self.shop / 'kept.pem').unlink()
        self.write('kept.pem/in.txt', 'x\n')
        found = self.read(asked=['.env', 'web/.env.local'])
        self.assertEqual([*found['changed']], ['kept.pem', 'kept.pem/in.txt'], 'what the old one takes out is named')

    def test_r6_the_remarks_are_not_in_it_and_only_some_files_can_be_asked(self):
        for name in ('progress/changes/x.jsonl', 'progress/changes.md', 'progress/proofs/x.json', 'a.txt'):
            self.write(name, 'x\n')
        self.assertEqual({*self.read()['files']}, {'progress/changes.md', 'progress/proofs/x.json', 'a.txt'})
        self.assertEqual({*self.read(only=['progress/changes', 'progress/proofs'])['files']},
                         {'progress/changes/x.jsonl', 'progress/proofs/x.json'})

    def filtered(self):
        self.write('.gitattributes', '*.big filter=kept\n')
        self.git('config', 'filter.kept.clean', 'tr a-z A-Z')
        self.git('config', 'filter.kept.smudge', 'tr A-Z a-z')
        self.git('config', 'filter.kept.required', 'true')
        for name in ('x.big', 'y.big'):
            self.write(name, 'text\n')
        self.save('big')
        self.assertEqual(self.git('show', 'HEAD:x.big'), 'TEXT\n')

    def test_r3_a_file_with_a_filter_that_nobody_touched_is_not_named(self):
        self.filtered()
        self.write('a.txt', 'x\n')
        found = self.read()
        self.assertEqual((found['unknown'], [*found['files']], found['filtered']), ({}, ['a.txt'], ['x.big', 'y.big']))
        self.assertEqual(self.read(self.tree('wt', 'feat/x'))['unknown'], {}, 'just checked out')
        self.git('update-index', '--skip-worktree', 'x.big')
        (self.shop / 'x.big').unlink()
        self.assertEqual(self.read()['unknown'], {}, 'left out of the folder by Git')

    def test_r3_a_file_with_a_filter_that_changed_or_may_have_is_named(self):
        self.filtered()
        path = self.shop / 'x.big'
        said = path.stat()
        self.write('x.big', 'tExt\n')
        found = self.read()
        self.assertEqual((found['unknown'], found['files'], found['filtered']), ({'x.big': KEPT}, {}, ['x.big', 'y.big']))
        os.utime(path, ns=(said.st_atime_ns, said.st_mtime_ns))
        self.assertEqual(self.read()['unknown'], {'x.big': KEPT}, 'with its time put back')
        self.git('add', 'x.big')
        self.git('reset', '-q', '--hard')
        self.write('new.big', 'x\n')
        self.write('a.txt', 'x\n')
        found = self.read()
        self.assertEqual((found['unknown'], [*found['files']]), ({'new.big': KEPT}, ['a.txt']), 'a new one')
        self.write('y.big', 'other\n')
        self.git('add', 'new.big', 'y.big')
        self.assertEqual({*self.read()['unknown']}, {'new.big', 'y.big'}, 'prepared')
        path.unlink()
        self.assertEqual({*self.read()['unknown']}, {'new.big', 'y.big', 'x.big'}, 'gone')
        self.write('x.big/in.txt', 'x\n')
        found = self.read()
        self.assertEqual(({*found['unknown']}, [*found['files']]), ({'new.big', 'y.big', 'x.big', 'x.big/in.txt'}, ['a.txt']))

    def test_r3_a_repository_inside_is_named_and_a_worktree_is_not(self):
        self.tree('shop/copies/wt', 'feat/x')
        self.write('copies/wt/more.txt', 'x\n')
        for name in ('made', 'empty'):
            self.git('init', '-q', str(self.shop / name))
        self.write('made/x.txt', 'x\n')
        self.save(cwd=self.shop / 'made')
        found = self.read()
        self.assertEqual((found['unknown'], found['files']), (dict.fromkeys(('made', 'empty'), 'it is another repository'), {}))

    def test_r3_a_submodule_whose_files_are_now_of_the_project_is_shown(self):
        part = self.root / 'part'
        self.git('init', '-q', str(part))
        self.write('in.txt', 'x\n', part)
        self.save(cwd=part)
        self.git('-c', 'protocol.file.allow=always', 'submodule', '--quiet', 'add', str(part), 'part')
        self.save()
        self.assertEqual((self.read()['submodules'], self.read()['files']), (['part'], {}))
        self.git('rm', '-q', '--cached', 'part')
        (self.shop / 'part/.git').unlink()
        found = self.read()
        self.assertEqual((found['submodules'], {name: one['kind'] for name, one in found['files'].items()}), ([], {'part': 'D', 'part/in.txt': 'A'}))

    def test_r3_a_project_that_is_reached_by_a_link_or_is_a_worktree(self):
        (self.root / 'linked').symlink_to(self.shop)
        self.write('a.txt', 'x\n')
        self.assertEqual([*self.read(self.root / 'linked', root=str(self.root / 'linked'))['files']], ['a.txt'])
        folder = self.tree('odd "x"\\\nñ', 'feat/x')
        self.write('b.txt', 'x\n', folder)
        self.assertEqual([*self.read(folder, root=str(folder))['files']], ['b.txt'])
        self.write('inner/x', 'x\n')
        with self.assertRaisesRegex(ValueError, 'the settings of .*inner cannot be read'):
            self.ask(root=str(self.shop / 'inner'))
        other = self.root / 'other'
        self.git('init', '-q', str(other))
        with self.assertRaisesRegex(ValueError, 'is of another repository'):
            self.ask(folder=str(other), head=self.first)

    def test_r3_a_project_with_an_odd_name_objects_of_another_and_another_format(self):
        folder = self.root / 'odd "x"\\\nñ'
        self.git('clone', '-q', '--shared', str(self.shop), str(folder))
        self.write('a.txt', 'x\n', folder)
        self.assertEqual([*self.read(folder, root=str(folder))['files']], ['a.txt'])
        folder = self.root / 'long'
        self.git('init', '-q', '-b', 'main', '--object-format=sha256', str(folder))
        self.write('a.txt', 'x\n', folder)
        self.save(cwd=folder)
        self.write('.env', 'x\n', folder)
        self.write('a.txt', b'\0', folder)
        found = self.read(folder, root=str(folder))
        self.assertEqual(([*found['files']], [*found['changed']], len(found['tree'])), (['a.txt'], ['.env'], 64))

    def test_r3_what_cannot_be_read_is_said_and_is_not_no_changes(self):
        def refused(why, **more):
            with self.assertRaisesRegex(ValueError, why):
                self.read(**more)
        closed = self.write('closed/in.txt', 'x\n').parent
        closed.chmod(0)
        self.addCleanup(closed.chmod, 0o700)
        refused('git ls-files: .*closed')
        closed.chmod(0o700)
        self.save()
        closed.chmod(0)
        refused('closed')
        closed.chmod(0o700)
        for name in ('new.txt', '.gitattributes', '.gitignore'):
            path = self.write(name, 'x\n')
            path.chmod(0)
            refused(name.replace('.', r'\.'))
            path.unlink()
        self.write('.git/index', 'cut')
        refused('git ls-files: ')

    def test_r3_a_file_that_became_a_socket_is_said(self):
        path = self.shop / 'a.txt'
        path.unlink()
        with socket.socket(socket.AF_UNIX) as made:
            os.chdir(self.shop)
            self.addCleanup(os.chdir, '/')
            made.bind('a.txt')
            with self.assertRaisesRegex(ValueError, r'git update-index: .*a\.txt'):
                self.read()

    def test_r5_the_files_in_conflict_and_a_union_that_has_none(self):
        self.write('.gitattributes', '*.jsonl merge=union\n')
        self.write('said.jsonl', '1\n')
        self.save()
        made = self.branch('feat/x', {'said.jsonl': '1\n2\n', 'a.txt': 'ONE\ntwo\nthree\nfour\n'})
        self.write('said.jsonl', '1\n3\n')
        tree, names = self.merged(self.save(), made)
        self.assertEqual((names, self.git('show', tree + ':said.jsonl') if self.known(tree) else ''), ([], ''))
        self.write('a.txt', '1\ntwo\nthree\nfour\n')
        self.assertEqual(self.merged(self.save(), made)[1], ['a.txt'])

    def known(self, name):
        """Whether the project has an object: what looking makes is not left there."""
        return self.command('git', 'cat-file', '-e', name, cwd=self.shop, ok=False).returncode == 0

    def test_r5_the_attributes_of_this_computer_count_in_a_merge(self):
        made = self.branch('feat/x', {'a.txt': 'ONE\ntwo\nthree\nfour\n'})
        self.write('a.txt', '1\ntwo\nthree\nfour\n')
        here = self.save()
        self.assertEqual(self.merged(here, made)[1], ['a.txt'])
        self.write('mine', 'a.txt merge=union\n', self.root)
        (self.shop / '.git/info/attributes').symlink_to(self.root / 'mine')
        self.assertEqual(self.merged(here, made)[1], [])
        (self.root / 'mine').chmod(0)
        self.assertIn('git merge-tree: ', self.merged(here, made))
        (self.shop / '.git/info/attributes').unlink()
        (self.root / 'mine').chmod(0o600)
        self.git('config', 'core.attributesFile', str(self.root / 'mine'))
        self.assertEqual(self.merged(here, made)[1], [])

    def test_r5_a_driver_decides_only_when_both_sides_changed_its_file(self):
        self.write('.git/info/attributes', 'a.txt merge=mine\n')
        self.git('config', 'merge.mine.driver', 'true')
        made = self.branch('feat/x', {'a.txt': 'ONE\ntwo\nthree\nfour\n'})
        self.assertEqual(self.merged(self.first, made), [self.commit(made + '^{tree}'), []])
        self.write('a.txt', 'one\ntwo\nthree\nFOUR\n')
        self.assertEqual(self.merged(self.save(), made), DRIVER)

    def test_r5_with_part_of_the_history_or_none_in_common_it_is_not_known(self):
        made = self.branch('feat/x', {'c.txt': 'x\n'})
        self.git('switch', '-q', '--orphan', 'alone')
        alone = self.save()
        self.git('switch', '-q', 'main')
        self.assertEqual(self.merged(self.first, alone), 'they have no commit in common')
        self.assertIn('git merge-base: ', self.merged(self.first, '1' * 40))
        self.write('d.txt', 'x\n')
        self.save()
        self.git('clone', '-q', '--depth=1', '--no-single-branch', 'file://' + str(self.shop), str(self.root / 'part'))
        self.shop = self.root / 'part'
        self.assertEqual(self.merged(self.commit('main'), made), 'this copy has only a part of the history: git fetch --unshallow')
        self.write('a.txt', 'x\n')
        self.assertEqual([*self.read()['files']], ['a.txt'])

    def test_r5_an_old_git_does_not_know(self):
        self.write('bin/git', '#!/bin/sh\nfor one; do case $one in --attr-source=*) echo "unknown option: $one" >&2; exit 129;; esac; done\n'
                   'PATH=${PATH#*:} exec git "$@"\n', self.root).chmod(0o755)
        self.env['PATH'] = '{}:{}'.format(self.root / 'bin', self.env['PATH'])
        self.assertEqual(self.merged(self.first, self.first), 'it needs a newer Git, with merge-tree --write-tree and --attr-source')

    def test_r13_the_git_folder_and_the_files_have_the_same_bytes_after_looking(self):
        self.git('config', 'core.splitIndex', 'true')
        self.git('config', 'core.untrackedCache', 'true')
        made = self.branch('feat/x', {'a.txt': 'x\n'})
        self.git('gc', '-q')
        self.write('b.txt', 'prepared\n')
        self.git('add', 'b.txt')
        self.write('b.txt', 'and another\n')
        self.write('new.txt', 'secret of nobody\n')
        before = self.bytes(self.shop)
        found = self.read(onto=self.first, commit=made)
        self.assertEqual(({*found['files']}, found['merged'][1]), ({'b.txt', 'new.txt'}, []))
        after = self.bytes(self.shop)
        self.assertEqual({name: one and one[0] for name, one in after.items()}, {name: one and one[0] for name, one in before.items()})
        # Git writes a new date on what it uses and would delete one day: an object, its pack, the shared part of an index.
        self.assertEqual([name for name in after if after[name] != before[name] and not name.startswith(('.git/objects/', '.git/sharedindex.'))], [])
        self.assertFalse(self.known(self.git('hash-object', 'new.txt').strip()))
        self.assertFalse(self.known(found['tree']))
        (self.shop / 'a.txt').touch()
        self.ask(folder=str(self.shop), inside=['status'])
        self.assertEqual((self.shop / '.git/index').read_bytes(), before['.git/index'][0])
        self.git('status')
        self.assertNotEqual((self.shop / '.git/index').read_bytes(), before['.git/index'][0], 'a usual command writes it')


if __name__ == '__main__':
    main()
