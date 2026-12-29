"""FEAT-024 T18. The end of a phase in both languages, and what the hook of the edits and next-phase take of it."""
from contextlib import ExitStack, redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import random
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
from test_rs_checks_quality import CACHE, CHECKOUT, MANIFEST, MODULES, NESTED, SOURCE, setup, trial, write
from twins import observe, projects, scenarios

import continuous
import optional
import quality

HERE = Path(__file__).resolve()
SIDE = [sys.executable, '-B', str(HERE.with_suffix('.driver.py'))]
STATE = '.harness/phase-state.json'
PHASE = dict(when=['phase'])
SEED = 24091718


def build(rs, env):
    done = rs_probe.invoke(rs, 'cargo', 'build', '--offline', '--locked', '-j1', '-p', 'smff', '--features', 'unswitched',
                           '-p', 'checks', '--bins', '--example', 'phase', env=env, check=False, timeout=110)
    if done.returncode:
        raise AssertionError(done.stderr.decode())


def checkout():
    """A private copy of the sources with the probe in it: (its rs, the environment of cargo)."""
    work, env = rs_probe._workspace()
    if sys.platform == 'darwin':
        os.environ['SDKROOT'] = env['SDKROOT'] = sp.check_output(
            ['/usr/bin/xcrun', '--show-sdk-path'], stderr=sp.PIPE, text=True).strip()
    rs = work / 'rs'
    shutil.copytree(ROOT / 'rs', rs, ignore=shutil.ignore_patterns('target'))
    (rs / 'checks/examples').mkdir(exist_ok=True)
    shutil.copyfile(HERE.with_suffix('.rs'), rs / 'checks/examples/phase.rs')
    return rs, dict(env, SMFF_SOURCE='a'*64, CARGO_PROFILE_DEV_DEBUG='0')


def setUpModule():
    global GATE, PROBE
    rs, env = checkout()
    build(rs, env)
    GATE = [str(rs / 'target/debug/smff'), 'phase-checks', '--root', '.']
    PROBE = str(rs / 'target/debug/examples/phase')


def fifo(test, name, root=None):
    place = (root or test.root) / name
    os.mkfifo(place)
    fd = os.open(place, os.O_RDWR)
    test.stack.callback(os.close, fd)
    return fd


class Case(unittest.TestCase):
    def make(self, kind='empty', stack=None):
        if not stack:
            stack = self.stack = ExitStack()
            self.addCleanup(stack.close)
        self.world = stack.enter_context(projects.temporary(kind))
        self.root = self.world / 'project'
        self.cache = self.root / CACHE
        self.env = dict(observe.environment(self.world), **NESTED)
        setup(self.root)
        for name in json.loads((ROOT / MODULES).read_bytes())['modules']['pace']['paths']:
            write(self.root / name)

    def call(self, *args, code=0, prefix=None, cwd=None, data='', **env):
        done = sp.run([*(prefix or GATE), *args], cwd=cwd or self.root, env=dict(self.env, **env), timeout=60,
                      input=data, capture_output=True, text=True)
        self.assertEqual(done.returncode, code, (args, done.stdout, done.stderr))
        return done

    def git(self, *args):
        return projects.git(self.world, *args).decode()

    def batch(self, asks):
        out = self.call('batch', prefix=[PROBE], data=json.dumps(asks)).stdout
        return [json.loads(line) for line in out.splitlines()]

    def spawn(self, args, cwd=None):
        job = self.stack.enter_context(sp.Popen(args, cwd=cwd or self.root, env=self.env, stdin=sp.PIPE, stdout=sp.PIPE,
                                                stderr=sp.PIPE))
        self.stack.callback(lambda: job.poll() is None and job.terminate())
        return job

    def python(self, *args, root=None):
        """continuous.main in this process: (code, stdout, stderr)."""
        out, err = io.StringIO(), io.StringIO()
        with patch.object(optional, 'ROOT', root or self.root), patch.dict(os.environ, self.env, clear=True), \
                redirect_stdout(out), redirect_stderr(err):
            try:
                code = continuous.main([*args, '--root', str(root or self.root)])
            except (ValueError, KeyError, TypeError, OSError) as error:
                print('[FAIL] continuous checks:', error, file=sys.stderr)
                code = 1
        return code, out.getvalue(), err.getvalue()

    def topic(self, *checks, **settings):
        """A project that Git ignores SMFF in, as an installation has it, and a worktree where nothing of it is."""
        self.make('normal')
        self.git('rm', '-q', '--cached', MANIFEST)
        write(self.root / '.gitignore', '.agents/\nrs/\nran\n')
        self.git('add', '.gitignore')
        self.git('commit', '-qm', 'ignored')
        self.git('worktree', 'add', '-q', '-b', 'feat/one', '../topic')
        setup(self.root, *checks, **settings)
        tree = self.world / 'topic'
        self.assertFalse((tree / '.agents').exists())
        return tree

    def json(self, *args, code=0, **more):
        out = self.call('--json', *args, code=code, **more).stdout
        return json.loads(out)

    def kept(self, tree):
        return json.loads((tree / CACHE).read_bytes())

    def hook(self, body, mode=0o755):
        write(self.root / 'hooks/run-hooks.sh', '#!/bin/sh\n' + body + '\n', mode)


