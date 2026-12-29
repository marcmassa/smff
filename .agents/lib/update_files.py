"""How an update looks at a file of a project and writes one: never through a link, and whole or not at all; standard library only."""
import hashlib
import json
import os
from pathlib import Path
import shutil

from inventory import INVENTORY, digest, plain_path
from optional import CATALOGUE, MANIFEST

MUTATING = ('add', 'replace', 'remove')  # the actions of a plan that change a file


def rank(path, after, back=False):
    """The turn of a file, so that a command that goes from Python to Rust is served wherever an update is cut: the launcher, the inventory that
    it is checked with, the catalogue, which says who serves, and what leaves. To go `back`: what had left, the catalogue, and the rest."""
    turn = 4 if after is None else 3 if path == CATALOGUE else 2 if path == INVENTORY else int(path.startswith('.agents/program/'))
    return -turn if back and turn > 2 else turn


def sealed(plan):
    """A plan with its digest."""
    return dict(plan, plan_digest=hashlib.sha256(json.dumps(plan, sort_keys=True).encode('utf-8')).hexdigest())


def next_inventory(installed, incoming, plan):
    """What a project has after a plan. `unshipped` are the conflicts that the release no longer has: a later update did not take them away."""
    files = {}
    for item in plan['actions']:
        relative, action = item['path'], item['action']
        if action in ('add', 'replace', 'current') and relative != MANIFEST:
            files[relative] = dict(incoming['files'][relative])
        elif action in ('keep', 'replace', 'conflict') and relative in installed['files']:
            files[relative] = dict(installed['files'][relative])
    conflicts = {item['path']: item['new'] for item in plan['actions'] if item['action'] == 'conflict'}
    lists = {'conflicts': [*conflicts], 'unshipped': [path for path, new in conflicts.items() if new is None]}
    return dict(incoming, files=files, **{name: paths for name, paths in lists.items() if paths})


def shown(line):
    return ''.join(one if one.isprintable() else repr(one)[1:-1] for one in line)  # a line break in a name would be another line


class Changed(ValueError):
    """The project or the release is not as it was shown."""


def _blocked(root, relative):
    """Reason a path must not be read or written: a symlink on the way, or a non-file."""
    current = Path(root)
    parts = Path(plain_path(relative)).parts
    for index, part in enumerate(parts):
        current = current / part
        if current.is_symlink():
            return 'symlink in path'
        if index < len(parts) - 1 and current.exists() and not current.is_dir():
            return 'parent is not a directory'
    if current.exists() and not current.is_file():
        return 'not a regular file'
    return None


def _below_link(root, relative):
    return any((Path(root) / folder).is_symlink() for folder in list(Path(plain_path(relative)).parents)[:-1])


def _state(root, relative, links=False):
    """(digest or None when absent, blocking reason or None). With `links`, a file that is a link counts as its target."""
    path = Path(root) / relative
    if links and path.is_symlink() and not _below_link(root, relative):
        return 'link:' + os.readlink(str(path)), None
    reason = _blocked(root, relative)
    if reason:
        return None, reason
    return (digest(path) if path.is_file() else None), None


def _write_json(path, value):
    """Write it whole or not at all, also if the machine stops."""
    temporary = _temporary(path)
    with open(str(temporary), 'x', encoding='utf-8') as stream:  # `x` never follows a link
        stream.write(json.dumps(value, indent=2, sort_keys=True) + '\n')
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(str(temporary), str(path))


def _temporary(target):
    """The name of a copy that is not whole yet, without what a killed process left there."""
    path = target.with_name(target.name + '.harness-update')
    if path.is_symlink() or path.is_file():
        path.unlink()
    return path


def _copy(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = _temporary(target)
    try:
        shutil.copy2(str(source), str(temporary), follow_symlinks=False)
        if not temporary.is_symlink():
            with open(str(temporary), 'rb') as stream:  # on the disk before what it was copied from is replaced
                os.fsync(stream.fileno())
        os.replace(str(temporary), str(target))
    except BaseException:
        _temporary(target)
        raise
