"""R2/R4/R5. Rebuild each fault in the private program, and require an assertion failure."""
import runpy
import unittest

import test_rs_flow as p
from test_rs_flow import rust, HOOK
from test_rs_flow_ops import install, feature

Safety = runpy.run_path(str(p.HERE.with_suffix('.safety.py')))['Safety']
Corrections = runpy.run_path(str(p.HERE.with_suffix('.review.py')))['Corrections']


class ReturnedStop(Safety):
    def test_r2_returned_stop(self):
        install(self.root, ('error', 'exit 9'))
        self.assertEqual(rust(self.root, 'run-hook', *HOOK), (143, b'', b''))
        self.assertEqual(feature(self.root)['pending_hook']['state'], 'failed')


ORDER = 'r2_before_program_or_state'
TEAM = 'r2_team'
EVENTS = 'r2_events'
CHECK = 'r2_r4_all_faults'
APPROVED = 'events::emit(j.root(), "approval recorded", None, Some(&[("feature".into(), text(id))]), services.listeners);'
CASES = [
    ('order approval', 'cli', '"approve" => "approve a spec', '"absent" => "approve a spec', ORDER),
    ('zero order', 'cli', '|v| v.is_empty()', '|v| v.is_empty() || v == "0"', ORDER),
    ('order waiver', 'cli', '"review" if a["--decision"] == "waived" => {',
     '"review" if a["--decision"] == "waived" => return None, "absent" => {', ORDER),
    ('review reason', 'cli', 'reason: get("--reason"),', 'reason: None,', 'r2_review_options'),
    ('review revision', 'cli', 'named: get("--revision"),', 'named: None,', 'r2_review_options'),
    ('only records', 'cli', 'get("--only-records").is_some()', 'false', 'r2_review_options'),
    ('transition revision', 'cli', 'a.get("--revision").copied(), services', 'None, services', 'r2_revision'),
    ('validate revision', 'cli', 'revision: a.get("--revision").copied()', 'revision: None', 'r2_revision'),
    ('role', 'cli', '["--role", "--acceptance-evidence"]', '["--acceptance-evidence"]', TEAM),
    ('acceptance', 'cli', '["--role", "--acceptance-evidence"]', '["--role"]', TEAM),
    ('team command', 'lib', '"workflow-claim"', '"workflow-unknown"', TEAM),
    ('forgot text read', 'cli', 'get("--spec-digest"),', 'None,', 'r2_digest_read'),
    ('unsorted output', 'cli', 'sort(&mut result);', '', 'r2_digest_read'),
    ('other program', 'cli', 'running.unwrap_or_default()', '&"b".repeat(64)', 'r5_program'),
    ('lost remedy', 'cli', 'Trouble::Refused(base::text::visible(error.said(), false))', 'error', 'r5_program'),
    ('root override', 'args', 'unknown.push(word);\n                    continue;',
     'if !word.starts_with("--root=") { unknown.push(word); }\n                    continue;', 'r2_r5_root'),
    ('approval before write', 'cli', 'let result = ops::record_approval(', APPROVED+' let result = ops::record_approval(', EVENTS),
    ('tell twice', 'cli', APPROVED, APPROVED*2, EVENTS),
    ('same status', 'cli', 'if before.text() != Some(to)', 'if true', EVENTS),
    ('one listener only', 'cli', 'services.listeners,\n        );', '&services.listeners[..1],\n        );', EVENTS),
    ('hook failure', 'cli', 'u8::from(result.get("hook_failed").is_some_and(Value::is_true))', '0', 'r2_r7_hook'),
    ('run-hook did nothing', 'cli', 'result.get("hooks").is_some_and(Value::is_true)', 'false', 'r2_r4_hook_stdout'),
    ('validate changed', 'cli', '"validate" => UNCHANGED', '"validate" => "the change was made"', 'r2_r4_stdout'),
    ('line prefix', 'cli', 'Err(e) if name == "check"', 'Err(e) if false', CHECK),
    ('mixed code', 'cli', 'Err(e) if name == "check"', 'Err(Trouble::Other(_)) => Ok(2), Err(e) if name == "check"', CHECK),
    ('returned stop', 'cli', 'Err(stop @ Trouble::Stopped(_)) => Err(stop),', '', 'r2_returned_stop'),
]


def run():
    src = p.build(example=True)
    for title, module, old, new, case in CASES:
        path = src / (module + '.rs')
        original = source = path.read_text()
        assert source.count(old) == 1, title
        suite = Safety
        if hasattr(Corrections, 'test_'+case):
            suite = Corrections
        elif case == 'r2_r5_root':
            suite = p.Arguments
        elif case == 'r2_returned_stop':
            # Exercise the typed return as well as a real signal to the gate.
            suite = ReturnedStop
            call = 'ops::run_lifecycle_hook(j, id, a["--event"])'
            assert source.count(call) == 1
            source = source.replace(call, call+'.and_then(|_| Err(Trouble::Stopped(15)))')
            path.write_text(source)
            p.build()
            suite('test_'+case).debug()
        if title == 'approval before write':
            source = source.replace(APPROVED, '')
        try:
            path.write_text(source.replace(old, new))
            p.build(example=case == EVENTS)
            test = suite('test_'+case)
            result = unittest.TestResult()
            test.run(result)
            if result.errors or not result.failures:
                raise AssertionError((title, result.errors, result.failures))
            print(title, 'caught by', test.id(), flush=True)
        finally:
            path.write_text(original)


if __name__ == '__main__':
    run()
