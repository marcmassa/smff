"""The core and the modules of the framework, from the catalogue of this checkout, and which of them each project
has. A module that is added to the catalogue is here without a change in this file."""
import os

import inventory
import optional
from panel_files import load, MANIFEST, visible

FOLDERS = ('.agents', '.githooks', 'docs', 'hooks')  # of a checkout, what the framework is made of
FILES = ('AGENTS.md', 'check.sh')
FEW, LONG = 5, 80  # reasons that are said, and characters of each


def _files(root):
    """The paths of the framework: those of its record where it was installed, and those of the folders in its origin."""
    if (root / inventory.INVENTORY).is_file():
        return inventory.load(root)['files']
    return [*FILES, *('{}/{}'.format(folder, path) for folder in FOLDERS for path in inventory.payload(root / folder)
                      if not (folder == '.agents' and path.startswith('skills/') and path.count('/') > 1))]  # skills of others


def drawn(root=None):
    """{core: {size, files, parts}, modules: [{name, purpose, commands, settings, size, files}]}, sizes in bytes. The parts of
    the core are its folders, the largest first."""
    root, modules = root or optional.ROOT, optional.catalogue(root)
    sizes, parts = {name: [0, 0] for name in modules}, {}
    for path in _files(root):
        try:
            size = (root / path).stat().st_size
        except OSError:
            continue
        folders = path.split('/')[:-1]
        name = optional.owner(path, modules)
        one = sizes[name] if name else parts.setdefault('/'.join(folders[:2 if path.startswith('.agents/') else 1]) or '.', [0, 0])
        one[0] += size
        one[1] += 1
    said = [{'name': name, 'size': size, 'files': files} for name, (size, files) in sorted(parts.items(), key=lambda one: -one[1][0])]
    return {'core': {'size': sum(one['size'] for one in said), 'files': sum(one['files'] for one in said), 'parts': said},
            'modules': [dict({key: entry[key] for key in ('purpose', 'commands', 'settings')}, name=name, size=sizes[name][0],
                             files=sizes[name][1]) for name, entry in modules.items()]}


def _there(path):
    try:
        return any(os.scandir(path)) if path.endswith('/') else os.path.isfile(path)
    except OSError:
        return False


def asks(project, name, source=None):
    """What the manifest of a project asks of a module: {by: the first ones, more: how many others}."""
    found = list(dict.fromkeys(optional.needs(project, name, source)))
    return {'by': [visible(one if len(one) <= LONG else one[:LONG] + '…') for one in found[:FEW]], 'more': max(0, len(found) - FEW)}


def needed(project):
    """{module: what the manifest of the project asks of it}, only of those that cannot leave."""
    try:
        load(os.path.join(project, MANIFEST), [project])  # a file of its own, and not a pipe that nobody writes
        found = {name: asks(project, name) for name in optional.catalogue()}
    except (OSError, ValueError):
        return {}  # its plan says why
    return {name: said for name, said in found.items() if said['by']}


def present(project):
    """{module: [how many of its paths the project has, how many there are]}; None for a folder without the framework."""
    if not os.path.isfile(os.path.join(project, MANIFEST)):
        return None
    return _count(project, optional.catalogue())


def _count(project, modules):
    return {name: [sum(_there(os.path.join(project, path)) for path in entry['paths']), len(entry['paths'])] for name, entry in modules.items()}


def can(project, source=None):
    """{put, take, part}: the modules that can be put, those that can be taken, and those that lack files and only an update completes, for
    the drawing and for the sheet. None when its manifest or its record cannot be read."""
    try:
        load(os.path.join(project, MANIFEST), [project])
        known = load(os.path.join(project, inventory.INVENTORY), [project])['files']
        modules, chosen = optional.catalogue(source), optional.selection(project, source)
        ours = {name for name, entry in modules.items() if any(path in known for path in entry['paths'])}  # with files that SMFF put there
    except (OSError, ValueError, KeyError, TypeError):
        return None
    chosen, there = modules if chosen is None else chosen, _count(project, modules)
    put = [name for name, (here, all_) in there.items() if name not in chosen or name not in ours and here < all_]
    return {'put': put, 'take': [name for name, (here, _) in there.items() if here and (name in chosen or name in ours)],
            'part': [name for name, (here, all_) in there.items() if here < all_ and name not in put]}
