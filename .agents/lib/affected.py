"""The packages a change reaches, so a check runs for what changed and what depends on it.

A check command may hold one selector as a whole argument:

- `{affected:cargo}`: the workspace packages whose files changed, and every workspace
  package that depends on them, by any kind of dependency (normal, build or dev).
- `{owners:cargo}`: only the workspace packages whose files changed.

The selector becomes `-p <name>` for each package, `--workspace` when the change reaches
the workspace itself (a file outside every package, such as the root `Cargo.toml` or
`Cargo.lock`) or every package, and the check is skipped when it reaches none. Cargo refuses a
target no selected package has (`--lib`, `--test <name>`, `--bin <name>`, `--example <name>`,
`--bench <name>`), so such a target is dropped, and the check is skipped when it named no
other target. Standard library only.
"""
import json
from pathlib import Path
import subprocess

SELECTORS = {'{affected:cargo}': True, '{owners:cargo}': False}
WHOLE = 'whole'
LIBRARY_KINDS = {'lib', 'rlib', 'dylib', 'cdylib', 'staticlib', 'proc-macro'}
NAMED = {'--test': 'test', '--bin': 'bin', '--example': 'example', '--bench': 'bench'}
TARGET_FLAGS = {'--lib', '--bins', '--tests', '--examples', '--benches', '--all-targets', '--doc'} | set(NAMED)


def selector_of(command):
    """The one selector a command names, or None. Two selectors in one command are refused."""
    found = [part for part in command if part in SELECTORS]
    if len(found) > 1:
        raise ValueError('a check command may name one package selector: {}'.format(' '.join(found)))
    return found[0] if found else None


def cargo_metadata(root):
    """`cargo metadata` with the dependency graph; offline first, so no network is touched when it can be avoided."""
    for extra in (['--offline'], []):
        try:
            result = subprocess.run(['cargo', 'metadata', '--format-version', '1'] + extra, cwd=str(root),
                                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                    universal_newlines=True, timeout=300)
        except (OSError, subprocess.SubprocessError):
            return None
        if result.returncode == 0:
            try:
                return json.loads(result.stdout)
            except ValueError:
                return None
    return None


def cargo_packages(metadata, root, changed, dependents=True):
    """WHOLE, or the set of names of the workspace packages `changed` (paths relative to `root`) reaches."""
    root = Path(root).resolve()
    members = set(metadata.get('workspace_members') or [])
    packages = {package['id']: package for package in metadata.get('packages', []) if package['id'] in members}
    if not packages:
        return WHOLE
    homes = sorted(((Path(package['manifest_path']).resolve().parent, identifier)
                    for identifier, package in packages.items()),
                   key=lambda item: len(item[0].parts), reverse=True)
    owners = set()
    for relative in changed:
        path = root / relative
        owner = next((identifier for home, identifier in homes if home == path or home in path.parents), None)
        if owner is None:
            return WHOLE
        owners.add(owner)
    reached = set(owners)
    if dependents:
        users = {}
        for node in (metadata.get('resolve') or {}).get('nodes', []):
            if node.get('id') not in members:
                continue
            for dependency in node.get('deps', []):
                if dependency.get('pkg') in members:
                    users.setdefault(dependency['pkg'], set()).add(node['id'])
        pending = list(owners)
        while pending:
            for user in users.get(pending.pop(), ()):
                if user not in reached:
                    reached.add(user)
                    pending.append(user)
    if reached == set(packages):
        return WHOLE
    return {packages[identifier]['name'] for identifier in reached}


def targets(metadata):
    """{package name: {(kind, target name)}} for the workspace, the library as ('lib', None); None if unknown."""
    members = set(metadata.get('workspace_members') or [])
    found = {}
    for package in metadata.get('packages', []):
        if package['id'] not in members:
            continue
        if 'targets' not in package:
            return None
        owned = found.setdefault(package['name'], set())
        for target in package['targets']:
            kinds = set(target.get('kind', []))
            if kinds & LIBRARY_KINDS:
                owned.add(('lib', None))
            owned.update((kind, target.get('name')) for kind in kinds & set(NAMED.values()))
    return found


def _requirements(command):
    """(start, length, (kind, name)) for each target the command names, before any `--`."""
    found, index = [], 0
    while index < len(command) and command[index] != '--':
        part = command[index]
        flag, _, value = part.partition('=')
        if part == '--lib':
            found.append((index, 1, ('lib', None)))
        elif flag in NAMED and value:
            found.append((index, 1, (NAMED[flag], value)))
        elif part in NAMED and index + 1 < len(command):
            found.append((index, 2, (NAMED[part], command[index + 1])))
            index += 1
        index += 1
    return found


def _fit(command, packages, owned):
    """The command without the targets none of `packages` has; None when no target it named is left."""
    available = set().union(*(owned.get(name, set()) for name in packages))
    missing = [(start, length) for start, length, need in _requirements(command) if need not in available]
    if not missing:
        return command
    dropped = {start + offset for start, length in missing for offset in range(length)}
    kept = [part for index, part in enumerate(command) if index not in dropped]
    head = kept[:kept.index('--')] if '--' in kept else kept
    if not any(part.partition('=')[0] in TARGET_FLAGS for part in head):
        return None
    return kept


def reach(root, selector, changed):
    """(packages, targets) for `changed`: packages is WHOLE or a set of names; `changed` None means unknown."""
    if changed is None:
        return WHOLE, None
    if not changed:
        return set(), None
    metadata = cargo_metadata(root)
    if metadata is None:
        return WHOLE, None
    return cargo_packages(metadata, root, changed, dependents=SELECTORS[selector]), targets(metadata)


def expand(command, selector, packages, owned=None):
    """The command with its selector replaced, `--workspace` for WHOLE, else `-p <name>` per package; None to skip."""
    if packages != WHOLE and owned is not None:
        command = _fit(command, packages, owned)
        if command is None:
            return None
    expanded = []
    for part in command:
        if part != selector:
            expanded.append(part)
        elif packages == WHOLE:
            expanded.append('--workspace')
        else:
            for name in sorted(packages):
                expanded += ['-p', name]
    return expanded
