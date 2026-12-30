"""R4, R7, R8. Turn, session, journal and cancellation, then independent breaks in a private copy."""
from contextlib import ExitStack, contextmanager
import importlib.util
import json
import os
from pathlib import Path
import shutil
import signal
import stat
import subprocess as sp
import sys
import tempfile
import unittest
from unittest.mock import patch

import test_rs_pace_run as suite
from test_rs_pace_run import phase, check, shell, write, SCOPED
from test_rs_pace_groups import identities
from twins import protections
import check_resources

FIXTURE = str(suite.HERE.with_suffix('.fixture'))
PY = sys.executable
PHASE = dict(when=['phase'])
spec = importlib.util.spec_from_file_location('corrections', suite.HERE.with_suffix('.corrections.py'))
corrections = importlib.util.module_from_spec(spec)
spec.loader.exec_module(corrections)
# Faults in the private copy never alter process ownership or signal delivery.
INJECT = [
    ('run', 'Ok(plan.passed(&self.ended) && self.valid)', '''
        if env::var("FAULT").as_deref() == Ok("missing") { self.ended.clear(); }
        Ok(plan.passed(&self.ended) && self.valid)'''),
    ('run', 'let _ = done.send(item);', '''
        if item.name == "early" {
            match env::var("FAULT").as_deref() {
                Ok("worker") => panic!("worker failed"),
                Ok("closed") => return (ready, answer),
                _ => (),
            }
        }
        let _ = done.send(item);'''),
    ('run', 'let mut kept = Cache::new();', '''
        if env::var("FAULT").as_deref() == Ok("planner") { panic!("planner failed"); }
        let mut kept = Cache::new();'''),
    ('work', 'write(List(vec![Bool(passed)]))?;', '''
        match env::var("FAULT").as_deref() {
            Ok("partial") => {out.write_all(b"[tr")?; return Ok(0);}
            Ok("no-end") => return Ok(0),
            Ok("limit") => return Ok(125),
            Ok("signal") => return Ok(143),
            _ => (),
        }
        write(List(vec![Bool(passed)]))?;'''),
    ('work', 'write(encode(outcome))', '''{
        if env::var("FAULT").as_deref() == Ok("omit") && matches!(&outcome,Outcome::Check{..}) {
            Ok(())
        } else { write(encode(outcome)) }
    }'''),
    ('work', 'read(&said, code, pending, tell)', '''{
        let answer = read(&said, code, pending, tell);
        if env::var_os("FAULT").is_some() { eprintln!("phase answer {answer:?}"); }
        answer
    }'''),
]


def change(name, old, new):
    source = RS / 'pace/src' / (name+'.rs')
    original = source.read_text()
    if original.count(old) != 1:
        raise AssertionError('stale break '+old)
    source.write_text(original.replace(old, new))
    return source, original


def setUpModule():
    global RS, ENV
    RS, ENV = phase.checkout()
    for fault in INJECT + corrections.INJECT:
        change(*fault)
    write(RS/'pace/examples/repeat.rs', suite.HERE.with_suffix('.repeat.rs').read_text())
    suite.build(RS, ENV, '-p', 'pace', '--example', 'repeat')
    # Keep the original binary for the next control instead of rebuilding it
    # after each break. Each mutant still starts from the original sources.
    shutil.copy2(suite.GATE[0], RS/'control')
    Worker.repeat = str(RS/'target/debug/examples/repeat')


class Project(corrections.Project):
    pass


