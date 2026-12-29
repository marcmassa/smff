"""What git says of a project, for the panel.

Git only reads here: no lock, index, monitor, hook, signature or fetch. A project is not trusted: what git prints, and its time,
have a limit. ValueError says in one line why there is nothing. A time is in seconds since 1970, or None when it is not known.
"""
from contextlib import suppress
import os
from pathlib import Path
import re
import signal
import subprocess
import tempfile
import threading
import time

import optional
from panel_lines import COMMITS, Lines

SECONDS = 20  # for one git command
LARGEST = 64 * 1024 * 1024  # bytes that one git command can print
WATCHED, ROOM, AGAIN = 50000, 10 ** 6, 120  # files that are looked at without git, of a worktree and of all; seconds until git looks all the same
BRANCHES, WORKTREES, AHEAD, FILES = 500, 50, 5000, 5000
LATEST = 253402300799  # the last second of the year 9999
MAIN_LINES = ('main', 'master')
GIT = ('git', '--no-pager', '--literal-pathspecs', '-c', 'core.fsmonitor=false', '-c', 'core.hooksPath=/dev/null',
       '-c', 'core.preloadIndex=false', '-c', 'log.showSignature=false', '-c', 'safe.bareRepository=explicit')
# Without a protocol that is allowed, a clone with missing objects cannot ask for them.
QUIET = {'GIT_OPTIONAL_LOCKS': '0', 'GIT_NO_LAZY_FETCH': '1', 'GIT_ALLOW_PROTOCOL': '', 'GIT_TERMINAL_PROMPT': '0', 'LC_ALL': 'C'}
# Control characters but the end of a line, marks without width or of direction, and halves of a character.
HIDDEN = re.compile('[\x00-\x09\x0b-\x1f\x7f-\x9f\xad؜​‌‎‏ -‮⁠-⁯\ud800-\udfff' '﻿\U000e0000-\U000e007f]')
MERGED = re.compile(r"Merge (?:remote-tracking )?branch(?:es)? '(?:origin/)?([^']+)'|"
                    r'Merge pull request #\d+ from [^/\s]+/(\S+)|Merged in (\S+) \(pull request #\d+\)')
DIGEST = re.compile(rb'"spec_digest"\s*:\s*"([0-9a-f]{64})"')
_LOCK, _RUNNING = threading.Lock(), {'now': set(), 'stopped': False}  # the git commands of this process
ORDERS = optional.report('orders', 'order_files')
_KEPT, _FACTS = {}, {}  # folder of a worktree -> as `changes` leaves it; of a project -> (its marks, what git said)
_READ = {}  # git folder of a repository -> its last history: a commit never changes


def clean(text, limit=200, lines=False):
    """Text of a project, cut, and without the characters that change how the rest is shown; in one line, unless
    `lines` lets it keep its ends of line."""
    text = HIDDEN.sub(' ', text[:limit])
    return text if lines else text.replace('\n', ' ')


def stop():
    """Ends every git command that runs, and lets no other begin: the panel is closing."""
    with _LOCK:
        _RUNNING['stopped'] = True
        for process in _RUNNING['now']:
            kill(process)


def kill(process):
    with suppress(OSError):
        os.killpg(process.pid, signal.SIGKILL)


def run(root, *args, passes=(0,), **settings):  # `settings`, of its environment
    if ORDERS and args[0] in ('status', 'archive'):  # they run a filter
        ORDERS.safe(root)
    environment = {key: value for key, value in os.environ.items() if not key.startswith('GIT_')}
    with tempfile.TemporaryFile() as errors:
        try:
            with _LOCK:
                if _RUNNING['stopped']:
                    raise ValueError('the panel is closing')
                process = subprocess.Popen(GIT + ('-C', str(root)) + args, env=dict(environment, **QUIET, **settings), stderr=errors,
                                           stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, start_new_session=True)
                _RUNNING['now'].add(process)
        except FileNotFoundError:
            raise ValueError('git is not installed')
        late = threading.Timer(SECONDS, kill, (process,))
        late.start()
        try:
            said = process.stdout.read(LARGEST + 1)
            if len(said) > LARGEST:
                kill(process)
            code = process.wait()
        finally:
            late.cancel()
            process.stdout.close()
            with _LOCK:
                _RUNNING['now'].discard(process)
        if len(said) > LARGEST:
            raise ValueError('git {} says more than {} MB'.format(args[0], LARGEST >> 20))
        if code == -signal.SIGKILL:
            raise TimeoutError('git {} took more than {} seconds'.format(args[0], SECONDS))
        if code not in passes:
            errors.seek(0)
            why = [line for line in errors.read(4000).decode('utf-8', 'replace').splitlines() if line.strip()]
            raise ValueError(clean(re.sub('^(fatal|error): ', '', why[0])) if why else 'git {} fails'.format(args[0]))
    return said


