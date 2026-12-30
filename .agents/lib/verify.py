"""The full verification of a commit on this machine, without a hosted service. Standard library only.

    verify [REV]            run `./check.sh --full` for REV (default HEAD) and record the result
    verify --queue [REV]    add REV to the queue and return at once (a git hook can call it)
    verify --start          drain the queue in the background, unless a drain of this
                            repository is running (with --queue: after queuing)
    verify --drain          verify the queued commits not yet verified, oldest first, skipping a
                            commit that another queued commit contains
    verify --status [REV]   the recorded result of REV (exit 0 pass, 1 fail, 3 not verified)
    verify --install-hooks  queue every commit and merge and start the drain (git hooks)

One verification place per repository, shared by all its worktrees, outside them
(`HARNESS_VERIFY_DIR`, default `~/.cache/harness-verify/<project>-<hash>`): the tree the commit
is checked out in, whose build output (`target/`, `node_modules/`) is reused by the next
run and never shared with a working tree; the queue; the results by commit; the logs. Files git
ignores but the harness needs are copied in from the worktree that queued the commit. The run takes the `verify` pool, one at a time for the
user across projects, at background priority: it yields to interactive work and delivery checks. Git's location variables that a hook receives are never passed on. The hooks start
the drain; a scheduler may still call `--drain`. With
`"verification": {"require_full_before_done": true}` in the manifest, a feature reaches `done`
only when HEAD, or a commit with the same tree, passed.
"""
import argparse
import contextlib
import datetime
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import uuid

import check_resources
import events
from git_state import (GIT_LOCATION, OBJECT_ID, VERIFICATION_MARK as MARKER, in_verification_tree as in_tree,
                       process_start, repository, verification_place)
import safe_fs

try:
    import fcntl
except ImportError:  # POSIX harnesses use advisory locks.
    fcntl = None

RESULTS = 'verified.json'
QUEUE = 'queue.json'
KEPT = ('target/', 'node_modules/', '.harness/', '.venv/')
HARNESS_PATHS = ('.agents', '.githooks', 'hooks', 'check.sh', 'AGENTS.md', 'DESIGN.md', 'specs', 'steering',
                 'progress', 'feature_list.json', 'docs')
NEVER = {'.git', 'target', 'node_modules', '.harness', '.venv', '__pycache__'}
TAIL = 40


def clean_env(**extra):
    """The environment without git's location variables, which a hook receives and which would
    point every git command, in any directory, at the repository that ran the hook."""
    env = {key: value for key, value in os.environ.items() if key not in GIT_LOCATION}
    env.update(extra)
    return env


def _git(directory, *args, check=True):
    result = subprocess.run(['git'] + list(args), cwd=str(directory), env=clean_env(), stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, universal_newlines=True)
    if check and result.returncode:
        raise ValueError('git {}: {}'.format(' '.join(args), result.stderr.strip()))
    return result


HOOK_LINE = '[ -x ./.agents/bootstrap.sh ] && ./.agents/bootstrap.sh verify --queue --start >/dev/null 2>&1 || true'
OLD_HOOK_LINES = ('[ -x ./.agents/bootstrap.sh ] && ./.agents/bootstrap.sh verify --queue >/dev/null 2>&1 || true',)
HOOKS = ('post-commit', 'post-merge')


def commit_of(root, rev):
    """The commit of a branch, here or remote, before that of a tag with its name, which Git would take."""
    names = [rev] if OBJECT_ID.match(rev) else ['refs/heads/' + rev, 'refs/remotes/' + rev, rev]
    found = (_git(root, 'rev-parse', '--verify', '-q', name + '^{commit}', check=False).stdout.strip() for name in names)
    return next(filter(None, found), '')


def tree_of(root, commit):
    return _git(root, 'rev-parse', '--verify', '-q', commit + '^{tree}', check=False).stdout.strip()


def home(root):
    configured = os.environ.get('HARNESS_VERIFY_DIR')
    return Path(configured).expanduser().resolve() if configured else verification_place(root)


def _read(path, default):
    try:
        data = json.loads(Path(path).read_text())
        return data if isinstance(data, type(default)) else default
    except (OSError, ValueError):
        return default


@contextlib.contextmanager
def _locked(place, name, wait=True):
    """An advisory lock on `place/name`; yields False at once when `wait` is false and it is held."""
    if fcntl is None:
        raise OSError('the verification place requires POSIX file locking')
    place.mkdir(parents=True, exist_ok=True)
    with (place / name).open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
        except BlockingIOError:
            yield False
            return
        try:
            yield True
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


