"""FEAT-024 T37/38. Run the program of the tests and the original workflow CLI."""
from contextlib import redirect_stdout, redirect_stderr
import io
import os
from pathlib import Path
import random
import re
import runpy
import shutil
import subprocess as sp
import sys
import tempfile
import unittest
from unittest.mock import patch

import rs_probe
import twins
from twins import protections
from twins.gates import SOURCE
from twins.seed import document
from test_rs_proofs import project, setup
from test_rs_flow_ops import EVENT, LIST, SPEC

import optional
import workflow_cli

HERE = Path(__file__).resolve()
SEED = 24193738
ID = ['--feature-id', 'F-1']
HUMAN = [*ID, '--reviewer=Éva', '--evidence-ref', 'réf']
HOOK = [*ID, '--event', EVENT]
RECOVER = [*HOOK, '--authorized-by=A', '--evidence-ref=x']
ARGS = dict(digest=['--spec-dir', SPEC], check=[], validate=[*ID, '--target', 'blocked', '--reason=x'],
            transition=[*ID, '--target', 'blocked', '--reason=x'], approve=HUMAN,
            review=[*HUMAN, '--decision', 'approved'], recover=RECOVER)
ARGS['run-hook'] = HOOK


def build(*, example=False):
    """The real dispatcher. The extra listener caller and mutations live in this copy only."""
    global PROGRAM, LISTEN
    work, env = rs_probe._workspace()
    rs = work / 'rs'
    if not rs.exists():
        shutil.copytree(rs_probe.ROOT / 'rs', rs, ignore=shutil.ignore_patterns('target'))
        folder = rs / 'smff/examples'
        folder.mkdir(exist_ok=True)
        shutil.copyfile(HERE.with_suffix('.rs'), folder / 'listeners.rs')
        if sys.platform == 'darwin':
            env['SDKROOT'] = sp.check_output(['/usr/bin/xcrun', '--show-sdk-path'], text=True, stderr=sp.PIPE).strip()
    env.update(CARGO_PROFILE_DEV_DEBUG='0', CARGO_INCREMENTAL='0', SMFF_SOURCE=SOURCE)
    targets = ['--bin', 'smff'] + (['--example', 'listeners'] if example else [])
    result = rs_probe.invoke(rs, 'cargo', 'build', '--offline', '--locked', '-j1', '-p', 'smff', '--features',
                             'unswitched', *targets, env=env, check=False, timeout=100)
    if result.returncode:
        raise AssertionError(result.stderr.decode())
    PROGRAM = str(rs / 'target/debug/smff')
    LISTEN = str(rs / 'target/debug/examples/listeners')
    return rs / 'flow/src'


def command(name):
    return 'spec-digest' if name == 'digest' else 'workflow-' + name


def rust(root, name, *args, program=None, env=None, prefix=None):
    if prefix is None:
        prefix = ['--root', str(root)]
    result = sp.run([program or PROGRAM, command(name), *prefix, *args], env=env, cwd=root,
                    capture_output=True, timeout=15)
    return result.returncode, result.stdout, result.stderr


def python(root, name, args):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err), patch.object(sys, 'argv', ['workflow_cli.py']):
        try:
            code = workflow_cli.main(['--root', str(root), name, *args])
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue().encode(errors='surrogateescape'), err.getvalue().encode(errors='backslashreplace')


def cli():
    # Keep both initial installations identical, including the catalogue the Python imports.
    root = Path.cwd()
    setup(root)
    optional.ROOT = root
    where, name, *args = sys.argv[2:]
    if where != 'python':
        os.execv(where, [where, command(name), '--root', str(root), *args])
    sys.argv[0] = 'workflow_cli.py'
    sys.exit(workflow_cli.main(['--root', str(root), name, *args]))


def comparable(result):
    code, out, err = result
    # Older argparse splits even a single option and its metavar over
    # two lines. Compare the same words, preserving stream and exit code.
    def wrapping(text):
        if sys.version_info >= (3, 13) or not text.startswith(b'usage: '):
            return text
        return re.sub(rb'\n +', b' ', text).replace(b'optional arguments:', b'options:')
    return code, wrapping(out), wrapping(err)


