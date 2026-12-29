"""FEAT-024 R4. Run both controls, then one invisible input per fresh copy. See twins/README.md."""
import argparse
import json
from contextlib import contextmanager
import os
from pathlib import Path
import shutil
import stat
import sys
import tempfile
import time

from twins import Failure, machine, observe, projects

FAULTS = ('file', 'folder', 'oversize', 'fifo')
LIMIT = 8_000_000


def relative(name, *, subtree=False):
    """Ordinary names are in the checkout. @/ names start at the world, never at the OS root."""
    if not isinstance(name, str) or not name.strip() or '\0' in name:
        raise Failure('expected a relative file name')
    plain = name.removesuffix('/') if subtree else name
    path = plain.removeprefix('@/') if plain.startswith('@/') else 'project/' + plain
    if (plain in ('', '.', '@') or plain.startswith(('/', '@/project/')) or path in ('', '.', 'project')
            or Path(path).is_absolute() or '..' in Path(path).parts or Path(path).as_posix() != path):
        raise Failure(f'invalid relative file {name!r}')
    return path


def label(path):
    return path.removeprefix('project/') if path.startswith('project/') else '@/' + path


def reasons(case, key):
    names = case.get(key, {})
    if not isinstance(names, dict):
        raise Failure(f'{key} needs a map of paths to reasons')
    for name, why in names.items():
        relative(name, subtree=key == 'writes')
        if key == 'may_unsee':
            if not isinstance(why, dict) or not why or why.keys() - set(FAULTS):
                raise Failure(f'may_unsee: {name} needs a map of faults to reasons')
            reasons_for_path = why.values()
        else:
            reasons_for_path = [why]
        if any(not isinstance(reason, str) or not reason.strip() for reason in reasons_for_path):
            raise Failure(f'{key}: {name} needs a reason')
    return names


def unprivileged():
    if os.getuid() == 0 or os.geteuid() == 0:
        raise Failure('unseen refuses to run as root: permission faults would be invisible')


def validate(cases):
    """The same cases as twins. A broken or hostile case need not be a failing gate."""
    if not isinstance(cases, list) or not cases:
        raise Failure('need failing and passing cases')
    outcomes, deciding, excused = set(), set(), set()
    for case in cases:
        if not isinstance(case, dict) or not isinstance(case.get('project'), (str, Path)):
            raise Failure('each case needs a project')
        expected = case.get('expected_exit', {'code': 0})
        code = expected.get('code') if isinstance(expected, dict) else None
        if type(code) is not int or not 0 <= code <= 255:
            raise Failure('invalid expected exit')
        outcomes.add(bool(code))
        observe.overrides(case)
        reasons(case, 'writes')
        allowed = reasons(case, 'may_unsee')
        excused.update(allowed)
        if code:
            if allowed:
                raise Failure('only passing cases may name may_unsee files')
            try:
                relative(case.get('decides'))
            except Failure as error:
                raise Failure(f'{case["project"]}: failing case needs decides, a relative file') from error
            deciding.add(case['decides'])
        elif 'decides' in case:
            raise Failure(f'{case["project"]}: decides needs a failing expected_exit')
    if outcomes != {True, False}:
        raise Failure('need failing and passing cases')
    if deciding & excused:
        raise Failure(f'may_unsee cannot excuse a file another case decides on: {sorted(deciding & excused)}')


def entries(root, *, private=True):
    """Never cross a link, silently skip a directory error or open a FIFO."""
    for entry in sorted(root.iterdir()):
        info = entry.lstat()
        yield entry, info
        if stat.S_ISDIR(info.st_mode):
            if private:
                with observe.readable(entry, stat.S_IMODE(info.st_mode)):
                    yield from entries(entry)
            else:
                yield from entries(entry, private=False)


def prepare(seed, case):
    name = case['project']
    if isinstance(name, Path):
        # A caller's own small project, never a link into another worktree or installation.
        if name.is_symlink() or (name / '.git').is_file() or any(
                stat.S_ISLNK(info.st_mode) for _, info in entries(name, private=False)):
            raise Failure(f'{name}: give a self-contained tree without links')
        projects.prepare(seed, 'empty')
        shutil.copytree(name, seed / 'project', dirs_exist_ok=True, copy_function=observe.copy_item)
    else:
        projects.prepare(seed, name)
    files = [label(p.relative_to(seed).as_posix()) for p, info in entries(seed) if stat.S_ISREG(info.st_mode)]
    first = case.get('decides')
    if first and first not in files:
        raise Failure(f'{name}: decides is not a regular project file or world input: {first}')
    missing = case.get('may_unsee', {}).keys() - set(files)
    if missing:
        raise Failure(f'{name}: stale may_unsee: {sorted(missing)}')
    if not files:
        raise Failure(f'{name}: no regular files to challenge')
    if first:
        files.remove(first)
        files.insert(0, first)
    return files


