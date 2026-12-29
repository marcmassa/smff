"""T36. Each weakened guard must compile and cause an assertion failure in its own case."""
import runpy
import sys
import unittest

import test_rs_flow_ops as p

Safety = runpy.run_path(str(p.HERE.with_suffix('.safety.py')))['Safety']
Review = runpy.run_path(str(p.HERE.with_suffix('.review.py')))['Review']


def mutations():
    src = p.build()
    cases = [
        ('short header', 'ops', 'Some(511)', 'Some(99)', 'r2_r8_header_length'),
        ('ignore file type', 'ops', 'return wrong(format!("{} is not a regular file", file.display()));',
         'return Ok(None);', 'r4_runner_inspection'),
        ('stale list', 'state', 'Some(&self.before), &after).inspect',
         'safe_fs::read_text(j.root(), &Name::new(FEATURE_LIST)?)?.as_deref(), &after).inspect', 'r7_cas'),
        ('unlocked writer', 'ops', 'locked(j.root(), || {\n        let mut state = State::begin(j, id)?;\n        rules::manifest',
         'without_lock(j.root(), || {\n        let mut state = State::begin(j, id)?;\n        rules::manifest', 'r7_cas'),
        ('ignore interrupted team transaction', 'state', 'store::refuse_incomplete(j.root())?;', '', 'r7_python_transaction'),
        ('stale proof', 'ops', 'proof.check(j)?;', '', 'r7_proof_changed'),
        ('start before validation', 'ops', 'let validation = rules::validate_transition',
         'if target == "in_progress" { proofs::start(j, original)?; } let validation = rules::validate_transition', 'r2_approval_and_edges'),
        ('changed feature to start', 'ops', 'let version = proofs::start(j, original)', 'let version = proofs::start(j, f)',
         'r2_r3_r7_original_and_closed'),
        ('different Closed', 'ops', 'proofs::close(j, original, closed)', 'proofs::close(j, original, &Null)',
         'r2_r3_r7_original_and_closed'),
        ('no mark', 'ops', 'set(f, "pending_hook", hook.marker.clone());\n                state.save(j)?;',
         'state.save(j)?;', 'r2_r7_mark'),
        ('hook under lock', 'ops', 'hook.settle(j, &mut result)?;', 'locked(j.root(), || hook.settle(j, &mut result))?;',
         'r2_r7_mark'),
        ('rerun cut hook', 'ops', 'if holder.get("pending_hook").is_some_and(Value::is_true)',
         'if false', 'r2_r7_r8_cut_hook'),
        ('different event', 'ops', 'marker.get("event").and_then(Value::text) != Some(event)', 'false', 'r2_r7_bad_mark'),
        ('different state', 'ops', 'marker.get("state").and_then(Value::text) != Some("started")', 'false', 'r2_r7_bad_mark'),
        ('allow non-object mark', 'ops', 'let marker = holder.get("pending_hook").unwrap_or(&Null);',
         'let marker = holder.get("pending_hook").unwrap_or(&Null); '
         'let marker = if marker.list().is_some() { &self.marker } else { marker };', 'r2_r7_bad_mark'),
        ('ignore new record', 'ops', 'let mut record = state::read_record_text(j, f)?;',
         'let mut record: Option<(String, Value)> = None;', 'r2_r7_new_record'),
        ('use old target', 'ops', 'let target = marker.get("target")', 'let target = self.marker.get("target")', 'r2_r7_new_record'),
        ('all events', 'ops', 'hook.get("event").and_then(Value::text) == Some(event)', 'true', 'r2_selection'),
        ('reverse selection', 'ops', 'Ok(items.iter().filter', 'Ok(items.iter().rev().filter', 'r2_selection'),
        ('signal succeeds', 'ops', 'unwrap_or_else(|| -status.signal().unwrap_or(1))', 'unwrap_or(0)', 'r2_r8_signal'),
        ('shell fallback', 'ops', 'match executable(&root, &bytes, 0)', 'match executable(&root, &bytes, 0).map(|_| true)',
         'r2_r8_exec_format'),
        ('blank interpreter', 'ops', 'if n == 0 || linux', 'if n == 0 { return Ok(true); } if linux', 'r2_r8_interpreter'),
        ('native refused', 'ops', 'return Ok(native(b));', 'return Ok(false);', 'r2_r8_native'),
        ('short file', 'ops', 'return Ok(native(b));', 'return Ok(b.len() < 4 || native(b));', 'r2_r8_permissions_and_size'),
        ('discard bad stream', 'ops', 'io::copy(&mut reader, &mut io::sink())?;', '', 'r4_r8_drain'),
        ('replace explicit null', 'ops', 'f.get("spec_approval").is_none()',
         'f.get("spec_approval").is_none_or(|v| v == &Null)', 'r2_null_approval'),
        ('no author', 'state', 'strip(author).is_empty() || ', '', 'r2_author'),
        ('oversize work record', 'ops', 'bytes.len() as u64 > base::files::LIST', 'false', 'r4_record_limit'),
        ('internal record size', 'ops', 'bytes.len() as u64 > base::files::LIST', 'after.len() as u64 > base::files::LIST',
         'r4_record_exact_fit'),
        ('all required', 'ops', 'let required = self.hooks.iter()', 'let required = true || self.hooks.iter()', 'r2_r3_hooks'),
        ('wrong environment', 'ops', '.current_dir(root)', '.env_remove("EXTRA").current_dir(root)', 'r2_r3_hooks'),
    ]
    if sys.platform == 'darwin':
        cases.insert(0, ('any Mach-O type', 'ops', 'at(12) == 2 && ', '', 'r2_r8_disguised'))
    for title, module, old, new, name in cases:
        path = src / (module + '.rs')
        source = path.read_text()
        assert source.count(old) == 1, title
        suite = next(c for c in (p.Operations, Safety, Review) if hasattr(c, 'test_' + name))
        test = suite('test_' + name)
        try:
            broken = source.replace(old, new)
            if 'without_lock' in broken:
                broken += '\nfn without_lock<T>(_: &std::path::Path, task: impl FnOnce() -> Found<T>) -> Found<T> { task() }\n'
            path.write_text(broken)
            p.build()
            result = unittest.TestResult()
            test.run(result)
            if result.errors or not result.failures:
                raise AssertionError((title, result.errors, result.failures))
            print(f'{title} caught by {test.id()}', flush=True)
        finally:
            path.write_text(source)


if __name__ == '__main__':
    mutations()
