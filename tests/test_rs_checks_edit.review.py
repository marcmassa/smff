"""FEAT-024 T20, R4, R7, R8, R9. What the review of the hook of an edit found, each with the case that shows it."""
import fcntl
import os
import select
import signal
import subprocess as sp
import time
import unittest

import test_rs_checks_edit as edit
import test_rs_checks_phase as phase
from test_rs_checks_edit import EDIT, LINT, PENDING, STATE, event
from test_rs_checks_phase import fifo
from test_rs_checks_quality import setup, write

setUpModule = edit.setUpModule
CUT = '## One\n- [x] T1 a\n-'
WHOLE = '## One\n- [x] T1 a\n'
TASKS = 'specs/one/tasks.md'
CHECK = dict(EDIT, id='lint', command=LINT, paths=['*.txt'])


def defaults():
    """A suite in the background gives its children an INT that they ignore."""
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, signal.SIG_DFL)


class Review(edit.Case):
    def make(self, *args, **more):
        super().make(*args, **more)
        setup(self.root, CHECK)
        write(self.root / 'a.txt', 'bad')

    def locks(self):
        self.env.pop('HARNESS_CHECK_SESSION')
        folder = edit.Path(self.env['TMPDIR']) / f'harness-checks-{os.getuid()}'
        folder.mkdir(mode=0o700, exist_ok=True)
        return folder

    def test_r4_an_error_in_a_phase_does_not_hide_a_finding(self):
        self.make()
        write(self.root / TASKS, CUT)
        for args in (['--file', 'a.txt', '--file', TASKS], ['--changed']):
            if args == ['--changed']:
                (self.root / PENDING).unlink()
                self.edit('--changed')
                for name in ('a.txt', TASKS):
                    os.utime(self.root / name, (time.time() + 9,) * 2)
            said = self.edit(*args, code=2).stderr
            for part in ('found in a.txt', 'tasks.md is cut', 'advisory'):
                self.assertIn(part, said)
            self.assertEqual(self.pending(), ['a.txt', TASKS])
        write(self.root / 'a.txt', 'good')
        said = self.edit('--changed', code=2).stderr
        self.assertEqual(('found in' in said, 'is cut' in said), (False, True), 'the rest is still checked')
        write(self.root / TASKS, WHOLE)
        self.assertEqual(self.edit('--changed').stderr, 'phase complete in one: One\n')
        self.assertEqual(self.pending(), [])

    def test_r4_a_pending_file_of_a_cut_worktree_stops_nothing(self):
        tree = self.topic(CHECK)
        write(tree / '.harness/backups/1/journal.json', dict(state='started'))
        write(tree / 'a.txt', 'bad')
        write(self.root / 'a.txt', 'bad')
        write(self.root / PENDING, dict(files=[str(tree / 'a.txt')]))
        for _ in range(2):
            said = self.edit('--file', 'a.txt', code=2).stderr
            self.assertEqual(('found in a.txt' in said, 'was cut' in said), (True, True))
        self.assertEqual((self.pending(), self.ran(tree)), ([str(tree / 'a.txt'), 'a.txt'], []))

    def test_r4_an_error_of_a_check_keeps_the_others_and_the_files(self):
        self.make()
        setup(self.root, dict(CHECK, id='odd', timeout_seconds='x'), CHECK)
        done = self.edit('--file', 'a.txt', code=1)
        self.assertEqual(('found in a.txt' in done.stderr, '[FAIL] continuous checks: ' in done.stderr), (True, True), done.stderr)
        self.assertEqual(self.pending(), ['a.txt'])
        write(self.root / edit.MANIFEST, '{')
        (self.root / PENDING).unlink()
        self.edit('--file', 'a.txt', code=1)
        self.assertEqual(self.pending(), ['a.txt'], 'nothing could be checked')

    def test_r4_a_program_that_changes_does_not_hide_a_finding(self):
        self.make()
        setup(self.root, CHECK, hooks=[dict(event='on_code_edit')])
        self.hook('echo b > .agents/program/source')
        said = self.edit('--file', 'a.txt', code=1).stderr
        self.assertIn('found in a.txt', said)

    def test_r4_an_error_and_then_no_turn(self):
        self.make()
        setup(self.root, dict(CHECK, id='odd', timeout_seconds='x'), CHECK)
        with open(self.locks() / 'checks.gate', 'w') as gate:
            fcntl.flock(gate, fcntl.LOCK_EX)
            said = self.edit('--file', 'a.txt', code=1).stderr
        self.assertEqual(('[FAIL] ' in said, '[SKIP] ' in said, self.pending()), (True, True, ['a.txt']), said)

    def test_r8_an_error_of_a_phase_is_not_said_as_done(self):
        self.make()
        write(self.root / TASKS, WHOLE)
        write(self.root / 'progress/work/one.json', '{')
        self.assertIn('is not a JSON object', self.edit('--file', TASKS, code=2).stderr)
        self.assertNotIn('One', (self.root / STATE).read_text())
        (self.root / 'progress/work/one.json').unlink()
        self.assertIn('phase complete in one: One', self.edit('--changed').stderr)

    def ended(self, job, seconds=30):
        until = time.monotonic() + seconds
        while job.poll() is None and time.monotonic() < until:
            time.sleep(.01)
        return job.returncode

    def alive(self, pid):
        row = sp.run(['ps', '-p', str(pid), '-o', 'stat=,command='], capture_output=True, text=True).stdout
        return 'sleep 50' in row and not row.startswith('Z')

    def test_r8_a_stop_ends_what_it_started_and_keeps_the_file(self):
        self.make()
        self.locks()
        ready = fifo(self, 'ready')
        body = 'sleep 50 & echo $! $$ > ready; wait'
        for where in ('check', 'hook', 'phase'):
            hang = ['sh', '-c', body]
            setup(self.root, *([dict(CHECK, command=hang)] if where == 'check' else []),
                  *([dict(id='unit', when=['phase'], command=hang)] if where == 'phase' else []),
                  hooks=[dict(event='on_code_edit')] if where == 'hook' else [])
            self.hook(body)
            write(self.root / TASKS, WHOLE)
            file = TASKS if where == 'phase' else 'a.txt'
            for sig in (signal.SIGINT, signal.SIGTERM):
                for reply in ([], ['--reply-json']):
                    with self.subTest(where=where, sig=sig, reply=reply):
                        (self.root / PENDING).unlink(missing_ok=True)
                        job = self.stack.enter_context(sp.Popen([*edit.GATE, '--file', file, *reply], cwd=self.root, env=self.env,
                                                                stdout=sp.PIPE, stderr=sp.PIPE, preexec_fn=defaults))
                        self.assertTrue(select.select([ready], [], [], 60)[0])
                        child, shell = map(int, os.read(ready, 99).split())
                        job.send_signal(sig)
                        code, left = self.ended(job), [pid for pid in (child, shell) if self.alive(pid)]
                        if job.poll() is None:
                            job.kill()
                        for pid in left:
                            os.kill(pid, signal.SIGKILL)
                        self.assertEqual((code, left), (0 if reply else 128 + sig, []))
                        self.assertEqual(job.stdout.read(), b'{}\n' if reply else b'')
                        self.assertEqual(self.pending(), [file])
                        if where == 'phase':
                            self.assertNotIn('One', (self.root / STATE).read_text())

    def test_r8_an_event_that_never_ends_can_be_stopped(self):
        self.make()
        job = self.stack.enter_context(sp.Popen([*edit.GATE, '--hook-input'], cwd=self.root, env=self.env, stdin=sp.PIPE,
                                                stderr=sp.PIPE, preexec_fn=defaults))
        time.sleep(.5)
        job.send_signal(signal.SIGTERM)
        self.assertEqual(self.ended(job, 10), -signal.SIGTERM)

    def test_r7_six_edits_at_once(self):
        self.make()
        self.locks()
        setup(self.root, dict(CHECK, command=['sh', '-c', 'sleep .3; echo "$1" >> ran', 'sh', '{file}']))
        for n in range(6):
            write(self.root / f'{n}.txt', 'x')
        jobs = [self.spawn([*edit.GATE, '--file', f'{n}.txt']) for n in range(6)]
        said = [job.communicate(timeout=60)[1].decode() for job in jobs]
        self.assertEqual([job.returncode for job in jobs], [0] * 6, said)
        skipped = [f'{n}.txt' for n in range(6) if '[SKIP]' in said[n]]
        # A busy computer can leave some for the next edit. None is lost, and none has failed.
        self.assertNotIn('[FAIL]', ''.join(said))
        self.assertLessEqual(len(skipped), 3, said)
        self.assertEqual((sorted([*self.ran(), *skipped]), self.pending() or []), ([f'{n}.txt' for n in range(6)], skipped))

    def test_r7_a_turn_that_comes_in_a_moment_is_taken(self):
        self.make()
        with open(self.locks() / 'checks.gate', 'w') as gate:
            fcntl.flock(gate, fcntl.LOCK_EX)
            job = self.spawn([*edit.GATE, '--file', 'a.txt'])
            time.sleep(1)
            self.assertIsNone(job.poll())
        self.assertIn(b'found in a.txt', job.communicate(timeout=60)[1])
        self.assertEqual(job.returncode, 2)

    def test_r9_the_end_of_a_phase_says_what_is_left(self):
        self.make()
        write(self.root / PENDING, dict(files=['a.txt', 'line\nbreak.txt']))
        said = self.call(prefix=[edit.GATE[0], 'phase-checks', '--root', '.']).stderr
        self.assertEqual(said, "[NOTE] edits to check again: 'a.txt', 'line\\nbreak.txt'\n")
        write(self.root / PENDING, dict(files=[]))
        self.assertEqual(self.call(prefix=[edit.GATE[0], 'phase-checks', '--root', '.']).stderr, '')

    def test_r8_a_file_that_changes_during_a_slow_edit(self):
        self.make()
        ready = fifo(self, 'ready')
        write(self.root / PENDING, dict(files=['a.txt', 'gone.txt']))
        slow = ['sh', '-c', 'if grep -q good a.txt; then echo go > ready; read code; else exit 1; fi']
        setup(self.root, dict(CHECK, command=slow, cache=False))
        for bad in (True, False):
            write(self.root / 'a.txt', 'good')
            first = self.spawn([*edit.GATE, '--file', 'a.txt'])
            self.assertTrue(select.select([ready], [], [], 60)[0])
            os.read(ready, 3)
            if bad:
                write(self.root / 'a.txt', 'bad now')
                self.edit('--file', 'a.txt', code=2)
            first.communicate(b'0\n', timeout=60)
            self.assertEqual((first.returncode, self.pending()), (0, ['a.txt'] if bad else []))

    def test_r9_a_harness_folder_that_cannot_be_written(self):
        for args, text in ((['--file', 'a.txt'], 'bad'), (['--file', 'a.txt'], 'good'), (['--changed'], 'bad')):
            with self.subTest(args=args, text=text):
                self.make()
                write(self.root / 'a.txt', text)
                folder = self.root / '.harness'
                folder.mkdir()
                folder.chmod(0o500)
                try:
                    code = self.python('on-edit', *args)[0]
                    self.ran()
                    said = self.edit(*args, code=code).stderr
                finally:
                    folder.chmod(0o700)
                self.assertEqual(self.ran(), ['a.txt'] if '--file' in args else [])
                self.assertIn('[WARN] could not save', said)
        # Where it is a file, the Judge cannot know whether an update was cut, and it stops all.
        self.make()
        write(self.root / '.harness', 'x')
        self.assertIn('Not a directory', self.edit('--file', 'a.txt', code=1).stderr)
        self.assertEqual(self.ran(), [])

    def test_r4_half_a_character_is_no_other_file(self):
        self.make()
        # The name that is left if the half is taken as text of the system.
        for name in ('\U0010f7ff.txt', 'a\U0010f7ff.txt'):
            write(self.root / name, 'bad')
        for half in ('\\ud800', '\\udfff', 'a\\ud83d'):
            data = '{"tool_input": {"file_path": "%s.txt"}}' % half
            self.assertIn('is not the name of a file', self.edit('--hook-input', data=data, code=1).stderr)
            self.assertEqual(self.edit('--hook-input', '--reply-json', data=data).stdout, '{}\n')
            write(self.root / PENDING, '{"files": ["%s.txt", "a.txt"]}' % half)
            self.edit('--file', 'a.txt', code=2)
            self.assertEqual((self.ran(), self.pending()), (['a.txt'], ['a.txt']))

    def test_r4_an_event_that_is_too_large(self):
        self.make()
        data = event('a.txt')[:-1] + ', "x": "' + 'x' * (64 << 20) + '"}'
        self.assertIn('[WARN] the event is too large', self.edit('--hook-input', data=data).stderr)
        self.assertEqual(self.ran(), [])

    def test_r2_the_innermost_worktree(self):
        tree = self.topic(CHECK)
        inner = tree / 'inner'
        self.git('worktree', 'add', '-q', '-b', 'feat/two', str(inner))
        write(inner / 'a.txt', 'bad')
        self.assertIn(f'in {inner}:', self.edit('--file', str(inner / 'a.txt'), code=2).stderr)
        self.assertEqual((self.ran(inner), self.ran(tree)), (['a.txt'], []))

    def test_r4_a_worktree_of_another_repository(self):
        self.make()
        other, side = self.world / 'other', self.world / 'side'
        for args in (['init', '-q', '-b', 'main', str(other)], ['-C', str(other), 'commit', '-q', '--allow-empty', '-m', 'one'],
                     ['-C', str(other), 'worktree', 'add', '-q', '-b', 'x/one', str(side)]):
            self.git(*args)
        write(side / 'a.txt', 'bad')
        self.assertEqual(self.edit('--file', str(side / 'a.txt')).stderr, '')
        self.assertEqual((self.ran(), self.pending()), ([], None))

    def test_r2_a_limit_of_the_plan_is_said_once(self):
        self.make()
        why = '[FAIL] the checks of the phase did not end well: '
        limit = why + 'exit 125 (resource limit exceeded)'
        setup(self.root, check_plan=dict(enabled=True))
        prefix = [phase.PROBE, 'phase-checks', '--root', '.']
        for items, said in (([dict(lines=[limit])], limit), ([], why + 'exit 1'), ([dict(lines=['[WARN] other'])], why + 'exit 1')):
            write(self.root / 'script.json', dict(items=items, end=False))
            for args in ([], ['--json']):
                done = self.call(*args, prefix=prefix, code=2)
                self.assertEqual((done.stdout + done.stderr).count('did not end well'), 1)
                self.assertIn(said, done.stdout + done.stderr)

    def test_r8_a_turn_whose_supervisor_is_gone(self):
        self.gone(['check-turn', 'touch', 'unit'])

    def test_r8_a_run_whose_supervisor_is_gone(self):
        self.gone(['phase-checks', '--root', '.'], ['project-checks', '--root', '.'], ['on-edit', '--root', '.', '--file', 'a.txt'])

    def gone(self, *forms):
        self.make()
        job = sp.Popen(['true'])
        job.wait()
        why = 'the supervisor of this run is gone: HARNESS_CHECK_SESSION='
        setup(self.root, CHECK, dict(id='unit', when=['phase', 'delivery'], command=['touch', 'unit']))
        smff = edit.GATE[0]
        for session in (str(job.pid), '0', '9' * 30):
            for args in forms:
                done = sp.run([smff, *args], cwd=self.root, env=dict(self.env, HARNESS_CHECK_SESSION=session), capture_output=True,
                              text=True, timeout=60)
                self.assertEqual(done.returncode, 2 if args[0] == 'check-turn' else 1, (args, done.stderr))
                self.assertIn(why + session, done.stderr, args)
                self.assertFalse((self.root / 'unit').exists(), args)
        setup(self.root, check_plan=dict(enabled=True))
        write(self.root / 'script.json', dict(items=[], end=True))
        done = sp.run([phase.PROBE, 'project-checks', '--root', '.'], cwd=self.root, capture_output=True, text=True, timeout=60,
                      env=dict(self.env, HARNESS_CHECK_SESSION=str(job.pid)))
        self.assertIn(why, done.stderr)
        self.assertNotEqual(done.returncode, 0)

    def test_r8_a_nested_run_can_stop_what_it_started(self):
        self.make()
        ready = fifo(self, 'ready')
        # It does as the worker of a phase: its check has a group of its own, and its stack goes down before it ends.
        worker = '''import signal, subprocess as sp, sys, time
job = sp.Popen(['sleep', '50'], start_new_session=True)
def stop(*_):
    job.kill(); job.wait(); time.sleep(1); open('down', 'w').close(); sys.exit(143)
signal.signal(signal.SIGTERM, stop)
open('ready', 'w').write(str(job.pid))
time.sleep(50)
'''
        setup(self.root, dict(id='unit', when=['phase'], command=[edit.sys.executable, '-c', worker]))
        job = self.spawn([edit.GATE[0], 'phase-checks', '--root', '.'])
        self.assertTrue(select.select([ready], [], [], 60)[0])
        check = int(os.read(ready, 20))
        job.send_signal(signal.SIGTERM)
        code, left = self.ended(job), self.alive(check)
        if left:
            os.kill(check, signal.SIGKILL)
        self.assertEqual((code, left, (self.root / 'down').exists()), (143, False, True))
        # One that does not listen is not waited for ever.
        deaf = ['sh', '-c', 'trap "" TERM; while :; do :; done']
        setup(self.root, dict(id='unit', when=['phase'], command=deaf, timeout_seconds=1))
        began = time.monotonic()
        self.assertIn('timed out', self.call(prefix=[edit.GATE[0], 'phase-checks', '--root', '.'], code=2).stderr)
        self.assertLess(time.monotonic() - began, 10)


if __name__ == '__main__':
    unittest.main()
