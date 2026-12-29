"""How a feature ends where something is not as usual (.agents/lib/proofs.py): a gate that is off, another Git, a clone, a server that merges,
no Git, a folder of a larger repository, the verification of `factory` and a large repository."""
import json
import os
import shutil
import subprocess
import time
from unittest import main, mock

from end_support import UNMERGED, UNREVIEWED, UNRUN, UNSEEN, EndTest
from proofs_support import CheckTest, FeatureTest, numbered, proof_code, proof_runs
import integrate
import optional
import verify


class GateTests(EndTest):
    def test_r17_each_gate_that_is_off_is_not_asked_for_and_is_written(self):
        for gate, left in (('review', (UNMERGED, UNRUN)), ('merged', (UNREVIEWED, UNRUN)), ('checks', (UNREVIEWED, UNMERGED)),
                           ('approval', (UNREVIEWED, UNMERGED, UNRUN))):
            self.settings(proofs={gate: False})
            self.lacks(*left)
        self.settings(proofs=dict.fromkeys(('review', 'merged', 'checks'), False))
        self.assertEqual(self.ends()['off'], ['checks', 'merged', 'review'])

    def test_r17_without_the_merge_the_run_is_of_the_work(self):
        self.settings(proofs={'merged': False})
        self.review()
        self.passes('main')
        self.lacks(UNRUN)
        self.passes('feat/total')
        found = self.ends()
        self.assertEqual((found['merged'], found['checks']['commit'], found['not_in_the_main_line']), (None, self.seen, 'feat/total'))

    def test_r17_without_the_review_the_work_is_the_branch_or_what_is_named(self):
        self.settings(proofs={'review': False})
        self.passes('feat/total')
        self.lacks(UNMERGED)
        self.assertIn('feat/total has work that main lacks', self.move('done', 'F-1', '--revision', 'main', code=1))
        self.merged()
        self.git('branch', '-D', 'feat/total')
        self.assertIn('no branch has the name of total', self.move('done', code=1))
        self.ends('--revision', 'main')

    def test_r9_a_git_without_merge_tree_is_said_with_its_way_out(self):
        self.review()
        self.passes('feat/total')
        self.merged()
        self.on('wip', new=True, at=(self.first,))
        self.commit('of another', z_txt='z\n')
        self.on('main')
        real, asked = proof_code._git, []

        def old(root, *args):
            asked.extend(args[:1])
            return subprocess.CompletedProcess(args, 129, b'', b'usage') if args[0] == 'merge-tree' else real(root, *args)
        with mock.patch.object(proof_code, '_git', old):
            self.passes()
            self.assertIn('this needs Git 2.38 or later: update it, or write "merged": false', self.move('done', code=1))
            self.settings(proofs={'merged': False})
            del asked[:]
            self.assertEqual(self.ends()['not_in_the_main_line'], 'wip')
            self.assertNotIn('merge-tree', asked)

    def test_r9_a_git_that_is_older_still_says_the_same(self):
        self.review()
        self.moved()
        self.git('merge', '-q', '--squash', 'feat/total')
        self.commit('squashed')
        real = proof_code._git

        def old(root, *args):
            unknown = args[0] == 'merge-tree' or '--diff-merges=first-parent' in args
            return subprocess.CompletedProcess(args, 129 if args[0] == 'merge-tree' else 128, b'', b'fatal: unknown') if unknown else real(root, *args)
        with mock.patch.object(proof_code, '_git', old):
            self.assertIn('this needs Git 2.38 or later', self.move('done', code=1))

    def test_r13_the_name_of_a_branch_does_not_reach_a_terminal_as_it_is(self):
        self.git('branch', '-m', 'feat/total', 'z\u009b2J/total')
        said = self.lacks(UNREVIEWED, UNMERGED, UNRUN)
        self.assertNotIn('\u009b', said)
        self.assertIn('z?2J/total', said)
        self.assertIn('git merge --no-ff {}`'.format(self.seen), said)

    def test_r18_a_wrong_setting_stops_an_end(self):
        self.settings(proofs={'reviews': True})
        self.assertIn("has no 'reviews'", self.move('done', code=1))
        self.settings()
        self.git('branch', 'develop')
        self.assertIn('write "main_line"', self.move('done', code=1))

    def test_r9_a_feature_without_a_spec_ends_with_the_same_proofs(self):
        self.review()
        self.git('branch', 'fix/small', 'feat/total')
        self.move('in_progress', 'F-3')
        self.lacks(UNREVIEWED, UNMERGED, UNRUN, feature='F-3')
        self.review(feature='F-3')
        self.merged()
        self.passes()
        self.ends(feature='F-3')


