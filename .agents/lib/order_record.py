"""Where the orders of a repository are kept: `smff/orders/<id>/` in the git folder that its worktrees share.

`order.json` is the record, always whole. docs/orders.md says what is beside it; `last` is what Codex writes. A `.turn-…` for each folder is the lock
that lets one order run in it.
"""
from contextlib import suppress
import fcntl
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import time

from order_files import inside, opened

NAME = re.compile(r'o-\d{13}-[0-9a-f]{6}')
KEEP = 50  # orders that ended
LARGEST = 64000000  # bytes of a file of JSON
FOLDER = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW


def place(common, make=False):
    """The folder of the orders. Neither it nor the one that holds it can be a link."""
    found = Path(common)
    for name in ('smff', 'orders'):
        found /= name
        if make:
            with suppress(FileExistsError):
                found.mkdir(0o700)
        try:
            os.close(os.open(found, FOLDER))
        except FileNotFoundError:
            raise ValueError('this repository has no orders')
        except OSError as error:
            raise ValueError('{} cannot be used: {}'.format(found, error.strerror))
    return found


def new(orders):
    folder = orders / 'o-{:013d}-{}'.format(int(time.time() * 1000), secrets.token_hex(3))
    folder.mkdir(0o700)
    return folder


def write(folder, name, data):
    """The file whole, or as it was."""
    making = Path(folder) / '.{}.{}'.format(name, os.getpid())
    try:
        with os.fdopen(os.open(making, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600), 'wb') as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        os.rename(making, Path(folder) / name)
    except BaseException:
        with suppress(OSError):
            os.unlink(making)
        raise


def write_json(folder, name, said):
    write(folder, name, json.dumps(said).encode())


def read_json(folder, name):
    return load(Path(folder) / name, os.O_NOFOLLOW)


def save(folder, record):
    write_json(folder, 'order.json', record)


def saved(folder):
    return read_json(folder, 'order.json')


def load(path, flags=0):
    """An object of JSON, or ValueError. A link is followed, as the panel does, unless the flags say no."""
    try:
        with opened(path, flags) as file:
            said = json.loads(file.read(LARGEST).decode())
    except (OSError, ValueError, RecursionError) as error:
        raise ValueError('{} cannot be read: {}'.format(path, getattr(error, 'strerror', None) or error))
    if not isinstance(said, dict):
        raise ValueError('{} is not an object of JSON'.format(path))
    return said


def _whole(said):
    """Whether a record has what is needed to end or to continue its order."""
    child = said.get('child')
    return (isinstance(said.get('result'), str) and type(said.get('pid')) is int and isinstance(said.get('folder'), str) and
            (child is None or isinstance(child, dict) and type(child.get('pid')) is int and child['pid'] > 1))


def find(common, name):
    """(the folder of an order of this repository, its record), or ValueError."""
    if not NAME.fullmatch(name):
        raise ValueError('{!r} is not the name of an order'.format(name))
    folder = place(common) / name
    said = saved(folder)
    if not _whole(said):
        raise ValueError('{}/order.json is not a whole record'.format(folder))
    return folder, said


def turn(orders, root):
    """The file of the turn of a folder."""
    try:
        said = os.stat(root)
        return orders / '.turn-{}-{}'.format(said.st_dev, said.st_ino)
    except FileNotFoundError:
        return orders / '.none'


def holder(turn):
    """[the order that has a turn, what it may do]; two empty ones: nobody, or one that begins and does not say it yet."""
    try:
        handle = os.open(turn, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    except FileNotFoundError:
        return ['', '']
    try:
        fcntl.flock(handle, fcntl.LOCK_SH | fcntl.LOCK_NB)
        return ['', '']
    except BlockingIOError:
        return (os.pread(handle, 100, 0).decode('ascii', 'replace').split() + ['', ''])[:2]
    finally:
        os.close(handle)


def lock(orders, root, name, may, copies):
    """The turn of a folder: a handle, which the processes of the order keep. ValueError when another one has it, or that of one of the `copies`
    inside or around it, and the outer one of the two may change files."""
    handle = os.open(turn(orders, root), os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        os.ftruncate(handle, 0)
        os.pwrite(handle, '{} {}'.format(name, may).encode(), 0)
        for other in copies:  # after its own: of two that begin at once, one sees the other
            outer, has = inside(root, [other]), holder(turn(orders, other))
            if any(has) and outer != inside(other, [root]) and (has[1] if outer else may) != 'read':
                raise ValueError('{} runs in {}: one folder is inside the other, and the outer order may change files'.format(has[0], other))
    except BlockingIOError:
        os.close(handle)
        raise ValueError('an order already runs in {}: {}'.format(root, holder(turn(orders, root))[0] or 'it is beginning'))
    except BaseException:
        os.close(handle)
        raise
    return handle


def held(folder):
    """Whether something of the order of this folder has a turn, also of a folder that is not there."""
    return any(holder(turn)[0] == folder.name for turn in folder.parent.glob('.turn-*'))


def free(handle):
    fcntl.flock(handle, fcntl.LOCK_UN)  # for all that have the handle, as a verification that goes on


def prune(orders):
    """Leaves the newest of those that ended. One whose record cannot be read stays."""
    ended = []
    for folder in orders.iterdir():
        with suppress(ValueError):
            if NAME.fullmatch(folder.name) and saved(folder).get('result') != 'running':
                ended.append(folder)
    for folder in sorted(ended)[:-KEEP]:
        shutil.rmtree(folder, ignore_errors=True)