def _update(root, name, change, default):
    """Replace the state file `name` with `change(current)`, under its lock."""
    place = home(root)
    with _locked(place, 'state.lock'):
        data = change(_read(place / name, default))
        safe_fs.write_text(place, name, json.dumps(data, indent=1, sort_keys=True) + '\n')
        return data


def results(root):
    return _read(home(root) / RESULTS, {})


def queued(root):
    return [item for item in _read(home(root) / QUEUE, [])
            if isinstance(item, dict) and isinstance(item.get('commit'), str)]


def harness_files(root):
    """Files that git ignores and the harness needs, relative to the working tree."""
    root = Path(root)
    listed = _git(root, 'ls-files', '--others', '--ignored', '--exclude-standard', '--directory', '-z').stdout
    found = []
    for entry in sorted(name for name in listed.split('\0') if name):
        if entry.split('/', 1)[0].rstrip('/') not in HARNESS_PATHS:
            continue
        path = root / entry
        if path.is_symlink():
            continue
        if path.is_file():
            found.append(entry)
            continue
        for directory, dirs, names in os.walk(str(path)):
            dirs[:] = sorted(d for d in dirs if d not in NEVER and not (Path(directory) / d).is_symlink())
            for name in sorted(names):
                full = Path(directory) / name
                if full.is_file() and not full.is_symlink():
                    found.append(str(full.relative_to(root)))
    return found


def prepare(root, commit, tree):
    """`tree` at `commit`, clean but for the kept build output, with the harness copied in."""
    root, tree = Path(root).resolve(), Path(tree).resolve()
    if tree == root or root in tree.parents or tree in root.parents:
        raise ValueError('the verification tree must be outside the repository: {}'.format(tree))
    _git(root, 'worktree', 'prune', check=False)
    known = _git(tree, 'rev-parse', '--show-toplevel', check=False) if tree.is_dir() else None
    if known is None or known.returncode or Path(known.stdout.strip()).resolve() != tree.resolve():
        if tree.exists() and any(tree.iterdir()):
            raise ValueError('{} exists and is not a verification tree; remove it or set HARNESS_VERIFY_DIR'.format(tree))
        tree.parent.mkdir(parents=True, exist_ok=True)
        _git(root, 'worktree', 'add', '--detach', '--force', str(tree), commit)
    else:
        _git(tree, 'checkout', '--detach', '--force', commit)
        _git(tree, 'clean', '-ffdxq', *[part for kept in KEPT for part in ('-e', kept)])
    copied = 0
    for relative in harness_files(root):
        destination = tree / relative
        if destination.exists() and _git(tree, 'ls-files', '--error-unmatch', relative, check=False).returncode == 0:
            continue
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(str(root / relative), str(destination))
        copied += 1
    (tree / MARKER).parent.mkdir(parents=True, exist_ok=True)
    (tree / '.harness' / '.gitignore').write_text('*\n')
    (tree / MARKER).write_text('a verification tree: its hooks do not queue\n')
    return copied


@contextlib.contextmanager
def holding(root):
    """The verification tree, to one at a time: a run, or an integration around it."""
    if fcntl is None:
        raise OSError('the verification tree requires POSIX file locking')
    place = home(root)
    place.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + int(os.environ.get('HARNESS_VERIFY_WAIT_SECONDS', '7200'))
    with (place / 'tree.lock').open('a') as lock:
        while True:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise OSError('the verification tree is busy: {}'.format(place))
                time.sleep(1)
        try:
            yield place
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


def run(root, rev='HEAD', fresh=False, out=sys.stdout):
    with holding(root):
        return run_held(root, rev, fresh, out)


def run_held(root, rev='HEAD', fresh=False, out=sys.stdout, zones=None):
    """`run` for a caller that holds the verification tree.
    `zones`: only the suites of what changed since that commit; its result is `zones`, never a pass."""
    root = Path(root).resolve()
    commit = commit_of(root, rev)
    if not commit:
        raise ValueError('not a commit: {}'.format(rev))
    told, started, code = {'run': uuid.uuid4().hex[:12], 'commit': commit}, time.monotonic(), None
    events.emit(root, 'verification started', log=dict(told, pid=os.getpid(), since=process_start(os.getpid())))
    try:
        code = _run_commit(root, commit, fresh, out, zones)
        return code
    finally:  # also when it raises or is interrupted: then nobody knows how the commit is
        events.emit(root, 'verification finished', log=dict(
            told, result={None: 'unknown', 0: 'unknown' if zones else 'pass'}.get(code, 'fail'), seconds=round(time.monotonic() - started, 1)))


