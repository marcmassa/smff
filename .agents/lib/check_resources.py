"""Local check budgets. One delivery or two phase checks per user and temp directory.

`HARNESS_CHECK_POOL=verify` admits a full verification in a pool of its own, one at a time,
so it never holds the delivery gate; `HARNESS_CHECK_BACKGROUND=1` runs it at nice 19 (and idle
I/O on Linux), so it yields to interactive work. Not at macOS's background QoS: it keeps a run on
the efficiency cores, much slower, and tests with time limits then fail.
"""
import contextlib
import os
from pathlib import Path
import signal
import stat
import subprocess
import sys
import tempfile
import time

try:
    import fcntl
except ImportError:  # POSIX harnesses use advisory locks.
    fcntl = None

SESSION = 'HARNESS_CHECK_SESSION'
WAITED = 'HARNESS_CHECK_WAITED'  # what a supervised run is told: the seconds that it waited for its turn
POOLS = ('checks', 'verify')
WAIT_LIMITS = {'checks': 120, 'verify': 6 * 3600}
POLL = 1.0
BUSY = 15  # seconds in a row over the limit of cores


def setting(name, default, maximum=None):
    maximum = maximum or default
    value = os.environ.get('HARNESS_' + name, str(default))
    if not value.isascii() or not value.isdecimal() or not 1 <= int(value) <= maximum:
        raise ValueError('HARNESS_{} must be an integer in 1..{}'.format(name, maximum))
    return int(value)


