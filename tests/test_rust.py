"""FEAT-021. Break one rule at a time in throwaway checkouts, using the same check as the suite."""
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import unittest
from unittest.mock import patch

import rust_check
import rust_crates
from program_support import BOOT, PROGRAM, ROOT, ProgramTest, script, source_digest

CATALOGUE = Path('.agents/schemas/modules.json')
FETCH = 'cargo fetch --locked --manifest-path=rs/Cargo.toml'


class Rules(ProgramTest):
    def setUp(self):
        super().setUp()
        self.here = self.checkout()
        self.rs = self.here / 'rs'
        (self.here / CATALOGUE).parent.mkdir()
        shutil.copyfile(ROOT / CATALOGUE, self.here / CATALOGUE)

    def rejected(self, reason):
        with self.assertRaisesRegex(rust_check.Refusal, reason):
            rust_check.check(self.here)

    def test_r8_crate_outside_the_list(self):
        path = self.rs / 'crates.txt'
        lines = path.read_text().splitlines(keepends=True)
        path.write_text(''.join(line for line in lines if not line.startswith('bitflags ')))
        self.rejected('crates.txt.*bitflags')

    def test_r8_unused_crate_or_no_reason(self):
        path = self.rs / 'crates.txt'
        original = path.read_text()
        path.write_text(original + 'unused  Just for the test.\n')
        self.rejected('crates.txt.*unused')
        path.write_text(original + 'unexplained\n')
        self.rejected('reason')

    def test_r8_license_and_registry(self):
        crate = dict(id='third-party', name='third-party', source='registry', license='GPL-3.0-only')
        with self.assertRaisesRegex(rust_check.Refusal, 'third-party.*MIT or Apache-2.0'):
            rust_check.licenses(dict(workspace_members=[], packages=[crate]))
        lock = self.rs / 'Cargo.lock'
        lock.write_text(lock.read_text().replace('registry+', 'git+', 1))
        self.rejected('Cargo.lock.*crates.io')

    def test_r8_each_archive_must_match_its_own_checksum(self):
        registry = self.root / 'downloads'
        rust_crates.require(Path(os.environ['BASE_REGISTRY']), registry)
        archive = next(registry.glob('cache/*/bitflags-*.crate'))
        shutil.copyfile(next(archive.parent.glob('errno-*.crate')), archive)
        with self.assertRaisesRegex(SystemExit, 'bitflags.*does not match Cargo.lock'):
            rust_crates.require(registry, self.root / 'copy')

    def test_r8_cargo_settings_above_the_copy(self):
        config = self.root / '.cargo/config'
        config.parent.mkdir()
        config.touch()
        work = self.root / 'copy'
        work.mkdir()
        with self.assertRaisesRegex(rust_check.Refusal, 'Cargo would read .*config'):
            rust_check.prepare(self.here, work)

    def test_r8_file_limit_includes_tests(self):
        (self.rs / 'base/tests/large.rs').write_bytes(b' ' * 20_001)
        self.rejected('large.rs.*20001.*20000')

    def test_r8_base_limit_excludes_tests(self):
        src = self.rs / 'base/src'
        extra = 80_001 - sum(path.stat().st_size for path in src.rglob('*.rs'))
        for i in range(0, extra, 10_000):
            (src / f'part{i}.rs').write_bytes(b' ' * min(10_000, extra - i))
        self.rejected('base.*80001.*80000')

    def test_r8_code_outside_rs(self):
        (self.here / 'outside.rs').touch()
        with (self.rs / 'inputs').open('a') as file:
            file.write('outside.rs\n')
        self.rejected('outside.rs.*no limit')

    def test_r8_a_crate_without_the_lints_of_the_workspace(self):
        path = self.rs / 'base/Cargo.toml'
        path.write_text(path.read_text().replace('[lints]\nworkspace = true\n', ''))
        self.rejected('base/Cargo.toml.*lints')

    def test_r9_python_in_a_module_that_needs_program(self):
        path = self.here / CATALOGUE
        catalogue = json.loads(path.read_text())
        for name in ('.agents/lib/unwanted.py', '.agents/new/'):
            with self.subTest(path=name):
                catalogue['modules']['new'] = dict(needs=['program'], paths=[name])
                path.write_text(json.dumps(catalogue))
                file = self.here / name
                if name.endswith('/'):
                    file /= 'inner/unwanted.py'
                file.parent.mkdir(parents=True, exist_ok=True)
                file.touch()
                self.rejected('new.*program.*unwanted.py')

    def test_r9_python_is_allowed_only_in_tests(self):
        path = self.here / CATALOGUE
        catalogue = json.loads(path.read_text())
        catalogue['modules']['new'] = dict(needs=['program'], paths=['tests/', 'bin/'])
        path.write_text(json.dumps(catalogue))
        script(self.here / 'tests/example.py', 'pass\n')
        rust_check.one_language(self.here)
        script(self.here / 'bin/example', '#!/usr/bin/env python3\npass\n')
        self.rejected('new.*program.*bin/example')

    def only_base(self):
        """Leave `smff` with `base`: the faults are found the same, and the time does not grow with each unit."""
        kept = ('smff', 'base')
        for path in self.rs.glob('*/Cargo.toml'):
            if path.parent.name not in kept:
                shutil.rmtree(path.parent)
        for name, pattern, new in (
                ('Cargo.toml', r'(?s)members = \[.*?\]', f'members = {json.dumps(kept)}'),
                ('smff/Cargo.toml', r'(?m)^(?!base )\w+ = \{ path = .*\n', ''),
                ('smff/src/main.rs', r'(?s)const UNITS: .*?\];', 'const UNITS: [Serve; 0] = [];'),
                ('Cargo.lock', r'(?ms)^\[\[package\]\]\nname = "(?!smff"|base")[^"]+"\nversion = "[^"]+"\n(?!source).*?(?=^\[\[|\Z)', ''),
                ('Cargo.lock', r'(?s)(name = "smff".*?dependencies = \[).*?\]', r'\1\n "base",\n]')):
            path = self.rs / name
            text, count = re.subn(pattern, new, path.read_text())
            self.assertTrue(count, name)
            path.write_text(text)

    def test_r8_compiler_checks_in_a_copy(self):
        self.only_base()
        # Reuse the dependencies and target of this copy. Restore each file before the next fault.
        marker = self.root / 'ran'
        wrapper = script(self.root / 'planted', f'#!/bin/sh\ntouch {shlex.quote(str(marker))}\nexit 1\n')
        folder = self.here / '.cargo'
        folder.mkdir()
        (folder / 'config.toml').write_text(f'[build]\nrustc-wrapper = {json.dumps(str(wrapper))}\n')
        elsewhere = self.root / 'other target'
        with patch.dict(os.environ, RUSTC_WRAPPER=str(wrapper), CARGO_TARGET_DIR=str(elsewhere)):
            work = self.root / 'build'
            work.mkdir()
            rs, env = rust_check.prepare(self.here, work)
            main = rs / 'smff/src/main.rs'
            original = main.read_text()
            (rs / 'smff/payload').write_bytes(bytes(rust_check.PROGRAM_BYTES))
            for reason, source in (
                    ('cargo fmt', 'fn main() {let   _x=1;}\n'),
                    ('identity_op|identity-op', 'fn main() {\n    let _ = 1 + 0;\n}\n'),
                    ('unsafe.*block', original + '\n#[test]\nfn bad() {\n    unsafe { std::env::remove_var("BAD") };\n}\n'),
                    ('deliberately broken', original + '\n#[test]\nfn fails() {\n    panic!("deliberately broken");\n}\n'),
                    (f'release/smff.*exceeds {rust_check.PROGRAM_BYTES}',
                     original.replace('ExitCode {\n', 'ExitCode {\n    std::hint::black_box(include_bytes!("../payload"));\n', 1))):
                with self.subTest(reason=reason):
                    main.write_text(source)
                    try:
                        with self.assertRaisesRegex(rust_check.Refusal, reason):
                            rust_check.verify(rs, env)
                    finally:
                        main.write_text(original)
        self.assertFalse(marker.exists() or elsewhere.exists())
        self.assertTrue((self.rs / 'target/release/smff').is_file())