class Worker(corrections.Review, suite.Case):
    def setUp(self):
        self.make()
        self.tmp = self.world/'tmp'
        self.tools = self.world/'tools'
        # Use the same live-lease fixture as the check actors. The sampler
        # reports actual groups, including a real process in another session.
        write(self.tools/'ps', f'#!{PY} -B\n'+Path(FIXTURE).read_text(), 0o755)
        self.env.pop('HARNESS_CHECK_SESSION')
        self.env.update(PATH=str(self.tools)+':'+self.env['PATH'], HARNESS_CHECK_WAIT_SECONDS='1',
                        HARNESS_CHECK_RSS_MIB='64', HARNESS_CHECK_POOL='verify')
        self.events, self.go, self.seen = [phase.fifo(self, path) for path in ('events', 'go', 'seen')]
        self.stack.callback(identities, self.root, kill=True)

    def private(self):
        folder, = self.tmp.glob('harness-phase-*')
        self.assertEqual(stat.S_IMODE(folder.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE((folder/'said').stat().st_mode), 0o600)
        return folder/'said'

    def clean(self):
        self.assertFalse(identities(self.root))
        self.assertEqual(list(self.tmp.glob('harness-phase-*')), [])
        self.assertEqual(list(self.tmp.glob('harness-checks-*/groups-*')), [])

    @contextmanager
    def slots(self, n):
        with patch.dict(os.environ, self.env, clear=True), patch.object(tempfile, 'gettempdir', return_value=str(self.tmp)):
            with check_resources.slot():
                if n == 1:
                    yield
                else:
                    with check_resources.slot():
                        yield

    def test_r2_r7_empty_shared_busy_and_nested(self):
        self.plan(check('open'))
        self.assertEqual(self.call(HARNESS_CHECK_CORES='invalid').stderr, '')
        self.assertEqual(list(self.tmp.glob('harness-*')), [])
        self.plan(shell('unit', 'echo "$HARNESS_CHECK_SESSION" > ran', **PHASE))
        with self.slots(2):
            self.assertIn('no free checks slot', self.call(code=2).stderr)
            self.assertFalse((self.root/'ran').exists())
            self.call(HARNESS_CHECK_SESSION='outer')
            self.assertEqual((self.root/'ran').read_text(), 'outer\n')
        with self.slots(1):
            self.assertIn('waiting for the turn', self.call().stderr)
            self.assertTrue((self.root/'ran').read_text().strip().isdigit())
        self.clean()

    def test_r4_r8_truncated_limit_signal_and_missing_outcome(self):
        self.plan(check('before', 'false', required=False, **SCOPED))
        for fault in ('partial', 'no-end', 'limit', 'signal', 'omit'):
            with self.subTest(fault=fault):
                got = self.call('--json', code=143 if fault == 'signal' else 2, FAULT=fault, HARNESS_CHECK_SESSION='outer')
                if fault == 'signal':
                    self.assertEqual(got.stdout, '')
                else:
                    if fault != 'omit':
                        self.assertIn('[FAIL] before (optional)', got.stdout)
                    expected = 'Ok(false)' if fault == 'limit' else 'Err('
                    self.assertIn('phase answer '+expected, got.stderr)
                self.clean()

    def test_r8_private_phase_stop_and_session(self):
        self.plan(check('quick', **SCOPED), check('wait', PY, FIXTURE, 'wait', needs=['quick'], **SCOPED),
                  hooks=[dict(event='on_phase_complete')])
        self.hook('touch ran')
        job = self.spawn([*phase.GATE, '--json'])
        try:
            self.wait(self.events)
            self.assertIn(b'quick', self.private().read_bytes())
            sid, planner, pgid, checkpid, owner = map(int, (self.root/'session').read_text().split())
            self.assertEqual((sid, pgid, owner), (planner, checkpid, job.pid))
            self.assertNotEqual(sid, pgid)
            self.assertEqual(set(self.kept(self.root)), {'quick'})
            job.send_signal(signal.SIGINT)
            out, err = job.communicate(timeout=10)
            self.assertEqual((job.returncode, out), (130, b''), err)
            self.assertFalse((self.root/'ran').exists())
            self.assertEqual(set(self.times()), {'quick'})
            self.clean()
        finally:
            os.write(self.go, b'+')

    def test_r8_phase_over_memory_reports_earlier_failure(self):
        self.plan(check('bad', 'false', **PHASE), check('large', PY, FIXTURE, 'large', **SCOPED))
        self.env.update(HARNESS_CHECK_SERIAL='1')
        result = self.call('--json', code=2, FAULT='show')
        self.assertIn('phase answer Ok(false)', result.stderr)
        self.assertIn('group RSS', result.stderr)
        self.assertEqual(json.loads(result.stdout)['failed_checks'], ['bad'])
        self.assertNotIn('large', self.kept(self.root))
        self.clean()

    def test_r4_cut_supervisor_reports_earlier_failure(self):
        self.plan(check('bad', 'false', **PHASE), check('wait', PY, FIXTURE, 'wait', **SCOPED))
        said = self.call('--json', code=2, HARNESS_CHECK_SERIAL='1', MODE='cut-owner')
        report = json.loads(said.stdout)
        self.assertIn('ps: incomplete process list', '\n'.join(report['findings']))
        self.assertEqual(report['failed_checks'], ['bad'])
        self.clean()

    def test_r8_leftover(self):
        self.plan(check('leave', PY, FIXTURE, 'leave', **SCOPED))
        self.call()
        self.assertTrue(list(self.root.glob('*.child.live')))
        self.assertIn('leave', self.kept(self.root))
        self.clean()

    def test_r8_session_boundary(self):
        # Both child processes lead their own group. Change only the real
        # session at birth, never the evidence used to signal a process.
        for child in ('owned', 'foreign'):
            self.plan(check(child, PY, FIXTURE, 'leave', **SCOPED))
            self.call(CHILD=child)
            live = identities(self.root)
            self.assertEqual(len(live), int(child == 'foreign'), live)
            if live:
                pid, = live
                self.assertEqual(os.getsid(pid), pid)
                os.write(self.go, b'+')
                self.assertEqual(self.wait(self.events), b'+')
            self.clean()

    def test_r8_foreign_session_and_measured_peak(self):
        self.plan(check('watch', PY, FIXTURE, 'watch', **SCOPED))
        with sp.Popen([PY, FIXTURE, 'other'], cwd=self.root, start_new_session=True,
                      stdin=sp.PIPE, stdout=sp.PIPE) as foreign:
            try:
                self.assertEqual(foreign.stdout.readline(), b'ready\n')
                job = self.spawn(phase.GATE)
                self.wait(self.events)
                self.assertEqual({self.wait(self.seen), self.wait(self.seen)}, {b"s", b"p"})
                # The same oversized sample as the limit test is foreign this time.
                self.assertIsNone(job.poll())
                os.write(self.go, b'+')
                out, err = job.communicate(timeout=9)
                self.assertEqual(job.returncode, 0, (out, err))
                self.assertIsNone(foreign.poll())
                self.assertEqual(self.times()['watch']['mib'], 6)
            finally:
                foreign.communicate(b'+\n', timeout=3)
        self.clean()

    def test_r4_r8_bad_ps_after_success(self):
        for required in (True, False):
            self.plan(shell('short', 'sleep 1.5; touch complete', required=required, **SCOPED))
            said = self.call(code=2, MODE='cut')
            self.assertIn('ps: incomplete process list', said.stderr)
            self.assertNotIn('short', self.kept(self.root))
            (self.root/'complete').unlink()
            self.clean()

    def test_r8_planner_worker_and_channel_breaks(self):
        for fault in ('planner', 'worker', 'closed'):
            with self.subTest(fault=fault):
                down = self.root/'down'
                down.unlink(missing_ok=True)
                stack = dict(id='db', up=['true'], down=[PY, FIXTURE, 'down'])
                self.plan(check('wait', PY, FIXTURE, 'wait', stack='db', heavy=False, **SCOPED),
                          shell('early', 'dd bs=1 count=1 < events >/dev/null 2>&1', required=False, **SCOPED),
                          test_stacks=[stack])
                self.env['FAULT'] = fault
                job = self.spawn(phase.GATE)
                try:
                    out, err = job.communicate(timeout=12)
                    self.assertNotEqual(job.returncode, 0, (out, err))
                    self.assertTrue(down.exists(), err)
                    self.assertFalse(self.cache.exists() and self.kept(self.root))
                    self.clean()
                finally:
                    if job.poll() is None:
                        os.write(self.go, b'+')


# Change decisions and results in a private build. No mutation touches process ownership.
MUTATIONS = [
    ('needs', 'plan', 'uses, needs.clone(), false', 'uses, vec![], false'),
    ('needs', 'plan', 'ended.get(&item.name) == Some(&Status::Passed)',
     'matches!(ended.get(&item.name), Some(Status::Passed | Status::NotRun))'),
    ('required', 'plan', 'if !passed(light, &ended)', 'if false'),
    ('optional', 'plan', 'if !passed(light, &ended)', 'if light.iter().any(|i| ended.get(&i.name) != Some(&Status::Passed))'),
    ('fresh', 'run', 'reuse: !whole,', 'reuse: true,'),
    ('broken', 'run', 'Ok(Result { passed: !item.required, succeeded: false, seconds: 0., lines })',
     'Ok(Result { passed: true, succeeded: true, seconds: 0., lines })'),
]


@contextmanager
def broken(*faults):
    with ExitStack() as cleanup:
        for fault in faults:
            source, original = change(*fault)
            cleanup.callback(source.write_text, original)
        suite.build(RS, ENV)
        try:
            yield
        finally:
            suite.GATE[0] = phase.GATE[0] = str(RS/'control')


def try_break(case):
    parent = Project if hasattr(Project, case) else Worker

    class Broken(parent):
        def make(self, *args):
            super().make(*args)
            self.env['BREAK'] = case

    return Broken(case).run()


class Wrong(suite.Case):
    def test_r2_r4_no_result(self):
        self.make()
        self.plan(check('seen', **SCOPED))
        self.project(FAULT='missing', code=1)
        with broken(('plan', 'ended.get(&item.name) == Some(&Status::Passed)',
                     'ended.get(&item.name).is_none_or(|s| *s == Status::Passed)')):
            self.project(FAULT='missing')
        self.assertIn('phase answer Err(', self.call(code=2, FAULT='omit').stderr)
        with broken(('work', '|| !pending.is_empty()', '')):
            self.assertIn('phase answer Ok(true)', self.call(FAULT='omit').stderr)

    def test_r2_r4_r8_review_breaks(self):
        # Share the rebuild, with a different switch in each isolated project.
        faults = [(unit, old, new.replace('BROKEN', f'(std::env::var("BREAK").as_deref() == Ok("{case}"))'))
                  for case, unit, old, new, _ in corrections.BREAKS]
        with broken(*faults):
            for case, *_, symptom in corrections.BREAKS:
                with self.subTest(case=case):
                    result = try_break(case)
                    if result.skipped and not corrections.ROOMY:
                        continue
                    self.assertFalse(result.errors, result.errors)
                    self.assertEqual(len(result.failures), 1)
                    self.assertIn(symptom, result.failures[0][1])

    def test_r2_r8_one_break_at_a_time(self):
        with suite.projects.temporary('plan-failure') as world:
            digest = json.loads((world/'project/.harness/check-cache.json').read_bytes())['check']
        restore = ('run', 'cache::save(self.judge, &disk)?;', '''
            if !result.succeeded { disk.insert(item.name.clone(), Value::Text("DIGEST".into())); }
            cache::save(self.judge, &disk)?;'''.replace('DIGEST', digest))
        for key, *fault in [*MUTATIONS, ('plan-forget', *restore), ('plan-optional-forget', *restore)]:
            with self.subTest(protection=key):
                trial = protections.TRIALS[key]
                expected = trial.expected, True
                self.assertEqual(suite.protection(key)[:2], expected)
                with broken(fault):
                    answer, seen, diag = suite.protection(key)
                    self.assertIn(answer[0], (0, 1), diag)
                    self.assertNotEqual((answer, seen), expected, diag)


if __name__ == '__main__':
    unittest.main()
