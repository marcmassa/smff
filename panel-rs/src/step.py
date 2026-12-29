"""One listed project, one disposable reader. No create command is run."""
from types import SimpleNamespace
import create
import create_files as files
import panel_create


def plain(root, name, limit, *, optional=False):
    parts = name.split('/')
    if any(part in ('', '.', '..') for part in parts):
        raise ValueError('invalid relative path')
    parent = directory(Path(root).parts[1:] + tuple(parts[:-1]), TRAVERSE)
    try:
        info = os.stat(parts[-1], dir_fd=parent, follow_symlinks=False)
        if not stat.S_ISREG(info.st_mode):
            raise ValueError(name + ' is not a regular file')
        if optional and info.st_size > limit:
            return None
        fd = os.open(parts[-1], os.O_RDONLY | FLAGS, dir_fd=parent)
    finally:
        os.close(parent)
    with os.fdopen(fd, 'rb') as stream:
        opened = os.fstat(fd)
        mode = opened.st_mode
        if not stat.S_ISREG(mode) or not os.path.samestat(info, opened):
            raise ValueError(name + ' is not a regular file')
        data = stream.read(limit + 1)
        if len(data) > limit:
            raise ValueError(name + ' is too large')
        return data, mode


special = set()


def get(root, name):
    if name in special:
        return None  # walk() already reports the non-regular file in strange
    # A missing optional document is different from an unreadable one.
    try:
        # Only the page, the documents checked for missing sections and
        # the feature list need their contents. An unmarked large file
        # can still be classified by name and mode, just as in files.look.
        required = name in (files.PAGE, *files.REST) or name.startswith('steering/') and name.endswith('.md')
        limit = look.TEXT if required and name.endswith('.md') else look.LIST
        return plain(root, name, limit, optional=not required and name != files.RECORD)
    except FileNotFoundError:
        return None
    except (ValueError, OSError):
        if name == files.RECORD or name.startswith('.git/hooks/'):
            return None  # load() diagnoses the record, runs() names the hook
        raise


def walk(root):
    # A queued directory may have become a link. Reopen all its components.
    found, pending, count = {}, [''], 0
    while pending:
        here = pending.pop()
        fd = directory(Path(root, here).parts[1:], os.O_RDONLY)
        try:
            with os.scandir(fd) as listing:
                for entry in listing:
                    count += 1
                    if count > 100000:
                        raise ValueError('too many files')
                    name = here + entry.name
                    mode = entry.stat(follow_symlinks=False).st_mode
                    if not stat.S_ISDIR(mode):
                        found[name] = mode
                        if not stat.S_ISREG(mode):
                            special.add(name)
                    elif name != '.git' and entry.name != files.LEFT_OUT:
                        pending.append(name + '/')
        finally:
            os.close(fd)
    return found


# _ended asks only whether HEAD has a value. Never run repository Git,
# even after a project claims to be done. An uncertain answer cannot
# justify suggesting the initial commit.
OID = re.compile(rb'(?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64})')


def head(root, *args):
    if args != ('rev-parse', '--verify', '-q', 'HEAD'):
        raise ValueError('unexpected Git question')
    name = 'HEAD'
    for _ in range(6):
        try:
            value = plain(root, '.git/' + name, 8192)[0].strip()
        except FileNotFoundError:
            if not name.startswith('refs/heads/'):
                raise
            try:
                packed = plain(root, '.git/packed-refs', look.LIST)[0]
            except FileNotFoundError:
                packed = b''
            for line in packed.splitlines():
                if not line or line.startswith((b'#', b'^')):
                    continue
                oid, _, ref = line.partition(b' ')
                if not OID.fullmatch(oid) or not ref:
                    raise ValueError('invalid packed refs')
                if ref == os.fsencode(name):
                    return SimpleNamespace(returncode=0)
            return SimpleNamespace(returncode=1)
        if OID.fullmatch(value):
            return SimpleNamespace(returncode=0)
        if not value.startswith(b'ref: refs/'):
            break
        ref = value[5:]
        if (re.search(rb'[\x00-\x20\x7f~^:?*\\\[]', ref) or b'..' in ref or b'@{' in ref
                or any(not part or part.startswith(b'.') or part.endswith(b'.lock') for part in ref.split(b'/'))
                or ref.endswith(b'.')):
            break
        name = os.fsdecode(ref)
    raise ValueError('cannot read HEAD')


def missing(root):
    # Only a genuinely absent record means "never". A linked directory,
    # unreadable record, broken disk or non-directory parent is uncertain.
    try:
        folder = directory(Path(root).parts[1:], TRAVERSE)
    except FileNotFoundError:
        return True
    try:
        for name in ('.git', 'smff', 'create.json'):
            mode = os.stat(name, dir_fd=folder, follow_symlinks=False).st_mode
            if name == 'create.json' or stat.S_ISLNK(mode):
                return False
            if not stat.S_ISDIR(mode):
                return name == '.git' and stat.S_ISREG(mode)  # worktree
            child = os.open(name, FLAGS | os.O_DIRECTORY | TRAVERSE, dir_fd=folder)
            os.close(folder)
            folder = child
    except FileNotFoundError:
        return True
    finally:
        os.close(folder)


load_record = files.load
raw_runs = files.runs


def load(root, expected):
    if root != expected:
        raise ValueError('the folder changed')
    record = load_record(root)
    # A previous failure to read Git is not a trusted setting or hook.
    saved = [pair for pair in record['git'] if isinstance(pair, list) and len(pair) == 2
             and isinstance(pair[0], str) and not pair[0].startswith('.git')]

    def changes(folder):
        # Compare original pairs before masking names. files.look calls
        # look._open on the value, so never mask the joined line again.
        return [[redact(look.visible(name)), value] for name, value in raw_runs(folder)
                if [name, value] not in saved]

    files.runs = changes
    record['git'] = []
    return record


files.walk = walk
files.get = get
create._git = head


def inspect_step(root):
    special.clear()
    files.load = lambda selected: load(selected, root)
    try:
        if missing(root):
            return dict(root=root, never=True)
        said = create.told(root)[0]
        if said['root'] != root:
            raise ValueError('the folder changed')
        return dict(said, can=panel_create._can(said))
    except (ValueError, OSError) as error:
        return failure(root, error)


def failure(root, error):
    return dict(panel_create.NONE, root=root, why=look.visible(redact(str(error)))[:2000], can=[])


if len(sys.argv) > 2:
    try:
        answer = json.dumps(inspect_step(sys.argv[2]), allow_nan=False)
    except (ValueError, TypeError, RecursionError) as error:
        answer = json.dumps(failure(sys.argv[2], error), allow_nan=False)
    print(answer, flush=True)