@contextmanager
def copy(seed):
    with tempfile.TemporaryDirectory(dir=seed.parent) as folder:
        world = Path(folder) / 'case'
        observe.copy(seed, world)
        yield world


def run(world, command, case, timeout):
    argv = [str(world / 'project') if arg == '{project}' else arg for arg in (*command, *case.get('args', []))]
    data = case.get('stdin', '').encode('utf-8', 'surrogateescape')
    try:
        _, code, _, error = observe.run(world, argv, data, timeout, case=case)
    except OSError as exc:
        raise Failure(f'could not start gate: {exc}') from exc
    if code in (126, 127):
        raise Failure(f'could not start gate: {error[:250]!r}')
    return code, error


def records(path, info):
    if path.name not in {'check-cache.json', 'verified.json', 'checks.json'}:
        return None
    if stat.S_ISREG(info.st_mode) and info.st_size <= LIMIT:
        try:
            content = json.loads(path.read_bytes())
            if isinstance(content, dict):
                return content
        except (ValueError, OSError, RecursionError):
            pass
    return None


def state(world, denied=None):
    result = {}
    for path, info in entries(world):
        if stat.S_ISDIR(info.st_mode):
            continue
        result[path.relative_to(world).as_posix()] = (
            info.st_ino, info.st_mode, info.st_size, info.st_mtime_ns,
            None if path == denied else info.st_ctime_ns, records(path, info))
    return result


def permits(path, before, after, passed, writes):
    """A failed check can discard a cached pass, or log a failed verification. It cannot grant one."""
    if not any(path == relative(name, subtree=True) or
               name.endswith('/') and path.startswith(relative(name, subtree=True) + '/') for name in writes):
        return False
    if passed:
        return True
    file = Path(path)
    if file.name == 'feature_list.json' or '/progress/proofs/' in '/' + path:
        return False
    if '.git' in file.parts:
        if file.name == 'packed-refs' or 'refs' in file.parts:
            return False
        # A fresh detached verification checkout creates its own registration.
        # Its creation cannot authorize changing any existing checkout's HEAD.
        if file.name == 'HEAD' and file.parent.name != 'logs':
            return (path.endswith('/.git/worktrees/tree/HEAD') and path not in before
                    and 'verify/tree/.git' not in before and 'verify/tree/.git' in after)
    if file.name not in {'check-cache.json', 'checks.json', 'verified.json'}:
        return True
    if path not in after:
        return True
    previous = before[path][-1] if path in before else None
    now = after[path][-1]
    if now is None:
        return False
    for key, value in now.items():
        # JSON true and 1 compare equal in Python, but only true grants a full run.
        if (previous is not None and key in previous
                and json.dumps(previous[key], sort_keys=True) == json.dumps(value, sort_keys=True)):
            continue
        if file.name != 'verified.json' or not isinstance(value, dict) or value.get('result') != 'fail':
            return False
    return True


def unchanged(before, after, case, passed):
    changed = sorted(k for k in before.keys() | after.keys() if before.get(k) != after.get(k)
                     and not permits(k, before, after, passed, case.get('writes', {})))
    if changed:
        raise Failure(f'wrote state: {changed[:5]}')


def control(seed, case, command, timeout, holder):
    with copy(seed) as world, machine.held(world, case['project'], holder):
        expected = case.get('expected_exit', {}).get('code', 0)
        before = state(world)
        code, err = run(world, command, case, timeout)
        if code != expected:
            raise Failure(f'{case["project"]}: control expected exit {expected}, got {code}: {err[:250]!r}')
        # A successful control can legitimately advance the feature and record a proof.
        if expected:
            unchanged(before, state(world), case, False)


def plant(target, how, limit):
    if how in ('file', 'folder'):
        return target if how == 'file' else target.parent
    mode = stat.S_IMODE(target.stat().st_mode)
    target.unlink()
    if how == 'fifo':
        os.mkfifo(target)
    else:
        with target.open('wb') as stream:
            stream.truncate(limit + 1)
    target.chmod(mode)
    return None


# Popen must enter the checkout before it loses search permission. Record the time
# of the harness's chmod so even a chmod followed by a second denial is visible.
DENY_CWD = """
import os, shutil, sys
program = shutil.which(sys.argv[2], path=os.environ['PATH'])
if program is None:
    print('cannot find executable', sys.argv[2], file=sys.stderr)
    sys.exit(126)
with open(sys.argv[1], 'x') as stamp:
    folder = os.open('.', os.O_RDONLY)
    os.fchmod(folder, 0)
    stamp.write(str(os.fstat(folder).st_ctime_ns))
    os.close(folder)
try:
    os.execv(program, sys.argv[2:])
except OSError as error:
    print(error, file=sys.stderr)
    sys.exit(126)
"""


