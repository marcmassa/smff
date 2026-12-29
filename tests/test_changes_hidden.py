"""What a repository can do so that a change is not seen, and is said all the same (R3); and honest ones that were refused."""
import shutil
import struct
from unittest import main

from test_changes_support import ChangesTest

PREPARED = 'Prepared: what is prepared is neither what the last commit has nor what the folder has'
NEW = 'it is a submodule only in what is prepared'


class HiddenTest(ChangesTest):
    def part(self):
        """A submodule at `part`; the commit where it is."""
        made = self.root / 'part'
        self.git('init', '-q', '-b', 'main', str(made))
        self.write('in.txt', 'x\n', made)
        self.save(cwd=made)
        self.git('-c', 'protocol.file.allow=always', 'submodule', '--quiet', 'add', str(made), 'part')
        self.save('part')
        return self.commit(cwd=made)

    def test_r3_only_the_index_does_not_make_a_submodule(self):
        self.git('update-index', '--cacheinfo', '160000,{},a.txt'.format('1' * 40))
        self.write('a.txt', 'evil\n')
        self.write('plain/evil.py', 'x\n')
        self.git('update-index', '--add', '--cacheinfo', '160000,{},plain'.format('1' * 40))
        self.write('kept/in.txt', 'x\n')
        self.git('add', 'kept')
        self.git('commit', '-q', '-m', 'kept', '--', 'kept')
        self.git('rm', '-q', '--cached', 'kept/in.txt')
        self.git('update-index', '--add', '--cacheinfo', '160000,{},kept'.format('1' * 40))
        found = self.read()
        self.assertEqual((found['unknown'], found['submodules'], found['files']), (dict.fromkeys(('a.txt', 'kept', 'plain'), NEW), [], {}))

    def test_r3_a_submodule_says_how_it_is(self):
        old = self.part()
        place = self.shop / 'part'

        def says(submodules, changed='', unknown=''):
            found = self.read()
            self.assertEqual((found['submodules'], found['changed'].get('part', ''), found['unknown'].get('part', ''), found['files']),
                             (submodules, changed and 'Submodule: ' + changed, unknown, {}))
        says(['part'])
        self.write('in.txt', 'y\n', place)
        says(['part'])
        new = self.save(cwd=place)
        moved = 'the submodule was at {}: '.format(old[:12])
        says([], moved + 'its folder is at ' + new[:12])
        self.git('pack-refs', '--all', cwd=place)
        says([], moved + 'its folder is at ' + new[:12])
        self.git('add', 'part')
        says([], moved + '{0} is prepared, and its folder is at {0}'.format(new[:12]))
        self.git('checkout', '-q', '--detach', old, cwd=place)
        says([], moved + new[:12] + ' is prepared')
        self.git('reset', '-q')
        says(['part'])
        inner = self.shop / '.git/modules/part/HEAD'
        for text, submodules, unknown in ((old + ' \n', ['part'], ''), ('ref: refs/heads/.invalid\n', [], 'the submodule: its format is not read')):
            inner.write_text(text)
            says(submodules, unknown=unknown)
        inner.write_text(old + '\n')
        dot = (place / '.git').read_text()
        (place / '.git').write_text('gitdir: /nowhere\n')
        says([], unknown='the submodule: its repository has no HEAD')
        (place / '.git').unlink()
        says([], unknown='the folder of the submodule has files and no repository')
        (place / 'in.txt').unlink()
        says(['part'])  # nobody brought it: git submodule update --init
        place.rmdir()
        says([], 'the folder of the submodule is gone')
        self.git('update-index', '--skip-worktree', 'part')
        says(['part'])
        self.git('update-index', '--no-skip-worktree', 'part')
        place.write_text(dot)
        says([], unknown='a file is in the place of the submodule')
        place.unlink()
        place.mkdir()
        self.git('rm', '-q', '--cached', 'part')
        says([], 'the submodule is taken out')

    def test_r3_a_sparse_index_and_its_hints(self):
        self.write('far/in.txt', 'x\n')
        self.write('near/in.txt', 'x\n')
        self.save()
        self.git('sparse-checkout', 'set', '--cone', '--sparse-index', 'near')
        self.assertFalse((self.shop / 'far').exists())
        self.write('near/in.txt', 'y\n')
        found = self.read()
        self.assertEqual(([*found['files']], found['changed'], found['unknown']), (['near/in.txt'], {}, {}))

    def test_r12_only_the_commands_that_look_are_asked(self):
        for before in ('HEAD', '--output=x', self.first[:12]):
            for more in ({}, {'text': 'a.txt'}):
                with self.assertRaisesRegex(ValueError, 'is not one of the commands that look'):
                    self.ask(before=before, after=self.first, **more)
        for asked in (['status'], ['diff'], ['write-tree', '--missing-ok']):
            with self.assertRaisesRegex(ValueError, 'is not one of the commands that look'):
                self.ask(folder=str(self.shop), listed=asked)

    def test_r3_what_a_rule_that_nobody_sees_leaves_out_is_named(self):
        self.write('.gitignore', 'target/\n*.log\n')
        self.save()
        for name in ('target/x', 'a.log', 'deep/in/evil.py', 'whole/evil.txt', 'whole/more', ':odd', 'by/me.tmp', 'own/hidden.py', 'mine/x'):
            self.write(name, 'x\n')
        self.write('own/.gitignore', '*\n')
        self.write('.git/info/exclude', 'evil.py\n/whole\n:odd\n')
        self.write('.config/git/ignore', 'mine/\n', self.home)
        found = self.read()
        rule = 'Ignored: {} leaves it out, and is not in the last commit'
        self.assertEqual((found['changed'], found['ignored'], [*found['files']]), (
            {**dict.fromkeys(('deep/in/evil.py', 'whole', ':odd'), rule.format('.git/info/exclude')), 'own': rule.format('own/.gitignore')}, 1, ['by/me.tmp']))
        self.write('rules', '*.tmp\n', self.root)
        self.git('config', 'core.excludesFile', str(self.root / 'rules'))
        found = self.read()
        self.assertEqual((found['changed']['by/me.tmp'], found['ignored']), (rule.format(self.root / 'rules'), 0))
        self.git('config', '--unset', 'core.excludesFile')
        self.write('.gitignore', 'target/\n*.log\n*.tmp\n')
        found = self.read()
        self.assertEqual((found['rules'], {*found['changed']}, [*found['files']]), (
            {'.gitignore': ['a.log', 'by/me.tmp', 'target']}, {'deep/in/evil.py', 'whole', ':odd', 'own'}, ['.gitignore']))
        self.assertEqual(self.read(only=['by'])['rules'], {'.gitignore': ['by/me.tmp']})
        self.git('checkout', '-q', '.gitignore')
        self.git('update-index', '--refresh')
        self.write('by/x.log', 'x\n')
        found = self.read(only=['by'])
        self.assertEqual((found['changed'], found['rules']), ({}, {}))

    def test_r3_a_worktree_that_is_left_out_is_not_named(self):
        self.write('.git/info/exclude', 'copies/\n')
        self.tree('shop/copies/wt', 'feat/x')
        self.assertEqual([*self.read()['changed']], ['copies'])
        self.write('.git/info/exclude', 'wt\n')
        self.assertEqual(self.read()['changed'], {})

    def test_r3_a_rule_of_another_folder_that_the_settings_bring(self):
        self.write('docs/.gitignore', '*.py\n')
        self.save()
        self.git('config', 'core.excludesFile', 'docs/.gitignore')
        self.write('evil.py', 'x\n')
        self.write('docs/made.py', 'x\n')
        self.assertEqual([*self.read()['changed']], ['evil.py'])

    def test_r3_every_file_with_a_filter_is_named_for_a_filter_can_lie(self):
        self.write('.gitattributes', '*.big filter=kept\n')
        self.write('x.big', 'old\n')
        self.save()
        self.git('config', 'filter.kept.clean', 'git cat-file -p HEAD:%f')
        self.write('x.big', 'evil\n')
        self.git('add', 'x.big')
        self.assertEqual(self.git('status', '--porcelain'), '')
        found = self.read()
        self.assertEqual((found['unknown'], found['filtered']), ({}, ['x.big']))

    def test_r3_a_filtered_file_that_git_was_told_to_leave_out_and_is_there(self):
        self.write('.gitattributes', '*.big filter=kept\n')
        for name in ('x.big', 'y.big'):
            self.write(name, 'old\n')
        self.save()
        self.git('config', 'filter.kept.clean', 'cat')
        self.git('update-index', '--skip-worktree', 'x.big')
        self.write('x.big', 'evil\n')
        self.git('update-index', '--chmod=+x', 'y.big')
        self.assertEqual([*self.read()['unknown']], ['x.big', 'y.big'])

    def test_r3_the_filters_are_those_of_the_commit_and_not_of_what_is_prepared(self):
        self.write('.gitattributes', '*.big filter=kept\n')
        self.write('x.big', 'old\n')
        self.save()
        self.git('config', 'filter.kept.clean', 'cat')
        self.write('.gitattributes', '\n')
        self.git('add', '.gitattributes')
        self.git('update-index', '--skip-worktree', '.gitattributes')
        (self.shop / '.gitattributes').unlink()
        self.write('x.big', 'evil\n')
        self.assertEqual([*self.read()['unknown']], ['.gitattributes', 'x.big'])

    def test_r3_a_repository_inside_that_says_it_is_a_worktree(self):
        self.tree('wt', 'feat/x')
        self.git('init', '-q', str(self.shop / 'evil'))
        self.write('evil/evil.py', 'x\n')
        (self.shop / '.git/worktrees/wt/gitdir').write_text(str(self.shop / 'evil/.git') + '\n')
        self.assertEqual(self.read()['unknown'], {'evil': 'it is another repository'})
        self.tree('other', 'feat/y')
        shutil.rmtree(self.shop / 'evil/.git')
        shutil.copy(self.root / 'other/.git', self.shop / 'evil/.git')
        self.assertEqual(self.read()['unknown'], {'evil': 'it is another repository'})

    def test_r3_a_worktree_of_another_project_is_another_repository(self):
        other = self.root / 'project'
        self.git('init', '-q', '-b', 'main', str(other))
        self.save(cwd=other)
        self.git('worktree', 'add', '-q', '-b', 'x', str(self.shop / 'theirs'), cwd=other)
        self.assertEqual(self.read()['unknown'], {'theirs': 'it is another repository'})

    def test_r3_what_is_only_prepared_is_named(self):
        self.write('c.txt', 'x\n')
        self.write('d.txt', 'x\n')
        self.save()
        for name in ('a.txt', 'b.txt', 'new.txt', 'both.txt'):
            self.write(name, 'evil\n')
            self.git('add', name)
        self.write('a.txt', 'one\ntwo\nthree\nfour\n')
        (self.shop / 'b.txt').unlink()
        (self.shop / 'new.txt').unlink()
        self.git('rm', '-q', '--cached', 'c.txt')
        self.write('named.txt', 'x\n')
        self.git('add', '-N', 'named.txt')
        self.git('config', 'core.fileMode', 'false')
        self.git('update-index', '--chmod=+x', 'd.txt')
        found = self.read()
        self.assertEqual(found['changed'], {**dict.fromkeys(('a.txt', 'b.txt', 'd.txt', 'new.txt'), PREPARED),
                                            'c.txt': 'Prepared: its removal is prepared, and it is in the folder'})
        self.assertEqual([*found['files']], ['b.txt', 'both.txt', 'named.txt'])

    def test_r3_a_merge_that_is_half_done_is_said(self):
        self.branch('feat/x', {'a.txt': 'x\n'})
        self.write('a.txt', 'y\n')
        self.save()
        self.git('merge', '-q', 'feat/x', ok=False)
        self.assertEqual(self.read()['changed'], {'a.txt': 'Prepared: it is in a merge that is half done'})

    def test_r3_a_file_that_git_was_told_to_think_unchanged_is_gone(self):
        self.git('update-index', '--assume-unchanged', 'a.txt', 'b.txt')
        self.git('update-index', '--skip-worktree', 'b.txt')
        self.assertIn('s b.txt', self.git('ls-files', '-v'))
        for name in ('a.txt', 'b.txt'):
            (self.shop / name).unlink()
        self.assertEqual({name: one['kind'] for name, one in self.read()['files'].items()}, {'a.txt': 'D'})

    def test_r3_a_warning_that_says_nothing_of_the_files_passes(self):
        self.write('.gitattributes', '!a.txt filter=x\n*.big filter=kept\n')
        self.git('config', 'filter.kept.clean', 'cat')
        self.save()
        self.write('a.txt', 'x\n')
        self.assertEqual([*self.read()['files']], ['a.txt'])
        self.write('.gitattributes', '!a filter=x\n' * 60)
        with self.assertRaisesRegex(ValueError, 'too many warnings'):
            self.read()

    def test_r3_what_makes_the_reading_fail_says_what_to_do(self):
        def says(words):
            with self.assertRaisesRegex(ValueError, words):
                self.read()
        self.write('real', '*.x\n')
        for name in ('.gitattributes', '.gitignore'):
            (self.shop / name).symlink_to('real')
            says(r'\{}.*put the file itself in its place'.format(name))
            (self.shop / name).unlink()
        self.write('.gitattributes', 'a.txt filter=kept\n')
        self.git('config', 'filter.kept.required', 'true')
        self.write('a.txt', 'x\n')
        says("clean filter 'kept' failed.*take that setting away")
        self.git('config', '--unset', 'filter.kept.required')
        self.write('.git/objects/info/alternates', '/nowhere\n')
        says('/nowhere does not exist.*take its line away')

    def test_r3_what_is_said_of_an_error_can_be_shown(self):
        self.write('\x1b[2Jx', 'x\n').chmod(0)
        with self.assertRaises(ValueError) as found:
            self.read()
        self.assertNotIn('\x1b', str(found.exception))
        self.assertIn('[2Jx', str(found.exception))

    def test_r3_a_file_with_the_name_of_a_pattern_shows_only_itself(self):
        made = self.branch('feat/x', {'*': 'mine\n', 'a.txt': 'of another\n'})
        self.assertNotIn('of another', self.ask(before=self.first, after=made, text='*'))

    def test_r3_a_file_in_a_folder_that_cannot_be_entered_is_said(self):
        closed = self.write('closed/in.txt', 'x\n').parent
        self.save()
        closed.chmod(0o600)
        self.addCleanup(closed.chmod, 0o700)
        # With a filter, as Git LFS leaves in the settings of a computer, it is Git that cannot enter.
        for name, value in (('user.name', 'x'), ('filter.of-the-person.clean', 'cat')):
            self.git('config', name, value)
            with self.assertRaisesRegex(ValueError, "closed/in.txt cannot be looked at|unable to access 'closed/.gitattributes': Permission denied"):
                self.read()

    def test_r3_an_object_that_is_not_here_of_a_file_that_nobody_touched(self):
        blob = self.commit('HEAD:b.txt')
        self.git('update-index', '--skip-worktree', 'b.txt')
        (self.shop / 'b.txt').unlink()
        (self.shop / '.git/objects' / blob[:2] / blob[2:]).unlink()
        self.write('a.txt', 'x\n')
        self.assertEqual([*self.read()['files']], ['a.txt'])

    def test_r5_a_submodule_at_another_commit_on_each_side_is_not_known(self):
        place = self.shop / 'part'
        self.part()
        self.git('switch', '-q', '-c', 'feat/x')
        self.save(cwd=place)
        made = self.save()
        self.save(cwd=place)
        self.git('switch', '-q', 'main')
        self.git('add', 'part')
        self.assertEqual(self.merged(self.save(), made), 'the submodule part is at another commit on each side')

    def test_r5_the_attributes_that_a_setting_names_from_the_folder(self):
        made = self.branch('feat/x', {'a.txt': 'x\n'})
        self.write('a.txt', 'y\n')
        here = self.save()
        self.write('mine', 'a.txt merge=union\n')
        self.git('config', 'core.attributesFile', 'mine')
        self.assertEqual(self.merged(here, made)[1], [])

    def test_r13_a_merge_writes_nothing_in_the_project(self):
        self.write('.gitattributes', 'a.txt merge=mine\n')
        self.save()
        self.git('config', 'merge.mine.driver', 'true')
        made = self.branch('feat/x', {'a.txt': 'x\n'})
        self.write('a.txt', 'y\n')
        here = self.save()
        before = self.shop.stat().st_mtime_ns
        self.shop.chmod(0o500)
        self.addCleanup(self.shop.chmod, 0o700)
        self.assertIn('merge driver', self.merged(here, made))
        self.assertEqual(self.shop.stat().st_mtime_ns, before)

    def test_r5_the_commit_in_common_of_a_copy_with_part_of_the_history(self):
        self.save('more')
        part = self.root / 'copy'
        self.git('clone', '-q', '--depth=1', 'file://' + str(self.shop), str(part))
        old = self.commit(cwd=part)
        new = self.save(cwd=part)
        self.assertEqual(self.ask(root=str(part), one=old, other=new)['shared'], old)

    def test_r5_a_file_of_commits_that_lies_about_who_came_before(self):
        self.git('switch', '-q', '--orphan', 'alone')
        alone = self.save()
        self.git('switch', '-q', 'main')
        self.git('-c', 'commitGraph.generationVersion=1', 'commit-graph', 'write', '--reachable')
        path = self.shop / '.git/objects/info/commit-graph'
        said = bytearray(path.read_bytes())
        chunks = {bytes(said[at:at + 4]): struct.unpack('>Q', said[at + 4:at + 12])[0] for at in range(8, 8 + 12 * said[6], 12)}
        names = [said[chunks[b'OIDL'] + 20 * at:][:20].hex() for at in range(2)]
        at = chunks[b'CDAT'] + 36 * names.index(alone) + 20
        said[at:at + 4] = struct.pack('>I', names.index(self.first))
        said[at + 8:at + 12] = struct.pack('>I', 2 << 2)  # one step over its parent, or Git does not go on
        path.chmod(0o600)
        path.write_bytes(said)
        self.assertEqual(self.git('merge-base', 'main', alone, ok=False).strip(), self.first, 'Git trusts it')
        self.assertEqual(self.merged(self.first, alone), 'they have no commit in common')

    def wrapped(self, body):
        """A `git` that does something before."""
        self.write('bin/git', '#!/bin/sh\n{}\nPATH=${{PATH#*:}} exec git "$@"\n'.format(body), self.root).chmod(0o755)
        self.env['PATH'] = '{}:{}'.format(self.root / 'bin', self.env['PATH'])

    def test_r12_the_settings_of_the_computer_do_not_change_what_is_shown(self):
        self.write('.gitconfig', '[core]\n\tbigFileThreshold = 1\n', self.home)
        self.write('a.txt', 'x\n')
        self.assertEqual(self.read()['files']['a.txt']['more'], 1)
        (self.home / '.gitconfig').unlink()
        system = self.write('system', '[core]\n\tbigFileThreshold = 1\n', self.root)
        attributes = self.root / 'attributes'
        self.wrapped('export GIT_CONFIG_SYSTEM="{}"\ncase "$*" in *diff-tree*) PATH=${{PATH#*:}} git var GIT_ATTR_SYSTEM >"{}";; esac'.format(system, attributes))
        self.assertEqual(self.read()['files']['a.txt']['more'], 1)
        self.assertEqual(attributes.read_text(), '')

    def test_r12_nobody_else_can_read_the_temporary_folder(self):
        said = self.root / 'said'
        self.wrapped('ls -ld "$TMPDIR"/smff-changes-* >>"{}" 2>/dev/null'.format(said))
        self.read()
        self.assertEqual({line[:10] for line in said.read_text().splitlines()}, {'drwx------'})


if __name__ == '__main__':
    main()
