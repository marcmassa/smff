#!/usr/bin/env python3
"""The journal of an update: it is applied whole or not at all, and can be undone; standard library only.

Each update, each `accept` and each removal has a folder below .harness/backups/ with the inventory of before
(`installed.json`), the files that it changes (`before/`), those whose text it makes (`after/`), the generated ones that its render may change (`generated/`) and
`journal.json`, written before the first change, so that `update-restore` can undo one that was killed. It holds a
`snapshot` of the generated files while a render runs, and then, in `generated`, what it changed. `record` is the digest of the
record of the renders when it ended: with another one, somebody rendered since. A folder is checked whole before it is used.

A file that is not what the update left was edited by somebody: only --overwrite-edits replaces it, and copies it to `edited/`.
"""
import contextlib
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import sys

import inventory
from inventory import INVENTORY, digest, plain_path
from update_files import Changed, _below_link, _blocked, _copy, _state, _temporary, _write_json, rank

BACKUPS = '.harness/backups'
RECORD = '.harness/generated.json'  # of the renders (render_record.py)
OPEN = ('started', 'complete')
DONE = []  # the updates that this process has finished: from then on nothing takes that back
UNDONE = re.compile(r'\.restored-\d+$')
BROKEN = (OSError, ValueError, KeyError, TypeError, AttributeError)  # what reading a damaged JSON file can raise


def _journal(root, folder):
    """The journal of a folder, when all of it can be used."""
    name = '{}/{}'.format(BACKUPS, folder.name)
    try:
        reason = _blocked(root, name + '/journal.json')
        if reason:
            raise ValueError(reason)
        journal = json.loads((folder / 'journal.json').read_text(encoding='utf-8'))
        items, snapshot = journal['actions'] + journal.get('generated', []), journal.get('snapshot', {})
        for path in [item['path'] for item in items] + list(snapshot) + journal.get('folders', []):
            plain_path(path)
        states = [item[when] for item in items for when in ('before', 'after')] + list(snapshot.values())
        if any(not isinstance(state, (str, type(None))) for state in states) or not isinstance(journal.get('clis', []), list) \
                or journal['state'] not in OPEN + ('restored',) or not isinstance(journal.get('order', 0), int):
            raise ValueError('it has a value that no update writes')
        return journal
    except BROKEN as error:
        raise ValueError('the journal of {0} cannot be used ({1}: {2}), and its update may be half done. Nothing was changed. '
                         'The files of before are in that folder, in before/ and generated/: put back by hand the ones that '
                         'are missing, and installed.json in .harness/, and move the folder out of {3}'.format(name, type(error).__name__, error, BACKUPS))


def _back_up(root, relative, seen, folder):
    """Copy a file of the project to `folder`; what is copied is what was `seen`."""
    _copy(root / relative, folder / relative)
    if _state(folder, relative, links=True)[0] != seen:
        raise ValueError('{} changed after planning'.format(relative))


def _mutate(root, release, item):
    """Apply one action, if both files are still what the plan saw."""
    current, blocked = _state(root, item['path'])
    if blocked or current != item['current']:
        raise ValueError('{} changed after planning'.format(item['path']))
    if item['action'] == 'remove':
        (root / item['path']).unlink()
    elif digest(release / item['path']) != item['new']:
        raise ValueError('{} of the release is not what it lists'.format(item['path']))
    else:
        _copy(release / item['path'], root / item['path'])


def missing_folders(root, paths):
    """The folders that writing these paths creates: undoing takes them away if nothing else is in them."""
    return sorted({folder.as_posix() for path in paths for folder in list(Path(path).parents)[:-1]
                   if not (root / folder).exists()})


