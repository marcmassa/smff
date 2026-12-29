"""The modules a project selects, as an update sees them, and the change of `--modules`; standard library only.

What the project leaves out is judged by the catalogue of the release, never by the project's own copy.

The manifest is the person's own file. A change of modules edits its text only where the list and the commands of those modules are:
the rest stays as it was written, byte by byte.
"""
import json
from json.decoder import scanstring
import posixpath
import re
import shlex

import inventory
import optional
from optional import MANIFEST
from update_files import _blocked

DECODER, HELP = json.JSONDecoder(), '.agents/lib/help.txt'


def left_out(root, release, paths, chosen=None):
    """{path: module} of the paths that the release gives to a module that `chosen`, or the project's list, leaves out."""
    chosen = optional.selection(root, release) if chosen is None else chosen
    if chosen is None:
        return {}
    modules = optional.catalogue(release)
    for module in chosen:  # an export can hold part of the modules: its absence there is no order to remove one
        absent = [path for path in modules[module]['paths'] if not (release / path).exists()]
        if absent:
            raise ValueError('the release does not have the module {!r}, which the project selects; missing files: '
                             '{}'.format(module, ', '.join(absent)))
    owners = {path: optional.owner(path, modules) for path in paths}
    return {path: module for path, module in owners.items() if module not in [None] + chosen}


def moved(root, path, module):
    """Whether a file of the project was not of this module until now, by its own catalogue: then no module leaves with it."""
    try:
        had = _catalogue(root)
        return bool(had) and optional.owner(path, had) != module
    except (ValueError, KeyError, TypeError, AttributeError):
        return False


def _catalogue(release):
    """The modules of a release, none in one from before the framework had them."""
    return optional.catalogue(release) if (release / optional.CATALOGUE).is_file() else {}


def notes(root, release, plan):
    """What the person must know of the modules and the actions do not say, a line each. It is not part of the plan. A setting that needs
    a module that leaves is here only without `--modules`, which refuses it."""
    modules, given, actions, found = _catalogue(release), plan.get('modules'), plan['actions'], []
    names = given['list'] if given else optional.selection(root, release)
    names = list(modules) if names is None else names
    if given:
        leave = given['leave']
    else:
        removed = left_out(root, release, [item['path'] for item in actions if item['action'] == 'remove']).items()
        leave = [module for module in modules if any(name == module and not moved(root, path, name) for path, name in removed)]
        kept = {*names, *leave, *(need for module in leave for need in modules[module].get('needs', ()))}  # one list for all: with it none leaves
        found += ['note: the module {!r} leaves: "modules" in {} does not have it. What goes: {}. To keep it, plan and apply with --modules={}'.format(
            module, MANIFEST, modules[module]['purpose'], ','.join(name for name in modules if name in kept)) for module in leave]
        needed = {module: optional.needs(root, module, release) for module in leave}
        found += ['note: {} is on in {} and needs the module {!r}, which this plan removes: check.sh would fail'.format(
            ', '.join(settings), MANIFEST, module) for module, settings in needed.items() if settings]
    found += ['note: {} uses the module {!r}, which leaves: it would fail. Change it in {}'.format(use, module, MANIFEST)
              for module in leave for use in _uses(root, modules[module])]
    had, has = [set(re.findall(r'bootstrap\.sh ([\w-]+)', path.read_text(encoding='utf-8', errors='replace')) if path.is_file() else ()) for path in (root / HELP, release / HELP)]
    lost = [(item['path'], [item['path']], []) for item in actions if item['action'] == 'remove' and not optional.owner(item['path'], modules)]
    found += ['note: {} uses {}, which this version no longer has: it would fail. Change it in {}'.format(use, name, MANIFEST) for name, paths, commands in
              lost + [('bootstrap.sh ' + name, [], [name]) for name in sorted(had - has)] for use in _uses(root, {'paths': paths, 'commands': commands}, True)]
    deleted = {}
    for item in actions:
        path, module = item['path'], optional.owner(item['path'], modules)
        here, lacks = item.get('current') is not None, 'note: the module {!r} is not complete without {}, '.format(module, path)
        if item['action'] == 'keep' and module in leave and here:
            found.append("note: {} stays, though its module {!r} leaves: update-keep made it the project's".format(path, module))
        elif item['action'] == 'keep' and module in names and not here:
            found.append(lacks + "which update-keep made the project's: copy it from the SMFF checkout")
        elif module in names and item.get('reason') == 'deleted locally':
            deleted.setdefault(module, []).append(path)
    found += ['note: the module {!r} is not complete without {}, deleted here. In the SMFF checkout, run after this: ./.agents/bootstrap.sh update-accept {} {}'.format(
        module, ', '.join(paths), shlex.quote(str(root)), ' '.join(map(shlex.quote, paths))) for module, paths in deleted.items()]
    arrived = [] if given else _arrived(root, modules, names, actions)
    if arrived and optional.selection(root, release) is None:
        found.append('note: modules that arrive: {}. The project has no "modules" in {}, so an update brings them all. To leave them out, plan and apply with --modules={}'.format(
            ', '.join(arrived), MANIFEST, ','.join(name for name in names if name not in arrived) or 'none'))
    found += ['note: the module {!r} comes without its command /{}: only --modules writes in {}. Plan and apply with --modules={}'.format(
        optional.owner(entry['body_file'], modules), entry['name'], MANIFEST, ','.join(name for name in modules if name in names))
        for entry in _entries(release) if optional.owner(entry['body_file'], modules) in arrived
        and _body(entry) not in map(_body, _entries(root))]
    return found