class Arguments(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        setup(self.root)
        document(self.root / LIST, dict(features=[]))
        local = patch.object(optional, 'ROOT', self.root)
        local.start()
        self.addCleanup(local.stop)

    def compare(self, name, *args):
        want = python(self.root, name, args)
        got = rust(self.root, name, *args)
        if name == 'run-hook' and b'invalid choice:' in want[2]:
            want = (*want[:2], re.sub(rb", maybe you meant 'on_[a-z_]+'[?] \(choose from ", b' (choose from ', want[2]))
            # Some releases of Python, as 3.13.13, list the choices without quotes.
            want = (*want[:2], re.sub(rb'(?<=\(choose from )on_[a-z_, ]+', lambda all: re.sub(rb'\w+', rb"'\g<0>'", all[0]), want[2]))
        self.assertEqual(comparable(got), comparable(want), (name, args, got, want))

    def test_r2_each_command(self):
        for name, valid in ARGS.items():
            for extra in [[], valid, ['--help'], ['-h'], ['--he'], ['--help=x'], ['--bad', '-f'], ['--root'],
                          ['--root=elsewhere'], ['--r'], ['--ro', '-bad'], ['--root', 'x'], ['--', '--help'],
                          ['--help', '--root'], ['--unknown=\udcff'], ['--r=x'], ['--re'], ['--rev=x']]:
                with self.subTest(name=name, args=extra):
                    self.compare(name, *extra)
            for i, word in enumerate(valid):
                with self.subTest(name=name, remove=word):
                    self.compare(name, *valid[:i], *valid[i+1:])
            if name != 'digest':
                self.compare(name, *valid, '--root', 'overridden')
        for s in ['five', '', '١_٢', '-3', '+４', ' -2 ', '1_2_3', '4__3', '2_', '4.3', '0x3', '-.9', '\udc91', '1'*4301]:
            self.compare('approve', *HUMAN, '--pull=' + s)
        for s in ['-x', '-.9', '-2', '-', '---', 'a " b', '\udcff', 'ñ', '--', '--opt=value', '--he', 'a\nb']:
            self.compare('validate', '--fea', s, '--t=pending')
            self.compare('review', '--only=' + s)
            if s != '--' or sys.version_info >= (3, 13):  # an older argparse takes that value away
                self.compare('run-hook', '--ev=' + s)
        for s in ['on_review_starr', 'on_review', 'on_check', 'on_implementation']:
            self.compare('run-hook', '--event', s)
        self.compare('validate', '--feature-id=first', '--target=done', '--feature-id=last', '--target=blocked')

    def test_r2_usage_width(self):
        for width in ('40', '50', '64', '100', '120'):
            with self.subTest(width=width), patch.dict(os.environ, COLUMNS=width):
                for name in ARGS:
                    self.compare(name, '--help')
                self.compare('check', '--bad')
                self.compare('check', '--root')

    def test_r2_r5_root(self):
        # Some filesystems reject raw bytes in a directory name.
        other = self.root / 'another project'
        if sys.platform != 'darwin':
            other = self.root / os.fsdecode(b'another-\xff')
        setup(other)
        args = ARGS['validate']
        for before in [['--root', str(other)], ['--root=' + str(other)]]:
            self.assertEqual(rust(self.root, 'validate', *args, prefix=before), python(other, 'validate', args))
        for after in [['--root', str(other)], ['--root=.'], ['--ro', '-1'], ['--root']]:
            self.compare('validate', *args, *after)
            self.compare('check', *after)
        self.assertEqual(rust(self.root, 'check', prefix=[]), python(self.root, 'check', []))

    def test_r2_random_argv(self):
        rng = random.Random(SEED)
        tokens = ['--', '-h', '--h', '--bad', '--r', '--re', '--rev', '--reason=-abc', '--ro', '--root', '--root=.',
                  '--only', '--only=y', '--decision', '--fea', '--feature-id=foo', '--target', '--event', '--pull',
                  '--help=x', '--hel', '-', '-2', '-x', 'one', 'a b', '-x y', '', 'Éva', '\udcff', 'x=2', '--=x']
        # Before 3.13 a later ambiguity pre-empts even --help. Test those
        # options singly above and keep the mixed cases free of that conflict.
        if sys.version_info < (3, 13):
            tokens = [x for x in tokens if x not in ('--=x', '--r', '--re', '--rev')]
        for n in range(420):
            name = rng.choice(list(ARGS))
            args = list(ARGS[name])
            for _ in range(rng.randint(1, 6)):
                i = rng.randrange(1+len(args))
                if i < len(args) and rng.randrange(3) == 0:
                    args.pop(i)
                else:
                    args.insert(i, rng.choice(tokens + ARGS[name]))
            with self.subTest(seed=SEED, n=n):
                self.compare(name, *args)


class Lists(unittest.TestCase):
    def test_r2_r3_r7_twins(self):
        cases = []
        def case(world, op, args=None, failure='', code=1, **more):
            row = dict(name=f'{world}-{op}-{len(cases)}', project=world, args=[op, *(ARGS[op] if args is None else args)],
                       kind='normal', **more)
            if failure:
                row.update(kind='hostile' if code == 2 or 'env' in more else 'broken', expected_exit=dict(code=code, reason=failure))
            cases.append(row)

        case('runs', 'transition')
        case('pending', 'transition')
        case('spec_ready', 'validate')
        case('spec_ready', 'digest')
        case('spec_ready', 'approve')
        case('spec_ready', 'approve', HUMAN+['--spec-digest='], 'not the text read')
        case('spec_ready', 'approve', failure='order', env=dict(SMFF_ORDER='o'))
        case('review-stale', 'review', HUMAN+['--decision=waived', '--reason=small'], 'order', env=dict(SMFF_ORDER='o'))
        case('review-stale', 'review', HUMAN+['--decision=other'], 'decision')
        case('review-stale', 'review', normalize=[dict(field='file:project/progress/proofs/one.json',
             value='moment', after='"at": "', reason='The reviewer records the current UTC second.')])
        case('in_progress', 'check')
        case('in_progress', 'transition', ID+['--target=in_progress'])
        case('blocked', 'transition', ID+['--target=in_progress'])
        case('done', 'transition', ID+['--target=in_progress', '--reason=more'])
        for world in ['spec-edited', 'tasks-edited']:
            case(world, 'validate', ID+['--target=in_progress'], world)
        case('journal', 'validate', failure='unfinished')
        case('hook-cut', 'run-hook', failure='unrecovered')
        case('hook-cut', 'recover')
        case('hook-fail', 'run-hook', failure='required')
        case('hook-mark', 'run-hook')
        case('in_progress', 'validate', ['--feature-id=\udcff', '--target'], 'missing value', 2)
        for world in ['merged', 'fast-forward', 'squashed', 'rebased', 'resolved', 'review-stale']:
            case(world, 'transition', ID+['--target=done'], world if world in ('resolved', 'review-stale') else '')
        prefix = [sys.executable, '-B', str(HERE), '--cli']
        twins.check(dict(command='workflow_cli', cases=cases, git=True), python=prefix+['python'], rust=prefix+[PROGRAM])
        for name, trial in protections.TRIALS.items():
            if trial.gate == 'workflow':
                with self.subTest(name=name), project(trial.project) as world:
                    protections.ask(world, trial, prefix+[PROGRAM])


if __name__ == '__main__':
    if sys.argv[1:2] == ['--cli']:
        cli()
    sys.modules['test_rs_flow'] = sys.modules[__name__]
    if sys.argv[1:2] in (['--old'], ['--mutations']):
        runpy.run_path(str(HERE.with_suffix('.' + sys.argv.pop(1)[2:] + '.py')), run_name='__main__')
    else:
        build(example=True)
        Safety = runpy.run_path(str(HERE.with_suffix('.safety.py')))['Safety']
        Corrections = runpy.run_path(str(HERE.with_suffix('.review.py')))['Corrections']
        unittest.main()
