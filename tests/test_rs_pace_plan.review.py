"""FEAT-024 T22. Corrections after review. B through E intentionally differ from Python."""
from contextlib import suppress
import json
import os
import select
import signal
import subprocess as sp
import sys
import unittest
from unittest.mock import patch

import test_rs_pace_plan as suite
from test_rs_pace_plan import CARGO, affected, call, observe, projects, put, request, workspace

OWNERS = ['cargo', 'test', '{owners:cargo}']
WHOLE = ['cargo', 'test', '--workspace']
SOURCE = 'pace/src/affected/cargo.rs'
SHARED = ('Cargo.toml', 'Cargo.lock', '.cargo/config.toml', '.cargo/config', 'rust-toolchain', 'rust-toolchain.toml',
          '.cargo/settings/shared.toml', 'clippy.toml', '.clippy.toml')


def setUpModule():
    suite.setUpModule()


def python(model, root, changed, command=CARGO):
    selector = affected.selector_of(command)
    packages = affected.cargo_packages(model, root, changed, affected.SELECTORS[selector])
    return affected.expand(command, selector, packages, affected.targets(model))


def crate(folder, extra=''):
    manifest = f'[package]\nname="{folder.name}"\nversion="0.1.0"\nedition="2021"\n{extra}\n'
    put(folder / 'Cargo.toml', manifest.encode())
    put(folder / 'src/lib.rs', b'')


