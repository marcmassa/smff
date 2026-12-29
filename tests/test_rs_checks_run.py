"""FEAT-024 T10. One check in each language, including the state the next check will see."""
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile
import unittest
from unittest.mock import patch

import rs_probe
import twins
import unseen
from program_support import ROOT
from twins import observe, projects

import check_inputs
import quality

HERE = Path(__file__).resolve()
SIDE = [sys.executable, '-B', str(HERE.with_suffix('.driver.py'))]
PYTHON = [*SIDE, 'python']
CACHE = '.harness/check-cache.json'
MANIFEST = '.agents/agentic.json'
SOURCE = '.agents/program/source'
CHECK = dict(id='x', command=['true', 'é☃🐚', '\t"\\\n'], paths=['**/*'])


def setUpModule(probe=True):
    global DRIVER
    work, env = rs_probe._workspace()
    if sys.platform == 'darwin':
        os.environ['SDKROOT'] = env['SDKROOT'] = sp.check_output(
            ['/usr/bin/xcrun', '--show-sdk-path'], text=True, stderr=sp.PIPE).strip()
    rs = work / 'rs'
    shutil.copytree(ROOT / 'rs', rs, ignore=shutil.ignore_patterns('target'))
    (rs / 'checks/examples').mkdir(exist_ok=True)
    shutil.copyfile(HERE.with_suffix('.rs'), rs / 'checks/examples/one.rs')
    what = ['--features', 'probe', '--examples'] if probe else ['--example', 'one']
    rs_probe.invoke(rs, 'cargo', 'build', '--offline', '--locked', '-j1', '-p', 'checks', *what,
                    env=dict(env, CARGO_TARGET_DIR=str(work / 'target'), CARGO_PROFILE_DEV_DEBUG='0',
                             CARGO_INCREMENTAL='0'), timeout=110)
    DRIVER = str(work / 'target/debug/examples/one')


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data if isinstance(data, str) else json.dumps(data))


def fixture(root, check):
    write(root / MANIFEST, dict(quality_checks=[check]))
    write(root / SOURCE, 'a' * 64 + '\n')
    write(root / 'rs/smff/Cargo.toml', '')


def case(project, kind='normal', *args, exit=0):
    trial = dict(name=project, project=project, kind=kind, args=list(args))
    if exit:
        trial['expected_exit'] = dict(code=exit, reason='The fixture plants this refusal or failure')
    return trial


