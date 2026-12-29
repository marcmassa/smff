"""FEAT-024 T25, T26. Real plans, including the phase worker. No timing inference about order."""
from contextlib import redirect_stdout, redirect_stderr
import io
import json
import random
import re
import os
from pathlib import Path
import select
import sys
import time
import unittest
from unittest.mock import patch

import test_rs_checks_phase as phase
import test_rs_checks_quality as quality
import twins
from test_full_and_affected import FAKE_CARGO
from test_rs_checks_quality import NESTED, setup, write
from twins import observe, projects, protections

HERE = Path(__file__).resolve()
SIDE = [sys.executable, '-B', str(HERE.with_suffix('.driver.py'))]
TIMES = '.harness/check-times.json'
PLAN = dict(check_plan=dict(enabled=True))
SCOPED = dict(paths=['src'])
PROTECTIONS = ('needs', 'required', 'optional', 'fresh', 'broken', 'plan-forget', 'plan-optional-forget')


def build(rs, env, *extra):
    global GATE
    done = phase.rs_probe.invoke(rs, 'cargo', 'build', '--offline', '--locked', '-j1', '-p', 'smff', '--features',
                                 'unswitched', '--bins', *extra, env=env, check=False, timeout=110)
    if done.returncode:
        raise AssertionError(done.stderr.decode())
    exe = str(rs / 'target/debug/smff')
    quality.GATE = GATE = [exe, 'project-checks', '--root', '.']
    phase.GATE = [exe, 'phase-checks', '--root', '.']
    phase.PROBE = exe


def setUpModule():
    build(*phase.checkout())


def check(name, *cmd, **opts):
    return dict(id=name, command=list(cmd) or ['true'], **opts)


def shell(name, body, **opts):
    return check(name, 'sh', '-ec', body, **opts)


def protection(key):
    trial = protections.TRIALS[key]
    with projects.temporary(trial.project) as world:
        _, code, out, err = observe.run(world, [*SIDE, GATE[0], 'run', *trial.args], case=trial.case(), timeout=12)
        return (code, protections.effect(world, trial.effect)), trial.contains.encode() in out + err, (out, err)


def twin(name, kind, results, *args, stage='run', code=0, heavy=None, project=None):
    """Match each number once, including in the records. Never hide a status or a memory estimate."""
    case = dict(name=name, project=project or name, kind=kind, args=[stage, *args], env=dict(NESTED, HARNESS_CHECK_SERIAL='1'))
    if code:
        case['expected_exit'] = dict(code=code, reason='The fixture plants this refusal or required failure.')
    rules = case['normalize'] = []

    def elapsed(after, before=' s', field='stderr' if stage.startswith('phase') else 'stdout'):
        rules.append(dict(field=field, value='seconds', after=after, before=before, reason='Elapsed time is measured locally.'))
    if results is None:
        return case
    for item, status in results:
        if not stage.startswith('phase') or status.startswith('FAIL'):
            elapsed(f'[{status.split()[0]}] {item} ({status.split()[1]}): exit {status.split()[2]} (')
        elapsed(f'"{item}": {{\n  "seconds": ', '', 'file:project/' + TIMES)
    elapsed('time of the checks: ')
    if name != 'stack':
        elapsed('light stage ')
    if heavy:
        elapsed('heavy stage ')
    elapsed('add up to ')
    return case


class Case(phase.Case):
    def plan(self, *rows, **settings):
        setup(self.root, *rows, **PLAN, **settings)

    def project(self, *args, **kwargs):
        return self.call(*args, prefix=GATE, **kwargs).stdout

    def times(self):
        return json.loads((self.root / TIMES).read_bytes())

    def wait(self, fd, n=1):
        self.assertTrue(select.select([fd], [], [], 8)[0], 'barrier missing')
        return os.read(fd, n)

    def free(self):
        quality.Quality.unlocked(self)


