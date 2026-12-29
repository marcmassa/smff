"""R9. Take out one protection at a time in a private copy: the suites of the hook must fail, and not by a crash.

With arguments, only the numbers given."""
import importlib.util
import sys
import unittest

import rs_probe
import test_rs_checks_edit as edit
import test_rs_checks_phase as phase


def load(name):
    spec = importlib.util.spec_from_file_location(name, edit.HERE.with_suffix(f'.{name}.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


OWNERS = [edit.Edit, load('more').More, load('random').Random, load('review').Review]
EDITS, PLACES, CHANGES = ('test_r2_r9_random_' + s for s in ('edits', 'places', 'changes'))
FIRST, OTHER = 'test_r5_r9_the_program_is_asked_before_anything', 'test_r5_a_worktree_of_another_program'
BROKEN, UNSEEN = 'test_r4_r9_what_is_broken', 'test_r4_what_cannot_be_seen'
TURN, PLAN, TWO = 'test_r9_it_waits_for_no_turn', 'test_r9_a_plan_waits_for_no_turn', 'test_r8_r9_two_edits_at_once'
HIDES, KEEPS, STOP = 'test_r4_an_error_in_a_phase_does_not_hide_a_finding', 'test_r4_an_error_of_a_check_keeps_the_others_and_the_files', \
    'test_r8_a_stop_ends_what_it_started_and_keeps_the_file'
GONE, CLOSED = 'test_r8_a_run_whose_supervisor_is_gone', 'test_r9_a_harness_folder_that_cannot_be_written'
NESTED, HALF = 'test_r8_a_nested_run_can_stop_what_it_started', 'test_r4_half_a_character_is_no_other_file'
FOLDER, MOVED = 'test_r2_a_project_in_a_folder_of_its_repository', 'test_r4_a_worktree_that_git_does_not_list'
BREAKS = [
    ('edit.rs', '    let home = judge::of(&root, running.unwrap_or_default())?;\n    let mut files = o.files.clone();\n'
     '    let named = if o.event { event()? } else { None };', '    let mut files = o.files.clone();\n'
     '    let named = if o.event { event()? } else { None };\n    let home = judge::of(&root, running.unwrap_or_default())?;', FIRST),
    ('edit.rs', 'home.for_worktree(tree) }', 'home.for_worktree(tree).or_else(|_| Found::Ok(home.clone())) }', OTHER),
    ('edit.rs', '    cache::current(&home).inspect_err(|_| phase::tell(&report, true))?;\n', '', 'test_r6_a_program_that_changes_settles_nothing'),
    ('edit.rs', 'return broken("is not a JSON object")', 'return Ok(None)', BROKEN),
    ('edit.rs', '    if input.dict().is_none() {', '    if false {', BROKEN),
    ('edit.rs', 'Some(_) => broken("has a file_path', 'Some(_) if true => Ok(None),\n        Some(_) => broken("has a file_path', BROKEN),
    ('edit.rs', 'let _ = writeln!(io::stdout(), "{{}}");\n    Ok(0)', 'let _ = writeln!(io::stdout(), "{{}}");\n    Ok(1)', BROKEN),
    ('edit.rs', 'arg.len() > 3', 'arg.len() > 11', BROKEN),
    ('edit.rs', 'if o.json || o.workdir.is_some()', 'if false', BROKEN),
    ('edit.rs', 'let _ = writeln!(io::stdout(), "{{}}");', 'println!("{{}}");', None),
    ('edit.rs', '.set_modified(since)?;', ';', UNSEEN),
    ('edit.rs', 'warn(format!("[WARN] what was found before is lost: {e}"));', '', UNSEEN),
    ('edit.rs', 'const AT_ONCE: usize = 25;', 'const AT_ONCE: usize = 26;', 'test_r2_only_the_first_files'),
    ('edit.rs', 'is_some_and(|at| at > since)', 'is_some_and(|at| at >= since)', CHANGES),
    ('edit.rs', 'transpose()? else { return Ok(vec![]) };\n    let newer', 'transpose()?.or(Some(std::time::UNIX_EPOCH)) else { return Ok(vec![]) };\n    let newer', CHANGES),
    ('edit.rs', 'if file.starts_with(root) && plain(root, &file)? {', 'if file.starts_with(root) {', PLACES),
    ('edit.rs', 'Some(tree) if plain(tree, &file)? =>', 'Some(tree) =>', PLACES),
    ('edit.rs', 'file != **tree && ', '', PLACES),
    ('edit.rs', 'unlisted(root, &file, listed.iter().flatten().map(|(_, (top, _))| top))?;', '', MOVED),
    ('edit.rs', '            && !tops.any(|top| top == folder)\n', '            && tops.next().is_some()\n', FOLDER),
    ('edit.rs', 'let file = resolved(&root.join(path(name)));', 'let file = root.join(path(name));', PLACES),
    ('edit.rs', 'own.into_iter().chain(others)', 'others.into_iter().chain(own)', PLACES),
    ('edit.rs', 'tree == root || check.get("worktrees").is_none_or(Value::is_true)', 'true', EDITS),
    ('edit.rs', 'let mut here = Report { now: true, waits: report.waits, ..Report::default() };', 'let mut here = Report::default();', TURN),
    ('edit.rs', 'let mut report = Report { now: true, ..Report::default() };', 'let mut report = Report::default();', PLAN),
    ('edit.rs', 'if report.waits || ended.is_err() {', 'if ended.is_err() {', TURN),
    ('edit.rs', '!settles(name)', 'false', TWO),
    ('edit.rs', '!settles(name)', 'true', EDITS),
    ('edit.rs', 'let mut lost = vec![];', 'let mut lost = vec![];\nlet mut settled = settled;\nsettled.extend(files.iter().map(|f| (f.clone(), mark(&root, f))));',
     'test_r8_what_another_edit_finds_in_the_same_file'),
    ('phase.rs', "file.replace('[', \"[[]\").replace('*', \"[*]\").replace('?', \"[?]\")", 'file.clone()',
     'test_r2_a_name_that_is_also_a_pattern'),
    ('phase.rs', 's.replace("{file}", &file)', 's.replace("{file}", file.trim())', EDITS),
    ('phase.rs', '    if report.waits {\n        return Ok(passed);\n    }\n', '', TURN),
    ('phase.rs', 'report.now && (report.waits || !turns::free()?)', 'false', PLAN),
    ('phase_tasks.rs', '    let _guard = cache::lock(home)?;\n    let place', '    let place', 'test_r8_many_edits_at_once'),
    ('edit.rs', 'report.said.push(format!("[FAIL] {e}"));\n                passed = false;', 'return Err(e);',
     'test_r4_a_pending_file_of_a_cut_worktree_stops_nothing'),
    ('edit.rs', 'report.said.push(format!("[FAIL] {}: {e}", quoted(&full(place.root(), name))));\n                    passed = false;',
     'return Err(e);', HIDES),
    ('edit.rs', '    let ended = check(&home, planner, &located, &mut report);', '    let ended = Ok(check(&home, planner, &located, &mut report)?);',
     KEEPS),
    ('phase.rs', 'Err(e) if report.now && !matches!(e, Trouble::Stopped(_)) =>', 'Err(e) if false =>', KEEPS),
    ('edit.rs', 'if report.waits || ended.is_err() {', 'if report.waits {', 'test_r8_an_error_of_a_phase_is_not_said_as_done'),
    ('edit.rs', '    turns::listen()?;\n', '', STOP),
    ('phase_tasks.rs', 'cache::held(home, || Ok(()))?', 'cache::lock(home)?', STOP),
    ('edit.rs', 'cache::held(home, || Ok(()))?', 'cache::lock(home)?', STOP),
    ('limits.rs', 'wait.min(2)', '0', 'test_r7_a_turn_that_comes_in_a_moment_is_taken'),
    ('phase.rs', '"[SKIP] {what}: no free', '"[FAIL] {what}: no free', TURN),
    ('phase.rs', 'if !left.is_empty() {', 'if false {', 'test_r9_the_end_of_a_phase_says_what_is_left'),
    ('edit.rs', ' && *at == mark(root, name)', '', 'test_r8_a_file_that_changes_during_a_slow_edit'),
    ('edit.rs', 'nobody knows what changed: {e}"));\n        return Ok(vec![]);', 'nobody knows what changed: {e}"));\n        return Err(e);', CLOSED),
    ('edit.rs', 'Some(Value::Text(file)) if named(file) =>', 'Some(Value::Text(file)) if !file.is_empty() =>', HALF),
    ('edit.rs', 'filter(|name| named(name))', 'filter(|name| !name.is_empty())', HALF),
    ('edit.rs', 'const EVENT: u64 = 64 << 20;', 'const EVENT: u64 = 1 << 40;', 'test_r4_an_event_that_is_too_large'),
    ('edit.rs', 'above.max_by_key(', 'above.min_by_key(', 'test_r2_the_innermost_worktree'),
    ('edit.rs', '            && common == common_folder(root)?\n', '', 'test_r4_a_worktree_of_another_repository'),
    ('session.rs', 'if number.is_some_and(gone) {', 'if false {', GONE),
    ('quality.rs', '!turns::within(env::var_os(SESSION).as_deref())?', 'env::var_os(SESSION).is_none_or(|s| s.is_empty())', GONE),
    ('turns.rs', 'Signal::TERM);\n            let until', 'Signal::KILL);\n            let until', NESTED),
    ('turns.rs', 'if matches!(e, Trouble::Stopped(_)) { 20 } else { 2 }', '30', NESTED),
    ('phase.rs', 'told |= ', 'let _ = ', 'test_r2_a_limit_of_the_plan_is_said_once'),
]


class Protection(unittest.TestCase):
    def test_r9_each_one_is_seen(self):
        rs, env = phase.checkout()
        probe = rs / 'target/debug/examples/phase'

        def build():
            done = rs_probe.invoke(rs, 'cargo', 'build', '--offline', '--locked', '-j1', '-p', 'checks', '--example', 'phase',
                                   env=env, check=False, timeout=110)
            if done.returncode:
                raise AssertionError(done.stderr.decode())

        def ran(name):
            owner = next(owner for owner in OWNERS if hasattr(owner, name))
            result = unittest.TestResult()
            result.failfast = True
            owner(name).run(result)
            return [text for _, text in result.failures], [text for _, text in result.errors]

        edit.GATE, phase.PROBE = [str(probe), 'on-edit', '--root', '.'], str(probe)
        build()
        chosen = [int(n) for n in ONLY] or range(len(BREAKS))
        for name in sorted({BREAKS[n][-1] or SILENT for n in chosen}):
            self.assertEqual(ran(name), ([], []), name)
        for n in chosen:
            file, before, after, name = BREAKS[n]
            place = rs / 'checks/src' / file
            whole = place.read_text()
            with self.subTest(n=n, file=file, before=before):
                self.assertEqual(whole.count(before), 1, 'stale mutation')
                place.write_text(whole.replace(before, after))
                try:
                    build()
                    failures, errors = ran(name or SILENT)
                    self.assertTrue(failures, ('no test saw it', errors))
                    crash = [text for text in failures if 'panicked' in text]
                    self.assertFalse(crash and name, crash[:1])
                finally:
                    place.write_text(whole)


# The only break that has to end in a panic: nobody reads what it says.
SILENT = 'test_r9_nobody_reads_its_answer'

if __name__ == '__main__':
    ONLY = [arg for arg in sys.argv[1:] if arg.isdigit()]
    unittest.main(argv=[arg for arg in sys.argv if arg not in ONLY])
