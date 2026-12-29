"""Private, one-request interpreter. Loaded after look.py, never from a project."""
import hashlib
import io
import signal
import time
from types import SimpleNamespace
import panel_actions as actions
import panel_create
import panel_decide
import panel_documents
import panel_framework
import panel_git
import panel_list
import panel_run
import panel_update
import inventory
import optional
from panel_run import Refused

# Only the fixed table and the two installed modules. No imports from a
# project and no export, render, checkout or command during confirmation.
CORE = {'approve', 'start', 'verify', 'verify-again', 'answer', 'add', 'remove', 'plan', 'update',
        'modules-plan', 'modules', 'undo', 'take', 'keep'}
BUILD = str(actions.HERE)
LIMIT = 128 * 1024 * 1024
panel_git.QUIET.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1')


class PreparationTimeout(BaseException):
    """Pass through readers that convert ValueError and OSError to data."""


def timed_preparation(run):
    def expired(*_):
        # The reader may already hold its lock.
        for child in list(panel_git._RUNNING['now']):
            panel_git.kill(child)
        raise PreparationTimeout

    def checked(*args):
        signal.signal(signal.SIGALRM, expired)
        signal.alarm(25)
        try:
            return run(*args)
        except PreparationTimeout:
            raise Refused('slow') from None
        finally:
            signal.alarm(0)
    return checked


def digest(value):
    return hashlib.sha256(json.dumps(value).encode()).hexdigest()


def regular(path, limit=LIMIT):
    path = Path(path)
    parent = directory(path.parts[1:-1], TRAVERSE)
    try:
        info = os.stat(path.name, follow_symlinks=False, dir_fd=parent)
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            raise Refused('changed')
        fd = os.open(path.name, os.O_RDONLY | FLAGS, dir_fd=parent)
    finally:
        os.close(parent)
    with os.fdopen(fd, 'rb') as stream:
        if not os.path.samestat(info, os.fstat(fd)):
            raise Refused('changed')
        data = stream.read(limit + 1)
        if len(data) != info.st_size or os.fstat(fd).st_ctime_ns != info.st_ctime_ns:
            raise Refused('changed')
        return data


def identity(path):
    item = os.lstat(path)
    if os.path.realpath(path) != str(path) or not stat.S_ISDIR(item.st_mode):
        raise Refused('gone')
    return item.st_dev, item.st_ino


def config_file():
    path = Path(panel_list.path())
    return Path(os.path.realpath(path.parent)) / path.name


def list_file(path, mode):
    # Keep panel_list's format and errors without a second, following open.
    if mode != 'rb' or path != panel_list.path():
        raise Refused('changed')
    # As in panel_list._save, follow the person's list. The turn still
    # lives beside the original name. Reopen the target without links.
    return io.BytesIO(regular(os.path.realpath(path, strict=True), panel_list.LARGEST))


panel_list.open = list_file


def project_paths():
    try:
        return panel_list.listed() or [issued['started']]
    except ValueError:
        # A torn list must not strand a known order. A valid list always wins.
        if request['action'] == 'order-stop' and issued.get('cached'):
            return issued['cached']
        raise


def roots():
    # A cached alias cannot authorize a different folder. A direct match
    # requires no stat of an unrelated project on a sleeping disk.
    paths = project_paths()
    root = request['project']
    if root in paths and os.path.realpath(root) == root:
        return [root]
    return [root] if any(os.path.realpath(p) == root for p in paths) else []


def origin():
    source = panel_framework.origin(issued['started'])
    if source is None:
        raise Refused('release')

    def existing(again=True):
        commit = panel_git.tips(source.checkout).get(source.main)
        if not commit:
            raise Refused('release')
        folder = source.base / commit / 'release'
        if str(folder) != request.get('release'):
            raise Refused('moved')
        identity(folder)
        if panel_framework._seal(folder) != regular(folder.parent / 'seal', 100).decode():
            raise Refused('release')
        return commit, folder, set(inventory.load(folder)['files'])
    source.made = existing
    return source


