#!/usr/bin/env python3
"""Checks while building: on an edit and at the end of a phase. Standard library only.

Any agent CLI can call it; nothing here knows which one is running.

  on-edit --file PATH     the checks whose `when` has "edit" and whose `paths` match PATH
  on-edit --changed       the same for every project file changed since the last call
  on-edit --hook-input    read a tool-call event as JSON on stdin (CLIs with native hooks)
                          findings stay pending and are reported again until they are fixed
  phase                   the checks whose `when` has "phase"; in a project with a plan (`check_plan`), also the
                          light ones of the delivery that declare `paths`, side by side
  suggest                 print checks to declare for the stack found in the project

Silent when everything passes. Findings are advisory: a few lines and exit 2, never a
blocked edit. Finishing a phase of tasks.md, seen as an edit, runs the phase checks.

An edited file in another git worktree of the same repository (features are built in
worktrees) is checked there, with paths relative to that worktree; a file of another
repository is ignored. The checks are the ones `--root` declares; one with `"worktrees": false`
runs on edits of the main tree only (a whole-project check whose first run in a fresh worktree
would build everything), and the phase checks still run in the worktree.
"""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import check_run
import impl_log
import optional
import quality
import spec_paths

STAMP = '.harness/edit-stamp'
PHASES = '.harness/phase-state.json'
PENDING = '.harness/pending-edits.json'
LINES_SHOWN = 15
FILES_AT_ONCE = 25
TASKS = re.compile(r'^(?:{})/([^/]+)/tasks\.md$'.format('|'.join(map(re.escape, spec_paths.SPEC_BASES))))
TASK = re.compile(r'^\s*(?:[-*+]|\d+[.)])\s*\[( |x|X)\]\s')
HEADING = re.compile(r'^#{1,6}\s+(.*\S)')
SUGGESTIONS = (
    ('Cargo.toml', [
        {'id': 'lint-on-edit', 'command': ['cargo', 'clippy', '--quiet', '{owners:cargo}', '--all-targets', '--',
                                           '-D', 'warnings'],
         'when': ['edit'], 'paths': ['**/*.rs', '**/Cargo.toml'], 'required': False, 'worktrees': False},
        {'id': 'unit-tests', 'command': ['cargo', 'test', '--quiet', '{affected:cargo}', '--lib', '--bins'],
         'when': ['phase'], 'paths': ['**/*.rs', '**/Cargo.toml', 'Cargo.lock']},
        {'id': 'tests', 'command': ['cargo', 'test', '--quiet', '{affected:cargo}'],
         'when': ['delivery', 'full'], 'paths': ['**/*.rs', '**/Cargo.toml', 'Cargo.lock']}]),
    ('pyproject.toml', [
        {'id': 'lint-on-edit', 'command': ['ruff', 'check', '{file}'], 'when': ['edit'], 'paths': ['**/*.py'],
         'required': False},
        {'id': 'unit-tests', 'command': ['python3', '-m', 'pytest', '-q', '-x', '-m', 'not integration'],
         'when': ['phase'], 'paths': ['**/*.py', 'pyproject.toml']}]),
    ('go.mod', [
        {'id': 'lint-on-edit', 'command': ['go', 'vet', './...'], 'when': ['edit'], 'paths': ['**/*.go'],
         'required': False},
        {'id': 'unit-tests', 'command': ['go', 'test', '-short', './...'], 'when': ['phase'],
         'paths': ['**/*.go', 'go.mod', 'go.sum']}]),
    ('package.json', [
        {'id': 'lint-on-edit', 'command': ['npx', '--no-install', 'eslint', '{file}'], 'when': ['edit'],
         'paths': ['**/*.ts', '**/*.tsx', '**/*.js', '**/*.jsx'], 'required': False},
        {'id': 'unit-tests', 'command': ['npm', 'test', '--silent'], 'when': ['phase'],
         'paths': ['**/*.ts', '**/*.tsx', '**/*.js', '**/*.jsx', 'package.json']}]),
)


def _state(root, relative):
    try:
        return json.loads((root / relative).read_text())
    except (OSError, ValueError):
        return {}


def _keep(root, relative, data):
    quality.save_cache(root, quality.load_cache(root))  # makes .harness/ with its .gitignore
    try:
        (root / relative).write_text(json.dumps(data, indent=1, sort_keys=True) + '\n')
    except OSError:
        pass