class One(unittest.TestCase):
    def make(self, project='no-git'):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.world = stack.enter_context(projects.temporary(project))
        self.root = self.world / 'project'
        self.cache = self.root / CACHE
        self.env = dict(observe.environment(self.world), HARNESS_CHECK_SESSION='nested')

    def call(self, *args, code=0, prefix=None):
        done = sp.run([*(prefix or [DRIVER]), *args], cwd=self.root, env=self.env, capture_output=True, timeout=14)
        self.assertEqual(done.returncode, code, (args, done.stdout[:500], done.stderr[:500]))
        return done

    def test_r2_r3_git_twins(self):
        cases = []
        for project in ('lfs', 'crlf', 'runs', 'shallow', 'skip-worktree', 'dirty-submodule', 'submodule',
                        'lfs-missing', 'no-git', 'linked-root', 'linked-folder', 'worktree', 'link',
                        'tracked', 'ignored', 'part-ignored'):
            kind = {'lfs-missing': 'broken', 'dirty-submodule': 'hostile'}.get(project, 'normal')
            trial = case(project, kind, 'inputs', json.dumps(CHECK))
            if project == 'runs':
                trial['args'].insert(0, 'trace')
            if project not in ('no-git', 'link'):
                index = {'worktree': 'main/.git/worktrees/project', 'linked-root': 'real project/.git'}.get(project, 'project/.git')
                paths = [index] + (['project/child/.git'] if 'submodule' in project else [])
                trial['normalize'] = [dict(field=f'file:{path}/index', value='index-stat',
                                           reason='Git refreshes the timestamps and inodes of each copy.') for path in paths]
            cases.append(trial)
        twins.check(dict(command='check-inputs', cases=cases, git=True), python=PYTHON, rust=[*SIDE, DRIVER])

    def test_r2_r8_check_twins(self):
        cases = [
            case('checks', 'normal', 'run', exit=1), case('no-checks', 'normal', 'run'),
            case('parts', 'normal', 'argv'), case('stack', 'broken', 'run', exit=1),
            case('tool-missing', 'broken', 'run', exit=1), case('bad-check', 'broken', 'run', exit=2),
            case('duplicate', 'broken', 'run', exit=2), case('selector-missing', 'hostile', 'run', exit=1),
            case('full-failure', 'broken', 'full', exit=1), case('optional-failure', 'normal', 'full'),
            case('changed-input', 'hostile', 'run', exit=1), case('plan-full', 'normal', 'full'),
            case('hang', 'hostile', 'logs', exit=1), case('leftover', 'hostile', 'leftover', exit=1),
            case('output', 'normal', 'run'), case('runs', 'normal', 'run'),
        ]
        for trial in cases:
            if trial['project'] != 'leftover':
                trial['env'] = dict(HARNESS_CHECK_SESSION='nested')
            if trial['project'] == 'changed-input':
                with projects.temporary('changed-input') as world:
                    old = quality.load_cache(world / 'project')
                trial['accept'] = [dict(field='file:project/' + CACHE, python=json.dumps(old, indent=1) + '\n',
                                        rust='{}\n', reason='R8 evicts the stale pass even outside --full.')]
        twins.check(dict(command='check-run', cases=cases, git=True),
                    python=[*PYTHON, 'seed'], rust=[*SIDE, DRIVER, 'seed'], timeout=9)

    def test_r2_r3_filter_in_environment_and_reverted_dirty_files(self):
        self.make('normal')
        self.env.update(GIT_CONFIG_COUNT='1', GIT_CONFIG_KEY_0='core.excludesFile', GIT_CONFIG_VALUE_0=str(self.world / 'omit'))
        write(self.world / 'omit', 'new.log\n')
        write(self.root / 'new.log', 'ignored')
        write(self.root / 'old', 'dirty')
        write(self.root / 'a.txt', 'different')

        def look(*args):
            query = ('inputs', json.dumps(CHECK), *args)
            out = self.call(*query).stdout
            self.assertEqual(out, self.call(*query, prefix=PYTHON).stdout)
            return list(map(json.loads, out.splitlines()))
        files, _, base, changed = look()
        self.assertNotIn('new.log', files)
        self.assertEqual(changed, [])
        self.assertEqual(set(base['dirty']), {'a.txt', 'old'})
        (self.root / 'old').unlink()
        write(self.root / 'a.txt', 'a\n')
        write(self.root / 'new', 'hello')
        self.assertEqual(look(json.dumps(base))[-1], ['a.txt', 'new', 'old'])
        for bad in (dict(command=['true']), dict(commit='9' * 40)):
            self.assertIsNone(look(json.dumps(dict(base, **bad)))[-1])

    def test_r2_stages_walk_globs_and_old_keys(self):
        self.make()
        probe = patch.object(rs_probe, 'probe', return_value=Path(DRIVER).with_name('checks_probe'))
        probe.start()
        self.addCleanup(probe.stop)
        for file in ('a.py', 'b/c.py', 'b/sub/d.py', 'A[', 'b/]z', 'K.txt', 'dist/no', '.venv/no', '.harness/no'):
            write(self.root / file, file)
        (self.root / 'sym').symlink_to('b')
        files = quality.project_files(self.root)
        self.assertEqual(files, rs_probe.ask('quality.project_files', root=self.root))
        self.assertEqual(list(map(str, quality.source_files(self.root))), rs_probe.ask('quality.source_files', root=self.root))
        for pattern in ['**/*.py', '*', '[!A-Z]*', '??', '*[a-z].?y', 'b/[]]z', 'A[', '*/**.py', '[z-a]*', 'K.*', 'a.*']:
            check = dict(CHECK, paths=[pattern])
            self.assertEqual(check_inputs.input_digest(self.root, check, files),
                             rs_probe.ask('check_inputs.input_digest', root=self.root, check=check, files=files), pattern)
        for key, name, fn, valid in [('when', 'quality.stages_of', quality.stages_of, ['full', 'delivery', 'edit', 'phase']),
                                     ('paths', 'check_inputs.paths_of', check_inputs.paths_of, ['**'])]:
            for check in [{}, *[{'id': 'q', key: v} for v in (None, [], '', [False], [''], valid)]]:
                rs_probe.same(self, lambda: fn(check), name, check=check)

    def test_r2_old_cache_both_ways_and_full_reuse(self):
        self.make('plan-full')
        self.call('seed', 'full', prefix=[*SIDE, DRIVER])
        self.assertFalse((self.root / 'ran').exists())
        self.make()
        check = dict(CHECK, paths=['a.txt'])
        fixture(self.root, check)
        self.call('run', prefix=PYTHON)
        old = self.cache.read_bytes()
        self.assertIn(b'inputs unchanged', self.call('full').stdout)
        self.assertEqual(self.cache.read_bytes(), old)
        self.cache.unlink()
        self.call('run')
        self.assertEqual(self.cache.read_bytes(), old)
        self.assertIn(b'inputs unchanged', self.call('run', prefix=PYTHON).stdout)
        fixture(self.root, dict(check, command=['false']))
        self.assertIn(b'exit 1', self.call('run', code=1).stdout)
        self.assertEqual(json.loads(self.cache.read_bytes()), {})

    def test_r2_r8_failure_forgets_digest_and_selector_base(self):
        for kind in ('changed-input', 'full-failure', 'optional-failure'):
            self.make(kind)
            code = int(kind != 'optional-failure')
            old = json.loads(self.cache.read_bytes())
            old['check#base'] = dict(commit='c' * 40, command=['true'], dirty={})
            write(self.cache, old)
            output = self.call('seed', 'run' if kind == 'changed-input' else 'full', prefix=[*SIDE, DRIVER], code=code)
            self.assertTrue((self.root / 'ran').exists())
            self.assertIn(b'[FAIL]', output.stdout)
            self.assertEqual(json.loads(self.cache.read_bytes()), {})

    def test_r2_each_selector_gets_changes_and_uses_the_original_command(self):
        for selector in ('{affected:cargo}', '{owners:cargo}'):
            self.make('normal')
            command = ['true', selector]
            write(self.root / MANIFEST, dict(quality_checks=[dict(id='x', command=command)]))
            missing = self.call('seed', 'argv', code=1, prefix=[*SIDE, DRIVER])
            self.assertIn(b"needs the module 'pace'", missing.stdout)
            write(self.root / '.agents/lib/affected.py', '')
            (self.cache.parent / '.gitignore').write_text('*\n')
            self.assertIn(b'["true", "--workspace"]', self.call('argv').stdout)
            base = json.loads(self.cache.read_bytes())['x#base']
            self.assertEqual(base['command'], command)
            self.assertEqual(check_inputs.changed_since(self.root, dict(command=command), base), [])
            write(self.cache, {'x#base': check_inputs.base_of(self.root, dict(command=command))})
            self.assertIn(b'no package', self.call('argv').stdout)
            write(self.root / 'a.txt', 'changed')
            out = self.call('argv').stdout
            self.assertIn((selector + ' ["a.txt"]').encode(), out)
            self.assertIn(b'2 affected package(s): a, z' if 'affected' in selector else b'1 affected package(s): z', out)
            self.assertIn(b'--workspace', self.call('full', 'argv').stdout)
            self.assertNotIn(b'[PASS]', self.call('quiet').stdout)
            self.env['CHANGE_DURING_SELECTION'] = '1'
            self.assertIn(b'a.txt', self.call('run', code=1).stdout)

    def test_r4_wrong_cut_linked_and_too_large_are_misses(self):
        self.make()
        fixture(self.root, dict(CHECK, paths=['a.txt']))
        self.call('run')
        good = self.cache.read_bytes()
        self.assertEqual(json.loads(self.call('read').stdout), json.loads(good))
        for data in (b'[]', good[:-2], b'{"x":3}', b'{"x#base":{"commit":"dead"}}', good + b' ' * 8_000_000):
            self.cache.write_bytes(data)
            self.assertEqual(self.call('read').stdout, b'{}\n')
            self.assertIn(b'exit 0', self.call('run').stdout)
        self.cache.unlink()
        target = self.root / 'valid'
        target.write_bytes(good)
        self.cache.symlink_to(target)
        self.assertIn(b'exit 0', self.call('dry').stdout)
        self.assertEqual(target.read_bytes(), good)
        self.cache.unlink()
        os.link(target, self.cache)
        self.assertIn(b'exit 0', self.call('dry').stdout)
        self.cache.unlink()
        os.mkfifo(self.cache)
        self.assertEqual(self.call('read').stdout, b'{}\n')

    def test_r4_unseen_every_input(self):
        cases = []
        with tempfile.TemporaryDirectory() as place:
            for value in ('good', 'bad'):
                tree = Path(place) / value
                fixture(tree, dict(CHECK, command=['grep', '-qx', 'good', 'data/value']))
                write(tree / 'data/value', value + '\n')
                trial = dict(project=tree, args=['dry'], env=dict(HARNESS_CHECK_SESSION='nested'))
                if value == 'good':
                    trial['may_unsee'] = {'rs/smff/Cargo.toml': {'oversize': 'Project files stream without a size limit.'}}
                if value == 'bad':
                    trial['writes'] = {CACHE: 'Remove the old pass before running the check.'}
                    trial.update(decides='data/value', expected_exit=dict(code=1, reason='bad input'))
                    # The former sentinel must not grant a hit when the actual bytes are hidden.
                    files = quality.project_files(tree)
                    old = hashlib.sha256(json.dumps(['grep', '-qx', 'good', 'data/value']).encode())
                    for name in files:
                        content = 'unreadable' if name == 'data/value' else check_inputs.file_digest(tree / name)
                        old.update(f'\0{name}\0{content}'.encode())
                    write(tree / CACHE, dict(x=old.hexdigest()))
                cases.append(trial)
            self.assertEqual(unseen.check([DRIVER], cases), 36)

    def test_r4_killed_git_cut_list_broken_repo_and_unreadable_directory(self):
        for kind in ('git-broken', 'unreadable'):
            self.make(kind)
            self.assertIn(b'git', self.call('digest', json.dumps(CHECK), code=2).stderr)
        self.make()
        tool = self.world / 'git'
        self.env.update(PATH=str(self.world) + ':' + self.env['PATH'])
        for fake, why in [('kill -9 $$', 'killed'), ('printf a.txt', 'incomplete')]:
            write(tool, '#!/bin/sh\n' + fake + '\n')
            tool.chmod(0o755)
            self.assertIn(why.encode(), self.call('digest', json.dumps(CHECK), code=2).stderr)

    def test_r6_judge_at_publish(self):
        for command, path in [('echo other >' + SOURCE, 'source'),
                              ('mkdir -p .harness/backups/x && echo \'{"state":"started"}\' > .harness/backups/x/journal.json',
                               'update')]:
            with self.subTest(command=command):
                self.make()
                fixture(self.root, dict(CHECK, command=['sh', '-ec', command], paths=['*.txt']))
                result = self.call('run', code=2)
                self.assertIn(path.encode(), result.stderr)
                self.assertFalse(self.cache.exists())

    def test_r6_invalid_judge_keeps_an_existing_record_untouched(self):
        self.make()
        fixture(self.root, dict(CHECK, command=['sh', '-ec', 'rm ' + SOURCE], paths=['a.txt']))
        write(self.cache, dict(old='b' * 64))
        before = self.cache.stat()
        self.assertIn(b'source', self.call('full', code=2).stderr)
        self.assertEqual(self.cache.stat().st_ino, before.st_ino)
        self.assertEqual(json.loads(self.cache.read_bytes()), dict(old='b' * 64))

    def test_r2_r8_optional_failure_with_a_matching_pass_forced_to_run(self):
        self.make()
        fixture(self.root, dict(CHECK, command=['test', '!', '-f', 'fail'], paths=['a.txt'], required=False))
        self.call('run')
        write(self.root / 'fail', '')
        self.assertIn(b'unchanged', self.call('full').stdout)
        self.assertIn(b'[FAIL]', self.call('full', 'fresh').stdout)
        self.assertEqual(json.loads(self.cache.read_bytes()), {})

    def test_r2_r8_large_output_and_rss(self):
        self.make()
        peaks = []
        for size in (1, 50_000_000):
            command = ['sh', '-ec', f'head -c {size} /dev/zero; printf "\\377☃\\r\\n" >&2; printf "hello\\rend\\n"; exit 7']
            fixture(self.root, dict(id='log:☃', command=command))
            result = self.call(DRIVER, 'logs', prefix=[*SIDE, 'rss']).stdout
            out, peak = result.rsplit(b'\n', 2)[:2]
            peaks.append(int(peak))
            log = self.root / 'logs/log__.log'
            self.assertEqual(log.stat().st_size, size + len(b'\xff' + '☃\r\nhello\rend\n'.encode()))
            log.rename(self.root / 'whole')
            self.assertEqual(out + b'\n', self.call('logs', prefix=PYTHON, code=1).stdout)
            with log.open('rb') as left, (self.root / 'whole').open('rb') as right:
                while data := left.read(131072):
                    self.assertEqual(data, right.read(len(data)))
                self.assertFalse(right.read(1))
        self.assertGreater(min(peaks), 0)
        self.assertLess(peaks[1] - peaks[0], 12 * 1024 * 1024, peaks)

    def test_r2_r8_output_warning_and_timed_result(self):
        self.make()
        write(self.root / 'logs', 'cannot make a directory here')
        fixture(self.root, dict(id='warning', command=['sh', '-ec', 'echo diagnostic >&2; exit 2']))
        def result(prefix):
            output = self.call('logs', 'timed', prefix=prefix, code=1).stdout.decode()
            self.assertIn('[WARN] warning: its output could not be kept:', output)
            self.assertRegex(output, r'exit 2 \(\d+\.\d s\)\ndiagnostic\n$')
            return output.partition('exit 2 (')[0]
        self.assertEqual(result([DRIVER]), result(PYTHON))

    def test_r2_r4_deleted_tracked_file_and_cache_false(self):
        self.make('normal')
        (self.root / 'a.txt').unlink()
        for enabled in (True, False):
            check = dict(CHECK, paths=['a.txt'], cache=enabled)
            output = self.call('digest', json.dumps(check)).stdout
            self.assertEqual(json.loads(output), check_inputs.input_digest(self.root, check, ['a.txt']))

    def test_r2_environment_validation_optional_quiet_and_exit_two(self):
        self.make()
        write(self.root / 'Cargo.toml', '')
        tool = self.root / '.venv/bin/own'
        write(tool, '#!/bin/sh\ntest "$VIRTUAL_ENV" = "$PWD/.venv" && test "$CARGO_BUILD_JOBS-$RUST_TEST_THREADS-$EXTRA" = 8-2-user\n')
        tool.chmod(0o755)
        self.env.update(CARGO_BUILD_JOBS='8', EXTRA='user')
        for command in (['own'], ['missing-xyz'], ['sh', '-c', 'exit 2']):
            fixture(self.root, dict(id='x', command=command, required=False))
            for flag in ('run', 'quiet'):
                self.assertEqual(self.call(flag).stdout, self.call(flag, prefix=PYTHON).stdout)
        for broken in (dict(command=[1]), dict(required=1), dict(paths=[]), dict(when=['never'])):
            fixture(self.root, dict(CHECK, **broken))
            self.call('run', code=2)


if __name__ == '__main__':
    unittest.main()
