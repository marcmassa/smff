"""FEAT-024 T16. Exercise the unswitched gate, including every phase 4 checks project."""
from contextlib import ExitStack, redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import random
import runpy
import select
import shutil
import signal
import subprocess as sp
import sys
import tempfile
import unittest
from unittest.mock import patch

import rs_probe
import twins
import unseen
from program_support import ROOT
from twins import machine, observe, projects, scenarios

import optional
import quality

HERE = Path(__file__).resolve()
SIDE = [sys.executable, '-B', str(HERE.with_suffix('.driver.py'))]
MANIFEST = '.agents/agentic.json'
SOURCE = '.agents/program/source'
MODULES = '.agents/schemas/modules.json'
CHECKOUT = 'rs/smff/Cargo.toml'
CACHE = '.harness/check-cache.json'
NESTED = dict(HARNESS_CHECK_SESSION='outer')
SEED = 24081516


def build(rs, env):
    for target in [('smff', '--features', 'unswitched'), ('checks', '--example', 'quality')]:
        done = rs_probe.invoke(rs, 'cargo', 'build', '--offline', '--locked', '-j1', '-p', *target,
                               env=env, check=False, timeout=110)
        if done.returncode:
            raise AssertionError(done.stderr.decode())


def setUpModule():
    global GATE, PROBE
    work, env = rs_probe._workspace()
    if sys.platform == 'darwin':
        os.environ['SDKROOT'] = env['SDKROOT'] = sp.check_output(
            ['/usr/bin/xcrun', '--show-sdk-path'], stderr=sp.PIPE, text=True).strip()
    rs = work / 'rs'
    shutil.copytree(ROOT / 'rs', rs, ignore=shutil.ignore_patterns('target'))
    (rs / 'checks/examples').mkdir(exist_ok=True)
    shutil.copyfile(HERE.with_suffix('.rs'), rs / 'checks/examples/quality.rs')
    build(rs, dict(env, SMFF_SOURCE='a'*64, CARGO_PROFILE_DEV_DEBUG='0'))
    GATE = [str(rs / 'target/debug/smff'), 'project-checks', '--root', '.']
    PROBE = [str(rs / 'target/debug/examples/quality')]


def write(p, data='', mode=None):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(data if isinstance(data, str) else json.dumps(data))
    if mode:
        p.chmod(mode)


def setup(root, *checks, **settings):
    write(root / MANIFEST, dict(quality_checks=list(checks), **settings))
    write(root / SOURCE, 'a'*64 + '\n')
    write(root / CHECKOUT)
    write(root / MODULES, (ROOT / MODULES).read_text())


def trial(name, *args, code=0, kind='normal', project=None):
    case = dict(name=name, project=project or name, kind=kind, args=list(args), env=NESTED)
    if code:
        case['expected_exit'] = dict(code=code, reason='The project plants a required failure or a refusal.')
    return case


Review = runpy.run_path(str(HERE.with_suffix('.review.py')), dict(setup=setup, write=write))['Review']


