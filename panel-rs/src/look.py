"""One disposable reader. The build supplies the imports and both programs."""
import errno
import json
import os
from pathlib import Path
import re
import stat
import sys
import threading

sys.path.insert(0, sys.argv[1])
import panel_look as look
import panel_files


# Never let an address swallow shell syntax. Even the normal formatter
# would remove a suffix like ";run;@x", so replace its masking step too.
# visible() writes control pictures and <U+...>. Neither those signs nor
# separators in a brace expansion may become part of a credential.
SHELL = r""";|&$`()<>"'\\{},\u2400-\u2421"""


def authority(space):
    # Use the last @ in a simple authority. A user:password pair can
    # contain a slash. Only installation notes may also contain spaces.
    return re.compile(rf"""(?<=://)(?:[^/?#\s{SHELL}]+|[^/:@?#\s{SHELL}]*:[^:@?#{space}{SHELL}]*)@""")


AUTH = authority(r'\s')
NOTE_AUTH = authority(r'\r\n')
# Stop at an embedded quote. A numeric port before a closing quote is
# a normal address, so leave that visible.
FRAGMENT = re.compile(rf"""(?<=://)[^/:@?#\s{SHELL}]*:(?![0-9]+['"])[^/@?#\s{SHELL}]+(?=['"])""")
QUERY = re.compile(rf"""([?&](?:access_token|token|password|api_key)=)[^#\s{SHELL}]+""", re.I)


def redact(text, auth=AUTH):
    text = auth.sub('[redacted]@', text)
    text = FRAGMENT.sub('[redacted]', text)
    return QUERY.sub(r'\1[redacted]', text)


def shortened(text):
    return text if len(text) <= look.LONG else text[:look.LONG] + ' [...]'


look._open = lambda text: shortened(redact(look.visible(text)))


def clean(value):
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, list):
        return [clean(item) for item in value]
    if isinstance(value, dict):
        # _open and bounded_left already handled these before truncation.
        return {key: item if key in ('programs', 'left') else clean(item) for key, item in value.items()}
    return value


# Reopen the resolved path one component at a time. An ancestor swapped
# for a symlink after the containment check must not redirect the read.
FLAGS = os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
TRAVERSE = getattr(os, 'O_SEARCH', getattr(os, 'O_PATH', os.O_RDONLY))


def directory(parts, access):
    parent = os.open('/', FLAGS | os.O_DIRECTORY | TRAVERSE)
    try:
        for index, name in enumerate(parts):
            mode = access if index + 1 == len(parts) else TRAVERSE
            child = os.open(name, FLAGS | os.O_DIRECTORY | mode, dir_fd=parent)
            os.close(parent)
            parent = child
        return parent
    except BaseException:
        os.close(parent)
        raise


def opened(path, folders):
    parts = Path(panel_files.inside(path, folders)).parts[1:]
    parent = directory(parts[:-1], TRAVERSE)
    try:
        if not parts or not stat.S_ISREG(os.stat(parts[-1], dir_fd=parent, follow_symlinks=False).st_mode):
            raise ValueError('it is not a file')
        fd = os.open(parts[-1], os.O_RDONLY | FLAGS, dir_fd=parent)
    finally:
        os.close(parent)
    if stat.S_ISREG(os.fstat(fd).st_mode):
        return os.fdopen(fd, 'rb')
    os.close(fd)
    raise ValueError('it is not a file')


def entries(folder, name, folders):
    real = panel_files.inside(os.path.join(folder, name), folders)
    fd = directory(Path(real).parts[1:], os.O_RDONLY)
    try:
        found = {}
        with os.scandir(fd) as listing:
            for item in listing:
                if len(found) == panel_files.ENTRIES:
                    raise ValueError('it has more than {} entries'.format(panel_files.ENTRIES))
                found[item.name] = os.path.join(real, item.name)
        return found
    finally:
        os.close(fd)


PATH_MAX = os.pathconf('/', 'PC_PATH_MAX')


