"""FEAT-024 R3, R4, R5. Whose environment Git has, what is an error and the Python takes for "no", and what clippy refuses."""
import json
import os
import shutil
import sys
import unittest
from unittest.mock import patch

import rs_probe
from program_support import ProgramTest, script
from rs_probe import Raised, ask
from test_rs_base_limit import invoke
from test_rs_judge import JudgeTest

import check_inputs
import continuous
import git_state
import integrate
import quality
import verify

UNITS = ('checks', 'pace', 'proofs', 'flow', 'factory')
METHODS = {
    'std::path::Path::' + name: f'let _ = std::path::Path::{name}(place);' for name in ('exists', 'is_file', 'is_dir', 'is_symlink', 'try_exists')}
METHODS.update({'std::fs::' + name: f'let _ = std::fs::{name}(place);' for name in ('exists', 'read', 'read_to_string')})
METHODS.update({f'std::fs::{name}': f'let _ = std::fs::{name}(place);' for name in ('metadata', 'symlink_metadata', 'read_dir')})
METHODS.update({f'std::path::Path::{name}': f'let _ = place.{name}();' for name in ('metadata', 'symlink_metadata', 'read_dir')})
METHODS['std::fs::File::open'] = 'let _ = std::fs::File::open(place);'
METHODS.update({'base::git::' + name: f'let _ = base::git::{name};' for name in ('run', 'runs')})
METHODS['base::git::run_with_torn'] = 'let _ = base::git::run_with_torn(&base::process::Commands::new(1), place, "", &[], Err);'
CANDIDATE = 'kernel::judge::of_candidate'


class Environments(JudgeTest):
    """The three ways of the Python, each with a setting and a place that come by the environment."""
    def setUp(self):
        super().setUp()
        self.repository()
        self.other = self.repository(self.tree('other', {'one': ''}))
        self.setting = dict(GIT_CONFIG_COUNT='1', GIT_CONFIG_KEY_0='status.showuntrackedfiles', GIT_CONFIG_VALUE_0='brought')
        self.place = dict(GIT_DIR=str(self.other / '.git'), GIT_WORK_TREE=str(self.other))

    def python(self, env, *args):
        if env == 'all':
            return [git_state._git(self.project, *args).stdout.decode()]
        if env == 'place':
            return [verify._git(self.project, *args, check=False).stdout, integrate._git(self.project, *args, check=False).stdout]
        return [(continuous._git(self.project, *args) or '') + '\n', '\0'.join(check_inputs._git(self.project, *args) or [''])]

    def rust(self, env, *args, name='git_state.git_as'):
        return ask(name, root=self.project, env=env, args=args)['out']

    def test_r3_a_setting_that_comes_by_the_environment(self):
        for env, brought in (('all', ''), ('place', 'brought\n'), ('keep', 'brought\n')):
            with self.subTest(env=env), patch.dict(os.environ, self.setting):
                args = ('config', 'status.showuntrackedfiles')
                self.assertEqual(self.rust(env, *args), brought)
                for said in self.python(env, *args):
                    self.assertEqual(said.strip(), brought.strip())

    def test_r3_a_place_that_comes_by_the_environment(self):
        for env, root in (('all', self.project), ('place', self.project), ('keep', self.other)):
            with self.subTest(env=env), patch.dict(os.environ, self.place):
                args = ('rev-parse', '--show-toplevel')
                self.assertEqual(self.rust(env, *args), f'{root}\n')
                for said in self.python(env, *args):
                    self.assertEqual(said.strip(), str(root))

    def test_r3_each_variable_that_a_git_gets(self):
        script(self.base / 'tools/git', '#!/bin/sh\nenv | grep "^GIT_" | sort\nprintf "%s\\n" "$@"\n')
        brought = {name: 'brought' for name in (*git_state.GIT_LOCATION, 'GIT_AUTHOR_NAME', 'GIT_CONFIG_COUNT')}
        for env, count in (('all', 0), ('place', 2), ('keep', len(brought))):
            with self.subTest(env=env), patch.dict(os.environ, brought, PATH=f'{self.base}/tools:{os.environ["PATH"]}'):
                said = self.rust(env, 'status')
                self.assertEqual(said.count('=brought'), count)
                for other in self.python(env, 'status'):
                    self.assertEqual(said.strip(), other.strip())

    def test_r3_the_files_of_the_project(self):
        for name in ('new.md', 'ignored.log', '.harness/own'):
            self.write(name, '')
        self.write('.gitignore', '*.log\n')
        settings = dict(GIT_CONFIG_COUNT='1', GIT_CONFIG_KEY_0='core.excludesFile', GIT_CONFIG_VALUE_0=str(self.base / 'more'))
        (self.base / 'more').write_text('new.md\n')
        for more in ({}, settings):
            with patch.dict(os.environ, more):
                said = self.rust('keep', 'ls-files', '-co', '--exclude-standard', '-z', name='git_state.git_list').split('\0')
                names = sorted(name for name in said if name and not name.startswith('.harness/'))
                self.assertEqual(names, quality.project_files(self.project))
                self.assertEqual('new.md' in names, not more)

    def test_r4_a_folder_that_git_cannot_open_is_not_an_empty_one(self):
        closed = self.project / 'closed'
        closed.mkdir()
        (closed / 'x').write_text('')
        closed.chmod(0)
        self.addCleanup(closed.chmod, 0o700)
        for language in ('C', 'de_DE.UTF-8'):
            with patch.dict(os.environ, LC_ALL=language, LANGUAGE=language.partition('_')[0]):
                for env in ('all', 'place', 'keep'):
                    self.no('could not open directory', 'git_state.git_list', root=self.project, env=env, args=['ls-files', '-co', '-z'])
        self.no('could not open directory', 'candidate.candidate_paths_dirty', root=self.project)

    def test_r4_a_folder_that_is_missing(self):
        for env in ('place', 'keep'):
            self.no('No such file', 'git_state.git_as', root=self.base / 'none', env=env, args=['status'])


