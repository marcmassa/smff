"""The activity log: what happens in the flow, one JSON object per line, on this machine only; standard library only.

Told by events.py. A repository has one log, shared by its worktrees, in `smff/` of its git folder; without git it is in
`.harness/`. The results of the tests are many, so they have a file of their own. Any program can write both: their
format is .agents/schemas/activity.json. On with this module; `"activity": {"enabled": false}` in the manifest turns it
off. A line that cannot be written is lost: events.py goes on.
"""
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import time

import events
import git_state
import telemetry

FORMAT = 1
LIMIT = 2000000  # bytes of each file
WAIT = 2  # seconds for the lock, which a writer holds for a few milliseconds


def enabled(root):
    """Whether the project at `root` keeps a log. A manifest that cannot be read is an error, never a yes."""
    path = Path(root) / '.agents/agentic.json'
    manifest = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
    setting = manifest.get('activity', {})
    return bool(setting.get('enabled', True) if isinstance(setting, dict) else setting)


def folder(root):
    """Where the log of the repository of `root` is."""
    shared = git_state.common_folder(root)
    return shared / 'smff' if shared else Path(root) / '.harness'


def _lock(log):
    deadline = time.monotonic() + WAIT
    while True:
        try:
            return fcntl.flock(log, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.01)


def _halve(path):
    """Leave the newest lines, up to half of the limit. In the same file, because another program can have it open."""
    with open(str(path), 'r+b') as log:
        log.seek(max(0, log.seek(0, os.SEEK_END) - LIMIT // 2))
        kept = log.read().partition(b'\n')[2]
        log.seek(0)
        log.write(kept)
        log.truncate()
    return len(kept)


def _append(path, line):
    """Add a line with one write, under the lock of the file. A folder that is a link would take it to another place."""
    if path.parent.is_symlink():
        raise OSError('{} is a link'.format(path.parent))
    try:
        path.parent.mkdir(0o700)
    except FileExistsError:
        pass
    flags = os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW
    with os.fdopen(os.open(str(path), flags, 0o600), 'r+b', buffering=0) as log:
        _lock(log)
        size = os.fstat(log.fileno()).st_size
        if size + len(line) >= LIMIT:
            size = _halve(path)
        if size and os.pread(log.fileno(), 1, size - 1) != b'\n':
            line = b'\n' + line  # after a line that its writer did not finish
        log.write(line)


def receive(root, event, properties, log):
    """Write an event of the table of events.py; `log` is None for any other. In a verification tree, only the results
    of the tests: the run that owns the tree tells the rest, and the suites of the framework run there too."""
    tests = event == 'tests finished'
    if log is None or not enabled(root) or not tests and git_state.in_verification_tree(root):
        return
    agent, worktree = telemetry.agent(), Path(root).resolve().name
    line = {'v': FORMAT, 'at': datetime.now(timezone.utc).strftime(git_state.MOMENT), 'event': event, 'feature': None,
            'agent': agent if events.KINDS['word'](agent) else 'unknown'}
    if events.KINDS['name'](worktree):
        line['worktree'] = worktree
    line.update(log)
    _append(folder(root) / ('tests.jsonl' if tests else 'activity.jsonl'), json.dumps(line).encode() + b'\n')
