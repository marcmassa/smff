"""Review of T25/T26. Reproduce the races at their exact publication or cleanup boundaries."""
import json
import os
import signal
import subprocess as sp
import sys
import test_rs_pace_run as suite
from test_rs_pace_run import check, shell, write, phase, SCOPED

PY = sys.executable
FIXTURE = str(suite.HERE.with_suffix('.fixture'))
# A run takes half of the processors: below 8 it never has the heavy checks of these two at the same time.
ROOMY = (os.cpu_count() or 1) >= 8
if not ROOMY:
    print('SKIPPED: two orders to stop with four heavy checks at once. This computer has fewer than 8 processors.', flush=True)
roomy = suite.unittest.skipUnless(ROOMY, 'fewer than 8 processors')

# In the suite's private copy only. No fault changes process ownership, signal
# delivery, the command's status, or whether the child is reaped.
INJECT = [
    ('run', 'let _ = done.send(item);', '''
        let _ = done.send(item);
        if env::var("FAULT").as_deref() == Ok("queued") && matches!(item.name.as_str(), "good" | "bad") {
            std::fs::write("seen", &item.name.as_bytes()[..1]).unwrap();
        }'''),
    ('planner', 'let left = stop_group(&child, self.sid);', '''
        let waited = if env::var("FAULT").as_deref() == Ok("waitid") && waited.is_ok() {
            Err(io::Error::other("simulated waitid I/O error").into())
        } else { waited };
        let left = stop_group(&child, self.sid);'''),
    ('run', 'turns::proceed()?;\n            cache::save(self.judge, &disk)?;', '''
        if env::var("FAULT").as_deref() == Ok("stop-save") {
            std::fs::write("events", b"+")?;
            while turns::stopped().is_none() {
                thread::park_timeout(Duration::from_millis(10));
            }
        }
        turns::proceed()?;
            cache::save(self.judge, &disk)?;'''),
    ('work', 'if end.is_none()', '''
        if env::var("FAULT").as_deref() == Ok("replace") {
            // Replace the directory, leaving the open file's marks intact.
            let folder = said.parent().unwrap();
            let parked = folder.with_extension("moved");
            fs::rename(folder, &parked)?;
            DirBuilder::new().mode(0o700).create(folder)?;
            fs::rename(parked, folder.join("old"))?;
            fs::copy(folder.join("old/said"), said)?;
        }
        if end.is_none()'''),
    ('work', 'Bool(result.passed),', 'Bool(result.passed || env::var("FAULT").as_deref() == Ok("lie")),'),
    ('work', 'Ok("limit") => return Ok(125),', '''
        Ok("limit") => return Ok(125),
        Ok("cut-limit") => {out.write_all(b"[tr")?; return Ok(125);}
        Ok("two") => write(List(vec![Bool(true)]))?,
        Ok("lie") => {write(List(vec![Bool(true)]))?; return Ok(0);}'''),
]