class Review(unittest.TestCase):
    setUp = suite.Cargo.setUp
    select = suite.Cargo.select

    def test_r3_a_disk_spelling(self):
        # A lexical comparison falls back to p2, the root package. A symlink
        # supplies the second spelling on case- or normalization-sensitive CI.
        folder = self.root / 'cafe\u0301'
        put(folder / 'Cargo.toml', b'')
        self.model['packages'][0]['manifest_path'] = str(folder / 'Cargo.toml')
        self.model['packages'][2]['manifest_path'] = str(self.root / 'Cargo.toml')
        for other in ('café', 'CAFE\u0301'):
            alias = self.root / other
            if not alias.exists():
                alias.symlink_to(folder)
            self.assertTrue(alias.samefile(folder))
            for suffix in ('file', 'deleted/src/lib.rs'):
                self.assertEqual(self.select([other + '/' + suffix], OWNERS, REPLY=json.dumps(self.model))[1], ['p0'])
        # The changed file itself can be a symlink. It still belongs to its own directory.
        (folder / 'link').symlink_to(self.root / 'file')
        self.assertEqual(self.select(['café/link'], OWNERS, REPLY=json.dumps(self.model))[1], ['p0'])

    def test_r2_b_workspace_inputs(self):
        top = self.root / 'nested'
        top.mkdir()
        model = workspace(top)
        model['packages'][2]['manifest_path'] = str(top / 'Cargo.toml')
        for name in SHARED:
            change = ['nested/' + name]
            self.assertEqual(python(model, self.root, change), ['cargo', 'test', '-p', 'p2'])
            for command in (CARGO, OWNERS):
                self.assertEqual(self.select(change, command, REPLY=json.dumps(model)), [WHOLE, 'whole'])
        for name in ('.cargo-other/config', 'sub/Cargo.lock', 'sub/.cargo/config', 'sub/clippy.toml'):
            self.assertEqual(self.select(['nested/' + name], REPLY=json.dumps(model))[1], ['p2'])
        del model['workspace_root']
        self.select(['nested/Cargo.lock'], warning='workspace_root', REPLY=json.dumps(model))

    def test_r2_project_inside_workspace(self):
        self.model['workspace_root'] = str(self.root.parent)
        self.model['packages'][2]['manifest_path'] = str(self.root / 'Cargo.toml')
        for name in SHARED:
            for command in (CARGO, OWNERS):
                self.assertEqual(self.select([name], command, REPLY=json.dumps(self.model)), [WHOLE, 'whole'])
        self.assertEqual(self.select(['src/lib.rs'], REPLY=json.dumps(self.model))[1], ['p2'])

    def test_r3_given_spelling(self):
        # The Git path names a configuration file. Its physical path belongs to p2.
        put(self.root / 'p2/config.toml', b'')
        (self.root / '.cargo').symlink_to('p2')
        self.assertEqual(self.select(['.cargo/config.toml']), [WHOLE, 'whole'])
        self.assertEqual(self.select(['p2/config.toml'])[1], ['p2'])

    def test_r3_manifest_target(self):
        for top in (self.root, self.root / 'nested'):
            model = workspace(top)
            put(top / 'p2/shared.toml', b'')
            (top / 'Cargo.toml').symlink_to('p2/shared.toml')
            if top == self.root:
                model['workspace_root'] = str(top.parent)
            target = str((top / 'p2/shared.toml').relative_to(self.root))
            for command in (CARGO, OWNERS):
                self.assertEqual(self.select([target], command, REPLY=json.dumps(model)), [WHOLE, 'whole'])
            self.assertEqual(self.select([target + '.other'], REPLY=json.dumps(model))[1], ['p2'])

    def test_r2_c_nonmember(self):
        # A patched crate can have no declared path to the user of the patch.
        model = self.model
        model['packages'].append(dict(id='ext', name='ext', source='registry+local'))
        nodes = model['resolve']['nodes']
        nodes[1]['deps'] = [dict(pkg='ext')]
        nodes.append(dict(id='ext', deps=[dict(pkg='id-0')]))
        change = ['p0/src/lib.rs']
        self.assertEqual(python(model, self.root, change), ['cargo', 'test', '-p', 'p0'])
        self.assertEqual(self.select(change, REPLY=json.dumps(model))[1], ['p0', 'p1'])
        self.assertEqual(self.select(change, OWNERS, REPLY=json.dumps(model))[1], ['p0'])
        nodes.pop()
        self.select(change, warning='incomplete', REPLY=json.dumps(model))

    def test_r2_r3_d_optional_path(self):
        put(self.root / 'Cargo.toml', b'[workspace]\nmembers=["p*"]\nresolver="2"\n')
        for n in range(3):
            extra = '[dependencies]\nrenamed={package="p0",path="../p0",optional=true}' if n == 1 else ''
            crate(self.root / f'p{n}', extra)
        change = ['p0/src/lib.rs']
        command = CARGO + ['--all-features']
        with patch.dict(os.environ, suite.BUILD_ENV, clear=True):
            model = affected.cargo_metadata(self.root)
            self.assertEqual(python(model, self.root, change, command), ['cargo', 'test', '-p', 'p0', '--all-features'])
            done = call(request(change, command, root=str(self.root)))
        self.assertEqual((done.returncode, done.stderr), (0, b''))
        self.assertEqual(json.loads(done.stdout), [['cargo', 'test', '-p', 'p0', '-p', 'p1', '--all-features'], ['p0', 'p1']])
        # A disabled dependency declared by a nonmember also carries the change.
        model = workspace(self.root)
        model['packages'].append(dict(id='ext', manifest_path=str(self.root.parent / 'ext/Cargo.toml'),
                                      dependencies=[dict(path=str(self.root / 'p0'), optional=True)]))
        model['resolve']['nodes'][1]['deps'] = [dict(pkg='ext')]
        model['resolve']['nodes'].append(dict(id='ext', deps=[]))
        self.assertEqual(self.select(change, REPLY=json.dumps(model))[1], ['p0', 'p1'])
        model['packages'][-1]['dependencies'][0]['path'] = str(self.root / 'unknown')
        self.select(change, warning='unknown path dependency', REPLY=json.dumps(model))

    def test_r3_external_dev_path(self):
        put(self.root / 'Cargo.toml', b'[workspace]\nmembers=["a","b"]\nresolver="2"\n')
        crate(self.root / 'a', '[dependencies]\next={path="../../ext"}')
        crate(self.root / 'b')
        crate(self.root.parent / 'ext', '[dev-dependencies]\nhelper={path="../helper"}')
        crate(self.root.parent / 'helper')
        ask = request(['b/src/lib.rs'], root=str(self.root), report=True)
        done = call(ask, env=suite.BUILD_ENV)
        self.assertEqual((done.returncode, done.stderr), (0, b''))
        self.assertEqual(json.loads(done.stdout), [[['cargo', 'test', '-p', 'b'], ['b']], []])
        # Unlike the sibling's dev dependency, an optional path may be enabled by the check.
        crate(self.root / 'b', '[dependencies]\nhelper={path="../../helper",optional=true}')
        done = call(ask, env=suite.BUILD_ENV)
        self.assertEqual((done.returncode, done.stderr), (0, b''))
        selected, lines = json.loads(done.stdout)
        self.assertEqual(selected, [WHOLE, 'whole'])
        self.assertIn('unknown path dependency', '\n'.join(lines))

    def test_r4_nonmembers_share_folder(self):
        folder = self.root.parent / 'ext'
        self.model['packages'][0]['dependencies'] = [dict(path=str(folder))]
        for key in ('ext1', 'ext2'):
            self.model['packages'].append(dict(id=key, manifest_path=str(folder / 'Cargo.toml'), source=None))
            self.model['resolve']['nodes'].append(dict(id=key, deps=[]))
        self.select(['p2/a'], warning='ambiguous package directories', REPLY=json.dumps(self.model))

    def test_r2_e_target_patterns(self):
        self.model['packages'][2]['targets'] = [dict(kind=['test'], name='int_a')]
        for flags in (['--test', 'int_*'], ['--bin=int_?'], ['--bench', 'int_[ab]'], ['--example=ex*']):
            self.assertIsNone(python(self.model, self.root, ['p2/a'], CARGO + flags))
            args = ['--lib', *flags, '--', '--lib']
            for cmd in (CARGO, OWNERS):
                self.assertEqual(self.select(['p2/a'], cmd + args, REPLY=json.dumps(self.model)), [WHOLE + args, 'whole'])
        tail = ['--', '--test', 'int_*']
        self.assertEqual(self.select(['p2/a'], CARGO + tail), [['cargo', 'test', '-p', 'p2', *tail], ['p2']])

    def test_r2_r3_unmatched_pattern(self):
        put(self.root / 'Cargo.toml', b'[workspace]\nmembers=["a","b"]\nresolver="2"\n')
        for name in ('a', 'b'):
            crate(self.root / name)
        put(self.root / 'a/tests/int_first.rs', b'#[test] fn works() {}\n')
        flags = ['--test', 'int_*']
        env = dict(suite.BUILD_ENV, CARGO_BUILD_JOBS='1')

        def cargo(args):
            return sp.run(args, cwd=self.root, env=env, capture_output=True, timeout=15)

        bad = cargo(['cargo', 'test', '-p', 'b', *flags])
        self.assertEqual(bad.returncode, 101, bad.stderr)
        self.assertIn(b'int_*', bad.stderr)
        done = call(request(['b/src/lib.rs'], CARGO + flags, root=str(self.root)), env=env)
        self.assertEqual((done.returncode, done.stderr), (0, b''))
        command, scope = json.loads(done.stdout)
        self.assertEqual([command, scope], [WHOLE + flags, 'whole'])
        good = cargo(command)
        self.assertEqual(good.returncode, 0, good.stderr)
        self.assertIn(b'works ... ok', good.stdout)

    def test_r2_r4_f_prepare_reports(self):
        with projects.temporary('runs') as world:
            root = world / 'project'
            put(root / 'rs/smff/Cargo.toml', b'')
            put(root / '.agents/program/source', b'a' * 64 + b'\n')
            pace = dict(purpose='selection', paths=[], commands=[], settings=[])
            put(root / '.agents/schemas/modules.json', json.dumps(dict(format_version=1, modules=dict(pace=pace))).encode())
            put(root / 'p0/src/lib.rs', b'new')
            env = observe.environment(world)
            env.update(PATH=str(self.bin) + os.pathsep + env['PATH'], PROJECT=str(root), CARGO_HOME=str(root / 'custom'),
                       GIT_SENTINEL='kept', TRACE=str(self.trace), REPLY='', MODE='explain')
            head = projects.git(world, 'rev-parse', 'HEAD').decode().strip()
            base = dict(commit=head, command=CARGO, dirty={})

            def prepare(stderr=None, **args):
                ask = request(None, prepare=True, root=str(root), **args)
                ask['check']['paths'] = ['p0/**']
                done = call(ask, cwd=root, env=env)
                if stderr:
                    self.assertEqual(done.returncode, 0)
                    self.assertEqual(done.stderr.decode().splitlines(), stderr)
                else:
                    self.assertEqual((done.returncode, done.stderr), (0, b''))
                command, lines = json.loads(done.stdout)
                self.assertEqual(command, WHOLE)
                return lines

            self.assertEqual(prepare(), [])
            self.assertEqual(prepare(whole=True, base=base), [])
            self.assertEqual(prepare(simple=True), [])
            self.assertEqual(prepare(simple=True, whole=True, base=base), [])
            self.assertIn('saved base', '\n'.join(prepare(base=dict(base, commit='9' * 40))))
            self.assertFalse(self.trace.exists())
            lines = prepare(base=base)
            self.assertEqual(len(lines), 1)
            self.assertIn('[WARN] unit: cargo metadata:', lines[0])
            self.assertIn('error: invalid package p0', lines[0])
            self.assertNotIn('second detail', lines[0])
            self.assertEqual(prepare(simple=True, base=base, stderr=lines), [])

    def test_r4_h_first_error_line(self):
        self.select(['p0/a'], MODE='explain', warning='error: invalid package p0')

    def test_r4_parent_component(self):
        (self.root / 'p0').mkdir()
        (self.root / 'p1').mkdir()
        self.select(['p0/../p1/file'], warning='invalid changed path')

    def test_r4_shared_folder(self):
        self.model['packages'][1]['manifest_path'] = self.model['packages'][0]['manifest_path']
        self.select(['p0/a'], OWNERS, warning='ambiguous', REPLY=json.dumps(self.model))

    def test_r4_duplicate_member(self):
        self.model['workspace_members'].append('id-1')
        self.select(['p0/a'], warning='duplicate workspace member', REPLY=json.dumps(self.model))

    def test_r4_duplicate_name(self):
        self.model['packages'][2]['name'] = 'p0'
        self.select(['p0/a'], warning='duplicate workspace package', REPLY=json.dumps(self.model))

    def test_r4_duplicate_node(self):
        nodes = self.model['resolve']['nodes']
        nodes.append(nodes[0])
        self.select(['p0/a'], warning='duplicate dependency node', REPLY=json.dumps(self.model))

    def test_r4_unknown_target(self):
        self.model['packages'][2]['targets'][0]['kind'] = ['future']
        self.select(['p2/a'], CARGO + ['--lib'], warning='target kind', REPLY=json.dumps(self.model))

    def hold(self, interrupt):
        # Both Cargo and its child inherit the writer. EOF proves neither
        # survived, without polling PIDs that may have been reused.
        read, write = os.pipe()
        self.addCleanup(os.close, read)
        env = dict(self.env, MODE='hold', PYTHON=sys.executable, BARRIER=str(write))
        with sp.Popen([suite.DRIVER], env=env, stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.PIPE,
                      pass_fds=(write,)) as gate:
            os.close(write)
            group = None
            try:
                gate.stdin.write(json.dumps(request(['p2/a'], root=str(self.root), report=True)).encode())
                gate.stdin.close()
                gate.stdin = None
                self.assertTrue(select.select([read], [], [], 5)[0], 'Cargo did not start')
                line = os.read(read, 128)
                self.assertTrue(line, 'Cargo exited before the barrier')
                leader, pgid = map(int, line.split())
                self.assertEqual(leader, pgid)
                group = pgid
                if interrupt:
                    gate.terminate()
                try:
                    out, err = gate.communicate(timeout=4)
                except sp.TimeoutExpired:
                    self.fail('gate is still waiting for Cargo')
                self.assertTrue(select.select([read], [], [], 2)[0], 'Cargo group survived')
                self.assertEqual(os.read(read, 128), b'')
                group = None
                self.assertEqual(len(self.trace.read_text().splitlines()), 1)
                if interrupt:
                    self.assertEqual((gate.returncode, out, err), (128 + signal.SIGTERM, b'', b''))
                else:
                    self.assertEqual((gate.returncode, err), (0, b''))
                    result, lines = json.loads(out)
                    self.assertEqual(result, [WHOLE, 'whole'])
                    self.assertIn('took more than 1 seconds', lines[0])
            finally:
                if group and not select.select([read], [], [], 0)[0]:
                    with suppress(ProcessLookupError):
                        os.killpg(group, signal.SIGKILL)
                if gate.poll() is None:
                    gate.kill()

    def test_r4_r8_g_term(self):
        self.hold(True)

    def test_r4_deadline(self):
        # Shorten just the deadline in the private copy. No environment knob
        # can shorten the production value or change the cancellation test.
        source = suite.RS / SOURCE
        before = source.read_text()
        self.assertIn('const LIMIT: u64 = 300;', before)
        try:
            source.write_text(before.replace('const LIMIT: u64 = 300;', 'const LIMIT: u64 = 1;'))
            suite.build()
            self.hold(False)
        finally:
            source.write_text(before)
            suite.build()


if __name__ == '__main__':
    unittest.main()
