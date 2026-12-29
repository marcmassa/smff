"""The files of a folder that an order changed: what is not as in the commit it began from, before and after.

Of what git ignores, only `STATE` is looked at. A repository inside the folder is one name, which changes with any of its files: Git is not run in it.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat

from git_state import _git, runs, verification_place

STATE = ('feature_list.json', 'specs', 'progress')
READ = 500000000  # bytes read in one look; of the rest, only the size and the time


def _first(said):
    return said.stderr.decode('utf-8', 'replace').strip().partition('\n')[0][:300]


def top(folder):
    try:
        said = _git(folder, 'rev-parse', '--show-toplevel')
    except FileNotFoundError:
        raise ValueError('an order needs Git, and it is not in PATH')
    if said.returncode:
        raise ValueError('{} is not in a Git repository, and an order needs one: {}'.format(folder, _first(said)))
    found = Path(said.stdout.decode('utf-8', 'surrogateescape').removesuffix('\n'))
    if not found.samefile(folder):
        raise ValueError('{} is only a part of its repository. Give --folder={}'.format(folder, found))
    return found


def copies(folder):
    """A folder and the copies of its repository, without git, which could be a program of one of them."""
    folder = Path(os.path.realpath(folder))
    root = next((one for one in (folder, *folder.parents) if (one / '.git').exists()), folder)

    def named(path, holder):
        return holder / path.read_text(encoding='utf-8', errors='surrogateescape').strip().replace('gitdir: ', '', 1)
    common = root / '.git'
    if common.is_file():
        common = named(common, root)
    if (common / 'commondir').is_file():
        common = named(common / 'commondir', common)
    common = Path(os.path.realpath(common))
    return [folder, root, common.parent if common.name == '.git' else common] + [
        named(one, one.parent).parent for one in common.glob('worktrees/*/gitdir')]


def inside(path, folders):
    """Whether a path is one of these folders or in one, with any links and letter case."""
    path = Path(os.path.realpath(path))
    return any(os.path.exists(folder) and os.path.exists(one) and one.samefile(folder) for folder in folders for one in (path, *path.parents))


def within(root):
    """A folder and the copies of its repository inside it: what an order there can write."""
    return [str(root), *sorted({os.path.realpath(one) for one in copies(root) if inside(one, [root])} - {str(root)})]


def clean(root, tell):
    """Deletes what Python compiled of SMFF: an order can change it, git does not show it, and the next command would run it."""
    folders = [root]
    try:
        folders = within(root)
    except (OSError, ValueError) as error:  # the order can have changed what says it
        tell(error)
    for top in (os.path.join(folder, name) for folder in folders for name in ('.agents', 'hooks')):
        for here, names, _files in os.walk(top, onerror=tell) if os.path.isdir(top) and not os.path.islink(top) else ():
            for one in [one for one in names if one.casefold() == '__pycache__']:  # some disks do not tell the case
                names.remove(one)
                path = os.path.join(here, one)
                try:
                    if os.path.islink(path):
                        os.unlink(path)
                    else:
                        os.chmod(path, 0o700)
                        shutil.rmtree(path)
                except OSError as error:
                    tell(error)


def opened(path, flags=os.O_NOFOLLOW):
    """A file to read, whoever wrote it: neither a link is followed nor a pipe waited for."""
    return os.fdopen(os.open(path, os.O_RDONLY | os.O_NONBLOCK | flags), 'rb')


def _names(root, *args):
    said = _git(root, *args)
    if said.returncode:
        raise ValueError('git cannot say what changed in {}: {}'.format(root, _first(said)))
    return [name for name in said.stdout.decode('utf-8', 'surrogateescape').split('\0') if name]


def notes():
    """What Git ran before each order, out of what it can write. Its note stays while Git would run more."""
    return verification_place('/', Path('/')).parent / 'runs'


def safe(root):
    """ValueError when Git would run here what it did not before an order."""
    for path in notes().glob('o-*'):
        try:
            was = json.loads(path.read_text())
        except FileNotFoundError:
            continue  # it ended now
        except ValueError as error:
            raise ValueError('{}: {}'.format(path, error))
        new = {*map(str, copies(root))} & {*was['folders']} and {*runs(root)} - {*was['runs']}
        if new:
            raise ValueError('since an order Git would run {}, so it is not asked. If it is yours, delete {} when that order is over'.format(
                ', '.join(sorted(one.partition('\n')[0] for one in new)), path))


def _mark(path, left):
    """What a file is now, or None. Neither a link nor a pipe is followed."""
    said = None
    try:
        said = os.lstat(path)
        if stat.S_ISDIR(said.st_mode):
            digest = hashlib.sha256()
            for name in sorted(set(os.listdir(path)) - {'.git'}):
                digest.update('{}\0{}\0'.format(name, _mark(os.path.join(path, name), left)).encode('utf-8', 'surrogateescape'))
            return 'folder ' + digest.hexdigest()
        if stat.S_ISLNK(said.st_mode):
            return 'link ' + os.readlink(path)
        if not stat.S_ISREG(said.st_mode):
            return 'other {}'.format(stat.S_IFMT(said.st_mode))
        if said.st_size > left[0]:
            return 'size {} {} {}'.format(said.st_size, said.st_mtime_ns, said.st_mode & 0o100)
        left[0] -= said.st_size
        digest = hashlib.sha256()
        with opened(path) as file:
            for part in iter(lambda: file.read(1 << 20), b''):
                digest.update(part)
        return '{} {}'.format(digest.hexdigest(), said.st_mode & 0o100)
    except (FileNotFoundError, NotADirectoryError):
        return None
    except RecursionError:
        raise ValueError('{} has too many folders inside'.format(path[:300]))
    except OSError as error:
        return 'unread {} {}'.format(error.errno, said and (said.st_size, said.st_ctime_ns))


def look(root, base=None):
    """{base: the commit, or the empty tree, against which it is; files: {path: what it is now}}."""
    if top(root) != Path(root):
        raise ValueError('{} is not a repository now'.format(root))
    safe(root)
    if base is None:
        said = _git(root, 'rev-parse', '--verify', '-q', 'HEAD^{commit}')
        base = (said if said.returncode == 0 else _git(root, 'hash-object', '-t', 'tree', '/dev/null')).stdout.decode().strip()
    names = {one.partition('\t')[2] for one in _names(root, 'ls-files', '--stage', '-z') if one.startswith('160000 ')}
    others = 'ls-files', '--others', '--exclude-standard', '-z'
    names.update(_names(root, '-c', 'core.hooksPath=/dev/null', 'diff', '--name-only', '--ignore-submodules=dirty', '--no-ext-diff', '--no-renames', '-z',
                        '--end-of-options', base, '--'),
                 _names(root, *others), _names(root, *others, '--ignored', '--', *STATE))
    left = [READ]
    return {'base': base, 'files': {name: _mark(os.path.join(root, name), left) for name in sorted(names)}}


def changed(root, before):
    now, then, left = look(root, before['base'])['files'], before['files'], [READ]
    return sorted([name for name, mark in now.items() if name not in then or then[name] != mark] +
                  [name for name, mark in then.items() if name not in now and _mark(os.path.join(root, name), left) != mark])