def changed_since_last_call(root):
    """Project files modified after the stamp left by the previous call; then move the stamp."""
    stamp = root / STAMP
    try:
        since = stamp.stat().st_mtime
    except OSError:
        since = None
    quality.save_cache(root, quality.load_cache(root))
    try:
        stamp.write_text('')
    except OSError:
        return []
    if since is None:
        return []
    changed = []
    for relative in quality.project_files(root):
        try:
            if (root / relative).stat().st_mtime > since:
                changed.append(relative)
        except OSError:
            continue
    return changed


def finished_phases(root, relative, tree=None):
    """Phases of a tasks.md that are complete now and were not at the previous look.

    The tasks.md is read in `tree`, the worktree where it was edited (default `root`); what was
    complete at the previous look is kept in `root`, one record per feature.
    """
    folder = TASKS.match(relative).group(1)  # <ID>-<name>, or the legacy <name>
    entry = spec_paths.feature_for_dir(spec_paths.load_features(root), folder)
    feature = entry['name'] if entry and isinstance(entry.get('name'), str) else folder
    phases, title = {}, None
    try:
        text = (Path(tree or root) / relative).read_text(encoding='utf-8', errors='replace')
    except OSError:
        return feature, []
    for line in text.splitlines():
        heading = HEADING.match(line)
        if heading:
            title = heading.group(1)
            continue
        task = TASK.match(line)
        if task and title:
            phases.setdefault(title, []).append(task.group(1) != ' ')
    done = [name for name, marks in phases.items() if marks and all(marks)]
    state = _state(root, PHASES)
    new = [name for name in done if name not in state.get(feature, [])]
    if state.get(feature) != done:
        state[feature] = done
        _keep(root, PHASES, state)
    return feature, new


MISSING_TOOL = 127
NO_TOOL = re.compile(r'exit {}( \(\d+\.\d s\))?$'.format(MISSING_TOOL))  # with a plan, the line ends in the seconds


def _run(root, checks, files_for, report, failed=None):
    """Run each check once, or once per matching file when its command names {file}."""
    cache = quality.load_cache(root)
    before = dict(cache)
    project = quality.project_files(root) if checks else []
    passed = True
    stacks = quality.run_stacks(root) if any(check.get('stack') for check in checks) else None
    try:
        for check in checks:
            per_file = any('{file}' in part for part in check['command'])
            targets = files_for(check) if per_file else [None]
            for target in targets:
                command = [part.replace('{file}', target) for part in check['command']] if target else check['command']
                one = dict(check, command=command, id=check['id'] if target is None else '{} {}'.format(check['id'], target))
                scope = dict(one, paths=[target]) if target else one
                digest = quality.input_digest(root, scope, project)
                ok = _keep_findings(check_run.run_check(dict(one, required=True), root, cache, digest, True, 4000,
                                                        stacks=stacks), report)
                passed = passed and ok
                if not ok and failed is not None:
                    failed.append(check['id'])
    finally:
        if stacks is not None:
            stacks.close()
        quality.save_changes(root, cache, before)
    return passed


def _keep_findings(result, report):
    """Add to the report the first and the last lines of a check that failed; whether it passed."""
    ok = result.passed
    lines = '\n'.join(result.lines).strip().splitlines()
    if not ok and lines and NO_TOOL.search(lines[0].rstrip()):
        name = lines[0].split(']', 1)[-1].split('(', 1)[0].strip()
        report.append('{} not run: a tool it needs is not installed in this tree (exit {}); install the '
                      'project dependencies there'.format(name, MISSING_TOOL))
    elif not ok and lines:
        report.append(lines[0])
        report.extend(lines[1:][-LINES_SHOWN:])
    return ok


def _run_planned(root, where, report, failed):
    """The end of a phase in a project with a plan: the module `pace` runs it."""
    refused = quality.refused_plan(root)
    if refused:
        report.append('[FAIL] check plan: {}'.format(refused))
        return False
    passed, results, names, said = optional.gate('pace', 'check_work').run(root, where)
    for result in results:
        _keep_findings(result, report)
    report.extend(said)
    if failed is not None:
        failed.extend(names)
    return passed


