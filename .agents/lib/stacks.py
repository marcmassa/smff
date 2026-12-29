"""Throwaway service stacks for the checks that need running services. Standard library only.

A project declares each stack by the commands that start and stop it, so the harness knows
nothing of the container tool behind it (Docker, Podman, a local binary):

    "test_stacks": [{"id": "services", "up": ["sh", "tools/test-stack.sh", "up"],
                     "down": ["sh", "tools/test-stack.sh", "down"], "timeout_seconds": 180}]

and a check names it with `"stack": "services"`. The stack starts when the first check naming
it is about to run, never for a check that passes from the cache, and stops when the run ends.
Both commands get `HARNESS_STACK_NAME`, unique per run; `up` prints `NAME=value` lines (the
addresses to reach it) that the checks naming the stack receive in their environment. A stack
whose run died before stopping it is stopped by the next run of any project of the same user:
started stacks are recorded, with the process that owns them, in the user's check directory.
"""
import contextlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys

import check_resources

try:
    import fcntl
except ImportError:  # POSIX harnesses use advisory locks.
    fcntl = None

ASSIGNMENT = re.compile(r'^([A-Z_][A-Z0-9_]*)=(.*)$')
REGISTRY = 'stacks.json'
DEFAULT_TIMEOUT = 180


def declared(manifest):
    stacks = manifest.get('test_stacks', [])
    if not isinstance(stacks, list):
        raise ValueError('test_stacks must be an array')
    found = {}
    for stack in stacks:
        identifier = stack.get('id') if isinstance(stack, dict) else None
        if not isinstance(identifier, str) or not re.match(r'^[a-z0-9][a-z0-9-]*$', identifier) or identifier in found:
            raise ValueError('test_stacks: each needs a unique lowercase id: {}'.format(identifier))
        for member in ('up', 'down'):
            command = stack.get(member)
            if not isinstance(command, list) or not command or not all(isinstance(part, str) for part in command):
                raise ValueError('test_stacks {}: {} must be a nonempty string array'.format(identifier, member))
        timeout = stack.get('timeout_seconds', DEFAULT_TIMEOUT)
        if not isinstance(timeout, int) or isinstance(timeout, bool) or timeout < 1:
            raise ValueError('test_stacks {}: timeout_seconds must be a positive integer'.format(identifier))
        found[identifier] = stack
    return found


def _alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


@contextlib.contextmanager
def _registry():
    """The user's record of started stacks, locked while read and rewritten."""
    if fcntl is None:
        raise OSError('test stacks require POSIX file locking')
    folder = check_resources.lock_folder()
    path = folder / REGISTRY
    fd = os.open(str(path), os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'r+') as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            entries = json.loads(handle.read() or '[]')
            entries = [entry for entry in entries if isinstance(entry, dict)] if isinstance(entries, list) else []
        except ValueError:
            entries = []
        yield entries
        handle.seek(0)
        handle.truncate()
        handle.write(json.dumps(entries, indent=1, sort_keys=True))


GRACE_SECONDS = 5


def _kill_group(process):
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(process.pid, sig)
        except (ProcessLookupError, PermissionError):
            pass
        try:
            process.communicate(timeout=GRACE_SECONDS)
            return
        except subprocess.TimeoutExpired:
            continue


def _run(command, cwd, env, timeout, stderr, **group):
    """`command` in a process group of its own, so a timeout or an interruption stops what it started
    (`docker compose up` under a shell), not only the shell; the group is gone before this returns.
    `group`: the arguments of Popen that make it, for a run with a plan; without them, a session of its own."""
    process = subprocess.Popen(command, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=stderr,
                               **(group or {'start_new_session': True}))
    try:
        output, errors = process.communicate(timeout=timeout)
    except BaseException:
        _kill_group(process)
        raise
    return subprocess.CompletedProcess(command, process.returncode, output, errors)


