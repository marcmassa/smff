"""R2. A compilation failure, a crash or a timeout is never a successful mutation."""
import json
import os
import shutil
import subprocess as sp
import sys
import unittest

import test_rs_checks_quality as suite
from test_rs_checks_quality import ROOT, CACHE, NESTED, rs_probe, setup, write
from twins import machine, observe, projects, scenarios

PASS = 'passed &= result.passed;'
HIT = '''if cache.contains_key(id(c)?) {
    return Ok(run::Result{passed:true,succeeded:true,seconds:0.,lines:vec!["stale hit".into()]})
}
'''
RESTORE = [('latest.extend(cache);', 'latest.extend(if !result.succeeded {before} else {cache});')]


class Protection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        work, env = rs_probe._workspace()
        if sys.platform == 'darwin':
            env['SDKROOT'] = sp.check_output(['/usr/bin/xcrun', '--show-sdk-path'], stderr=sp.PIPE, text=True).strip()
        cls.rs = work / 'rs'
        cls.env = dict(env, CARGO_PROFILE_DEV_DEBUG='0')
        shutil.copytree(ROOT / 'rs', cls.rs, ignore=shutil.ignore_patterns('target'))
        (cls.rs / 'checks/examples').mkdir(exist_ok=True)
        shutil.copyfile(suite.HERE.with_suffix('.rs'), cls.rs / 'checks/examples/quality.rs')
        cls.binary = cls.rs / 'target/debug/examples/quality'
        cls.source = cls.rs / 'checks/src/quality.rs'
        cls.original = cls.source.read_text()
        cls.compile([])
        cls.intact = shutil.copyfile(cls.binary, work / 'intact')
        cls.intact.chmod(0o755)

    @classmethod
    def compile(cls, patches):
        src = cls.original
        for before, after in patches:
            if src.count(before) != 1:
                raise AssertionError('stale mutation: ' + before)
            src = src.replace(before, after)
        cls.source.write_text(src)
        result = rs_probe.invoke(cls.rs, 'cargo', 'build', '--offline', '--locked', '-j1', '-p', 'checks',
                                 '--example', 'quality', env=cls.env, check=False)
        if result.returncode:
            raise AssertionError(result.stderr.decode())

    def ask(self, program, kind, full):
        with projects.temporary('empty') as world:
            root = world / 'project'
            if kind in scenarios.CHECKS:
                setup(root, *scenarios.checks(kind)['quality_checks'])
            elif kind == 'selector':
                setup(root, dict(id='s', command=['true', '{affected:cargo}'], required=False))
            elif kind == 'optional-bad':
                setup(root, dict(id='bad', command=[], required=False))
            else:
                write(root / 'input', 'good')
                good = dict(id='test', paths=['input'], command=['sh', '-ec', 'touch ran; grep -qx good input'],
                            required=kind != 'optional')
                setup(root, good)
                env = dict(observe.environment(world), **NESTED)
                cmd = [program, 'plan', '--root', '.']
                sp.run(cmd, check=True, env=env, cwd=root, capture_output=True, timeout=60)
                (root / 'ran').unlink()
                self.assertIn('test', json.loads((root / CACHE).read_bytes()))
                if kind == 'command':
                    setup(root, dict(good, command=['sh', '-ec', 'touch ran; exit 1']))
                elif kind != 'reuse':
                    write(root / 'input', 'bad')
            cmd = [program, 'plan', '--root', '.'] + (['--full'] if full else [])
            _, code, out, err = observe.run(world, cmd, timeout=60, case=dict(env=NESTED))
            self.assertIn(code, (0, 1), (kind, out, err))
            cache = json.loads((root / CACHE).read_bytes()) if (root / CACHE).exists() else {}
            return code, (root / 'ran').exists(), 'test' in cache

    def prove(self, kind, patches, intact, broken, full=False):
        self.assertEqual(self.ask(self.intact, kind, full), intact)
        self.compile(patches)
        self.assertEqual(self.ask(self.binary, kind, full), broken)

    def test_r2_missing_required_and_optional_selector(self):
        for kind, condition in [('tool-missing', 'result.lines.iter().any(|s|s.contains("missing executable"))'),
                                ('selector', 'c.get("required")==Some(&Value::Bool(false))')]:
            with self.subTest(kind=kind):
                self.prove(kind, [(PASS, 'passed &= result.passed || ' + condition + ';')],
                           (1, False, False), (0, False, False))

    def test_r2_invalid_declaration_and_duplicate_id(self):
        for kind, mutation in [
                ('optional-bad', ('for c in checks {', 'for c in checks { if run::validate(&c).is_err(){ continue }')),
                ('duplicate', ('seen.insert(s)', '(seen.insert(s) || seen.contains(s))'))]:
            with self.subTest(kind=kind):
                self.prove(kind, [mutation], (1, False, False), (0, False, False))

    def test_r2_digest_and_reuse(self):
        self.compile([('let options = run::Prepare', HIT + 'let options = run::Prepare')])
        for kind in ('command', 'input'):
            for full in (False, True):
                with self.subTest(kind=kind, full=full):
                    self.assertEqual(self.ask(self.intact, kind, full), (1, True, False))
                    self.assertEqual(self.ask(self.binary, kind, full), (0, False, True))
        self.prove('reuse', [('reuse: true,', 'reuse: a.stage!=Stage::Full,')], (0, False, True), (0, True, True), True)

    def test_r2_r8_required_and_optional_failure(self):
        self.compile(RESTORE)
        for kind, code in [('input', 1), ('optional', 0)]:
            with self.subTest(kind=kind):
                self.assertEqual(self.ask(self.intact, kind, True), (code, True, False))
                self.assertEqual(self.ask(self.binary, kind, True), (code, True, True))

    def test_r2_r8_supervisor(self):
        self.compile([('turns::run(cmd, t, false, told.pool, decides)', 'Ok(0)')])
        for kind, env, why in [('turn-held', {}, b'no free checks slot'),
                               ('empty', {'HARNESS_CHECK_CORES': '0'}, b'HARNESS_CHECK_CORES')]:
            for program, expected in [(self.intact, 1), (self.binary, 0)]:
                with self.subTest(kind=kind, expected=expected), projects.temporary(kind) as world:
                    setup(world / 'project', dict(id='test', command=['true']))
                    _, code, out, err = observe.run(world, [program, 'plan', '--root', '.'],
                                                    timeout=60, case=dict(project=kind, env=env))
                    self.assertEqual(code, expected, (out, err))
                    self.assertEqual(why in err, bool(expected), err)

    def test_r8_project_limit_results(self):
        # The real supervisor owns the leader. Only the numbers reported by ps are invented.
        sample = """#!/bin/sh
echo "$PPID $PPID S 1 0 Mon Dec 28 00:00:00 2026"
if test -f live && read -r pid <leader; then
    echo "$pid $pid S $SAMPLE Mon Dec 28 00:00:00 2026"
fi
"""
        worker = """import os, signal, sys
from pathlib import Path
def stop(*_):
    Path("live").unlink()
    sys.exit(0)
signal.signal(signal.SIGTERM, stop)
Path("leader").write_text(str(os.getpid()) + chr(10))
Path("live").touch()
signal.pause()
"""
        for what, stats, limit in [('RSS', '65536 0', 6), ('CPU', '1 200', 24), ('ps unavailable', '', 2)]:
            with self.subTest(what=what), projects.temporary('empty') as world:
                root = world / 'project'
                write(root / 'ps', sample if stats else '#!/bin/sh\nexit 1\n', 0o755)
                setup(root, dict(id='limited', command=[sys.executable, '-c', worker], paths=['input'],
                                 timeout_seconds=limit), dict(id='next', command=['true']))
                env = observe.environment(world)
                env.update(PATH=f'{root}:{env["PATH"]}', SAMPLE=stats, HARNESS_CHECK_RSS_MIB='32', HARNESS_CHECK_CORES='1')
                _, code, out, err = observe.run(world, [self.intact, 'plan', '--root', '.'], env=env, timeout=60)
                self.assertEqual(code, 1, (out, err))
                self.assertEqual(err.count(what.encode()), 1, err)
                self.assertIn(b'exit 125' if stats else b'exit 124', out)
                self.assertIn(b'[PASS] next', out)
                self.assertEqual(json.loads((root / CACHE).read_bytes()), {})
                self.assertFalse((root / 'live').exists())
                with self.assertRaises(ProcessLookupError):
                    os.kill(int((root / 'leader').read_text()), 0)

    def test_r8_timeout_stops_a_descendant(self):
        with projects.temporary('leftover') as world, machine.Barrier(world) as barrier:
            root = world / 'project'
            setup(root, dict(id='blocked', command=['sh', '-ec', './wait leftover; read line'], timeout_seconds=2),
                  dict(id='after', command=['touch', 'ran']))
            with sp.Popen([self.intact, 'plan', '--root', '.'], cwd=root, env=observe.environment(world),
                          stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.PIPE) as gate:
                child = barrier.wait(timeout=60)
                self.assertEqual(gate.wait(timeout=60), 1)
                self.assertIn(b'timed out after 2 seconds', gate.stdout.read())
                self.assertTrue((root / 'ran').is_file())
                with self.assertRaises(ProcessLookupError):
                    os.kill(child, 0)



if __name__ == '__main__':
    unittest.main()
