"""The modules of a new project: what `export` asks before it writes, and its last step; standard library only.

  optional.py --names [LIST]    whether `export`, with --modules LIST or without it, can run, before anything is written
  optional.py --select DEST [LIST]   the last step of that export: leave in the copy the core and those modules
"""
import json
from pathlib import Path

import inventory
import optional
import safe_fs

MARK = '.harness-export'  # only `export` writes it, in the folder it has just filled; --select takes it away


def _chosen(text=None):
    """The modules of `export --modules`: names with a comma between them, or `none`; without the option, every one.
    All must be complete here. The list of this checkout chooses nothing, but a malformed one is refused."""
    optional.selection(optional.ROOT)
    names, where = optional.catalogue(), 'an export without --modules carries every module, and'
    if text is not None:
        names, where = optional._valid([] if text == 'none' else text.split(','), names, '--modules'), '--modules:'
    for module in names:
        if not optional.installed(module):
            raise ValueError('{} this checkout does not have the module {!r}{}'.format(where, module, optional._lacks(module)))
    return names


def select(dest, names=None):
    """Leave in a fresh copy the core and the modules in `names`, and say so in its manifest. Without `names` every
    module stays and the manifest records no selection.

    Only the regular files that the catalogue gives to another module are deleted, with the folders that leaves
    empty. The manifest loses the settings that are on and the commands of those modules. Returns what it lost.
    """
    dest, modules = Path(dest).resolve(), optional.catalogue()
    used = any((dest / name).exists() for name in ('.git', inventory.INVENTORY))
    fresh = (dest / MARK).is_file() and not (dest / MARK).is_symlink()
    if used or not fresh or dest.samefile(optional.ROOT) or not (dest / optional.MANIFEST).is_file():
        raise ValueError('{} is not a copy that export has just made'.format(dest))
    safe_fs.unlink(dest, MARK)
    manifest, out = optional._manifest(dest), [module for module in modules if names is not None and module not in names]
    lost = [setting for module in out for setting in optional.settings_on(dest, module)]
    for setting in lost:
        manifest.pop(setting.split('.')[0], None)  # the whole object: only the module reads it
    commands = manifest['commands'] if 'commands' in manifest and manifest['commands'] else []
    kept = [command for command in commands if optional.owner(command.get('body_file') or '', modules) not in out]
    if len(kept) < len(commands):
        manifest['commands'] = kept
        lost += ['/' + command['name'] for command in commands if command not in kept]
    for name in inventory.payload(dest):
        if optional.owner(name, modules) in out:
            safe_fs.unlink(dest, name)
            safe_fs.remove_empty_parents(dest, name)
    if names is None:
        manifest.pop('modules', None)
    else:
        manifest['modules'] = names
    if manifest != optional._manifest(dest):
        safe_fs.write_text(dest, optional.MANIFEST, json.dumps(manifest, indent=2, ensure_ascii=False) + '\n')
    return lost


def run(action, *given):
    """What `optional.py` does with these options; it prints the errors."""
    text = given[-1] if len(given) > (action == '--select') else None  # LIST, when it is given
    names = _chosen(text)
    if action == '--select':
        lost = select(given[0], None if text is None else names)
        if text is not None:
            print('Modules: ' + (', '.join(names) or 'none, the core alone'))
        if lost:
            print('Taken out of its manifest, because they need another module: ' + ', '.join(lost))