class Runs(Case):
    def test_r2_r3_r8_twins(self):
        ok, fail, optional = 'PASS required 0', 'FAIL required 1', 'FAIL optional 1'
        parts = [('setup', ok), ('split 1/2', ok), ('split 2/2', ok)]
        for unit, cases in [
            ('check_pace', [
                twin('parts', 'normal', parts, '--group', 'suite'),
                twin('runs', 'normal', [('text', ok)], stage='scope'),
                twin('absent group', 'broken', None, '--group', 'none', project='parts', code=1),
                twin('failed-need', 'broken', [('need', optional)], code=1),
                twin('required-light', 'broken', [('light', fail)], code=1),
                twin('optional-light', 'normal', [('light', optional), ('heavy', ok)], heavy=True),
                twin('plan-full', 'normal', [('check', ok)], '--full'),
                twin('plan-failure', 'hostile', [('check', fail)], '--full', code=1),
                twin('plan-optional-failure', 'normal', [('check', optional)], '--full'),
                twin('broken-worker', 'broken', [], code=1),
                twin('stack', 'normal', [('consumer', ok)], heavy=True),
                twin('duplicate', 'hostile', None, code=1),
            ]),
            ('check_work', [
                twin('parts', 'normal', parts, stage='phase'),
                twin('checks', 'broken', [('first', ok), ('second', ok), ('fails', fail)], stage='phase', code=2),
                twin('no-checks', 'normal', None, stage='phase'),
                twin('runs', 'normal', [('text', ok)], stage='phase-scope'),
                twin('bad-check', 'hostile', None, stage='phase', code=2),
            ]),
        ]:
            with self.subTest(unit=unit):
                twins.check(dict(command=unit, cases=cases, git=True), python=[*SIDE, 'python'], rust=[*SIDE, GATE[0]], timeout=12)

    def test_r2_r8_protections(self):
        for key in PROTECTIONS:
            with self.subTest(key=key):
                answer, seen, diag = protection(key)
                self.assertEqual((answer, seen), (protections.TRIALS[key].expected, True), diag)

    def test_r2_r8_required_parts_and_skips(self):
        self.make()
        self.plan(check('unit', 'false', '{part}', parts=2, required=False, when=['phase']),
                  check('next', needs=['unit'], when=['phase']), check('later', needs=['next'], when=['phase']),
                  check('light', 'false', required=False, **SCOPED), check('big', heavy=True, when=['phase']))
        result = self.json(code=2, HARNESS_CHECK_SERIAL='1')
        self.assertEqual(result['failed_checks'], ['unit', 'next', 'later'])
        said = '\n'.join(result['findings'])
        for line in ['unit 1/2 (required)', 'unit 2/2 (required)', 'light (optional)', 'not run, it needs unit 1/2',
                     'not run, it needs next', '[SKIP] big: not run, the light stage failed', 'heavy stage not run']:
            self.assertIn(line, said)
        self.plan(check('light', 'false', required=False, **SCOPED))
        self.assertEqual(self.json()['failed_checks'], [])

    def test_r2_r6_installation_judges_worktree_and_selector(self):
        tree = self.topic(check('test', 'true', '{owners:cargo}', when=['phase']),
                          shell('local', 'pwd >> ran', **SCOPED), **PLAN)
        args = ['--workdir', '../topic']
        self.json(*args)
        self.json(*args)
        self.assertEqual((tree / 'ran').read_text().splitlines(), [str(tree)])
        self.assertEqual(set(self.kept(tree)), {'local', 'test#base'})
        self.assertFalse(self.cache.exists())
        self.plan(shell('bad', 'echo bad > "$HOME/../project/.agents/program/source"', **SCOPED))
        self.assertIn('source', self.call(*args, code=2).stderr)
        self.assertNotIn('bad', self.kept(tree))

    def test_r2_r7_full_and_fresh_groups(self):
        self.make()
        cmd = shell('same', 'echo ran >> log; test ! -f fail', group='api', **SCOPED)
        setup(self.root, cmd)
        self.project()
        write(self.root / 'fail')
        self.assertIn('unchanged', self.project('--full'))
        self.plan(cmd)
        self.assertIn('unchanged', self.project())
        self.assertIn('exit 1', self.project('--full', code=1))
        self.assertEqual(self.kept(self.root), {})
        (self.root / 'fail').unlink()
        dep = check('setup', **SCOPED)
        part = check('p', 'true', '{part}', parts=3, needs=['setup'], group='web', **SCOPED)
        self.plan(cmd, dep, part)
        self.project('--full')
        times = self.times()
        names = {'p 1/3', 'p 2/3', 'p 3/3', 'same', 'setup'}
        self.assertEqual(set(times), names)
        self.assertEqual(set(self.kept(self.root)), names)
        self.assertEqual(self.project().count('inputs unchanged'), 5)
        self.assertEqual(self.times(), times)
        self.assertEqual(self.project('--group', 'web', '--fresh').count('exit 0'), 4)
        self.assertEqual(set(self.kept(self.root)), names)
        self.plan(cmd, dict(dep, command=['false']), part)
        self.project('--group', 'web', '--fresh', code=1)
        self.assertEqual(set(self.kept(self.root)), {'same'})

    def test_r2_r7_two_runs_keep_changes_without_resurrection(self):
        self.make()
        here, release = [phase.fifo(self, path) for path in ('here', 'go')]
        self.plan(check('old', group='old', **SCOPED))
        self.project()
        self.plan(check('old', group='first', **SCOPED),
                  shell('a', 'printf + > here; read line < go', group='first', needs=['old'], **SCOPED),
                  check('b', group='second', **SCOPED))
        job = self.spawn([*GATE, '--group', 'first'])
        try:
            self.wait(here)
            self.free()
            self.project('--group', 'second')
            self.plan(check('old', 'false', **SCOPED))
            self.project('--full', code=1)
            self.assertEqual(set(self.kept(self.root)), {'b'})
        finally:
            os.write(release, b'go\n')
            log = job.communicate(timeout=10)
        self.assertEqual(job.returncode, 0, log)
        self.assertEqual(set(self.kept(self.root)), {'a', 'b'})
        self.assertEqual(set(self.times()), {'a', 'b', 'old'})

    def test_r2_r7_selection_blocks_only_planner(self):
        for key in 'ab':
            with self.subTest(evicted=key):
                self.blocked(key)

    def blocked(self, key):
        self.make('normal')
        write(self.root / '.gitignore', '/.harness/\n')
        write(self.root / 'crates/a/lib.rs')
        write(self.world / 'tools/cargo', FAKE_CARGO.replace("    def package", """
    if (root.parent / 'hold').exists():
        (root / 'ready').write_text('+')
        (root / 'go').open().readline()
    def package"""), 0o755)
        self.env.update(PATH=str(self.world / 'tools')+':'+self.env['PATH'], HARNESS_CHECK_CORES='2')
        ready, go = [phase.fifo(self, x) for x in ('ready', 'go')]
        selected = check('a', 'true', '{owners:cargo}', '--bin', 'c', paths=['crates/**'])
        self.plan(selected, check('b', **SCOPED))
        self.project()
        before = self.kept(self.root)
        self.assertIn('a#base', before)
        write(self.root / 'crates/a/lib.rs', 'change')
        write(self.world / 'hold')
        self.plan(selected, shell('after', 'touch later'))
        job = self.spawn(GATE)
        try:
            self.wait(ready)
            self.free()
            self.assertFalse((self.root / 'later').exists())
            self.assertEqual(self.kept(self.root), before)
            self.plan(check(key, 'false', **SCOPED))
            self.assertIn(f'[FAIL] {key} (required): exit 1', self.project('--full', code=1))
            self.assertNotIn(key, self.kept(self.root))
        finally:
            os.write(go, b'+\n')
            out, err = job.communicate(timeout=12)
        self.assertEqual(job.returncode, 0, (out, err))
        self.assertIn(b'[PASS] a (required): no package it covers changed', out)
        after = self.kept(self.root)
        if key == 'a':
            self.assertEqual(after, {'b': before['b']})
        else:
            self.assertEqual(set(after), {'a', 'a#base'})
            self.assertNotEqual(after['a'], before['a'])
        self.assertTrue((self.root / 'later').exists())

    def test_r2_r4_times_memory_and_shares(self):
        self.make()
        self.plan(*[shell(n, 'echo "$HARNESS_CHECK_CORES_SHARE $CARGO_BUILD_JOBS $RUST_TEST_THREADS" > '+n,
                          cores=3) for n in ('a', 'b')])
        write(self.root / TIMES, {'b': dict(seconds=3.0, mib=600, other='saved')})
        out = self.project(HARNESS_CHECK_SERIAL='1', HARNESS_CHECK_CORES='2', CARGO_BUILD_JOBS='8', HARNESS_CHECK_WAITED='1.5')
        self.assertIn('before them, 1.5 s waiting', out)
        self.assertLess(out.index('[PASS] b'), out.index('[PASS] a'))
        self.assertEqual((self.root / 'a').read_text(), '2 8 2\n')
        times = self.times()
        self.assertEqual((times['b']['mib'], times['b']['other']), (600, 'saved'))
        self.assertEqual(set(times['a']), {'seconds'})
        for data in ('{', '[]'):
            write(self.root / TIMES, data)
            self.assertIn('[PASS] a', self.project())

    def test_r2_r8_parallel_stack_and_whole_logs(self):
        self.make()
        first, db, plain = [phase.fifo(self, name) for name in ('started', 'go-db', 'go-plain')]
        stack = dict(id='db', up=['sh', '-ec', 'read line < synced; echo URL=ready; echo up >> stack'],
                     down=['sh', '-ec', 'echo down >> stack'])
        phase.fifo(self, 'synced')
        def noisy(name, **more):
            before = 'test "$URL" = ready' if more else 'echo hi > synced'
            return shell(name, before+f'; printf + > started; read line < go-{name}; i=0; while [ $i -lt 2000 ]; do echo '
                         +name+'$i; i=$((i+1)); done; exit 4', heavy=True, **more)
        self.plan(noisy('db', stack='db'), noisy('plain'), test_stacks=[stack])
        job = self.spawn([*GATE, '--log-dir', 'logs'])
        try:
            self.wait(first)
            self.wait(first)
            self.free()
        finally:
            os.write(db, b'1\n')
            os.write(plain, b'2\n')
            out, err = job.communicate(timeout=10)
        self.assertEqual(job.returncode, 1, (out[-300:], err))
        for name in ('db', 'plain'):
            whole = ''.join(f'{name}{i}\n' for i in range(2000))
            self.assertEqual((self.root / 'logs' / (name+'.log')).read_text(), whole)
            self.assertRegex(out.decode(), rf'\[FAIL\] {name} \(required\): exit 4 \([\d.]+ s\)\n'+whole[-6000:]+'\\[INFO\\]')
        self.assertEqual((self.root / 'stack').read_text(), 'up\ndown\n')

    def test_r2_r8_unknown_memory_costs_exactly_a_quarter(self):
        self.make()
        here, go = [phase.fifo(self, name) for name in ('here', 'go')]
        # One unknown can start beside 192 of 256 MiB, but not beside 193.
        self.plan(shell('unknown', 'printf u > here; read line < go'),
                  shell('large', 'printf l > here'), shell('fits', 'printf f > here'))
        write(self.root / TIMES, {'large': dict(mib=193), 'fits': dict(mib=192)})
        self.env.update(HARNESS_CHECK_RSS_MIB='256', HARNESS_CHECK_CORES='2')
        job = self.spawn(GATE)
        try:
            self.assertEqual({self.wait(here), self.wait(here)}, {b'u', b'f'})
        finally:
            os.write(go, b'+\n')
            log = job.communicate(timeout=10)
        self.assertEqual(job.returncode, 0, log)
        self.assertEqual(self.wait(here), b'l')

    def test_r2_r4_selector_fallback_and_full(self):
        self.make('normal')
        write(self.root / '.gitignore', '/.harness/\n')
        selected = check('tests', 'true', '{affected:cargo}', paths=['*.txt'])
        self.plan(selected)
        self.assertNotIn('[WARN]', self.project())
        self.plan(dict(selected, command=['true', 'other', '{affected:cargo}']))
        self.assertIn('command changed since the saved base', self.project())
        self.assertNotIn('[WARN]', self.project('--full'))
        self.plan(check('oops', 'true', '{affected:cargo}', '{owners:cargo}'), check('fine'))
        out = self.project(code=1)
        self.assertIn('ValueError: a check command may name one package selector', out)
        self.assertIn('[PASS] fine', out)

    def test_r2_failed_discovery_blocks_only_heavy(self):
        self.make()
        write(self.root / 'bad.py', 'def broken(:')
        self.plan(check('light'), check('large', 'touch', 'wrong', heavy=True))
        out = self.project(code=1)
        self.assertIn('[PASS] light', out)
        self.assertIn('[SKIP] large: not run, the light stage failed', out)
        self.assertFalse((self.root / 'wrong').exists())

    def test_r2_twenty_checks(self):
        self.make()
        self.plan(*[check(str(n)) for n in range(20)])
        for label, args in [('Python', [sys.executable, '-B', phase.ROOT/'.agents/lib/quality.py', '--root', '.']), ('Rust', GATE)]:
            start = time.monotonic()
            out = self.call('--mode', 'go', prefix=args).stdout
            print(f'20 true, nested, {label} {time.monotonic()-start:.3f}s', flush=True)
            self.assertEqual(out.count('[PASS]'), 20)
            (self.root / TIMES).unlink()
            self.cache.unlink()