def _fire(root, event, environment):
    """Projects may also hang their own hooks on these events."""
    manifest = _state(root, '.agents/agentic.json')
    if not any(isinstance(hook, dict) and hook.get('event') == event for hook in manifest.get('hooks') or []):
        return True, ''
    runner = root / 'hooks/run-hooks.sh'
    if not runner.is_file():
        return True, ''
    result = subprocess.run([str(runner), event], cwd=str(root), env=dict(os.environ, **environment),
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    return result.returncode == 0, '\n'.join(result.stdout.strip().splitlines()[-LINES_SHOWN:])


def _git(directory, *args):
    try:
        result = subprocess.run(['git'] + list(args), cwd=str(directory), stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, universal_newlines=True)
    except OSError:
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def _repository(directory):
    """(top of the git worktree that holds `directory`, the repository's common git dir), or None."""
    while not directory.is_dir():  # a file just created in a new folder, or one just deleted
        directory = directory.parent
    found = (_git(directory, 'rev-parse', '--show-toplevel', '--git-common-dir') or '').splitlines()
    if len(found) != 2:
        return None
    return Path(found[0]).resolve(), (directory / found[1]).resolve()


def _plain(root, path):
    """True for a file under `root` with no repository or worktree of its own (a `.git`) in between."""
    try:
        parts = path.relative_to(root).parts
    except ValueError:
        return False
    folder = root
    for part in parts[:-1]:
        folder = folder / part
        if (folder / '.git').exists():
            return False
    return True


def locate(root, files):
    """{tree: [relative path]}: each edited file in `root`, or in another worktree of root's repository.

    A tree is `root` or the same folder in another worktree (root may be a folder of its repository).
    A file of another repository, or outside git, is left out. Only files outside `root`, or under a
    `.git` of their own, cost a call to git.
    """
    root = Path(root).resolve()
    home, trees = False, {}
    for name in files:
        path = Path(name)
        path = (path if path.is_absolute() else root / path).resolve()
        tree = root
        if not _plain(root, path):
            if home is False:
                home = _repository(root)
            found = _repository(path.parent) if home else None
            if found is None or found[1] != home[1]:
                continue  # outside git, or another repository
            tree = found[0] / root.relative_to(home[0])
        try:
            trees.setdefault(tree, set()).add(path.relative_to(tree).as_posix())
        except ValueError:
            continue
    return {tree: sorted(names) for tree, names in trees.items()}


def _branch_worktree(root, feature):
    """The worktree the feature is built in: the one its work record names, or the only one that has
    a branch `<feature>` or `<anything>/<feature>` checked out; None if there is no such one."""
    record = _state(root, 'progress/work/{}.json'.format(feature)).get('worktree')
    listed = _git(root, 'worktree', 'list', '--porcelain') or ''
    trees, current = {}, None
    for line in listed.splitlines():
        if line.startswith('worktree '):
            current = Path(line[len('worktree '):]).resolve()
            trees[current] = ''
        elif line.startswith('branch ') and current is not None:
            trees[current] = line[len('branch refs/heads/'):] if line.startswith('branch refs/heads/') else ''
    if isinstance(record, str) and record:
        place = Path(record) if Path(record).is_absolute() else root / record
        if place.resolve() in trees:
            return place.resolve()
    matches = [tree for tree, branch in trees.items() if branch == feature or branch.endswith('/' + feature)]
    return matches[0] if len(matches) == 1 else None


def _phase_workdir(root, tree, feature, trees):
    """Where a phase completed in `tree` was built: that worktree, or, for the tasks.md of `root`
    (where the spec stays), the only other worktree edited in the same call or the feature's own."""
    if tree != root:
        return tree
    others = [other for other in trees if other != root]
    if len(others) == 1:
        return others[0]
    return _branch_worktree(root, feature) or root


def on_edit(root, files):
    root = Path(root).resolve()
    trees, left = {}, FILES_AT_ONCE
    for tree, names in sorted(locate(root, files).items(), key=lambda item: item[0] != root):
        if left > 0:
            trees[tree], left = names[:left], left - len(names[:left])
    report, passed = [], True
    declared = quality.declared_checks(root)
    edit = [check for check in declared if 'edit' in quality.stages_of(check)]
    for tree, relatives in trees.items():
        code = [name for name in relatives if not TASKS.match(name)]
        wanted = [check for check in edit if (tree == root or check.get('worktrees', True))
                  and any(quality.matches(name, quality.paths_of(check) or ['*']) for name in code)]
        said = []
        if wanted and not _run(tree, wanted, lambda check: [name for name in code if quality.matches(
                name, quality.paths_of(check) or ['*'])], said):
            passed = False
        for name in code:
            ok, out = _fire(root, 'on_code_edit', {'HOOK_FILE': str(tree / name)})
            if not ok:
                passed = False
                said.append(out)
        if said and tree != root:
            said.insert(0, 'in {}:'.format(tree))
        report += said
    for tree, relatives in trees.items():
        for name in relatives:
            if not TASKS.match(name):
                continue
            feature, new = finished_phases(root, name, tree)
            if new:
                workdir = _phase_workdir(root, tree, feature, trees)
                report.append('phase complete in {}: {}{}'.format(
                    feature, '; '.join(new), '' if workdir == root else ' (checks run in {})'.format(workdir)))
                passed = phase(root, feature, report, None if workdir == root else workdir) and passed
    return passed, report


def phase(root, feature=None, report=None, workdir=None, failed=None, advise=True):
    """The phase checks declared in `root`, run where the code is: `workdir` (a worktree) or `root`.

    With `advise`, phase sections of the implementation log over their budget are added to the
    report, one line each; they never change the result.
    """
    root = Path(root).resolve()
    report = report if report is not None else []
    where = Path(workdir).resolve() if workdir else root
    if optional.settings_on(root, 'pace'):
        passed = _run_planned(root, where, report, failed)
    else:
        checks = [check for check in quality.declared_checks(root) if 'phase' in quality.stages_of(check)]
        passed = _run(where, checks, lambda check: [], report, failed) if checks else True
    ok, said = _fire(root, 'on_phase_complete', {'FEATURE_NAME': feature or ''})
    if not ok:
        passed = False
        report.append(said)
    if advise:
        report.extend(impl_log.over_budget(root, [feature] if feature else None))
    return passed


def _has_library(root):
    """Whether a Rust package of the project has a library."""
    paths = [root / name for name in quality.project_files(root) if 'target' not in name.split('/')]
    return any(path.parts[-2:] == ('src', 'lib.rs') or path.name == 'Cargo.toml' and '[lib]' in path.read_text(errors='replace')
               for path in paths if path.is_file())


def suggest(root):
    root = Path(root).resolve()
    found = []
    for marker, checks in SUGGESTIONS:
        if (root / marker).is_file() or any(root.glob('*/' + marker)):
            found.extend(dict(check, id='{}-{}'.format(marker.split('.')[0].lower(), check['id'])) for check in checks)
    for check in found:  # cargo refuses `--lib` when no package has one; `--tests` also runs those of a library that comes later
        if '--lib' in check['command'] and not _has_library(root):
            check['command'] = check['command'][:-2] + ['--tests']
    if not optional.installed('pace'):  # nothing there to say which packages: all of them
        for check in found:
            check['command'] = ['--workspace' if part in optional.SELECTORS else part for part in check['command']]
    return found


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('action', choices=('on-edit', 'phase', 'suggest'))
    parser.add_argument('--root', default='.')
    parser.add_argument('--file', action='append', default=[])
    parser.add_argument('--changed', action='store_true')
    parser.add_argument('--hook-input', action='store_true')
    parser.add_argument('--feature-name')
    parser.add_argument('--reply-json', action='store_true', help='print {} on stdout and exit 0, for CLIs whose hooks expect it')
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    if args.action == 'suggest':
        print(json.dumps(suggest(root), indent=2))
        return 0
    report = []
    if args.action == 'phase':
        passed = phase(root, args.feature_name, report)
    else:
        files = list(args.file)
        if args.hook_input:
            try:
                event = json.load(sys.stdin)
            except ValueError:
                event = {}
            edited = (event.get('tool_input') or {}).get('file_path') if isinstance(event, dict) else None
            if edited:
                files.append(edited)
            else:
                args.changed = True
        if args.changed:
            files.extend(str(root / name) for name in changed_since_last_call(root))
        files.extend(str(root / name) for name in _state(root, PENDING).get('files', []) if (root / name).is_file())
        passed, report = on_edit(root, files)
        unsettled = [] if passed else sorted(
            name if tree == root else (tree / name).as_posix()
            for tree, names in locate(root, files).items() for name in names)
        if unsettled or _state(root, PENDING):
            _keep(root, PENDING, {'files': unsettled})
    if report:
        print('\n'.join(line for line in report if line), file=sys.stderr)
    if not passed:
        print('advisory: fix when convenient; ./check.sh enforces it at delivery', file=sys.stderr)
    if args.reply_json:
        print('{}')
        return 0
    return 0 if passed else 2


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (ValueError, KeyError, TypeError, OSError) as error:
        print('[FAIL] continuous checks: {}'.format(error), file=sys.stderr)
        sys.exit(1)
