#!/usr/bin/env python3
"""The framework's modules, and the one way from the core to one of them; standard library only.

The catalogue (.agents/schemas/modules.json) gives each optional file to one module; every other file is
core. A core file never imports a module's file: it asks here, and says what its absence means:

  report(module, name)   a report the core can do without: None when the module is not installed
  gate(module, name)     a control the project asked for: ValueError, which names `what`, when the module is not installed
  require_configured(root)   the manifest itself: ValueError for a setting whose module is not installed

  optional.py --report MODULE NAME [ARG ...]   the same, from a shell script: run that file, or nothing
  optional.py --command NAME    exit 2 when NAME is a bootstrap command of a module that is not installed
  optional.py --configured      require_configured for this project, for check.sh
  optional.py --partial         a line for each module that has only some of its files, for check.sh
  optional.py --names [LIST], --select DEST [LIST]   the two steps of `export` that `export.py`, of `fleet`, does
"""
import importlib
import json
from pathlib import Path
import posixpath
import sys

ROOT = Path(__file__).resolve().parents[2]
CATALOGUE = '.agents/schemas/modules.json'
MANIFEST = '.agents/agentic.json'
FORMAT = 1
SELECTORS = ('{affected:cargo}', '{owners:cargo}')  # in the command of a check: `affected.py` says what they become
# How many arguments each action takes: at least, at most.
ARGUMENTS = {'--report': (2, float('inf')), '--command': (1, 1), '--configured': (0, 0), '--partial': (0, 0),
             '--names': (0, 1), '--select': (1, 2)}


def _declared(source=None):
    try:
        data = json.loads((Path(source or ROOT) / CATALOGUE).read_text(encoding='utf-8'))
    except FileNotFoundError:
        raise ValueError('{} has no {}: it is from before the framework had modules'.format(source or ROOT, CATALOGUE))
    if not isinstance(data, dict) or data.get('format_version') != FORMAT:
        raise ValueError('{} must have format_version {}'.format(CATALOGUE, FORMAT))
    return data


def catalogue(source=None):
    """{module: {purpose, paths, settings, commands}}, and `listeners` where it has them, in the order the file of
    this checkout declares them, or the file of the release at `source`."""
    return _declared(source)['modules']


def _module(name):
    modules = catalogue()
    if name not in modules:
        raise ValueError('no module {!r}; valid modules: {}'.format(name, ', '.join(modules)))
    return modules[name]


def _manifest(root):
    """The project's manifest, {} when it has none. One that cannot be read is an error, never an empty one."""
    try:
        manifest = json.loads((Path(root) / MANIFEST).read_text(encoding='utf-8'))
    except FileNotFoundError:
        return {}
    except RecursionError:
        raise ValueError(MANIFEST + ' is nested too deep')
    except ValueError as error:
        raise ValueError('{} is not valid JSON: {}'.format(MANIFEST, 'it starts with a byte order mark; save it as UTF-8 without BOM'
                                                           if 'UTF-8 BOM' in str(error) else error))
    if not isinstance(manifest, dict):
        raise ValueError(MANIFEST + ' must be an object')
    return manifest


def _valid(names, valid, where):
    """`names` when it is a list of different modules of the catalogue `valid`, with those that they need; else ValueError with the valid ones."""
    if not isinstance(names, list):
        problem = 'is not a list'
    elif any(name not in list(valid) for name in names):
        problem = 'names no module with ' + ', '.join(repr(name) for name in names if name not in list(valid))
    elif len(set(names)) != len(names):
        problem = 'repeats a module'
    else:
        alone = ['{!r} without {!r}, which it needs'.format(name, need) for name in names for need in valid[name].get('needs', ()) if need not in names]
        if not alone:
            return names
        problem = 'has ' + ', '.join(alone)
    raise ValueError('{} {}; valid modules: {}'.format(where, problem, ', '.join(valid)))


def selection(root, source=None):
    """The modules the project at `root` lists, all of them in the catalogue of this checkout or of the release at
    `source`; None when its manifest has no list: every module."""
    manifest = _manifest(root)
    if 'modules' not in manifest:
        return None
    return _valid(manifest['modules'], catalogue(source), '"modules" in ' + MANIFEST)


def owner(relative, modules=None):
    """The module that owns a path relative to the project, however it is written; None: core."""
    relative = posixpath.normpath(relative) + '/' * relative.endswith('/')
    for module, entry in (modules or catalogue()).items():
        if any(relative.startswith(path) if path.endswith('/') else relative == path for path in entry['paths']):
            return module
    return None


def missing(module):
    """The paths of a module that are not in this checkout. An empty folder is not there: Git does not keep it."""
    return [path for path in _module(module)['paths']
            if not (any((ROOT / path).glob('*')) if path.endswith('/') else (ROOT / path).is_file())]


