"""FEAT-024 R2/R3. Independent histories imported at once, then pointed to by main one by one."""
import os
import random
import unittest
from unittest.mock import patch

from test_rs_proofs_places import Compare, build, git, projects, proof_places, rs_probe
from test_rs_proofs_code import Stories, advance, file

SEED = 24152930


def setUpModule():
    build()


def after_receipt(s, rng, base, sync):
    name = rng.choice(['path', 'nested/b', 'é', 'specs/templates/design.md'])
    mine = file(name, rng.randbytes(6))
    foreign = file('theirs', rng.randbytes(4))
    old = s.add(base, file('colleague', b'other'))
    main, work = s.add(base, foreign), s.add(base, mine)
    if sync:
        work = s.add(work, foreign, main)
    part = s.add(work, file('part', b'part'))
    received = s.add(main, mine + file('part', b'part'), part)
    edited = s.add(received, file(name, rng.randbytes(7)))
    drop = 'theirs' if sync else name
    tip = s.add(edited, f'D {drop}\n'.encode() + file('colleague', b'other'), old)
    return base, part, tip, [], [(edited, old, tip)], 'sync' if sync else 'edit'


def sample(s, rng, i):
    # Every tenth history exercises the same stripe, every stripe all the shapes.
    shape = i // 10
    base = s.add(s.root, file('base', str(i).encode()) + file('obsolete', b'old'))
    if shape % 5 == 0:
        return after_receipt(s, rng, base, shape % 2)
    work = main = base
    if shape % 2:
        # Resolve an edit/edit conflict inside the review. The branch takes
        # main's version. That merge cannot be blamed on the receiving line.
        edit = file('a.txt', rng.randbytes(4))
        main = s.add(base, edit)
        work = s.add(s.add(work, file('a.txt', b'work')), edit, main)
    sides, links = [], []
    for part in range(rng.randint(2, 4)):
        suffix = rng.choice(['path', 'nested/b', 'é', 'specs/templates/design.md', 'progress/note'])
        name = f'{part}/{suffix}' if part else rng.choice([suffix, '"line\\nname"', '"raw\\377"'])
        change = file(name, rng.choice([b'bytes\0', b'line\r\n', rng.randbytes(6)]), rng.choice(['100644', '100755']))
        if not part and shape % 3:
            change += b'D obsolete\n'
        extra = file(f'file-{part}', rng.randbytes(5))
        work = s.add(work, change + extra)
        main = s.add(main, file(f'other-{part}', rng.randbytes(2)))
        if part == 1 and shape % 4:
            main = s.add(main, file(f'file-{part}', b'conflict'))
        keep = rng.choice([change, change + extra, b'', extra])
        if part == 0 and shape % 3 == 0:
            dev = s.add(main, file('dev', b'dev'))
            branch = s.add(dev, keep, work)
            sides.append((dev, work, branch))
            other = s.add(main, file('parallel', b'p'))
            main = s.add(other, file('dev', b'dev') + keep, branch)
            links.append((other, branch, main))
        else:
            main = s.add(main, keep, work)
    if rng.randrange(2):
        edit = file('last', b'end')
        work = s.add(work, edit)
        main = s.add(main, edit, rng.choice([work, None]))
    return base, work, main, sides, links, None


def oracle(root, review, tip, joins):
    # The owner's rule accumulates omissions. Ask the Python about each
    # individual loss so its early return cannot hide another merge.
    why, files = [], set()
    for join in joins:
        with patch.object(proof_places, '_joins', return_value=[join]):
            reason, left = proof_places.lost(root, review, 'feat/one', 'feat/one')
        why = why or reason
        files.update(left)
    return [why, sorted(files)]


class Histories(Compare):
    def test_r2_newest(self):
        with projects.temporary('normal') as w:
            s = Stories(w)
            commits = [s.add(s.root, file('topic', str(i).encode())) for i in range(12)]
            marks = s.load()
            for i, key in enumerate(commits):
                git(w, 'branch', f'topic-{i}', marks[key])
            git(w, 'branch', '-D', 'scratch')
            git(w, 'worktree', 'add', '-q', '../old', 'topic-0')
            git(w, 'worktree', 'add', '-q', '../young', 'topic-1')
            notes = self.twin(w, 'elsewhere')
            self.assertEqual(len(notes), 10)
            self.assertEqual(notes[:3], ['the worktree young (topic-1)', 'the worktree old (topic-0)', 'topic-11'])

    def test_r2_r3_many_merges(self):
        rng = random.Random(SEED)
        with projects.temporary('normal') as w:
            s = Stories(w)
            trials = [sample(s, rng, i) for i in range(210)]
            marks = s.load()
            outcomes = set()
            stripe = int(os.environ.get('LOSS_STRIPE', random.SystemRandom().randrange(10)))
            self.assertIn(stripe, range(10))
            print(f'{len(trials)} histories, seed {SEED}, LOSS_STRIPE={stripe}, {s.last} commits', flush=True)
            root = w / 'project'
            for index, (base, work, tip, sides, links, later) in enumerate(trials):
                with self.subTest(seed=SEED, index=index):
                    review, main = marks[work], marks[tip]
                    direct = proof_places._joins(root, review, [main])
                    if later == 'sync':
                        # Python lists the sync inside the review too.
                        direct = [edge for edge in direct if edge[0]]

                    def edges(group):
                        return [(True, marks[a], marks[b], marks[c]) for a, b, c in group]
                    # Python visits first-parent deliveries. We also know exactly
                    # which side merges were imported and which sync was reviewed.
                    all_merges = direct + edges(sides + links)
                    expected = all_merges + [(False, b, a, c) for _, a, b, c in all_merges]
                    actual = self.answer(w, 'joins', review, main)
                    self.assertCountEqual(actual, rs_probe.plain(expected))
                    if index % 10 == stripe:
                        advance(w, main)
                        why, files = self.answer(w, 'lost', review, marks[base])
                        check = direct + edges(sides)
                        if later == 'edit':
                            # Ask Python to replay the same orientation as after a fast-forward.
                            _, edited, old, merge = edges(links)[0]
                            check.append((False, old, edited, merge))
                        self.assertEqual([why, files], oracle(root, review, main, check))
                        if later:
                            self.assertEqual(len(files), int(later == 'edit'))
                        outcomes.add((bool(why), bool(files)))
            self.assertGreaterEqual(len(outcomes), 2)


if __name__ == '__main__':
    unittest.main()
