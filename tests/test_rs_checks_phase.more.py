"""What the twins do not show of T17: other worktrees, runs at the same time, what is not seen, and the three remarks on phase 8."""
import json
import os
from pathlib import Path
import random
import select
import shutil
import signal
import subprocess as sp
import sys
import time
import unittest
from unittest.mock import patch

import test_rs_checks_phase as phase
import twins
from test_rs_checks_phase import PHASE, SEED, SIDE, STATE, continuous, fifo
from test_rs_checks_quality import CACHE, SOURCE, setup, trial, write

setUpModule = phase.setUpModule


class More(phase.Case):
    def test_r2_scope_twins(self):
        cases = [trial(name, 'scope') for name in (
            'runs', 'lfs', 'lfs-missing', 'no-git', 'dirty-submodule', 'crlf', 'shallow', 'skip-worktree', 'worktree',
            'linked-root', 'linked-folder', 'tracked', 'ignored', 'part-ignored')]
        cases += [trial('bad-check', 'phase', code=1, kind='broken'), trial('selector-missing', 'phase', code=2, kind='hostile')]
        twins.check(dict(command='phase-checks', cases=cases, git=True), python=[*SIDE, 'python'],
                    rust=[*SIDE, phase.GATE[0]], timeout=60)

    def test_r2_random_worktrees(self):
        self.make('normal')
        (self.world / 'link').symlink_to('t2')
        for i, branch in enumerate(['feat/one', 'one', 'fix/two', 'two-more', 'a/b/three', 'x/four', 'y/four', None]):
            self.git('worktree', 'add', '-q', *(['-b', branch] if branch else ['--detach']), f'../t{i}')
        shutil.rmtree(self.world / 't6')
        rng = random.Random(SEED)
        trees = [str(self.world / f't{i}') for i in range(8)] + [str(self.root)]
        asks, expected = [], []
        for i in range(120):
            feature = f'{rng.choice(["one", "two", "three", "four", "more", "none", "main", "e"])}'
            record = self.root / f'progress/work/{feature}.json'
            record.unlink(missing_ok=True)
            said = rng.choice([None, {}, dict(worktree=None), dict(worktree=''), dict(worktree=3), dict(worktree='../t3'),
                               dict(worktree=trees[1]), dict(worktree='../link'), dict(worktree='../gone'), dict(worktree='.')])
            if said is not None:
                write(record, said)
            tree, edited = rng.choice(trees), rng.sample(trees, rng.randrange(4))
            with patch.dict(os.environ, self.env, clear=True):
                one = continuous._branch_worktree(self.root, feature)
                two = continuous._phase_workdir(self.root, Path(tree), feature, dict.fromkeys(map(Path, edited)))
            asks = [dict(ask='worktree', feature=feature), dict(ask='workdir', feature=feature, tree=tree, edited=edited)]
            with self.subTest(seed=SEED, index=i, asks=asks, said=said):
                self.assertEqual(self.batch(asks), [[one and str(one)], [str(two)]])
            expected.append(one)
        self.assertGreater(len(set(expected)), 5)

    def test_r2_r6_the_installation_judges_a_worktree_without_it(self):
        check = dict(PHASE, id='a', command=['sh', '-c', 'pwd >> ran; test ! -e bad'], paths=['*.txt', 'bad'])
        tree = self.topic(check, dict(PHASE, id='s', command=['true', '{affected:cargo}']))
        args = ['--feature-name', 'one', '--workdir', '../topic']
        prefix = [phase.PROBE, 'phase-checks', '--root', '.']
        for code in (0, 0, 2):
            if code:
                write(tree / 'bad')
            said = self.json(*args, prefix=prefix, code=code)
            self.assertEqual((said['workdir'], said['failed_checks']), (str(tree), ['a'] * bool(code)), said)
            self.assertEqual(said['findings'][:1], ['[FAIL] a (required): exit 1'] * bool(code))
        self.assertEqual((tree / 'ran').read_text().splitlines(), [str(tree)] * 2, 'the second one was kept')
        self.assertFalse((self.root / CACHE).exists())
        self.assertEqual(set(self.kept(tree)), {'s#base'})
        python = sp.run([*SIDE, 'python', 'as-is', '--json', *args], cwd=self.root, env=self.env, capture_output=True, text=True)
        self.assertEqual(json.loads(python.stdout)['workdir'], said['workdir'])
        # The module is looked for where the installation is, and not in the worktree.
        (self.root / '.agents/lib/affected.py').unlink()
        self.assertIn("needs the module 'pace'", self.json(*args, code=2)['findings'][-1])

    def test_r5_r6_a_judge_that_changes_or_a_tree_of_another(self):
        tree = self.topic(dict(PHASE, id='a', command=['sh', '-c', f'touch ran; echo b > "$HOME/../project/{SOURCE}"'], paths=['*.txt']))
        self.assertIn('source', self.call('--json', '--workdir', str(tree), code=2).stderr)
        self.assertFalse((tree / CACHE).exists(), 'nothing is kept by a program that is not that of the installation')
        (tree / 'ran').unlink()
        self.assertEqual(self.call('--workdir', str(tree), code=2).stdout, '')
        write(self.root / SOURCE, 'a' * 64 + '\n')
        write(tree / '.harness/backups/1/journal.json', dict(state='started'))
        self.assertIn('was cut', self.call('--json', '--workdir', str(tree), code=1).stderr)
        for other in ('home', 'project/.agents', 'absent'):
            done = self.call('--json', '--workdir', str(self.world / other), code=1)
            self.assertEqual((done.stdout, '[FAIL] continuous checks: ' in done.stderr), ('', True), other)
        self.assertFalse((tree / 'ran').exists())

    def ends(self, trees, names, codes):
        """Two phases at work at the same time, each with its check at a barrier. Their results come in this order."""
        fd = fifo(self, 'ready')
        gate_, jobs = [*phase.GATE, '--json'], []
        for name, tree in zip(names, trees):
            command = ['sh', '-ec', 'echo "$0" > "$HOME/../project/ready"; read code; exit "$code"', name]
            setup(self.root, dict(PHASE, id=name, command=command, paths=['a.txt']))
            jobs.append(self.spawn([*gate_, '--workdir', str(tree)]))
            self.assertTrue(select.select([fd], [], [], 60)[0])
            self.assertEqual(os.read(fd, 9).decode().strip(), name)
        for job, code in zip(jobs, codes):
            out, err = job.communicate(f'{code}\n'.encode(), timeout=60)
            self.assertEqual(job.returncode, 2 * code, (out, err))
        os.unlink(self.root / 'ready')

    def test_r8_two_phases_at_once(self):
        tree = self.topic()
        for codes in ((0, 0), (0, 1), (1, 0)):
            for place in (self.root, tree):
                write(place / CACHE, dict(one='a'*64, two='b'*64, other='c'*64))
            self.ends((self.root, tree), ('one', 'two'), codes)
            self.assertEqual({k for k, v in self.kept(self.root).items() if v != 'b'*64}, {'other', *['one'][codes[0]:]})
            self.assertEqual({k for k, v in self.kept(tree).items() if v != 'a'*64}, {'other', *['two'][codes[1]:]})
            write(tree / CACHE, dict(one='a'*64, two='b'*64, other='c'*64))
            self.ends((tree, tree), ('one', 'two'), codes)
            self.assertEqual(set(self.kept(tree)), {'other', *['one'][codes[0]:], *['two'][codes[1]:]})
            self.assertNotIn('a'*64, self.kept(tree).values())

    def test_r8_two_looks_at_the_phases_at_once(self):
        self.make()
        names = [f'n{i}' for i in range(8)]
        for name in names:
            write(self.root / f'specs/{name}/tasks.md', '## A\n- [x] T1 a\n')
        jobs = [self.spawn([phase.PROBE, 'finished', f'specs/{name}/tasks.md']) for name in names]
        for job in jobs:
            job.communicate(timeout=60)
            self.assertEqual(job.returncode, 3)
        self.assertEqual(json.loads((self.root / STATE).read_bytes()), {name: ['A'] for name in names})

    def test_r4_tasks_that_are_not_seen(self):
        self.make()
        tasks = self.root / 'specs/F-1-one/tasks.md'
        ask = lambda code: self.call('finished', 'specs/F-1-one/tasks.md', prefix=[phase.PROBE], code=code)
        write(self.root / 'feature_list.json', dict(features=[dict(id='F-1', name='one')]))
        self.assertEqual(ask(0).stdout, '["one", []]\n', 'a file that was deleted has no phase')
        write(tasks, '## A\n- [x] T1 a\n')
        self.assertEqual(ask(3).stdout, '["one", ["A"]]\n')
        self.assertEqual(ask(0).stdout, '["one", []]\n', 'said once')
        (self.root / STATE).unlink()
        for end in ('-', '- ', '2. ', '- [', '- [ ', '- [x', '- [ ]', '  2) [X]'):
            write(tasks, '## A\n- [x] T1 a\n' + end)
            self.assertIn('tasks.md is cut', ask(2).stderr)
        write(tasks, '## A\n- [x] T1 a')
        ask(3)
        (self.root / STATE).unlink()
        write(self.root / 'real', '## A\n- [x] T1 a\n')
        tasks.unlink()
        tasks.symlink_to('../../real')
        ask(3)
        (self.root / 'real').unlink()
        self.assertIn('link to nothing', ask(2).stderr)
        tasks.unlink()
        tasks.mkdir()
        self.assertIn('Is a directory', ask(2).stderr)
        tasks.rmdir()
        write(tasks, '## A\n- [x] T1 a\n')
        write(self.root / 'feature_list.json', '{')
        self.assertIn('feature_list.json is not valid', ask(2).stderr)

    def test_r4_worktrees_that_are_not_seen(self):
        self.make('branch-worktree')
        ask = lambda code: self.call('worktree', 'one', prefix=[phase.PROBE], code=code)
        self.assertEqual(json.loads(ask(3).stdout), str(self.world / 'topic'))
        record = self.root / 'progress/work/one.json'
        for text in ('{', '[]', '\0'):
            write(record, text)
            self.assertIn('is not a JSON object', ask(2).stderr)
        record.chmod(0)
        self.assertIn('Permission denied', ask(2).stderr)
        record.unlink()
        real = shutil.which('git', path=self.env['PATH'])
        write(self.world / 'bin/git', f'#!/bin/sh\ncase "$*" in *worktree*) exit 9;; esac\nexec {real} "$@"\n', 0o755)
        failed = self.call('worktree', 'one', prefix=[phase.PROBE], code=2, PATH=f'{self.world}/bin:{self.env["PATH"]}')
        self.assertIn('git worktree list', failed.stderr)
        (self.root / '.git/HEAD').write_text('nonsense')
        self.assertIn('not a git repository', ask(2).stderr)
        shutil.rmtree(self.root / '.git')
        ask(0)

    def test_r2_r4_hooks_of_the_project(self):
        self.make()
        setup(self.root, hooks=[dict(event='on_phase_complete')])
        self.call()
        for body, mode in (('echo "$1 $FEATURE_NAME $PWD" > ran', 0o755), ('seq 20; echo last >&2; exit 4', 0o755), ('exit 1', 0o755),
                           ('for i in 1 2 3 4 5 6 7 8 9; do printf "%01000d\\n" $i; done; exit 1', 0o755),
                           ("printf '\\377'", 0o755), ('kill -9 $$', 0o755), ('true', 0o644)):
            with self.subTest(body=body, mode=mode):
                self.hook(body, mode)
                code, _, err = self.python('phase', '--feature-name', 'x')
                old = (self.root / 'ran').read_text()
                self.assertEqual(self.call('--feature-name', 'x', code=code).stderr, err)
                self.assertEqual((self.root / 'ran').read_text(), old)
        runner = self.root / 'hooks/run-hooks.sh'
        runner.unlink()
        for plant in (runner.mkdir, lambda: os.mkfifo(runner), lambda: runner.symlink_to('gone')):
            plant()
            self.assertIn('run-hooks.sh', self.call(code=1).stderr)
            runner.rmdir() if runner.is_dir() else runner.unlink()

    def test_r8_a_stop_ends_the_hook_and_the_check(self):
        self.make()
        fd = fifo(self, 'ready')
        # What the hook started is of its group.
        self.hook('(trap "" TERM; exec cat <ready2) & echo $$ $! > ready; wait')
        fifo(self, 'ready2')
        wait = dict(PHASE, id='w', command=['sh', '-c', 'echo $$ $$ > ready; exec cat'], paths=['a'])
        for checks in ([], [wait]):
            setup(self.root, *checks, hooks=[dict(event='on_phase_complete')])
            job = self.spawn(phase.GATE)
            self.assertTrue(select.select([fd], [], [], 60)[0])
            children = [int(pid) for pid in os.read(fd, 40).split()]
            job.send_signal(signal.SIGTERM)
            job.wait(timeout=60)
            self.assertEqual(job.returncode, 143)
            for child in children:
                with self.assertRaises(ProcessLookupError):
                    os.kill(child, 0)
            self.assertFalse(self.cache.exists() and self.kept(self.root))

    def test_r2_sweeps_stacks_only_for_a_check_that_names_one(self):
        self.make()
        stack = dict(id='db', up=['true'], down=['touch', 'swept'])
        check = dict(PHASE, id='a', command=['true'])
        with sp.Popen(['true']) as child:
            child.wait(timeout=60)
        registry = self.world / 'tmp' / f'harness-checks-{os.getuid()}' / 'stacks.json'
        registry.parent.mkdir(mode=0o700)
        write(registry, [dict(pid=child.pid, root=str(self.root), name='old', down=stack['down'])], 0o600)
        setup(self.root, check, test_stacks=[stack])
        self.assertEqual(self.call().stderr, '')
        self.assertFalse((self.root / 'swept').exists())
        setup(self.root, dict(check, stack='db'), test_stacks=[stack])
        self.assertIn('stopped stack old', self.call().stderr)

    def test_r2_options_and_closed_outputs(self):
        self.make()
        setup(self.root, dict(PHASE, id='a', command=['false']))
        for args in (['--ro'], ['--bad'], ['--f', 'x'], ['x'], ['--json=1']):
            done = self.call(*args, code=2)
            self.assertEqual(done.stdout, '', args)
            self.assertRegex(done.stderr, '^(unrecognized arguments|--root: expected)', args)
        self.call('--file', 'x', '--changed', '--hook', code=2)
        reader, writer = os.pipe()
        os.close(reader)
        self.addCleanup(os.close, writer)
        for args, code in ((['--json'], 1), ([], 2)):
            done = sp.run([*phase.GATE, *args], cwd=self.root, env=self.env, stdout=writer, stderr=writer, timeout=60)
            self.assertEqual(done.returncode, code)

    def test_r2_log_over_its_budget_is_advice(self):
        self.make()
        setup(self.root, dict(PHASE, id='a', command=['true']))
        write(self.root / 'progress/impl_x.md', '## Phase 1\n' + 'line\n' * 60)
        write(self.root / 'feature_list.json', dict(features=[dict(name='x', status='in_progress')]))
        for args in (['--feature-name', 'x'], [], ['--feature-name', '']):
            code, _, err = self.python('phase', *args)
            self.assertIn('has 61 lines', err)
            self.assertEqual(self.call(*args, code=code).stderr, err)
        self.assertEqual(self.json('--feature-name', 'x')['findings'], [])

    # The three remarks of the second read of phase 8.

    def test_r2_keys_sort_by_code_point(self):
        self.make()
        value = {k: 1 for k in ('\udcff', '\ud800', '\ue000', '\uffff', '\U0001f600', '\U0010f7ff', '\U0010ffff', '\ud7ff', 'a\udc80',
                               'a\ue000', 'a', '')}
        self.call('record', json.dumps(value), prefix=[phase.PROBE])
        self.assertEqual((self.root / '.harness/time').read_text(), json.dumps(value, sort_keys=True, indent=1) + '\n')

    def test_r4_a_note_of_an_ignored_folder_is_one_line(self):
        self.make('normal')
        name = 'x\n[PASS] forged'
        (self.root / name).mkdir(mode=0)
        self.stack.callback((self.root / name).chmod, 0o700)
        write(self.root / '.gitignore', 'x*\n')
        done = sp.run([phase.GATE[0], 'project-checks', '--root', '.'], cwd=self.root, env=self.env, capture_output=True, text=True, timeout=60)
        self.assertEqual((done.returncode, done.stderr), (0, "[NOTE] skipping unreadable directory ignored by Git: 'x\\n[PASS] forged'\n"))

    def moment(self, root, when, change, back='', **check):
        """Whether it passed, how many passes it left, and what the command read."""
        one = dict(dict(id='a', command=['true'], paths=['input', 'n*']), **check)
        env = dict(HARNESS_ONE=json.dumps(one), HARNESS_CHANGE=change, HARNESS_BACK=back)
        out = self.call('moments', when, prefix=[phase.PROBE], cwd=root, **env).stdout.splitlines()
        succeeded, count = out[0].split()
        used = root / 'used'
        return succeeded == 'true', int(count), used.read_text() if used.exists() else None

    def test_r8_an_input_that_changes_before_the_command_leaves_no_pass(self):
        changes = ('printf new > input', 'printf new > i2; mv i2 input', 'rm input; printf new > input',
                   'printf new > input; touch -r keep input', 'touch new', 'chmod 0 input', 'touch input')
        back = 'rm -f new; chmod 600 input; printf old > input'
        # Before the command is given: seen by the marks, also when the bytes come back later. Nothing runs.
        rows = [('prepared', change, back, {}, (False, 0, None)) for change in changes[:6]]
        rows += [('prepared', changes[6], '', {}, (True, 1, 'old')), ('never', '', '', {}, (True, 1, 'old')),
                 ('prepared', changes[0], '', dict(paths=None), (True, 0, 'new'))]
        # After the last look and before the command reads: only the bytes after it tell.
        rows += [('started', change, '', {}, (True, 0, 'new')) for change in changes[:3]]
        roots = []
        for _ in rows:
            self.make()
            for name in ('input', 'keep'):
                write(self.root / name, 'old')
                os.utime(self.root / name, (1, 1))
            roots.append(self.root)
        # What was read is used again only for a file that is not of the last two seconds.
        born = max((root / 'input').stat().st_ctime for root in roots)
        while time.time() < born + 2.1:
            time.sleep(.05)
        for root, (when, change, back, check, expected) in zip(roots, rows):
            with self.subTest(when=when, change=change, check=check):
                self.assertEqual(self.moment(root, when, change, back, **check), expected)


if __name__ == '__main__':
    unittest.main()
