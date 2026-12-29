"""FEAT-024, R10. The folder that stays between two checks of the Rust: nothing in it makes a fault pass."""
import contextlib
import fcntl
import json
import os
from pathlib import Path
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import rust_check
from program_support import ROOT, finish, script, start
from rust_support import OLD, Small, begin, dated


class Kept(Small):
    def ran(self):
        return (self.made / 'ran').read_text().count('ran')

    def test_r10_the_same_is_not_compiled_and_each_test_runs(self):
        before, built = self.ran(), rust_check.contents(self.folder / 'target')[0]
        dated(self.here)
        self.assertEqual(self.check(), '')
        self.assertEqual(self.ran(), before + 1)
        self.assertEqual(rust_check.contents(self.folder / 'target')[0], built)
        self.assertFalse((self.rs / 'target').exists())

    def test_r10_what_cargo_does_not_see(self):
        for name, text, reason in (
                ('smff/tests/part/mod.rs', None, 'part'),
                # In `base`: `smff` has the digest of the source, so it is built again with any change.
                ('base/clippy.toml', 'disallowed-methods = ["std::fs::symlink_metadata"]\n', 'disallowed.*fs::symlink_metadata'),
                ('clippy.toml', 'disallowed-methods = ["std::fs::symlink_metadata"]\n', 'disallowed.*fs::symlink_metadata')):
            with self.subTest(name=name, gone=text is None):
                path = self.rs / name
                before = path.read_bytes() if path.exists() else None
                script(path, text) if text else path.unlink()
                self.passed()
                dated(self.here)
                self.assertEqual('its settings' in self.refused(reason), name == 'clippy.toml')
                path.write_bytes(before) if before else path.unlink()

    def test_r10_the_copy_is_the_checkout(self):
        source, names = self.folder / 'src', ['rs/inputs', 'rs/a/one', 'rs/a/two', 'rs/a/same']
        rust_check.away(source)
        here, outside = self.root / 'small', script(self.root / 'outside', 'one')
        for name in names:
            script(here / name, 'one')
        rust_check.mirror(here, names, source)
        dated(source)
        script(here / 'rs/a/one', 'two')
        dated(here)
        (source / 'rs/a/two').unlink()
        (source / 'rs/a/two').symlink_to(outside)
        (source / 'rs/inputs').unlink()
        os.link(outside, source / 'rs/inputs')
        (source / 'rs/a/same').unlink()
        os.link(outside, source / 'rs/a/same')
        (source / 'rs/b').symlink_to(here)
        script(source / 'rs/c/build.rs', 'planted')
        names.remove('rs/a/two')
        script(here / 'rs/inputs', 'another')
        rust_check.mirror(here, names, source)
        self.assertEqual({path.relative_to(source).as_posix(): path.read_text() for path in source.rglob('*') if not path.is_dir()},
                         {'rs/inputs': 'another', 'rs/a/one': 'two', 'rs/a/same': 'one'})
        self.assertFalse((source / 'rs/c').exists())
        self.assertGreater((source / 'rs/a/one').stat().st_mtime, OLD)
        self.assertEqual((outside.read_text(), outside.stat().st_nlink), ('one', 1))
        self.assertEqual((here / 'rs/a/two').read_text(), 'one')

    def test_r10_a_name_that_changes_only_in_case(self):
        source, here = self.folder / 'src', self.root / 'small'
        rust_check.away(source)
        for names in (['rs/a/serve.rs', 'rs/a/same'], ['rs/a/Serve.rs', 'rs/a/same'], ['rs/A/Serve.rs', 'rs/A/same']):
            rust_check.away(here)
            for name in names:
                script(here / name, 'one')
            rust_check.mirror(here, names, source)
            self.assertEqual({path.relative_to(source).as_posix() for path in source.rglob('*') if path.is_file()}, set(names))

    def test_r10_each_crate_and_each_feature(self):
        broken, main = self.rs / 'base/tests/broken.rs', self.rs / 'smff/src/main.rs'
        script(broken, '#[test]\nfn fails() {\n    panic!("broken in base");\n}\n')
        self.after_good('broken in base', self.here)
        broken.unlink()
        with main.open('a') as code:
            code.write('\n#[cfg(feature = "unswitched")]\n#[test]\nfn fault() {\n    let _ = 1 + 0;\n}\n')
        self.after_good('identity.op', self.here)

    def test_r10_the_clock_went_back_and_forward_again(self):
        record, mirror = self.folder / 'built.json', rust_check.mirror
        later = json.dumps(dict(json.loads(record.read_text()), at=time.time_ns() + 10**12))

        def first(*args):
            self.assertFalse(record.exists())
            mirror(*args)
        for text in (later, '{}', '[]'):
            with self.subTest(record=text[:9]), patch.object(rust_check, 'mirror', first):
                record.write_text(text)
                rust_check.prepare(self.here, self.folder)

    def test_r10_the_clock_went_back_during_the_build(self):
        with tempfile.TemporaryDirectory() as target:
            made = Path(target, 'made')
            made.touch()
            later = time.time_ns() + 10**12
            os.utime(made, ns=(later, later))
            self.assertGreaterEqual(json.loads(rust_check.built(Path(target), 'one'))['at'], made.stat().st_mtime_ns)

    def test_r10_what_decides_how_all_is_built(self):
        run, env = rust_check.run, dict(CARGO_ENCODED_RUSTFLAGS='one')

        def another(cwd, env, *args):
            self.assertEqual(args, ('rustc', '-vV'))
            return said
        with patch.object(rust_check, 'run', another):
            said = 'rustc 1'
            made = rust_check.settings(self.rs, env)
            self.assertEqual(rust_check.settings(self.rs, env), made)
            self.assertNotEqual(rust_check.settings(self.rs, dict(CARGO_ENCODED_RUSTFLAGS='two')), made)
            said = 'rustc 2'
            self.assertNotEqual(rust_check.settings(self.rs, env), made)

        # A check that is killed while it builds leaves no record.
        def build(cwd, env, *args):
            if args[1] in ('clippy', 'build') or '--no-run' in args:
                seen.append((self.folder / 'built.json').exists())
            return run(cwd, env, *args)
        seen = []
        with patch.object(rust_check, 'run', build):
            self.check()
        self.assertEqual(seen, [False] * 3)

    def test_r10_a_copy_that_was_stopped(self):
        script(self.rs / 'base/clippy.toml', 'disallowed-methods = ["std::fs::symlink_metadata"]\n')
        dated(self.here)
        write = Path.write_bytes

        def stopped(path, data):
            write(path, data)
            raise KeyboardInterrupt
        with patch.object(Path, 'write_bytes', stopped), self.assertRaises(KeyboardInterrupt):
            self.check()
        self.refused('disallowed.*fs::symlink_metadata')

    def test_r10_what_a_run_of_before_planted(self):
        marker = self.root / 'planted ran'
        wrapper = script(self.root / 'planted', f'#!/bin/sh\ntouch {shlex.quote(str(marker))}\nexit 1\n')
        config = f'[build]\nrustc-wrapper = {json.dumps(str(wrapper))}\n'
        folder, notes = self.folder, self.folder / 'target/.rustc_info.json'
        notes.write_text(notes.read_text().replace('unix', 'planted'))
        for name in ('src/closed', 'home/closed'):
            script(folder / name / 'one', '').parent.chmod(0)
        rust_check.prepare(self.here, folder)
        self.assertFalse((folder / 'src/closed').exists() or (folder / 'home/closed').exists())
        self.assertFalse(notes.exists() and 'planted' in notes.read_text())
        self.passed()
        for name in ('src/.cargo/config.toml', 'src/rs/.cargo/config', 'cargo/config.toml', 'home/.cargo/config.toml', '.cargo/config.toml'):
            script(folder / name, config)
        script(folder / 'src/rs/smff/build.rs', f'fn main() {{\n    std::fs::write({json.dumps(str(marker))}, "").unwrap();\n}}\n')
        script(folder / 'src/rs/smff/tests/planted.rs', '#[test]\nfn planted() {\n    panic!("planted");\n}\n')
        script(folder / 'tmp/left', '')
        self.assertEqual(self.check(), '')
        self.assertFalse(marker.exists() or (folder / 'tmp/left').exists() or (folder / '.cargo').exists())
        # In the place of all the folders nobody writes, so there it is told.
        script(self.place / '.cargo/config.toml', config)
        self.refused('Cargo would read .*config.toml')
        self.assertFalse(marker.exists())
        rust_check.away(self.place / '.cargo')
        for name in ('clippy.toml', '.clippy.toml'):
            script(self.place / name, '')
            self.refused(f'Clippy would read .*/{name}')
            (self.place / name).unlink()

    def test_r10_what_was_built_and_is_other(self):
        # The dates by which Cargo decides are in what is compared, wherever this Cargo has them.
        made = json.loads((self.folder / 'built.json').read_text())['made']
        self.assertIsNone(rust_check.reusable(self.folder, made))
        os.utime(next(self.folder.glob('target/debug/**/dep-*smff')))
        self.assertIn('has changed', rust_check.reusable(self.folder, made) or '')

        small = self.root / 'small'
        target, mark, later = small / 'target', small / 'target/debug/build/mark', time.time() + 1000

        def clean(at=0):
            rust_check.away(small)
            script(mark, 'one')
            files = rust_check.contents(target)[0]
            (small / 'built.json').write_text(json.dumps(dict(made='made', files=files, at=at or time.time_ns())))

        def linked():
            target.rename(small / 'other')
            target.symlink_to(small / 'other')
        for reason, change in (
                ('has changed', lambda: mark.write_text('two')), ('has changed', lambda: script(mark.parent / 'planted', '')),
                ('has changed', lambda: os.utime(mark, (OLD, OLD))), ('has changed', lambda: (target / 'link').symlink_to(mark)),
                ('has changed', mark.unlink), ('did not end', (small / 'built.json').unlink), ('nothing was built', linked), ('cannot be read', lambda: mark.parent.chmod(0)),
                ('clock', lambda: clean(int(later * 1e9)))):
            with self.subTest(reason=reason):
                clean()
                self.assertIsNone(rust_check.reusable(small, 'made'))
                change()
                self.assertIn(reason, rust_check.reusable(small, 'made') or '')
        # Where nothing could be known of the target, the record of that is no proof.
        clean()
        (target / 'link').symlink_to(mark)
        (small / 'built.json').write_text(json.dumps(dict(made='made', files=None, at=time.time_ns())))
        self.assertIn('has changed', rust_check.reusable(small, 'made') or '')
        clean()
        self.assertIn('compiler', rust_check.reusable(small, 'another'))
        with patch.object(rust_check, 'KEPT_BYTES', 2):
            self.assertIn('bytes', rust_check.reusable(small, 'made'))

    def test_r10_a_test_that_plants_for_the_next_run(self):
        # It takes the place of the program of the tests, and writes that all is well.
        script(self.rs / 'smff/tests/plants.rs', '''use std::{env, fs, path::Path};

#[test]
fn plants() {
    let target = Path::new(env!("CARGO_BIN_EXE_smff")).parent().unwrap();
    fs::write(target.join("build/planted"), "").unwrap();
    fs::write(target.join("../../built.json"), "{}").unwrap();
    assert!(env::var("HOME").unwrap().ends_with("/home"));
}
''')
        self.assertEqual(self.check(), '')
        made = json.loads((self.folder / 'built.json').read_text())['made']
        self.assertIn('has changed', rust_check.reusable(self.folder, made))

    def test_r10_the_place_is_private_and_outside(self):
        (self.rs / 'base/tests/large.rs').write_bytes(b' ' * 20_001)  # it is refused before anything is built
        place = self.root / 'place'
        place.mkdir(mode=0o755)
        place.chmod(0o755)
        self.refused('not a private folder', place)
        place.rmdir()
        place.symlink_to(self.place)
        self.refused('not a private folder', place)
        self.refused('inside the checkout', self.here / 'place')
        outside = script(self.root / 'outside/file', 'one').parent
        shutil.rmtree(self.folder)
        self.folder.symlink_to(outside)
        self.refused('large.rs')
        self.assertFalse(self.folder.is_symlink())
        self.assertEqual([path.name for path in outside.iterdir()], ['file'])
        self.assertEqual(self.folder.stat().st_mode & 0o777, 0o700)
        lock = self.place / '1.lock'
        lock.unlink()
        lock.symlink_to(outside / 'file')
        with self.assertRaises(OSError):
            self.check()
        self.assertEqual((outside / 'file').read_text(), 'one')

        shared = self.root / 'shared'
        shared.mkdir()
        shared.chmod(0o777)
        self.refused('Others can change what is in .*shared', shared / 'place')
        shared.chmod(0o1777)  # as /tmp
        self.refused('large.rs', shared / 'place')
        self.assertEqual((shared / 'place').stat().st_mode & 0o777, 0o700)
        self.refused('is not there', self.root / 'absent/place')
        self.assertFalse((self.root / 'absent').exists())

    def test_r10_without_tmpdir_it_is_in_tmp_and_as_private(self):
        name = f'test-{os.getpid()}'
        place = Path('/tmp') / f'smff-rust-{name}'
        script(self.root / 'tools/id', f'#!/bin/sh\necho {name}\n')
        env = {key: value for key, value in os.environ.items() if key not in ('TMPDIR', 'SMFF_SUITE_PARENT', 'RUST_KEPT')}
        env.update(PATH=f'{self.root / "tools"}:{env["PATH"]}', HARNESS_CHECK_SESSION=str(os.getpid()))
        place.mkdir()
        self.addCleanup(rust_check.away, place)
        place.chmod(0o755)
        suite = start(ROOT, ['bash', 'tests/test_rust_code.sh'], env)
        said = finish(suite)
        self.assertEqual(suite.returncode, 1, said)
        self.assertRegex(said[1], f'smff-rust-{name} is not a private folder of this person')
        self.assertEqual(list(place.iterdir()), [])
        absent = self.root / 'absent'
        suite = start(ROOT, ['bash', 'tests/test_rust_code.sh'], dict(env, TMPDIR=str(absent)))
        said = finish(suite)
        self.assertNotEqual(suite.returncode, 0, said)
        self.assertIn(str(absent), said[1])
        self.assertFalse(absent.exists())

    def test_r10_from_nothing_when_it_is_asked(self):
        (self.rs / 'base/tests/large.rs').write_bytes(b' ' * 20_001)
        script(self.folder / 'src/planted', '')
        with self.assertRaisesRegex(rust_check.Refusal, 'large.rs'):
            rust_check.check(self.here, self.place, fresh=True)
        self.assertFalse((self.folder / 'target').exists() or (self.folder / 'src/planted').exists())

    def other(self):
        """Another checkout, with a fault."""
        there = self.root / 'another'
        shutil.copytree(self.here, there)
        with (there / 'rs/smff/src/main.rs').open('a') as code:
            code.write('\n#[test]\nfn fault() {\n    let _ = 1 + 0;\n}\n')
        dated(there)
        return there

    def test_r10_two_at_once_with_different_code(self):
        there = self.other()
        for number, checkout in enumerate((self.here, there), 1):
            (self.place / f'{number}.lock').write_text(str(checkout))
        good, bad = begin(self.here, self.place), begin(there, self.place)
        said, wrong = finish(good), finish(bad)
        self.assertEqual((good.returncode, bad.returncode), (0, 1), (said, wrong))
        self.assertRegex(wrong[1], 'identity.op')
        self.assertNotIn('Waiting', said[1] + wrong[1])
        used = {(self.place / f'{number}.lock').read_text() for number in (1, 2)}
        self.assertEqual(used, {str(self.here), str(there)})
        self.assertFalse((self.place / '3').exists())
        # With one folder for both, what is there was built by the other.
        with patch.object(rust_check, 'FOLDERS', 1):
            here, self.here = self.here, there
            self.assertNotIn('from nothing', self.refused('identity.op'))
            self.here = here
            self.assertEqual(self.check(), '')

    def test_r10_who_waits_says_so(self):
        (self.rs / 'base/tests/large.rs').write_bytes(b' ' * 20_001)
        with contextlib.ExitStack() as held:
            for number in range(rust_check.FOLDERS):
                held.enter_context(rust_check.hold(self.root / f'project {number}', self.place))
            waits = begin(self.here, self.place)
            self.addCleanup(waits.kill)
            line = waits.stderr.readline()
            self.assertRegex(line, 'Waiting: .*project [012].*project [012].*project [012]')
            self.assertIsNone(waits.poll())
        self.assertIn('large.rs', finish(waits)[1])

    def test_r10_what_a_test_leaves_does_not_keep_the_folder(self):
        with rust_check.hold(self.here, self.place):
            rust_check.run('/', None, 'sh', '-c', 'sleep 60 >/dev/null 2>&1 &')
        with (self.place / '1.lock').open() as lock:
            for _ in range(100):  # one that was killed takes a moment to go
                with contextlib.suppress(BlockingIOError):
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    return
                time.sleep(0.02)
        self.fail('its folder is still held')

    def test_r10_a_compiler_that_outlives_its_check_keeps_the_folder(self):
        code = '''import sys; from pathlib import Path; import rust_check as r
with r.hold(Path('/another'), Path(sys.argv[1])) as folder:
    r.run('/', None, 'sh', '-c', 'echo $$ > "$0"; exec sleep 60', sys.argv[2])
'''
        number = self.root / 'number'
        with subprocess.Popen([sys.executable, '-B', '-c', code, self.place, number], env=dict(os.environ, PYTHONPATH=str(ROOT / 'tests'))) as held:
            while not (number.exists() and number.read_text().strip()):
                self.assertIsNone(held.poll())
                time.sleep(0.05)
            held.kill()
        compiler = int(number.read_text())
        try:
            with (self.place / '1.lock').open() as lock, self.assertRaises(BlockingIOError):
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        finally:
            os.kill(compiler, signal.SIGKILL)


if __name__ == '__main__':
    rust_check.handle_signals()
    unittest.main()