# The private binary enables just one break per run. A crash or an unrelated failure is not evidence.
BREAKS = [
    ('test_r2_r8_optional_timeout', 'planner', '!matches!(e, Trouble::Late(_) | Trouble::Stopped(_))',
     '!matches!(e, Trouble::Stopped(_)) && (BROKEN || !matches!(e, Trouble::Late(_)))', '1 != 0'),
    ('test_r2_r8_queued_success', 'run', 'if ran.code == 0)', 'if ran.code == 0 && !BROKEN)',
     'stopped before they ended: good, bad, slow'),
    ('test_r7_r8_delivery_failure_after_concurrent_pass', 'run', 'self.asked.stage == Stage::Full && !result.succeeded',
     '(BROKEN || self.asked.stage == Stage::Full) && !result.succeeded', 'concurrent pass was lost'),
    ('test_r4_r8_bad_ps_after_success', 'planner', 'left.and(waited)', 'if BROKEN { Ok(None) } else { left.and(waited) }', '0 != 2'),
    ('test_r4_optional_ps_project', 'run', ' && self.valid', ' && (BROKEN || self.valid)', '0 != 1'),
    ('test_r4_r8_close_failure', 'run', 'closed?;', 'if !BROKEN { closed?; }', '0 != 1'),
    ('test_r2_r8_left_count', 'run', 'stats.left != 0', '!BROKEN && stats.left != 0', 'it left 1 process behind'),
    ('test_r2_no_cores', 'run', 'item.check.get("cores").is_some()', 'BROKEN || item.check.get("cores").is_some()', '1 1 1'),
    ('test_r8_stop_at_save', 'run', 'turns::proceed()?;\n            cache::save(self.judge, &disk)?;',
     'if !BROKEN { turns::proceed()?; } cache::save(self.judge, &disk)?;', 'is not false'),
    ('test_r4_journal_two_ends', 'work', ' || end.is_some()', ' || (!BROKEN && end.is_some())', '0 != 2'),
    ('test_r4_journal_required_failure', 'work', '(!required || *succeeded)', '(BROKEN || !required || *succeeded)', 'phase answer Ok(true)'),
    ('test_r4_journal_limit_cut', 'work', 'if limit {\n                return Ok(false);',
     'if !BROKEN && limit { return Ok(false);', 'phase answer Err('),
    ('test_r4_journal_replaced', 'work', '|| !look::entry(said)?.as_ref().is_some_and(same)',
     '|| (!BROKEN && !look::entry(said)?.as_ref().is_some_and(same))', '0 != 2'),
]


class Project(suite.Case):
    def test_r7_r8_full_failure_after_concurrent_pass(self):
        self.overlap(full=True)

    def test_r7_r8_delivery_failure_after_concurrent_pass(self):
        self.overlap(full=False)

    def overlap(self, full):
        self.make('normal')
        write(self.root/'.gitignore', '/.harness/\n')
        ready, go = [phase.fifo(self, path, self.world) for path in ('ready', 'go')]
        cmd = 'if test -n "$HOLD"; then printf + > ../ready; read line < ../go; exit 4; fi'
        for required in ((True, False) if full else (True,)):
            with self.subTest(required=required):
                self.plan(check('x', 'sh', '-ec', cmd, '{affected:cargo}', paths=['a.txt'], required=required, group='g'),
                          check('unrelated', paths=['a.txt'], group='other'))
                if full:
                    self.project()
                    self.assertEqual(set(self.kept(self.root)), {'x', 'x#base', 'unrelated'})
                else:
                    self.project('--group', 'other')
                self.env['HOLD'] = '1'
                job = self.spawn([*suite.GATE, *(['--full'] if full else []), '--group', 'g'])
                del self.env['HOLD']
                try:
                    self.wait(ready)
                    self.free()
                    self.assertEqual(set(self.kept(self.root)), {'unrelated'})
                    self.project('--group', 'g')
                    before = self.kept(self.root)
                    self.assertEqual(set(before), {'x', 'x#base', 'unrelated'})
                finally:
                    os.write(go, b'+\n')
                    out, err = job.communicate(timeout=10)
                self.assertEqual(job.returncode, int(required), err)
                self.assertIn(b'exit 4', out)
                if full:
                    self.assertEqual(set(self.kept(self.root)), {'unrelated'})
                else:
                    self.assertEqual(self.kept(self.root), before, 'concurrent pass was lost')

    def test_r2_no_cores(self):
        self.make()
        for key in ('CARGO_BUILD_JOBS', 'RUST_TEST_THREADS'):
            self.env.pop(key, None)
        self.plan(shell('jobs', 'echo "$HARNESS_CHECK_CORES_SHARE ${CARGO_BUILD_JOBS-unset} ${RUST_TEST_THREADS-unset}" > jobs'))
        self.project()
        self.assertEqual((self.root/'jobs').read_text(), '1 unset unset\n')

    def test_r4_r8_close_failure(self):
        self.make()
        registry = self.world/'tmp'/f'harness-checks-{os.getuid()}'/'stacks.json'
        stack = dict(id='db', up=['true'], down=['touch', 'down'])
        self.plan(check('use', 'chmod', '666', str(registry), stack='db'), test_stacks=[stack])
        self.assertIn('stack cleanup', self.call(prefix=suite.GATE, code=1).stderr)
        self.assertTrue((self.root/'down').exists())


