"""T44. Real unswitched dispatcher, isolated Git repositories and the Python command."""
import json
import os
import shutil
import unittest
from unittest.mock import patch

import factory_support as fs
from factory_support import A, B, ask, commit, head, quiet, results
import test_rs_verify_queue as build
import twins
from twins import projects, protections
from twins.seed import document, put

PY = [s.replace('/verify.py', '/integrate.py') for s in fs.PYTHON]
RS = []
QUEUE = 'verify/integrate-queue.json'


def setUpModule():
    build.setUpModule()
    RS[:] = [build.RUST[0], 'integrate', '--root', '.']


class Repo(fs.One):
    def git(self, *args):
        return quiet(self.world, *args)

    def call(self, *args, code=0, prefix=None, **env):
        actual, out, err = ask(self.world, [*(prefix or RS), *args], **env)
        self.assertEqual(actual, code, (out, err))
        if code == 2 and '--drain' not in args:
            self.assertIn('[FAIL] integrate:', err)
        else:
            self.assertFalse(err)
        return out + err

    def topic(self, branch='topic', *files, check=None, source=None):
        self.git('switch', '-qc', branch, 'main')
        names = []
        for name, body in files or [(branch, 'theirs')]:
            put(self.root / name, body.encode())
            names.append(name)
        if source or check:
            names.extend(fs.start(self.root, source or A, check or fs.CHECK))
        tip = commit(self.world, *names, says=branch)
        self.git('switch', '-q', 'main')
        return tip

    def proofs(self, tip, *, verified='commit', full='commit', program=A, other=A, complete=True):
        import proof_code
        if verified:
            row = dict(result='pass', tree=head(self.world, tip + '^{tree}'), exit=0)
            if verified != 'legacy':
                row.update(judge=verified, program=program)
            document(self.world / 'verify/verified.json', {tip: row})
        if full:
            run = dict(commit=tip, at='', full=complete)
            if full != 'legacy':
                run.update(judge=full, program=other)
            document(self.root / '.git/smff/checks.json', {proof_code.code(self.root, tip): run})

    def merged(self, tip, old=None):
        self.assertEqual(self.git('show', '-s', '--format=%P', 'main').split(), [old or self.head, tip])
        self.assertEqual(self.git('status', '--porcelain', '-uno'), '')

    def events(self):
        return [json.loads(row) for row in (self.root / '.git/smff/activity.jsonl').read_text().splitlines()]