class Unknown(JudgeTest):
    """What the Python takes for "no", and here is an error."""
    def test_r4_a_history_that_cannot_be_read(self):
        self.repository()
        self.no('ancestor', 'git_state.is_ancestor', root=self.project, ancestor='0' * 40, descendant='HEAD')
        head = self.git(self.project, 'rev-parse', 'HEAD')
        (self.project / '.git/objects' / head[:2] / head[2:]).unlink()
        self.no('commit of HEAD', 'git_state.path_history', root=self.project, relative='check.sh')
        self.assertEqual(git_state.path_history(self.project, 'check.sh'), [])

    def tool(self, name, text):
        """From here on the probe finds this program first."""
        script(self.base / 'tools' / name, '#!/bin/sh\n' + text + '\n')
        change = patch.dict(os.environ, PATH=f'{self.base}/tools:{os.environ["PATH"]}')
        change.start()
        self.addCleanup(change.stop)

    def test_r4_an_older_git_says_no_to_a_history_without_a_parent(self):
        """Git 2.39 ends with 1 there and says the reason only in its errors."""
        self.repository()
        tree, first = self.git(self.project, 'rev-parse', 'HEAD^{tree}', 'HEAD').split()
        lost = self.git(self.project, 'commit-tree', '-m', 'lost', '-p', first, tree)
        child = self.git(self.project, 'commit-tree', '-m', 'child', '-p', lost, tree)
        real = shutil.which('git')
        self.tool('git', f'case "$*" in *merge-base*) "{real}" "$@" || exit 1 ;; *) exec "{real}" "$@" ;; esac')
        ask_ = dict(root=self.project, ancestor=child, descendant=first)
        self.assertFalse(ask('git_state.is_ancestor', **ask_))
        (self.project / '.git/objects' / lost[:2] / lost[2:]).unlink()
        self.no('ancestor', 'git_state.is_ancestor', **ask_)

    def test_r4_a_clone_with_a_part_of_the_history(self):
        self.repository()
        for n in range(4):
            self.write('check.sh', f'{n}\n')
            self.git(self.project, 'commit', '-qam', str(n))
        whole, part = self.git(self.project, 'rev-list', 'HEAD').split(), self.base / 'part'
        self.assertEqual(ask('git_state.path_history', root=self.project, relative='check.sh'), whole)
        self.git(self.base, 'clone', '-q', '--depth=2', self.project.as_uri(), part)
        self.assertTrue(ask('git_state.is_ancestor', root=part, ancestor=whole[1], descendant=whole[0]))
        self.git(part, 'fetch', '-q', '--depth=1', 'origin', whole[3])
        for name, values in (('git_state.is_ancestor', dict(ancestor=whole[3], descendant=whole[0])),
                             ('git_state.path_history', dict(relative='check.sh')), ('git_state.historical_versions', dict(relative='check.sh')),
                             ('candidate.paths_in_history', dict(folder='docs'))):
            self.no('only a part of its history: git fetch --unshallow', name, root=part, **values)
        self.git(part, 'fetch', '-q', '--unshallow')
        self.assertTrue(ask('git_state.is_ancestor', root=part, ancestor=whole[3], descendant=whole[0]))
        self.assertFalse(ask('git_state.is_ancestor', root=part, ancestor=whole[0], descendant=whole[3]))
        self.assertEqual(ask('git_state.path_history', root=part, relative='check.sh'), whole)

    def test_r4_a_version_whose_object_is_not_here(self):
        self.repository()
        blob = self.git(self.project, 'rev-parse', 'HEAD:check.sh')
        self.write('check.sh', 'another\n')
        self.git(self.project, 'commit', '-qam', 'Another')
        self.assertEqual(len(ask('git_state.historical_versions', root=self.project, relative='check.sh')), 2)
        (self.project / '.git/objects' / blob[:2] / blob[2:]).unlink()
        self.no('its object is not here', 'git_state.historical_versions', root=self.project, relative='check.sh')

    def test_r4_references_that_git_cannot_list(self):
        self.git(self.project, 'init', '-q')
        real = shutil.which('git')
        for end in ('echo why >&2', 'exit 1', 'echo refs/heads/main'):
            self.tool('git', f'case "$*" in *for-each-ref*) {end}; exit;; esac\nexec {real} "$@"')
            self.no('commit of HEAD', 'git_state.path_history', root=self.project, relative='check.sh')

    def test_r4_a_ps_that_does_not_answer(self):
        for text, why in (('echo why >&2; exit 1', 'cannot look at the process 7: why'), ('kill -9 $$', 'killed by signal 9')):
            self.tool('ps', text)
            self.no(why, 'git_state.process_start', pid=7)
        self.tool('ps', 'exit 1')
        self.assertIsNone(ask('git_state.process_start', pid=7))

    def test_r4_a_new_repository_has_no_history(self):
        self.git(self.project, 'init', '-q')
        self.assertEqual(ask('git_state.path_history', root=self.project, relative='check.sh'), [])
        (self.project / '.git/refs/heads').chmod(0)
        self.addCleanup((self.project / '.git/refs/heads').chmod, 0o700)
        self.assertRaises(Raised, ask, 'git_state.path_history', root=self.project, relative='check.sh')

    def test_r4_settings_and_a_repository_that_git_cannot_read(self):
        self.repository()
        (self.project / '.git/config').chmod(0)
        self.no('settings of Git', 'git_state.runs', roots=[self.project])
        self.no('cannot know the repository', 'git_state.common_folder', root=self.project)
        self.assertIsNone(ask('git_state.common_folder', root=self.base))

    def test_r4_the_files_of_the_kernel(self):
        self.write('feature_list.json', '{"features": [')
        self.assertRaises(Raised, ask, 'spec_paths.load_features', root=self.project)
        (self.project / 'feature_list.json').chmod(0)
        self.no('Permission denied', 'spec_paths.load_features', root=self.project)
        (self.project / 'feature_list.json').unlink()
        self.assertEqual(ask('spec_paths.load_features', root=self.project), [])


