"""Read only the fixed help arguments, in the group that the panel can cancel."""
import json
import os
from pathlib import Path
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile

sys.path.insert(0, sys.argv[1])
import order_clis as cli


def outside_guard(folders):
    # Compare identities as well as spelling on case-insensitive disks.
    def key(path):
        item = path.stat()
        return item.st_dev, item.st_ino
    identities = {key(f) for f in folders if os.path.isdir(f)}

    def safe(path):
        resolved = Path(os.path.realpath(path))
        return not any(parent in folders or os.path.isdir(parent) and key(parent) in identities
                       for parent in (resolved, *resolved.parents))
    return safe


class MissingRuntime(ValueError):
    """The CLI exists but env cannot find its interpreter safely."""


def cli_path(program, search, safe):
    """Filter env's interpreter too, even a private runtime unknown at build time."""
    if not safe(program):
        raise ValueError('project program')
    fd = os.open(os.path.realpath(program), os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError('not a program')
        head = os.read(fd, 4096)
    finally:
        os.close(fd)
    if not head.startswith(b'#!'):
        return search
    line = os.fsdecode(head[2:].partition(b'\n')[0]).strip()
    if not line or len(head) == 4096 and b'\n' not in head:
        raise ValueError('invalid interpreter')
    path, *args = line.split(None, 1)
    if not os.path.isabs(path) or not safe(path):
        raise ValueError('unsafe interpreter')
    if os.path.basename(os.path.realpath(path)) != 'env':
        return search
    words = shlex.split(args[0]) if args else []
    if words and words[0] in ('-S', '--split-string', '--'):
        words.pop(0)
    if not words or words[0].startswith('-') or '=' in words[0] or '$' in words[0]:
        raise ValueError('unknown env invocation')
    runtime = words[0]
    if '/' in runtime:
        if not os.path.isabs(runtime) or not safe(runtime):
            raise ValueError('unsafe interpreter')
        return search
    kept = [d for d in search.split(os.pathsep) if safe(os.path.join(d, runtime))]
    filtered = os.pathsep.join(kept) or os.devnull
    if not shutil.which(runtime, path=filtered):
        raise MissingRuntime(runtime)
    return filtered


def describe(name, path=None, search=None):
    text = ''
    if path:
        environment = cli.environment('')
        if search is not None:
            environment['PATH'] = search
        with tempfile.TemporaryFile() as output:
            result = subprocess.run([path, *cli.CLIS[name].help], env=environment, stdin=subprocess.DEVNULL,
                                    stdout=output, stderr=subprocess.DEVNULL)
            if result.returncode == 0:
                output.seek(0)
                text = cli.COLOUR.sub('', output.read(cli.MOST).decode('utf-8', 'replace'))
    lacks = {may: cli.lacks(name, cli.row(name, may.replace('new', 'write'), may == 'new'), text)
             for may in ('read', 'write', 'new')}
    why = 'absent' if path is None else 'silent' if not text else 'old' if all(lacks.values()) else None
    return dict(why=why, may=[may for may in lacks if not lacks[may]], lacks=sorted(set().union(*lacks.values())))


if len(sys.argv) > 2:
    program = sys.argv[3] if len(sys.argv) > 3 else None
    search = os.environ.get('PATH', '')
    if program:
        try:
            allowed = outside_guard(set(map(Path, json.load(sys.stdin))))
            search = cli_path(program, search, allowed)
        except (ValueError, OSError):
            program = ''
    print(json.dumps(describe(sys.argv[2], program, search)))
