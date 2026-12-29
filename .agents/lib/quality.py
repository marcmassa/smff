"""Project checks by stage, skipped while their inputs are unchanged. Standard library only.

A check runs at the stages its `when` names: `edit` (after a file changes), `phase` (when a
phase of tasks.md is finished), `delivery` (`./check.sh`, the default) and `full` (`./check.sh
--full`: the whole verification, run by a local runner or any CI; a plain `./check.sh` lists
those checks as deferred). A check that declares `paths` is not run again while the files
matching them, and its command, are the same as the last time it passed. A command naming a
package selector (of the module `pace`) runs only for the packages changed since it last passed, and
for the whole workspace under `--full`. A check naming a `stack` gets throwaway services
(`stacks.py`). So the cost of a run follows what changed, not the size of the project.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

import check_resources
import check_run
import optional
import stacks as test_stacks
# Callers of this module also take these from here.
from check_inputs import file_digest, input_digest, matches, paths_of  # noqa: F401
from check_run import environment  # noqa: F401

EXCLUDED = {'.git', '.venv', 'venv', 'node_modules', '__pycache__', '.terraform',
            'build', 'dist', 'vendor', '.vendor', '.virtualenvs', '.harness'}
STAGES = ('edit', 'phase', 'delivery', 'full')
CACHE = '.harness/check-cache.json'


def stages_of(check):
    when = check.get('when', ['delivery'])
    if not isinstance(when, list) or not when or any(stage not in STAGES for stage in when):
        raise ValueError('{}: when must be a nonempty array of {}'.format(check.get('id'), ', '.join(STAGES)))
    return when


def project_files(root):
    """Relative paths of the project's own files: what git would track, or a walk without it."""
    try:
        listed = subprocess.run(['git', 'ls-files', '-co', '--exclude-standard', '-z'], cwd=str(root),
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        if listed.returncode == 0:
            names = [name for name in listed.stdout.decode('utf-8', 'replace').split('\0') if name]
            return sorted(name for name in names if not name.startswith('.harness/'))
    except OSError:
        pass
    return sorted(path.relative_to(root).as_posix() for path in source_files(root))


def load_cache(root):
    try:
        data = json.loads((root / CACHE).read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_cache(root, cache):
    save_record(root, CACHE, cache)


def save_changes(root, cache, before):
    """Write what a run changed since `before`, and leave what another run wrote meanwhile."""
    kept = load_cache(root)
    for name in [name for name in {**before, **cache} if cache.get(name) != before.get(name)]:
        kept.pop(name, None)
        kept.update({name: cache[name]} if name in cache else {})
    save_cache(root, kept)


def save_record(root, relative, data):
    """Write a file of `.harness/`, whole or not at all: a run may be stopped at any moment."""
    folder = root / '.harness'
    temporary = root / '{}.{}.tmp'.format(relative, os.getpid())
    try:
        folder.mkdir(exist_ok=True)
        ignore = folder / '.gitignore'
        if not ignore.exists():
            ignore.write_text('*\n!installed.json\n')
        try:
            temporary.write_text(json.dumps(data, indent=1, sort_keys=True) + '\n')
            os.replace(str(temporary), str(root / relative))
        except BaseException:
            if temporary.exists():
                temporary.unlink()
            raise
    except OSError:
        pass


def source_files(root):
    for directory, dirs, names in os.walk(str(root), followlinks=False):
        dirs[:] = sorted(d for d in dirs if d not in EXCLUDED)
        for name in sorted(names):
            path = Path(directory) / name
            if not path.is_symlink():
                yield path


def manifest(root):
    manifest_path = root / '.agents/agentic.json'
    return json.loads(manifest_path.read_text()) if manifest_path.exists() else {}


def declared_checks(root, split=False):
    """The checks the project declares, each to run once; with `split`, as they are written, for the planner."""
    declared = manifest(root).get('quality_checks', [])
    if not isinstance(declared, list):
        raise ValueError('quality_checks must be an array')
    stacks = test_stacks.declared(manifest(root))
    for check in declared:
        if isinstance(check, dict) and 'stack' in check and check['stack'] not in stacks:
            raise ValueError('{}: stack {} is not declared in test_stacks'.format(check.get('id'), check['stack']))
    return declared if split else [check_run.one_part(check) for check in declared]


def refused_plan(root):
    """Why the plan that the project asks for cannot work, also for want of its module; None when it can or there is none."""
    if optional.settings_on(root, 'pace'):
        try:
            optional.gate('pace', 'check_plan').validate(declared_checks(root, split=True))
        except ValueError as error:
            return error
    return None


def run_stacks(root):
    """The throwaway stacks of a run; stops the ones a dead run left first. Close it when the run ends."""
    declared = test_stacks.declared(manifest(root))
    if declared:
        test_stacks.sweep()
    return test_stacks.Stacks(root, declared)


def syntax_check(paths):
    failed = False
    count = 0
    for path in paths:
        if path.suffix == '.py':
            count += 1
            try:
                compile(path.read_bytes(), str(path), 'exec')
            except (SyntaxError, ValueError, OSError) as error:
                failed = True
                print('[FAIL] python-syntax (required): {}: {}'.format(path, error))
    if not failed:
        print('[{}] python-syntax (required): {}'.format('PASS' if count else 'SKIP', '{} files'.format(count) if count else 'no Python sources'))
    return not failed


def discover_checks(root, paths, mode):
    rels = {p.relative_to(root).as_posix() for p in paths}
    checks = []
    if mode in ('all', 'py'):
        pytest_configured = any(name in rels for name in ('pytest.ini', '.pytest.ini'))
        for name in ('pyproject.toml', 'tox.ini', 'setup.cfg'):
            path = root / name
            if path.is_file() and any(marker in path.read_text() for marker in ('[tool.pytest.ini_options]', '[pytest]', '[tool:pytest]')):
                pytest_configured = True
        if pytest_configured:
            venv = root / '.venv' / 'bin' / 'python'
            python = str(venv) if venv.is_file() else sys.executable
            checks.append({'id': 'pytest', 'command': [python, '-m', 'pytest', '-q']})
        else:
            print('[SKIP] pytest (optional): no pytest configuration; framework suites run separately')
    if mode == 'all':
        if any(p.suffix == '.tf' for p in paths):
            checks.extend([
                {'id': 'terraform-format', 'command': ['terraform', 'fmt', '-check', '-recursive']},
                {'id': 'terraform-validate', 'command': ['terraform', 'validate']},
                {'id': 'tflint', 'command': ['tflint', '--recursive'], 'required': False},
            ])
        else:
            print('[SKIP] terraform (optional): no Terraform sources')
        if (root / 'charts').is_dir():
            checks.extend({'id': 'helm-' + p.name, 'command': ['helm', 'lint', str(p)]}
                          for p in sorted((root / 'charts').iterdir()) if p.is_dir())
        else:
            print('[SKIP] helm (optional): no charts directory')
    if mode in ('all', 'go'):
        if 'go.mod' in rels:
            checks.extend({'id': identifier, 'command': command} for identifier, command in (
                ('go-build', ['go', 'build', './...']), ('go-vet', ['go', 'vet', './...']),
                ('go-test', ['go', 'test', './...', '-race', '-count=1'])))
        else:
            print('[SKIP] go (optional): no go.mod')
    if mode in ('all', 'ts'):
        package = root / 'package.json'
        if package.is_file():
            scripts = json.loads(package.read_text()).get('scripts', {})
            for name in ('build', 'test'):
                if name in scripts:
                    command = ['npm', 'run', name]
                    if name == 'test' and any((root / p).exists() for p in ('vitest.config.js', 'vitest.config.ts')):
                        command += ['--', '--run']
                    checks.append({'id': 'npm-' + name, 'command': command})
                else:
                    print('[SKIP] npm-{} (optional): script not declared'.format(name))
        else:
            print('[SKIP] npm (optional): no package.json')
    return checks


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--mode', choices=('all', 'py', 'ts', 'go', 'spec'), default='all')
    parser.add_argument('--fresh', action='store_true', help='run every check, whatever passed before')
    parser.add_argument('--full', action='store_true', help='also run the checks of the full verification')
    parser.add_argument('--group', help='only the checks of this group and those they need (with a plan)')
    parser.add_argument('--log-dir', type=Path, help='keep the whole output of each failed check here')
    args = parser.parse_args(argv)
    root = args.root.resolve()
    if args.mode == 'spec' and args.group is None:
        print('[SKIP] project-checks (optional): --spec-only selected')
        return 0
    refused = refused_plan(root)
    if refused:
        print('[FAIL] check plan: {}'.format(refused), file=sys.stderr)
        return 1
    planned = bool(optional.settings_on(root, 'pace'))
    if args.group is not None and not planned:
        print('[FAIL] group {}: only a project with `check_plan` in .agents/agentic.json has groups'.format(args.group), file=sys.stderr)
        return 1
    if planned and not os.environ.get(check_resources.SESSION):  # one turn of the machine for all its checks, not one for each
        return check_resources.run([sys.executable, os.path.abspath(__file__)] + (sys.argv[1:] if argv is None else argv),
                                   os.environ, delivery=True, supervise=optional.gate('pace', 'check_groups').supervise)
    if args.group is not None:
        passed = optional.gate('pace', 'check_work').group(root, args.group, args.full, args.fresh, args.log_dir)
        return 0 if passed else 1
    paths = list(source_files(root))
    passed = syntax_check(paths) if args.mode in ('all', 'py') else True
    checks = discover_checks(root, paths, args.mode)
    declared = declared_checks(root)
    checks.extend(check for check in declared if 'delivery' in stages_of(check))
    full_only = [check for check in declared if 'full' in stages_of(check) and 'delivery' not in stages_of(check)]
    if args.full:
        checks.extend(full_only)
    seen = set()
    for check in checks + [check for check in declared if check not in checks]:
        identifier = check['id']
        if not isinstance(identifier, str) or not identifier or identifier in seen:
            raise ValueError('check identifiers must be nonempty and unique: {}'.format(identifier))
        seen.add(identifier)
    try:
        os.nice(10)  # a full run must not starve the machine it shares
    except (AttributeError, OSError):
        pass
    cache = {} if args.fresh else load_cache(root)
    files = project_files(root) if not planned and any(check.get('paths') for check in checks) else []
    unscoped = []
    stacks = run_stacks(root)
    try:
        if planned:
            unscoped = [check['id'] for check in checks
                        if check in declared and paths_of(check) is None and check.get('cache') is not False]
            passed = optional.gate('pace', 'check_pace').run(
                root, 'full' if args.full else 'delivery', stacks, cache,
                discovered=[check for check in checks if check not in declared], ready=passed, logs=args.log_dir)
        else:
            for check in checks:
                digest = input_digest(root, check, files)
                if digest is None and check in declared and check.get('cache') is not False:
                    unscoped.append(check['id'])
                result = check_run.run_check(check, root, cache, digest, whole=args.full, stacks=stacks, logs=args.log_dir)
                print('\n'.join(result.lines), flush=True)
                if args.full and not result.succeeded:  # the whole of it fails: a pass of what had changed counts no more
                    check_run.forget(cache, check['id'])
                passed = result.passed and passed
    finally:
        stacks.close()
        if not planned:  # with a plan, each check is written when it ends
            save_cache(root, cache)
    if full_only and not args.full:
        print('[DEFER] in the full verification (./check.sh --full): {}'.format(
            ', '.join(check['id'] for check in full_only)))
    if unscoped:
        print('[NOTE] always run, because they declare no `paths`: {}'.format(', '.join(unscoped)))
    return 0 if passed else 1


def _stop(signum, _frame):
    sys.exit(128 + signum)


if __name__ == '__main__':
    import signal
    for name in ('SIGTERM', 'SIGHUP'):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), _stop)  # so the stacks of the run are stopped
    try:
        sys.exit(main())
    except (ValueError, KeyError, TypeError, OSError) as error:
        print('[FAIL] project-checks (required): {}'.format(error), file=sys.stderr)
        sys.exit(1)
