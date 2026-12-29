"""What a run of check.sh leaves as a proof (.agents/lib/proof_runs.py), and what it says when it leaves none."""
import fcntl
import json
import subprocess
import sys
from unittest import main, mock

from proofs_support import SPEC, CheckTest, ProofTest, proof_code, proof_runs, read

NOT = '[WARN] this run does not count as a proof: '


class KeptTests(CheckTest):
    def test_r4_a_run_that_passes_is_kept_and_one_that_fails_takes_it_away(self):
        commit = self.start()
        self.assertEqual(self.check(), [])
        run = self.passed()
        self.assertEqual((run['commit'], run['full']), (commit, False))
        self.assertRegex(run['at'], r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$')
        self.assertEqual(self.check(build='false', code=1), [])
        self.assertIsNone(self.passed())
        self.check(build='false', code=1)
        self.assertEqual(proof_runs.runs(self.shop), {})
        self.check('--quiet')
        self.assertEqual(self.passed()['commit'], commit)

    def test_r4_a_run_that_fails_after_it_changed_a_file_takes_the_pass_away_too(self):
        self.start()
        self.check()
        self.check(build='echo two > a.txt; false', code=1)
        self.assertIsNone(self.passed())

    def test_r4_a_run_that_fails_with_something_not_committed_says_nothing_of_the_commit(self):
        self.start()
        self.check()
        self.write('a.txt', 'broken\n')
        self.assertEqual(self.check(build='false', code=1), [])
        self.assertIsNotNone(self.passed())

    def test_r4_a_run_in_a_worktree_is_seen_from_the_main_folder_and_back(self):
        self.start()
        tree = self.root / 'tree'
        self.git('worktree', 'add', '-q', '-b', 'feat/total', str(tree))
        commit = self.commit('more', cwd=tree, b_txt='b\n')
        self.check(cwd=tree)
        self.assertEqual(self.passed(commit)['commit'], commit)
        self.assertIsNone(self.passed('main'))
        self.check()
        self.assertIsNotNone(self.passed('main', cwd=tree))
        self.assertFalse((self.shop / '.harness/checks.json').exists())

    def test_r4_a_record_changes_nothing_and_a_line_of_code_does(self):
        self.start()
        self.check()
        for name in ('feature_list.json', 'progress/current.md', '.harness/installed.json', SPEC + 'requirements.md', SPEC + 'tasks.md',
                     '.kiro/specs/total/design.md'):
            self.write(name, '{}\n')
        self.assertEqual(self.check(), [], 'a record that is not committed does not matter')
        self.git('add', '-f', '-A')
        self.commit('records')
        self.assertIsNotNone(self.passed())
        for name in ('specs/templates/design.md', SPEC + 'notes.md', SPEC + 'more/design.md', 'docs/progress/a.md', 'web/feature_list.json'):
            self.write(name, 'text\n')
            self.assertEqual(proof_code.waiting(self.shop), [name])
            self.commit('code')
            self.assertIsNone(self.passed(), name)
            self.git('reset', '-q', '--hard', 'HEAD~1')
        (self.shop / 'a.txt').chmod(0o755)
        self.commit('mode')
        self.assertIsNone(self.passed())

    def test_r4_a_plain_run_after_a_full_one_does_not_take_the_full_one_away(self):
        self.start()
        self.check('--full')
        self.assertTrue(self.passed()['full'])
        self.check()
        self.assertTrue(self.passed()['full'])
        self.check(build='false', code=1)
        self.check()
        self.assertFalse(self.passed()['full'])
        self.check('--full', '--quiet')
        self.assertTrue(self.passed()['full'])

    def test_r4_without_git_the_files_that_are_there_are_the_code(self):
        self.project()
        self.assertEqual(self.check(), [])
        self.assertEqual((self.passed(None)['commit'], list(read(self.shop / '.harness/checks.json'))), (None, [proof_code.code(self.shop)]))
        self.write('progress/current.md', 'text\n')
        self.assertIsNotNone(self.passed(None))
        self.write('b.txt', 'b\n')
        self.assertIsNone(self.passed(None))
        self.assertEqual(self.check(build='echo c > c.txt'), [NOT + 'a file changed while it ran'])
        self.assertIsNone(self.passed(None))
        self.check()
        self.check(build='false', code=1)
        self.assertIsNone(self.passed(None))

    def test_r4_in_a_folder_of_a_larger_repository_only_that_folder_counts(self):
        self.git('init', '-q', '-b', 'main')
        inner = self.project(self.shop / 'apps')
        self.write('other/a.txt', 'one\n')
        self.commit('start')
        self.write('other/a.txt', 'two\n')
        self.write('b.txt', 'new\n')
        self.assertEqual(self.check(cwd=inner), [])
        self.assertIsNotNone(self.passed(cwd=inner))
        self.commit('others')
        self.assertIsNotNone(self.passed(cwd=inner))
        self.write('b.txt', 'new\n', inner)
        self.assertEqual(self.check(cwd=inner), [NOT + 'not committed when it began: b.txt'])
        self.commit('ours')
        self.assertIsNone(self.passed(cwd=inner))


class FileTests(ProofTest):
    def setUp(self):
        super().setUp()
        self.git('init', '-q', '-b', 'main')
        self.commit('start', a_txt='one\n')

    def test_r4_the_fifty_newest_are_kept(self):
        for number in range(51):
            proof_runs._keep(self.shop, str(number), {'commit': None, 'at': '', 'full': False})
        self.assertEqual(list(proof_runs.runs(self.shop)), [str(number) for number in range(1, 51)])
        proof_runs._keep(self.shop, '1', {'commit': None, 'at': 'now', 'full': False})
        proof_runs._keep(self.shop, '51', {'commit': None, 'at': '', 'full': False})
        self.assertEqual(list(proof_runs.runs(self.shop)), [str(number) for number in range(3, 51)] + ['1', '51'])

    def test_r4_a_file_that_is_broken_has_no_run_and_the_next_one_is_kept(self):
        place = self.shop / '.git/smff'
        place.mkdir()
        for text in (b'{broken', b'', b'[]', b'{"a": 1}', b'\xff'):
            (place / 'checks.json').write_bytes(text)
            self.assertEqual(proof_runs.runs(self.shop), {})
            self.assertIsNone(proof_runs.end(self.shop, proof_runs.begin(self.shop), False))
            self.assertIsNone(proof_runs.end(self.shop, proof_runs.begin(self.shop), True))
            self.assertEqual(len(proof_runs.runs(self.shop)), 1)

    def test_r4_runs_that_end_at_once_are_all_kept(self):
        script = 'import sys, proof_runs; [proof_runs._keep(sys.argv[1], sys.argv[2] + str(n), {"commit": None, "at": "", "full": False}) for n in range(5)]'
        running = [subprocess.Popen([sys.executable, '-c', script, str(self.shop), name], cwd=str(proof_code.optional.ROOT / '.agents/lib'), env=self.env)
                   for name in 'abcdefgh']
        self.assertEqual([one.wait() for one in running], [0] * 8)
        self.assertEqual(set(proof_runs.runs(self.shop)), {name + str(number) for name in 'abcdefgh' for number in range(5)})
        place = self.shop / '.git/smff'
        self.assertEqual(sorted(path.name for path in place.iterdir()), ['checks.json', 'checks.json.lock'])
        self.assertEqual(place.stat().st_mode & 0o777, 0o700, 'the activity log, which is only of the person, is there too')

    def test_r4_a_lock_that_nobody_frees_is_an_error_and_not_a_wait_without_end(self):
        proof_runs._keep(self.shop, 'a', {'commit': None, 'at': '', 'full': False})
        with open(str(self.shop / '.git/smff/checks.json.lock')) as lock, mock.patch.object(proof_runs, 'WAIT', 0.1):
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.assertRaisesRegex(ValueError, 'another workflow command holds smff/checks.json.lock', proof_runs._keep, self.shop, 'a', None)
        self.assertEqual(list(proof_runs.runs(self.shop)), ['a'])

    def test_r4_a_repository_that_git_does_not_read_is_not_a_project_without_git(self):
        (self.shop / '.git/HEAD').write_text('nonsense\n')
        for folder in (self.shop, self.shop / 'inner'):
            folder.mkdir(exist_ok=True)
            self.assertRaisesRegex(ValueError, 'git rev-parse: ', proof_runs.begin, folder)


class NotCountedTests(CheckTest):
    def refused(self, why, *options, build='true', undo=()):
        """The run passes, says in one line why it does not count, also with --quiet, and nothing is kept."""
        for more in ((), ('--quiet',)):
            self.assertEqual(self.check(*options, *more, build=build), [NOT + why])
            self.assertEqual(proof_runs.runs(self.shop), {})
            if undo:
                self.git(*undo)

    def test_r5_something_that_is_not_committed_when_it_begins(self):
        self.start()
        self.write('a.txt', 'two\n')
        self.refused('not committed when it began: a.txt')
        self.git('add', '-A')
        self.refused('not committed when it began: a.txt')
        self.git('reset', '-q', '--hard')
        self.write('scratch.txt', '')
        self.refused('not committed when it began: scratch.txt')
        for name in ('b', 'c\n  [FAIL] d', 'd', 'é'):
            self.write(name, '')
        self.refused('not committed when it began: b, c?  [FAIL] d, d and 2 more')

    def test_r5_a_repository_without_a_commit(self):
        self.project()
        self.git('init', '-q', '-b', 'main')
        self.refused('the repository has no commit yet')

    def test_r5_a_check_that_changes_a_file_or_leaves_a_new_one(self):
        self.start()
        self.refused('not committed when it ended: a.txt', build='echo two > a.txt', undo=('checkout', '-q', 'a.txt'))
        self.refused('not committed when it ended: new/b.txt', build='mkdir -p new; echo b > new/b.txt', undo=('clean', '-qfd'))
        self.assertEqual(self.check(build='mkdir -p .harness; echo b > .harness/b.txt'), [], 'nor a file that git ignores')

    def test_r5_a_file_that_git_was_told_not_to_look_at(self):
        self.start()
        self.commit('two', **{'x/a_txt': 'x\n', 'y/b_txt': 'y\n'})
        for hide, show, name in ((('update-index', '--skip-worktree', 'a.txt'), ('update-index', '--no-skip-worktree', 'a.txt'), 'a.txt'),
                                 (('update-index', '--assume-unchanged', 'a.txt'), ('update-index', '--no-assume-unchanged', 'a.txt'), 'a.txt'),
                                 (('sparse-checkout', 'set', '--cone', 'x', '.agents'), ('sparse-checkout', 'disable'), 'y/b.txt')):
            self.git(*hide)
            if name == 'a.txt':
                self.write(name, 'not what the commit has\n')
            self.assertEqual(proof_code.waiting(self.shop), [], 'Git does not say it')
            said, = self.check()
            self.assertIn('Git does not look at {}: show it with git update-index --no-skip-worktree --no-assume-unchanged <file>, or with '
                          'git sparse-checkout disable'.format(name), said)
            self.assertIsNone(self.passed())
            self.git('checkout', '-q', '-f', 'HEAD', '--', 'x')
            self.write('a.txt', 'one\n')
            self.git(*show)
        self.assertEqual(self.check(), [])
        self.git('add', '-f', *(['feature_list.json'] if (self.shop / 'feature_list.json').exists() else ['a.txt']))
        self.write('progress/current.md', 'x\n')
        self.git('add', '-f', 'progress/current.md')
        self.commit('a record')
        self.git('update-index', '--skip-worktree', 'progress/current.md')
        self.assertEqual(self.check(), [], 'a record is not code')

    def test_r5_a_check_that_builds_in_a_submodule_counts_and_one_that_changes_it_does_not(self):
        library = self.root / 'library'
        library.mkdir()
        self.git('init', '-q', '-b', 'main', cwd=library)
        self.commit('start', cwd=library, c_txt='one\n')
        self.start()
        self.git('-c', 'protocol.file.allow=always', 'submodule', '--quiet', 'add', str(library), 'vendor')
        self.git('config', '-f', '.gitmodules', 'submodule.vendor.ignore', 'all')
        self.commit('with it')
        self.assertEqual(self.check(build='touch vendor/c.o'), [])
        self.assertIsNotNone(self.passed())
        self.assertIn('vendor', self.check(build='echo two >vendor/c.txt')[0])
        self.git('checkout', '-q', 'c.txt', cwd=self.shop / 'vendor')
        self.commit('another', cwd=self.shop / 'vendor')
        self.assertIn('vendor', self.check()[0])

    def test_r5_a_commit_while_it_runs(self):
        self.start()
        self.refused('there was another commit when it ended', build='git commit -q --allow-empty -m meanwhile')

    def test_r5_a_run_that_leaves_checks_out(self):
        self.start()
        for option in ('--spec-only', '--py-only', '--ts-only', '--go-only'):
            self.refused(option + ' leaves checks out', option)
        self.check('--spec-only', '--quiet')
        self.assertNotIn('does not count', '\n'.join(self.check('--group', 'none', code=1)))

    def test_r5_an_error_changes_no_result_and_is_said_in_one_line(self):
        self.start()
        script = self.shop / '.agents/lib/proof_runs.py'
        text = script.read_text(encoding='utf-8')
        for broken, said in (('raise SystemExit("one\\ntwo")\n', 'two'), ('import nothing_like_this\n', "ModuleNotFoundError: No module named 'nothing_like_this'"),
                             (text.replace('said = begin(sys.argv[2]) if', 'said = None if'), 'proof_runs.py did not say how it began'),
                             (text.replace('def begin(root):\n', 'def begin(root):\n    raise OSError("no\\nroom")\n'), 'no room')):
            script.write_text(broken, encoding='utf-8')
            self.git('commit', '-q', '-am', 'broken')
            for options in ((), ('--quiet',)):
                for build, code in (('true', 0), ('false', 1)):
                    lines = self.check(*options, build=build, code=code)
                    self.assertTrue(lines == [NOT + said] or code and not lines, self.said)


class SettingsTests(ProofTest):
    ALL = {'approval': True, 'checks': True, 'merged': True, 'review': True, 'main_line': None}

    def test_r18_every_gate_is_on_unless_the_project_says_no(self):
        self.assertEqual(proof_code.settings(self.shop), self.ALL, 'no manifest')
        for said in ({}, {'review': False}, {'main_line': 'develop', 'checks': True}, dict(self.ALL, main_line='x')):
            self.settings(proofs=said)
            self.assertEqual(proof_code.settings(self.shop), dict(self.ALL, **said))
        self.settings(verification={'require_full_before_done': True})
        self.assertEqual(proof_code.settings(self.shop), self.ALL)

    def test_r18_wrong_settings_are_refused_and_named(self):
        for said, named in ((None, 'must be an object'), ([], 'must be an object'), (False, 'must be an object'), ({'reviews': False}, "'reviews'"),
                            ({'checks': 'no'}, 'checks must be true or false'), ({'merged': None}, 'merged must be'), ({'approval': 0}, 'approval must be'),
                            ({'main_line': ''}, 'main_line must be'), ({'main_line': None}, 'main_line must be'), ({'main_line': ['main']}, 'main_line must be')):
            self.settings(proofs=said)
            with self.assertRaises(ValueError, msg=json.dumps(said)) as refused:
                proof_code.settings(self.shop)
            self.assertIn('"proofs" in .agents/agentic.json', str(refused.exception))
            self.assertIn(named, str(refused.exception))
        self.settings(proofs={'checks': False}, verification={'require_full_before_done': True})
        self.assertRaisesRegex(ValueError, 'verification.require_full_before_done', proof_code.settings, self.shop)


if __name__ == '__main__':
    main()
