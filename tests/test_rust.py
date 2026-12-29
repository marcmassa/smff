"""FEAT-021. Break one rule at a time in throwaway checkouts, using the same check as the suite."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shlex
import shutil
import unittest
from unittest.mock import patch

import rust_check
import rust_crates
from program_support import BOOT, PROGRAM, ROOT, ProgramTest, script, source_digest
from rust_support import CATALOGUE, Small

SUITES = ('test_rust', 'test_rust_code', 'test_rust_kept')
FETCH = 'cargo fetch --locked --manifest-path=rs/Cargo.toml'


class Rules(Small):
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

    faults = None

    @staticmethod
    def break_code():
        """From nothing each fault takes long: these begin with the first test."""
        if not Rules.faults:
            Rules.faults = ThreadPoolExecutor(1).submit(Rules('break_code').break_each)
        return Rules.faults

    def break_each(self):
        made = self.make().result()[0]
        wrapper = script(made / 'planted', f'#!/bin/sh\ntouch {shlex.quote(str(made / "wrapped"))}\nexit 1\n')
        planted = dict(RUSTC_WRAPPER=str(wrapper), CARGO_TARGET_DIR=str(made / 'elsewhere'))
        original, faults = (made / 'checkout/rs/smff/src/main.rs').read_text(), []
        for reason, source in (
                (f'release/smff.*exceeds {rust_check.PROGRAM_BYTES}',
                 original.replace('ExitCode {\n', 'ExitCode {\n    std::hint::black_box(include_bytes!("../payload"));\n', 1)),
                ('deliberately broken', original + '\n#[test]\nfn fails() {\n    panic!("deliberately broken");\n}\n'),
                ('unsafe.*block', original + '\n#[test]\nfn bad() {\n    unsafe { std::env::remove_var("BAD") };\n}\n'),
                ('identity_op|identity-op', 'fn main() {\n    let _ = 1 + 0;\n}\n'),
                ('cargo fmt', 'fn main() {let   _x=1;}\n')):
            there = made / f'fault {len(faults)}'
            shutil.copytree(made / 'checkout', there)
            script(there / '.cargo/config.toml', f'[build]\nrustc-wrapper = {json.dumps(str(wrapper))}\n')
            (there / 'rs/smff/src/main.rs').write_text(source)
            if 'payload' in source:
                (there / 'rs/smff/payload').write_bytes(bytes(rust_check.PROGRAM_BYTES))
            faults.append((reason, there))
        with ThreadPoolExecutor(2) as pool:
            said = list(pool.map(lambda fault: self.from_nothing(fault[1], **planted), faults))
        return planted, [(*fault, *one) for fault, one in zip(faults, said)]

    def test_r8_each_fault_of_the_code(self):
        planted, faults = self.break_code().result()
        self.assertEqual(len(faults), 5)
        for reason, there, code, said in faults:
            with self.subTest(reason=reason, after='nothing'):
                self.told(reason, code, said)
            with self.subTest(reason=reason, after='a good run'), patch.dict(os.environ, planted):
                self.after_good(reason, there)
            self.assertFalse((there / 'rs/target').exists())
        self.assertFalse((self.made / 'wrapped').exists() or (self.made / 'elsewhere').exists())
        self.assertTrue((self.folder / 'target/release/smff').is_file())

    def test_r8_r10_missing_tools_after_a_good_run(self):
        with patch.dict(os.environ, PATH='/nowhere'):
            self.rejected('cargo in PATH')
        with patch.dict(os.environ, BASE_REGISTRY=str(self.root / 'empty')):
            self.rejected('cargo fetch --locked')


class Installation(ProgramTest):
    @classmethod
    def setUpClass(cls):
        Rules.break_code()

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
        path = self.without_rust()
        for suite in SUITES:
            said = self.command(ROOT, 'bash', f'tests/{suite}.sh', PATH=path, HARNESS_CHECK_SESSION=str(os.getpid()), code=1)
            self.assertIn('cargo', said.stderr)
            self.assertIn('PATH', said.stderr)

    def test_r8_one_fetch_line_for_an_empty_registry(self):
        for suite in SUITES:
            said = self.command(ROOT, 'bash', f'tests/{suite}.sh', BASE_REGISTRY=str(self.root / 'empty'),
                                HARNESS_CHECK_SESSION=str(os.getpid()), code=1)
            [line] = (said.stdout + said.stderr).splitlines()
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
        for suite in SUITES:
            self.assertEqual(suites.count(suite), 1, f'{suite} in tests/run-suites.sh')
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
