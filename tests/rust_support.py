"""What the suites that break the Rust share: a small checkout that passed its check, to put one fault in it."""
import atexit
from concurrent.futures import ThreadPoolExecutor
import contextlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile

import rust_check
from program_support import ROOT, ProgramTest, script, start, finish

CATALOGUE = Path('.agents/schemas/modules.json')
CHECK = 'import sys; from pathlib import Path; import rust_check as r\ntry: r.check(Path(sys.argv[1]), Path(sys.argv[2]))\nexcept r.Refusal as e: sys.exit(str(e))'
OLD = 1_000_000_000


def dated(folder, when=OLD):
    for path in folder.rglob('*'):
        os.utime(path, (when, when))


def begin(checkout, place, **more):
    return start('/', [sys.executable, '-B', '-c', CHECK, checkout, place], dict(os.environ, PYTHONPATH=str(ROOT / 'tests'), **more))


class Small(ProgramTest):
    """A checkout with `smff` and `base` alone, and a place where it passed the check. Both are made once, and copied to each test."""
    making = None

    @staticmethod
    def make():
        """It is long, so it begins while other tests run."""
        if not Small.making:
            Small.making = ThreadPoolExecutor(1).submit(Small('make').make_once)
        return Small.making

    def make_once(self):
        made = Path(tempfile.mkdtemp()).resolve()
        atexit.register(shutil.rmtree, made, ignore_errors=True)
        ProgramTest.setUp(self)
        self.only_base(self.checkout()).rename(made / 'checkout')
        self.doCleanups()
        tests = made / 'checkout/rs/smff/tests'
        (made / 'checkout/rs/base/tests/unit/process.rs').write_text('// They wait for a second: only test_rust_code runs them.\n')
        script(tests / 'ran.rs', 'mod part;\n\n#[test]\nfn ran() {\n    part::ran();\n}\n')
        script(tests / 'part/mod.rs', '''use std::{fs::OpenOptions, io::Write};

pub fn ran() {
    let mut file = OpenOptions::new().create(true).append(true).open(include_str!("where")).unwrap();
    file.write_all(b"ran\\n").unwrap();
}
''')
        script(tests / 'part/where', str(made / 'ran'))
        script(tests / '../examples/one.rs', 'fn main() {}\n')
        first = begin(made / 'checkout', made / 'place')
        said = finish(first)
        self.assertEqual(first.returncode, 0, said)
        shutil.copytree(made / 'place', made / 'passed')
        return made, rust_check.contents(made / 'passed/1/target')[0]

    def setUp(self):
        super().setUp()
        self.made, self.kept = self.make().result()
        self.place = self.made / 'place'
        self.here = self.root / 'checkout'
        shutil.copytree(self.made / 'checkout', self.here)
        self.rs, self.folder = self.here / 'rs', self.place / '1'
        self.passed()

    def only_base(self, here):
        """The faults are found the same, and the time does not grow with each unit."""
        (here / CATALOGUE).parent.mkdir()
        shutil.copyfile(ROOT / CATALOGUE, here / CATALOGUE)
        kept = ('smff', 'base')
        for path in (here / 'rs').glob('*/Cargo.toml'):
            if path.parent.name not in kept:
                shutil.rmtree(path.parent)
        for name, pattern, new in (
                ('Cargo.toml', r'(?s)members = \[.*?\]', f'members = {json.dumps(kept)}'),
                ('smff/Cargo.toml', r'(?m)^(?!base )\w+ = \{ path = .*\n', ''),
                ('smff/src/main.rs', r'(?s)const UNITS: .*?\];', 'const UNITS: [Serve; 0] = [];'),
                ('Cargo.lock', r'(?ms)^\[\[package\]\]\nname = "(?!smff"|base")[^"]+"\nversion = "[^"]+"\n(?!source).*?(?=^\[\[|\Z)', ''),
                ('Cargo.lock', r'(?ms)^\[\[package\]\]\nname = "signal-hook.*?(?=^\[\[|\Z)', ''),
                ('crates.txt', r'(?m)^signal-hook.*\n', ''),
                ('Cargo.lock', r'(?s)(name = "smff".*?dependencies = \[).*?\]', r'\1\n "base",\n]')):
            path = here / 'rs' / name
            text, count = re.subn(pattern, new, path.read_text())
            self.assertTrue(count, name)
            path.write_text(text)
        return here

    def passed(self):
        """The place as the good run left it, dates too: the build is of that path and no other. Only what is other is copied."""
        target, good = self.folder / 'target', self.made / 'passed/1/target'
        if sorted(os.listdir(self.place)) == ['1', '1.lock'] and not self.folder.is_symlink() and target.is_dir() and not target.is_symlink():
            kept, found = self.kept, rust_check.contents(target)[0]
            if found is not None:
                for name in kept.keys() | found.keys():
                    if name not in kept:
                        (target / name).unlink()
                    elif kept[name] != found.get(name):
                        (target / name).parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(good / name, target / name)
                rust_check.away(self.folder / 'src')  # its dates too: one of now would be built again
                shutil.copytree(self.made / 'passed/1/src', self.folder / 'src')
                rust_check.away(self.folder / 'built.json')
                shutil.copy2(self.made / 'passed/1/built.json', self.folder)
                self.assertEqual(rust_check.contents(target)[0], kept)
                return
        rust_check.away(self.place)
        shutil.copytree(self.made / 'passed', self.place)

    def check(self, place=None, **more):
        """What it says when it passes."""
        said = io.StringIO()
        with contextlib.redirect_stderr(said):
            rust_check.check(self.here, place or self.place, **more)
        return said.getvalue()

    def refused(self, reason, place=None):
        said = io.StringIO()
        with contextlib.redirect_stderr(said), self.assertRaisesRegex((rust_check.Refusal, SystemExit), reason):
            rust_check.check(self.here, place or self.place)
        return said.getvalue()

    def after_good(self, reason, checkout):
        """With an old date in every file: that is harder than the date of now."""
        self.passed()
        dated(checkout)
        said = io.StringIO()
        with contextlib.redirect_stderr(said), self.assertRaisesRegex((rust_check.Refusal, SystemExit), reason):
            rust_check.check(checkout, self.place)
        self.assertEqual(said.getvalue(), '')

    def from_nothing(self, checkout, **more):
        with tempfile.TemporaryDirectory() as folder:
            first = begin(checkout, Path(folder) / 'place', **more)
            said = finish(first)
            return first.returncode, said[1]

    def rejected(self, reason):
        with self.subTest(after='a good run'):
            self.after_good(reason, self.here)
        with self.subTest(after='nothing'):
            self.told(reason, *self.from_nothing(self.here))

    def told(self, reason, code, said):
        self.assertEqual(code, 1, said)
        self.assertRegex(said, reason)