class Quality(Review, unittest.TestCase):
    @property
    def driver(self):
        return [*SIDE, GATE[0]]

    oracle = [*SIDE, 'python']

    def make(self, kind='empty'):
        self.gate, self.probe = GATE, PROBE
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.world = self.stack.enter_context(projects.temporary(kind))
        self.root = self.world / 'project'
        self.cache = self.root / CACHE
        self.manifest = self.root / MANIFEST
        self.env = dict(observe.environment(self.world), **NESTED)
        setup(self.root)

    def call(self, *args, code=0, prefix=None, **env):
        result = sp.run([*(prefix or GATE), *args], cwd=self.root, env=dict(self.env, **env),
                        timeout=60, capture_output=True, text=True)
        self.assertEqual(result.returncode, code, (args, result.stdout, result.stderr))
        return result

    def test_r2_r3_r8_twins(self):
        cases = [
            trial('checks', code=1), trial('no-checks'), trial('output'), trial('stack'),
            trial('parts', '--group', 'suite', code=1, kind='broken'),
            trial('single', 'single', project='parts'),
            trial('hang', '--log-dir', 'log dir', code=1, kind='hostile'),
            trial('leftover', 'leftover', code=1, kind='hostile'),
            trial('tool-missing', code=1, kind='broken'), trial('bad-check', code=1, kind='broken'),
            trial('duplicate', code=1, kind='broken'), trial('not-json', code=1, kind='broken'),
            trial('selector-missing', code=1, kind='hostile'), trial('full-failure', '--full', code=1),
            trial('optional-failure', '--full'), trial('changed-input', code=1, kind='hostile'),
            trial('group', '--group', 'no', project='no-checks', code=1),
            trial('spec', '--mode', 'spec', project='checks'),
        ]
        for c in cases:
            if c['project'] == 'leftover':
                c.pop('env')
            if c['project'] == 'changed-input':
                with projects.temporary('changed-input') as world:
                    old = quality.load_cache(world / 'project')
                c['accept'] = [dict(field='file:project/' + CACHE, python=json.dumps(old, indent=1) + '\n',
                                    rust='{}\n', reason='R8 also evicts failed delivery passes.')]
        self.assertTrue(scenarios.CHECKS <= {c['project'] for c in cases})
        for name in ('runs', 'lfs', 'lfs-missing', 'no-git', 'dirty-submodule', 'crlf', 'shallow',
                     'skip-worktree', 'worktree', 'linked-root', 'linked-folder', 'tracked', 'ignored', 'part-ignored'):
            cases.append(trial(name, 'scope'))
        twins.check(dict(command='project-checks', cases=cases, git=True),
                    python=[*SIDE, 'python'], rust=[*SIDE, GATE[0]], timeout=60)

    def test_r2_seeded_declarations(self):
        self.make()
        rng = random.Random(SEED)
        pick = rng.choice
        with patch.object(optional, 'ROOT', self.root), patch.dict(os.environ, self.env, clear=True), patch('os.nice'):
            for i in range(320):
                checks = []
                for n in range(rng.randrange(1, 5)):
                    c = dict(id=pick([str(n), 'a', 'é', str(n)]), command=pick([['true'], ['false'], ['./absent']]))
                    if rng.randrange(2):
                        c['when'] = rng.sample(quality.STAGES, rng.randint(1, 3))
                    if rng.randrange(2):
                        c['required'] = pick([True, False])
                    if rng.randrange(2):
                        c.update(paths=['*.txt'], cache=pick([True, False]))
                    checks.append(c)
                if i % 3:
                    k, v = pick([('when', []), ('when', ['bad']), ('paths', []), ('command', 'echo'),
                                 ('id', ''), ('id', 0), ('id', None), ('required', 'no'), ('command', []),
                                 ('command', [0]), ('stack', 'gone'), ('when', 1), ('paths', [None])])
                    pick(checks)[k] = v
                data = dict(quality_checks=checks)
                argv = ['--mode', pick(['go', 'ts', 'all', 'py'])]
                if rng.randrange(2):
                    argv.append('--full')
                with self.subTest(seed=SEED, index=i, data=data, argv=argv):
                    write(self.manifest, data)
                    self.cache.unlink(missing_ok=True)
                    out, err = io.StringIO(), io.StringIO()
                    with redirect_stdout(out), redirect_stderr(err):
                        try:
                            code = quality.main(['--root', str(self.root), *argv])
                        except (ValueError, KeyError, TypeError, OSError) as exc:
                            print('[FAIL] project-checks (required):', exc, file=sys.stderr)
                            code = 1
                    expected = self.cache.read_bytes() if self.cache.exists() else None
                    self.cache.unlink(missing_ok=True)
                    result = self.call(*argv, code=code)
                    self.assertEqual((result.stdout, result.stderr), (out.getvalue(), err.getvalue()))
                    self.assertEqual(self.cache.read_bytes() if self.cache.exists() else None, expected)

    def test_r2_discovery_modes_and_argv(self):
        self.make()
        root = self.root
        for tool in ('python', 'go', 'npm', 'helm', 'terraform', 'tflint'):
            write(root / '.venv/bin' / tool, '#!/bin/sh\necho "${0##*/} $*" >> calls\n', 0o755)
        for file in ('main.tf', 'go.mod', 'charts/z/file', 'charts/a/file', 'vitest.config.ts'):
            write(root / file)
        write(root / 'pyproject.toml', '[tool.pytest.ini_options]')
        write(root / 'package.json', dict(scripts=dict(test='', build='')))
        for mode in ('all', 'go', 'ts', 'py', 'spec'):
            calls = root / 'calls'
            calls.unlink(missing_ok=True)
            args = ['--mode', mode]
            py = self.call(*args, prefix=[sys.executable, '-B', ROOT / '.agents/lib/quality.py', '--root', '.'])
            expected = calls.read_text() if calls.exists() else None
            calls.unlink(missing_ok=True)
            rs = self.call(*args)
            self.assertEqual((rs.stdout, rs.stderr), (py.stdout, py.stderr))
            self.assertEqual(calls.read_text() if calls.exists() else None, expected)
        write(self.manifest, dict(quality_checks=[dict(id='go-test', when=['edit'], command=['true'])]))
        self.assertIn('unique: go-test', self.call(code=1).stderr)

    def test_r2_r4_syntax(self):
        self.make()
        root = self.root
        for folder in quality.EXCLUDED - {'.git'}:
            write(root / folder / 'ignored.py', 'return')
        write(root / '.py', 'broken!')
        write(root / 'run.py', 'raise SystemExit(4)')
        (root / 'encoded.py').write_bytes(b'# coding: latin1\nx="\xff"')
        (root / 'link.py').symlink_to('.py')
        write(root / '.gitignore', 'other/\n')
        write(root / 'other/a.py', 'return 1')
        write(root / 'bad.py', 'a=\x00')
        for code in (1, 0):
            py = self.call(code=code, prefix=[sys.executable, '-B', ROOT / '.agents/lib/quality.py', '--root', '.'])
            rs = self.call(code=code)
            self.assertEqual((rs.stdout, rs.stderr), (py.stdout, py.stderr))
            write(root / 'other/a.py')
            write(root / 'bad.py')
        self.assertIn('4 files', rs.stdout)
        os.mkfifo(root / 'blocked.py')
        write(root / 'other/a.py', 'return')
        report = self.call(code=1).stdout
        self.assertIn('blocked.py', report)
        self.assertIn('other/a.py', report)
        (root / 'blocked.py').unlink()
        write(root / 'other/a.py')
        tools = root / 'bin'
        tools.mkdir()
        (tools / 'git').symlink_to(shutil.which('git', path=self.env['PATH']))
        for body in (None, 'exit 9', 'kill -KILL $$', 'exit 0', "printf '[null]'"):
            if body:
                write(tools / 'python3', '#!/bin/sh\n' + body + '\n', 0o755)
            failed = self.call(PATH=str(tools), code=1)
            self.assertIn('[FAIL] python-syntax (required): python3', failed.stdout)
            self.assertNotIn('[PASS]', failed.stdout)


    def test_r4_unseen(self):
        writes = {CACHE: 'empty cache', '.harness/.gitignore': 'cache directory'}
        cases = []
        with tempfile.TemporaryDirectory() as place:
            for n, file in enumerate((MANIFEST, 'src/test.py', 'package.json', None)):
                tree = Path(place) / str(n)
                setup(tree)
                case = dict(project=tree, writes=writes, env=NESTED)
                if file:
                    write(tree / file, 'return' if file.endswith('.py') else '{"quality_checks":[')
                    case.update(decides=file, expected_exit=dict(code=1, reason='broken ' + file))
                else:
                    for p in ('setup.cfg', 'pyproject.toml', 'tox.ini', 'package.json', 'src/test.py'):
                        write(tree / p, '{}')
                    case['may_unsee'] = {CHECKOUT: dict.fromkeys(('file', 'oversize', 'fifo'),
                                                                'Only marks the framework checkout by presence.')}
                cases.append(case)
            self.assertEqual(unseen.check(GATE, cases, timeout=60), 92)

    def test_r4_absent_malformed_redirected(self):
        self.make()
        self.manifest.unlink()
        self.call()
        for data in ([], 0, dict(quality_checks={}), dict(quality_checks=[None]), dict(test_stacks=3),
                     dict(quality_checks=[{}]), dict(quality_checks=[dict(id='x')]),
                     dict(quality_checks=[dict(id='bad', command=[], required=False)])):
            write(self.manifest, data)
            self.assertIn('[FAIL] project-checks', self.call(code=1).stderr)
        self.manifest.unlink()
        for destination in ('absent', 'clean'):
            write(self.root / 'clean', {})
            self.manifest.symlink_to(destination)
            self.assertIn('agentic.json', self.call(code=1).stderr)
            self.manifest.unlink()
        self.manifest.mkdir()
        self.assertIn('agentic.json', self.call(code=1).stderr)
        self.manifest.rmdir()
        self.manifest.write_bytes(b'\xff')
        self.assertIn('agentic.json', self.call(code=1).stderr)

    def test_r2_r3_r8_full_keeps_only_the_same_command_and_inputs(self):
        self.make('normal')
        write(self.root / 'omit', 'unused.txt\n')
        self.env.update(GIT_CONFIG_COUNT='1', GIT_CONFIG_KEY_0='core.excludesFile',
                        GIT_CONFIG_VALUE_0=str(self.root / 'omit'))
        c = dict(id='x', command=['true'], paths=['*.txt'])
        setup(self.root, c)
        self.call()
        write(self.root / 'unused.txt', 'ignored')
        self.assertIn('inputs unchanged', self.call('--full').stdout)
        write(self.root / 'a.txt', 'new')
        self.assertIn('exit 0', self.call('--full').stdout)
        c['command'] = ['sh', '-ec', 'test ! -e fail']
        write(self.manifest, dict(quality_checks=[c]))
        self.assertIn('exit 0', self.call('--full').stdout)
        write(self.root / 'fail')
        self.assertIn('inputs unchanged', self.call('--full').stdout)
        for required in (True, False):
            c['required'] = required
            write(self.manifest, dict(quality_checks=[c]))
            self.call('--fresh', '--full', code=int(required))
            self.assertEqual(json.loads(self.cache.read_bytes()), {})

    def test_r6_judge_before_use_and_publication(self):
        self.make()
        setup(self.root, dict(id='x', command=['sh', '-c', 'touch ran; echo bad > ' + SOURCE], paths=['a']))
        self.assertIn('source', self.call(code=2).stderr)
        self.assertFalse(self.cache.exists())
        (self.root / 'ran').unlink()
        write(self.cache, dict(old='b'*64))
        self.assertIn('source', self.call(code=2).stderr)
        self.assertFalse((self.root / 'ran').exists())
        self.assertEqual(json.loads(self.cache.read_bytes()), dict(old='b'*64))

    def test_r2_plan_receives_split_declarations_and_group(self):
        self.make()
        data = scenarios.checks('parts')
        write(self.manifest, data)
        for file in json.loads((self.root / MODULES).read_bytes())['modules']['pace']['paths']:
            write(self.root / file)
        out = self.call('plan', '--root', '.', '--group', 'suite', '--full', '--fresh', '--log-dir', 'log',
                        prefix=PROBE).stdout.splitlines()
        self.assertEqual(json.loads(out[0].removeprefix('validate ')), data['quality_checks'])
        self.assertEqual(out[1:], ['Full Some("suite") true true Some("log")', '[]'])

    def test_r2_record(self):
        self.make()
        value = dict(z=[{'é': 3}, '☃', 0.1], a=True)
        self.call('record', '.harness/time', json.dumps(value), prefix=PROBE)
        self.assertEqual((self.root / '.harness/time').read_text(), json.dumps(value, sort_keys=True, indent=1) + '\n')
        self.call('record', '.harness/../escape', 'null', prefix=PROBE, code=2)
        self.assertFalse((self.root / 'escape').exists())

    def spawn(self, args):
        p = self.stack.enter_context(sp.Popen(args, cwd=self.root, env=self.env, stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.PIPE))
        self.stack.callback(lambda: p.terminate() if p.poll() is None else None)
        return p

    def test_r8_merge_in_flight(self):
        self.make()
        write(self.cache, dict(old='b'*64, stale='d'*64))
        a, b = [self.spawn([*PROBE, 'merge', old, new]) for old, new in [('old', 'a'), ('stale', 'b')]]
        for p in (a, b):
            self.assertTrue(select.select([p.stdout], [], [], 60)[0])
            self.assertEqual(p.stdout.readline(), b'loaded\n')
        for p in (a, b):
            self.assertEqual(p.communicate(b'go\n', timeout=60), (b'', b''))
            self.assertEqual(p.returncode, 0)
        self.assertEqual(json.loads(self.cache.read_bytes()), dict(a='c'*64, b='c'*64))

    def test_r8_overlapping_checks(self):
        self.make()
        fd = self.fifo('ready')
        for codes in [(0, 0), (0, 1), (1, 0)]:
            write(self.cache, dict(a='a'*64, b='b'*64, unrelated='c'*64))
            jobs = []
            for name in 'ab':
                command = ['sh', '-ec', 'printf %s "$0" > ready; read code; exit "$code"', name]
                c = dict(id=name, command=command, paths=['src'])
                jobs.append(self.spawn([*PROBE, 'run', json.dumps(c)]))
            ready = set()
            for _ in jobs:
                self.assertTrue(select.select([fd], [], [], 60)[0])
                ready.add(os.read(fd, 1))
            self.assertEqual(ready, {b'a', b'b'})
            self.assertEqual(json.loads(self.cache.read_bytes()), dict(unrelated='c'*64))
            both = not any(codes)
            if both:
                for job in jobs:
                    job.stdin.write(b'0\n')
                    job.stdin.flush()
            kept = {'unrelated'}
            for name, p, code in zip('ab', jobs, codes):
                out, err = p.communicate(None if both else f'{code}\n'.encode(), timeout=60)
                self.assertEqual(p.returncode, code, (out, err))
                if not code:
                    kept.add(name)
                if not both or name == 'b':
                    self.assertEqual(set(json.loads(self.cache.read_bytes())), kept)

    def test_r8_first_failure_signal_and_last_check(self):
        self.make()
        setup(self.root, *[dict(id=k, command=['sh', '-c', cmd], paths=['a']) for k,cmd in
                           [('first', 'echo why; exit 7'), ('signal', 'kill -KILL $$'), ('last', 'true')]])
        result = self.call(code=1)
        self.assertIn('exit 7\nwhy\n[FAIL] signal (required): exit -9\n\n[PASS] last', result.stdout)
        self.assertEqual(list(json.loads(self.cache.read_bytes())), ['last'])

    def test_r8_stop_stack_and_check(self):
        self.make('hang')
        self.env.pop('HARNESS_CHECK_SESSION')
        service = scenarios.checks('stack')['test_stacks']
        setup(self.root, dict(id='wait', command=['./wait', 'hang'], paths=['a.txt'], stack='service'),
              dict(id='never', command=['touch', 'later']), test_stacks=service)
        write(self.cache, dict(wait='a'*64))
        with machine.Barrier(self.world) as barrier:
            p = self.spawn(GATE)
            child = barrier.wait(timeout=60)
            self.assertTrue((self.world / 'home/up').exists())
            p.send_signal(signal.SIGTERM)
            out, err = p.communicate(timeout=60)
            self.assertEqual(p.returncode, 143, (out, err))
            with self.assertRaises(ProcessLookupError):
                os.kill(child, 0)
        self.assertFalse((self.world / 'home/up').exists())
        self.assertFalse((self.root / 'later').exists())
        self.assertEqual(json.loads(self.cache.read_bytes()), {})


if __name__ == "__main__":
    unittest.main()