def budgets():
    try:
        mib = os.sysconf('SC_PHYS_PAGES') * os.sysconf('SC_PAGE_SIZE') // (1024 * 1024)
    except (AttributeError, OSError, ValueError):
        mib = 8192
    cores = max(1, (os.cpu_count() or 2) // 2)
    return (setting('CHECK_RSS_MIB', min(3072, max(256, mib // 4))),
            setting('CHECK_CORES', min(4, cores)))


def lock_folder():
    """The user's private directory for check locks and records, shared by every project."""
    folder = Path(tempfile.gettempdir()) / ('harness-checks-' + str(os.getuid()))
    folder.mkdir(mode=0o700, exist_ok=True)
    metadata = folder.lstat()
    if not stat.S_ISDIR(metadata.st_mode) or metadata.st_uid != os.getuid() or metadata.st_mode & 0o077:
        raise OSError('unsafe check lock directory: ' + str(folder))
    return folder


@contextlib.contextmanager
def slot(delivery=False, pool='checks'):
    """No daemon or stale PID files. The OS releases locks when the owner exits."""
    if fcntl is None:
        raise OSError('check admission requires POSIX file locking')
    folder = lock_folder()
    deadline = time.monotonic() + setting('CHECK_WAIT_SECONDS', 120, WAIT_LIMITS.get(pool, 120))
    with contextlib.ExitStack() as stack:
        def handle(name):
            fd = os.open(str(folder / (pool + name)), os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
            return stack.enter_context(os.fdopen(fd, 'r+'))

        def acquire(lock, kind):
            try:
                fcntl.flock(lock, kind | fcntl.LOCK_NB)
                return True
            except BlockingIOError:
                return False

        gate = handle('.gate')
        slots = [] if delivery else [handle('.0'), handle('.1')]
        while True:
            if acquire(gate, fcntl.LOCK_EX if delivery else fcntl.LOCK_SH):
                if delivery or any(acquire(item, fcntl.LOCK_EX) for item in slots):
                    yield
                    return
                fcntl.flock(gate, fcntl.LOCK_UN)
            if time.monotonic() >= deadline:
                raise TimeoutError('no free {} slot, work was not started'.format(pool))
            time.sleep(0.25)


def sample(group):
    """Sum only this newly created process group. Never read names or arguments."""
    output = subprocess.check_output(
        ['ps', '-axo', 'pgid=,rss=,pcpu='], env=dict(os.environ, LC_ALL='C'),
        stderr=subprocess.DEVNULL, timeout=2, universal_newlines=True)
    rss = cpu = 0
    for line in output.splitlines():
        columns = line.split()
        if len(columns) == 3 and columns[0] == str(group):
            rss += int(columns[1])
            cpu += float(columns[2])
    return rss / 1024, cpu / 100


class Watch:
    def __init__(self, limits):
        self.memory, self.cores = limits
        self.next_poll = time.monotonic() + POLL
        self.busy_since = None

    def measure(self, group):
        return sample(group)

    def blame(self):
        return ''  # with a plan, the checks that were running

    def exceeded(self, group):
        now = time.monotonic()
        if now < self.next_poll:
            return False
        self.next_poll = now + POLL
        try:
            rss, cores = self.measure(group)
        except (OSError, ValueError, subprocess.SubprocessError):
            print('[WARN] ps unavailable, RSS and CPU sampling disabled for this run', file=sys.stderr)
            self.next_poll = float('inf')
            return False
        if rss > self.memory:
            print('[FAIL] group RSS {:.0f} MiB exceeds {} MiB{}'.format(rss, self.memory, self.blame()), file=sys.stderr)
            return True
        if cores <= self.cores:
            self.busy_since = None
        elif self.busy_since is None:
            self.busy_since = now
        elif now - self.busy_since >= BUSY:
            print('[FAIL] group CPU above {} cores for {} s{}'.format(self.cores, BUSY, self.blame()), file=sys.stderr)
            return True
        return False


def stop_group(process):
    """Only call with a live, unreaped leader created with start_new_session."""
    if process.returncode is not None:
        return
    try:
        os.killpg(process.pid, signal.SIGTERM)
        # Keep the leader unreaped during the grace period so its PID cannot be reused.
        time.sleep(0.75)
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    except PermissionError:
        # macOS also returns EPERM for a group containing only zombies.
        if process.poll() is None:
            process.kill()
            print('[WARN] group signal denied, only the child could be stopped', file=sys.stderr)
    process.wait()


def environment(env):
    child = dict(env)
    for name in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS',
                 'VECLIB_MAXIMUM_THREADS', 'NUMEXPR_NUM_THREADS', 'RAYON_NUM_THREADS'):
        child.setdefault(name, '1')
    child[SESSION] = str(os.getpid())
    return child


def run(command, env, timeout=None, delivery=False, pool='checks', supervise=None, **kwargs):
    """`supervise`: who starts, measures and stops the run of a project with a plan (`check_groups.py`)."""
    # Nested checks share the enclosing process group and its admission slot.
    if env.get(SESSION):
        return subprocess.run(command, env=env, timeout=timeout, **kwargs).returncode
    limits = budgets()
    watch = Watch(limits)
    asked = time.monotonic()
    with slot(delivery, pool):
        told = dict(environment(env), **{WAITED: '{:.1f}'.format(time.monotonic() - asked)})
        if supervise:
            return supervise(command, told, limits, timeout, **kwargs)
        child = subprocess.Popen(command, env=told, start_new_session=True, **kwargs)
        try:
            deadline = time.monotonic() + timeout if timeout is not None else None
            while True:
                wait = POLL if deadline is None else min(POLL, deadline - time.monotonic())
                if wait <= 0:
                    raise subprocess.TimeoutExpired(command, timeout)
                try:
                    code = child.wait(timeout=wait)
                    return code if code >= 0 else 128 - code
                except subprocess.TimeoutExpired:
                    if watch.exceeded(child.pid):
                        return 125
        finally:
            stop_group(child)


def background():
    """Lower this process, and what it starts, to nice 5, or to the lowest priority when asked."""
    lowest = os.environ.get('HARNESS_CHECK_BACKGROUND') == '1'
    try:
        os.nice(19 if lowest else 5)
    except (AttributeError, OSError):
        pass
    if not lowest:
        return
    try:
        subprocess.run(['ionice', '-c', '3', '-p', str(os.getpid())], stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=5)
    except (OSError, subprocess.SubprocessError):
        pass


def planned(root='.'):
    """The `supervise` of a project whose checks have a plan; None for any other, and when its module is missing."""
    try:
        import optional  # not above: a copy of this file by itself also works
        module = optional.report('pace', 'check_groups') if optional.settings_on(root, 'pace') else None
    except (ImportError, KeyError, OSError, ValueError):
        return None  # the run itself says what is wrong
    return module and module.supervise


def main():
    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, lambda signum, _frame: sys.exit(128 + signum))
    try:
        pool = os.environ.get('HARNESS_CHECK_POOL', 'checks')
        if pool not in POOLS:
            raise ValueError('HARNESS_CHECK_POOL must be one of ' + ', '.join(POOLS))
        background()
        return run(sys.argv[1:], os.environ, delivery=True, pool=pool, supervise=planned())
    except (OSError, ValueError) as error:
        print('[FAIL] check resources: {}'.format(error), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
