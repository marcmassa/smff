"""One private world per command. Never ask a possibly hostile checkout to describe itself."""
from contextlib import contextmanager
import functools
import os
import re
from pathlib import Path
import shutil
import signal
import stat
import subprocess
import sys
import tempfile


class Failure(AssertionError):
    """The pair cannot be used as evidence for a switch."""


@functools.lru_cache(maxsize=4)
def tool_path(path):
    # Apple's git launcher writes a path-dependent xcrun_db into TMPDIR. Resolve the
    # selected executable once outside the copies so every file in them still counts.
    if sys.platform != 'darwin' or shutil.which('git', path=path) != '/usr/bin/git':
        return path
    with tempfile.TemporaryDirectory() as folder:
        world = Path(folder).resolve()
        (world / 'project').mkdir()
        env = dict(PATH=path, HOME=str(world), TMPDIR=str(world))
        _, code, out, err = run(world, ['/usr/bin/xcrun', '--find', 'git'], env=env)
        git = Path(os.fsdecode(out.rstrip(b'\n')))
        if code or not git.is_absolute() or not git.is_file():
            raise Failure(f'cannot locate Apple Git: {err!r}')
    dirs = path.split(os.pathsep)
    dirs.insert(dirs.index('/usr/bin'), str(git.parent))
    return os.pathsep.join(dirs)


def environment(world):
    # Keep the project's own Git configuration (including filters), never the caller's.
    return dict(PATH=tool_path(os.environ['PATH']), HOME=str(world / 'home'), TMPDIR=str(world / 'tmp'),
                LC_ALL='C', TZ='UTC', PYTHONDONTWRITEBYTECODE='1', PYTHONUTF8='1',
                GIT_CONFIG_NOSYSTEM='1', GIT_ATTR_NOSYSTEM='1', GIT_TERMINAL_PROMPT='0',
                HARNESS_VERIFY_DIR=str(world / 'verify'),
                GIT_ALLOW_PROTOCOL='file', GIT_CEILING_DIRECTORIES=str(world),
                GIT_AUTHOR_NAME='A', GIT_COMMITTER_NAME='A', GIT_AUTHOR_EMAIL='a@example.invalid',
                GIT_COMMITTER_EMAIL='a@example.invalid', GIT_AUTHOR_DATE='1766318400 +0000',
                GIT_COMMITTER_DATE='1766318400 +0000')


def overrides(case):
    values = case.get('env', {})
    if not isinstance(values, dict) or any(
            not isinstance(k, str) or not re.fullmatch('HARNESS_[A-Z0-9_]+|SMFF_ORDER', k)
            or k == 'HARNESS_VERIFY_DIR' or not isinstance(v, str) or '\0' in v for k, v in values.items()):
        raise Failure('invalid case env or attempt to redirect the private verification directory')
    return values


def run(world, argv, data=b'', timeout=5, *, case=None, env=None):
    """Bound the whole group, even after its leader exits with both pipes closed."""
    case = case or {}
    settings = environment(world) if env is None else env.copy()
    settings.update({key: case[key] for key in ('LC_ALL', 'TZ') if key in case})
    settings.update(overrides(case))
    if case.get('project') == 'turn-held':
        settings.setdefault('HARNESS_CHECK_WAIT_SECONDS', '1')
    if case.get('project') == 'tree-held':
        settings.setdefault('HARNESS_VERIFY_WAIT_SECONDS', '1')
    if case.get('project') == 'lock-held' and timeout == 5:
        timeout = 35  # safe_fs.workflow_lock uses a fixed 30 seconds, with no environment override.
    settings['PWD'] = str(world / 'project')
    with subprocess.Popen(argv, cwd=world / 'project', env=settings, start_new_session=True,
                          umask=int(case.get('umask', '022'), 8), stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE) as child:
        try:
            out, err = child.communicate(data, timeout=timeout)
        except subprocess.TimeoutExpired:
            if child.poll() is not None:
                raise Failure(f'{argv[0]} left a process holding a pipe after {timeout}s') from None
            raise Failure(f'{argv[0]} timed out after {timeout}s') from None
        finally:
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                left = False
            except PermissionError:
                # macOS returns EPERM for zombie-only groups. Never abandon a live child.
                left = child.poll() is None
                if left:
                    child.kill()
                    print('[WARN] group signal denied, only the child could be stopped', file=sys.stderr)
            else:
                left = True
            child.wait(timeout=2)
        if left:
            raise Failure(f'{argv[0]} left a process in group {child.pid}')
        if child.returncode < 0:
            raise Failure(f'{argv[0]} died by signal {-child.returncode}')
        return child.pid, child.returncode, out, err


def copy_item(src, dst):
    if stat.S_ISFIFO(os.lstat(src).st_mode):
        os.mkfifo(dst)
        shutil.copystat(src, dst)
    else:
        shutil.copy2(src, dst)


@contextmanager
def readable(path, mode):
    """Only between commands. Record the original mode and still inspect every descendant."""
    if mode & 0o500 == 0o500:
        yield
        return
    path.chmod(mode | 0o500)
    try:
        yield
    finally:
        path.chmod(mode)


def copy(seed, world):
    locked = seed / 'project/locked'
    if locked.is_dir() and not locked.is_symlink():
        mode = stat.S_IMODE(locked.stat().st_mode)
        with readable(locked, mode):
            shutil.copytree(seed, world, symlinks=True, copy_function=copy_item)
        (world / 'project/locked').chmod(mode)
    else:
        shutil.copytree(seed, world, symlinks=True, copy_function=copy_item)


def snapshot(world):
    """Bytes for file bodies and links. Keep topology, not the inode numbers themselves."""
    seen, fields = {}, {}

    def visit(path):
        name = path.relative_to(world).as_posix()
        info = path.lstat()
        mode = info.st_mode
        # A link has no mode of its own: Linux says 0777, and macOS what the umask left.
        fields['mode:' + name] = '0777' if stat.S_ISLNK(mode) else format(stat.S_IMODE(mode), '04o')
        if not stat.S_ISDIR(mode) and info.st_nlink > 1:
            fields['hardlink:' + name] = seen.setdefault((info.st_dev, info.st_ino), name)
            fields['links:' + name] = info.st_nlink
        if stat.S_ISDIR(mode):
            fields['type:' + name] = 'directory'
            with readable(path, stat.S_IMODE(mode)):
                for item in sorted(path.iterdir()):
                    visit(item)
        elif stat.S_ISLNK(mode):
            fields['link:' + name] = os.fsencode(os.readlink(path))
        elif stat.S_ISREG(mode):
            fields['file:' + name] = path.read_bytes()
        else:
            fields['type:' + name] = stat.filemode(mode)[0] + str(info.st_rdev)

    if not stat.S_ISDIR(world.lstat().st_mode):
        raise Failure('command replaced its world')
    visit(world)
    return fields
