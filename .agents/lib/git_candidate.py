"""What Git says of the candidate of a work record, for a project with a team policy; it only reads."""
from git_state import OBJECT_ID, _git, is_ancestor, require_repository

# Workflow state is written after the candidate is reviewed, so it cannot be part
# of the candidate itself. Everything else must match the commit being closed.
STATE_PATHS = ('feature_list.json', 'progress/')


def tree_entry(root, revision, relative):
    """Return (mode, kind, object_id) of a path at revision, or None when absent."""
    listing = _git(root, 'ls-tree', '-z', revision, '--', relative)
    if listing.returncode:
        raise ValueError('cannot inspect {} at {}'.format(relative, revision))
    entries = [item for item in listing.stdout.split(b'\0') if item]
    if not entries:
        return None
    metadata, name = entries[0].split(b'\t', 1)
    if len(entries) != 1 or name.decode('utf-8', 'surrogateescape') != relative.rstrip('/'):
        raise ValueError('ambiguous tree entry for {} at {}'.format(relative, revision))
    mode, kind, object_id = metadata.decode('ascii').split()
    return mode, kind, object_id


def optional_blob_at(root, revision, relative, label='file'):
    """Bytes of a regular file at revision, None when absent; symlinks fail closed."""
    entry = tree_entry(root, revision, relative)
    if entry is None:
        return None
    mode, kind, object_id = entry
    if kind != 'blob' or mode not in ('100644', '100755'):
        raise ValueError('{} is not a regular file at {}: {}'.format(label, revision, relative))
    content = _git(root, 'cat-file', 'blob', object_id)
    if content.returncode:
        raise ValueError('cannot read {} at {}'.format(relative, revision))
    return content.stdout


def worktree_clean(root):
    """True when tracked and untracked files all match HEAD (ignored files excepted)."""
    result = _git(root, 'status', '--porcelain=v1', '-z', '--untracked-files=all')
    if result.returncode:
        raise ValueError('cannot read working tree state')
    return result.stdout == b''


def regular_blob_at(root, revision, relative, label='evidence source'):
    """Return bytes of a regular file at revision; symlinks and absences fail closed."""
    content = optional_blob_at(root, revision, relative, label)
    if content is None:
        raise ValueError('{} is not in candidate revision: {}'.format(label, relative))
    return content


def paths_in_history(root, directory):
    """Every path under directory that any commit reachable from HEAD touched."""
    require_repository(root)
    if _git(root, 'rev-parse', '--verify', '-q', 'HEAD^{commit}').returncode:
        return set()
    result = _git(root, 'log', '--format=', '--name-only', '-z', '--no-renames', 'HEAD', '--', directory)
    if result.returncode:
        raise ValueError('cannot read history of ' + directory)
    return {item.strip('\n') for item in result.stdout.decode('utf-8', 'surrogateescape').split('\0')
            if item.strip('\n')}


def only_state_paths(paths):
    return all(any(path == state or (state.endswith('/') and path.startswith(state))
                   for state in STATE_PATHS) for path in paths)


def merge_base(root, first, second):
    result = _git(root, 'merge-base', first, second)
    if result.returncode:
        raise ValueError('no common history between {} and {}'.format(first, second))
    return result.stdout.decode('ascii').strip()


def require_commit(root, value, field):
    """Return value only if it is a full object id naming a commit in this repository."""
    if not isinstance(value, str) or not OBJECT_ID.match(value):
        raise ValueError(field + ' must be a full Git object id')
    require_repository(root)
    if _git(root, 'cat-file', '-e', value + '^{commit}').returncode:
        raise ValueError('{} is not a commit in this repository: {}'.format(field, value))
    return value


def require_ancestor(root, ancestor, descendant, field):
    if not is_ancestor(root, ancestor, descendant):
        raise ValueError('{} is not an ancestor of candidate {}'.format(field, descendant))


def candidate_paths_dirty(root):
    """List changed or untracked non-state paths; ignored files do not count."""
    result = _git(root, 'status', '--porcelain=v1', '-z', '--untracked-files=all', '--no-renames')
    if result.returncode:
        raise ValueError('cannot read working tree state')
    dirty = []
    for entry in result.stdout.decode('utf-8', 'surrogateescape').split('\0'):
        path = entry[3:]
        if path and not any(path == state or (state.endswith('/') and path.startswith(state))
                            for state in STATE_PATHS):
            dirty.append(path)
    return dirty


def changed_paths(root, base, candidate):
    """Paths that differ between two commits, without renames, drivers, or textconv."""
    result = _git(root, 'diff', '--name-only', '-z', '--no-renames', '--no-ext-diff',
                  '--no-textconv', base, candidate, '--')
    if result.returncode:
        raise ValueError('cannot compare {} with {}'.format(base, candidate))
    return [item for item in result.stdout.decode('utf-8', 'surrogateescape').split('\0') if item]
