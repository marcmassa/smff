"""FEAT-024 T17. What the first review of the phase found, each with the case that shows it."""
import fcntl
import json
import os
import pty
import select
import shutil
import signal
import subprocess as sp
import termios
import time
import unittest

import test_rs_checks_phase as phase
from test_rs_checks_phase import PHASE, fifo
from test_rs_checks_quality import SOURCE, setup, write

setUpModule = phase.setUpModule
STARTED = 'mkdir -p .harness/backups/1; echo \'{"state":"started"}\' > .harness/backups/1/journal.json'


class Review(phase.Case):
    def planned(self, *args, code=0, **env):
        return self.call(*args, prefix=[phase.PROBE, 'phase-checks', '--root', '.'], code=code, **env)

    def test_r2_r8_a_check_without_id(self):
        self.make()
        stack = dict(id='db', up=['touch', 'up'], down=['touch', 'down'])
        first = dict(PHASE, id='a', command=['true'], stack='db')
        for more in ({}, dict(id=None), dict(id='')):
            bad = dict(PHASE, command=['true'], **more)
            setup(self.root, first, bad, test_stacks=[stack])
            self.assertIn('[FAIL] continuous checks: a check needs a nonempty id', self.call(code=1).stderr)
            self.assertFalse((self.root / 'up').exists())
            # The hook of an edit gives its own list: what was started before is stopped.
            self.assertEqual(self.batch([dict(ask='each', checks=[first, bad])]), ['a check needs a nonempty id'])
            for name in ('up', 'down'):
                self.assertTrue((self.root / name).exists(), name)
                (self.root / name).unlink()

    def test_r6_two_installations_in_one_process(self):
        tree = self.topic()
        # One of the same repository, and one of another.
        self.git('worktree', 'add', '-q', '-b', 'second', '../second')
        second, other = self.world / 'second', self.world / 'other'
        shutil.copytree(self.root, other, symlinks=True)
        shutil.rmtree(other / '.git/worktrees')
        self.git('-C', str(other), 'worktree', 'add', '-q', '-b', 'its', '../its')
        for home, place in ((second, tree), (other, self.world / 'its')):
            setup(home)
            done = self.call('two', str(self.root), str(tree), str(home), str(place), prefix=[phase.PROBE])
            self.assertEqual(done.stdout, '(true, true) (true, false)\n')

    def test_r6_an_update_that_is_cut_during_the_run(self):
        tree = self.topic(dict(PHASE, id='a', command=['sh', '-ec', STARTED], paths=['*.txt']))
        done = self.call('--json', '--workdir', '../topic', code=1)
        self.assertEqual((done.stdout, 'was cut' in done.stderr), ('', True))
        self.assertFalse((tree / phase.CACHE).exists())

    def test_r6_the_judge_is_asked_before_the_answer(self):
        self.make()
        setup(self.root, hooks=[dict(event='on_phase_complete')])
        self.hook(f'echo b > {SOURCE}')
        done = self.call('--json', code=2)
        self.assertEqual((done.stdout, 'source' in done.stderr), ('', True))

    def test_r6_the_judge_is_asked_at_the_end_of_project_checks(self):
        self.make()
        setup(self.root, check_plan=dict(enabled=True))
        for script, code in (('true', 0), (f'echo b > {SOURCE}', 2)):
            write(self.root / 'script.json', dict(items=[dict(shell=script)], end=True))
            self.call('project-checks', '--root', '.', prefix=[phase.PROBE], code=code, HARNESS_CHECK_SESSION='1')

    def terminal(self):
        """phase-checks as in the terminal of a person: (the job, the side of the person)."""
        person, its = pty.openpty()
        self.addCleanup(os.close, person)
        job = self.stack.enter_context(sp.Popen(
            phase.GATE, cwd=self.root, env=self.env, stdin=its, stdout=sp.PIPE, stderr=sp.PIPE, start_new_session=True,
            preexec_fn=lambda: fcntl.ioctl(0, termios.TIOCSCTTY, 0)))
        os.close(its)
        self.stack.callback(lambda: job.poll() is None and job.terminate())
        return job, person

    def ended(self, job):
        until = time.monotonic() + 10
        while job.poll() is None and time.monotonic() < until:
            time.sleep(.01)
        return job.returncode

    def test_r8_a_hook_in_a_terminal(self):
        self.make()
        setup(self.root, hooks=[dict(event='on_phase_complete')])
        for body in ('read x', 'cat', 'read x </dev/tty', 'stty -echo', 'stty -echo </dev/tty'):
            self.hook(body + '; exit 0')
            self.assertEqual(self.ended(self.terminal()[0]), 0, body)
        ready = fifo(self, 'ready')
        self.hook('echo $$ > ready; exec sleep 60')
        for stop, code in ((lambda job, person: os.write(person, b'\x03'), 130), (lambda job, _: job.terminate(), 143)):
            job, person = self.terminal()
            self.assertTrue(select.select([ready], [], [], 60)[0])
            hook = int(os.read(ready, 20))
            stop(job, person)
            self.assertEqual(self.ended(job), code)
            with self.assertRaises(ProcessLookupError):
                os.kill(hook, signal.SIG_DFL)

    def test_r2_the_plan_looks_for_its_module_in_the_installation(self):
        self.topic(check_plan=dict(enabled=True))
        check = dict(PHASE, id='s', command=['true', '{affected:cargo}'])
        write(self.root / 'script.json', dict(items=[dict(prepare=check)], end=True))
        self.assertEqual(self.planned('--workdir', '../topic').stderr, '')

    def test_r2_a_plan_that_repeats_an_id(self):
        self.make()
        setup(self.root, check_plan=dict(enabled=True))
        part = dict(id='a', required=True, lines=['[FAIL] a (required): exit 1'])
        write(self.root / 'script.json', dict(items=[part, part, dict(part, id='b')], end=False))
        said = json.loads(self.planned('--json', code=2).stdout)
        self.assertEqual((said['failed_checks'], len(said['findings'])), (['a', 'b'], 3))

    def test_r8_a_stop_during_the_plan_and_at_the_end(self):
        self.make()
        setup(self.root, check_plan=dict(enabled=True), hooks=[dict(event='on_phase_complete')])
        self.hook('touch ran')
        write(self.root / 'script.json', dict(items=[dict(stop=True)], end=True))
        self.assertEqual(self.planned('--json', code=143).stdout, '')
        self.assertFalse((self.root / 'ran').exists(), 'no hook after a stop')
        runner = self.root / 'hooks/run-hooks.sh'
        runner.unlink()
        # Nothing asks after it but the end, with an answer and with an error.
        for plant in (lambda: None, runner.mkdir):
            plant()
            self.assertEqual(self.planned('--json', code=143, HARNESS_STOP='1', HARNESS_REFUSED='no').stdout, '')

    def test_r2_a_project_in_a_folder_of_its_repository(self):
        self.make('normal')
        app = self.root / 'app'
        setup(app, dict(PHASE, id='a', command=['touch', 'ran']))
        self.git('add', '-A')
        self.git('commit', '-qm', 'app')
        self.git('worktree', 'add', '-q', '-b', 'feat/one', '../topic')
        inside = self.world / 'topic/app'
        ask = [dict(ask='worktree', feature=name) for name in ('one', 'two')]
        self.assertEqual(self.batch_in(app, ask), [[str(inside)], [None]])
        for said in ('../../topic', '../../topic/app'):
            write(app / 'progress/work/two.json', dict(worktree=said))
            self.assertEqual(self.batch_in(app, ask), [[str(inside)]] * 2)
        self.call('--workdir', str(inside), cwd=app)
        self.assertTrue((inside / 'ran').exists())
        self.git('worktree', 'add', '-q', '-b', 'fix/three', '../three', 'HEAD~1')
        self.assertIn('is no folder', self.call('--json', '--workdir', '../../three/app', cwd=app, code=1).stderr)

    def batch_in(self, root, asks):
        out = self.call('batch', prefix=[phase.PROBE], cwd=root, data=json.dumps(asks)).stdout
        return [json.loads(line) for line in out.splitlines()]

    def test_r2_a_record_that_names_no_worktree(self):
        tree = self.topic()
        (self.world / 'folder').mkdir()
        for said in ('../folder', '../gone', 'app'):
            write(self.root / 'progress/work/one.json', dict(worktree=said))
            self.assertEqual(self.batch([dict(ask='worktree', feature='one')]), [[str(tree)]])

    def test_r8_a_stack_that_does_not_close(self):
        self.make()
        registry = '"$TMPDIR"/harness-checks-*/stacks.json'
        stack = dict(id='db', up=['true'], down=['sh', '-c', f'rm {registry}; mkdir "$TMPDIR"/harness-checks-*/stacks.json'])
        stack['down'][2] = f'for f in {registry}; do rm "$f"; mkdir "$f"; done'
        setup(self.root, dict(PHASE, id='a', command=['true'], stack='db'), test_stacks=[stack])
        self.assertIn('[FAIL] continuous checks: ', self.call(code=1).stderr)

    def test_r2_the_characters_of_a_failure(self):
        self.make()
        setup(self.root, dict(PHASE, id='a', command=['sh', '-c', 'printf %09000d 7; exit 1']))
        code, _, err = self.python('phase')
        self.assertEqual(self.call(code=code).stderr, err)
        self.assertEqual(err.count('0'), 3999)

    def test_r4_a_git_without_z(self):
        tree = self.topic()
        real = shutil.which('git', path=self.env['PATH'])
        write(self.world / 'bin/git', f'#!/bin/sh\ncase "$*" in *"worktree list"*-z*) exit 129;; esac\nexec {real} "$@"\n', 0o755)
        done = self.call('worktree', 'one', prefix=[phase.PROBE], code=3, PATH=f'{self.world}/bin:{self.env["PATH"]}')
        self.assertEqual(json.loads(done.stdout), str(tree))
        write(self.world / 'bin/git', f'#!/bin/sh\ncase "$*" in *show-prefix*) exit 9;; esac\nexec {real} "$@"\n', 0o755)
        done = self.call('worktree', 'one', prefix=[phase.PROBE], code=2, PATH=f'{self.world}/bin:{self.env["PATH"]}')
        self.assertIn('git rev-parse', done.stderr)

    def test_r2_a_hook_without_its_shell(self):
        self.make()
        setup(self.root, hooks=[dict(event='on_phase_complete')])
        for text in ('touch ran\n', '', ' #!/bin/sh\n', '#!/absent\n'):
            write(self.root / 'hooks/run-hooks.sh', text, 0o755)
            code, _, err = self.python('phase')
            self.assertEqual((code, self.call(code=1).stderr), (1, err), text)
        self.assertFalse((self.root / 'ran').exists())
        shutil.copyfile('/usr/bin/true', self.root / 'hooks/run-hooks.sh')
        self.call()


if __name__ == '__main__':
    unittest.main()
