"""R2. Take out one protection at a time in a private copy: the suites of the phase must fail, and not by a crash.

With arguments, only the numbers given."""
import importlib.util
from pathlib import Path
import sys
import unittest

import rs_probe
import test_rs_checks_phase as suite



def load(name):
    spec = importlib.util.spec_from_file_location(name, suite.HERE.with_suffix(f'.{name}.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


OWNERS = [suite.Phase, load('more').More, load('review').Review]

DECLARED, PLANS, TASKS, TREES = ('test_r2_random_' + s for s in ('declarations', 'plans', 'tasks', 'worktrees'))
HOME, OTHER = 'test_r2_r6_the_installation_judges_a_worktree_without_it', 'test_r5_r6_a_judge_that_changes_or_a_tree_of_another'
SEEN, HOOKS, ONCE = 'test_r4_tasks_that_are_not_seen', 'test_r2_r4_hooks_of_the_project', 'test_r8_two_phases_at_once'
STOP, INPUT = 'test_r8_a_stop_ends_the_hook_and_the_check', 'test_r8_an_input_that_changes_before_the_command_leaves_no_pass'
SUGGEST, UNSEEN = 'test_r2_random_suggestions', 'test_r4_worktrees_that_are_not_seen'
NO_ID, STOPS = 'test_r2_r8_a_check_without_id', 'test_r8_a_stop_during_the_plan_and_at_the_end'
FOLDER = 'test_r2_a_project_in_a_folder_of_its_repository'
HIT = '''if before.contains_key(name) {
    return Ok(run::Result { passed: true, succeeded: true, seconds: 0., lines: vec![] });
}
let options = run::Prepare'''
BREAKS = [
    ('phase.rs', '"required", Value::Bool(true)', '"required", Value::Bool(false)', DECLARED),
    ('run.rs', 'if let Some(named) = &selector\n', 'if let Some(named) = &selector.clone().filter(|_| false)\n', HOME),
    ('run.rs', 'gate(judge.home(), "pace"', 'gate(judge.root(), "pace"', 'test_r2_the_plan_looks_for_its_module_in_the_installation'),
    ('phase.rs', '            identifier(&check)?;\n', '', NO_ID),
    ('phase.rs', 'findings(&result.lines, result.passed,', 'findings(&result.lines, true,', DECLARED),
    ('phase.rs', 'if !result.passed {\n                    passed = false;', 'if !result.passed {', DECLARED),
    ('phase.rs', 'Ok(passed) => (passed && good,', 'Ok(passed) => (passed,', PLANS),
    ('phase.rs', 'Err(e) => (false, Some(e.to_string())),', 'Err(_) => (good, None::<String>),', PLANS),
    ('phase.rs', 'if required && !lines', 'if !lines', PLANS),
    ('phase.rs', 'if let Some(why) = refused.unwrap_or_else(|e| Some(e.to_string())) {',
     'if let Some(why) = refused.unwrap_or(None).filter(|_| false) {', PLANS),
    ('phase.rs', 'None if look::entry(&runner)?.is_none() =>', 'None =>', HOOKS),
    ('phase.rs', 'Ok((ended.status.success(), all[', 'Ok((true, all[', HOOKS),
    ('stack_process.rs', 'match kill_process_group(group, sig) {', 'match rustix::process::kill_process(group, sig) {', STOP),
    ('phase.rs', 'let needed = checks.iter().any(|c| c.get("stack").is_some_and(Value::is_true));', 'let needed = true;',
     'test_r2_sweeps_stacks_only_for_a_check_that_names_one'),
    ('phase.rs', '        cache::current(&place)?;\n', '', 'test_r6_the_judge_is_asked_before_the_answer'),
    ('quality.rs', '    cache::current(j)?;\n    match answer {', '    match answer {', OTHER),
    ('phase_tasks.rs', 'Some(_) => wrong(format!("{relative} is a link to nothing")),', 'Some(_) => Ok((feature, vec![])),', SEEN),
    ('phase_tasks.rs', "if !text.ends_with('\\n')", "if text.is_empty()", SEEN),
    ('phase_tasks.rs', '*all &= done', '*all = done', TASKS),
    ('phase_tasks.rs', 'entry.unwrap_or(folder).to_owned()', 'entry.map_or(folder, |_| folder).to_owned()', TASKS),
    ('phase_tasks.rs', 'let _guard = cache::lock(home)?;\n    let place', 'let place', 'test_r8_two_looks_at_the_phases_at_once'),
    ('phase_tasks.rs', '.filter(|_| found.next().is_none())', '', TREES),
    ('phase_tasks.rs', 'return wrong(format!("{name} is not a JSON object"))', 'return Ok(None)', UNSEEN),
    ('phase_tasks.rs', 'if inputs::outside(root)? =>', 'if true =>', UNSEEN),
    ('phase_tasks.rs', 'if library == Some(false)', 'if false', SUGGEST),
    ('lib.rs', 'evidence.home();', 'evidence.root();', HOME),
    ('lib.rs', 'evidence.home();', 'evidence.root();', 'test_r6_two_installations_in_one_process'),
    ('lib.rs', 'now = now.for_worktree(evidence.root())?;', 'now = evidence.clone();', 'test_r6_an_update_that_is_cut_during_the_run'),
    ('quality.rs', 'let options = run::Prepare', HIT, HOME),
    ('quality.rs', 'latest.extend(cache);', 'latest.extend(if result.succeeded { cache } else { before });', ONCE),
    ('quality.rs', 'cache::latest(j)?;\n    // A selector', 'before.clone();\n    // A selector', ONCE),
    ('quality.rs', 'turns::run(cmd, t, false, told.pool, decides)', 'Ok(0)', DECLARED),
    ('inputs.rs', '(meta.dev(), mark_of(meta))', '(meta.dev(), { let [a, b, c, _] = mark_of(meta); [a, b, c, 0] })', INPUT),
    ('records.rs', None, None, 'test_r2_keys_sort_by_code_point'),
    ('inputs.rs', 'ignored by Git: {}", quoted(&name)', 'ignored by Git: {}", &name', 'test_r4_a_note_of_an_ignored_folder_is_one_line'),
    ('quality.rs', 'closed.map(|()| passed)', 'closed.map_or(Ok(passed), |()| Ok(passed))', 'test_r8_a_stack_that_does_not_close'),
    ('quality.rs', 'let closed = stacks.map_or(Ok(()), |mut s| s.close(&mut warn));',
     'let closed = if result.is_err() { Ok(()) } else { stacks.map_or(Ok(()), |mut s| s.close(&mut warn)) };', NO_ID),
    ('quality.rs', 'answer: Found<u8>) -> Found<u8> {\n    proceed()?;\n', 'answer: Found<u8>) -> Found<u8> {\n', STOPS),
    ('phase.rs', 'report)?;\n        proceed()?;\n', 'report)?;\n', STOPS),
    ('phase.rs', 'shown: 4000', 'shown: 6000', 'test_r2_the_characters_of_a_failure'),
    ('phase.rs', ' && !failed[earlier..].contains(&id)', '', 'test_r2_a_plan_that_repeats_an_id'),
    ('session.rs', 'Err(Errno::NOEXEC.into())', 'Ok(())', 'test_r2_a_hook_without_its_shell'),
    ('phase_tasks.rs', 'old.code == 129', 'old.code == 1290', 'test_r4_a_git_without_z'),
    ('phase_tasks.rs', '**project == place || *top == place', 'true || **project == place || *top == place',
     'test_r2_a_record_that_names_no_worktree'),
    ('phase_tasks.rs', 'if part.is_empty() {', 'if true {', FOLDER),
    ('phase_tasks.rs', ' || *top == place)', ' || top.as_os_str().is_empty())', FOLDER),
    ('phase_tasks.rs', '["", "[",', '["[",', SEEN),
    ('phase.rs', '    command.stdin = Stdio::null();\n', '', 'test_r8_a_hook_in_a_terminal'),
    ('phase.rs', 'stacks::Action::Hook, true,', 'stacks::Action::Hook, false,', 'test_r8_a_hook_in_a_terminal'),
    ('quality.rs', '    cache::current(j)?;\n    match answer {', '    if answer.is_err() { cache::current(j)? }\n    match answer {',
     'test_r6_the_judge_is_asked_at_the_end_of_project_checks'),
    ('stack_process.rs', 'if action == Action::Hook { usize::MAX } else { TAIL }', 'TAIL', HOOKS),
    ('quality.rs', 'like.next().filter(|_| like.next().is_none())', 'like.next()', 'test_r2_options_and_closed_outputs'),
    ('phase_tasks.rs', 'if !part.well() {', 'if false {', 'test_r4_a_git_without_z'),
]


class Protection(unittest.TestCase):
    def test_r2_each_one_is_seen(self):
        rs, env = suite.checkout()
        probe = rs / 'target/debug/examples/phase'

        def build():
            done = rs_probe.invoke(rs, 'cargo', 'build', '--offline', '--locked', '-j1', '-p', 'checks', '--example', 'phase',
                                   env=env, check=False, timeout=110)
            if done.returncode:
                raise AssertionError(done.stderr.decode())

        def ran(name):
            owner = next(owner for owner in OWNERS if hasattr(owner, name))
            result = unittest.TestResult()
            owner(name).run(result)
            return [text for _, text in result.failures], [text for _, text in result.errors]

        suite.GATE, suite.PROBE = [str(probe), 'phase-checks', '--root', '.'], str(probe)
        build()
        chosen = [int(n) for n in ONLY] or range(len(BREAKS))
        for name in sorted({BREAKS[n][-1] for n in chosen} - {None}):
            self.assertEqual(ran(name), ([], []), name)
        for n in chosen:
            file, before, after, name = BREAKS[n]
            place = rs / 'checks/src' / file
            whole = place.read_text()
            if before is None:
                before, after = 'fields.sort_by_cached_key(|(name, _)| order(name));', 'fields.sort_by_key(|(name, _)| name);'
            with self.subTest(n=n, file=file, before=before):
                self.assertEqual(whole.count(before), 1, 'stale mutation')
                place.write_text(whole.replace(before, after))
                try:
                    build()
                    failures, errors = ran(name or DECLARED)
                    self.assertTrue(failures, ('no test saw it', errors))
                    crash = [text for text in failures if 'panicked' in text]
                    self.assertFalse(crash and name, crash[:1])
                finally:
                    place.write_text(whole)


if __name__ == '__main__':
    ONLY = [arg for arg in sys.argv[1:] if arg.isdigit()]
    unittest.main(argv=[arg for arg in sys.argv if arg not in ONLY])
