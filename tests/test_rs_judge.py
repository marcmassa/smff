"""FEAT-024 R5. No result is used nor kept without a judge."""
import json
import os
import shutil
import signal
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import rs_probe
from program_support import PROGRAM, ProgramTest
from rs_probe import Raised, ask
from test_rs_base_limit import invoke
from test_update import BASE, KILLED, NEXT, ROOT, UpdateTest

import install_record
import update

OLD, NEW, SOURCE = 'a' * 64, 'b' * 64, '.agents/program/source'
VERSIONS = (ROOT / '.agents/schemas/versions.json').read_text()
START = {'.agents/bootstrap.sh': '#!/bin/sh\n', '.agents/program/run.sh': '#!/bin/sh\n', '.agents/lib/common.sh': 'true\n',
         '.agents/schemas/versions.json': VERSIONS}


class JudgeTest(UpdateTest):
    def setUp(self):
        super().setUp()
        self.project = self.tree('a project', {**BASE, **START, SOURCE: OLD + '\n'})
        self.release = self.tree('next', {**NEXT, **START, SOURCE: NEW + '\n'})

    def git(self, root, *args):
        done = subprocess.run(['git', '-c', 'user.name=Example', '-c', 'user.email=person@example.com', *map(str, args)], cwd=root,
                              env=dict(os.environ, GIT_CONFIG_GLOBAL='/dev/null'), capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.strip()

    def repository(self, root=None):
        root = root or self.project
        self.git(root, 'init', '-q')
        self.git(root, 'add', '-A')
        self.git(root, 'commit', '-qm', 'A version', '--allow-empty')
        return root

    def judge(self, root=None, running=OLD):
        return ask('judge.of', root=root or self.project, running=running)

    def no(self, words, name='judge.of', **values):
        if name == 'judge.of':
            values = dict(dict(root=self.project, running=OLD), **values)
        with self.assertRaisesRegex(Raised, words) as raised:
            ask(name, **values)
        return str(raised.exception)

    def install(self, root=None):
        """The inventory again, after a change that an installation would have made."""
        root = root or self.project
        (root / '.harness/installed.json').unlink()
        install_record.create(root)


class Programs(JudgeTest):
    def test_r5_the_program_that_the_project_asks_for_and_no_other(self):
        self.assertEqual(self.judge(), dict(root=str(self.project), program=OLD, kind='commit'))
        for running in (NEW, '', OLD.upper(), OLD + '\n', OLD[:63]):
            said = self.no(f'needs the program {OLD}', running=running)
            self.assertIn(str(self.project), said)
            self.assertIn(f'./rs/build.sh {OLD}', said)

    def test_r5_a_source_that_nobody_installed(self):
        source = self.project / SOURCE
        for text, why in [(NEW + '\n', 'not the one that SMFF installed'), (OLD, 'not the one that SMFF installed'), ('', 'no source digest'),
                          ('A' * 64 + '\n', 'no source digest'), (OLD + 'a\n', 'no source digest'), ('x' * 5000, 'larger than')]:
            with self.subTest(text=text[:70]):
                source.write_text(text)
                self.no(why, running=NEW if text.startswith(NEW) else OLD)
        source.unlink()
        self.no('is missing')
        os.mkfifo(source)
        self.no('not a regular file')
        source.unlink()
        source.write_text(OLD + '\n')
        self.judge()
        source.chmod(0)
        self.no('Permission denied')

    def test_r5_a_build_without_a_commit_says_who_can_build_it(self):
        (self.project / SOURCE).write_text(OLD + '\nuncommitted\n')
        self.install()
        self.assertEqual(self.judge()['program'], OLD)
        self.assertIn('Only the checkout that installed it', self.no('needs the program', running=NEW))

    def test_r5_an_inventory_that_is_missing_or_broken(self):
        record = self.project / '.harness/installed.json'
        whole = record.read_bytes()
        for text in (b'', b'{', b'[]', b'{"files": {}}', whole.replace(b'"files"', b'"other"')):
            record.write_bytes(text)
            self.assertRaises(Raised, self.judge)
        record.unlink()
        self.no('not the one that SMFF installed')

    def test_r5_an_inventory_of_a_later_framework(self):
        record = self.project / '.harness/installed.json'
        record.write_text(json.dumps(dict(json.loads(record.read_text()), framework_version='99.0.0')))
        self.no('99.0.0')

    def test_r5_the_checkout_goes_by_its_last_build(self):
        checkout = self.base / 'checkout'
        for name, text in {'rs/smff/Cargo.toml': '', SOURCE: OLD + '\n'}.items():
            self.write(name, text, checkout)
        self.assertEqual(self.judge(checkout)['program'], OLD)
        self.assertRegex(self.no('needs the program', root=checkout, running=NEW), r'\. Build it: ./rs/build\.sh$')
        (checkout / SOURCE).unlink()
        self.no('is missing.*Build it', root=checkout)

    def test_r5_nobody_makes_a_judge_without_the_check(self):
        rs = ProgramTest.checkout(SimpleNamespace(root=self.base)) / 'rs'
        (rs / 'checks/tests/made.rs').write_text(
            'use checks::judge::{Judge, Kind};\nfn main() { let _ = Judge { root: ".".into(), home: ".".into(), program: "a".into(), kind: Kind::Commit }; }\n')
        work, env = rs_probe._workspace()
        done = invoke(rs, 'cargo', 'check', '-p', 'checks', '--test', 'made', '--offline', '--locked', '-j', '1', '--target-dir', work / 'contracts',
                      env=env, check=False, timeout=110)
        self.assertNotEqual(done.returncode, 0)
        self.assertIn(b'E0451', done.stderr)


class Updates(JudgeTest):
    def cut(self, function, call, *args):
        done = subprocess.run([sys.executable, '-c', KILLED, str(ROOT / '.agents/lib'), function, str(call), '--release', str(self.release),
                               *map(str, args)], text=True, capture_output=True)
        self.assertIn(done.returncode, (0, -signal.SIGKILL), done.stdout + done.stderr)
        return done.returncode != 0

    def content(self, root):
        return {path.relative_to(root): path.read_bytes() for path in root.rglob('*')
                if path.is_file() and '.harness/backups' not in path.as_posix()}

    def points(self, *args):
        """Each point where the work can be cut, in a project of its own: whether it was judged, and its journals."""
        seen = set()
        for function in ('_write_json', '_mutate', '_back_up', '_copy'):
            for call in range(1, 40):
                project = self.base / f'{function}{call}{args[0]}'
                shutil.copytree(self.project, project)
                before = self.content(project)
                if not self.cut(function, call, args[0], project, *args[1:]):
                    self.assertGreater(call, 1, function)
                    break
                states = [json.loads(path.read_text())['state'] for path in project.glob('.harness/backups/*/journal.json')]
                with self.subTest(function=function, call=call, states=states):
                    if 'started' in states:
                        said = self.no('was cut and not finished', root=project)
                        self.assertIn(f"update-restore '{project}'" if ' ' in str(project) else f'update-restore {project}', said)
                        self.no('was cut and not finished', root=project, running=NEW)
                        update.restore_update(project)
                        self.assertEqual(self.judge(project)['program'], OLD)
                    else:
                        self.assertEqual(self.content(project), before)
                        self.judge(project)
                seen.add('started' in states)
            else:
                self.fail('it never ends')
        return seen

    def test_r5_an_update_that_was_cut_in_each_of_its_points(self):
        plan = update.plan_update(self.project, self.release)['plan_digest']
        self.assertEqual(self.points('apply', '--plan', plan), {True, False})

    def test_r5_a_restore_that_was_cut_in_each_of_its_points(self):
        self.apply()
        self.assertEqual(self.judge(running=NEW)['program'], NEW)
        for function in ('_write_json', '_copy'):
            for call in range(1, 20):
                project = self.base / f'{function}{call}'
                shutil.copytree(self.project, project)
                if not self.cut(function, call, 'restore', project):
                    break
                states = [json.loads(path.read_text())['state'] for path in project.glob('.harness/backups/*/journal.json')]
                if 'started' in states:
                    self.no('was cut and not finished', root=project, running=NEW)
                    self.no('was cut and not finished', root=project)
            self.assertGreater(call, 1)
        update.restore_update(self.project)
        self.assertEqual(self.judge()['program'], OLD)

    def test_r5_a_journal_that_nobody_can_read(self):
        name = self.apply()['id']
        journal = self.project / '.harness/backups' / name / 'journal.json'
        whole = json.loads(journal.read_text())
        for text in ('', '{"state": ', '[]', '{}', json.dumps(dict(whole, state='other')), json.dumps(dict(whole, state=['complete']))):
            journal.write_text(text)
            self.no('may be half done: .*update-restore', running=NEW)
        journal.unlink()
        self.judge(running=NEW)  # without one it changed nothing
        os.mkfifo(journal)
        self.no('may be half done', running=NEW)
        journal.unlink()
        journal.symlink_to(self.project / 'check.sh')
        self.no('may be half done', running=NEW)
        journal.unlink()
        journal.write_text(json.dumps(whole))
        self.judge(running=NEW)
        journal.chmod(0)
        self.no('may be half done.*Permission denied', running=NEW)
        journal.chmod(0o600)
        folder = journal.parent
        journal.write_text(json.dumps(dict(whole, state='started')))
        for other in ('x.restored-', 'x.restored-a'):
            folder = folder.rename(folder.with_name(other))
            self.no('was cut', running=NEW)
        folder.rename(folder.with_name('x.restored-12'))
        self.judge(running=NEW)
        folder.parent.chmod(0)
        self.addCleanup(folder.parent.chmod, 0o700)
        self.no('Permission denied', running=NEW)

    def test_r5_a_folder_of_an_update_that_is_a_link(self):
        there = self.base / 'elsewhere'
        there.mkdir()
        backups = self.project / '.harness/backups'
        backups.mkdir()
        (backups / 'one').symlink_to(there)
        self.assertRaises(Raised, self.judge)
        (backups / 'one').unlink()
        self.judge()


class Kinds(JudgeTest):
    def kind(self):
        return self.judge()['kind']

    def test_r5_only_where_git_ignores_all_of_smff_the_installation_judges(self):
        exclude = self.repository() / '.git/info/exclude'
        self.assertEqual(self.kind(), 'commit')
        self.git(self.project, 'rm', '-rq', '--cached', '.')
        self.assertEqual(self.kind(), 'commit')  # nothing is followed, and nothing is ignored
        whole = ['/.agents/', '/.harness/', '/check.sh']
        for lines in (whole[:1], whole[:2], whole[1:]):
            exclude.write_text('\n'.join(lines) + '\n')
            self.assertEqual(self.kind(), 'commit', lines)
        exclude.write_text('\n'.join(whole) + '\n')
        self.assertEqual(self.kind(), 'installation')
        self.git(self.project, 'add', '-f', '.agents/lib/common.sh')
        self.assertEqual(self.kind(), 'commit')
        (self.project / '.agents/lib/common.sh').unlink()  # Git follows it still
        self.assertEqual(self.kind(), 'commit')

    def test_r5_an_installation_that_is_a_link(self):
        exclude = self.repository() / '.git/info/exclude'
        self.git(self.project, 'rm', '-rq', '--cached', '.')
        there = self.base / 'installed'
        (self.project / '.agents').rename(there)
        (self.project / '.agents').symlink_to(there)
        exclude.write_text('/.agents\n/.harness/\n/check.sh\n')
        self.assertEqual(self.kind(), 'installation')
        exclude.write_text('/.agents/\n/.harness/\n/check.sh\n')  # a folder, and a link is none
        self.assertEqual(self.kind(), 'commit')

    def test_r5_a_git_that_does_not_answer_is_no_kind(self):
        self.repository()
        (self.project / '.git/HEAD').write_text('broken\n')
        self.no('ignores SMFF')
        with patch.dict(os.environ, PATH='/nowhere'):
            self.no('No such file.*git')


class Candidates(JudgeTest):
    def setUp(self):
        super().setUp()
        self.start = self.base / 'start'
        shutil.copytree(self.project, self.start)

    def candidate(self, answered=f'smff {OLD}\n', kind='commit', start=None):
        return dict(root=self.project, start=start or self.start, answered=answered, kind=kind)

    def test_r5_the_program_of_the_start_and_the_records_of_the_project(self):
        (self.project / SOURCE).write_text('of another branch\n')
        self.assertEqual(ask('judge.of_candidate', **self.candidate()), dict(root=str(self.project), program=OLD, kind='commit'))
        for answered in ('', f'smff {OLD}', f'smff {OLD}\n\n', f'smff {NEW}\n', f'x\nsmff {OLD}\n', f'smff {OLD}\r\n', OLD):
            self.no('another one answered, or none', 'judge.of_candidate', **self.candidate(answered))

    def test_r5_a_start_with_only_a_part(self):
        for name in ('check.sh', '.agents/bootstrap.sh', '.agents/program/run.sh', '.agents/lib/common.sh'):
            place = self.start / name
            text = place.read_text()
            place.unlink()
            self.no('only a part of the start', 'judge.of_candidate', **self.candidate())
            place.symlink_to(self.project / name)
            self.no('only a part of the start', 'judge.of_candidate', **self.candidate())
            place.unlink()
            place.write_text(text)
        ask('judge.of_candidate', **self.candidate())
        self.write('rs/smff/Cargo.toml', '', self.start)
        self.no('that of SMFF', 'judge.of_candidate', **self.candidate())

    def test_r5_the_start_of_smff_itself(self):
        start = self.base / 'smff'
        names = ('check.sh', '.agents/bootstrap.sh', '.agents/program/run.sh', 'rs/smff/Cargo.toml', 'rs/build.sh', 'rs/source.sh', 'rs/inputs')
        for name in names:
            self.write(name, '', start)
        self.write(SOURCE, OLD + '\n', start)
        ask('judge.of_candidate', **self.candidate(start=start))
        (start / 'rs/source.sh').unlink()
        self.no('only a part', 'judge.of_candidate', **self.candidate(start=start))

    def test_r5_an_update_that_was_cut_in_the_project_or_in_the_start(self):
        for root in (self.project, self.start):
            journal = root / '.harness/backups/one/journal.json'
            self.write('.harness/backups/one/journal.json', '{"state": "started"}', root)
            self.no('was cut', 'judge.of_candidate', **self.candidate())
            journal.unlink()

    def test_r5_an_installation_judges_only_where_git_ignores_smff(self):
        self.repository()
        self.no('ignore all of SMFF', 'judge.of_candidate', **self.candidate(kind='installation'))
        self.git(self.project, 'rm', '-rq', '--cached', '.')
        (self.project / '.git/info/exclude').write_text('/.agents/\n/.harness/\n/check.sh\n')
        self.assertEqual(ask('judge.of_candidate', **self.candidate(kind='installation'))['kind'], 'installation')
        other = self.tree('another start', {**BASE, **START, SOURCE: NEW + '\n'})
        ask('judge.of_candidate', **self.candidate(f'smff {NEW}\n', start=other))
        said = self.no(f'needs the program {OLD}', 'judge.of_candidate', **self.candidate(f'smff {NEW}\n', 'installation', other))
        self.assertIn(f'the start has {NEW}', said)

    def test_r5_an_empty_store_answers_nothing(self):
        shutil.copy2(ROOT / PROGRAM / 'run.sh', self.start / PROGRAM / 'run.sh')
        store = self.base / 'programs'
        store.mkdir(mode=0o700)
        done = subprocess.run(['bash', PROGRAM / 'run.sh', self.start, '--version'], cwd=self.start, capture_output=True,
                              env=dict(os.environ, SMFF_PROGRAMS=str(store)))
        self.assertEqual((done.returncode, done.stdout), (2, b''))
        self.assertIn(b'this version is not built here', done.stderr)
        self.no('another one answered, or none', 'judge.of_candidate', **self.candidate(done.stdout))


if __name__ == '__main__':
    unittest.main()