class CloneTests(EndTest):
    def clone(self, *options, name='clone'):
        """The records are not in Git here: they come along by hand."""
        there = self.root / name
        self.git('clone', '-q', *options, 'file://' + str(self.shop), str(there), cwd=self.root)
        for place in ('specs', 'progress/proofs', 'feature_list.json'):
            (shutil.copytree if (self.shop / place).is_dir() else shutil.copy)(str(self.shop / place), str(there / place))
        return there

    def test_r13_a_clone_without_the_reviewed_commit_and_a_shallow_one(self):
        self.review()
        self.git('merge', '-q', '--squash', 'feat/total')
        self.commit('squashed')
        self.git('branch', '-m', 'feat/total', 'x')
        there = self.clone('--single-branch')
        self.assertIsNone(proof_runs._keep(there, 'another code', {'commit': self.first, 'at': '', 'full': False}))
        for merged in (True, False):
            self.write('.agents/agentic.json', json.dumps({'proofs': {'merged': merged}}), there)
            said = self.move('done', code=1, root=there)
            self.assertEqual(said.count('\n  - '), 1, said)
        self.assertIn('this clone does not have the reviewed commit: run git fetch origin {}'.format(self.seen), said)
        self.assertNotIn('git ls-tree', said)
        said = self.move('done', code=1, root=self.clone('--depth', '1', '--no-single-branch', name='shallow'))
        self.assertIn('run git fetch --unshallow', said)

    def test_r9_a_server_that_merges_is_seen_once_it_is_fetched(self):
        server, other = self.root / 'server.git', self.root / 'other'
        self.git('clone', '-q', '--bare', str(self.shop), str(server), cwd=self.root)
        self.git('remote', 'add', 'origin', str(server))
        self.git('fetch', '-q')
        self.review()
        self.passes('feat/total')
        self.git('clone', '-q', str(server), str(other), cwd=self.root)
        self.commit('a colleague', cwd=other, c_txt='theirs\n')
        self.git('merge', '-q', '--no-edit', 'origin/feat/total', cwd=other)
        self.git('push', '-q', 'origin', 'main', cwd=other)
        self.assertIn('if a server merged it: `git fetch`', self.lacks(UNMERGED))
        self.git('fetch', '-q')
        self.assertIn('passed on main: `git switch main && git pull --ff-only && ./check.sh --quiet`', self.lacks(UNRUN))
        self.git('branch', '-q', '--set-upstream-to=origin/main', 'main')
        self.git('pull', '-q', '--ff-only')
        self.passes()
        self.assertEqual(self.ends()['merged']['into'], 'main')

    def test_r9_one_that_waits_for_its_pull_request_is_closed_from_the_branch_of_the_next_one(self):
        """The order of /done when the main line only takes pull requests: the next feature is made from the one that waits."""
        server, other = self.root / 'server.git', self.root / 'other'
        self.git('clone', '-q', '--bare', str(self.shop), str(server), cwd=self.root)
        self.git('remote', 'add', 'origin', str(server))
        self.git('fetch', '-q')
        self.git('branch', '-q', '--set-upstream-to=origin/main', 'main')
        self.review()
        self.on('feat/total')
        self.begin('F-2')
        self.on('feat/other', new=True)
        self.commit('the next one', o_txt='o\n')
        self.git('clone', '-q', str(server), str(other), cwd=self.root)
        self.commit('a colleague', cwd=other, c_txt='theirs\n')
        self.git('merge', '-q', '--squash', 'origin/feat/total', cwd=other)
        self.commit('total (#1)', cwd=other)
        self.git('push', '-q', 'origin', 'main', cwd=other)
        self.on('main')
        self.git('pull', '-q', '--ff-only')
        self.on('feat/other')
        self.git('merge', '-q', '--no-edit', 'main')
        self.assertIn('`git switch main && ./check.sh --quiet`', self.lacks(UNRUN))
        self.passes('main')
        self.assertEqual(self.ends()['not_in_the_main_line'], 'the worktree shop (feat/other)')
        self.lacks(UNREVIEWED, UNMERGED, UNRUN, feature='F-2')

    def test_r11_a_push_of_a_colleague_after_the_review_is_not_closed(self):
        self.review()
        self.merged()
        self.passes()
        self.git('checkout', '-q', '--detach', 'feat/total')
        self.git('update-ref', 'refs/remotes/origin/feat/total', self.commit('pushed', n_txt='theirs\n'))
        self.on('main')
        self.assertIn('origin/feat/total has code that nobody reviewed', self.lacks(UNSEEN))


