"""The local merge queue: main moves only to a merge commit that passed the full verification."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest import mock

from m1_support import ROOT, RepositoryTest

sys.path.insert(0, str(ROOT / '.agents/lib'))

import integrate  # noqa: E402
import proof_code  # noqa: E402
import proof_runs  # noqa: E402
import verify  # noqa: E402

FAKE_CHECK = '''#!/bin/sh
cat src/*.txt > seen.txt
grep -q broken src/*.txt && exit 1
exit 0
'''


class ReadTreeTests(RepositoryTest):
    def test_a_recursive_git_setting_does_not_make_the_dry_run_enter_a_submodule(self):
        def git(*args):
            return self.command('git', *args).stdout.strip()

        git('init', '-q')
        git('init', '-q', 'lib')  # no HEAD here, only the superproject's index knows the gitlink
        git('config', 'submodule.lib.active', 'true')
        git('config', 'submodule.recurse', 'true')
        (self.root / '.gitmodules').write_text('[submodule "lib"]\npath = lib\nurl = ./other\n')
        file = self.root / 'file'
        file.write_text('next')
        git('add', '.gitmodules', 'file')
        new = git('write-tree')
        file.write_text('original')
        git('add', 'file')
        git('update-index', '--add', '--cacheinfo', '160000,' + '1' * len(new) + ',lib')
        old = git('write-tree')
        self.assertIsNone(integrate.in_the_way(self.root, old, new))
        self.assertEqual(git('config', 'submodule.recurse'), 'true')
        file.write_text('unsaved')
        self.assertIn('file', integrate.in_the_way(self.root, old, new))
        self.assertEqual(file.read_text(), 'unsaved')


class IntegrateTest(RepositoryTest):
    def setUp(self):
        super().setUp()
        self.place = tempfile.TemporaryDirectory()
        self.addCleanup(self.place.cleanup)
        patcher = mock.patch.dict(os.environ, {'HARNESS_VERIFY_DIR': self.place.name})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.git('init', '-q', '-b', 'main')
        self.git('config', 'user.name', 't')
        self.git('config', 'user.email', 't@example.com')
        self.write('.gitignore', '/check.sh\n/.agents/\nseen.txt\n')
        self.write('src/a.txt', 'a\n')
        self.git('add', '-A')
        self.git('commit', '-q', '-m', 'start')
        self.write('check.sh', FAKE_CHECK)
        (self.root / 'check.sh').chmod(0o755)

    def git(self, *args, cwd=None):
        return subprocess.run(['git'] + list(args), cwd=str(cwd or self.root), check=True,
                              stdout=subprocess.PIPE, universal_newlines=True).stdout.strip()

    def write(self, relative, content):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding='utf-8')

    def branch(self, name, relative, content, base='main'):
        self.git('checkout', '-q', '-b', name, base)
        self.write(relative, content)
        self.git('add', '-A')
        self.git('commit', '-q', '-m', name)
        self.git('checkout', '-q', 'main')
        return self.git('rev-parse', name)

    def run_integrate(self, branch, **kwargs):
        out = io.StringIO()
        code = integrate.integrate(self.root, branch, out=out, **kwargs)
        return code, out.getvalue()

    def test_main_moves_to_the_verified_merge_commit_and_its_checkout_follows(self):
        old = self.git('rev-parse', 'main')
        tip = self.branch('feature', 'src/b.txt', 'b\n')
        code, said = self.run_integrate('feature', message='Merge the feature (F-1)')
        self.assertEqual(code, 0, said)
        merged = self.git('rev-parse', 'main')
        self.assertEqual(self.git('rev-list', '--parents', '-n', '1', merged).split()[1:], [old, tip])
        self.assertEqual(self.git('log', '-1', '--format=%s', merged), 'Merge the feature (F-1)')
        self.assertEqual((self.root / 'src/b.txt').read_text(), 'b\n', 'the checked-out main follows')
        self.assertTrue(verify.passed(self.root)[0])
        self.assertIn('[PASS] main moved to {}'.format(merged[:12]), said)
        self.assertEqual(self.run_integrate('feature')[0], 0)
        self.assertIn('already in main', self.run_integrate('feature')[1])

    def test_a_merge_that_fails_the_verification_or_does_not_merge_leaves_main_alone(self):
        old = self.git('rev-parse', 'main')
        self.branch('broken', 'src/b.txt', 'broken\n')
        code, said = self.run_integrate('broken')
        self.assertEqual((code, self.git('rev-parse', 'main')), (1, old))
        self.assertIn('failed the full verification; main stays at {}'.format(old[:12]), said)
        self.branch('one', 'src/a.txt', 'one\n')
        self.branch('two', 'src/a.txt', 'two\n')
        self.assertEqual(self.run_integrate('one')[0], 0)
        moved = self.git('rev-parse', 'main')
        code, said = self.run_integrate('two')
        self.assertEqual((code, self.git('rev-parse', 'main')), (1, moved))
        self.assertIn('does not merge cleanly into main: rebase it', said)
        self.assertEqual(self.git('status', '--porcelain', cwd=Path(self.place.name) / 'tree'), '',
                         'an aborted merge leaves the verification tree clean')

    def test_when_main_moves_during_the_verification_the_merge_is_built_again_on_the_new_tip(self):
        self.branch('feature', 'src/b.txt', 'b\n')
        real = verify.run_held
        calls = []

        def moving(root, rev, *args, **kwargs):
            calls.append(rev)
            if len(calls) == 1:
                self.write('src/c.txt', 'c\n')
                self.git('add', '-A')
                self.git('commit', '-q', '-m', 'meanwhile')
            return real(root, rev, *args, **kwargs)

        with mock.patch.object(verify, 'run_held', moving):
            code, said = self.run_integrate('feature')
        self.assertEqual(code, 0, said)
        self.assertIn('[RETRY] main moved', said)
        self.assertEqual(len(calls), 2)
        files = self.git('ls-tree', '--name-only', '-r', 'main').split()
        self.assertIn('src/b.txt', files)
        self.assertIn('src/c.txt', files)

    def test_a_merge_by_zones_is_told_the_tip_and_never_counts_as_a_whole_one(self):
        """FEAT-025, R14 and R15."""
        self.write('check.sh', '#!/bin/sh\necho "$SMFF_ZONES|$SMFF_ZONES_FROM" > "{}/told"\n'.format(self.place.name))
        self.write('tests/zones.txt', 'x\n')
        self.git('add', '-A')
        self.git('commit', '-q', '-m', 'zones')
        told, tip = Path(self.place.name) / 'told', self.git('rev-parse', 'main')
        self.branch('one', 'b.txt', 'b\n')
        with mock.patch.dict(os.environ, SMFF_ZONES='0' * 40):  # of who calls: it is not for this
            out = io.StringIO()
            self.assertEqual(integrate.integrate(self.root, 'one', out=out), 0)
        self.assertIn('its zones verified', out.getvalue())
        self.assertEqual(told.read_text(), '{}|{}\n'.format(tip, self.root.resolve()))
        merge = self.git('rev-parse', 'main')
        self.assertEqual(verify.results(self.root)[merge]['result'], 'zones')
        self.assertFalse(verify.passed(self.root, merge)[0])
        self.assertEqual(verify.status(self.root, merge, io.StringIO()), 3)
        verify.queue(self.root, merge)
        told.unlink()
        self.assertEqual(verify.drain(self.root, io.StringIO()), 0)
        self.assertFalse(told.exists(), 'the hooks do not verify it again')
        with mock.patch.dict(os.environ, SMFF_ZONES=tip):
            self.assertEqual(verify.run(self.root, merge, out=io.StringIO()), 0)
        self.assertEqual((told.read_text(), verify.passed(self.root, merge)[0]), ('|\n', True))

    def test_a_verified_tree_whose_run_was_not_kept_as_a_proof_is_verified_again(self):
        tip = self.branch('feature', 'src/b.txt', 'b\n')
        self.assertEqual(verify.run(self.root, tip, out=io.StringIO()), 0)
        with mock.patch.object(verify, 'run_held', wraps=verify.run_held) as running:
            self.assertEqual(self.run_integrate('feature')[0], 0)
        running.assert_called_once()

    def test_a_merge_with_the_tree_of_a_verified_branch_is_not_verified_again(self):
        tip = self.branch('feature', 'src/b.txt', 'b\n')
        self.assertEqual(verify.run(self.root, tip, out=io.StringIO()), 0)
        proof_runs._keep(self.root, proof_code.code(self.root, tip), {'commit': tip, 'at': '', 'full': True})  # as the real check.sh does
        with mock.patch.object(verify, 'run_held', wraps=verify.run_held) as running:
            code, said = self.run_integrate('feature')
        self.assertEqual(code, 0, said)
        running.assert_not_called()
        self.assertIn('not verified again', said)
        self.assertEqual(self.git('rev-parse', 'main^{tree}'), self.git('rev-parse', tip + '^{tree}'))
        self.write('src/c.txt', 'c\n')
        self.git('add', '-A')
        self.git('commit', '-q', '-m', 'main moves')
        other = self.branch('other', 'src/d.txt', 'd\n', base='main~1')
        self.assertEqual(verify.run(self.root, other, out=io.StringIO()), 0)
        with mock.patch.object(verify, 'run_held', wraps=verify.run_held) as running:
            self.assertEqual(self.run_integrate('other')[0], 0)
        running.assert_called_once()

    def test_main_not_checked_out_anywhere_moves_by_a_ref_update(self):
        tip = self.branch('feature', 'src/b.txt', 'b\n')
        self.git('checkout', '-q', '--detach')
        code, said = self.run_integrate('feature')
        self.assertEqual(code, 0, said)
        self.assertIn('ref updated', said)
        self.git('merge-base', '--is-ancestor', tip, 'main')

    def test_the_queue_integrates_in_order_and_a_failure_does_not_stop_the_next(self):
        self.branch('first', 'src/b.txt', 'b\n')
        self.branch('broken', 'src/c.txt', 'broken\n')
        self.branch('third', 'src/d.txt', 'd\n')
        for name in ('first', 'broken', 'third'):
            integrate.queue(self.root, name)
        integrate.queue(self.root, 'first', 'Merge first (F-1)')
        self.assertEqual([item['branch'] for item in integrate.queued(self.root)],
                         ['broken', 'third', 'first'])
        out = io.StringIO()
        self.assertEqual(integrate.drain(self.root, out=out), 1)
        files = self.git('ls-tree', '--name-only', '-r', 'main').split()
        self.assertIn('src/b.txt', files)
        self.assertIn('src/d.txt', files)
        self.assertNotIn('src/c.txt', files)
        self.assertEqual(integrate.queued(self.root), [])

    def test_status_names_branches_with_work_main_lacks_and_how_far_behind_they_are(self):
        self.branch('fresh', 'src/b.txt', 'b\n')
        self.branch('stale', 'src/c.txt', 'c\n')
        self.write('src/e.txt', 'e\n')
        self.git('add', '-A')
        self.git('commit', '-q', '-m', 'main moves')
        self.git('branch', 'merged', 'main~1')
        out = io.StringIO()
        integrate.status(self.root, out=out)
        lines = out.getvalue().splitlines()
        self.assertIn('fresh: 1 commit(s) not in main; 1 behind main: rebase before integrating', lines)
        self.assertFalse(any(line.startswith('merged') for line in lines))

    def test_the_branch_wins_over_a_tag_with_its_name_and_a_commit_or_a_remote_branch_still_serves(self):
        tip = self.branch('feat/x', 'src/b.txt', 'b\n')
        self.git('tag', 'feat/x', 'main')
        self.git('tag', 'main', tip)
        out = io.StringIO()
        integrate.status(self.root, out=out)
        self.assertEqual(out.getvalue(), 'feat/x: 1 commit(s) not in main\n')
        code, said = self.run_integrate('feat/x')
        self.assertEqual((code, (self.root / 'src/b.txt').is_file()), (0, True), said)
        self.assertIn('[PASS] main moved to', said)
        self.git('merge-base', '--is-ancestor', tip, 'refs/heads/main')
        far = self.branch('far', 'src/c.txt', 'c\n', base='refs/heads/main')
        self.git('update-ref', 'refs/remotes/origin/far', far)
        self.git('tag', 'origin/far', 'refs/heads/feat/x')
        self.git('branch', '-D', 'far')
        last = self.branch('last', 'src/d.txt', 'd\n', base='refs/heads/main')
        self.git('config', 'advice.objectNameWarning', 'false')
        self.git('update-ref', 'refs/heads/' + last, 'refs/heads/feat/x')  # a branch called as a commit: a whole commit is that commit, as for Git
        for name, commit in (('origin/far', far), (last, last)):
            self.assertIn('[PASS] main moved to', self.run_integrate(name)[1])
            self.git('merge-base', '--is-ancestor', commit, 'refs/heads/main')
        self.git('checkout', '-q', '--detach')
        self.write('src/e.txt', 'e\n')
        self.git('add', '-A')
        self.git('commit', '-q', '-m', 'e')
        self.assertIn('[PASS] main moved to', self.run_integrate('HEAD')[1])
        self.git('merge-base', '--is-ancestor', 'HEAD', 'refs/heads/main')

    def test_verify_takes_the_branch_too(self):
        tip = self.branch('feat/x', 'src/b.txt', 'b\n')
        self.git('tag', 'feat/x', 'main')
        self.assertEqual(verify.run(self.root, 'feat/x', out=io.StringIO()), 0)
        self.assertEqual(list(verify.results(self.root)), [tip])
        self.assertEqual(verify.commit_of(self.root, 'refs/tags/feat/x'), self.git('rev-parse', 'main'))


    def test_what_is_not_saved_in_the_way_is_said_before_any_check(self):
        self.write('src/z.txt', 'z\n')
        self.git('add', '-A')
        self.git('commit', '-q', '-m', 'z')
        self.git('checkout', '-q', '-b', 'feature')
        for name in ('src/a.txt', 'src/b.txt', 'src/z.txt', 'new/c.txt', 'd'):
            self.write(name, 'theirs\n')
        self.git('add', '-A')
        self.git('commit', '-q', '-m', 'feature')
        self.git('checkout', '-q', 'main')
        old = self.git('rev-parse', 'main')
        self.write('notes.txt', 'in no way\n')
        for names, staged in ((['src/a.txt'], False), (['src/a.txt'], True), (['src/b.txt'], False), (['new'], False), (['d/mine.txt'], False),
                              (['src/a.txt', 'src/b.txt', 'src/z.txt'], False)):
            (self.root / 'src/z.txt').unlink()  # Git brings back one that is only deleted: it is in no way
            for name in names:
                self.write(name, 'mine\n')
            if staged:
                self.git('add', *names)
            with self.subTest(names=names, staged=staged), mock.patch.object(verify, 'run_held') as running:
                code, said = self.run_integrate('feature')
                self.assertEqual((code, self.git('rev-parse', 'main')), (1, old), said)
                running.assert_not_called()
                self.assertIn('[FAIL] nothing was checked', said)
                self.assertIn(': {}. '.format(', '.join(names)), said)
                self.assertEqual({(self.root / name).read_text() for name in names}, {'mine\n'})
            self.git('reset', '-q', '--hard')
            self.git('clean', '-fdq', '-e', 'notes.txt')
        self.assertEqual(self.run_integrate('feature')[0], 0)

    def test_what_is_not_in_the_way_of_the_merge_does_not_stop_it(self):
        self.write('src/z.txt', 'z\n')
        self.write('gone.txt', 'gone\n')
        self.git('add', '-A')
        self.git('commit', '-q', '-m', 'z')
        self.git('checkout', '-q', '-b', 'feature')
        self.write('src/a.txt', 'theirs\n')
        self.write('gone.txt', 'theirs\n')
        self.write('same.txt', 'the same\n')
        self.git('add', '-A')
        self.git('commit', '-q', '-m', 'feature')
        self.git('checkout', '-q', 'main')
        self.write('same.txt', 'the same\n')
        self.git('add', 'same.txt')  # as the merge brings it
        self.write('src/z.txt', 'mine\n')
        self.write('src/new.txt', 'mine\n')
        (self.root / 'gone.txt').unlink()
        os.utime(str(self.root / 'src/a.txt'), (1, 1))  # the same content with another date
        code, said = self.run_integrate('feature')
        self.assertEqual(code, 0, said)
        self.assertEqual([(self.root / name).read_text() for name in ('src/a.txt', 'gone.txt', 'src/z.txt', 'src/new.txt')],
                         ['theirs\n', 'theirs\n', 'mine\n', 'mine\n'])

    def test_a_file_that_git_ignores_is_not_written_over(self):
        self.git('checkout', '-q', '-b', 'feature')
        self.write('seen.txt', 'theirs\n')
        self.git('add', '-f', 'seen.txt')
        self.git('commit', '-q', '-m', 'feature')
        self.git('checkout', '-q', 'main')
        old = self.git('rev-parse', 'main')
        self.write('seen.txt', 'mine\n')
        for sparse in (False, True):  # with it no option of Git protects them
            if sparse:
                self.git('sparse-checkout', 'set', '--no-cone', '/*', '!/none/')
            for text in ('seen.txt\n', ''):  # ignored, and only new
                self.write('.git/info/exclude', text)
                with mock.patch.object(verify, 'run_held') as checks:
                    code, said = self.run_integrate('feature')
                self.assertEqual((code, checks.called), (1, False), said)
                self.assertIn(': seen.txt. Commit it or put it away', said)
                self.assertEqual((self.git('rev-parse', 'main'), (self.root / 'seen.txt').read_text()), (old, 'mine\n'))
        (self.root / 'seen.txt').unlink()
        self.assertEqual(self.run_integrate('feature')[0], 0)

    def test_a_new_file_where_a_folder_comes_is_in_the_way(self):
        """Git drops one that is prepared, and says nothing."""
        self.branch('feature', 'd/x.txt', 'theirs\n')
        self.write('d', 'mine\n')
        self.git('add', 'd')
        code, said = self.run_integrate('feature')
        self.assertEqual((code, (self.root / 'd').read_text()), (1, 'mine\n'))
        self.assertIn(': d. Commit it', said)

    def test_a_file_that_gets_in_the_way_during_the_verification_still_stops_the_merge(self):
        self.branch('feature', 'src/a.txt', 'theirs\n')
        old, real = self.git('rev-parse', 'main'), verify.run_held

        def writing(*args, **kwargs):
            self.write('src/a.txt', 'mine\n')
            return real(*args, **kwargs)

        with mock.patch.object(verify, 'run_held', writing):
            self.assertRaisesRegex(ValueError, 'could not fast-forward', self.run_integrate, 'feature')
        self.assertEqual((self.git('rev-parse', 'main'), (self.root / 'src/a.txt').read_text()), (old, 'mine\n'))



if __name__ == "__main__":
    import unittest
    unittest.main()