def _stop(entry, report, run=_run):
    root = Path(entry.get('root', ''))
    env = dict(os.environ, HARNESS_STACK_NAME=entry['name'])
    if not root.is_dir():
        report('[WARN] stack {} left running: its project {} is gone'.format(entry['name'], root))
        return True
    try:
        result = run(entry['down'], str(root), env, entry.get('timeout', DEFAULT_TIMEOUT), subprocess.STDOUT)
    except (OSError, subprocess.SubprocessError) as error:
        report('[WARN] stack {} could not be stopped: {}'.format(entry['name'], error))
        return False
    if result.returncode:
        tail = result.stdout.decode('utf-8', 'replace')[-1500:]
        report('[WARN] stack {} stop exited {}:\n{}'.format(entry['name'], result.returncode, tail))
        return False
    return True


def sweep(report=None, owner=None, run=_run):
    """Stop the stacks whose owning run is gone. Safe to call at the start of any run.
    With `owner`, only those of that process, which is being stopped or was."""
    report = report or (lambda line: print(line, file=sys.stderr))
    try:
        with _registry() as entries:
            pids = [int(entry.get('pid', 0)) for entry in entries]
            left = [entry for entry, pid in zip(entries, pids) if (pid != owner if owner else _alive(pid))]
            stale = [entry for entry in entries if entry not in left]
            for entry in stale:
                if not _stop(entry, report, run):
                    left.append(dict(entry, pid=0, failed=True))
                else:
                    report('[NOTE] stopped stack {}, left by a run that ended without stopping it'.format(entry['name']))
            entries[:] = [entry for entry in left if not entry.get('failed')]
    except (OSError, ValueError) as error:
        report('[WARN] stack registry unavailable: {}'.format(error))


def _slug(text):
    return re.sub(r'[^a-z0-9]+', '-', text.lower()).strip('-')[:24] or 'project'


class Stacks:
    """The stacks of one run, started on first use and stopped by `close`."""

    def __init__(self, root, stacks, report=None):
        self.root = Path(root)
        self.stacks = stacks
        self.report = report or (lambda line: print(line, file=sys.stderr))
        self.run = _run  # what its commands are run with
        self.started = {}
        self.entries = {}
        self.failed = {}

    def environment(self, identifier):
        """The `NAME=value` pairs of a started stack; raises RuntimeError with the reason when it cannot start."""
        if identifier in self.started:
            return self.started[identifier]
        if identifier in self.failed:
            raise RuntimeError(self.failed[identifier])
        stack = self.stacks.get(identifier)
        if stack is None:
            raise ValueError('a check names an undeclared stack: {}'.format(identifier))
        name = '{}-{}-{}'.format(_slug(self.root.name), identifier, os.getpid())
        timeout = stack.get('timeout_seconds', DEFAULT_TIMEOUT)
        entry = {'name': name, 'pid': os.getpid(), 'root': str(self.root), 'down': stack['down'], 'timeout': timeout}
        with _registry() as entries:
            entries.append(entry)
        env = dict(os.environ, HARNESS_STACK_NAME=name)
        try:
            result = self.run(stack['up'], str(self.root), env, timeout, subprocess.PIPE)
            output, errors, code = result.stdout.decode('utf-8', 'replace'), result.stderr, result.returncode
        except subprocess.TimeoutExpired:
            output, errors, code = '', 'timed out after {} seconds'.format(timeout).encode(), 124
        except OSError as error:
            output, errors, code = '', str(error).encode(), 127
        if code:
            self._release(entry)
            tail = errors.decode('utf-8', 'replace')[-1500:] if isinstance(errors, bytes) else errors
            self.failed[identifier] = 'stack {} did not start (exit {}):\n{}'.format(identifier, code, tail)
            raise RuntimeError(self.failed[identifier])
        values = {'HARNESS_STACK_NAME': name}
        for line in output.splitlines():
            match = ASSIGNMENT.match(line.strip())
            if match:
                values[match.group(1)] = match.group(2)
        self.started[identifier] = values
        self.entries[identifier] = entry
        return values

    def _release(self, entry):
        _stop(entry, self.report, self.run)
        with _registry() as entries:
            entries[:] = [item for item in entries if item.get('name') != entry['name']]

    def close(self):
        for identifier in list(self.started):
            self._release(self.entries.pop(identifier))
            del self.started[identifier]