class WithoutGitTests(FeatureTest):
    def test_r10_r11_the_checks_and_the_review_are_of_the_files_that_are_there(self):
        shutil.rmtree(str(self.shop / '.git'))
        self.begin()
        said = self.move('done', code=1)
        self.assertIn(UNREVIEWED, said)
        self.assertIn(UNRUN + ' the files that are here: `./check.sh --quiet`', said)
        self.assertNotIn('merge', said)
        self.review()
        self.assertIsNone(proof_runs.end(self.shop, proof_runs.begin(self.shop), True))
        self.write('a.txt', 'later\n')
        said = self.move('done', code=1)
        self.assertIn('the files are not those that were reviewed', said)
        self.assertIn(UNRUN, said)
        self.review()
        self.assertIsNone(proof_runs.end(self.shop, proof_runs.begin(self.shop), True))
        self.write('progress/notes.md', 'a record\n')
        found = self.move('done')['closed']
        self.assertEqual((found['merged'], found['not_in_the_main_line'], found['off'], found['checks']['commit']), (None, None, [], None))

    def test_r11_a_review_of_before_git_is_not_one_of_a_commit(self):
        shutil.move(str(self.shop / '.git'), str(self.root / 'kept'))
        self.begin()
        self.review()
        shutil.move(str(self.root / 'kept'), str(self.shop / '.git'))
        self.assertIn(UNREVIEWED, self.move('done', code=1))


class InsideTests(EndTest):
    def test_r9_in_a_folder_of_a_larger_repository_only_its_code_counts(self):
        inside = self.shop / 'apps/one'
        with (self.shop / '.git/info/exclude').open('a') as exclude:
            exclude.write('/apps/one/feature_list.json\n/apps/one/progress/\n/apps/one/specs/\n')
        self.write('a.txt', numbered(), inside)
        self.commit('a project')
        self.features(inside)
        self.git('checkout', '-q', '-B', 'feat/total', 'main')
        self.begin(root=inside)
        self.write('a.txt', numbered(l3='ours'), inside)
        self.commit('its work')
        self.review(root=inside)
        self.passes('feat/total')
        self.on('main')
        self.commit('in another folder', b_txt='theirs\n')
        self.merged()
        self.assertIsNone(proof_runs.end(inside, proof_runs.begin(inside), True))
        self.commit('and later', b_txt='more\n')
        self.assertEqual(self.move('done', root=inside)['closed']['merged']['commits_after_it'], 1)