def _run_commit(root, commit, fresh, out, zones):
    place = home(root)
    tree, logs = place / 'tree', place / 'logs'
    copied = prepare(root, commit, tree)
    logs.mkdir(parents=True, exist_ok=True)
    log, outputs = logs / '{}.log'.format(commit), logs / commit
    shutil.rmtree(str(outputs), ignore_errors=True)
    env = clean_env(HARNESS_CHECK_POOL='verify', HARNESS_CHECK_BACKGROUND='1',
                    HARNESS_CHECK_LOG_DIR=str(outputs), CARGO_TARGET_DIR=str(tree / 'target'))
    env.setdefault('HARNESS_CHECK_WAIT_SECONDS', str(check_resources.WAIT_LIMITS['verify']))
    for name in ('HARNESS_CHECK_SESSION', 'SMFF_ZONES', 'SMFF_ZONES_FROM'):
        env.pop(name, None)
    if zones:
        env.update(SMFF_ZONES=zones, SMFF_ZONES_FROM=str(root))
    if not (tree / 'check.sh').is_file():
        raise ValueError('no check.sh to run: {} has neither it in git nor among its harness files'.format(root))
    command = ['./check.sh', '--full', '--quiet'] + (['--fresh'] if fresh else [])
    started = datetime.datetime.now(datetime.timezone.utc)
    print('[INFO] full verification of {} in {} ({} harness files copied)'.format(commit[:12], tree, copied),
          file=out, flush=True)
    with log.open('w') as handle:
        code = subprocess.run(command, cwd=str(tree), env=env, stdout=handle, stderr=subprocess.STDOUT).returncode
    finished = datetime.datetime.now(datetime.timezone.utc)
    record = {'result': 'fail' if code else 'zones' if zones else 'pass', 'exit': code, 'log': str(log),
              'tree': tree_of(root, commit),
              'started': started.isoformat(timespec='seconds'),
              'finished': finished.isoformat(timespec='seconds')}
    _update(root, RESULTS, lambda data: dict(data, **{commit: record}), {})
    seconds = int((finished - started).total_seconds())
    print('[{}] {} verification of {}: exit {} in {} s, log {}'.format(
        'PASS' if code == 0 else 'FAIL', 'zones' if zones else 'full', commit[:12], code, seconds, log), file=out, flush=True)
    if code:
        lines = log.read_text(errors='replace').splitlines()
        print('\n'.join(lines[-TAIL:]), file=out)
        for kept in sorted(outputs.glob('*.log')) if outputs.is_dir() else []:
            print('[INFO] whole output of a failed check: {}'.format(kept), file=out)
    return code


def _without(commits):
    return lambda items: [item for item in items if isinstance(item, dict) and item.get('commit') not in commits]


def queue(root, rev='HEAD'):
    root = Path(root).resolve()
    commit = commit_of(root, rev)
    if not commit:
        raise ValueError('not a commit: {}'.format(rev))

    def add(items):
        if any(isinstance(item, dict) and item.get('commit') == commit for item in items):
            return items
        return items + [{'commit': commit, 'root': str(root)}]
    _update(root, QUEUE, add, [])
    return commit


def _pending(root):
    done = results(root)
    return [item for item in queued(root) if item['commit'] not in done]


def _drain_held(root, out):
    worst = 0
    while True:
        pending = _pending(root)
        commits = [item['commit'] for item in pending]
        contained = [commit for commit in commits if any(
            other != commit and _git(root, 'merge-base', '--is-ancestor', commit, other, check=False).returncode == 0
            for other in commits)]
        if contained:
            for commit in contained:
                print('[SKIP] {} is contained in a later queued commit'.format(commit[:12]), file=out)
            _update(root, QUEUE, _without(set(contained)), [])
            continue
        if not pending:
            _update(root, QUEUE, _without(set(results(root))), [])
            return worst
        item = pending[0]
        where = Path(item.get('root') or root)
        if not (where / 'check.sh').is_file():
            where = root if (root / 'check.sh').is_file() else repository(root)
        try:
            code = run(where, item['commit'], out=out)
        except (ValueError, OSError) as error:
            print('[FAIL] full verification of {}: {}'.format(item['commit'][:12], error), file=out, flush=True)
            code = 2
        finally:
            _update(root, QUEUE, _without({item['commit']}), [])
        worst = worst or code