@contextlib.contextmanager
def _turn(root):
    """One update at a time in a project: what reads the inventory to change it does both in its turn. It gives the handle of
    the lock: a render that outlives its update keeps it."""
    try:
        handle = os.open(str(root / '.harness'), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except FileNotFoundError:
        raise ValueError('the project has no {}; run update-adopt first'.format(INVENTORY))
    except OSError:
        raise ValueError('.harness must be a folder, and not a link')
    try:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError('another update of this project is running; try again when it ends')
        except OSError:
            pass  # a disk without locks
        yield handle
    finally:
        with contextlib.suppress(OSError):  # for all that have the handle, as what a program of the project left running
            fcntl.flock(handle, fcntl.LOCK_UN)
        os.close(handle)


def _updates(root):
    """[(folder, journal)] of the updates that can be undone, from the oldest to the newest. One without a journal changed
    nothing, and one whose journal is damaged stops everything: it may be half done."""
    base = root / BACKUPS
    if base.is_symlink() or not base.is_dir():
        return []
    found = [(folder, _journal(root, folder)) for folder in base.iterdir()
             if not UNDONE.search(folder.name) and os.path.lexists(str(folder / 'journal.json'))]
    found = [pair for pair in found if pair[1]['state'] in OPEN]
    ordered = sorted([pair for pair in found if 'order' in pair[1]], key=lambda pair: (pair[1]['order'], pair[0].name))
    for when, _name, pair in sorted((_when(pair[0]), pair[0].name, pair) for pair in found if 'order' not in pair[1]):
        ordered.insert(max([0] + [place for place, other in enumerate(ordered, 1) if _when(other[0]) <= when]), pair)
    return ordered


def _when(folder):
    """When it was done: nothing writes its .gitignore again. An earlier version left none, nor an order."""
    ignored = folder / '.gitignore'
    return (ignored if ignored.is_file() else folder).stat().st_mtime_ns


def refuse_interrupted(root):
    for folder, journal in _updates(root):
        if journal['state'] == 'started':
            raise ValueError('interrupted update {} must be restored first (update-restore)'.format(folder.name))


def _new_folder(root, identifier):
    """A folder for this update. One of the same name without a journal is of an update that changed nothing."""
    folder, number = root / BACKUPS / identifier, 1
    while os.path.lexists(str(folder)):
        if folder.is_dir() and not folder.is_symlink() and not os.path.lexists(str(folder / 'journal.json')):
            shutil.rmtree(str(folder))
            break
        number += 1
        folder = root / BACKUPS / '{}-{}'.format(identifier, number)
    folder.mkdir()
    return folder


def run(root, release, head, work, document, turn, conflicts=(), last=None, made=None):
    """Apply the actions of `work` and then `last`, with a backup; `document` is the inventory that they leave. After a
    failure the project is as it was. `head` has the id, `from` and `to`, and `turn` is what `_turn` gave to whoever planned
    this. `made` has the content of the files that are not taken from the release: {path: bytes}. Returns the journal."""
    if _blocked(root, BACKUPS + '/x'):
        raise ValueError('.harness must not contain symlinks')
    (root / BACKUPS).mkdir(parents=True, exist_ok=True)
    others = _updates(root)
    folder = _new_folder(root, head['id'])
    journal = dict(head, id=folder.name, state='started',
                   order=1 + max([other.get('order', 0) for _folder, other in others] or [0]),
                   folders=missing_folders(root, [item['path'] for item in work if item['current'] is None]),
                   actions=[{'path': item['path'], 'action': item['action'], 'before': item['current'],
                             'after': item['new']} for item in work],
                   conflicts=[{'path': item['path'], 'reason': item['reason']} for item in conflicts])
    try:  # Back up everything first, then record intent, then change files.
        (folder / '.gitignore').write_text('*\n', encoding='utf-8')  # the copies may hold what git must not see
        shutil.copy2(str(root / INVENTORY), str(folder / 'installed.json'))
        for item in work:
            if item['current'] is not None:
                _back_up(root, item['path'], item['current'], folder / 'before')
        for path, content in (made or {}).items():
            (folder / 'after' / path).parent.mkdir(parents=True, exist_ok=True)
            (folder / 'after' / path).write_bytes(content)
            shutil.copymode(str(root / path), str(folder / 'after' / path))
        for item in conflicts:
            if item['new'] is not None:
                _copy(release / item['path'], folder / 'incoming' / item['path'])
        _write_json(folder / 'journal.json', journal)
    except BaseException:
        shutil.rmtree(str(folder), ignore_errors=True)
        raise
    try:
        for item in sorted([*work, {'path': INVENTORY, 'new': ''}], key=lambda item: rank(item['path'], item['new'] if release else '')):
            if item['path'] == INVENTORY:
                _write_json(root / INVENTORY, document)
            else:
                _mutate(root, folder / 'after' if item['path'] in (made or {}) else release, item)
        if last:
            last(folder, journal, turn)
        journal['record'] = _state(root, RECORD, links=True)[0]
        _write_json(folder / 'journal.json', dict(journal, state='complete'))
        DONE.append(folder.name)
    except BaseException as error:
        said = _give_back(root, folder)
        if not isinstance(error, Exception):  # the person stopped it
            print(said, file=sys.stderr)
            raise
        raise ValueError('{}; {}'.format(error, said)) from error
    return dict(journal, state='complete')


def _give_back(root, folder):
    """Undo at once an update that failed, and say how that went."""
    try:
        _count, left, kept_in = _undo(root, [(folder, _journal(root, folder))], leave=True)
    except BaseException as error:  # the person may stop this too
        return ('and what had changed could not be restored: {}. The copies are in {}/{}: run update-restore'.format(
            error or 'it was stopped', BACKUPS, folder.name))
    return 'nothing was applied: the project is as it was' + (
        ', but for what somebody edited, or may have edited, meanwhile: {}. Its text of before is in {}/{}'.format(
            ', '.join(left), BACKUPS, kept_in) if left else '')


def restore_update(root, overwrite_edits=False, identifier=None, through=None):
    """Undo the newest update, or the one of `identifier` with what was accepted after it: nothing, if the last of that is not `through`."""
    root = Path(root).resolve()
    if _blocked(root, BACKUPS + '/x') or not (root / BACKUPS).is_dir():
        raise ValueError('no update to restore')
    with _turn(root):
        found = _updates(root)
        names = [folder.name for folder, _journal_of in found]
        if identifier is not None and identifier not in names:
            raise ValueError('no update {} to restore'.format(identifier))
        if not found:
            raise ValueError('no update to restore')
        if through is not None and through != names[-1]:
            raise Changed('nothing was restored: {} was done after what was shown. Look again at what would be undone'.format(names[-1]))
        halfway = [folder.name for folder, journal in found if journal['state'] == 'started']
        first = names.index(identifier or (halfway or names[-1:])[0])
        chosen, order = found[first:], max([0] + [journal.get('order', 0) for _folder, journal in found[:first]])
        later = [name for name in names[first + 1:] if not name.startswith('accept-')]
        if later:
            raise ValueError('update {} is later than {}: restore it first'.format(later[-1], names[first]))
        for number, (_folder, journal) in enumerate(chosen, 1):  # one of an earlier version has only its date, which changes
            journal['order'] = order + number
        last = chosen[-1][1]
        rendered = last['state'] == 'complete' and last.get('record', 'not known') != _state(root, RECORD, links=True)[0]
        count, _left, _name = _undo(root, chosen[::-1], overwrite=overwrite_edits, keep=identifier is not None)
    result = {'restored': names[first], 'files': count}
    said = _stale(root, [journal for _folder, journal in chosen]) if rendered else []
    result.update({'notes': said} if said else {})
    return dict(result, accepted=names[first + 1:]) if chosen[1:] else result


def _stale(root, journals):
    """What to say when somebody rendered after these updates: they are undone, and what that render wrote may be of another text."""
    import update_render
    items = [dict(item, current=item['before'], new=item['after']) for journal in journals for item in journal['actions']]
    with contextlib.suppress(*BROKEN):  # it is undone, whatever the project has now
        return update_render.notes(root, items, any(journal.get('generated') for journal in journals), way='Run')
    return []


def _wanted(journals):
    """{path: (state of before, state that the updates left, folder of the copy, whether it is generated)}."""
    wanted = {}
    for folder, journal in journals:  # from the newest: the oldest one says how a file was, and the newest how it is
        for name, items in (('generated', journal.get('generated', ())), ('before', journal['actions'])):
            for item in items:
                path = item['path']
                _was, after, _copies, made = wanted.get(path, (None, item['after'], None, False))
                wanted[path] = item['before'], after, folder / name, made or name == 'generated'
    return wanted


def _undo(root, journals, overwrite=False, leave=False, keep=False):
    """Undo these updates, [(folder, journal)] from the newest. A file that somebody edited, or something in its place, stops it
    before any change; `leave` skips that file, `overwrite` replaces an edited one. `keep`: the paths of update-keep stay the
    project's. Returns (files returned, files left, name of the last folder)."""
    record, cut = {}, ()
    if any('snapshot' in journal or journal.get('generated') for _folder, journal in journals):
        import update_render  # it imports this module's helpers
        record = update_render.record_of(root)
        for _folder, journal in journals:
            if 'snapshot' in journal:
                cut = list(journal['snapshot'])
                journal['generated'] = update_render.written(root, journal.pop('snapshot'), journal['clis'])
    wanted, steps, edited, in_the_way = _wanted(journals), [], [], []
    oldest, journal = journals[-1]
    # The record goes last: until then it says which files a render wrote.
    for path in sorted(wanted, key=lambda path: (path == RECORD, rank(path, wanted[path][1], True), path)):
        before, after, copies, made = wanted[path]
        now, blocked = _state(root, path, made)
        if not blocked and now == before:
            continue  # this step never ran, or was already undone
        if blocked:
            in_the_way.append('{} ({})'.format(path, blocked))
        ours = not blocked and (now == after or made and (path == RECORD or now is not None and now == record.get(path)))
        if not ours:
            edited.append(path)
        if ours or overwrite:
            steps.append((path, now, before, copies, not ours or made and path not in record))
        reason = _blocked(oldest, 'edited/' + path)
        if steps and steps[-1][0] == path and steps[-1][4] and reason:
            raise ValueError('nothing was restored: {}/edited/{} cannot be written ({})'.format(oldest.name, path, reason))
    if in_the_way and not leave:
        raise ValueError('nothing was restored: {} is in the way. Move it to another place and run update-restore again'.format(', '.join(in_the_way)))
    if edited and not (overwrite or leave):
        raise ValueError('edited after the update, restore would overwrite: {}. Rerun with --overwrite-edits to discard those edits.'.format(', '.join(edited)))
    lost = [path for path, _now, before, copies, _kept in steps
            if before is not None and _state(copies, path, True)[0] != before]
    if lost:
        raise ValueError('nothing was restored: the copy of {} is not there or has changed'.format(', '.join(lost)))
    keep = keep or journal.get('keep', False)
    document = _inventory_of_before(root, oldest, wanted, keep)
    journal.update(state='started', keep=keep)
    for folder, entry in journals:
        _write_json(folder / 'journal.json', entry)
    for path, now, before, copies, kept in steps:
        if _state(root, path, wanted[path][3]) != (now, None):
            raise ValueError('{} changed while it was being restored; run update-restore again'.format(path))
        if kept and now is not None:  # somebody edited it, or no record says that nobody did
            _copy(root / path, oldest / 'edited' / path)
        if before is not None:
            _copy(copies / path, root / path)
        elif now is not None:
            (root / path).unlink()
    if cut:
        update_render.clean_cut(root, cut)
    for path in wanted:
        if not _below_link(root, path):
            _temporary(root / path)
    for relative in sorted({name for _folder, entry in journals for name in entry.get('folders', ())}, reverse=True):
        with contextlib.suppress(OSError):  # not there, or not empty
            if not _below_link(root, relative):
                (root / relative).rmdir()
    if keep:
        _write_json(root / INVENTORY, document)
    else:
        _copy(oldest / 'installed.json', root / INVENTORY)
    for folder, entry in journals:
        _write_json(folder / 'journal.json', dict(entry, state='restored'))
        serial = 1
        while (folder.parent / '{}.restored-{}'.format(folder.name, serial)).exists():
            serial += 1
        folder = folder.rename(folder.parent / '{}.restored-{}'.format(folder.name, serial))
    DONE.append(folder.name)
    return len(steps), [path for path in edited if not overwrite], folder.name


def _inventory_of_before(root, folder, wanted, keep):
    """The inventory of before an update; with `keep`, with the files that the person has since declared the project's."""
    try:
        reason = _blocked(folder, 'installed.json')
        if reason:
            raise ValueError(reason)
        document = json.loads((folder / 'installed.json').read_text(encoding='utf-8'))
        files = document['files']
        if any(entry['ownership'] not in ('framework', 'seed') for entry in files.values()):
            raise ValueError('an owner that no inventory has')
    except BROKEN as error:
        raise ValueError('nothing was restored: the inventory of before in {}/{} cannot be used ({}: {})'.format(
            BACKUPS, folder.name, type(error).__name__, error))
    for path, entry in (inventory.load(root) or {'files': {}})['files'].items() if keep else ():
        stays = wanted[path][0] is not None if path in wanted else os.path.lexists(str(root / path))
        if entry['ownership'] == 'seed' and (path in files or stays):
            files[path] = dict(files.get(path, entry), ownership='seed')
            if path in document.get('conflicts', ()):
                document['conflicts'].remove(path)
    return document