class Proofs(Repo):
    def check_reuse(self, expected, **settings):
        tip = self.topic()
        self.proofs(tip, **settings)
        out = self.call('topic', '--message', 'Merge this one')
        self.assertEqual('not verified again' in out, expected, out)
        self.assertEqual(self.git('log', '-1', '--format=%s'), 'Merge this one')
        self.merged(tip)
        self.assertEqual(self.git('-C', str(self.tree), 'rev-parse', 'HEAD'), head(self.world))
        self.assertEqual((self.world / 'verify/tree.note').read_text().splitlines()[2], head(self.world))
        events = ['merge finished'] if expected else ['verification started', 'verification finished', 'merge finished']
        self.assertEqual([e['event'] for e in self.events()], events)
        if not expected:
            self.assertIn('--full --quiet', self.log())

    def test_r2_r6_both(self):
        self.check_reuse(True)

    def test_r2_r6_python(self):
        self.check_reuse(True, verified='legacy', full='legacy')

    def test_r2_r6_only_verified(self):
        self.check_reuse(False, full=None)
        self.assertIn('--fresh', self.log())

    def test_r2_r6_only_full(self):
        self.check_reuse(False, verified=None)

    def test_r2_r6_partial(self):
        self.check_reuse(False, complete=False)

    def test_r6_other_verified(self):
        self.check_reuse(False, verified='installation')

    def test_r6_other_run(self):
        self.check_reuse(False, full='installation')

    def test_r6_other_program_verified(self):
        self.check_reuse(False, program=B)

    def test_r6_other_program_run(self):
        self.check_reuse(False, other=B)

    def test_r6_installation(self):
        self.head = fs.ignore(self.world)
        tip = self.topic()
        self.proofs(tip, verified='installation', full='installation')
        out = self.call('topic')
        self.assertIn('judged by the installation', out)
        self.assertIn('not verified again', out)
        self.merged(tip)

    def test_r6_candidate_program_differs_from_caller(self):
        tip = self.topic(source=B)
        fs.store(self.world, B)
        out = self.call('topic')
        self.assertIn('own program ' + B, out)
        self.merged(tip)
        self.assertEqual(self.record()['program'], B)
        self.assertIn('smff ' + B, self.log())

    def test_r6_condition_1(self):
        tip = self.topic(source=B)
        self.proofs(tip, program=B, other=B)
        for unseen in (False, True):
            if unseen:
                record = self.world / 'verify/verified.json'
                record.unlink()
                os.mkfifo(record)
            self.assertIn('./rs/build.sh ' + B, self.call('topic', code=2))
            self.assertEqual(head(self.world), self.head)
            self.assertFalse((self.world / 'verify/logs').exists())
        self.assertEqual((self.tree / fs.SOURCE).read_text().strip(), B)

    def test_r4_r5_wrong_caller_or_cut(self):
        self.proofs(self.topic())
        put(self.root / fs.SOURCE, (B + '\n').encode())
        self.call('topic', code=2)
        put(self.root / fs.SOURCE, (A + '\n').encode())
        document(self.root / '.harness/backups/x/journal.json', dict(state='started'))
        self.assertIn('was cut', self.call('topic', code=2))
        self.assertFalse(self.tree.exists())
        self.assertEqual(head(self.world), self.head)

    def test_r2_r6_failed_check(self):
        self.topic(check=b'#!/bin/sh\necho failure\nexit 7\n')
        out = self.call('topic', code=7)
        self.assertIn('failure\n[FAIL] the merge', out)
        self.assertEqual(head(self.world), self.head)
        self.assertEqual(list(results(self.world).values())[0]['result'], 'fail')

    def test_r4_unreadable_verified(self):
        self.proofs(self.topic())
        file = self.world / 'verify/verified.json'
        file.unlink()
        os.mkfifo(file)
        out = self.call('topic', code=2)
        self.assertIn('verified.json', out)
        self.assertIn('full verification of', out)
        self.assertTrue(any((self.world / 'verify/logs').glob('*.log')))
        self.assertEqual(head(self.world), self.head)
        self.assertTrue(file.is_fifo())

    def test_r4_bad_run_store(self):
        self.proofs(self.topic())
        runs = self.root / '.git/smff/checks.json'
        runs.unlink()
        os.mkfifo(runs)
        self.assertIn('checks.json', self.call('topic'))
        self.assertIn('--fresh', self.log())

    def test_r2_r3_tag_remote_commit_ref_only(self):
        tip = self.topic()
        self.git('tag', 'topic', 'main')
        self.git('tag', 'main', tip)
        self.git('switch', '-q', '--detach')
        self.assertIn('ref updated', self.call('topic'))
        self.assertEqual(self.git('rev-parse', 'refs/heads/main^2'), tip)
        self.assertEqual(head(self.world), self.head)
        self.assertIn('already in main', self.call(tip))
        self.assertEqual(len(self.events()), 3)

    def test_r4_killed_git(self):
        self.topic()
        real = shutil.which('git')
        put(self.world / 'bin/git', f'#!/bin/sh\nif [ "$3" = merge-base ]; then kill -9 $$; fi\nexec "{real}" "$@"\n'.encode(), True)
        self.assertIn('killed', self.call('topic', code=2, PATH=f'{self.world}/bin:{os.environ["PATH"]}'))
        self.assertEqual(head(self.world), self.head)


class Twins(unittest.TestCase):
    def test_r2_r3_r7_twins(self):
        compare = twins.compare

        def same(expected, actual, accepted=()):
            expected = fs.translate(fs.plain(expected), 'commit')
            compare(expected, fs.plain(actual), accepted)

        def case(project, *args, kind='normal', code=0):
            return dict(project=project, name=' '.join((project, *args)), kind=kind, args=list(args),
                        expected_exit=dict(code=code, reason='integrate.py exit for this action'))

        cases = [case('runs', '--status'), case('runs', '--help'), case('merged', 'feat/one'), case('moving-main', '--status'),
                 case('crlf', '--queue', 'main'), case('merged', '--queue', 'feat/one', '--message', 'queued'),
                 case('merged', 'missing', kind='broken', code=2), case('merged', '--queue', 'absent', kind='broken', code=2),
                 case('two-mains', '--drain', kind='broken', code=2), case('runs', '--queue', '--drain', kind='broken', code=2),
                 case('merged', '--into', 'missing', 'main', kind='hostile', code=2),
                 case('unsaved', 'feat/one', kind='broken', code=1), case('lfs', 'feat/one')]
        with patch.object(projects, 'prepare', fs.prepare), patch.object(twins, 'compare', same):
            twins.check(dict(command='integrate', git=True, cases=cases), python=PY, rust=RS, timeout=15)

    def test_r2_r3_protections(self):
        for name in ('filtered', 'verified', 'unsaved'):
            trial = protections.TRIALS[name]
            with self.subTest(name=name), patch.object(projects, 'prepare', fs.prepare), projects.temporary(trial.project) as world:
                protections.ask(world, trial, RS)


if __name__ == '__main__':
    unittest.main()
