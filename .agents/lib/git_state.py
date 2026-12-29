"""Read-only Git queries that bind workflow records to real candidate revisions, and what each worktree shares."""
from datetime import datetime
import hashlib
import io
import os
from pathlib import Path
import re
import subprocess

OBJECT_ID = re.compile(r'^[0-9a-f]{40}(?:[0-9a-f]{24})?$')
VERIFICATION_MARK = '.harness/verification-tree'  # verify.py leaves it in the tree where it checks a commit
GIT_LOCATION = ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE', 'GIT_OBJECT_DIRECTORY', 'GIT_COMMON_DIR',
                'GIT_ALTERNATE_OBJECT_DIRECTORIES', 'GIT_PREFIX', 'GIT_NAMESPACE', 'GIT_QUARANTINE_PATH')  # what a hook is given
MOMENT = '%Y-%m-%dT%H:%M:%SZ'  # a time in UTC, in the activity log
RUNS = re.compile(  # `name\nvalue` of a setting that runs a program or brings other settings, by its last word: also in a section that is not known
    r'(?:pager\..+|(?:include|includeif\..+|mergetool\..+|difftool\..+)\.path|protocol\.(?:.+\.)?allow|url\.ext::.*|.+\.(?:fsmonitor|hookspath|sshcommand|pager|editor|askpass|gitproxy|alternaterefscommand|'
    r'helper|program|defaultkeycommand|clean|smudge|process|external|command|cmd|textconv|driver|difffilter|packobjectshook|recentobjectshook|uploadpack|receivepack|vcs))\n(?s:.*)|'
    r'(?:alias\..+|submodule\..+\.update)\n!(?s:.*)|.*\next::(?s:.*)')


def _git(root, *args, **more):
    environment = {key: value for key, value in os.environ.items() if not key.startswith('GIT_')}
    return subprocess.run(['git', '--literal-pathspecs', '-C', str(root), *args], env=environment, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **more)


def runs(*roots):
    return [one for root in {*roots} for one in _git(root, 'config', '--list', '-z').stdout.decode('utf-8', 'surrogateescape').split('\0') if RUNS.fullmatch(one + '\n')]


def common_folder(root):
    """The git folder that every worktree of the repository of `root` shares; None without git."""
    found = _git(root, 'rev-parse', '--git-common-dir').stdout.decode('utf-8', 'surrogateescape').removesuffix('\n')
    return (Path(root) / found).resolve() if found else None


def repository(root, common=None):
    """The main worktree of the repository `root` belongs to, the same for all its worktrees."""
    common = common or common_folder(root) or Path(root).resolve() / '.git'
    return common.parent if common.name == '.git' else common


def verification_place(root, common=None):
    """Where the commits of a repository are verified, unless HARNESS_VERIFY_DIR says another place."""
    cache, identity = Path(os.environ.get('XDG_CACHE_HOME') or Path.home() / '.cache'), repository(root, common)
    digest = hashlib.sha256(str(identity).encode()).hexdigest()[:10]
    return cache / 'harness-verify' / '{}-{}'.format(identity.name, digest)


def in_verification_tree(root):
    return (Path(root) / VERIFICATION_MARK).is_file()


def process_start(pid):
    """When a process of this machine started, as a MOMENT; None when there is none. `ps` can vary by a second."""
    try:
        said = subprocess.run(['ps', '-o', 'lstart=', '-p', str(pid)], env=dict(os.environ, LC_ALL='C', TZ='UTC0'),
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, universal_newlines=True).stdout
        return datetime.strptime(said.strip(), '%a %b %d %H:%M:%S %Y').strftime(MOMENT)
    except (OSError, ValueError):
        return None


def require_repository(root):
    """Refuse a directory that is merely nested inside some other repository."""
    result = _git(root, 'rev-parse', '--show-toplevel')
    if result.returncode:
        raise ValueError('workflow revision checks require a Git repository')
    if Path(result.stdout.decode('utf-8', 'surrogateescape').removesuffix('\n')).resolve() != Path(root).resolve():
        raise ValueError('workflow root is not the top level of its Git repository')


def head(root):
    require_repository(root)
    result = _git(root, 'rev-parse', '--verify', 'HEAD^{commit}')
    if result.returncode:
        raise ValueError('candidate revision unavailable: repository has no commits')
    return result.stdout.decode('ascii').strip()


def is_ancestor(root, ancestor, descendant):
    return _git(root, 'merge-base', '--is-ancestor', ancestor, descendant).returncode == 0


def path_history(root, relative):
    """Commits reachable from HEAD that touched a path (newest first); [] without HEAD."""
    require_repository(root)
    if _git(root, 'rev-parse', '--verify', '-q', 'HEAD^{commit}').returncode:
        return []
    result = _git(root, 'log', '--format=%H', '--no-renames', 'HEAD', '--', relative)
    if result.returncode:
        raise ValueError('cannot read history of ' + relative)
    return result.stdout.decode('ascii').split()


def historical_versions(root, relative):
    """Yield (commit, bytes) for every version of a path reachable from HEAD."""
    commits = path_history(root, relative)
    if not commits:
        return []
    result = _git(root, 'cat-file', '--batch', input=''.join('{}:{}\n'.format(commit, relative) for commit in commits).encode('utf-8'))
    if result.returncode:
        raise ValueError('cannot read history of ' + relative)
    versions, data = [], io.BytesIO(result.stdout)
    for commit in commits:
        header = data.readline().split()
        if len(header) == 3 and header[1] == b'blob':
            versions.append((commit, data.read(int(header[2]))))
            data.readline()
    return versions