def listed(kind, root):
    if kind == 'project':
        return roots()
    if kind not in issued['names']:
        return []
    key = {'looked': 'project', 'before modules': 'modules', 'modules plan': 'plan', 'take': 'file', 'keep': 'file'}.get(kind, kind)
    return [request.get(key)]


def git_marker(folder, paths_only=False):
    own = Path(folder) / '.git'
    if os.path.lexists(own):
        return own
    # Only an explicitly nested project inherits its enclosing repository.
    # A missing worktree pointer must not turn it into a nested project.
    if not paths_only and (issued.get('git') is False and str(folder) == request['project']
                      and (issued.get('log') or '').endswith('/smff')):
        for parent in own.parent.parents:
            if os.path.lexists(parent / '.git'):
                return parent / '.git'
    return own


def repository(folder, *, paths_only=False, stopping=False):
    """The common directory and a reciprocal worktree registration, if any."""
    own = Path(folder) / '.git' if stopping else git_marker(folder, paths_only)
    if not os.path.lexists(own):
        return None, None
    if os.path.isdir(own):
        common, admin = own, None
    else:
        text = os.fsdecode(regular(own, 8192)).rstrip('\r\n')
        if not text.startswith('gitdir: '):
            raise Refused('gone')
        admin = Path(os.path.abspath(own.parent / text[8:]))
        identity(admin)
        if admin.parent.name == 'worktrees' or os.path.lexists(admin / 'commondir'):
            common = admin.parent.parent
            if admin.parent.name != 'worktrees':
                raise Refused('layout')
            for name, target in [('commondir', common), ('gitdir', own)]:
                link = os.fsdecode(regular(admin / name, 8192)).rstrip('\r\n')
                if Path(os.path.abspath(admin / link)) != target:
                    raise Refused('gone')
        else:
            # A submodule or separate Git directory has no backlink.
            common, admin = admin, None
            if paths_only:
                # A stray "gitdir: .." must not exclude the whole home.
                regular(common / 'HEAD', 8192)
    identity(common)
    if stopping:
        # order_record.place opens smff/orders without following links.
        # Neither the index, config nor refs decide which process to stop.
        return common, admin
    # PATH exclusion only reads worktree registrations. A different
    # project's refs, hooks or config should not gate this project.
    names = ('worktrees',) if paths_only else ('config', 'config.worktree', 'smff', 'objects', 'refs', 'HEAD', 'worktrees')
    for name in names:
        if (common / name).is_symlink():
            raise Refused('changed')
    if not paths_only and admin is None and common != own:
        try:
            found = panel_git.repository(own.parent)
            top = os.fsdecode(panel_git.run(own.parent, 'rev-parse', '--show-toplevel')[:-1])
        except (OSError, ValueError) as error:
            raise Refused('layout') from error
        if found != (common, False) or os.path.realpath(top) != str(own.parent):
            raise Refused('layout')
    return common, admin


def add(name, given):
    if name == 'add':
        return dict(started=os.path.realpath(issued['started']))
    if name == 'remove':
        return {}
    root = given['project']
    identity(root)
    common = repository(root)[0]
    if issued['log'] and Path(issued['log']) != (common / 'smff' if common else Path(root) / '.harness'):
        raise Refused('gone')
    if name in ('approve', 'start'):
        folder = issued['feature']['worktree']
        if folder != root:
            identity(folder)
            if (not common or repository(folder)[0] != common or
                    not any(row['path'] == folder and row['there'] for row in panel_git.worktrees(root))):
                raise Refused('gone')
    return decisions.add(name, given)


def check(name, given):
    root = given['project']
    if name == 'add':
        if root in panel_list.listed():
            raise Refused('done')
        found = clean(look.look(root))
        mark = digest([found.get(k) for k in ('folder', 'place', 'programs', 'hooks', 'why')])
        if mark != issued['looked'] or found.get('can') != 'add':
            raise Refused('gone')
    return decisions.check(name, given)


