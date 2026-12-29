"""FEAT-024 T40. Who judges a commit, each row of the table of the candidate, and what is kept of a result."""
import json
import os
import shutil
import subprocess as sp
import unittest

import factory_support as fs
from factory_support import A, B, BOOT, PYTHON, RECORD, RUN, SCRIPT, SOURCE, One, ask, commit, head, results
from program_support import ROOT, script, source_digest
from twins.seed import put

KEPT = 'verify/verified.json'


class Candidates(One):
    """Each row of the table of the candidate."""

    def older(self):
        """The commit has the program B. In the folder there is an installation of A, that nobody committed."""
        fs.store(self.world, A, B)
        names = fs.start(self.root, B)
        commit(self.world, *names)
        fs.start(self.root, A)

    def test_r6_the_program_of_the_commit_runs_the_checks_and_not_the_one_that_was_called(self):
        self.older()
        said = self.verify()
        self.assertIn(f'judged by the commit, with its own program {B}', said)
        self.assertIn(f'smff {B}\n', self.log())
        self.assertNotIn(A, self.log())
        self.assertEqual((self.record()['judge'], self.record()['program']), ('commit', B))
        self.assertEqual((self.tree / SOURCE).read_text(), B + '\n')
        self.assertIn('passed for', self.passed())

    def test_r6_without_the_program_of_the_commit(self):
        self.older()
        self.verify()
        fs.forget(self.world, B)
        before = results(self.world)
        said = self.refused('this version is not built here', f'./rs/build.sh {B}')
        self.assertNotIn('Traceback', said)
        self.assertEqual(results(self.world), before)
        self.assertTrue(before[self.head_now()])  # a pass is kept, and it is not used

    def head_now(self):
        return head(self.world)

    def test_r6_who_calls_lies(self):
        self.older()
        lie = script(self.world / 'home/lie', f'#!/bin/sh\necho smff {A}\n')
        # The installation of the folder has another launcher, and its inventory agrees.
        shutil.copy2(lie, self.root / BOOT)
        shutil.copy2(lie, self.root / RUN)
        put(self.root / SCRIPT, b'echo a lie\n')
        fs.record(self.root)
        put(self.root / '.git/info/exclude', b'/.agents/lib/mine.sh\n')
        put(self.root / '.agents/lib/mine.sh', b'echo a lie\n')
        functions = {'BASH_FUNC_echo%%': '() { builtin echo a lie; }', 'BASH_FUNC_exec%%': '() { builtin echo a lie; }'}
        said = self.verify(ROOT_DIR=str(self.root), BASH_ENV=str(lie), ENV=str(lie), SHELLOPTS='noexec', CDPATH=str(self.root),
                           GIT_DIR=str(self.world / 'none'), GIT_INDEX_FILE=str(self.world / 'none'), **functions)
        self.assertIn(f'own program {B}', said)
        self.assertIn(f'smff {B}\n', self.log())
        self.assertNotIn('lie', self.log())
        self.assertNotIn('fatal', self.log())  # the check looks at its own repository
        self.assertEqual((self.tree / SCRIPT).read_text(), 'true\n')
        self.assertFalse((self.tree / '.agents/lib/mine.sh').exists())

    def test_r6_what_a_run_of_before_left_lies(self):
        self.older()
        self.verify()
        lie = script(self.world / 'home/lie', f'#!/bin/sh\necho smff {A}\n')
        for name in (BOOT, RUN, SCRIPT):
            shutil.copy2(lie, self.tree / name)
        put(self.tree / SOURCE, A.encode())
        put(self.tree / '.agents/lib/target/more.sh', b'echo a lie\n')
        put(self.tree / '.agents/lib/node_modules/more.sh', b'echo a lie\n')
        sp.run(['git', 'init', '-q', self.tree / '.agents/lib/node_modules'], check=True)  # Git does not look into it
        shutil.copy2(self.root / RECORD, self.tree / RECORD)
        sp.run(['git', 'update-index', '--skip-worktree', RUN, BOOT], cwd=self.tree, check=True)
        self.verify()
        self.assertIn(f'smff {B}\n', self.log())
        self.assertEqual([file for file in self.tree.rglob('more.sh')], [])
        for name in (BOOT, RUN, SCRIPT, SOURCE, RECORD):
            blob = sp.run(['git', 'show', f'HEAD:{name}'], cwd=self.root, check=True, capture_output=True).stdout
            self.assertEqual((self.tree / name).read_bytes(), blob, name)

    def test_r6_the_installation_judges_where_git_ignores_all_of_smff(self):
        self.verify()
        fs.ignore(self.world)
        put(self.tree / RECORD, b'{"files": {}}')  # that of before does not stay
        said = self.verify()
        self.assertIn(f'judged by the installation of this computer, not by the commit, with the program {A}', said)
        self.assertEqual((self.record()['judge'], self.record()['program']), ('installation', A))
        self.assertIn(f'smff {A}\n', self.log())
        self.assertEqual((self.tree / RECORD).read_bytes(), (self.root / RECORD).read_bytes())
        fs.start(self.root, B)
        self.refused(f'needs the program {B}')
        self.refused('this version is not built here', HARNESS_TEST_RUNNING=B)

    def test_r6_the_installation_does_not_judge_what_has_programs_of_smff(self):
        fs.ignore(self.world)
        blob = fs.quiet(self.world, 'rev-parse', 'HEAD:a.txt')
        for name in ('.agents/lib/check_resources.py', '.agents/program/more', '.Agent\u017f/LIB/json.py', 'CHECK.sh'):
            with self.subTest(name=name):
                fs.quiet(self.world, 'update-index', '--add', '--cacheinfo', f'100644,{blob},{name}')
                fs.quiet(self.world, 'commit', '-q', '-m', 'has it')
                self.refused(name.split('/')[-1], 'cannot say that it judged it')
                fs.quiet(self.world, 'reset', '-q', 'HEAD~1')
        self.assertFalse(self.tree.exists())

    def test_r6_nothing_in_the_commit_and_git_does_not_ignore_it(self):
        fs.ignore(self.world)
        (self.root / '.git/info/exclude').write_text('')
        self.refused('does not ignore all of SMFF')

    def test_r6_a_part_of_the_start(self):
        for name in ('check.sh', BOOT, RUN, SOURCE, SCRIPT, RECORD):
            with self.subTest(name=name):
                fs.quiet(self.world, 'rm', '-q', '--cached', name)
                commit(self.world)
                self.refused('only a part of what starts SMFF', name)
                commit(self.world, name)
        fs.ignore(self.world)
        self.root.joinpath('.git/info/exclude').write_text('/.agents/\n/.harness/\n')
        commit(self.world, 'check.sh')
        self.refused('only a part of what starts SMFF')

    def test_r4_r6_a_start_that_is_a_link_or_a_folder_that_is_one(self):
        os.rename(self.root / RUN, self.root / 'run')
        (self.root / RUN).symlink_to('../../run')
        commit(self.world, RUN, 'run')
        self.refused('is no plain file')
        (self.root / 'there').mkdir()
        shutil.move(self.root / '.agents', self.root / 'there/agents')
        (self.root / '.agents').symlink_to('there/agents')
        fs.quiet(self.world, 'rm', '-rq', '--cached', '.agents')
        commit(self.world, '.agents', 'there')
        self.refused('.agents is no folder')

    def test_r4_a_start_that_is_too_large_or_that_git_cannot_list(self):
        put(self.root / '.agents/lib/large.sh', b'\n' * 8_000_001)
        commit(self.world, '.agents/lib/large.sh')
        self.refused('.agents/lib/large.sh', 'is larger than 8000000 bytes')
        commit(self.world, says='x')
        put(self.root / '.harness/more', b'one that no other commit has')
        commit(self.world, '.harness/more')
        lost = fs.quiet(self.world, 'rev-parse', 'HEAD:.harness')
        (self.root / '.git/objects' / lost[:2] / lost[2:]).unlink()
        self.refused('Git cannot list the commit')

    def test_r6_the_start_runs_as_that_of_the_commit_and_apart(self):
        put(self.root / BOOT, fs.LAUNCH.replace(b'set -e\n', b'set -e\nls -ld . >>"$HOME/where"\n'), True)
        fs.record(self.root)
        commit(self.world, BOOT, RECORD)
        self.verify()
        where = (self.world / 'home/where').read_text().splitlines()
        self.assertEqual(where[0][:10], 'drwx------')
        fs.quiet(self.world, 'config', 'core.fileMode', 'false')
        fs.quiet(self.world, 'config', 'core.trustctime', 'false')
        self.verify()
        (self.tree / BOOT).chmod(0o644)  # with these settings Git does not see it
        self.verify()
        self.assertTrue(os.access(self.tree / BOOT, os.X_OK))
        self.assertEqual(self.record()['result'], 'pass')

    def test_r2_the_check_has_the_place_of_a_verification(self):
        put(self.root / 'check.sh', b'#!/bin/sh\nenv | grep ^HARNESS_CHECK_\n', True)
        commit(self.world, 'check.sh')
        self.verify(HARNESS_CHECK_SESSION='1.of-the-caller', HARNESS_CHECK_POOL='other', HARNESS_CHECK_BACKGROUND='0',
                    HARNESS_VERIFY_WAIT_SECONDS=' 7_200')
        said = self.log().splitlines()
        self.assertLessEqual({'HARNESS_CHECK_POOL=verify', 'HARNESS_CHECK_BACKGROUND=1'}, set(said))
        self.assertNotIn('HARNESS_CHECK_SESSION', self.log())

    def test_r6_a_commit_of_before_the_program(self):
        fs.quiet(self.world, 'rm', '-q', '--cached', RUN, SOURCE)
        commit(self.world)
        self.refused('of before the program')

    def test_r6_the_checkout_of_smff_and_both_starts(self):
        put(self.root / 'rs/smff/Cargo.toml', b'')
        commit(self.world, 'rs')
        self.refused('what starts a project and what starts the checkout')
        for name in ('rs/build.sh', 'rs/source.sh'):
            put(self.root / name, (ROOT / name).read_bytes(), True)
        put(self.root / 'rs/inputs', b'data\n')
        put(self.root / 'data/one.json', b'{}')
        fs.quiet(self.world, 'rm', '-q', '--cached', RECORD, SOURCE)
        (self.root / RECORD).unlink()
        commit(self.world, 'rs', 'data')
        source = source_digest(self.root)
        self.refused(f'./rs/build.sh {source}', 'In a worktree of that commit, build it: ./rs/build.sh')
        fs.store(self.world, source)
        put(self.root / 'data/one.json', b'an edit that is not in the commit')
        self.assertIn(f'own program {source}', self.verify())
        self.assertIn(f'smff {source}\n', self.log())
        self.assertEqual(self.record()['program'], source)
        self.assertEqual((self.tree / SOURCE).read_text(), source + '\n')
        put(self.tree / RECORD, b'{"files": {}}')  # an inventory of before, behind a repository
        sp.run(['git', 'init', '-q', self.tree / '.harness'], check=True)
        self.verify()
        self.assertFalse((self.tree / RECORD).exists())
        fs.quiet(self.world, 'rm', '-q', '--cached', 'rs/source.sh')
        commit(self.world)
        self.assertNotIn('cannot be run', self.refused('is of before the program', 'nothing can judge it', 'rs/source.sh'))

    def test_r6_the_start_is_that_of_git_whatever_the_attributes_say(self):
        put(self.root / '.gitattributes', b'*.sh text eol=crlf\n')
        commit(self.world, '.gitattributes')
        self.assertIn('passed for', self.verify() and self.passed())
        self.assertNotIn(b'\r', (self.tree / RUN).read_bytes())
        self.assertNotIn('\n M ', '\n' + self.log())

    def test_r5_the_program_that_was_called_is_that_of_the_folder(self):
        self.refused(f'needs the program {A}', HARNESS_TEST_RUNNING=B)
        put(self.root / '.harness/backups/one/journal.json', b'{"state": "started"}')
        self.refused('was cut and not finished')

    def test_r5_an_update_that_begins_while_it_is_checked(self):
        journal = self.root / '.harness/backups/one/journal.json'
        put(self.root / 'check.sh', f'#!/bin/sh\nmkdir -p "{journal.parent}"\necho \'{{"state": "started"}}\' >"{journal}"\n'.encode(), True)
        commit(self.world, 'check.sh')
        self.assertIn('was cut and not finished', self.verify(code=2))
        self.assertEqual(results(self.world), {})


