"""The full verification stage and the package selectors that run a check for what changed."""
import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
from unittest import mock

from m1_support import ROOT, RepositoryTest

sys.path.insert(0, str(ROOT / '.agents/lib'))

import affected  # noqa: E402
import quality  # noqa: E402

COUNT = ['python3', '-c', 'import pathlib; p = pathlib.Path("runs.log"); p.write_text(p.read_text() + "{}\\n" '
         'if p.exists() else "{}\\n")']

FAKE_CARGO = '''#!/usr/bin/env python3
import json, pathlib, sys
root = pathlib.Path.cwd()
if sys.argv[1] == 'metadata':
    def package(name, kind='lib'):
        return {'id': name + '-id', 'name': name, 'manifest_path': str(root / 'crates' / name / 'Cargo.toml'),
                'targets': [{'kind': [kind], 'name': name}]}
    print(json.dumps({'workspace_members': ['a-id', 'b-id', 'c-id'],
                      'packages': [package('a'), package('b'), package('c', 'bin')],
                      'resolve': {'nodes': [{'id': 'a-id', 'deps': []},
                                            {'id': 'b-id', 'deps': [{'pkg': 'a-id'}]},
                                            {'id': 'c-id', 'deps': []}]}}))
else:
    with open('runs.log', 'a') as log:
        log.write('_'.join(sys.argv[1:]) + '\\n')
    sys.exit(1 if pathlib.Path('fail').exists() else 0)
'''


def counting(name):
    return [COUNT[0], COUNT[1], COUNT[2].replace('{}', name)]


def metadata(root):
    def package(name):
        return {'id': name + '-id', 'name': name, 'manifest_path': str(Path(root) / 'crates' / name / 'Cargo.toml')}
    return {'workspace_members': ['a-id', 'b-id', 'c-id', 'd-id'],
            'packages': [package(name) for name in 'abcd'] + [{'id': 'serde-id', 'name': 'serde',
                                                                'manifest_path': '/registry/serde/Cargo.toml'}],
            'resolve': {'nodes': [{'id': 'a-id', 'deps': [{'pkg': 'serde-id'}]},
                                  {'id': 'b-id', 'deps': [{'pkg': 'a-id'}]},
                                  {'id': 'c-id', 'deps': [{'pkg': 'b-id', 'dep_kinds': [{'kind': 'dev'}]}]},
                                  {'id': 'd-id', 'deps': []}]}}


class SelectorTest(unittest.TestCase):
    def test_a_change_reaches_its_package_and_every_package_that_depends_on_it(self):
        root = '/work/project'
        self.assertEqual(affected.cargo_packages(metadata(root), root, ['crates/a/src/lib.rs']), {'a', 'b', 'c'})
        self.assertEqual(affected.cargo_packages(metadata(root), root, ['crates/b/tests/infra.rs']), {'b', 'c'})
        self.assertEqual(affected.cargo_packages(metadata(root), root, ['crates/a/src/lib.rs'], dependents=False),
                         {'a'})

    def test_a_change_outside_every_package_or_reaching_all_of_them_is_the_whole_workspace(self):
        root = '/work/project'
        self.assertEqual(affected.cargo_packages(metadata(root), root, ['Cargo.lock']), affected.WHOLE)
        self.assertEqual(affected.cargo_packages(metadata(root), root, ['crates/a/x.rs', 'crates/d/y.rs']),
                         affected.WHOLE)
        self.assertEqual(affected.cargo_packages(metadata(root), root, []), set())

    def test_the_selector_becomes_package_flags_or_the_workspace_and_only_one_is_allowed(self):
        command = ['cargo', 'test', '{affected:cargo}', '--quiet']
        self.assertEqual(affected.expand(command, '{affected:cargo}', {'b', 'a'}),
                         ['cargo', 'test', '-p', 'a', '-p', 'b', '--quiet'])
        self.assertEqual(affected.expand(command, '{affected:cargo}', affected.WHOLE),
                         ['cargo', 'test', '--workspace', '--quiet'])
        self.assertEqual(affected.selector_of(command), '{affected:cargo}')
        self.assertIsNone(affected.selector_of(['cargo', 'test']))
        with self.assertRaises(ValueError):
            affected.selector_of(['cargo', '{affected:cargo}', '{owners:cargo}'])
        self.assertEqual(affected.reach('/nowhere', '{affected:cargo}', None), (affected.WHOLE, None))

    def test_a_target_no_selected_package_has_is_dropped_and_a_check_left_without_targets_is_skipped(self):
        owned = {'cli': {('bin', 'cli')}, 'core': {('lib', None), ('test', 'infra')}}
        command = ['cargo', 'test', '{affected:cargo}', '--lib', '--bins']
        self.assertEqual(affected.expand(command, '{affected:cargo}', {'cli'}, owned),
                         ['cargo', 'test', '-p', 'cli', '--bins'])
        self.assertEqual(affected.expand(command, '{affected:cargo}', {'cli', 'core'}, owned),
                         ['cargo', 'test', '-p', 'cli', '-p', 'core', '--lib', '--bins'])
        self.assertEqual(affected.expand(command, '{affected:cargo}', affected.WHOLE, owned),
                         ['cargo', 'test', '--workspace', '--lib', '--bins'])
        self.assertIsNone(affected.expand(['cargo', 'test', '{affected:cargo}', '--lib'], '{affected:cargo}',
                                          {'cli'}, owned))
        infra = ['env', 'X=1', 'cargo', 'test', '{affected:cargo}', '--test', 'infra', '--', '--test-threads', '1']
        self.assertIsNone(affected.expand(infra, '{affected:cargo}', {'cli'}, owned))
        self.assertIsNone(affected.expand(['cargo', 'test', '{affected:cargo}', '--test=infra'],
                                          '{affected:cargo}', {'cli'}, owned))
        self.assertEqual(affected.expand(infra, '{affected:cargo}', {'cli', 'core'}, owned),
                         ['env', 'X=1', 'cargo', 'test', '-p', 'cli', '-p', 'core', '--test', 'infra', '--',
                          '--test-threads', '1'])
        clippy = ['cargo', 'clippy', '{owners:cargo}', '--all-targets', '--', '-D', 'warnings', '--lib']
        self.assertEqual(affected.expand(clippy, '{owners:cargo}', {'cli'}, owned),
                         ['cargo', 'clippy', '-p', 'cli', '--all-targets', '--', '-D', 'warnings', '--lib'],
                         'after -- the arguments are not cargo targets')
        self.assertEqual(affected.targets({'workspace_members': ['m'], 'packages': [
            {'id': 'm', 'name': 'm', 'targets': [{'kind': ['proc-macro'], 'name': 'm'},
                                                 {'kind': ['test'], 'name': 'infra'}]}]}),
            {'m': {('lib', None), ('test', 'infra')}})
        self.assertIsNone(affected.targets({'workspace_members': ['m'], 'packages': [{'id': 'm', 'name': 'm'}]}))