class FactoryTests(CheckTest):
    """With the real check.sh and the verification of `factory`, in a place of its own."""

    def setUp(self):
        super().setUp()
        place = mock.patch.dict(os.environ, HARNESS_VERIFY_DIR=str(self.root / 'verified'), BUILD='true', TMPDIR=str(self.root))
        place.start()
        self.addCleanup(place.stop)
        os.environ.pop('HARNESS_MAIN_BRANCH', None)

    def start(self):
        said = super().start()
        self.known()
        return said

    def known(self):
        """Who merges: where a computer has no whole name, Git does not make one up."""
        for who in ('name', 'email'):
            self.git('config', 'user.' + who, 't@example.invalid')

    def test_r9_r10_integrate_and_done_use_the_same_main_line_and_a_verified_tree(self):
        for line in ('master', 'develop'):
            shutil.rmtree(str(self.shop))
            os.environ['HARNESS_VERIFY_DIR'] = str(self.root / ('verified-' + line))
            self.project()
            self.git('init', '-q', '-b', line)
            self.known()
            self.write('feature_list.json', json.dumps({'features': [{'id': 'F-1', 'name': 'total', 'status': 'pending', 'sdd': False}]}))
            manifest = json.loads((self.shop / '.agents/agentic.json').read_text())
            self.save_manifest(self.shop, dict(manifest, verification={'require_full_before_done': True}))
            self.commit('start')
            self.cli('transition', '--target', 'in_progress')
            self.git('checkout', '-qb', 'feat/total')
            self.commit('the work', n_txt='new\n')
            self.cli('review', '--decision', 'approved', '--reviewer', 'Eva', '--evidence-ref', 'chat')
            self.git('add', '-A')
            self.git('commit', '-qm', 'the records')
            self.git('checkout', '-q', line)
            with open(os.devnull, 'w') as out:
                self.assertEqual(verify.run(self.shop, 'feat/total', out=out), 0)
                with mock.patch.object(verify, 'run_held', side_effect=AssertionError('it is not run twice')):
                    self.assertEqual(integrate.integrate(self.shop, 'feat/total', out=out), 0)
            found = json.loads(self.cli('transition', '--target', 'done'))['closed']
            self.assertEqual((found['merged']['into'], found['checks']['full']), (line, True))

    def test_r4_integrate_runs_again_what_passed_and_failed_later(self):
        self.start()
        manifest = json.loads((self.shop / '.agents/agentic.json').read_text())
        manifest['quality_checks'][0]['paths'] = ['*.txt']  # so what passed is kept
        self.save_manifest(self.shop, manifest)
        self.commit('paths')
        self.git('checkout', '-qb', 'fix/one')
        self.commit('one', n_txt='one\n')
        with open(os.devnull, 'w') as out:
            self.assertEqual(verify.run(self.shop, 'fix/one', out=out), 0)
            self.check(code=1, build='false')
            self.git('checkout', '-q', 'main')
            with mock.patch.dict(os.environ, BUILD='false'):
                self.assertEqual(integrate.integrate(self.shop, 'fix/one', out=out), 1)
            self.assertIsNone(self.passed('fix/one'))
            self.assertEqual(integrate.integrate(self.shop, 'fix/one', out=out), 0)
        self.assertTrue(self.passed('main')['full'])

    def test_r4_integrate_takes_no_run_that_did_not_count(self):
        """The check changes the code, so what passed is not what is committed."""
        self.start()
        self.git('checkout', '-qb', 'fix/one')
        self.commit('one', n_txt='bad\n')
        with open(os.devnull, 'w') as out, mock.patch.dict(os.environ, BUILD='echo good > n.txt'):
            self.assertEqual(verify.run(self.shop, 'fix/one', out=out), 0)
            self.git('checkout', '-q', 'main')
            self.assertEqual(integrate.integrate(self.shop, 'fix/one', out=out), 0)
        self.assertIsNone(self.passed('main'))

    def cli(self, command, *options):
        return self.command('python3', self.library / 'workflow_cli.py', '--root', self.shop, command, '--feature-id', 'F-1', *options).stdout

    def test_r18_integrate_asks_which_main_line_when_there_are_several(self):
        self.start()
        for name in ('develop', 'fix/one'):
            self.git('branch', name)
        for options in (('fix/one',), ('--drain',), ('--status',)):
            done = self.command('python3', self.library / 'integrate.py', '--root', self.shop, *options, ok=False)
            self.assertEqual(done.returncode, 2)
            self.assertIn('[FAIL] integrate: more than one branch can be the main line: main, develop: write "main_line"', done.stderr)
        self.command('python3', self.library / 'integrate.py', '--root', self.shop, '--status', '--into', 'main')


class LargeTests(EndTest):
    def test_r9_with_8000_files_and_200_commits_it_takes_less_than_ten_seconds(self):
        for number in range(8000):
            path = self.shop / 'src/{}/{}.txt'.format(number // 100, number)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('{}\n'.format(number))
        self.commit('many')
        self.git('checkout', '-q', '-B', 'feat/total')
        self.commit('the work', a_txt=numbered(l3='ours'))
        self.review()
        self.merged()
        for number in range(200):
            self.commit('later', a_txt=numbered(l3='ours', l17=str(number)))
        self.passes(self.first)
        began = time.monotonic()
        self.lacks(UNRUN)
        self.assertLess(time.monotonic() - began, 10)


if __name__ == '__main__':
    main()
