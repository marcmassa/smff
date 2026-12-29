"""FEAT-024 T20, R2, R4, R9. The hook of each edit in both languages, in a project with worktrees and odd names."""
import io
import json
import os
from pathlib import Path
import random
import sys
import unittest
from unittest.mock import patch

import test_rs_checks_phase as phase
import twins
from test_rs_checks_phase import STATE
from test_rs_checks_quality import CACHE, MANIFEST, setup, trial, write
from twins import scenarios

HERE = Path(__file__).resolve()
SIDE = [sys.executable, '-B', str(HERE.with_suffix('.driver.py'))]
PENDING, STAMP = '.harness/pending-edits.json', '.harness/edit-stamp'
SEED = 24102019
EDIT = dict(when=['edit'])
LINT = ['sh', '-c', 'printf "%s\\n" "$1" >> ran; if grep -q bad -- "$1"; then seq 30; echo "found in $1"; exit 1; fi', 'sh', '{file}']
NAMES = ['a.txt', 'sub dir/é ñ.txt', '-n.txt', 'line\nbreak.txt', 'sub/ä.py', 'quote"\'.py', ' lead.txt', '$(x).txt', '.hidden.txt',
         'back\\slash.txt', 'e\u0301.txt']


def setUpModule():
    phase.setUpModule()
    global GATE
    GATE = [phase.GATE[0], 'on-edit', '--root', '.']


def event(file=None):
    return json.dumps(dict(tool_name='Edit', tool_input=dict(file_path=str(file)) if file else dict(command='ls')))


class Case(phase.Case):
    def edit(self, *args, prefix=None, **more):
        return self.call(*args, prefix=prefix or GATE, **more)

    def ran(self, tree=None):
        file = (tree or self.root) / 'ran'
        said = file.read_text().splitlines() if file.exists() else []
        file.unlink(missing_ok=True)
        return said

    def pending(self):
        file = self.root / PENDING
        return json.loads(file.read_bytes())['files'] if file.exists() else None

    def kept_by(self, trees):
        names = (PENDING, STATE, CACHE, 'ran', '.harness/.gitignore')
        return {place: place.read_bytes() for tree in trees for name in names if (place := tree / name).is_file()}

    def both(self, trees, *args, data=''):
        """The same call of the two languages from the same records: what it said, and what it left."""
        stamp = self.root / STAMP
        at = stamp.stat() if stamp.exists() else None
        before = self.kept_by(trees)
        with patch.object(sys, 'stdin', io.StringIO(data)):
            code, out, err = self.python('on-edit', *args)
        after, clock = self.kept_by(trees), stamp.exists()
        for place in after:
            place.unlink()
        for place, data_ in before.items():
            place.write_bytes(data_)
        if at:
            os.utime(stamp, ns=(at.st_atime_ns, at.st_mtime_ns))
        else:
            stamp.unlink(missing_ok=True)
        done = self.edit(*args, code=code, data=data)
        self.assertEqual((done.stdout, done.stderr), (out, err))
        kept = self.kept_by(trees)
        for tree in trees:
            old, new = (json.loads(side.pop(tree / CACHE, b'{}')) for side in (after, kept))
            # R8 also evicts what passed before a failure.
            gone = {name for name in old if name not in new and f'[FAIL] {name} ('.splitlines()[0] in err}
            self.assertEqual(new, {name: at for name, at in old.items() if name not in gone})
        self.assertEqual((kept, stamp.exists()), (after, clock))
        return code, err