def _uses(root, module, settings=False):
    """The checks and the hooks of the manifest that name a file or a command of a module, which `optional.needs` does not see, and any other of its `settings`."""
    manifest = optional._manifest(root)
    checks, hooks = [[entry for entry in manifest[key] if isinstance(entry, dict)] if isinstance(manifest.get(key), list) else []
                     for key in ('quality_checks', 'hooks')]
    runs = [('check', entry.get('id'), entry.get('command')) for entry in checks] + [
        ('hook of', entry.get('event'), entry.get('script')) for entry in hooks]
    runs += [('setting', key, re.sub(r'[\s",\[\]]+', ' ', json.dumps(value))) for key, value in manifest.items() if settings and key not in ('quality_checks', 'hooks')]
    names = '|'.join([re.escape(path) + ('' if path.endswith('/') else r'(?![\w.-])') for path in module['paths']] + [
        r'bootstrap\.sh\s+{}(?![\w-])'.format(re.escape(name)) for name in module['commands']])
    return ['the {} {!r}'.format(kind, name) for kind, name, text in runs
            if re.search(names, ' '.join(map(str, text)) if isinstance(text, list) else str(text))]


def _arrived(root, modules, names, actions):
    """The modules of `names` whose first files come now: the project's inventory has none of theirs."""
    known = {optional.owner(path, modules) for path in (inventory.load(root) or {'files': ()})['files']}
    come = {optional.owner(item['path'], modules) for item in actions if item['action'] == 'add'}
    return [name for name in names if name in come - known]


def lacking(root, release, paths):
    """A line for each module of these paths that has not all of its files in the project."""
    modules, found = _catalogue(release), []
    for module in [name for name in modules if name in {optional.owner(path, modules) for path in paths}]:
        absent = [path for path in modules[module]['paths'] if not (root / path).exists()]
        if absent:
            found.append('note: the module {!r} is not complete: {} is not here'.format(module, ', '.join(absent)))
    return found


def named(text):
    """The names of `--modules`, written as for `export`."""
    return None if text is None else [] if text == 'none' else text.split(',')


def chosen(root, release, names):
    """The modules asked for, in the order of the catalogue, when the project has a manifest that can be changed."""
    valid = optional.catalogue(release)
    optional._valid(names, valid, '--modules')
    reason = _blocked(root, MANIFEST)
    if reason:
        raise ValueError('{} cannot be changed: {}'.format(MANIFEST, reason))
    if not (root / MANIFEST).exists():
        raise ValueError('the project has no ' + MANIFEST)
    return [name for name in valid if name in names]


def change(root, release, names, actions):
    """What changing to `names` does beyond the files of the plan: {list, come, leave, commands}. It says in `actions` which files come
    with a module. A module that leaves while the manifest needs it is refused."""
    modules = optional.catalogue(release)
    before = optional.selection(root, release)
    before = list(modules) if before is None else before
    removed = [(item['path'], optional.owner(item['path'], modules)) for item in actions if item['action'] == 'remove']
    here = before + [module for path, module in removed if not moved(root, path, module)]
    leave, arrived = [name for name in modules if name in here and name not in names], _arrived(root, modules, names, actions)
    come = [name for name in names if name not in before or name in arrived]
    needed = [(module, optional.needs(root, module, release)) for module in leave]
    if any(settings for _module, settings in needed):
        raise ValueError('; '.join('{} in {} needs the module {!r}, which would leave'.format(', '.join(settings), MANIFEST, module)
                                   for module, settings in needed if settings)
                         + ': nothing was changed. Set it to false, or change that check, or keep the module')
    for item in actions:
        if item['action'] == 'add' and optional.owner(item['path'], modules) in come:
            item['reason'] = 'module {} selected'.format(optional.owner(item['path'], modules))
    return {'list': names, 'come': come, 'leave': leave, 'commands': _commands(root, release, modules, come, leave)}


def _entries(root):
    """The commands of a manifest that a module could have."""
    commands = optional._manifest(root).get('commands')
    return [entry for entry in commands if isinstance(entry, dict) and isinstance(entry.get('body_file'), str)] \
        if isinstance(commands, list) else []


def _body(entry):
    return posixpath.normpath(entry['body_file'])


def _commands(root, release, modules, come, leave):
    """{add, take, kept}: the names of the commands that go with their module, as in an `export`, and those that somebody wrote."""
    found, ours, shipped = {'add': [], 'take': [], 'kept': []}, _entries(root), _entries(release)
    for entry in ours:
        if optional.owner(entry['body_file'], modules) in leave:
            if entry in shipped:
                found['take'] += [name for name in [entry['name']] if name not in found['take']]
            else:
                found['kept'].append({'name': str(entry.get('name')), 'reason': 'changed here; its module leaves'})
    for entry in shipped:
        if optional.owner(entry['body_file'], modules) in come and _body(entry) not in map(_body, ours):
            if entry['name'] in [one.get('name') for one in ours]:
                found['kept'].append({'name': entry['name'], 'reason': 'of the project; the one of the module is not added'})
            else:
                found['add'].append(entry['name'])
    return found