class Installation(ProgramTest):
    def without_rust(self):
        tools = self.root / 'without Rust'
        tools.mkdir()
        # On some systems even /usr/bin contains cargo.
        commands = ('awk bash basename cat chmod cp cut date dirname env find git grep head ls mkdir mktemp '
                    'mv python3 rm sed sort tail touch tr uname wc xargs')
        for name in commands.split():
            (tools / name).symlink_to(shutil.which(name))
        for name in ('cargo', 'rustc', 'rustup'):
            self.assertIsNone(shutil.which(name, path=str(tools)))
        return str(tools)

    def test_r8_checkout_needs_rust(self):
        said = self.command(ROOT, 'bash', 'tests/test_rust.sh', 'Installation.test_r8_suite_and_ci',
                            PATH=self.without_rust(), HARNESS_CHECK_SESSION=str(os.getpid()), code=1)
        self.assertIn('cargo', said.stderr)
        self.assertIn('PATH', said.stderr)

    def test_r8_one_fetch_line_for_an_empty_registry(self):
        said = self.command(ROOT, 'bash', 'tests/test_rust.sh', 'Installation.test_r8_suite_and_ci',
                            BASE_REGISTRY=str(self.root / 'empty'), HARNESS_CHECK_SESSION=str(os.getpid()), code=1)
        [line] = (said.stdout + said.stderr).splitlines()
        self.assertIn('cargo fetch', line)
        self.assertEqual(shlex.split(line[line.index('cargo fetch'):]),
                         ['cargo', 'fetch', '--locked', f'--manifest-path={ROOT}/rs/Cargo.toml'])

    def test_r8_project_passes_without_rust(self):
        project = self.root / 'project'
        self.command(ROOT, BOOT, 'export', project, '--modules', 'program')
        self.assertTrue((project / PROGRAM / 'source').is_file())
        self.assertFalse((project / 'rs').exists())
        said = self.command(project, './check.sh', '--no-color', PATH=self.without_rust(),
                            HARNESS_CHECK_SESSION=str(os.getpid()))
        self.assertIn('[SKIP] framework suites', said.stdout)
        self.assertIn('[PASS]', said.stdout)

    def test_r8_suite_and_ci(self):
        suites = (ROOT / 'tests/run-suites.sh').read_text().split('SUITES="', 1)[1].split('"', 1)[0].split()
        self.assertEqual(suites.count('test_rust'), 1)
        ci = (ROOT / '.github/workflows/ci.yml').read_text()
        self.assertIn(FETCH, ci.split('run: ./check.sh')[0])

    def test_r4_r6_installer_commands(self):
        project = self.root / 'project'
        self.command(ROOT, BOOT, 'export', project, '--modules', 'program')
        page = (project / 'docs/framework-overview.md').read_text()
        self.assertIn(FETCH, page)
        self.assertIn('SMFF_PROGRAMS', page)
        self.assertIn('mirror', page)
        build, version = './rs/build.sh', f'{BOOT} program --version'
        for command in (build, version):
            self.assertIn(command, page.splitlines())
        refused = self.command(project, *version.split(), code=2)
        digest = source_digest(ROOT)
        self.assertIn(f'{build} {digest}', refused.stderr)
        self.script_cargo()
        self.command(self.checkout(), build)
        self.assertEqual(self.command(project, *version.split()).stdout, f'smff {digest}\n')


if __name__ == '__main__':
    rust_check.handle_signals()
    unittest.main()
