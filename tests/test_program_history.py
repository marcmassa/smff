"""FEAT-021: with a source digest, the version is built from the history of the checkout, and nothing is compiled if none is it."""
import shlex
import unittest

from program_support import ProgramTest, false_tool, script, source_digest


class HistoryTests(ProgramTest):
    def setUp(self):
        super().setUp()
        self.script_cargo()
        self.here = self.history()
        self.first = source_digest(self.here)

    def build(self, where, source, code=0, **more):
        return self.command(where, './rs/build.sh', source, code=code, **more)

    def clone(self, *options, name='clone'):
        self.git(self.root, 'clone', '-q', *options, f'file://{self.here}', name)
        return self.root / name

    def test_r1_an_older_version_is_built_from_a_clone_and_the_checkout_stays_as_it_was(self):
        second = self.edit(self.here)
        self.commit(self.here)
        clone = self.clone()
        self.edit(clone, 'an edit without a commit')
        before = {path: path.read_bytes() for path in clone.rglob('*') if path.is_file()}
        for source in (self.first, second):
            self.build(clone, source)
            self.assertEqual(self.launch(self.project(source, source[:8])).stdout, f'smff {source}\n')
        self.assertEqual({path: path.read_bytes() for path in clone.rglob('*') if path.is_file()}, before)
        self.assertEqual(self.builds(), 2)

    def test_r1_an_unknown_digest_compiles_nothing(self):
        edited = self.edit(self.here)  # this one is only in the folder
        for source in ('0' * 64, edited):
            said = self.build(self.here, source, code=2).stderr
            self.assertIn(f'the history of this checkout has no source {source}', said)
        for source in ('HEAD', '--all', self.first[:12], self.first.upper(), ''):
            self.assertIn('Usage: ', self.build(self.here, source, code=2).stderr)
        self.assertEqual((self.builds(), self.store.exists()), (0, False))

    def test_r4_a_history_that_is_cut_short_says_how_to_bring_the_rest(self):
        second = self.edit(self.here)
        self.commit(self.here)
        clone = self.clone('--depth=1')
        said = self.build(clone, self.first, code=2).stderr
        self.assertIn('git fetch --unshallow', said)
        self.assertEqual(self.builds(), 0)
        self.build(clone, second)
        self.git(clone, 'fetch', '-q', '--unshallow')
        self.build(clone, self.first)

    def test_r4_a_clone_without_its_old_files_says_how_to_bring_them(self):
        self.git(self.here, 'config', 'uploadpack.allowFilter', 'true')
        second = self.edit(self.here)
        self.commit(self.here)
        clone = self.clone('--filter=blob:none')
        self.build(clone, second)
        said = self.build(clone, self.first, code=2).stderr
        self.assertIn('was cloned without its old files', said)
        self.git(clone, *said.strip().split('Bring them: git ')[1].split())
        self.build(clone, self.first)
        self.assertIn('has no source', self.build(clone, '0' * 64, code=2).stderr)

    def test_r1_only_what_the_digest_names_is_compiled(self):
        for name in ('rs/.DS_Store', 'rs/smff/.DS_Store', 'rs/target/planted'):
            script(self.here / name, 'not in the digest\n')
        self.git(self.here, 'add', '-f', 'rs')
        self.commit(self.here)
        self.edit(self.here)
        self.commit(self.here)
        source = source_digest(self.here)
        script(self.root / 'tools/bin/during', '#!/bin/sh\n[ -z "$(find .. -name .DS_Store)" ] && [ ! -e target ]\n')
        self.build(self.here, source)
        self.command(self.here, './rs/build.sh')
        self.launch(self.project(source))

    def test_r1_the_names_of_an_old_list_are_not_patterns(self):
        (self.here / 'only here').write_text('a file of the checkout\n')
        inputs = self.here / 'rs/inputs'
        before = inputs.read_text()
        inputs.write_text(before + 'only*\n')
        self.commit(self.here)
        inputs.write_text(before)
        self.commit(self.here)
        said = self.root / 'said'
        false_tool(self.root / 'false', 'git', f'printf "%s\\n" "$@" >> {shlex.quote(str(said))}')
        self.build(self.here, self.first, PATH=f'{self.root}/false:{self.env["PATH"]}')
        self.assertIn('only*\n', said.read_text())
        self.assertNotIn('only here', said.read_text())

    def test_r4_a_checkout_without_git_has_no_history(self):
        archive = self.checkout('archive')
        self.assertIn('no Git history', self.build(archive, self.first, code=2).stderr)
        self.command(archive, './rs/build.sh')
        self.assertEqual(self.launch(self.project(self.first)).stdout, f'smff {self.first}\n')

    def test_r1_a_version_that_had_other_inputs_or_was_merged_and_undone_is_found(self):
        inputs = self.here / 'rs/inputs'
        before = inputs.read_text()
        (self.here / 'pages').mkdir()
        page = self.here / 'pages/start.html'
        page.write_text('one')
        inputs.write_text(before + 'pages/start.html\n')
        self.commit(self.here)
        page.write_text('two')
        only_the_page = source_digest(self.here)
        self.commit(self.here)
        page.write_text('three')
        self.commit(self.here)
        inputs.write_text(before)
        self.commit(self.here)
        branch = self.git(self.here, 'branch', '--show-current')
        self.git(self.here, 'checkout', '-qb', 'side')
        side = self.edit(self.here, 'side')
        self.commit(self.here)
        self.git(self.here, 'checkout', '-q', branch)
        self.git(self.here, 'merge', '-q', '--no-ff', '-s', 'ours', '-m', 'Not wanted', 'side')
        for source in (only_the_page, side):
            self.build(self.here, source)
            self.launch(self.project(source, source[:8]))

    def test_r1_nothing_of_the_settings_of_git_runs_nor_changes_the_source(self):
        mark = self.root / 'ran'
        planted = script(self.root.parent / 'planted', f'#!/bin/sh\ntouch {shlex.quote(str(mark))}\ncat\n')
        (self.here / '.gitattributes').write_text('*.rs filter=planted export-subst\nrs/crates.txt export-ignore\n*.toml text eol=crlf\n')
        self.edit(self.here, '$Format:%H$')
        self.commit(self.here)
        # What a clone without these settings has in its folder, but for the ends of line, which its attributes change.
        names = self.git(self.here, 'ls-files', 'rs').splitlines()
        wanted = self.root / 'as committed'
        for name in names:
            script(wanted / name, self.command(self.here, 'git', 'cat-file', 'blob', f'HEAD:{name}').stdout)
        source = source_digest(wanted)
        for key, value in (('filter.planted.smudge', planted), ('filter.planted.required', 'true'), ('core.fsmonitor', planted),
                           ('core.autocrlf', 'true'), ('core.hooksPath', self.root)):
            self.git(self.here, 'config', key, value)
        self.command(self.here, 'git', 'archive', '--output', self.root / 'alone.tar', 'HEAD')
        self.assertTrue(mark.exists(), 'the planted filter has to run without the protection')
        mark.unlink()
        settings = self.home / '.gitconfig'
        settings.write_text(f'[core]\n\tattributesFile = {self.here}/.gitattributes\n\tfsmonitor = "{planted}"\n[log]\n\tshowSignature = true\n')
        self.build(self.here, source, GIT_CONFIG_GLOBAL=str(settings), GIT_DIR=str(self.root / 'nowhere'), GIT_CONFIG_COUNT='1',
                   GIT_CONFIG_KEY_0='filter.planted.smudge', GIT_CONFIG_VALUE_0=str(planted))
        self.assertFalse(mark.exists())
        self.launch(self.project(source))


if __name__ == '__main__':
    unittest.main()
