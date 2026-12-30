"""FEAT-024 R2, R3. Ask the filesystem, command and Git about the inputs, before asking a gate."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import unittest

from . import gates, machine, observe, projects


class GateProjects(unittest.TestCase):
    def make(self, name):
        projects.need(name)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        base = Path(folder.name).resolve()
        projects.prepare(base / 'seed', name)
        self.world = base / 'copy'
        observe.copy(base / 'seed', self.world)
        self.root = self.world / 'project'
        self.home = self.world / 'home'
        self.env = observe.environment(self.world)
        return self.root

    def git(self, *args):
        return subprocess.check_output(['git', *args], cwd=self.root, env=self.env, timeout=5)

    def call(self, *args, **env):
        return subprocess.run(args, cwd=self.root, env=dict(self.env, **env), timeout=5, capture_output=True)

    def manifest(self, kind):
        self.make(kind)
        return json.loads((self.root / '.agents/agentic.json').read_bytes())

    def feature(self, kind):
        self.make(kind)
        return json.loads((self.root / 'feature_list.json').read_bytes())['features'][0]

    def test_r2_repeatable_including_git_and_private_homes(self):
        for kind in sorted(gates.PROJECTS):
            with self.subTest(kind=kind):
                self.make(kind)
                other = self.world.parent / 'other'
                projects.prepare(other, kind)
                self.assertEqual(observe.snapshot(self.world), observe.snapshot(other))
                self.assertEqual(self.env['HOME'], str(self.home))
        # In a depth-one clone Git sees only the tip, with the time of change 2.
        self.make('shallow')
        self.assertEqual(self.git('log', '-1', '--format=%cn %ce %ct'), b'A a@example.invalid 1766318402\n')
        self.assertEqual(self.git('config', '--list'), self.git('config', '--local', '--list'))

    def test_r3_lfs_round_trip_required_and_missing(self):
        for name in ('lfs', 'lfs-missing'):
            path = self.make(name) / 'a.txt'
            self.assertEqual(self.git('config', 'filter.large.required'), b'true\n')
            self.assertEqual(self.git('check-attr', 'filter', 'a.txt'), b'a.txt: filter: large\n')
            self.assertEqual(path.read_bytes(), b'a\n')
            self.assertIn(b'oid sha256:' + hashlib.sha256(path.read_bytes()).hexdigest().encode(), self.git('show', 'HEAD:a.txt'))
            if name == 'lfs':
                self.assertEqual(self.git('status', '--porcelain'), b'')
                self.assertEqual(self.git('cat-file', '--filters', 'HEAD:a.txt'), path.read_bytes())
                self.git('worktree', 'add', '--detach', '-q', '../verify', 'HEAD')
                self.assertEqual((self.world / 'verify/a.txt').read_bytes(), path.read_bytes())
                self.assertEqual(self.git('-C', '../verify', 'status', '--porcelain'), b'')
                path.write_bytes(b'changed\n')
                self.assertIn(b'a.txt', self.git('status', '--porcelain'))
            else:
                self.assertFalse((self.home / 'lfs').exists())
                result = self.call('git', 'status', '--porcelain')
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(b'lfs', result.stderr)

    def test_r3_attributes_skip_shallow_submodule_and_absence(self):
        path = self.make('crlf') / 'a.txt'
        self.assertEqual((self.git('show', 'HEAD:a.txt'), path.read_bytes()), (b'a\n', b'a\r\n'))
        self.assertIn(b'attr/text eol=crlf', self.git('ls-files', '--eol', 'a.txt'))
        self.assertEqual(self.git('status', '--porcelain'), b'')
        path = self.make('skip-worktree') / 'a.txt'
        self.assertEqual(self.git('ls-files', '-v', 'a.txt'), b'S a.txt\n')
        self.assertNotEqual(path.read_bytes(), self.git('show', 'HEAD:a.txt'))
        self.assertEqual(self.git('status', '--porcelain'), b'')
        self.make('shallow')
        self.assertEqual(self.git('rev-parse', '--is-shallow-repository'), b'true\n')
        self.assertEqual(self.git('rev-list', '--count', 'HEAD'), b'1\n')
        self.assertIn(b'\nparent ', self.git('cat-file', '-p', 'HEAD'))
        self.make('dirty-submodule')
        self.assertTrue(self.git('ls-tree', 'HEAD', 'child').startswith(b'160000 commit '))
        self.assertEqual(self.git('status', '--porcelain'), b' M child\n')
        self.assertEqual(self.git('-C', 'child', 'diff', '--name-only'), b'a.txt\n')
        self.make('no-git')
        self.assertNotEqual(self.call('git', 'rev-parse', '--git-dir').returncode, 0)

    def test_r2_installation_and_program(self):
        start = {'check.sh', '.agents/program/run.sh', '.agents/program/source', '.agents/bootstrap.sh',
                 '.harness/installed.json', '.agents/agentic.json'}
        for name in ('tracked', 'ignored', 'part-ignored', 'store-missing', 'store-other'):
            with self.subTest(name=name):
                self.make(name)
                tracked = set(self.git('ls-files').decode().splitlines()) & start
                ignored = set(self.call('git', 'check-ignore', *sorted(start)).stdout.decode().splitlines())
                expected = {'check.sh'} if name == 'part-ignored' else set() if name == 'ignored' else start
                self.assertEqual((tracked, ignored), (expected, start - expected))
                source = (self.root / '.agents/program/source').read_bytes()
                answer = self.call('./.agents/bootstrap.sh', 'program', '--version')
                if name == 'store-missing':
                    self.assertEqual(answer.returncode, 2)
                    self.assertIn(b'is missing', answer.stderr)
                else:
                    self.assertEqual(answer.returncode, 0, answer.stderr)
                    self.assertEqual(answer.stdout, b'smff ' + (b'b'*64 + b'\n' if name == 'store-other' else source))
        self.make('update-cut')
        journal = json.loads((self.root / '.harness/backups/one/journal.json').read_bytes())
        self.assertEqual(journal['state'], 'started')
        for change, when in zip(journal['actions'], ('after', 'before'), strict=True):
            self.assertNotEqual(change['before'], change['after'])
            self.assertEqual(hashlib.sha256((self.root / change['path']).read_bytes()).hexdigest(), change[when])

    def test_r2_declared_commands_and_errors(self):
        commands = self.manifest('checks')['quality_checks']
        self.assertEqual([self.call(*c['command']).returncode for c in commands], [0, 0, 1])
        [check] = self.manifest('tool-missing')['quality_checks']
        self.assertTrue(check['required'])
        with self.assertRaises(FileNotFoundError):
            self.call(*check['command'])
        self.assertEqual(self.manifest('bad-check')['quality_checks'][0]['command'], [])
        ids = [row['id'] for row in self.manifest('duplicate')['quality_checks']]
        self.assertEqual(ids, ['twice', 'twice'])
        self.assertEqual(self.manifest('no-checks')['quality_checks'], [])
        parts = self.manifest('parts')
        self.assertTrue(parts['check_plan']['enabled'])
        first, split = parts['quality_checks']
        self.assertEqual((first['group'], split['group'], split['needs']), ('prep', 'suite', [first['id']]))
        answers = [self.call(*(arg.format(part=i, parts=split['parts']) for arg in split['command'])).stdout
                   for i in range(1, split['parts'] + 1)]
        self.assertEqual(answers, [b'1/2', b'2/2'])

    def test_r2_stack_lifetime_and_fifty_mb(self):
        decl = self.manifest('stack')
        [stack], [check] = decl['test_stacks'], decl['quality_checks']
        self.assertEqual(check['stack'], stack['id'])
        self.assertNotEqual(self.call(*check['command']).returncode, 0)
        up = self.call(*stack['up'], HARNESS_STACK_NAME='private')
        self.assertEqual(up.returncode, 0)
        self.assertEqual(self.call(*check['command'], **dict([up.stdout.decode().strip().split('=')])).returncode, 0)
        self.assertEqual(self.call(*stack['down'], HARNESS_STACK_NAME='private').returncode, 0)
        self.assertFalse((self.home / 'up').exists())
        [large] = self.manifest('output')['quality_checks']
        with subprocess.Popen(large['command'], cwd=self.root, env=self.env, stdout=subprocess.PIPE) as proc:
            self.assertEqual(int(subprocess.check_output(['wc', '-c'], stdin=proc.stdout, timeout=5)), 50_000_000)
            self.assertEqual(proc.wait(timeout=5), 0)

    def test_r2_states_hook_and_edited_spec(self):
        for status in ('pending', 'spec_ready', 'in_progress', 'blocked', 'done'):
            self.assertEqual(self.feature(status)['status'], status)
            if status == 'done':
                self.assertIn(b'[x]', (self.root / 'specs/F-1-one/tasks.md').read_bytes())
        self.assertEqual(self.feature('hook-cut')['pending_hook'],
                         dict(event='on_review_start', state='started', target='in_progress', recovery='human-confirmation-required'))
        [hook] = self.manifest('hook-fail')['hooks']
        self.assertEqual(hook['on_failure'], 'error')
        self.assertTrue(os.access(self.root / hook['script'], os.X_OK))
        self.assertEqual(self.call('./hooks/run-hooks.sh', hook['event']).returncode, 7)
        self.assertEqual((self.home / 'called').read_text(), 'on_review_start\n')
        good = self.feature('in_progress')['spec_approval']
        parts = [(self.root / 'specs/F-1-one' / name).read_bytes() for name in ('requirements.md', 'design.md')]
        digest = hashlib.sha256(b'harness-sdd-spec-v1\0')
        for part in parts:
            digest.update(len(part).to_bytes(8, 'big'))
            digest.update(part)
        self.assertEqual(good['spec_digest'], digest.hexdigest())
        self.assertEqual(self.feature('spec-edited')['spec_approval'], good)
        self.assertNotEqual((self.root / 'specs/F-1-one/design.md').read_bytes(), parts[1])

    def test_r2_review_of_earlier_code(self):
        self.assertEqual(self.feature('review-stale')['proofs'], 1)
        review = json.loads((self.root / 'progress/proofs/one.json').read_bytes())['review']
        self.assertEqual(review['decision'], 'approved')
        self.assertEqual(review['revision'], self.git('rev-parse', 'feat/one^').decode().strip())
        self.assertEqual(self.git('diff', '--name-only', review['revision'], 'feat/one'), b'two\n')
        reviewed = self.git('ls-tree', '-r', '-z', review['revision'], '--', '.agents', 'a.txt', 'one')
        self.assertEqual(review['code'], hashlib.sha256(reviewed).hexdigest())

    def test_r2_approval_covers_the_tasks(self):
        for kind in ('in_progress', 'done', 'merged'):
            approval = self.feature(kind)['spec_approval']
            tasks = (self.root / 'specs/F-1-one/tasks.md').read_bytes().replace(b'[x]', b'[ ]')
            self.assertEqual(approval['task_digest'], hashlib.sha256(b'harness-sdd-tasks-v1\0' + tasks).hexdigest())

    def test_r2_resume_returns_to_the_previous_state(self):
        self.assertEqual(self.feature('blocked')['blocked_from'], 'in_progress')

    def test_r2_start_of_the_reviewed_work(self):
        self.make('review-stale')
        proof = json.loads((self.root / 'progress/proofs/one.json').read_bytes())
        self.assertEqual(proof['since'], self.git('rev-parse', 'feat/one~2').decode().strip())

    def test_r2_recovery_can_restore_the_exact_originals(self):
        backup = self.make('update-cut') / '.harness/backups/one'
        self.assertEqual((backup / 'installed.json').read_bytes(), (self.root / '.harness/installed.json').read_bytes())
        actions = json.loads((backup / 'journal.json').read_bytes())['actions']
        self.assertEqual([a['path'] for a in actions], ['check.sh', '.agents/program/source'])
        for change in actions:
            path = backup / 'before' / change['path']
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), change['before'])
            self.assertEqual(os.access(path, os.X_OK), change['path'] == 'check.sh')

    def test_r2_receipts(self):
        for name in ('merged', 'fast-forward', 'squashed', 'rebased', 'resolved'):
            with self.subTest(name=name):
                self.make(name)
                tip = self.git('rev-parse', 'feat/one').strip()
                parents = self.git('log', '-1', '--format=%P', 'main').split()
                self.assertEqual(self.git('show', 'main:two'), b'second\n')
                if name in ('merged', 'resolved'):
                    self.assertEqual(parents[1:], [tip])
                    result = self.call('git', 'merge-tree', '--write-tree', 'main^1', 'main^2')
                    if name == 'merged':
                        self.assertEqual(result.returncode, 0)
                        self.assertEqual(result.stdout, self.git('rev-parse', 'main^{tree}'))
                    else:
                        self.assertEqual(result.returncode, 1)
                        self.assertIn(b'a.txt', result.stdout)
                        self.assertEqual(self.git('show', 'main:a.txt'), b'resolved by hand\n')
                elif name == 'fast-forward':
                    self.assertEqual(self.git('rev-parse', 'main').strip(), tip)
                    self.assertEqual(len(parents), 1)
                else:
                    self.assertEqual(len(parents), 1)
                    self.assertEqual(self.git('rev-list', '--count', 'feat/one..main'), b'2\n' if name == 'squashed' else b'3\n')
                    self.assertEqual(self.git('diff', '--name-only', 'feat/one', 'main'), b'other\n')
                    self.assertEqual(self.git('cherry', 'main', 'feat/one').count(b'- '), 0 if name == 'squashed' else 2)
        self.make('two-mains')
        self.assertNotEqual(self.git('rev-parse', 'main'), self.git('rev-parse', 'master'))
        self.make('branch-worktree')
        self.assertEqual(self.git('-C', '../topic', 'branch', '--show-current'), b'feat/one\n')
        self.assertEqual(self.git('-C', '../topic', 'status', '--porcelain'), b'')
        self.assertIn(os.fsencode(self.world / 'topic'), self.git('worktree', 'list', '--porcelain'))

    def test_r2_both_tips_have_full_runs_and_the_review_names_the_branch_tip(self):
        for name in ('merged', 'fast-forward', 'squashed', 'rebased', 'resolved', 'lost'):
            with self.subTest(name=name):
                root = self.make(name)
                proof = json.loads((root / 'progress/proofs/one.json').read_bytes())
                kept = json.loads((root / '.git/smff/checks.json').read_bytes())
                self.assertEqual(proof['since'], self.git('rev-parse', 'feat/one~2').decode().strip())
                self.assertEqual(proof['review']['revision'], self.git('rev-parse', 'feat/one').decode().strip())
                for branch in ('main', 'feat/one'):
                    tree = self.git('ls-tree', '-r', '-z', branch, '--', '.agents', 'a.txt', 'check.sh', 'one', 'two', 'other')
                    code = hashlib.sha256(tree).hexdigest()
                    self.assertIs(kept[code]['full'], True)
                    if branch == 'feat/one':
                        self.assertEqual(proof['review']['code'], code)
                if name == 'lost':
                    self.git('merge-base', '--is-ancestor', 'feat/one', 'main')
                    self.assertEqual(self.git('diff', '--name-status', 'feat/one', 'main'), b'D\tone\n')

    def test_r2_two_languages_hold_the_real_locks(self):
        for kind, relative in [('turn-held', f'tmp/harness-checks-{os.getuid()}/checks.gate'),
                               ('lock-held', 'project/progress/work/.workflow.lock'), ('tree-held', 'verify/tree.lock')]:
            self.make(kind)
            for language in ('python', 'rust'):
                with self.subTest(kind=kind, language=language), (self.world / relative).open('r+') as lock:
                    with machine.held(self.world, kind, language):
                        with self.assertRaises(BlockingIOError):
                            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def test_r2_old_queue_and_moving_line(self):
        self.make('old-queue')
        queue = json.loads((Path(self.env['HARNESS_VERIFY_DIR']) / 'queue.json').read_bytes())
        self.assertEqual(len(queue), 3)
        self.assertEqual([q['commit'] for q in queue], self.git('rev-list', '--reverse', 'HEAD').decode().splitlines())
        self.make('moving-main')
        old = self.git('rev-parse', 'main')
        with machine.Barrier(self.world) as barrier:
            check = subprocess.Popen(['./check.sh'], cwd=self.root, env=self.env)
            try:
                self.assertEqual(barrier.wait(), check.pid)
                self.assertEqual(self.git('rev-parse', 'main'), old)
                self.git('merge', '--ff-only', 'next-tip')
                self.assertNotEqual(self.git('rev-parse', 'main'), old)
                self.assertIsNone(check.poll())
                barrier.release()
                self.assertEqual(check.wait(timeout=5), 0)
                self.assertEqual(self.call('./check.sh').returncode, 0)
            finally:
                check.kill()
                check.wait()

    def test_r2_unattended_verification_moves_once(self):
        self.make('moving-main')
        self.assertNotEqual(self.git('rev-parse', 'main'), self.git('rev-parse', 'next-tip'))
        self.assertEqual(self.call('./check.sh').returncode, 0)
        self.assertEqual(self.git('rev-parse', 'main'), self.git('rev-parse', 'next-tip'))
        self.assertEqual(self.call('./check.sh').returncode, 0)

    def test_r2_blocked_check_and_orphan_have_a_barrier(self):
        for kind in ('hang', 'leftover'):
            [check] = self.manifest(kind)['quality_checks']
            with machine.Barrier(self.world) as barrier:
                proc = subprocess.Popen(check['command'], cwd=self.root, env=self.env, start_new_session=True)
                try:
                    pid = barrier.wait()
                    if kind == 'hang':
                        self.assertEqual(proc.pid, pid)
                        self.assertIsNone(proc.poll())
                    else:
                        self.assertNotEqual(proc.pid, pid)
                        self.assertEqual(proc.wait(timeout=5), 0)
                        self.assertEqual(os.getpgid(pid), proc.pid)
                    barrier.release()
                    self.assertEqual(proc.wait(timeout=5), 0)
                finally:
                    if proc.poll() is None:
                        os.killpg(proc.pid, signal.SIGKILL)
                        proc.wait()
