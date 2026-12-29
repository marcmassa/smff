"""FEAT-024 R2/R4. Break one guard in a private copy. A build or harness error never counts as a catch."""
import runpy
import unittest

import test_rs_flow_rules as p

Projects = runpy.run_path(str(p.HERE.with_suffix('.projects.py')))['Projects']


def mutations():
    src = p.build()
    cases = [
        ('other identity', 'rules', 'let other = f.get("id");', 'identity(f)?; let other = f.get("id");', 'other_ids'),
        ('rendered id', 'rules', 'if other != id &&',
         'if str_of(other.unwrap_or(&Null)) != str_of(id.unwrap_or(&Null)) &&', 'raw_id'),
        ('combined kind', 'check', 'discriminant(e) != discriminant(first)',
         'discriminant(e) == discriminant(first)', 'r4_fault_kinds'),
        ('spec_ready texts', 'rules', 'if sdd && gated(target) {',
         'if sdd && gated(target) && target != "spec_ready" {', 'ready'),
        ('spec limit', 'rules', 'safe_fs::read(root, &path, Some(LIST))', 'safe_fs::read(root, &path, None)', 'r4_spec_limit'),
        ('false hook', 'rules', 'f.get("pending_hook").filter(|v| **v != Null)',
         'f.get("pending_hook").filter(|v| v.is_true())', 'false_hook'),
        ('SDD transition', 'rules', 'f.get("sdd") != Some(&Bool(false))', 'f.get("sdd").is_none_or(Value::is_true)', 'sdd'),
        ('SDD check', 'check', 'f.get("sdd") != Some(&Bool(false))', 'f.get("sdd").is_none_or(Value::is_true)', 'sdd'),
        ('negative big limit', 'rules', "Some(Big(n)) if !n.starts_with('-')", 'Some(Big(_))', 'capacity'),
        ('requirements', 'rules', 'spec_digest(&self.requirements,', 'spec_digest(&[],', 'bytes_and_forms'),
        ('design', 'rules', 'spec_digest(&self.requirements, &self.design)', 'spec_digest(&self.requirements, &[])', 'bytes_and_forms'),
        ('text read', 'rules', 'if read.is_some_and', 'if false && read.is_some_and', 'spec'),
        ('spec binding', 'rules', 'if approval.get(key) !=', 'if key != "spec_digest" && approval.get(key) !=', 'spec'),
        ('task binding', 'rules', 'if approval.get(key) !=', 'if key != "task_digest" && approval.get(key) !=', 'spec'),
        ('free checkboxes', 'rules', 'task_structure_digest(&self.tasks)', 'spec_digest(&self.tasks, &[])', 'tasks'),
        ('finished tasks', 'rules', 'texts.finished()?;', '', 'tasks'),
        ('capacity', 'rules', 'others.len() >= max', 'others.len() > max', 'capacity'),
        ('no team', 'rules', 'return unsupported(policy);', 'return Ok(data);', 'verified'),
        ('journal before change', 'rules', 'store::refuse_incomplete(j.root())?;', '', 'journal'),
        ('journal in check', 'check', 'refuse_incomplete(j.root())?;', '', 'journal'),
        ('pending hook', 'rules', '&& target != "blocked"', '&& false', 'check'),
        ('report', 'check', 'let bound = approved(j, features, &mut faults);', 'let bound = 0;', 'all_faults'),
        ('check before start', 'rules', 'proofs::check_start(j, f, approval)?;', '', 'r7_start'),
        ('missing order', 'rules', r'lacks.join("\n  - ")', r'lacks.into_iter().rev().collect::<Vec<_>>().join("\n  - ")', 'r4_missing'),
        ('inspection error', 'rules', 'a.revision)? {',
         'a.revision).unwrap_or_else(|e| Verdict::Missing(vec![e.to_string()])) {', 'r4_missing'),
        ('full', 'rules', 'f, full_required(settings)?, a.revision', 'f, false, a.revision', 'r5_full'),
        ('receipt', 'rules', r'Verdict::Missing(lacks) => return wrong(format!("{id} cannot be done yet:\n  - {}", lacks.join("\n  - "))),',
         'Verdict::Missing(_) => result.push(("closed".into(), Dict(vec![]))),', 'r3_r7_owner'),
    ]
    for title, module, old, new, name in cases:
        path = src / (module + '.rs')
        source = path.read_text()
        assert source.count(old) == 1, title
        suite = Projects if name.startswith('r') else p.Rules
        test = suite('test_r2_' + name)
        try:
            path.write_text(source.replace(old, new))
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
