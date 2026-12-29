"""FEAT-024 T20, R2, R9. Random edits in several worktrees, by both languages from the same records."""
import random
import unittest

import test_rs_checks_edit as edit
from test_rs_checks_edit import EDIT, LINT, NAMES, PENDING, SEED, event
from test_rs_checks_quality import CACHE, MANIFEST, setup, write

setUpModule = edit.setUpModule


class Random(edit.Case):
    def places(self):
        """The project, two worktrees of it, another repository beside and one inside, a folder outside, and links."""
        one = self.topic()
        self.git('worktree', 'add', '-q', '-b', 'fix/two', '../two trees/é')
        two = self.world / 'two trees/é'
        for other in ('../other', 'vendor/lib', '../topic/vendor/lib'):
            (self.root / other).mkdir(parents=True)
            self.git('init', '-q', other)
            write(self.root / other / 'a.txt', 'bad')
        write(self.world / 'out/a.txt', 'bad')
        for link, to in (('link.txt', 'a.txt'), ('away.txt', '../out/a.txt'), ('folder', 'sub dir'), ('nothing.txt', 'gone'),
                         ('there', '../topic')):
            (self.root / link).symlink_to(to)
        trees = [self.root, one, two]
        said = [*NAMES, 'link.txt', 'away.txt', 'folder/é ñ.txt', 'nothing.txt', 'there/a.txt', 'gone.txt', 'gone/deep/a.txt', '.', '',
                'sub', '../other/a.txt', 'vendor/lib/a.txt', '../topic/vendor/lib/a.txt', 'vendor/lib', '../out/a.txt', '../gone/a.txt', './sub/../a.txt', '/etc/hosts',
                '.git/HEAD', *(str(tree / name) for tree in trees for name in NAMES[:5]), '../topic', '../topic/gone/a.txt',
                '../two trees/é/line\nbreak.txt']
        return trees, said

    def test_r2_r9_random_edits(self):
        rng = random.Random(SEED)
        trees, said = self.places()
        self.hook('printf "%s\\n" "$HOOK_FILE" >> ran; case "$HOOK_FILE" in *.py) seq 20; exit 1;; esac')
        specs = ['specs/one/tasks.md', 'specs/two/tasks.md']
        seen = set()
        for i in range(45):
            if not i % 3:
                (self.root / PENDING).unlink(missing_ok=True)
            if not i % 6:
                checks = [dict(EDIT, id='lint', command=LINT, paths=rng.choice([['*.txt'], ['**/*.py', 'sub dir/**'], ['*']])),
                          dict(when=['phase'], id='unit', command=['sh', '-c', 'echo unit >> ran; ! grep -q bad a.txt'], paths=['*.txt'])]
                if rng.randrange(2):
                    checks.append(dict(EDIT, id='whole', command=['sh', '-c', 'echo whole >> ran; exit 3'], worktrees=rng.choice([True, False])))
                rng.shuffle(checks)
                write(self.root / MANIFEST, dict(quality_checks=checks, hooks=rng.choice([[], [dict(event='on_code_edit')]])))
            for tree in trees:
                for name in rng.sample(NAMES, 3):
                    write(tree / name, rng.choice(['good', 'fine', 'bad']))
                if rng.randrange(3):
                    write(tree / rng.choice(specs), '## One\n- [{}] a\n## Two\n- [{}] b\n'.format(*rng.choices('x ', k=2)))
            files = rng.sample([*said, *specs, *(str(tree / one) for tree in trees for one in specs)], rng.randrange(1, 4))
            if rng.randrange(2):
                args, data = [part for file in files for part in ('--file', file)], ''
                args = [f'--file={file}' for file in files] if any(f.startswith('-') for f in files) else args
            else:
                files = [file for file in files if file][:1] or ['a.txt']
                args, data = ['--hook-input'], event(files[0])
            if not rng.randrange(3):
                args.append('--reply-json')
            with self.subTest(seed=SEED, index=i, files=files, args=args):
                code, err = self.both(trees, *args, data=data)
                seen |= {(code, 'in ' in err, 'phase complete' in err)}
        self.assertGreaterEqual(len(seen), 5, seen)

    def test_r2_r9_random_places(self):
        rng = random.Random(SEED)
        trees, said = self.places()
        setup(self.root, dict(EDIT, id='never', command=['false'], paths=['*']))
        for i in range(80):
            files = rng.sample(said, rng.randrange(1, 9))
            for tree in trees:
                (tree / CACHE).unlink(missing_ok=True)
            (self.root / PENDING).unlink(missing_ok=True)
            with self.subTest(seed=SEED, index=i, files=files):
                # What is found stays to be asked again: it says where each file was.
                self.both(trees, *(f'--file={file}' for file in files))


if __name__ == '__main__':
    unittest.main()