def prepare():
    global decisions
    if request.get('action') not in CORE | enabled():
        raise Refused('action')
    root = request.get('project')
    if not isinstance(root, str):
        raise Refused('request')
    feature = issued['feature']
    raw = dict(git=issued['git'], features=[feature] if feature else [], worktrees=issued['trees'] or [], log=issued['log'])
    held = {}
    if issued['report']:
        report = issued['report']
        held[report['row']['id']] = (report['path'], report['row'], root)
    projects = SimpleNamespace(started=issued['started'], known={root: (None, raw)}, held=held, origin=origin, listed=listed, changed=lambda _: None)
    decisions = panel_decide.Decisions(projects, panel_update.Updates(projects))
    part = parts_for(projects)
    table = actions.Actions(part.listed, part.check, decisions.ended, part.add)
    shown = table.confirm(request)
    ready = table.ready[shown['code']]
    if log := ready.given.get('log'):
        # Bind the personal cache alias once. The seal and the no-follow
        # writer use this same path, even if the alias is redirected later.
        cache = Path(os.environ.get('XDG_CACHE_HOME') or Path.home() / '.cache')
        if Path(log).is_relative_to(cache / 'harness-verify'):
            ready.given['log'] = str(Path(os.path.realpath(cache)) / Path(log).relative_to(cache))
    return ready, shown


def link_target(path):
    try:
        return os.path.realpath(path, strict=True)
    except FileNotFoundError:
        # A dormant hook or optional tool must stay absent until launch.
        return None
    except OSError as error:
        raise Refused('changed') from error


def seal_digest(parts):
    # _allow can insert the two worktree steps in either order. Lists
    # (notably argv) stay ordered. /look uses the original digest above.
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()