def installed(module):
    """Whether every path of the module is present: with part of its files it is not installed."""
    return not missing(module)


def _load(module, name):
    """The Python module, or None when not installed. A name of another module, or of the core, is refused."""
    if '.agents/lib/{}.py'.format(name) not in _module(module)['paths']:
        raise ValueError('the module {!r} has no .agents/lib/{}.py'.format(module, name))
    return importlib.import_module(name) if installed(module) else None


def report(module, name):
    return _load(module, name)


def gate(module, name, what=None):
    found = _load(module, name)
    if found is None:
        raise ValueError(_absent(what or name, module))
    return found


def _lacks(module):
    """'; missing files: ...' for a module that has some of its files and not the rest, else ''. A folder does not
    say that the module is here: a project may keep files of its own in it."""
    paths = missing(module)
    partial = any(path not in paths and not path.endswith('/') for path in _module(module)['paths'])
    return '; missing files: ' + ', '.join(paths) if paths and partial else ''


def _absent(what, module):
    """What to say of a module that is not installed. When the project's list leaves it out, naming it there makes the
    next update bring its files. In any other project they are missing: a list would not restore them, and a list with
    this one name would take the other modules out."""
    try:
        listed = _manifest(ROOT).get('modules')
    except (ValueError, OSError):
        listed = None  # not the place to refuse the manifest
    if isinstance(listed, list) and module not in listed:
        remedy = 'add it to "modules" in {} and run update-plan from the SMFF checkout'.format(MANIFEST)
    else:
        remedy = ('in the SMFF checkout run update-plan <project>, then update-apply for the files it adds and '
                  'update-accept for its conflicts, or restore them from git')
    return '{} needs the module {!r}, which is not installed: {}{}'.format(what, module, remedy, _lacks(module))


def _is_on(manifest, setting, default):
    """Whether the manifest turns a dotted setting on, as the code that reads it decides."""
    *holders, name = setting.split('.')
    value = manifest
    for holder in holders:
        value = value.get(holder)
        if not isinstance(value, dict):
            return bool(value)
    value = value.get(name, default)
    # An object counts by its members: `"telemetry": {"posthog": {}}` is on, and with null it is off.
    return any(member or member == {} for member in value.values()) if isinstance(value, dict) else bool(value)


def settings_on(root, module, source=None):
    """The settings that need a module and that the manifest of the project at `root` turns on."""
    manifest, declared = _manifest(root), _declared(source)
    return [setting for setting in declared['modules'][module]['settings']
            if _is_on(manifest, setting, setting in declared['on_by_default'])]


def needs(root, module, source=None):
    """What the manifest of the project at `root` asks of a module: the settings that are on and, of the module that
    knows the packages a change reaches, each check that names them."""
    found, checks = settings_on(root, module, source), _manifest(root).get('quality_checks')
    if '.agents/lib/affected.py' in catalogue(source)[module]['paths'] and isinstance(checks, list):
        commands = [(check.get('id'), check.get('command')) for check in checks if isinstance(check, dict)]
        found += ['{}: {}'.format(name, part) for name, command in commands if isinstance(command, list)
                  for part in command if part in SELECTORS]
    return found


def require_configured(root):
    """ValueError for a malformed `modules` list, or for what the manifest asks of a module that is not installed."""
    selection(root)
    for module in catalogue():
        needed = needs(root, module)
        if needed and not installed(module):
            raise ValueError(_absent(needed[0], module))


def require_command(name):
    """ValueError when `name` is a bootstrap command of a module that is not installed."""
    for module, entry in catalogue().items():
        if name in entry['commands'] and not installed(module):
            raise ValueError(_absent(name, module))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    action = argv[0] if argv else None
    least, most = ARGUMENTS.get(action, (1, 0))
    if not least <= len(argv) - 1 <= most:
        print('Usage: optional.py --report MODULE NAME [ARG ...] | --command NAME | --configured | --partial | '
              '--names [LIST] | --select DEST [LIST]', file=sys.stderr)
        return 2
    found = None
    try:
        if action == '--report':
            found = report(argv[1], argv[2])
        elif action == '--command':
            require_command(argv[1])
        elif action == '--configured':
            require_configured(ROOT)
        elif action == '--partial':
            for module, lacks in [(module, _lacks(module)) for module in catalogue()]:
                if lacks:
                    print('modules: {!r} has only some of its files, so it is not installed{}'.format(module, lacks))
        else:
            gate('fleet', 'export', 'export').run(action, *argv[1:])
    except (ValueError, OSError) as error:
        print('[FAIL] modules: {}'.format(error), file=sys.stderr)
        return 2 if action == '--command' else 1
    if not found:
        return 0
    sys.argv[0] = found.__file__  # its usage message names that file
    return found.main(argv[3:])


if __name__ == '__main__':
    sys.exit(main())
