"""R2/R3. Deterministic small graphs compared to Python, including both paths of publication."""
import json
import random
import re
import shutil
import unittest

from factory_support import ask, commit, quiet, results
from test_rs_integrate import PY, RS, Repo, setUpModule
from twins.seed import put

SEED = 24224344


class Histories(Repo):
    def answer(self, world, prefix, args):
        code, out, err = ask(world, [*prefix, *args])
        out = re.sub(r'^\[INFO\] judged by .+\n', '', out, flags=re.M)
        out = re.sub(r'exit (\d+) in \d+ s', r'exit \1 in T s', out)
        refs = quiet(world, 'show-ref', '--heads')
        status = quiet(world, 'status', '--porcelain')
        tree = quiet(world, 'write-tree')
        verified = {k: (v['tree'], v['result'], v['exit']) for k, v in results(world).items()}
        events = world / 'project/.git/smff/activity.jsonl'
        rows = [json.loads(row) for row in events.read_bytes().splitlines()] if events.exists() else []
        return (code, out.replace(str(world), 'WORLD'), err.replace(str(world), 'WORLD'), refs, status, tree, verified,
                [(v['event'], v.get('result'), v.get('commit')) for v in rows])

    def test_r2_r3_random(self):
        randomizer = random.Random(SEED)
        outcomes = set()
        for i in range(14):
            with self.subTest(seed=SEED, index=i):
                root = self.world.parent / f'case{i}'
                shutil.copytree(self.world, root)
                for side in ('other-side', 'main'):
                    if side == 'other-side':
                        quiet(root, 'switch', '-qc', side, randomizer.choice(['main', 'main~1']))
                    else:
                        quiet(root, 'switch', '-q', side)
                    for n in range(randomizer.randint(1, 3)):
                        name = randomizer.choice(['a.txt', 'one', 'path/a file', 'new', 'two'])
                        put(root / 'project' / name, f'{side}{i} {n}\n'.encode())
                        commit(root, name, says=f'{side}{n}')
                if randomizer.choice([False, True]):
                    quiet(root, 'switch', '--detach', '-q', 'HEAD')
                elif randomizer.randrange(2):
                    put(root / 'project/one', b'mine')
                args = [randomizer.choice(['other-side', quiet(root, 'rev-parse', 'other-side')])]
                if randomizer.randrange(2):
                    args.extend(['--into', 'main', '--message', f'merge {i}'])
                second = self.world.parent / f'twin{i}'
                shutil.copytree(root, second)
                expected = self.answer(root, PY, args)
                outcomes.add(expected[0])
                self.assertEqual(self.answer(second, RS, args), expected)
        self.assertEqual(outcomes, {0, 1})


if __name__ == '__main__':
    unittest.main()
