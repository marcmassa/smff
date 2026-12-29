"""What a check depends on: its inputs now, and what changed since it last passed. Standard library only."""
import fnmatch
import hashlib
import json
import subprocess


def paths_of(check):
    paths = check.get('paths')
    if paths is None:
        return None
    if not isinstance(paths, list) or not paths or not all(isinstance(p, str) and p for p in paths):
        raise ValueError('{}: paths must be a nonempty array of glob strings'.format(check.get('id')))
    return paths


def matches(relative, patterns):
    """`**/` also matches no directory, so `**/*.py` covers a file at the root."""
    return any(fnmatch.fnmatchcase(relative, pattern) or
               (pattern.startswith('**/') and fnmatch.fnmatchcase(relative, pattern[3:]))
               for pattern in patterns)


def file_digest(path):
    digest = hashlib.sha256()
    with path.open('rb') as source:
        for chunk in iter(lambda: source.read(128 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def input_digest(root, check, files):
    """What a check with `paths` depends on; None for a check that did not say."""
    patterns = paths_of(check)
    if patterns is None or check.get('cache') is False:
        return None
    digest = hashlib.sha256(json.dumps(check['command']).encode())
    for relative in files:
        if matches(relative, patterns):
            path = root / relative
            try:
                content = file_digest(path) if path.is_file() else 'absent'
            except OSError:
                content = 'unreadable'
            digest.update('\0{}\0{}'.format(relative, content).encode())
    return digest.hexdigest()


def _git(root, *args):
    try:
        result = subprocess.run(['git'] + list(args), cwd=str(root), stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    return [name for name in result.stdout.decode('utf-8', 'surrogateescape').split('\0') if name]


def _content(root, relative):
    path = root / relative
    try:
        return file_digest(path) if path.is_file() else 'absent'
    except OSError:
        return 'unreadable'


def _differing(root, commit):
    """Files whose working copy differs from `commit`, untracked ones included; None outside git."""
    tracked = _git(root, 'diff', '--name-only', '-z', '--no-renames', commit, '--')
    untracked = _git(root, 'ls-files', '--others', '--exclude-standard', '-z')
    if tracked is None or untracked is None:
        return None
    return set(tracked) | set(untracked)


def base_of(root, check):
    """Where the working copy stands for `check`: HEAD and the content of its files that differ from HEAD."""
    head = _git(root, 'rev-parse', '--verify', '-q', 'HEAD^{commit}')
    differing = _differing(root, 'HEAD') if head else None
    if not head or differing is None:
        return None
    patterns = paths_of(check) or ['*']
    return {'commit': head[0].strip(), 'command': check['command'],
            'dirty': {name: _content(root, name) for name in sorted(differing) if matches(name, patterns)}}


def changed_since(root, check, base):
    """The files of `check` changed since `base` (what `base_of` recorded at its last pass), or None if unknown."""
    if not isinstance(base, dict) or not isinstance(base.get('commit'), str) or not isinstance(base.get('dirty'), dict):
        return None
    if base.get('command') != check['command']:
        return None
    if _git(root, 'cat-file', '-e', base['commit'] + '^{commit}') is None:
        return None
    differing = _differing(root, base['commit'])
    if differing is None:
        return None
    patterns = paths_of(check) or ['*']
    dirty = base['dirty']
    changed = {name for name in differing if dirty.get(name) != _content(root, name)}
    changed |= {name for name in dirty if name not in differing}
    return sorted(name for name in changed if matches(name, patterns))