def seal(ready, shown):
    # Bind the actual argv and stdin, not just their visible representations.
    parts = [ready.action, ready.project, ready.where, ready.folder, ready.command, ready.text, ready.given,
             {key: value for key, value in shown.items() if key != 'code'}, ready.minutes, ready.what]
    left = LIMIT
    count = 0
    marks, links = {}, {}

    def include(path, *, omit=None):
        nonlocal left, count
        path = Path(path)
        if path in marks:
            return
        if not path.is_absolute() or '..' in path.parts or os.path.realpath(path.parent) != str(path.parent):
            raise Refused('changed')
        count += 1
        if count > 50000:
            raise Refused('inputs')
        try:
            item = path.lstat()
        except FileNotFoundError:
            marks[path] = None
            parts.append([str(path), None])
            return
        marks[path] = item.st_ctime_ns
        parts.append([str(path), item.st_dev, item.st_ino, item.st_mode])
        if stat.S_ISLNK(item.st_mode):
            # Capture the spelling even if two links resolve to the same
            # program. Read target bytes only by a fresh no-follow open.
            parent = directory(path.parts[1:-1], TRAVERSE)
            try:
                text = os.readlink(path.name, dir_fd=parent)
                target = link_target(path)
            except OSError as error:
                raise Refused('changed') from error
            finally:
                os.close(parent)
            links[path] = target
            parts.append([text, target])
            if target is not None:
                include(target, omit=omit)
        elif stat.S_ISDIR(item.st_mode):
            fd = directory(path.parts[1:], os.O_RDONLY)
            try:
                with os.scandir(fd) as entries:
                    names = []
                    for entry in entries:
                        if entry.name == omit:
                            continue
                        if len(names) >= 50000:
                            raise Refused('inputs')
                        names.append(entry.name)
            finally:
                os.close(fd)
            for name in sorted(names):
                include(path / name)
        else:
            if item.st_size > left:
                raise Refused('inputs')
            data = regular(path, left)
            left -= len(data)
            parts.append(hashlib.sha256(data).hexdigest())

    root, folder = Path(ready.project), Path(ready.folder)
    parts.append(identity(folder))
    if ready.action not in ('remove', 'create') or os.path.lexists(root):
        parts.append(identity(root))
    if ready.action == 'order-stop':
        # The stop adapter enters orders.py directly, even in the build checkout.
        include(Path(BUILD) / '.agents/lib')
    else:
        include(Path(BUILD) / '.agents')
        if folder != Path(BUILD):
            include(folder / '.agents')
        include(folder / inventory.INVENTORY)
        if not Path(ready.command[1]).is_file():
            raise Refused('tool')
    if ready.action in ('approve', 'start'):
        # A previous queued start may have rewritten the list. Validate
        # it again, including uniqueness, and bind just this entry.
        path = folder / panel_decide.FEATURE_LIST
        marks[path] = path.lstat().st_ctime_ns
        entry = panel_decide.find_feature(json.loads(regular(path, panel_files.LIST)), ready.given['id'])
        parts.append(entry)
        include(folder / 'hooks')
        include(folder / '.githooks')
        spec = Path(panel_decide.spec_directory(str(folder), entry))
        if spec.parent != folder / 'specs':
            raise Refused('name')
        include(spec)
        manifest = json.loads(regular(os.path.realpath(folder / panel_files.MANIFEST, strict=True), look.LIST))
        if policy := manifest.get('team_policy'):
            if not isinstance(policy, str) or Path(policy).is_absolute():
                raise Refused('name')
            include(folder / policy)
            include(folder / 'progress/work' / (entry['name'] + '.json'))
    if ready.action == 'answer':
        report = Path(issued['report']['path'])
        if report.parent != Path(issued['log']) / 'reports' or not panel_documents.NAME.fullmatch(report.name):
            raise Refused('name')
        include(report)
        if not report.is_file():
            raise Refused('gone')
    if ready.action in panel_update.WAITS:
        include(root / inventory.INVENTORY)
        include(root / '.agents')
        names = set(inventory.load(root)['files'])
        if 'release' in ready.given:
            release = Path(ready.given['release'])
            include(release)
            names.update(inventory.load(release)['files'])
        if ready.action in panel_update.NEWER:
            render = optional.gate('fleet', 'update_render')
            names.add(render.RECORD)
            for places in render.render_record.PLACES.values():
                names.update(places)
        if ready.action == 'undo':
            backups = root / '.harness/backups'
            include(backups)
            for journal in backups.glob('*/journal.json'):
                names.update(item['path'] for item in json.loads(regular(journal))['actions'])
        if 'file' in ready.given:
            names.add(ready.given['file'])
        for name in sorted(names):
            if not name or Path(name).is_absolute() or '..' in Path(name).parts or Path(name) == Path('.'):
                raise Refused('name')
            include(root / name)
        if ready.action == 'take':
            try:
                current = hashlib.sha256(regular(root / ready.given['file'])).hexdigest()
            except FileNotFoundError:
                current = 'absent'
            if current != ready.given['current']:
                raise Refused('changed')
    if ready.action.startswith('verify'):
        include(root / 'check.sh')
    extra = optional_inputs(ready, parts, include)
    if ready.action not in ('remove', 'create', 'order-stop'):
        for place in sorted({root, folder, *extra} - {Path(BUILD)}):
            common, admin = repository(place)
            marker = git_marker(place)
            if marker != place / '.git':
                include(place / '.git')
            if common != marker:
                include(marker)
            if common:
                parts.append([str(common), identity(common)])
            if admin:
                for name in ('HEAD', 'gitdir', 'commondir', 'config.worktree'):
                    include(admin / name)
            if common:
                for name in ('config', 'config.worktree', 'HEAD', 'refs', 'packed-refs', 'hooks',
                             'smff/create.json', 'objects/info/alternates', 'info/attributes'):
                    include(common / name)
    if ready.action == 'add':
        include(root / panel_files.MANIFEST)
        include(root / inventory.INVENTORY)
    # A program read near the beginning must still be the same at launch.
    result = seal_digest(parts)
    for path, before in marks.items():
        try:
            now = path.lstat().st_ctime_ns
        except FileNotFoundError:
            now = None
        if now != before or (path in links and link_target(path) != links[path]):
            raise Refused('changed')
    return result


def confirm():
    ready, shown = prepare()
    ticket = dict(seal=seal(ready, shown), made=ready.made, what=ready.what, where=ready.where, code=shown['code'],
                  feature=ready.feature)
    return dict(preview=shown, ticket=ticket)