@contextmanager
def restricted(root, denied, command):
    if denied is None:
        yield command
        return
    descriptor = os.open(denied, os.O_RDONLY)
    original = stat.S_IMODE(os.fstat(descriptor).st_mode)
    try:
        if denied == root:
            stamp = root.parent.parent / 'denied-at'
            command = [sys.executable, '-B', '-c', DENY_CWD, stamp, *command]
        else:
            os.fchmod(descriptor, 0)
            changed_at = os.fstat(descriptor).st_ctime_ns
        yield command
        if denied == root:
            changed_at = int(stamp.read_text())
        current = os.fstat(descriptor)
        if stat.S_IMODE(current.st_mode) != 0 or current.st_ctime_ns != changed_at:
            raise Failure('permission denial was not preserved')
    finally:
        os.fchmod(descriptor, original)
        os.close(descriptor)


def challenge(world, name, how, case, command, timeout, limit, holder='python'):
    target = relative(name)
    # macOS rejects flock on a FIFO. If the lock itself is replaced, keep the
    # original inode locked through the substitution and the entire invocation.
    replace_held = sys.platform == 'darwin' and how == 'fifo' and target == machine.LOCKS.get(case['project'])
    if not replace_held:
        denied = plant(world / target, how, limit)
    with machine.held(world, case['project'], holder):
        if replace_held:
            denied = plant(world / target, how, limit)
        before = state(world, denied)
        with restricted(world / 'project', denied, command) as argv:
            code, _ = run(world, argv, case, timeout)
        allowed = how in case.get('may_unsee', {}).get(name, {})
        unchanged(before, state(world, denied), case, allowed and code == 0)
        if code == 0 and not allowed:
            raise Failure('gate passed')
        return code == 0


def check(command, cases, *, limit=LIMIT, timeout=5, holder='python'):
    """One control per case. Return the number of faults, including every world file on both sides."""
    unprivileged()
    if not command or isinstance(command, str) or type(limit) is not int or limit < 1 or not 0 < timeout < float('inf'):
        raise Failure('give a command argv, a positive byte limit and a finite positive timeout')
    validate(cases)
    count = 0
    with tempfile.TemporaryDirectory(prefix='unseen ') as folder:
        plans = []
        for i, case in enumerate(cases):
            seed = Path(folder).resolve() / str(i)
            plans.append((case, seed, prepare(seed, case)))
        for case, seed, _ in plans:
            control(seed, case, command, timeout, holder)
        for case, seed, files in sorted(plans, key=lambda row: 'decides' not in row[0]):
            unused = {(name, how) for name, faults in case.get('may_unsee', {}).items() for how in faults}
            for name in files:
                for how in FAULTS:
                    try:
                        with copy(seed) as world:
                            if challenge(world, name, how, case, command, timeout, limit, holder):
                                unused.discard((name, how))
                    except (Failure, OSError) as exc:
                        raise Failure(f'{case.get("name", case["project"])} / {name} / {how}: {exc}') from exc
                    count += 1
            if unused:
                raise Failure(f'{case["project"]}: stale may_unsee: {sorted(unused)}')
    return count


def main():
    unprivileged()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fail', nargs=2, metavar=('PROJECT', 'DECIDES'), action='append', required=True)
    parser.add_argument('--pass', dest='passing', action='append', required=True)
    parser.add_argument('--exit', type=int, default=1)
    parser.add_argument('--holder', choices=['python', 'rust'], default='python')
    parser.add_argument('--may-unsee', action='append', nargs=3, metavar=('PATH', 'FAULT', 'REASON'))
    parser.add_argument('--write', action='append', nargs=2, metavar=('PATH', 'REASON'))
    parser.add_argument('--limit', type=int, default=LIMIT)
    parser.add_argument('--timeout', type=float, default=5)
    parser.add_argument('command', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ['--'] else args.command
    def fixture(name):
        return name if name in projects.PROJECTS else Path(name)

    cases = [dict(project=fixture(p), decides=f, expected_exit=dict(code=args.exit)) for p, f in args.fail]
    allowed = {}
    for path, how, reason in args.may_unsee or []:
        faults = allowed.setdefault(path, {})
        if how in faults:
            raise Failure(f'duplicate may_unsee: {path} / {how}')
        faults[how] = reason
    cases += [dict(project=fixture(p), may_unsee=allowed) for p in args.passing]
    for case in cases:
        case['writes'] = dict(args.write or [])
    start = time.monotonic()
    count = check(command, cases, limit=args.limit, timeout=args.timeout, holder=args.holder)
    print(f'{len(cases)} controls, {count} mutations in {time.monotonic() - start:.2f}s')


if __name__ == '__main__':
    try:
        main()
    except (Failure, OSError, ValueError) as error:
        sys.exit(f'unseen: {error}')