def _text(said):
    return clean(said.decode('utf-8', 'backslashreplace'))


def repository(root):
    """(the git folder that its worktrees share, whether the project is only a folder of another one's repository);
    None without git."""
    try:
        inside, up, common = run(root, 'rev-parse', '--is-inside-work-tree', '--show-cdup', '--git-common-dir').split(b'\n', 2)
    except ValueError as error:
        if 'not a git repository' in str(error) and not os.path.lexists(str(Path(root) / '.git')):
            return None
        raise
    if inside != b'true':
        raise ValueError('its git repository has no working tree here')
    return (Path(root) / os.fsdecode(common[:-1])).resolve(), bool(up)


def tips(root):
    """{branch: its last commit}, of this machine only."""
    said = run(root, 'for-each-ref', '--format=%(objectname) %(refname:lstrip=2)', 'refs/heads').splitlines()
    return {_text(name): commit.decode() for commit, _, name in (line.partition(b' ') for line in said)}


def main_line(branches):
    return next((name for name in MAIN_LINES if name in branches), None)


def worktrees(root):
    """[{path, name, branch, head, there}]: a worktree without a branch has None, and one whose folder is gone is not there."""
    try:
        said = run(root, 'worktree', 'list', '--porcelain', '-z').split(b'\0')
    except ValueError:  # before git 2.36
        said = run(root, 'worktree', 'list', '--porcelain').split(b'\n')
    found = []
    for line in said:
        word, _, value = line.partition(b' ')
        if word == b'worktree':
            path = os.fsdecode(value)
            found.append({'path': path, 'name': _text(os.path.basename(value)), 'branch': None, 'head': None, 'there': os.path.isdir(path)})
        elif word == b'HEAD' and value.strip(b'0'):
            found[-1]['head'] = value.decode()
        elif word == b'branch':
            found[-1]['branch'] = _text(value[len(b'refs/heads/'):])
        elif word == b'bare':
            found.pop()
    return found


def _refs(common):
    """What another commit of a branch or of a worktree, a new one or one that is gone, changes in the git folder: git
    writes each file apart and puts it in its place, which marks the folder."""
    trees = str(common / 'worktrees')
    each = sorted(os.listdir(trees))[:FILES] if os.path.isdir(trees) else ()
    return _state([*(common / name for name in ('HEAD', 'config', 'packed-refs', 'reftable', 'shallow')), trees, *(
        os.path.join(trees, tree, one) for tree in each for one in ('.', 'gitdir', 'reftable')), *(here for here, _, _ in os.walk(str(common / 'refs/heads')))])


def facts(root):
    """(what `repository` gives, `tips`, `worktrees`), asked to git only when the git folder has changed."""
    marks = lambda found: (_state([os.path.join(root, '.git')]), _refs(found[0][0]), [os.path.isdir(tree['path']) for tree in found[2]])  # noqa: E731
    known = _FACTS.get(root)
    if known is None or known[0] != marks(known[1]):
        found = repository(root)
        if found is None or found[1]:
            return found, {}, []
        before = _refs(found[0])
        found = found, tips(root), worktrees(root)
        now = marks(found)
        if now[1] != before:
            return found  # it changed while it was read
        known = _FACTS[root] = now, found
    found, branches, trees = known[1]
    return found, dict(branches), [dict(tree) for tree in trees]


def _git_folder(path):
    """Where a worktree has its index. ValueError when it is in two files: git marks the second one as used each time it reads it."""
    own = Path(path) / '.git'
    if not own.is_dir() and not (own.is_file() and own.stat().st_size < 5000):
        raise ValueError('its .git is not a file of git')
    folder = own if own.is_dir() else Path(path) / own.read_text(encoding='utf-8', errors='surrogateescape')[8:].rstrip('\n')
    if any(folder.glob('sharedindex.*')):
        raise ValueError('its index is split: git writes in it to look at the files')
    return folder


def _state(paths):
    """A number that is another when one of these files or folders is."""
    found = []
    for path in paths:
        try:
            said = os.lstat(path)
            found.append((said.st_ino, said.st_mtime_ns, said.st_ctime_ns))
        except (OSError, ValueError):
            found.append(None)
    return hash(tuple(found))


