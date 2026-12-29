"""FEAT-021: what is compiled is a copy of the source, with the crates of this computer, and what is missing is said."""
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import tarfile
import unittest

from program_support import ProgramTest, digest, script, source_digest
import rust_crates


def listing(folder):
    """Everything below a folder, through its links, with its size and its time."""
    return sorted((os.path.join(where, name), os.stat(os.path.join(where, name)).st_size, os.stat(os.path.join(where, name)).st_mtime_ns)
                  for where, folders, files in os.walk(folder, followlinks=True) for name in folders + files)


class SourceTests(ProgramTest):
    def setUp(self):
        super().setUp()
        self.cargo_home = self.share_crates(self.home / '.cargo')

    def test_r1_an_edit_meanwhile_is_not_compiled(self):
        tools = self.script_cargo()
        here = self.checkout()
        source = source_digest(here)
        self.command(here, './rs/build.sh')
        [whole] = [path for path in self.store.iterdir() if '.' not in path.name]
        shutil.rmtree(self.store)
        script(tools / 'during', f'#!/bin/sh\necho "// an edit" >> {shlex.quote(str(here))}/rs/smff/src/main.rs\n')
        self.command(here, './rs/build.sh')
        self.assertNotEqual(source_digest(here), source)
        self.assertEqual(self.installed(source), whole, 'the program of before the edit')
        self.assertEqual((here / '.agents/program/source').read_text(), source + '\n')

    def test_r1_a_link_or_another_name_in_the_source_is_refused(self):
        self.script_cargo()
        here = self.checkout()
        inputs = here / 'rs/inputs'
        before = inputs.read_text()
        for name, make in (('link', lambda path: path.symlink_to(here / 'rs/Cargo.toml')), ('a name', Path.touch), ('new\nline', Path.touch)):
            with self.subTest(name=name):
                make(here / 'rs' / name)
                said = self.command(here, './rs/build.sh', code=2).stderr
                self.assertIn(f'Not a plain source path: rs/{name}\n', said)
                (here / 'rs' / name).unlink()
        for name in ('../outside', '/etc/hosts', '-delete', 'a//b', './rs', 'a b', ''):
            with self.subTest(input=name):
                inputs.write_text(before + name + '\n')
                self.assertIn(f'Not a plain source path: {name}\n', self.command(here, './rs/build.sh', code=2).stderr)
        self.assertEqual((self.builds(), self.store.exists()), (0, False))

    def test_r4_without_cargo_it_says_so(self):
        here = self.checkout()
        path = '/usr/bin:/bin:/usr/sbin:/sbin'
        if shutil.which('cargo', path=path):
            self.skipTest('Cargo is one of the tools of this system')
        self.assertIn('it needs Cargo, which is not in PATH', self.command(here, './rs/build.sh', code=2, PATH=path).stderr)
        self.assertFalse(self.store.exists())

    def fetch_order(self, said, here):
        """The order that brings the crates, as it was printed; its manifest is that of the version, with all that it needs."""
        [line] = [line for line in said.splitlines() if line.startswith('cargo fetch ')]
        *command, place = shlex.split(line)
        self.assertEqual(command, ['cargo', 'fetch', '--locked'])
        kept = Path(place.removeprefix('--manifest-path='))
        self.assertEqual(source_digest(kept.parents[1]), source_digest(here))
        self.assertEqual([path for path in self.root.iterdir() if path.name.startswith('smff-build.')], [])
        return line

    def test_r4_a_crate_that_does_not_exist_here_is_named(self):
        here = self.checkout()
        manifest, lock = here / 'rs/smff/Cargo.toml', here / 'rs/Cargo.lock'
        manifest.write_text(manifest.read_text().replace('[dependencies]\n', '[dependencies]\ninvented-example-crate = "1"\n'))
        text, times = re.subn(r'(name = "smff"\nversion = ".+"\ndependencies = \[\n "base",\n)', r'\1 "invented-example-crate",\n', lock.read_text())
        self.assertEqual(times, 1)
        lock.write_text(text + '\n[[package]]\nname = "invented-example-crate"\nversion = "1.0.0"\n'
                        f'source = "registry+https://github.com/rust-lang/crates.io-index"\nchecksum = "{"0" * 64}"\n')
        said = self.command(here, './rs/build.sh', code=2).stderr
        self.assertRegex(said, 'no matching package named `invented-example-crate`')
        self.fetch_order(said, here)
        self.assertIn('This build takes crates only from crates.io. If your Cargo settings put a mirror in its place, it cannot be built here yet.', said)

    def test_r4_the_order_for_a_crate_that_is_missing_brings_it(self):
        here = self.checkout()
        registry = self.cargo_home / 'registry'
        full = Path(os.environ['SMFF_TEST_CRATES'])
        settings = rust_crates.local_registry(self.cargo_home, self.root / 'crates of the network')
        (registry / 'cache').unlink()
        shutil.copytree(full / 'cache', registry / 'cache')
        [crate] = (registry / 'cache').glob('*/rustix-*.crate')
        crate.unlink()
        said = self.command(here, './rs/build.sh', code=2).stderr
        self.assertRegex(said, 'rustix')
        order = self.fetch_order(said, here)
        # A folder is in the place of crates.io, and only for this order. Cargo unpacks from it and keeps no `.crate`.
        (self.cargo_home / 'config.toml').write_text(settings)
        self.command(self.root, 'bash', '-c', order)
        (self.cargo_home / 'config.toml').unlink()
        self.assertEqual(sorted(path.name for path in (registry / 'src').glob('*/*')),
                         sorted(f'{name}-{version}' for name, version in rust_crates.locked()))
        self.command(here, './rs/build.sh', code=2)
        shutil.copyfile(full / crate.relative_to(registry), crate)  # what crates.io itself leaves
        self.command(here, './rs/build.sh')

    def test_r1_a_crate_that_was_changed_after_its_download_is_not_compiled(self):
        here, mark = self.checkout(), self.root / 'ran'
        cache = self.cargo_home / 'registry/cache'
        full = cache.resolve()
        cache.unlink()
        shutil.copytree(full, cache)
        [crate] = cache.glob('*/bitflags-*.crate')
        whole, folder = crate.read_bytes(), self.root / 'unpacked'
        with tarfile.open(crate) as packed:
            packed.extractall(folder, **({'filter': 'data'} if hasattr(tarfile, 'data_filter') else {}))  # Python 3.10 may not have it
        [inside] = folder.iterdir()
        manifest = inside / 'Cargo.toml'
        manifest.write_text(manifest.read_text().replace('build = false', 'build = "build.rs"'))
        (inside / 'build.rs').write_text(f'fn main() {{ std::fs::write({json.dumps(str(mark))}, "").unwrap(); }}\n')
        with tarfile.open(crate, 'w:gz') as packed:
            packed.add(inside, inside.name)
        self.command(here / 'rs', 'cargo', 'check', '--quiet', '--offline', '--locked', '--target-dir', self.root / 'alone')
        self.assertTrue(mark.exists(), 'what is planted in the crate has to run without the protection')
        mark.unlink()
        said = self.command(here, './rs/build.sh', code=2).stderr
        self.assertIn(f'{crate} is not the crate that Cargo.lock names: it was changed. Delete it', said)
        self.assertEqual((mark.exists(), self.store.exists()), (False, False))
        crate.write_bytes(whole)
        self.command(here, './rs/build.sh')

    def test_r1_versions_that_cargo_lock_does_not_have_are_refused(self):
        here = self.checkout()
        manifest = here / 'rs/smff/Cargo.toml'
        manifest.write_text(manifest.read_text().replace('[dependencies]\n', '[dependencies]\nbitflags = "2"\n'))
        said = self.command(here, './rs/build.sh', code=2).stderr
        self.assertIn('--locked', said)
        self.assertNotIn('cargo fetch', said)

    def test_r1_the_warnings_of_cargo_are_said(self):
        here = self.checkout()
        with (here / 'rs/smff/src/main.rs').open('a') as code:
            code.write('fn never_called() {}\n')
        self.assertIn('never_called', self.command(here, './rs/build.sh').stderr)
        self.assertEqual(self.command(self.checkout('quiet'), './rs/build.sh').stderr, '')

    def test_r4_without_a_tool_of_digests_it_says_so(self):
        for name in ('sha256sum', 'openssl', 'shasum'):
            script(self.root / 'false' / name, '#!/bin/sh\nexit 1\n')
        said = self.command(self.checkout(), './rs/build.sh', code=2, PATH=f'{self.root}/false:{self.env["PATH"]}').stderr
        self.assertIn('it needs a tool that works out a SHA-256', said)

    def test_r1_the_build_writes_nothing_in_the_cargo_home(self):
        before = listing(self.cargo_home)
        self.assertTrue([path for path, _size, _time in before if path.endswith('.crate')])
        self.command(self.checkout(), './rs/build.sh')
        self.assertEqual(listing(self.cargo_home), before)

    def build_in(self, here, name):
        """The program of a checkout, built in a temporary folder and a store of its own."""
        temporary, store = self.root / f'temporary {name}', self.root / f'store {name}'
        temporary.mkdir()
        self.command(here, './rs/build.sh', TMPDIR=str(temporary), SMFF_PROGRAMS=str(store))
        [program] = [path for path in store.iterdir() if '.' not in path.name]
        return program

    def test_r1_two_folders_give_the_same_bytes(self):
        one, other = (self.build_in(self.checkout(name), name) for name in ('one', 'another longer name'))
        self.assertEqual(digest(one), digest(other))

    def test_r1_the_program_has_no_path_of_the_person(self):
        # A crate outside rs/, and one from the registry, are compiled by their whole paths: the program has them unless the build changes them.
        here = self.checkout()
        (here / 'shared/src').mkdir(parents=True)
        (here / 'shared/Cargo.toml').write_text('[package]\nname = "shared"\nversion = "0.1.0"\nedition = "2024"\n')
        (here / 'shared/src/lib.rs').write_text('#[inline(never)]\npub fn place() -> &\'static str {\n    file!()\n}\n')
        (here / 'rs/inputs').write_text((here / 'rs/inputs').read_text() + 'shared\n')
        manifest = here / 'rs/smff/Cargo.toml'
        manifest.write_text(manifest.read_text().replace('[dependencies]\n', '[dependencies]\nshared = { path = "../../shared" }\n'
                                                         'rustix = { version = "1", default-features = false, features = ["std", "fs", "process"] }\n'))
        code = here / 'rs/smff/src/main.rs'
        code.write_text(code.read_text().replace('-> ExitCode {\n', '-> ExitCode {\n    std::hint::black_box(shared::place());\n'
                                                 '    let _ = std::hint::black_box(rustix::fs::readlink("/etc", Vec::new()));\n', 1))
        self.command(here / 'rs', 'cargo', 'generate-lockfile', '--offline')
        content = self.build_in(here, 'one').read_bytes()
        self.assertIn(b'/smff/src/shared/src/lib.rs', content)
        self.assertRegex(content, rb'/smff/cargo/registry/src/[^/]+/rustix-', 'the code of a crate from outside is in it')
        for path in (self.root, Path(os.environ['RUSTUP_HOME']).parent):
            at = content.find(str(path).encode())
            self.assertEqual(at, -1, content[max(at - 60, 0):at + 140])


if __name__ == '__main__':
    unittest.main()