class Phase(Case):
    def test_r2_r3_r8_twins(self):
        cases = [trial('checks', 'phase', code=2), trial('no-checks', 'phase'), trial('output', 'phase'), trial('stack', 'phase'),
                 trial('one part', 'phase', project='parts'), trial('hang', 'phase', code=2, kind='hostile'),
                 trial('leftover', 'leftover', code=2, kind='hostile'), trial('tool-missing', 'phase', code=2, kind='broken'),
                 trial('bad-check', 'phase', code=1, kind='broken'), trial('duplicate', 'phase'),
                 trial('selector-missing', 'phase', code=2, kind='hostile'), trial('optional-failure', 'phase', code=2),
                 trial('changed-input', 'phase', code=2, kind='hostile'), trial('not-json', 'as-is', code=1, kind='broken'),
                 trial('hook-fail', 'hook-fail', '--feature-name', 'one', code=2),
                 trial('no phase', 'as-is', '--feature-name=one', project='checks'),
                 trial('hook reply', 'phase', '--reply-json', '--feat', 'one', project='checks'),
                 trial('json', 'phase', '--json', '--feature-name', 'one', project='checks', code=2),
                 trial('json worktree', 'phase', '--json', '--workdir', '../topic', project='branch-worktree')]
        for case in cases:
            if case['project'] == 'leftover':
                case.pop('env')
            if case['project'] in ('changed-input', 'optional-failure'):
                with projects.temporary(case['project']) as world:
                    old = quality.load_cache(world / 'project')
                case['accept'] = [dict(field='file:project/' + CACHE, python=json.dumps(old, indent=1) + '\n', rust='{}\n',
                                       reason='R8 also evicts what passed before a failure.')]
            if case['name'] == 'hook-fail':
                case['accept'] = [dict(field=f'{what}:tmp/harness-checks-{os.getuid()}', python=None, rust=value,
                                       reason='The session of a hook starts through the private folder of the checks.')
                                  for what, value in (('mode', '0700'), ('type', 'directory'))]
            if case['name'].startswith('json'):
                case['normalize'] = [dict(field='stdout', value='root', reason='It says where its checks ran.')]
        self.assertTrue(scenarios.CHECKS <= {case['project'] for case in cases})
        cases.append(trial('runs', 'scope'))
        twins.check(dict(command='phase-checks', cases=cases, git=True), python=[*SIDE, 'python'], rust=[*SIDE, GATE[0]], timeout=60)

    def test_r2_random_declarations(self):
        self.make()
        rng = random.Random(SEED)
        pick = rng.choice
        noisy = ['sh', '-c', 'seq 30; exit 1']
        for i in range(160):
            checks = []
            for n in range(rng.randrange(1, 4)):
                check = dict(id=pick([str(n), 'é (a) ] b', 'a']), when=pick([['phase'], ['phase', 'full'], ['delivery'], ['edit']]),
                             command=pick([['true'], ['true'], ['false'], ['./absent'], noisy, ['sh', '-c', 'exit 127'],
                                           ['cat', '{file}'], ['printf', '\\n \\n'], ['sh', '-c', 'echo; exit 3'], ['true', '{owners:cargo}']]))
                if rng.randrange(2):
                    check['required'] = pick([True, False, 'no'])
                if rng.randrange(2):
                    check.update(paths=['*.txt'], cache=pick([True, False]))
                if not rng.randrange(8):
                    key, value = pick([('when', []), ('when', ['bad']), ('paths', []), ('command', 'echo'), ('id', None),
                                       ('command', []), ('stack', 'gone')])
                    check[key] = value
                checks.append(check)
            data = dict(quality_checks=checks, hooks=pick([None, {}, [], [dict(event='on_phase_complete')], [3]]))
            with self.subTest(seed=SEED, index=i, data=data):
                write(self.root / MANIFEST, data)
                # The planner of the unit's own build has no Cargo workspace to ask.
                if any('{owners:cargo}' in c['command'] and 'phase' in c['when'] for c in checks):
                    (self.root / '.agents/lib/affected.py').unlink(missing_ok=True)
                self.cache.unlink(missing_ok=True)
                if any(c['id'] is None and 'phase' in (c['when'] or []) for c in checks):
                    # Its own full gate refuses this one. Python runs it here, with the name None.
                    self.assertRegex(self.call(code=1).stderr, 'must be|when|bad|nonempty id')
                    continue
                code, _, expected = self.python('phase')
                kept = self.cache.read_bytes() if self.cache.exists() else None
                self.cache.unlink(missing_ok=True)
                self.assertEqual(self.call(code=code).stderr, expected)
                self.assertEqual(self.cache.read_bytes() if self.cache.exists() else None, kept)
                write(self.root / '.agents/lib/affected.py')

    def test_r2_random_plans(self):
        rng = random.Random(SEED)
        self.make()
        driver = [*SIDE, 'python', 'as-is']
        lines = ['[INFO] a: 1 affected package(s): b', '[WARN] stack', 'more', '  last ', '[PASS] a (required): exit 0',
                 '[FAIL] a (required): exit 1 (0.2 s)', '[FAIL] a (required): exit 127 (3.0 s)', '[SKIP] a: not run', '[FAIL] b: exit 127 ']
        setup(self.root, check_plan=dict(enabled=True))
        (self.root / 'hooks').mkdir()
        for i in range(60):
            items = []
            for _ in range(rng.randrange(5)):
                said = rng.sample(lines, rng.randrange(1, 5)) + [str(n) for n in range(rng.choice([0, 20]))]
                items.append(rng.choice([dict(lines=said), dict(id=rng.choice('abc'), required=rng.random() < .5, lines=said,
                                                               succeeded=rng.random() < .5)]))
            script = dict(items=items, end=rng.choice([True, True, False, 'cut']))
            for item in items:
                # A result that passed always has its line: the planner of Python takes the first one away.
                if item.get('succeeded') and not any(s.startswith(('[PASS]', '[FAIL]', '[SKIP]')) for s in item['lines']):
                    item['lines'].insert(0, lines[4])
            write(self.root / 'script.json', script)
            with self.subTest(seed=SEED, index=i, script=script):
                env = dict(HARNESS_REFUSED='it needs ghost') if not i % 10 else {}
                args = ['--json'] if i % 2 else []
                py = sp.run([*driver, *args], cwd=self.root, env=dict(self.env, **env), capture_output=True, text=True, timeout=60)
                rs = self.call(*args, prefix=[PROBE, 'phase-checks', '--root', '.'], code=py.returncode, **env)
                self.assertEqual((rs.stdout, rs.stderr), (py.stdout, py.stderr))
        write(self.root / 'script.json', dict(items=[], end=15))
        self.call('--json', prefix=[PROBE, 'phase-checks', '--root', '.'], code=143)

    def test_r2_random_tasks(self):
        self.make()
        rng = random.Random(SEED)
        rows = ['- [x] **T1** a', '- [X] b', '- [ ] c', '* [x]\tz', '1. [x] n', '٣) [x] n', '  + [ ] in', '- [x]', '-[x] tight', '- [y] no',
                '## One', '## One', '# Two  ', '### Phase 3 — Light (light)', '####### Seven', '##none', '#\u00a0Wide', '', 'text', '\x0c- [x] f',
                '\x1c## Four', '- [x] é \u2028- [ ] line']
        features = [dict(id='F-1', name='one'), dict(id='F-2', name='old'), dict(id='F-3', name='F-1-one'), dict(id='F-4', name=4), 'x']
        write(self.root / 'feature_list.json', dict(features=features))
        folders = ['specs/F-1-one', 'specs/old', '.kiro/specs/F-2-old', 'specs/nobody', 'specs/F-4-4']
        for i in range(400):
            file = rng.choice(folders) + '/tasks.md'
            text = rng.choice(['\n', '\n', '\r\n', '\r']).join(rng.choices(rows, k=rng.randrange(14))) + '\n'
            with self.subTest(seed=SEED, index=i, file=file, text=text):
                (self.root / file).parent.mkdir(parents=True, exist_ok=True)
                (self.root / file).write_bytes(text.encode())
                state = self.root / STATE
                if not rng.randrange(20):
                    write(state, rng.choice(['{', '{"one": ["One"], "old": ["Two"], "é\\ud800": []}']))
                before = state.read_bytes() if state.exists() else None
                expected = continuous.finished_phases(self.root, file)
                after = state.read_bytes() if state.exists() else None
                state.unlink(missing_ok=True)
                if before is not None:
                    state.write_bytes(before)
                self.assertEqual(self.batch([dict(ask='finished', file=file, tree=str(self.root))]), [[list(expected)]])
                self.assertEqual(state.read_bytes() if state.exists() else None, after)

    def test_r2_random_suggestions(self):
        rng = random.Random(SEED)
        gate = [GATE[0], 'suggest-checks', '--root', '.']
        self.make('normal')
        pace = json.loads((ROOT / MODULES).read_bytes())['modules']['pace']['paths']
        for i in range(120):
            with self.subTest(seed=SEED, index=i):
                tree = self.root / 'tree'
                shutil.rmtree(tree, ignore_errors=True)
                tree.mkdir()
                write(tree / MODULES, (ROOT / MODULES).read_text())
                for name in rng.choice([pace, pace[1:]]):
                    write(tree / name)
                for marker, _ in continuous.SUGGESTIONS:
                    for folder in rng.sample(['.', 'a', '.hidden', 'a/b', 'target'], rng.randrange(3)):
                        write(tree / folder / marker, rng.choice(['', '[lib]\n', '{}']))
                for name in rng.sample(['src/lib.rs', 'a/src/lib.rs', 'target/src/lib.rs', 'lib.rs', 'src/lib.rs/x'], rng.randrange(3)):
                    if not any(p.is_file() for p in (tree / name).parents) and not (tree / name).exists():
                        write(tree / name)
                code, out, err = self.python('suggest', root=tree)
                done = self.call(prefix=gate, cwd=tree, code=code)
                self.assertEqual((done.stdout, done.stderr), (out, err))
        folder = tree / 'closed'
        folder.mkdir(mode=0)
        self.addCleanup(lambda: folder.exists() and folder.chmod(0o700))
        done = self.call(prefix=gate, cwd=tree)
        self.assertIn('could not look in', done.stderr)
        python = json.loads(self.python('suggest', root=tree)[1])
        for check in python:
            if '--lib' in check['command']:
                self.assertIn('could not tell if a package has a library', done.stderr)
                check['command'][-2:] = ['--tests']
        self.assertEqual(json.loads(done.stdout), python)
        folder.chmod(0o700)

    def test_r4_unseen(self):
        writes = {CACHE: 'empty cache', '.harness/.gitignore': 'cache directory', STATE: 'which phases were said'}
        presence = {CHECKOUT: dict.fromkeys(('file', 'oversize', 'fifo'), 'Only marks the framework checkout by presence.')}
        streamed = {'a.txt': dict(oversize='Project files stream without a limit.')}
        passing, failing, tasks, nothing = [], [], [], '- [ ] T1 a\n'
        with tempfile.TemporaryDirectory() as place:
            place = Path(place)
            for n, broken in enumerate((MANIFEST, 'hooks/run-hooks.sh', None, None)):
                tree = place / str(n)
                setup(tree, dict(PHASE, id='a', command=['true'], paths=None if n % 2 else ['*.txt']),
                      hooks=[dict(event='on_phase_complete')] if n % 2 else [])
                if n % 2:
                    write(tree / 'hooks/run-hooks.sh', '#!/bin/sh\nexit {}\n'.format(int(n == 1)), 0o755)
                else:
                    write(tree / 'a.txt', 'a')
                case = dict(project=tree, writes=writes, env=NESTED)
                if broken == MANIFEST:
                    write(tree / broken, '{"quality_checks":[')
                (failing if broken else passing).append(case)
                case.update(dict(decides=broken, expected_exit=dict(code=2 if n else 1, reason='broken')) if broken
                            else dict(may_unsee=presence if n % 2 else dict(presence, **streamed)))
            count = unseen.check(GATE, failing + passing, timeout=60)
            for n, text in enumerate(('## A\n- [x] T1 a\n', '## A\n' + nothing)):
                tree = place / f'tasks{n}'
                setup(tree)
                write(tree / 'feature_list.json', dict(features=[dict(id='F-1', name='one')]))
                write(tree / 'specs/F-1-one/tasks.md', text)
                excused = dict(presence, **{MANIFEST: dict.fromkeys(('file', 'oversize', 'fifo'), 'The phases do not need it.'),
                                            MODULES: dict.fromkeys(('file', 'folder', 'oversize', 'fifo'), 'Nor the modules.')})
                case = dict(project=tree, writes=writes, args=['finished', 'specs/F-1-one/tasks.md'])
                case.update(dict(may_unsee=excused) if n else dict(decides='specs/F-1-one/tasks.md',
                                                                   expected_exit=dict(code=3, reason='a phase is complete')))
                tasks.append(case)
            count += unseen.check([PROBE], tasks, timeout=60)
        self.assertGreater(count, 80)


if __name__ == '__main__':
    unittest.main()
