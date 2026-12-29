"""FEAT-024 T36. Compare every step of 220 complete journeys, including the files left by refusals."""
import json
from pathlib import Path
import random
import re
import tempfile
import unittest
from unittest.mock import patch

import test_rs_flow_ops as p
from test_rs_flow_ops import MANIFEST, LIST, PROOF, SPEC, OFF, document, put, setup, spec


def snapshot(root):
    result = {}
    for path in root.rglob('*'):
        key = path.relative_to(root).as_posix()
        data = path.read_bytes() if path.is_file() else None
        if key == PROOF and 'review' in json.loads(data):
            at = json.loads(data)['review']['at']
            assert re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ', at)
            data = data.replace(at.encode(), b'<moment>', 1)
        result[key] = (path.stat().st_mode, data)
    return result


class Stories(unittest.TestCase):
    def story(self, folder, n, rng):
        py, rs = folder / 'py', folder / 'rs'
        sdd = rng.choice([False, True, True])
        review = rng.choice([True, False])
        approval = sdd and rng.choice([False, True])
        feature_row = dict(project_key='∑\t𐀀', id='F-1', status='pending', name='one',
                           other=[1.0, False, None, rng.randrange(10**25), 1.2e-7, 'quote"\\\n'])
        if not sdd or rng.choice([True, False]):
            feature_row.update(sdd=sdd)
        others = [dict(id='X', status='done', name='old', extra=n)]
        rows = [feature_row, *others]
        rng.shuffle(rows)
        data = dict(z=n, features=rows, a={'label': 'étape', 'space': '  '}, rules=dict(maxConcurrent=rng.randint(1, 4)))
        raw = json.dumps(data, ensure_ascii=rng.choice([True, False]), indent=rng.choice([None, 2, 4]))
        manifest = dict(proofs=dict(OFF, approval=approval, review=review),
                        quality_checks=[dict(id='required'), dict(id=f'lint {n}', required=False)])
        for root in (py, rs):
            setup(root)
            put(root / LIST, raw.replace('\n', '\r\n').encode())
            document(root / MANIFEST, manifest)
            if sdd:
                spec(root, tasks=b'- [ ] T1 one\n')

        def step(op, ok=True, **args):
            with patch.object(p.optional, 'ROOT', py):
                expected = p.expected(py, op, **args)
            self.assertEqual(expected[0], int(not ok), (op, args, expected))
            self.assertEqual(p.ask(rs, op, **args), expected, (op, args))
            self.assertEqual(snapshot(rs), snapshot(py), (op, args))

        def move(target, ok=True, **kw):
            step('transition', ok=ok, target=target, **kw)

        if n % 3 == 0:
            move('blocked', reason='pause')
            move('pending')
        if sdd:
            move('spec_ready')
            if approval:
                move('in_progress', ok=False)
            if approval or n % 2:
                step('approve', reviewer=f' Ana {n} ', evidence_ref='réf')
        move('in_progress')
        if n % 4 == 0:
            move('blocked', reason='wait for review')
            move('in_progress')
        if sdd:
            move('done', ok=False)
            for root in (py, rs):
                put(root / SPEC / 'tasks.md', b'- [x] T1 one\n')
        if review:
            if n % 5 == 0:
                step('review', decision='changes_requested')
                move('done', ok=False)
            step('review', decision=rng.choice(['approved', 'waived']), reason='owner')
        move('done')
        self.assertIn('closed', json.loads((rs / PROOF).read_bytes()))
        move('in_progress', reason=f'again {n}')
        self.assertNotIn('closed', json.loads((rs / PROOF).read_bytes()))

    def test_r2_r7_histories(self):
        seed = 24183536
        rng = random.Random(seed)
        for n in range(220):
            with tempfile.TemporaryDirectory() as d, self.subTest(seed=seed, n=n):
                self.story(Path(d), n, rng)


if __name__ == '__main__':
    p.build()
    unittest.main()