class Clippy(ProgramTest):
    def planted(self, unit, body):
        """What clippy says of a crate with this code, in a private copy."""
        if not hasattr(self, 'rs'):
            self.rs = self.checkout() / 'rs'
        code = self.rs / unit / 'src/lib.rs'
        whole = code.read_text()
        code.write_text(whole + f'\npub fn planted(place: &std::path::Path) {{\n{body}\nlet _ = place;\n}}\n')
        work, env = rs_probe._workspace()
        done = invoke(self.rs, 'cargo', 'clippy', '-p', unit, '--no-deps', '--offline', '--locked', '-j', '1', '--target-dir', work / 'clippy',
                      '--message-format=json', '--', '-D', 'warnings', env=env, check=False, timeout=110)
        code.write_text(whole)
        if b"'cargo-clippy' is not installed for the toolchain" in done.stderr:  # test_rust_code needs it, and fails
            print('SKIPPED: this toolchain has no clippy', file=sys.stderr, flush=True)
            self.skipTest('this toolchain has no clippy')
        said = [json.loads(line).get('message') for line in done.stdout.splitlines()]
        said = [one for one in said if one and one['level'] in ('error', 'warning') and one.get('code')]
        return done, said

    def test_r5_clippy_refuses_in_a_unit_what_takes_an_error_for_no(self):
        for unit in UNITS:
            wanted = dict(METHODS, **({} if unit == 'factory' else {CANDIDATE: f'let _ = {CANDIDATE};'}))
            done, said = self.planted(unit, '\n'.join(wanted.values()))
            with self.subTest(unit=unit):
                self.assertNotEqual(done.returncode, 0)
                self.assertEqual({one['code']['code'] for one in said}, {'clippy::disallowed_methods'}, done.stderr.decode())
                self.assertEqual({one['message'].split('`')[1] for one in said}, set(wanted))

    def test_r5_a_name_of_the_unit_for_the_judge_is_the_same_function(self):
        for unit in ('checks', 'proofs'):
            _, said = self.planted(unit, 'let _ = crate::judge::of_candidate;')
            self.assertEqual([one['message'].split('`')[1] for one in said], [CANDIDATE], unit)

    def test_r5_clippy_lets_it_in_the_other_crates_and_the_candidate_in_factory(self):
        for unit, body in (('log', METHODS['std::path::Path::exists']), ('factory', f'let _ = {CANDIDATE};')):
            done, said = self.planted(unit, body)
            self.assertEqual((done.returncode, said), (0, []), done.stderr.decode())


if __name__ == '__main__':
    unittest.main()
