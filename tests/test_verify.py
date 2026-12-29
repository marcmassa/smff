"""Full verification on this machine: a reused tree outside the repository, the harness copied in, results by commit."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

from m1_support import ROOT, RepositoryTest

sys.path.insert(0, str(ROOT / '.agents/lib'))

import check_resources  # noqa: E402
import verify  # noqa: E402

FAKE_CHECK = '''#!/bin/sh
{
  echo "args $*"
  echo "pool $HARNESS_CHECK_POOL background $HARNESS_CHECK_BACKGROUND"
  echo "wait $HARNESS_CHECK_WAIT_SECONDS"
  echo "outputs $HARNESS_CHECK_LOG_DIR"
  echo "target $CARGO_TARGET_DIR"
  echo "app $(cat src/app.txt)"
  echo "spec $(cat specs/F-1/tasks.md)"
  echo "secret $(cat .env 2>/dev/null || echo absent)"
  echo "stale $(cat stale.txt 2>/dev/null || echo absent)"
  echo "kept $(cat target/build.txt 2>/dev/null || echo absent)"
  echo "gitdir ${GIT_DIR:-none} ${GIT_INDEX_FILE:-none}"
} > run.txt
cat run.txt
mkdir -p target && echo built > target/build.txt
echo leftover > stale.txt
[ -f .agents/fail ] && mkdir -p "$HARNESS_CHECK_LOG_DIR" && echo whole > "$HARNESS_CHECK_LOG_DIR/unit.log" && exit 1
exit 0
'''


class VerifyTest(RepositoryTest):
    def setUp(self):
        super().setUp()
        self.place = tempfile.TemporaryDirectory()
        self.addCleanup(self.place.cleanup)
        patcher = mock.patch.dict(os.environ, {'HARNESS_VERIFY_DIR': self.place.name})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.git('init', '-q')
        self.write('.gitignore', '/check.sh\n/.agents/\n/specs/\n.env\n/dist/\nrun.txt\nstale.txt\ntarget/\n')
        self.write('src/app.txt', 'one')
        self.git('add', '-A')
        self.git('commit', '-q', '-m', 'one')
        self.write('check.sh', FAKE_CHECK)
        (self.root / 'check.sh').chmod(0o755)
        self.write('.agents/agentic.json', '{}')
        self.write('specs/F-1/tasks.md', 'tasks')
        self.write('.env', 'TOKEN=x')
        self.write('dist/app.js', 'built')

    def git(self, *args):
        return subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@example.com'] + list(args),
                              cwd=str(self.root), check=True, stdout=subprocess.PIPE,
                              universal_newlines=True).stdout.strip()

    def write(self, relative, content):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding='utf-8')

    def tree(self):
        return Path(self.place.name).resolve() / 'tree'

    def seen(self):
        return dict(line.split(' ', 1) for line in (self.tree() / 'run.txt').read_text().splitlines())

    def run_verify(self, *args):
        out = io.StringIO()
        code = verify.run(self.root, *args, out=out)
        return code, out.getvalue()

    def test_a_commit_is_verified_in_a_tree_outside_the_repository_with_the_harness_copied_in(self):
        code, said = self.run_verify()
        self.assertEqual(code, 0)
        seen = self.seen()
        self.assertEqual(seen['args'], '--full --quiet')
        self.assertEqual(seen['pool'], 'verify background 1')
        self.assertEqual(seen['wait'], str(check_resources.WAIT_LIMITS['verify']), 'it may wait for another project')
        self.assertEqual(seen['target'], str(self.tree() / 'target'), 'never the working tree build output')
        self.assertEqual((seen['app'], seen['spec']), ('one', 'tasks'))
        self.assertEqual(seen['secret'], 'absent', 'an ignored file the harness does not need is not copied')
        self.assertFalse((self.tree() / 'dist').exists())
        head = self.git('rev-parse', 'HEAD')
        record = verify.results(self.root)[head]
        self.assertEqual((record['result'], record['exit']), ('pass', 0))
        self.assertIn('args --full --quiet', Path(record['log']).read_text())
        self.assertIn('[PASS] full verification of {}'.format(head[:12]), said)
        self.assertEqual(verify.status(self.root, out=io.StringIO()), 0)

    def test_the_tree_is_reused_its_build_output_kept_and_everything_else_reset(self):
        self.run_verify()
        self.write('src/app.txt', 'two')
        self.git('commit', '-q', '-am', 'two')
        self.write('specs/F-1/tasks.md', 'tasks, changed')
        self.run_verify()
        seen = self.seen()
        self.assertEqual((seen['app'], seen['spec']), ('two', 'tasks, changed'))
        self.assertEqual(seen['kept'], 'built', 'the build output of the last run is reused')
        self.assertEqual(seen['stale'], 'absent', 'what the last run left is cleaned')

    def test_a_failure_is_recorded_with_the_tail_of_its_log(self):
        self.write('.agents/fail', '')
        code, said = self.run_verify()
        self.assertEqual(code, 1)
        self.assertIn('[FAIL] full verification of', said)
        self.assertIn('args --full --quiet', said, 'the tail of the log is shown')
        kept = verify.home(self.root) / 'logs' / self.git('rev-parse', 'HEAD') / 'unit.log'
        self.assertEqual(self.seen()['outputs'], str(kept.parent))
        self.assertIn('[INFO] whole output of a failed check: {}'.format(kept), said)
        (kept.parent / 'old.log').write_text('from an earlier run of the commit')
        self.run_verify()
        self.assertFalse((kept.parent / 'old.log').exists(), 'each run starts with its own outputs')
        self.assertEqual(verify.status(self.root, out=io.StringIO()), 1)
        self.write('src/app.txt', 'three')
        self.git('commit', '-q', '-am', 'three')
        self.assertEqual(verify.status(self.root, out=io.StringIO()), 3, 'a new commit has no result')

    def test_queued_commits_are_verified_once_oldest_first_and_the_queue_empties(self):
        first = self.git('rev-parse', 'HEAD')
        self.run_verify()
        self.write('src/app.txt', 'two')
        self.git('commit', '-q', '-am', 'two')
        second = verify.queue(self.root)
        verify.queue(self.root, first)
        verify.queue(self.root)
        self.assertEqual([item['commit'] for item in verify.queued(self.root)], [second, first])
        with mock.patch.object(verify, 'run', wraps=verify.run) as running:
            self.assertEqual(verify.drain(self.root, out=io.StringIO()), 0)
        self.assertEqual([call.args[1] for call in running.call_args_list], [second], 'first was verified already')
        self.assertEqual(verify.queued(self.root), [])

    def test_a_tree_inside_the_repository_or_a_foreign_directory_is_refused(self):
        with self.assertRaisesRegex(ValueError, 'outside the repository'):
            verify.prepare(self.root, self.git('rev-parse', 'HEAD'), self.root / 'inner')
        foreign = Path(self.place.name) / 'foreign'
        foreign.mkdir()
        (foreign / 'note.txt').write_text('mine')
        with self.assertRaisesRegex(ValueError, 'not a verification tree'):
            verify.prepare(self.root, self.git('rev-parse', 'HEAD'), foreign)
        self.assertEqual((foreign / 'note.txt').read_text(), 'mine')

    def test_a_queued_commit_contained_in_a_later_queued_commit_is_skipped(self):
        first = verify.queue(self.root)
        self.write('src/app.txt', 'two')
        self.git('commit', '-q', '-am', 'two')
        second = verify.queue(self.root)
        out = io.StringIO()
        with mock.patch.object(verify, 'run', wraps=verify.run) as running:
            verify.drain(self.root, out=out)
        self.assertEqual([call.args[1] for call in running.call_args_list], [second])
        self.assertIn('[SKIP] {} is contained in a later queued commit'.format(first[:12]), out.getvalue())
        self.assertEqual(verify.queued(self.root), [])

    def test_done_needs_head_or_a_commit_with_its_tree_to_have_passed_when_a_team_policy_and_the_manifest_ask(self):
        import workflow
        feature = {'id': 'F-1', 'name': 'one', 'status': 'in_progress', 'sdd': False}

        def refusal():
            """Why `done` is refused under a policy: this comes first, and with it the feature still lacks its work record."""
            with self.assertRaises(ValueError) as refused:
                workflow.validate_transition(feature, 'done', None, None, {'version': 1}, {'root': self.root})
            return str(refused.exception)
        lacking = refusal()
        self.assertNotIn('has not passed', lacking)
        self.write('.agents/agentic.json', json.dumps({'verification': {'require_full_before_done': True}}))
        self.assertIn('has not passed: run ./.agents/bootstrap.sh verify', refusal())
        self.run_verify()
        self.assertEqual(refusal(), lacking)
        self.git('commit', '-q', '--allow-empty', '-m', 'same tree, as a merge of a verified branch has')
        self.assertEqual(refusal(), lacking)
        self.write('src/app.txt', 'changed')
        self.git('commit', '-q', '-am', 'changed')
        self.assertIn('has not passed', refusal())
        self.write('.agents/fail', '')
        self.run_verify()
        self.assertIn('has not passed', refusal())
        self.write('.agents/agentic.json', json.dumps({'verification': {'require_full_before_done': 'yes'}}))
        self.assertIn('must be a boolean', refusal())

    def wait_for_the_drain(self, commit, seconds=60):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            if commit in verify.results(self.root):
                with verify._locked(verify.home(self.root), 'drain.lock', wait=False) as free:
                    if free:
                        return verify.results(self.root)[commit]
            time.sleep(0.2)
        log = verify.home(self.root) / 'drain.log'
        self.fail('no result for {}; drain log: {}'.format(commit, log.read_text() if log.exists() else 'none'))

    def test_a_commit_queues_itself_and_starts_a_drain_that_outlives_the_hook_and_ignores_git_variables(self):
        hooks = self.root / '.git' / 'hooks'
        hooks.mkdir(exist_ok=True)
        (hooks / 'post-merge').write_text('#!/bin/sh\necho mine\n')
        (hooks / 'post-commit').write_text('#!/bin/sh\nexport GIT_DIR="$(pwd)/.git" GIT_INDEX_FILE="$(pwd)/.git/index"\n'
                                           + verify.OLD_HOOK_LINES[0] + '\n')
        self.assertEqual(verify.install_hooks(self.root), ['post-commit', 'post-merge'])
        self.assertEqual(verify.install_hooks(self.root), [])
        merge = (hooks / 'post-merge').read_text().splitlines()
        self.assertEqual(merge, ['#!/bin/sh', 'echo mine', verify.HOOK_LINE])
        self.assertNotIn(verify.OLD_HOOK_LINES[0], (hooks / 'post-commit').read_text(), 'the old line is replaced')
        self.assertTrue(os.access(str(hooks / 'post-commit'), os.X_OK))
        self.write('.agents/bootstrap.sh', '#!/bin/sh\nshift\nexec python3 {} --root . "$@"\n'.format(
            ROOT / '.agents/lib/verify.py'))
        (self.root / '.agents/bootstrap.sh').chmod(0o755)
        branch = self.git('symbolic-ref', 'HEAD')
        self.write('src/app.txt', 'hooked')
        self.git('commit', '-q', '-am', 'hooked')
        head = self.git('rev-parse', 'HEAD')
        record = self.wait_for_the_drain(head)
        self.assertEqual(record['result'], 'pass', Path(record['log']).read_text())
        self.assertEqual(self.seen()['app'], 'hooked')
        self.assertEqual(self.git('symbolic-ref', 'HEAD'), branch, 'the working tree keeps its branch')
        self.assertEqual(self.git('status', '--porcelain', '--untracked-files=no'), '')
        self.assertEqual(verify.queued(self.root), [])
        self.git('config', 'core.hooksPath', 'githooks')
        self.assertEqual(verify.install_hooks(self.root), ['post-commit', 'post-merge'])
        self.assertTrue((self.root / 'githooks' / 'post-commit').exists())

    def test_the_worktrees_of_a_repository_share_one_place_and_each_commit_runs_from_the_worktree_that_queued_it(self):
        other = Path(self.place.name).resolve() / 'side'
        self.git('worktree', 'add', '-q', '-b', 'side', str(other))
        with mock.patch.dict(os.environ, {'XDG_CACHE_HOME': str(Path(self.place.name) / 'cache')}):
            os.environ.pop('HARNESS_VERIFY_DIR')
            self.assertEqual(verify.home(other), verify.home(self.root))
            self.assertEqual(verify.repository(other), self.root.resolve())
        def commit_in_side(text):
            (other / 'src/app.txt').write_text(text)
            subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@example.com', 'commit', '-q', '-am', text],
                           cwd=str(other), check=True)
            return verify.queue(other)

        (other / 'check.sh').write_text(FAKE_CHECK.replace('cat run.txt', 'echo from-side >> run.txt'))
        (other / 'check.sh').chmod(0o755)
        first = commit_in_side('side')
        self.assertEqual(verify.queued(self.root), [{'commit': first, 'root': str(other)}])
        with mock.patch.object(verify, 'run', wraps=verify.run) as running:
            self.assertEqual(verify.drain(self.root, out=io.StringIO()), 0)
        self.assertEqual([(Path(call.args[0]), call.args[1]) for call in running.call_args_list], [(other, first)])
        self.assertIn('from-side', (self.tree() / 'run.txt').read_text(), 'the harness of the worktree that queued')
        self.assertTrue(verify.passed(self.root, first)[0], 'a result is seen from every worktree')
        (other / 'check.sh').unlink()
        second = commit_in_side('side, no harness')
        with mock.patch.object(verify, 'run', wraps=verify.run) as running:
            self.assertEqual(verify.drain(other, out=io.StringIO()), 0)
        self.assertEqual([Path(call.args[0]) for call in running.call_args_list], [self.root.resolve()],
                         'a worktree without the harness borrows the main one')
        self.assertTrue(verify.passed(other, second)[0])

    def test_a_commit_that_cannot_run_is_recorded_as_failed_and_the_drain_goes_on(self):
        self.git('checkout', '-q', '-b', 'sibling')
        self.write('src/app.txt', 'sibling')
        self.git('commit', '-q', '-am', 'sibling')
        first = verify.queue(self.root)
        self.git('checkout', '-q', '-')
        self.write('src/app.txt', 'two')
        self.git('commit', '-q', '-am', 'two')
        second = verify.queue(self.root)
        outcomes = [ValueError('no check.sh to run'), 0]

        def running(*args, **kwargs):
            outcome = outcomes.pop(0)
            if isinstance(outcome, Exception):
                raise outcome
            return outcome
        out = io.StringIO()
        with mock.patch.object(verify, 'run', side_effect=running) as run:
            self.assertEqual(verify.drain(self.root, out=out), 2)
        self.assertEqual([call.args[1] for call in run.call_args_list], [first, second])
        self.assertIn('[FAIL] full verification of {}: no check.sh to run'.format(first[:12]), out.getvalue())
        self.assertEqual(verify.queued(self.root), [])

    def test_a_run_from_a_hook_ignores_the_location_variables_git_gave_the_hook(self):
        branch = self.git('symbolic-ref', 'HEAD')
        hooked = {'GIT_DIR': str(self.root / '.git'), 'GIT_INDEX_FILE': str(self.root / '.git' / 'index')}
        self.run_verify()
        self.write('src/app.txt', 'two')
        self.git('commit', '-q', '-am', 'two')
        with mock.patch.dict(os.environ, hooked):
            code, said = self.run_verify()
        self.assertEqual(code, 0, said)
        self.assertEqual(self.seen()['app'], 'two')
        self.assertEqual(self.seen()['gitdir'], 'none none', 'check.sh gets none of them')
        self.assertEqual(self.git('symbolic-ref', 'HEAD'), branch, 'the working tree keeps its branch')
        self.assertEqual(self.git('status', '--porcelain', '--untracked-files=no'), '')

    def test_a_drain_returns_at_once_while_another_drain_holds_the_repository(self):
        verify.queue(self.root)
        out = io.StringIO()
        with verify._locked(verify.home(self.root), 'drain.lock') as held, \
                mock.patch.object(verify, 'run') as running:
            self.assertTrue(held)
            self.assertEqual(verify.drain(self.root, out=out), 0)
        running.assert_not_called()
        self.assertIn('already running', out.getvalue())
        self.assertEqual(len(verify.queued(self.root)), 1, 'the commit waits for the running drain')

    def test_start_detaches_the_drain_from_the_caller_without_git_location_variables(self):
        with mock.patch.object(verify.subprocess, 'Popen') as popen, \
                mock.patch.dict(os.environ, {'GIT_DIR': '/elsewhere/.git', 'GIT_INDEX_FILE': '/elsewhere/index',
                                             'GIT_CONFIG_PARAMETERS': "'user.name=t'"}):
            verify.start(self.root)
        args, kwargs = popen.call_args
        self.assertEqual(args[0][-3:], ['--root', str(self.root.resolve()), '--drain'])
        self.assertTrue(kwargs['start_new_session'])
        self.assertIs(kwargs['stdin'], subprocess.DEVNULL)
        self.assertNotIn('GIT_DIR', kwargs['env'])
        self.assertNotIn('GIT_INDEX_FILE', kwargs['env'])
        self.assertIn('GIT_CONFIG_PARAMETERS', kwargs['env'], 'only the location variables go')

    def test_a_verification_tree_neither_queues_nor_drains(self):
        self.run_verify()
        self.assertTrue(verify.in_tree(self.tree()))
        self.assertEqual(self.git_in(self.tree(), 'status', '--porcelain'), '', 'the marker is ignored')
        out = io.StringIO()
        with mock.patch.object(verify, 'start') as starting, mock.patch('sys.stdout', out):
            self.assertEqual(verify.main(['--root', str(self.tree()), '--queue', '--start']), 0)
        starting.assert_not_called()
        self.assertIn('[SKIP] a verification tree does not queue', out.getvalue())
        self.assertEqual(verify.queued(self.root), [])
        self.assertEqual(verify.drain(self.tree(), out=io.StringIO()), 0)

    def git_in(self, directory, *args):
        return subprocess.run(['git'] + list(args), cwd=str(directory), check=True, stdout=subprocess.PIPE,
                              universal_newlines=True).stdout.strip()


if __name__ == '__main__':
    unittest.main()