def drain(root, out=sys.stdout):
    """Verify the queue until it is empty; return at once when another drain of the repository runs.
    A commit queued while the lock is released is seen by the check that follows the release."""
    root = Path(root).resolve()
    if in_tree(root):
        print('[SKIP] a verification tree does not drain', file=out)
        return 0
    worst = 0
    while True:
        with _locked(home(root), 'drain.lock', wait=False) as mine:
            if not mine:
                print('[SKIP] a drain of this repository is already running', file=out)
                return worst
            worst = _drain_held(root, out) or worst
        if not _pending(root):
            return worst


def start(root):
    """A drain in the background, in a session of its own: the caller (a git hook) returns at once.
    Its output goes to `drain.log` of the verification place."""
    root = Path(root).resolve()
    place = home(root)
    place.mkdir(parents=True, exist_ok=True)
    with (place / 'drain.log').open('a') as log:
        subprocess.Popen([sys.executable, str(Path(__file__).resolve()), '--root', str(root), '--drain'],
                         cwd=str(root), env=clean_env(), stdin=subprocess.DEVNULL, stdout=log,
                         stderr=subprocess.STDOUT, start_new_session=True, close_fds=True)


def status(root, rev='HEAD', out=sys.stdout):
    root = Path(root).resolve()
    commit = commit_of(root, rev)
    record = results(root).get(commit) if commit else None
    if record is None or record['result'] == 'zones':
        print('[NONE] {} has no full verification'.format(commit[:12] if commit else rev), file=out)
        return 3
    print('[{}] {} verified {}: log {}'.format('PASS' if record['result'] == 'pass' else 'FAIL', commit[:12],
                                               record.get('finished', '?'), record.get('log', '?')), file=out)
    return 0 if record['result'] == 'pass' else 1


def passed(root, rev='HEAD'):
    """(True, why) when REV, or a commit with its tree, passed the full verification."""
    root = Path(root).resolve()
    commit = commit_of(root, rev)
    if not commit:
        return False, 'not a commit: {}'.format(rev)
    tree = tree_of(root, commit)
    for verified, record in results(root).items():
        if record.get('result') == 'pass' and (verified == commit or record.get('tree') == tree):
            return True, 'full verification passed for {}'.format(verified[:12])
    return False, ('the full verification of {} has not passed: run ./.agents/bootstrap.sh verify '
                   '(or queue it and drain the queue)'.format(commit[:12]))


def install_hooks(root):
    """Add the queue line to the hooks, wherever git keeps them, in the place of an earlier one."""
    root = Path(root).resolve()
    folder = Path(_git(root, 'rev-parse', '--git-path', 'hooks').stdout.strip())
    folder = folder if folder.is_absolute() else root / folder
    folder.mkdir(parents=True, exist_ok=True)
    changed = []
    for name in HOOKS:
        hook = folder / name
        text = hook.read_text() if hook.exists() else '#!/bin/sh\n'
        lines = [line for line in text.splitlines() if line not in OLD_HOOK_LINES]
        if HOOK_LINE not in lines:
            lines.append(HOOK_LINE)
        updated = '\n'.join(lines) + '\n'
        if updated != text:
            hook.write_text(updated)
            changed.append(name)
        hook.chmod(hook.stat().st_mode | 0o111)
    return changed


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--root', default='.')
    parser.add_argument('rev', nargs='?', default='HEAD')
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--queue', action='store_true')
    action.add_argument('--drain', action='store_true')
    action.add_argument('--status', action='store_true')
    action.add_argument('--install-hooks', action='store_true')
    parser.add_argument('--start', action='store_true', help='drain the queue in the background')
    parser.add_argument('--fresh', action='store_true', help='ignore what passed before in the verification tree')
    args = parser.parse_args(argv)
    try:
        if (args.queue or args.start) and in_tree(args.root):
            print('[SKIP] a verification tree does not queue')
            return 0
        if args.start and (args.drain or args.status or args.install_hooks):
            parser.error('--start goes alone or with --queue')
        if args.queue:
            print('[QUEUED] {}'.format(queue(args.root, args.rev)[:12]))
        if args.start:
            start(args.root)
            print('[STARTED] the drain runs in the background; log {}'.format(home(args.root) / 'drain.log'))
        if args.queue or args.start:
            return 0
        if args.drain:
            return drain(args.root)
        if args.status:
            return status(args.root, args.rev)
        if args.install_hooks:
            changed = install_hooks(args.root)
            print('[OK] verify hooks: {}'.format(', '.join(changed) if changed else 'already installed'))
            return 0
        return run(args.root, args.rev, args.fresh)
    except (ValueError, OSError) as error:
        print('[FAIL] verify: {}'.format(error), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