class Review:
    def first(self, command, down=None, children=0):
        self.env.update(HARNESS_CHECK_CORES='2')
        stack = dict(id='db', up=['true'], down=down or [PY, FIXTURE, 'down'])
        self.plan(check('wait', PY, FIXTURE, 'wait', str(children), stack='db', heavy=False, group='first'),
                  shell('early', 'dd bs=1 count=1 < events >/dev/null 2>&1; '+command, group='first'),
                  check('more', 'touch', 'again', group='next'), test_stacks=[stack])

    def test_r6_r8_source_error_while_running(self):
        self.first('echo damaged > .agents/program/source')
        got = self.call('--group', 'first', prefix=suite.GATE, code=2, HARNESS_CHECK_SESSION='outer')
        self.assertIn('source', got.stderr)
        self.assertNotIn('stopped before', got.stdout)
        self.assertTrue((self.root/'down').exists())
        self.clean()

    def test_r8_cancel_only_this_run(self):
        self.first('true')
        got = self.call(prefix=[self.repeat], HARNESS_CHECK_SESSION='outer')
        self.assertIn('reporter failed', got.stderr)
        for marker in ('down', 'again'):
            self.assertTrue((self.root/marker).exists())
        self.clean()

    def test_r8_cancel_family(self):
        self.first('true', children=1)
        # A long-lived caller with no enclosing check has no outer group sweep.
        done = sp.run([self.repeat], cwd=self.root, env=self.env, start_new_session=True,
                      capture_output=True, timeout=10)
        self.assertEqual(done.returncode, 0, (done.stdout, done.stderr))
        self.assertTrue(list(self.root.glob('*.child.live')))
        self.clean()

    def test_r8_real_stop_wins(self):
        self.first('true', ['sh', '-ec', 'printf + > seen; read line < go; touch down'])
        self.env.update(HARNESS_CHECK_SESSION='outer')
        job = self.spawn([self.repeat])
        try:
            self.wait(self.seen)
            job.send_signal(signal.SIGINT)
        finally:
            os.write(self.go, b'+\n')
            out, err = job.communicate(timeout=10)
        self.assertEqual(job.returncode, 130, (out, err))
        self.assertIn(b'[FAIL] check plan: reporter failed', err.splitlines())
        self.assertIn(b'first Err(Stopped(2))', err)
        self.assertLess(err.index(b'reporter failed'), err.index(b'first Err'))
        self.assertTrue((self.root/'down').exists())
        self.assertFalse((self.root/'again').exists())
        self.clean()

    @roomy
    def test_r2_r8_interrupted_order(self):
        self.env.update(HARNESS_CHECK_CORES='4')
        stack = dict(id='db', up=['true'], down=[PY, FIXTURE, 'down'])
        self.plan(*[check(n, PY, FIXTURE, 'wait', heavy=True, **({'stack':'db'} if n=='w1' else {}))
                    for n in ('w2', 'w1', 'w0')], test_stacks=[stack])
        write(self.root/suite.TIMES, {'w1': dict(seconds=5), 'w0': dict(seconds=3)})
        job = self.spawn(suite.GATE)
        try:
            for _ in range(3):
                self.wait(self.events)
            job.send_signal(signal.SIGINT)
            out, err = job.communicate(timeout=10)
        finally:
            if job.poll() is None:
                os.write(self.go, b'+++')
        self.assertEqual(job.returncode, 130, (out, err))
        self.assertNotIn(b'[FAIL] check plan', err)
        self.assertIn(b'[INFO] stopped before they ended: w0, w2, w1', out.splitlines())
        self.assertTrue((self.root/'down').exists())
        self.clean()

    @roomy
    def test_r2_r8_queued_success(self):
        self.env.update(HARNESS_CHECK_CORES='4', HARNESS_CHECK_SESSION='outer', FAULT='queued')
        stack = dict(id='db', up=['sh', '-ec', 'printf + > events; read line < go'], down=[PY, FIXTURE, 'down'])
        self.plan(check('good', heavy=True, **SCOPED), check('bad', 'false', heavy=True),
                  check('slow', PY, FIXTURE, 'wait', heavy=True), check('stacked', stack='db', heavy=True),
                  test_stacks=[stack])
        job = self.spawn(suite.GATE)
        try:
            # Stack up holds the planner. Both answers are queued and slow is live.
            self.wait(self.events)
            self.wait(self.events)
            self.assertEqual({self.wait(self.seen), self.wait(self.seen)}, {b'g', b'b'})
            job.terminate()
            out, err = job.communicate(timeout=10)
        finally:
            if job.poll() is None:
                os.write(self.go, b'++\n')
        self.assertEqual(job.returncode, 143, (out, err))
        lines = out.splitlines()
        stopped = b'[INFO] stopped before they ended: bad, slow'
        good = b'[INFO] good ended well, pass not kept'
        self.assertIn(stopped, lines)
        self.assertIn(good, lines)
        self.assertLess(lines.index(good), lines.index(stopped))
        self.assertFalse(self.cache.exists() and self.kept(self.root))
        self.assertTrue((self.root/'down').exists())
        self.clean()

    def test_r2_r8_optional_timeout(self):
        self.plan(check('late', PY, FIXTURE, 'wait', timeout_seconds=1, required=False, **SCOPED),
                  check('heavy', 'touch', 'ran', heavy=True))
        out = self.project()
        self.assertIn('[FAIL] late (optional): exit 124', out)
        self.assertIn('timed out after 1 seconds', out)
        self.assertTrue((self.root/'ran').exists())
        self.assertNotIn('late', self.kept(self.root))
        self.clean()

    def test_r8_stop_at_save(self):
        self.env.update(HARNESS_CHECK_SESSION='outer', FAULT='stop-save')
        self.plan(check('x', **SCOPED))
        job = self.spawn(suite.GATE)
        self.wait(self.events)
        job.send_signal(signal.SIGINT)
        out, err = job.communicate(timeout=5)
        self.assertEqual(job.returncode, 130, (out, err))
        self.assertFalse(self.cache.exists() and self.kept(self.root))
        self.assertFalse((self.root/suite.TIMES).exists())
        self.assertIn(b'[INFO] x ended well, pass not kept', out.splitlines())
        self.clean()

    def test_r4_optional_ps_project(self):
        self.plan(shell('x', 'sleep 1.5; touch complete', required=False, **SCOPED))
        out = self.project(code=1, MODE='cut')
        self.assertIn('ps: incomplete process list', out)
        self.assertNotIn('x', self.kept(self.root))
        self.clean()

    def test_r4_optional_waitid(self):
        self.plan(check('x', required=False, **SCOPED))
        out = self.project(code=1, FAULT='waitid')
        self.assertIn('simulated waitid I/O error', out)
        self.assertNotIn('x', self.kept(self.root))
        self.clean()

    def test_r2_r8_left_count(self):
        for count, noun in [('1', 'process'), ('2', 'processes')]:
            self.plan(check('leave', PY, FIXTURE, 'leave', count))
            self.assertIn(f'it left {count} {noun} behind, stopped', self.project())
            self.clean()

    def test_r4_r8_limit_json(self):
        self.plan(check('large', PY, FIXTURE, 'large', **SCOPED))
        report = self.json(code=2)
        self.assertEqual(report['failed_checks'], [])
        self.assertRegex('\n'.join(report['findings']), 'exit 125.*limit')
        self.clean()

    def journal(self, fault, verdict):
        self.plan(check('before', 'false' if fault in ('lie','cut-limit') else 'true', **SCOPED))
        said = self.call('--json', code=2, HARNESS_CHECK_SESSION='outer', FAULT=fault)
        self.assertIn('phase answer '+verdict, said.stderr)
        self.clean()
        return json.loads(said.stdout)

    def test_r4_journal_two_ends(self):
        self.journal('two', 'Err(')

    def test_r4_journal_replaced(self):
        self.journal('replace', 'Err(')

    def test_r4_journal_required_failure(self):
        self.assertEqual(self.journal('lie', 'Ok(false)')['failed_checks'], ['before'])

    def test_r4_journal_limit_cut(self):
        said = self.journal('cut-limit', 'Ok(false)')
        self.assertEqual(said['failed_checks'], ['before'])
        self.assertRegex('\n'.join(said['findings']), 'exit 125.*limit')