def rewritten(root, release, change):
    """The bytes of the manifest after a `change`."""
    text = (root / MANIFEST).read_bytes().decode('utf-8')
    opening, manifest, shipped = text.index('{'), optional._manifest(root), _entries(release)
    keys = [key for key, *_ in _inside(text, opening)[0]]
    for key in ('modules', 'commands'):
        if keys.count(key) > 1:
            raise ValueError('{} has "{}" twice: leave one of them'.format(MANIFEST, key))
    if 'modules' in manifest:
        for name in change['leave']:
            while name in _value(text, 'modules'):
                text = _without(text, _opening(text, 'modules'), _value(text, 'modules').index(name))
        for name in [name for name in change['come'] if name not in _value(text, 'modules')]:
            text = _with(text, _opening(text, 'modules'), len(_value(text, 'modules')), name)
    elif change['leave']:
        text = _with(text, opening, len(keys), change['list'], 'modules')
    commands = change['commands']
    for entry in [entry for entry in shipped if entry['name'] in commands['take']]:
        while entry in _value(text, 'commands'):
            text = _without(text, _opening(text, 'commands'), _value(text, 'commands').index(entry))
    for entry in [entry for entry in shipped if entry['name'] in commands['add']]:
        there = _value(text, 'commands')
        if there is None and 'commands' not in manifest:
            text = _with(text, opening, len(_inside(text, opening)[0]), [entry], 'commands')
        elif not isinstance(there, list):
            raise ValueError('"commands" in {} is not a list'.format(MANIFEST))
        else:
            text = _with(text, _opening(text, 'commands'), _place(there, shipped, entry), entry)
    return text.encode('utf-8')


def _place(there, shipped, entry):
    """Where a command goes: after the one that it follows in the release, or before the first that it precedes, or at the end."""
    at = shipped.index(entry)
    for other in shipped[:at][::-1]:
        if other in there:
            return there.index(other) + 1
    return min([there.index(other) for other in shipped[at:] if other in there] or [len(there)])


def _value(text, key):
    return json.loads(text).get(key)


def _opening(text, key):
    """Where the value of a key of the manifest begins."""
    return [value for name, _start, value, _end in _inside(text, text.index('{'))[0] if name == key][0]


def _space(text, at):
    while text[at] in ' \t\r\n':
        at += 1
    return at


def _inside(text, opening):
    """([(key or None, start, start of the value, end)], where it closes) of the object or the list that opens there."""
    found, at = [], _space(text, opening + 1)
    while text[at] not in '}]':
        start, key = at, None
        if text[opening] == '{':
            key, at = scanstring(text, at + 1)
            at = _space(text, _space(text, at) + 1)  # after the colon
        value, (_read, at) = at, DECODER.raw_decode(text, at)
        found.append((key, start, value, at))
        at = _space(text, at)
        if text[at] == ',':
            at = _space(text, at + 1)
    return found, at


def _margin(text):
    """The spaces and tabs at the start of its last line."""
    row = text.rpartition('\n')[2]
    return row[:len(row) - len(row.lstrip(' \t'))]


def _without(text, opening, place):
    """The text without one member of a list, and without one comma."""
    items, close = _inside(text, opening)
    start, end = (items[place - 1][3], items[place][3]) if place else (items[0][1], items[1][1]) if items[1:] else (opening + 1, close)
    return text[:start] + text[end:]


def _with(text, opening, place, value, key=None):
    """The text with one member more, set apart and indented as its neighbours are."""
    items, close = _inside(text, opening)
    line, lines = '\r\n' if '\r\n' in text else '\n', '\n' in text.strip()
    first = _inside(text, text.index('{'))[0]
    lead = text[text.index('{') + 1:first[0][1]] if first else ''
    unit = lead.rpartition('\n')[2] if '\n' in lead else '  '
    base = _margin(text[:opening])
    apart = text[items[0][3]:items[1][1]] if items[1:] else ',' + (text[opening + 1:items[0][1]] or ' ') if items else \
        ',' + (line + base + unit if lines else '')
    column = _margin(apart) if '\n' in apart else base
    beside = text[items[max(place - 1, 0)][1]:items[max(place - 1, 0)][3]] if items else '\n'
    many = lines and ('\n' in beside if key is None else True)
    written = json.dumps(value, indent=unit if many else None, ensure_ascii=False).replace('\n', line + column)
    written = (json.dumps(key) + ': ' if key else '') + written
    if not items:
        return text[:opening + 1] + apart[1:] + written + (line + base if lines else '') + text[close:]
    if place:
        return text[:items[place - 1][3]] + apart + written + text[items[place - 1][3]:]
    return text[:items[0][1]] + written + apart + text[items[0][1]:]