class StagesTest(RepositoryTest):
    def setUp(self):
        super().setUp()
        self.git('init', '-q')
        self.write('.gitignore', 'runs.log\nbin/\nfail\n')

    def git(self, *args):
        subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@example.com'] + list(args),
                       cwd=str(self.root), check=True, stdout=subprocess.DEVNULL)

    def write(self, relative, content):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding='utf-8')

    def declare(self, *checks):
        self.write('.agents/agentic.json', json.dumps({'quality_checks': list(checks)}))

    def runs(self):
        log = self.root / 'runs.log'
        return log.read_text().split() if log.exists() else []

    def delivery(self, *extra):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = quality.main(['--root', str(self.root)] + list(extra))
        return code, out.getvalue()

    def test_full_checks_are_listed_as_deferred_by_delivery_and_run_by_full(self):
        self.declare({'id': 'unit', 'command': counting('unit')},
                     {'id': 'whole', 'command': counting('whole'), 'when': ['full']},
                     {'id': 'both', 'command': counting('both'), 'when': ['delivery', 'full']},
                     {'id': 'lint', 'command': counting('lint'), 'when': ['edit']})
        code, said = self.delivery()
        self.assertEqual((code, self.runs()), (0, ['unit', 'both']))
        self.assertIn('[DEFER] in the full verification (./check.sh --full): whole', said)
        code, said = self.delivery('--full')
        self.assertEqual((code, self.runs()[2:]), (0, ['unit', 'both', 'whole']))
        self.assertNotIn('[DEFER]', said)

    def test_a_failed_check_keeps_its_whole_output_where_the_run_asks(self):
        long = 'print("first line"); print("x" * 20000); print("last line"); raise SystemExit(3)'
        self.declare({'id': 'web test/shard 1', 'command': ['python3', '-c', long], 'when': ['delivery']},
                     {'id': 'fine', 'command': ['true'], 'when': ['delivery']})
        folder = self.root.parent / (self.root.name + '-outputs')
        self.addCleanup(shutil.rmtree, str(folder), ignore_errors=True)
        code, said = self.delivery('--log-dir', str(folder))
        self.assertEqual(code, 1)
        self.assertNotIn('first line', said, 'the run shows only the end')
        self.assertIn('[INFO] web test/shard 1: whole output in {}'.format(folder / 'web_test_shard_1.log'), said)
        self.assertEqual([path.name for path in sorted(folder.iterdir())], ['web_test_shard_1.log'])
        text = (folder / 'web_test_shard_1.log').read_text()
        self.assertTrue(text.startswith('first line\n') and text.endswith('last line\n'), text[-40:])
        code, said = self.delivery()
        self.assertNotIn('whole output', said, 'only when asked')

    def test_check_sh_passes_the_folder_to_the_checks_runner_and_not_to_the_checks(self):
        fake = self.root / 'fake'
        (fake / '.agents/lib').mkdir(parents=True)
        (fake / '.agents/lib/quality.py').write_text(
            'import os, sys; print(sys.argv[1:]); print("inherited", os.environ.get("HARNESS_CHECK_LOG_DIR"))\n')
        script = ('set -uo pipefail; ROOT_DIR="$1"; shift; '
                  '. {0}/options.sh; quality_mode=all; . {0}/project.sh'.format(ROOT / '.agents/lib/checks'))
        for folder, expected in (('/logs/with space', "'--log-dir', '/logs/with space']"), ('', "'all']")):
            result = subprocess.run(['bash', '-c', script, 'bash', str(fake)], stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, universal_newlines=True, cwd=str(self.root),
                                    env=dict(os.environ, HARNESS_CHECK_LOG_DIR=folder))
            self.assertIn(expected, result.stdout, result.stdout)
            self.assertIn('inherited None', result.stdout)

    def test_a_selector_runs_the_packages_changed_since_the_last_pass_and_the_workspace_under_full(self):
        bin_dir = self.root / 'bin'
        self.write('bin/cargo', FAKE_CARGO)
        (bin_dir / 'cargo').chmod(0o755)
        for name in 'abc':
            self.write('crates/{}/Cargo.toml'.format(name), '[package]\nname = "{}"\n'.format(name))
            self.write('crates/{}/src/lib.rs'.format(name), '// {}\n'.format(name))
        self.write('Cargo.toml', '[workspace]\nmembers = ["crates/*"]\n')
        self.git('add', '-A')
        self.git('commit', '-q', '-m', 'start')
        self.declare({'id': 'tests', 'command': ['cargo', 'test', '{affected:cargo}'],
                      'paths': ['**/*.rs', '**/Cargo.toml', 'Cargo.lock']})
        with mock.patch.dict(os.environ, {'PATH': str(bin_dir) + os.pathsep + os.environ['PATH']}):
            self.delivery()
            self.assertEqual(self.runs(), ['test_--workspace'], 'nothing passed before: the whole workspace')
            self.delivery()
            self.assertEqual(len(self.runs()), 1, 'inputs unchanged: not run')
            self.write('crates/a/src/lib.rs', '// a, changed\n')
            code, said = self.delivery()
            self.assertEqual(self.runs()[-1], 'test_-p_a_-p_b', 'a and b, which depends on it')
            self.assertIn('[INFO] tests: 2 affected package(s): a, b', said)
            self.git('commit', '-q', '-am', 'a changed')
            self.write('crates/c/src/lib.rs', '// c, changed\n')
            self.delivery()
            self.assertEqual(self.runs()[-1], 'test_-p_c', 'a was tested as it is now, only c changed since')
            self.write('crates/c/src/lib.rs', '// c\n')
            self.delivery()
            self.assertEqual(self.runs()[-1], 'test_-p_c', 'a file changed back is a change too')
            self.declare({'id': 'unit', 'command': ['cargo', 'test', '{affected:cargo}', '--lib', '--bins'],
                          'paths': ['**/*.rs']})
            self.delivery()
            self.write('crates/c/src/lib.rs', '// c, binary only\n')
            self.delivery()
            self.assertEqual(self.runs()[-2:], ['test_--workspace_--lib_--bins', 'test_-p_c_--bins'])
            self.declare({'id': 'tests', 'command': ['cargo', 'test', '{affected:cargo}'],
                          'paths': ['**/*.rs', '**/Cargo.toml', 'Cargo.lock']})
            self.delivery()
            self.assertEqual(self.runs()[-1], 'test_-p_c')
            self.write('crates/b/src/lib.rs', '// b, changed\n')
            self.delivery('--full')
            self.assertEqual(self.runs()[-1], 'test_--workspace', 'the full verification covers everything')
            self.declare({'id': 'tests', 'command': ['cargo', 'test', '{affected:cargo}', '--quiet'],
                          'paths': ['**/*.rs', '**/Cargo.toml', 'Cargo.lock']})
            self.delivery()
            self.assertEqual(self.runs()[-1], 'test_--workspace_--quiet', 'a new command has no last pass')

    def test_a_failure_keeps_what_changed_for_the_next_run(self):
        bin_dir = self.root / 'bin'
        self.write('bin/cargo', FAKE_CARGO)
        (bin_dir / 'cargo').chmod(0o755)
        for name in 'abc':
            self.write('crates/{}/src/lib.rs'.format(name), '// {}\n'.format(name))
        self.git('add', '-A')
        self.git('commit', '-q', '-m', 'start')
        self.declare({'id': 'tests', 'command': ['cargo', 'test', '{affected:cargo}'], 'paths': ['**/*.rs']})
        with mock.patch.dict(os.environ, {'PATH': str(bin_dir) + os.pathsep + os.environ['PATH']}):
            self.delivery()
            self.write('crates/c/src/lib.rs', '// c, changed\n')
            self.write('fail', '')
            self.assertEqual(self.delivery()[0], 1)
            (self.root / 'fail').unlink()
            self.write('crates/b/src/lib.rs', '// b, changed\n')
            self.assertEqual(self.delivery()[0], 0)
            self.assertEqual(self.runs()[-1], 'test_-p_b_-p_c', 'c failed, so it is still owed')


if __name__ == '__main__':
    unittest.main()