class Edit(Case):
    def test_r2_r9_twins(self):
        file = ['--file', 'a.txt']
        cases = [trial('checks', 'edit', *file, code=2), trial('checks reply', 'edit', *file, '--reply-json', project='checks'),
                 trial('checks event', 'edit', '--hook-input', project='checks', code=2),
                 trial('checks changed', 'edit', '--changed', project='checks'),
                 trial('no-checks', 'edit', *file), trial('output', 'edit', *file), trial('stack', 'edit', *file),
                 trial('parts', 'edit', *file, kind='broken'),
                 trial('hang', 'edit', *file, code=2, kind='hostile'), trial('duplicate', 'edit', *file),
                 trial('leftover', 'leftover', *file, code=2, kind='hostile'),
                 trial('tool-missing', 'edit', *file, code=2, kind='broken'),
                 trial('bad-check', 'edit', *file, code=1, kind='broken'),
                 trial('not-json', 'as-is', *file, code=1, kind='broken'),
                 trial('other stage', 'phase', *file, project='checks'),
                 trial('runs', 'scope', *file), trial('worktree', 'scope', '--fi', 'a.txt', '--hook')]
        next(case for case in cases if case['project'] == 'leftover').pop('env')
        with self.assertRaises(ValueError) as said:
            json.loads('{"version": 1,')
        lines = [f'[FAIL] continuous checks: {name}{said.exception}\n' for name in ('', '.agents/agentic.json is not valid JSON: ')]
        next(case for case in cases if case['project'] == 'not-json')['accept'] = [
            dict(field='stderr', python=lines[0], rust=lines[1], reason='It names the file.')]
        # What an error did not let check stays pending. For the second one its folder is also new.
        pending = {PENDING: json.dumps(dict(files=['a.txt']), indent=1) + '\n'}
        folder = {'.harness/.gitignore': '*\n!installed.json\n', CACHE: '{}\n'}
        for name, files, more in (('bad-check', pending, {}),
                                  ('not-json', {**pending, **folder}, {'mode:.harness': '0755', 'type:.harness': 'directory'})):
            fields = {**more, **{f'file:{at}': text for at, text in files.items()}, **{f'mode:{at}': '0644' for at in files}}
            next(case for case in cases if case['project'] == name).setdefault('accept', []).extend(
                dict(field=at.replace(':', ':project/', 1), python=None, rust=text, reason='It keeps what it did not check.')
                for at, text in fields.items())
        cases[2]['stdin'] = event('a.txt')
        cases[-1]['stdin'] = event('../a.txt')
        self.assertTrue(scenarios.CHECKS <= {case['project'] for case in cases})
        twins.check(dict(command='on-edit', cases=cases, git=True), python=[*SIDE, 'python'], rust=[*SIDE, GATE[0]], timeout=60)

    def test_r2_r9_random_changes(self):
        rng = random.Random(SEED)
        trees = [self.topic(dict(EDIT, id='lint', command=LINT, paths=['*.txt'])), self.root]
        for name in NAMES:
            write(self.root / name, 'good')
        for i in range(45):
            stamp = self.root / STAMP
            if not i % 10:
                stamp.unlink(missing_ok=True)
            elif stamp.exists():
                os.utime(stamp, ns=(10**18, 10**18))
            for name in NAMES:
                if rng.randrange(2):
                    write(self.root / name, rng.choice(['good', 'fine', 'bad']))
                at = 10**18 + rng.choice([-10**9, 0, 0, 10**6, 10**9])
                os.utime(self.root / name, ns=(at, at))
            args, data = rng.choice([(['--changed'], ''), (['--hook-input'], event()), (['--hook-input'], '{}'),
                                     (['--hook-input'], '{"tool_input": null}'), (['--changed', '--file', 'a.txt'], ''),
                                     (['--hook-input'], '{"tool_input": {"file_path": ""}}')])
            with self.subTest(seed=SEED, index=i, args=args, data=data):
                self.both(trees, *args, data=data)

    def test_r2_only_the_first_files(self):
        self.make()
        setup(self.root, dict(EDIT, id='lint', command=LINT, paths=['*.txt']))
        for n in range(30):
            write(self.root / f'{n:02}.txt', 'bad' if n > 20 else 'good')
        files = [part for n in range(30) for part in ('--file', f'{n:02}.txt')]
        self.both([self.root], *files)
        self.assertEqual((len(self.ran()), len(self.pending())), (25, 30))


if __name__ == '__main__':
    unittest.main()