def _settings(path):
    """Where the settings and the rules of ignored files of the person and of the machine are, or would be."""
    said = run(path, 'config', '--list', '--show-origin', '--includes', '-z').split(b'\0')
    own = os.path.join(os.environ.get('XDG_CONFIG_HOME') or os.path.expanduser('~/.config'), 'git')
    named = [one[5:] for one in said if one.startswith(b'file:')] + [
        one.partition(b'\n')[2] for one in said if one.startswith((b'core.excludesfile\n', b'core.attributesfile\n'))]
    return {os.path.expanduser('~/.gitconfig'), *(os.path.join(own, name) for name in ('config', 'ignore', 'attributes')),
            *(os.path.join(path, os.path.expanduser(os.fsdecode(name))) for name in named)}


def _watched(path, folder, names):
    """All that `git status` looks at: the files of the index, those of `names`, their folders and those that git does not know, where a
    new file would be, and what says which are ignored. None when it is too much, or there is a submodule."""
    said = run(path, 'ls-files', '-s', '-z').split(b'\0')
    files = {os.fsdecode(one.partition(b'\t')[2]) for one in said} | names
    if len(files) > WATCHED or any(one.startswith(b'160000') for one in said):
        return None
    folders = set()
    for name in files:
        name = os.path.dirname(name)
        while name not in folders:
            folders.add(name)
            name = os.path.dirname(name)
    for name in map(os.fsdecode, run(path, 'ls-files', '-o', '--directory', '--exclude-standard', '-z').split(b'\0')):
        for here, inner, _ in os.walk(os.path.join(path, name)) if name.endswith('/') else ():
            folders.update(os.path.relpath(one, path) for one in (here, *(os.path.join(here, name) for name in inner)))  # one may be closed to us
            if len(folders) > WATCHED:
                return None
            if os.path.lexists(os.path.join(here, '.git')):
                inner[:] = []  # another repository, or a worktree of this one
    common = folder.parent.parent if (folder / 'commondir').is_file() else folder
    ignores = [name for name in (os.path.join(one, '.gitignore') for one in folders) if os.path.lexists(os.path.join(path, name))]
    return sorted({str(folder / 'index'), str(folder / 'config.worktree'), *(str(common / name) for name in ('config', 'info/exclude', 'info/attributes')),
                   *_settings(path), *(os.path.join(path, name) for name in {*files, *folders, *ignores})})


