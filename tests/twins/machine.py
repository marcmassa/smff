"""Cross-language holders and a two-way barrier for tests that exercise a particular instant."""
import atexit
from contextlib import contextmanager
import functools
import os
from pathlib import Path
import select
import subprocess
import sys
import tempfile

from . import observe
from .seed import put

LOCKS = {'turn-held': f'tmp/harness-checks-{os.getuid()}/checks.gate',
         'lock-held': 'project/progress/work/.workflow.lock', 'tree-held': 'verify/tree.lock'}


def prepare(world, kind):
    path = world / LOCKS[kind]
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.touch(mode=0o600)
    if kind == 'lock-held':
        put(path.parent / '.gitignore', b'.workflow.lock\n')


@functools.cache
def rust_holder():
    folder = tempfile.TemporaryDirectory(prefix='holder-')
    atexit.register(folder.cleanup)
    binary = Path(folder.name) / 'hold'
    subprocess.run(['rustc', '--edition=2021', Path(__file__).with_name('hold.rs'), '-o', binary],
                   env=dict(os.environ, RUSTUP_AUTO_INSTALL='0'), check=True, timeout=30)
    return binary


PYTHON = '''import fcntl, sys
with open(sys.argv[1], 'r+b', buffering=0) as handle:
    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    print("held", flush=True)
    sys.stdin.buffer.read(1)
'''


@contextmanager
def held(world, kind, holder='python'):
    """Enter only with the real advisory lock held. Closing stdin releases it even on a failed assertion."""
    if kind not in LOCKS:
        yield
        return
    if holder not in {'python', 'rust'}:
        raise observe.Failure(f'unknown lock holder: {holder}')
    argv = [rust_holder()] if holder == 'rust' else [sys.executable, '-B', '-c', PYTHON]
    with subprocess.Popen([*argv, world / LOCKS[kind]], env=observe.environment(world), cwd=world / 'project',
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as child:
        try:
            if not select.select([child.stdout], [], [], 5)[0] or child.stdout.readline() != b'held\n':
                raise observe.Failure(f'{holder} did not take {kind}')
            yield
        finally:
            child.stdin.close()
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()
                raise
        if child.returncode:
            raise observe.Failure(f'{holder} holder failed: {child.returncode}')


# The child inherits the process group but no output pipes. Neither a killed controller nor
# a forgotten release should leave a process forever. A retried verification must not wait again.
WAITER = b'''#!/usr/bin/env python3
import os, select, subprocess, sys
from pathlib import Path

home = Path.home()
if Path(sys.argv[0]).name == "check.sh":
    try:
        (home / "checked").touch(exist_ok=False)
    except FileExistsError:
        sys.exit(0)
    if not (home / "armed").exists():
        sys.exit(subprocess.call(["git", "-C", str(home.parent / "project"), "merge", "--ff-only", "-q", "next-tip"]))
elif sys.argv[1] == "leftover":
    if os.fork():
        os._exit(0)
    with open(os.devnull, "rb+") as sink:
        for fd in range(3):
            os.dup2(sink.fileno(), fd)
go = os.open(home / "go", os.O_RDWR)
ready = os.open(home / "ready", os.O_RDWR)
os.write(ready, str(os.getpid()).encode() + b"\\n")
if not select.select([go], [], [], 30)[0]:
    sys.exit(124)
os.read(go, 1)
os.write(ready, b"done\\n")
'''


def install(world, kind):
    for name in ('ready', 'go'):
        os.mkfifo(world / 'home' / name)
    put(world / 'project' / ('check.sh' if kind == 'moving-main' else 'wait'), WAITER, True)


class Barrier:
    """Arm before starting the command. wait() gives the blocked PID. release() acknowledges completion."""
    def __init__(self, world):
        self.home = world / 'home'

    def __enter__(self):
        (self.home / "armed").touch(exist_ok=False)
        self.ready = os.open(self.home / 'ready', os.O_RDWR)
        self.released = False
        return self

    def _line(self, timeout):
        if not select.select([self.ready], [], [], timeout)[0]:
            raise observe.Failure('timed out waiting for fixture')
        return os.read(self.ready, 64).strip()

    def wait(self, timeout=5):
        return int(self._line(timeout))

    def _go(self):
        with (self.home / 'go').open('r+b', buffering=0) as go:
            go.write(b'x')
        self.released = True

    def release(self, timeout=5):
        self._go()
        if self._line(timeout) != b'done':
            raise observe.Failure('fixture did not acknowledge release')

    def __exit__(self, *_):
        try:
            if not self.released:
                self._go()
        finally:
            os.close(self.ready)
            (self.home / "armed").unlink()