SEED = 24132526


def without_time(lines):
    return re.sub(r'\b[0-9]+\.[0-9] s\b', '<time> s', lines)


class Oracle(Case):
    def test_r2_random_plans(self):
        self.make()
        rng = random.Random(SEED)
        self.env.update(HARNESS_CHECK_SERIAL='1')
        times = self.root / TIMES
        with patch.dict(os.environ, self.env, clear=True), patch('os.nice'):
            for index in range(224):
                rows = []
                for i in range(rng.randint(2, 6)):
                    parts = rng.choice([None, None, None, 2, 3])
                    cmd = rng.choice([['true'], ['true'], ['false'], ['./missing'], ['sh', '-c', 'echo bad; exit 7']])
                    if parts:
                        cmd = ['sh', '-c', 'test "$0" != 2', '{part}', '{parts}']
                    row = check(str(i), *cmd, heavy=rng.choice([True, False]), group=rng.choice(['x', 'y']),
                                required=rng.choice([True, False]), cores=rng.randint(1, 4))
                    if (index+i) % 8 == 0:
                        row.update(SCOPED)
                    if parts:
                        row.update(parts=parts)
                    if not i or not rng.randrange(4):
                        row['when'] = rng.choice([['phase', 'delivery'], ['delivery'], ['full']])
                    needs = [c['id'] for c in rows if row.get('when') == c.get('when') and row['heavy'] == c['heavy']]
                    if needs:
                        row['needs'] = rng.sample(needs, rng.randint(0, len(needs)))
                    rows.append(row)
                self.plan(*rows)
                args = ['--mode', 'go'] + rng.choice([[], ['--full'], ['--fresh'], ['--group', 'x'], ['--group', 'y', '--full']])
                old = {str(n): dict(seconds=rng.randrange(1, 50), mib=700) for n in range(2)}
                def reset():
                    self.cache.unlink(missing_ok=True)
                    write(times, old)
                def records():
                    values = self.times()
                    for val in values.values():
                        self.assertGreaterEqual(val.pop('seconds'), 0)
                    return (self.cache.read_bytes() if self.cache.exists() else None, values)
                reset()
                out, err = io.StringIO(), io.StringIO()
                with redirect_stdout(out), redirect_stderr(err):
                    code = quality.quality.main(['--root', str(self.root), *args])
                expected = without_time(out.getvalue()), err.getvalue(), records()
                reset()
                with self.subTest(seed=SEED, index=index, rows=rows, args=args):
                    rust = self.call(*args, prefix=GATE, code=code)
                    self.assertEqual((without_time(rust.stdout), rust.stderr, records()), expected)


if __name__ == '__main__':
    unittest.main()