def inner(here):
    # A directory seen earlier can have become a link while awaiting its turn.
    fd = directory(Path(here).parts[1:], os.O_RDONLY)
    try:
        # scandir(fd) can stat children whose full names would fail
        # scandir(here). Report those exactly where the path walk would.
        found = look_inner(fd)
        if PATH_MAX > 0:
            prefix = len(os.fsencode(here.rstrip('/'))) + 1
            for index, (name, _) in enumerate(found):
                if prefix + len(os.fsencode(name)) >= PATH_MAX:
                    found[index] = name, OSError(errno.ENAMETOOLONG, os.strerror(errno.ENAMETOOLONG))
        return found
    finally:
        os.close(fd)


look_inner = look._inner
look._inner = inner
look.entries = entries
panel_files._open = opened
left = look._left


def bounded_left(real, manifest, notes):
    # pending.left normally reopens the documents after the first size
    # checks. Apply the same restrictions to that second read.
    class Document(type(Path())):
        def read_text(self, encoding='utf-8', errors='strict', **kwargs):
            limit = look.LIST if self.suffix == '.json' else look.TEXT
            data = look.read_bytes(self, limit, [real])
            return data.decode(encoding, errors).replace('\r\n', '\n').replace('\r', '\n')

    # Only the main thread asks pending about a project. No path supplied
    # by the project is used to load a Python module.
    look.pending.Path = look.inventory.Path = Document
    result = left(real, manifest, notes)
    if result:
        for place in result['places']:
            place[0], place[2] = shortened(redact(place[0], NOTE_AUTH)), shortened(redact(place[2], NOTE_AUTH))
    return result


look._left = bounded_left


def inside(root, name):
    return panel_files.inside(os.path.join(root, name), [root])


# Only guard the selected project's contents. Parent, worktree owner
# and review source use Python's existence test, even for linked manifests.
kind = look._kind


def checked(real, tree, manifest, notes):
    if manifest is not None:
        for name in (look.inventory.INVENTORY, '.agents/skeletons'):
            try:
                inside(real, name)
            except ValueError as error:
                notes.add('manifest', name, str(error))
                return 'none', None, None
    return kind(real, tree, manifest, notes)


git = look._git


def checked_git(real, notes):
    # Git only tests objects/refs for existence. Flag external links
    # but still read the local config for its programs and clone origin.
    for holder in look._up(real):
        own = os.path.join(holder, '.git')
        if os.path.lexists(own):
            for name in ['.git', '.git/HEAD', '.git/objects', '.git/refs']:
                try:
                    inside(holder, name)
                except ValueError as error:
                    notes.add('git', name, str(error))
                    if name in ('.git', '.git/HEAD'):
                        return None, None, None, None
            break
        if os.path.lexists(os.path.join(holder, 'HEAD')) and look._repository(holder):
            break
    return git(real, notes)


look._git = checked_git
look._kind = checked


# The heartbeat and the traversal can report at the same time.
output = threading.Lock()


def send(line):
    with output:
        print(json.dumps(line), flush=True)


def progress(line):
    if 'end' not in line:  # the final snapshot is sent once by the caller
        send(clean(line))


def answer(text, terminal, search):
    if terminal and look.written(text)[1] == 'relative':
        text = os.path.normpath(os.path.join(terminal, text))
    if search:
        said = look.search(text) if terminal else look.search(text, progress)
    else:
        said = look.look(text)
    said = clean(said)
    if terminal:
        if said['why'] in look.WHY:
            return dict(error='{}: {}'.format(redact(look.visible(sys.argv[2])), look.WHY[said['why']]))
        if search:
            return dict(out=[one['shown'] for one in said['found']], err=look.beside(said))
        return dict(out=look.told(said), err=[])
    return said


def inspect_folder():
    try:
        result = answer(sys.argv[2], sys.argv[3], sys.argv[4] == 'search')
    except (ValueError, OSError) as error:
        result = dict(error=redact(str(error)))
    send(result)