def changes(path, others=(), head=None):
    """What `_changes` gives. Git is asked again only when something that it looks at is another; then twice, for what
    changes while it looks."""
    now = time.monotonic()
    folder, about = _git_folder(path), (sorted(others), head, now // AGAIN)
    known = _KEPT.get(path)
    same = known and known['about'] == about and known['state'] == _state(known['watched'])
    if known:
        known['asked'] = now
    if same and known['sure']:
        return known['said']
    said = _changes(path, others)
    if same and not known['watched']:
        return said  # it is too much, or has a submodule: git is always asked
    watched = _watched(path, folder, said[0]) or []
    if same and said[0] == known['said'][0] and watched == known['watched']:
        known.update(said=said, sure=True)
        return said
    for name, one in list(_KEPT.items()):  # worktrees come and go
        if now - one['asked'] > AGAIN:
            _KEPT.pop(name, None)
    if sum(len(one['watched']) for name, one in list(_KEPT.items()) if name != path) + len(watched) > ROOM:
        watched = []
    _KEPT[path] = {'about': about, 'watched': watched, 'state': _state(watched), 'said': said, 'sure': False, 'asked': now}
    return said


def _changes(path, others):
    """({name of each uncommitted file}, the time of the last edit among them), but the folders of `others`: worktrees."""
    said = run(path, 'status', '--porcelain=v1', '-z', '--untracked-files=all', '--find-renames', '--ignore-submodules=dirty')
    names, entries = set(), iter(said.split(b'\0'))
    for entry in filter(None, entries):
        names.add(os.fsdecode(entry[3:]))
        if b'R' in entry[:2] or b'C' in entry[:2]:
            next(entries)  # the name that it had: it is one file
    names -= {os.path.relpath(other, path) + '/' for other in others}
    times, now = [], time.time() + 1
    for name in sorted(names)[:FILES]:
        with suppress(OSError):
            times.append(os.lstat(os.path.join(path, name)).st_mtime)
    return names, max((int(at) for at in times if at <= now), default=None)


def _moment(said):
    return int(said) if said.isdigit() and int(said) <= LATEST else None


def _commits(root, heads):
    said = run(root, 'log', '-z', '--max-count={}'.format(COMMITS), '--encoding=UTF-8', '--format=%H%x00%P%x00%ct%x00%B',
               '--branches', *heads, '--').split(b'\0')
    found = []
    for commit, parents, at, text in zip(*[iter(said)] * 4):
        found.append({'id': commit.decode(), 'parents': parents.decode().split(), 'at': _moment(at), 'on': None, 'merge': None,
                      'text': clean(text[:4000].decode('utf-8', 'replace').strip(), 1000, lines=True)})
    return found


def _shallow(common):
    """The commits whose parents a clone with part of the history does not have."""
    path = os.path.join(str(common), 'shallow')
    if not os.path.isfile(path):
        return set()
    with open(path, 'rb') as listed:
        return set(listed.read(LARGEST).decode('ascii', 'replace').split())


def _history(root, common, branches, heads):
    commits, shallow = _commits(root, heads) if branches or heads else [], _shallow(common)
    lines, main, merges, open_ = Lines(commits, shallow), main_line(branches), [], []
    times = {name: lines.known[tip]['at'] or 0 if tip in lines.known else 0 for name, tip in branches.items()}
    by_tip = {tip: name for name, tip in branches.items() if name != main}
    for commit in reversed(lines.first_parents(branches.get(main))[0]):
        lines.on[commit] = main
        for side in lines.known[commit]['parents'][1:]:
            held, said = lines.held(side), lines.known[commit]
            named = MERGED.match(said['text'])
            merges.append({'commit': commit, 'at': said['at'], 'text': said['text'], 'tip': side, 'commits': len(held),
                           'branch': next(filter(None, named.groups())) if named else by_tip.get(side), 'first': lines.start(side)})
            lines.on.update(dict.fromkeys(held, main))
            for one in (commit, *held):
                lines.known[one]['merge'] = commit
    for name in sorted(branches, key=lambda name: (name != main, -times[name]))[:BRANCHES]:
        tip = branches[name]
        held = lines.held(tip, AHEAD) if name != main else ()
        open_.append((held, {'name': name, 'tip': tip, 'at': times[name] or None, 'commits': len(held) if len(held) <= AHEAD else None,
                             'first': lines.start(tip) if main and held else None}))
    for held, branch in sorted(open_, key=lambda item: len(item[0])):
        for commit in held:
            lines.on.setdefault(commit, branch['name'])
    for commit in commits:
        commit['on'] = lines.on.get(commit['id'])
    return {'commits': commits, 'branches': [branch for _, branch in open_], 'merges': merges[::-1],
            'left': max(0, len(branches) - BRANCHES),
            'cut': bool(shallow) or any(parent not in lines.known for commit in commits for parent in commit['parents'])}


def _approvals(root, heads):
    """{digest of a spec: (the first commit whose list of features has it, its time)}."""
    said, found, commit = run(root, 'log', '-p', '-U0', '--no-ext-diff', '--no-textconv', '--no-color', '--format=%x00%H %ct',
                              '--branches', *heads, '--', 'feature_list.json'), {}, None
    for line in said.splitlines():  # from the newest commit to the oldest, which stays
        if line.startswith(b'\0'):
            commit, _, at = line[1:].partition(b' ')
            commit = commit.decode(), _moment(at)
        elif line.startswith(b'+'):
            found.update((digest.decode(), commit) for digest in DIGEST.findall(line))
    return found


def sides(root, commits):
    """{commit: the one that it merges}, of commits that no branch holds: a merge that failed never got to the main line."""
    said = run(root, 'log', '--no-walk', '--ignore-missing', '--format=%H %P', *commits, '--').decode().splitlines()
    return {one[0]: one[2] for one in map(str.split, said) if len(one) > 2}


def history(root, now, digests):
    """The commits of every branch and worktree, newest first, the branches, and the merges into the main line from the
    newest; and in `approvals` where each of `digests` was committed. It is read again only when a branch has moved."""
    branches, heads, _ = state = now['branches'], now['heads'], _state([os.path.join(str(now['common']), 'shallow')])
    last = _READ.get(now['common'], {'approvals': {}})
    if last.get('state') != state:
        last = dict(_history(root, now['common'], branches, heads), state=state, approvals=last['approvals'], searched=False, unread=None)
    if not last['searched'] and set(digests) - set(last['approvals']) and last['commits']:
        try:
            last.update(approvals=_approvals(root, heads), searched=True, unread=None)
        except (ValueError, TimeoutError) as error:  # the commits are known all the same
            last.update(searched=isinstance(error, ValueError), unread=str(error))
    _READ[now['common']] = last
    return last
