"""FEAT-024 T33/T34. The shared trials, real proofs and receipt graphs, and one unseen input at a time."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

import test_rs_flow_rules as p
from test_rs_flow_rules import FEATURE, JOURNAL, LIST, MANIFEST, OFF, PROOF, SPEC, START, approved, listing, spec
from test_rs_proofs import keep, project
from test_rs_proofs_code import Stories, file
from test_rs_proofs_places import start, store, wrapper
import twins
from twins import protections
from twins.seed import document, git, put
import unseen

import proofs
import safe_fs


def setUpModule():
    p.build()


class Projects(p.Compare):
    def test_r2_r4_fault_kinds(self):
        work, env = p.rs_probe._workspace()
        done = p.rs_probe.invoke(work / 'rs', 'cargo', 'test', '--offline', '--locked', '-j1', '-p', 'flow',
                                 '--lib', 'r4_fault_kinds', env=env, check=False)
        if b'check::r4_fault_kinds ...' not in done.stdout:
            raise RuntimeError((done.stdout, done.stderr))
        self.assertEqual(done.returncode, 0, (done.stdout, done.stderr))

    def test_r2_raw_id(self):
        with project('no-git') as w:
            root = w / 'project'
            # Do not mistake a missing id for the literal id "None" when excluding the current feature.
            listing(root, dict(id='None', name='one', status='pending', sdd=False), dict(status='in_progress'))
            self.assertEqual(self.refusal(root, 'maxConcurrent', target='in_progress', id='None'),
                             'maxConcurrent 1 exceeded; already in_progress: None')

    def test_r2_ready(self):
        with project('no-git') as w:
            root = w / 'project'
            listing(root, dict(id='F-1', name='one', status='pending'))
            self.assertEqual(self.twin(root, target='spec_ready'), 'missing spec artifact: requirements.md')
            folder = spec(root)
            for name in ('requirements.md', 'design.md', 'tasks.md'):
                with self.subTest(missing=name):
                    path = folder / name
                    content = path.read_bytes()
                    path.unlink()
                    self.assertEqual(self.twin(root, target='spec_ready'), 'missing spec artifact: ' + name)
                    path.write_bytes(content)
            self.assertEqual(self.twin(root, target='spec_ready')['target'], 'spec_ready')

    def test_r2_r4_spec_limit(self):
        with project('no-git') as w:
            root = w / 'project'
            listing(root, dict(id='F-1', name='one', status='pending'))
            folder = spec(root)
            for name in ('requirements.md', 'design.md', 'tasks.md'):
                with self.subTest(name=name):
                    path = folder / name
                    with path.open('wb') as stream:
                        stream.truncate(8_000_000)
                    self.assertEqual(self.twin(root, target='spec_ready')['target'], 'spec_ready')
                    with path.open('ab') as stream:
                        stream.write(b'!')
                    self.refusal(root, f'{name} is larger than 8000000 bytes', target='spec_ready')
                    path.write_bytes(b'within limit')

    def test_r4_manifest_list_and_directory(self):
        with project('no-git') as w:
            root = w / 'project'
            for name in (MANIFEST, LIST):
                path = root / name
                saved = path.read_bytes()
                path.write_bytes(saved.ljust(8_000_001))
                self.refusal(root, 'larger than 8000000 bytes', 'check')
                path.write_bytes(saved)
            put(root / MANIFEST, b'{"a":' + b'[' * 2000 + b']' * 2000 + b'}')
            self.refusal(root, 'RecursionError', 'check')
            document(root / MANIFEST, {})
            document(root / LIST, None)
            self.refusal(root, LIST, 'check')
            listing(root, dict(id='F-1', name='one', status='pending'))
            folder = spec(root)
            folder.chmod(0o111)
            try:
                self.assertEqual(p.oracle(root, 'validate', target='spec_ready')['target'], 'spec_ready')
                self.refusal(root, 'F-1-one', target='spec_ready')
            finally:
                folder.chmod(0o755)

    def test_r2_r3_twins(self):
        cases = []
        def case(world, op, failure='', **options):
            row = dict(name=world + '-' + op, project=world, args=p.argv(op, **options), kind='normal')
            if failure:
                row.update(kind='hostile' if 'edited' in world else 'broken', expected_exit=dict(code=1, reason=failure))
            cases.append(row)

        for name in ('pending', 'spec_ready', 'in_progress', 'blocked', 'done', 'hook-fail', 'runs', 'crlf', 'no-git', 'empty'):
            case(name, 'check')
        case('hook-cut', 'check', 'unrecovered hook')
        case('spec-edited', 'check', 'changed design')
        case('odd-list', 'check', 'non-object features')
        case('tasks-edited', 'validate', 'changed tasks', target='in_progress')
        case('journal', 'validate', 'unfinished mutation', target='blocked', reason='pause')
        case('review-stale', 'validate', 'more work after review', target='done')
        case('resolved', 'validate', 'manual resolution', target='done')
        for name in ('merged', 'fast-forward', 'rebased', 'squashed'):
            case(name, 'validate', target='done')
        case('in_progress', 'validate', target='in_progress')
        case('blocked', 'validate', target='in_progress')
        case('done', 'validate', target='done')
        case('runs', 'validate', target='blocked', reason='pause')
        prefix = [sys.executable, '-B', str(p.HERE), '--cli']
        twins.check(dict(command='workflow', cases=cases, git=True), python=prefix + ['python'], rust=prefix + [p.DRIVER])
        for name in ('tasks', 'journal'):
            trial = protections.TRIALS[name]
            with project(trial.project) as w:
                protections.ask(w, trial, prefix + [p.DRIVER])

    def test_r2_r3_filter(self):
        with project('runs') as w:
            root = w / 'project'
            listing(root, dict(FEATURE, sdd=False))
            document(root / PROOF, START)
            self.ok(root, 'review', revision='main')
            keep(w)
            (w / 'ran').unlink(missing_ok=True)
            result = self.ok(root, target='done')
            self.assertTrue((w / 'ran').read_bytes().startswith(b'ran'))
            self.assertEqual(result['closed']['not_in_the_main_line'], 'nothing')
            self.assertEqual(result, p.oracle(root, 'validate', target='done'))

    def test_r2_r7_start(self):
        with project('no-git') as w:
            root = w / 'project'
            folder = spec(root)
            one = dict(FEATURE, proofs=None)
            other = dict(id='F-2', name='two', status='in_progress')
            before = dict(START, review=dict(decision='approved', reviewer='A'))
            document(root / PROOF, before)
            listing(root, one, other)
            self.refusal(root, 'nobody has approved', 'start', target='in_progress')
            self.assertEqual(json.loads((root / PROOF).read_bytes()), before)
            one['spec_approval'] = approved(folder)
            listing(root, one, other)
            self.twin(root, target='in_progress')
            with safe_fs.workflow_lock(root):
                proofs.start(root, one)
            expected = (root / PROOF).read_bytes()
            document(root / PROOF, before)
            self.assertEqual(self.ok(root, 'start', target='in_progress'), 1)
            self.assertEqual((root / PROOF).read_bytes(), expected)
            self.assertNotIn('review', json.loads(expected))
            listing(root, dict(one, proofs=1), other)
            self.assertIn('maxConcurrent', self.twin(root, target='in_progress'))

    def test_r2_r4_missing(self):
        with project('merged') as w:
            root = w / 'project'
            store(w).unlink()
            os.mkfifo(store(w))
            error = self.refusal(root, 'checks.json', target='done')
            self.assertNotIn('cannot be done yet', error)
        with project('branch-worktree') as w:
            root = w / 'project'
            row = dict(FEATURE, sdd=False)
            listing(root, row)
            document(root / MANIFEST, dict(verification=dict(require_full_before_done=True)))
            document(root / PROOF, START)
            why = self.twin(root, target='done')
            reasons = why.split('\n  - ')
            self.assertEqual(len(reasons), 4)
            self.assertIn('nobody has reviewed', reasons[1])
            self.assertIn('has not received', reasons[2])
            self.assertIn('--full --quiet', reasons[3])
            self.twin(root, target='done', revision='unknown-revision')
            before = (root / PROOF).read_bytes()
            env = wrapper(w, 'case "$*" in *"rev-list"*) kill -9 $$ ;; esac')
            error = self.refusal(root, 'killed', 'close', target='done', env=env)
            self.assertNotIn('cannot be done yet', error)
            self.assertEqual((root / PROOF).read_bytes(), before)

    def test_r2_r5_full(self):
        with project('merged') as w:
            root = w / 'project'
            store(w).unlink()
            keep(w, full=False)
            document(root / MANIFEST, dict(verification=dict(require_full_before_done=True)))
            self.assertIn('--full --quiet', self.twin(root, target='done'))
            keep(w)
            self.assertTrue(self.twin(root, target='done')['closed']['checks']['full'])
            code, out, err = self.raw(root, target='done', env={'SOURCE': 'b' * 64})
            self.assertEqual((code, out), (2, ''))
            self.assertIn('needs the program', err)
        with project('update-cut') as w:
            code, out, err = self.raw(w / 'project', 'check')
            self.assertEqual((code, out), (2, ''))
            self.assertIn('cut and not finished', err)

    def test_r2_r3_r7_owner(self):
        with project('normal') as w:
            root = w / 'project'
            one = dict(FEATURE, status='spec_ready', proofs=None, spec_approval=approved(spec(root)))
            listing(root, one)
            mark = self.ok(root, 'start', target='in_progress')
            one.update(proofs=mark, status='in_progress')
            listing(root, one)
            story = Stories(w)
            self.assertEqual(json.loads((root / PROOF).read_bytes())['since'], story.root)
            keep_p = file('p', b'p')
            early = story.add(story.root, keep_p + file('q', b'q') + file('r', b'r'))
            review = story.add(early, file('last', b'end'))
            partial = story.add(story.root, keep_p, early)
            tip = story.add(partial, file('last', b'end'), review)
            commits = story.load()
            git(w, 'branch', '-D', 'scratch')
            git(w, 'branch', 'feat/one', commits[review])
            self.assertEqual(self.ok(root, 'review')['revision'], commits[review])
            git(w, 'reset', '--hard', commits[tip])
            listing(root, one)
            keep(w)
            before = (root / PROOF).read_bytes()
            self.assertIn('closed', p.oracle(root, 'validate', target='done'))
            why = self.refusal(root, 'Files left out (q, r).', 'close', target='done')
            self.assertIn('workflow-review --feature-id F-1 --decision approved', why)
            self.assertIn('--revision main', why)
            self.assertEqual((root / PROOF).read_bytes(), before)
            self.assertEqual(self.ok(root, 'review', revision='main')['left_out'], ['q', 'r'])
            result = self.ok(root, 'close', target='done')
            closed = json.loads((root / PROOF).read_bytes())
            self.assertEqual(closed['review']['left_out'], ['q', 'r'])
            self.assertEqual(result['closed'], closed['closed'])
            self.assertEqual(closed['closed']['merged']['commit'], commits[tip])
            listing(root, dict(one, status='done'))
            self.twin(root, 'check')

    def test_r4_unseen(self):
        with tempfile.TemporaryDirectory() as d:
            cases = []
            record = 'progress/work/one.json'
            for i, bad in enumerate([None, MANIFEST, LIST, JOURNAL, record, PROOF, *[f'{SPEC}/{name}.md'
                                                                                 for name in ('tasks', 'requirements', 'design')]]):
                root = Path(d) / str(i)
                start(root)
                document(root / MANIFEST, dict(team_policy='policy.json') if bad == MANIFEST else dict(proofs=OFF))
                document(root / PROOF, {} if bad == PROOF else START)
                listing(root, dict(FEATURE, spec_approval=approved(spec(root)), pending_hook='cut' if bad == LIST else None))
                if bad in (JOURNAL, record):
                    document(root / bad, {})
                elif bad and bad.startswith('specs/'):
                    put(root / bad, b'edit')
                case = dict(project=root)
                if bad:
                    case.update(decides=bad, expected_exit=dict(code=1))
                else:
                    # Judge identifies a checkout by the presence of Cargo.toml, without reading its contents.
                    case.update(may_unsee={'rs/smff/Cargo.toml': {
                        fault: 'Only a marker for Judge' for fault in ('file', 'fifo', 'oversize')}})
                cases.append(case)
            for args in [p.argv('check'), p.argv('validate', target='done')]:
                self.assertEqual(unseen.check([p.DRIVER, *args], cases), (9 * 8 + 2) * 4)


if __name__ == '__main__':
    unittest.main()
