"""One private copy. A broken route must stop unrelated commands, before dispatch."""
from contextlib import contextmanager
from pathlib import Path
import subprocess as sp
import sys
import unittest
from unittest.mock import patch

import test_rs_gates as suite


@contextmanager
def change(path, old, new):
    source = path.read_text()
    assert source.count(old) == 1, (path, old)
    try:
        path.write_text(source.replace(old, new))
        yield
    finally:
        path.write_text(source)


class Mutations(unittest.TestCase):
    def caught(self, case, reason):
        result = unittest.TestResult()
        result.failfast = True
        case.run(result)
        self.assertEqual(result.errors, [])
        self.assertTrue(result.failures, case)
        self.assertIn(reason, result.failures[0][1])

    def test_r11_classes(self):
        rs, env = suite.checkout()
        table = rs / 'smff/src/entries.rs'
        one = '("verify", Gate, Merges),'
        for fault, row in [('missing', ''), ('duplicate', one * 2), ('extra', one + '("another", Gate, Merges),'),
                           ('hook', '("verify", Hook, Merges),'), ('split', '("verify", Gate, States),'),
                           ('renamed', '("renamed", Gate, Merges),')]:
            with self.subTest(fault=fault), change(table, one, row):
                exe = suite.build()
                version = sp.run([exe, '--version'], check=True, capture_output=True, timeout=3)
                self.assertEqual((version.stdout, version.stderr), (f'smff {suite.fs.A}\n'.encode(), b''))
                for name in ('changes', 'on-agent', 'on-edit', 'verify', 'unknown'):
                    said = sp.run([exe, name], capture_output=True, timeout=3)
                    self.assertEqual((said.returncode, said.stdout), (2, b''), name)
                    self.assertIn(b'inconsistent command classes', said.stderr)
                test = sp.run(['cargo', 'test', '--offline', '--locked', '-j2', '-p', 'smff', '--features', 'unswitched',
                               '--bin', 'smff', 'r11_'], cwd=rs, env=env, capture_output=True, timeout=10)
                self.assertNotEqual(test.returncode, 0)
                self.assertIn(b'r11_each_route_has_its_own_class_and_group ... FAILED', test.stdout, test.stderr)
                self.reject_read(suite.table['TABLE'], one, row)

    def reject_read(self, file, old, new):
        # Substitute the bytes read by the test only. No shell, spec or unit is edited.
        read = Path.read_text
        source = read(file)
        self.assertIn(old, source)
        with patch.object(Path, 'read_text', lambda path: source.replace(old, new) if path == file else read(path)):
            self.caught(suite.Entries('test_r11_entries'), 'AssertionError')

    def test_r11_sources(self):
        lib = suite.table['LIB']
        for call in ('python3 -B lib/verify.py', '"$PYTHON" lib/verify.py', 'cd lib && python3 verify.py',
                     'python3 -c "exec(open(\'verify.py\').read())"', 'python3 -c "import verify"', 'python3 -m verify',
                     '. .agents/program/run.sh'):
            with self.subTest(call=call):
                self.reject_read(suite.ROOT / 'check.sh', 'check_modules=(', call + '\ncheck_modules=(')
        for path, old, new in [
                (suite.ROOT / 'rs/log/src/lib.rs', 'match command {', 'if command == "added" { return Some(0); }\n    match command {'),
                (suite.ROOT / 'rs/flow/src/lib.rs', '"workflow-review"', '"workflow-review" | NEW'),
                (suite.ROOT / 'rs/checks/src/lib.rs', '"on-edit" =>', 'NEW => edit::main,\n        "on-edit" =>'),
                (suite.table['DESIGN'], 'verify`, `integrate', 'verify`, `renamed'),
                (suite.table['DESIGN'], '| merges |', '| states |'),
                (suite.table['DESIGN'], '| gate; other; hook |', '| gate; gate; hook |'),
                (suite.ROOT / suite.BOOT, 'verify|integrate)', 'verify|integrate|more)'),
                (suite.ROOT / suite.BOOT, 'on-edit|phase-checks|suggest-checks)', 'on-edit|phase-checks)'),
                (suite.ROOT / 'check.sh', 'check_resources.py', 'something.py'),
                (lib / 'checks/result.sh', 'proof end', 'proof begin'),
                (lib / 'checks/options.sh', 'proof_runs.py', 'quality.py'),
                (lib / 'checks/project.sh', 'quality.py', 'other.py'),
                (lib / 'checks/workflow.sh', 'check 2>&1', 'validate 2>&1'),
                (suite.ROOT / 'rs/flow/src/lib.rs', '"workflow-review"', '"workflow-review" | "workflow-more"')]:
            with self.subTest(path=path, old=old):
                self.reject_read(path, old, new)

    def test_r2_r5_r8_r11_boundary(self):
        src = suite.checkout()[0] / 'smff/src'
        suite.program()
        with change(src / 'main.rs', 'entries::complete(CLASSES)', 'true'):
            self.caught(suite.Gates('test_r11_incomplete'), 'on-agent')
        # Skip the revocation while retaining the refusal and its diagnostic.
        skipped = '''let result = if command == "proof-run" && args.first().is_some_and(|s| s == "end")
                       && args.get(3).is_some_and(|s| s != "0") { Ok(0) } else { serve(args)? };'''
        for old, new, case, why in [
                ('&factory::Verifier', '&flow::Unconnected', suite.Managed('test_r11_r5_verified'), 'not connected'),
                ('checks::exit_code(Err(error))', '2', suite.Gates('test_r2_r8_stop'), '143'),
                ('env::var_os(checks::limits::SESSION).as_deref()', 'None', suite.Gates('test_r8_supervisor'), 'project-checks'),
                ('_ => return None,', '_ => ("", 2),', suite.Gates('test_r7_r8_verify_session'), '--queue'),
                ('"--reply-json"', '"--re"', suite.Gates('test_r8_supervisor'), '--reply-json'),
                ('continuous checks:', 'continuous:', suite.Gates('test_r8_supervisor'), 'continuous checks'),
                ('status != "0"', 'status == "1"', suite.Gates('test_r5_cut'), 'proof-run'),
                *(('let result = serve(args)?;', skipped, suite.Gates(case), 'others') for case in
                  ('test_r5_another_program', 'test_r5_cut', 'test_r4_r5_unseen'))]:
            with self.subTest(test=case, changed=old), change(src / 'gates.rs', old, new):
                suite.build('--example', 'managed')
                self.caught(case, why)


if __name__ == '__main__':
    unittest.main(argv=[sys.argv[0]], verbosity=2)