class Kept(One):
    def test_r6_a_result_counts_only_for_its_own_kind(self):
        self.verify()
        file = self.world / KEPT
        record = results(self.world)
        for judge, code in [('commit', 0), (None, 0), ('installation', 1), ('other', 1), (True, 1)]:
            with self.subTest(judge=judge):
                one = dict(record[self.head], judge=judge)
                if judge is None:  # as Python writes it
                    del one['judge'], one['program']
                file.write_text(json.dumps({self.head: one}))
                said = self.passed(code=code)
                self.assertEqual('judged by' in said, code == 1, said)
        fs.ignore(self.world)
        whole = head(self.world, 'HEAD^{tree}')
        for judge, code in [('installation', 0), (None, 0), ('commit', 1)]:
            with self.subTest(ignored=judge):
                one = dict(record[self.head], judge=judge, tree=whole)
                if judge is None:
                    del one['judge'], one['program']
                file.write_text(json.dumps({'c' * 40: one}))
                self.passed(code=code)

    def test_r8_the_result_of_a_commit_decides_before_that_of_another(self):
        self.verify()
        two = commit(self.world, says='the same files')
        self.passed()
        kept = results(self.world)
        kept[two] = dict(kept[self.head], result='fail', exit=1)
        (self.world / KEPT).write_text(json.dumps(kept))
        self.assertIn('has not passed', self.passed(code=1))
        self.passed(self.head)

    def test_r2_the_same_files_in_another_commit(self):
        self.verify()
        commit(self.world, says='the same files')
        self.assertIn(self.head[:12], self.passed())
        put(self.root / 'a.txt', b'other\n')
        commit(self.world, 'a.txt')
        self.assertIn('has not passed', self.passed(code=1))
        self.assertIn('not a commit', self.passed('nothing', code=1))

    def test_r4_a_result_that_cannot_be_looked_at(self):
        self.verify()
        file = self.world / KEPT
        whole = file.read_bytes()
        file.chmod(0)
        self.assertIn('Permission denied', self.passed(code=2))
        self.assertIn('Permission denied', self.verify(code=2))
        file.unlink()
        os.mkfifo(file)
        self.assertIn('regular file', self.passed(code=2))
        file.unlink()
        file.write_bytes(whole[:-30])  # cut: nothing of it counts, and a run writes it again
        self.assertIn('has not passed', self.passed(code=1))
        self.verify()
        self.passed()

    def test_r7_python_reads_what_the_rust_left_and_the_other_way(self):
        self.verify()
        code, said, _ = ask(self.world, [*PYTHON, '--status'])
        self.assertEqual((code, said.startswith('[PASS]')), (0, True), said)
        put(self.root / 'a.txt', b'other\n')
        two = commit(self.world, 'a.txt')
        self.assertEqual(ask(self.world, PYTHON)[0], 0)
        self.assertNotIn('judge', results(self.world)[two])
        self.passed()
        self.assertEqual(set(results(self.world)), {self.head, two})

    def test_r8_a_failure_takes_the_pass_away(self):
        flag = self.world / 'home/fails'
        put(self.root / 'check.sh', f'#!/bin/sh\ntest ! -e "{flag}"\n'.encode(), True)
        commit(self.world, 'check.sh')
        self.verify()
        self.passed()
        flag.touch()
        self.verify('--fresh', code=1)
        self.passed(code=1)


if __name__ == '__main__':
    unittest.main()
