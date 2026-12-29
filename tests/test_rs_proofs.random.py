"""FEAT-024 R2–R7. Stories from a new or legacy start through the final proof."""
import json
import random
import unittest

import test_rs_proofs as p
from test_rs_proofs import FEATURE, MANIFEST, PROOF, SAID, Compare, document, git, keep, oid, project, put

SEED = 24163132


def setUpModule():
    p.build()


class Stories(Compare):
    def test_r2_r7_files(self):
        rng = random.Random(SEED)
        print(f'200 histories outside Git, seed {SEED}', flush=True)
        for i in range(200):
            with self.subTest(i=i), project('no-git') as w:
                root = w / 'project'
                checks = [dict(id=str(n), required=rng.choice([True, False])) for n in range(rng.randrange(5))]
                gates = {k: rng.random() < 0.8 for k in ('review', 'checks', 'merged', 'approval')}
                document(root / MANIFEST, dict(quality_checks=checks, proofs=gates))
                f = dict(FEATURE, proofs=None, status=rng.choice(['spec_ready', 'in_progress', 'blocked']))
                if f['status'] == 'spec_ready':
                    self.twin(w, 'check_start', f, approval=dict(reviewer='A'))
                self.assertEqual(self.twin(w, 'start', f), 1)
                put(root / 'code', rng.randbytes(12))
                decision = rng.choice([None, 'approved', 'changes_requested', 'waived'])
                if decision:
                    self.twin(w, 'review', **dict(SAID, decision=decision, reason='a reason'))
                if rng.randrange(2):
                    keep(w, None, rng.choice([True, False]))
                if rng.randrange(3) == 1:
                    put(root / rng.choice(['code', 'progress/note']), rng.randbytes(10))
                full = rng.choice([True, False])
                missing, closed = self.twin(w, 'judge', full=full)
                if missing:
                    if gates['review']:
                        self.twin(w, 'review', **SAID)
                    if gates['checks']:
                        keep(w, None)
                    missing, closed = self.twin(w, 'judge', full=full)
                self.assertEqual(missing, [])
                self.twin(w, 'close', closed=closed)
                self.assertEqual(json.loads((root / PROOF).read_bytes())['closed'], closed)

    def test_r2_r3_r7_git(self):
        rng = random.Random(SEED)
        for i in range(4):
            with self.subTest(i=i), project('runs') as w:
                root = w / 'project'
                f = dict(FEATURE, status='spec_ready', proofs=None)
                self.twin(w, 'check_start', f, approval=dict(reviewer='B'))
                self.twin(w, 'start', f)
                self.assertEqual(json.loads((root / PROOF).read_bytes())['since'], oid(w, 'main'))
                git(w, 'switch', '-qc', 'feat/one')
                for k in range(rng.randint(1, 3)):
                    put(root / ('work' + str(k)), rng.randbytes(6))
                    git(w, 'add', 'work' + str(k))
                    git(w, 'commit', '-qm', 'change')
                self.twin(w, 'review', **dict(SAID, decision=rng.choice(['approved', 'waived']), reason='text'))
                git(w, 'switch', '-q', 'main')
                if i % 2:
                    put(root / 'other', rng.randbytes(5))
                    git(w, 'add', 'other')
                    git(w, 'commit', '-qm', 'colleague')
                if i % 3 == 0:
                    git(w, 'merge', '-q', '--squash', 'feat/one')
                    git(w, 'commit', '-qm', 'squashed')
                else:
                    git(w, 'merge', '-q', '--no-edit', 'feat/one')
                if i % 4:
                    put(root / 'work0', b'later')
                    git(w, 'commit', '-qam', 'later edit')
                keep(w)
                why, closed = self.twin(w, 'judge', full=True)
                self.assertEqual(why, [])
                self.twin(w, 'close', closed=closed)
                self.twin(w, 'exceptions', [dict(FEATURE, status='done')])

    def test_r2_advice(self):
        with project('no-git') as w:
            proof = w / 'project' / PROOF
            ended = dict(FEATURE, status='done')
            for f in (FEATURE, dict(FEATURE, proofs=None)):
                self.twin(w, 'to_finish', f, building=True, ticked=False)
            self.twin(w, 'start')
            self.twin(w, 'exceptions', [ended, dict(ended, id='F-2', name='two')])
            self.twin(w, 'to_finish', building=False, ticked=True)
            self.assertEqual(self.answer(w, 'to_finish', building=True), '')
            document(w / 'project' / MANIFEST, dict(proofs=dict(merged=False, approval=False),
                     quality_checks=[{'id': 'io\n', 'required': False}, None]))
            self.twin(w, 'review', **dict(SAID, decision='waived', reason='one\nline'))
            keep(w, None)
            for ticked in (True, False):
                self.twin(w, 'to_finish', building=False, ticked=ticked)
            self.twin(w, 'close', closed=self.twin(w, 'judge', full=True)[1])
            self.twin(w, 'exceptions', [ended, dict(FEATURE, name='two', id='F-2')])
            self.twin(w, 'review', **SAID)
            self.assertNotIn('closed', json.loads(proof.read_bytes()))
            document(w / 'project' / MANIFEST, dict(proofs={'typo': True}))
            self.twin(w, 'judge', full=False)
            self.twin(w, 'to_finish', building=False, ticked=True)

    def test_r2_legacy(self):
        with project('fast-forward') as w:
            self.twin(w, 'start', dict(FEATURE, proofs=None))
            self.assertIsNone(json.loads((w / 'project' / PROOF).read_bytes())['since'])
            self.assertIn('nobody knows where', self.twin(w, 'review', **SAID, only_records=True))
            self.twin(w, 'review', **SAID)
            self.assertFalse(self.twin(w, 'judge', full=True)[0])
            self.twin(w, 'close', closed={'other': [1, None, 'é']})

    def test_r2_approval_and_revision(self):
        with project('merged') as w:
            proof = w / 'project' / PROOF
            before = json.loads(proof.read_bytes())
            self.twin(w, 'check_start', approval=dict(reviewer='human', assurance='future'))
            for change in (dict(assurance='future'), dict(decision='future')):
                document(proof, dict(before, review=dict(before['review'], **change)))
                self.error(w, PROOF, 'judge')
                self.error(w, PROOF, 'decision')
            document(proof, before)
            document(w / 'project' / MANIFEST, dict(proofs={'review': False}))
            self.twin(w, 'judge', full=True, named='main')
            git(w, 'branch', '-D', 'feat/one')
            self.assertIn('no branch', self.twin(w, 'judge', full=False)[0][0])
            self.twin(w, 'judge', full=True, named='main')

    def test_r2_r4_damaged_start(self):
        with project('no-git') as w:
            path = w / 'project' / PROOF
            put(path, b'{')
            self.error(w, PROOF, 'start', dict(FEATURE, status='spec_ready', proofs=None))
            self.assertEqual(path.read_bytes(), b'{')

    def test_r2_digest(self):
        with project('merged') as w:
            proof = w / 'project' / PROOF
            bad = json.loads(proof.read_bytes())
            bad['review']['code'] = 'f' * 64
            document(proof, bad)
            p.store(w).unlink()
            missing, closed = self.answer(w, 'judge', full=True)
            self.assertIsNone(closed)
            self.assertEqual(len(missing), 2)
            self.assertIn('the reviewed code does not match', missing[0])
            self.assertIn('have it reviewed again', missing[0])
            self.assertIn('workflow-review --feature-id F-1 --decision approved', missing[0])
            self.assertIn('no whole run', missing[1])

    def test_r2_since(self):
        # A previous omission outside this start must not be assigned to this review.
        with project('normal') as w:
            s = p.Stories(w)
            previous = s.add(s.root, p.file('old', b'old'))
            forgotten = s.add(s.root, b'', previous)
            start = s.add(previous, p.file('start', b'start'))
            item = p.file('work', b'work')
            review = s.add(start, item)
            tip = s.add(forgotten, p.file('start', b'start') + item, review)
            ids = s.load()
            git(w, 'branch', '-D', 'scratch')
            git(w, 'branch', 'feat/one', ids[review])
            git(w, 'reset', '--hard', ids[tip])
            path = w / 'project' / PROOF
            document(path, dict(format_version=1, feature_id='F-1', since=ids[start],
                               review=dict(SAID, revision=ids[review], branch='feat/one',
                                           code=p.proof_code.code(w / 'project', ids[review]))))
            keep(w)
            self.assertEqual(self.answer(w, 'judge', full=True)[0], [])
            self.assertNotIn('left_out', self.answer(w, 'review', **SAID, named='main'))

    def test_r2_r4_order(self):
        with project('lost') as w:
            env = p.wrapper(w, '''
case "$*" in
    *"merge-tree"*) touch "$HOME/receipt" ;;
    *"rev-list --topo-order"*) test -f "$HOME/receipt" || exit 98 ;;
esac''')
            self.assertIn('left out', self.answer(w, 'judge', full=True, env=env)[0][-1])
            (w / 'home/receipt').unlink()
            document(w / 'project' / MANIFEST, dict(proofs=dict(review=False)))
            self.assertIn('left out', self.answer(w, 'judge', full=True, env=env)[0][-1])

    def test_r2_r4_slow_brief(self):
        # The Git process cannot answer until the brief has returned. No timing assumption about Git.
        with project('merged') as w:
            env = p.wrapper(w, '''
case "$*" in *"rev-parse --git-common-dir"*)
    echo reached > "$HOME/ready"
    read release
    exit 1 ;;
esac''')
            args = [p.DRIVER, *p.argv('to_finish', full=True)]
            with p.sp.Popen(args, cwd=w / 'project', env=dict(p.observe.environment(w), **env),
                            stdin=p.sp.PIPE, stdout=p.sp.PIPE, stderr=p.sp.PIPE) as child:
                try:
                    self.assertEqual(child.wait(timeout=8), 0)
                    self.assertTrue((w / 'home/ready').exists())
                    self.assertEqual(json.loads(child.stdout.read()),
                                     '`./.agents/bootstrap.sh workflow-validate --feature-id F-1 --target done` '
                                     'says it, once every task is ticked')
                finally:
                    child.stdin.close()


if __name__ == '__main__':
    unittest.main()
