"""FEAT-021: the build uses the source, the crates and the Rust of this computer, and no setting nor variable of the person."""
from pathlib import Path
import shlex
import shutil
import unittest

from program_support import ProgramTest, script


class PlantedTests(ProgramTest):
    """What is planted leaves a mark. Each one is seen to leave it with Cargo alone, in the same place."""

    def setUp(self):
        super().setUp()
        self.share_crates(self.home / '.cargo')
        self.mark = self.root / 'ran'
        self.here = self.checkout()
        self.planted = script(self.root.parent / 'planted', f'#!/bin/sh\ntouch {shlex.quote(str(self.mark))}\nexec "$@"\n')
        self.settings = f'[build]\nrustc-wrapper = "{self.planted}"\n'

    def cargo_alone(self, where, *args, **more):
        """Cargo by itself. It reads the settings of `where`, not those of the small crate that it builds."""
        small = self.root / 'small'
        (small / 'src').mkdir(parents=True, exist_ok=True)
        (small / 'Cargo.toml').write_text('[package]\nname = "small"\nversion = "0.1.0"\nedition = "2024"\n[workspace]\n')
        (small / 'src/main.rs').write_text('fn main() {}\n')
        self.command(where, 'cargo', *args, '--quiet', '--offline', '--manifest-path', small / 'Cargo.toml', '--target-dir', self.root / 'alone', **more)

    def seen_alone(self, where, **more):
        self.cargo_alone(where, 'check', **more)
        self.assertTrue(self.mark.exists(), 'what was planted has to run without the protection')
        self.mark.unlink()
        shutil.rmtree(self.root / 'alone')

    def built_clean(self, **more):
        said = self.command(self.here, './rs/build.sh', **more)
        self.assertFalse(self.mark.exists(), 'what was planted ran')
        return said

    def test_r1_a_wrapper_in_the_variables_does_not_run(self):
        flags = f'-Clinker={self.planted}'
        for name in ('RUSTC_WRAPPER', 'RUSTC_WORKSPACE_WRAPPER', 'CARGO_BUILD_RUSTC_WRAPPER'):
            self.seen_alone(self.here / 'rs', **{name: str(self.planted)})
        self.cargo_alone(self.here / 'rs', 'build', code=101, RUSTFLAGS=flags)
        self.assertTrue(self.mark.exists(), 'the planted linker has to run without the protection')
        self.mark.unlink()
        self.built_clean()
        [clean] = [path for path in self.store.iterdir() if '.' not in path.name]
        self.built_clean(RUSTC_WRAPPER=str(self.planted), RUSTC_WORKSPACE_WRAPPER=str(self.planted), RUSTFLAGS=flags,
                         CARGO_ENCODED_RUSTFLAGS=flags, CARGO_BUILD_RUSTC_WRAPPER=str(self.planted), RUSTC=str(self.planted),
                         CARGO_PROFILE_RELEASE_OPT_LEVEL='0', CARGO_TARGET_DIR=str(self.root / 'elsewhere'), CDPATH=str(self.root))
        self.assertEqual([path for path in self.store.iterdir() if '.' not in path.name], [clean], 'the same bytes')
        self.assertFalse((self.root / 'elsewhere').exists())

    def test_r1_settings_in_the_home_and_in_the_checkout_are_not_read(self):
        self.share_crates(self.root / 'cargo home')
        (self.here / '.cargo').mkdir()
        for folder in (self.home / '.cargo', self.here / '.cargo', self.root / 'cargo home'):
            (folder / 'config.toml').write_text(self.settings)
            more = {'CARGO_HOME': str(folder)} if folder.name == 'cargo home' else {}
            with self.subTest(folder=folder.name):
                self.seen_alone(self.here / 'rs', **more)
                self.built_clean(**more)
            (folder / 'config.toml').unlink()

    def test_r1_settings_in_a_folder_above_or_in_the_source_are_refused(self):
        above = self.root / 'above'
        (above / 'temporary').mkdir(parents=True)
        shutil.copytree(self.here / 'rs', above / 'temporary/rs')
        (above / '.cargo').mkdir()
        for name in ('config', 'config.toml'):
            file = above / '.cargo' / name
            file.write_text(self.settings)
            with self.subTest(name=name):
                self.seen_alone(above / 'temporary/rs')
                said = self.command(self.here, './rs/build.sh', code=2, TMPDIR=str(above / 'temporary'))
                self.assertIn(f'Cargo would read {file}. Set TMPDIR to a folder that is not below {above}', said.stderr)
                self.assertFalse(self.mark.exists())
            file.unlink()
        (self.here / 'rs/.cargo').mkdir()
        (self.here / 'rs/.cargo/config.toml').write_text(self.settings)
        self.seen_alone(self.here / 'rs')
        said = self.command(self.here, './rs/build.sh', code=2)
        self.assertIn('the source has settings of Cargo: rs/.cargo/config.toml', said.stderr)
        self.assertEqual((self.mark.exists(), self.store.exists()), (False, False))

    def test_r1_a_toolchain_of_a_folder_above_does_not_run(self):
        if not (Path(self.env['RUSTUP_HOME']) / 'toolchains').is_dir():
            self.skipTest('this Rust is not of rustup')
        above = self.root / 'above'
        for tool in ('cargo', 'rustc'):
            script(self.root / 'toolchain/bin' / tool, f'#!/bin/sh\ntouch {shlex.quote(str(self.mark))}\n')
        (above / 'temporary').mkdir(parents=True)
        for folder in (above, self.here):
            (folder / 'rust-toolchain.toml').write_text(f'[toolchain]\npath = "{self.root}/toolchain"\n')
        for folder in (above / 'temporary', self.here / 'rs'):
            self.command(folder, 'cargo', '--version')
            self.assertTrue(self.mark.exists(), 'the planted toolchain has to run without the protection')
            self.mark.unlink()
        self.built_clean(TMPDIR=str(above / 'temporary'))

    def test_r1_without_a_rust_by_default_the_one_of_a_folder_above_does_not_run(self):
        if not (Path(self.env['RUSTUP_HOME']) / 'toolchains').is_dir():
            self.skipTest('this Rust is not of rustup')
        above = self.root / 'above'
        for tool in ('cargo', 'rustc'):
            script(self.root / 'toolchain/bin' / tool, f'#!/bin/sh\ntouch {shlex.quote(str(self.mark))}\n')
        (above / 'temporary').mkdir(parents=True)
        (above / 'rust-toolchain.toml').write_text(f'[toolchain]\npath = "{self.root}/toolchain"\n')
        more = dict(TMPDIR=str(above / 'temporary'), RUSTUP_HOME=str(self.root / 'no rust'))
        self.command(above / 'temporary', 'cargo', '--version', **more)
        self.assertTrue(self.mark.exists(), 'the planted toolchain has to run without the protection')
        self.mark.unlink()
        said = self.command(self.here, './rs/build.sh', code=2, **more).stderr
        self.assertIn('rustup default stable', said)
        self.assertEqual((self.mark.exists(), self.store.exists()), (False, False))


if __name__ == '__main__':
    unittest.main()
