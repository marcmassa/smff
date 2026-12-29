"""The approvals that the orders of a repository left, until the person approves again.

An order that can write can also approve. So each one notes first in `orders/.approvals` what every feature had (`open`). At its end what is new goes to
`left`; if that look cannot be made, the note stays, also without its record, and each look compares with it. `person` has the approvals that a person
is known to have given. A mark is the digest of a whole approval.
"""
from contextlib import suppress
import fcntl
import hashlib
import json
import os
from pathlib import Path

import events
import git_state
import order_record
from order_files import inside, within
from order_record import load
from order_processes import MARK, runs

LIST, MANIFEST = 'feature_list.json', '.agents/agentic.json'
BEFORE = 'pending', 'spec_ready'  # the states that need no approval
NOTHING = ['pending', None, None, True]  # what a feature that was not there had
LEDGER = '.approvals'


def _mark(approval):
    return hashlib.sha256(json.dumps(approval, sort_keys=True).encode()).hexdigest()[:24] if approval else None


def _now(root, entry):
    """[its state, the marks of its approval in the list and in the record of its work, whether it needs one]."""
    work = None
    with suppress(ValueError, TypeError, KeyError):
        work = load(Path(root) / 'progress/work' / (entry['name'] + '.json')).get('approval')
    return [entry.get('status'), _mark(entry.get('spec_approval')), _mark(work), entry.get('sdd') is not False]


def _valid(root, now):
    """The mark of the approval that counts: with a team policy, that of the record."""
    with suppress(ValueError):
        return now[2] if load(Path(root) / MANIFEST).get('team_policy') else now[1]
    return now[1] or now[2]


def look(root):
    """{feature: what it has now}, or ValueError."""
    said = load(Path(root) / LIST).get('features')
    if not isinstance(said, list) or not all(isinstance(one, dict) and isinstance(one.get('id'), str) for one in said):
        raise ValueError('{} has no list of features'.format(Path(root) / LIST))
    found = {one['id']: _now(root, one) for one in said}
    if len(found) != len(said):
        raise ValueError('{} has a feature twice'.format(Path(root) / LIST))
    return found


def _news(was, now, new, person):
    """([the marks that it did not have], whether it began). To begin what was approved is what an order to build does."""
    begun = now[0] not in BEFORE and was[0] in BEFORE and (new or now[3] and not any(now[1:3]))
    return [mark for mark in now[1:3] if mark and mark not in was[1:3] and mark not in person], begun


def _read(orders):
    """The ledger. One that cannot be read is `lost`: then only what is in `person` counts as approved."""
    there = os.path.lexists(orders / LEDGER)
    with suppress(ValueError, LookupError, TypeError, AttributeError):  # its shape can be wrong
        said = order_record.read_json(orders, LEDGER)
        lists = [*said['left'].values(), *said['person'].values()]
        for item in said['open'].values():
            lists += [row for was in item['folders'].values() for row in (was or {}).values() if row[3] is not None and item['new'] is not None]
        if all(isinstance(one, list) and all(part is None or isinstance(part, (str, bool)) for part in one) for one in lists):
            return said
    return {'open': {}, 'left': {}, 'person': {}, 'lost': there}


def _change(orders, work):
    """What `work` gives, once what it did to the ledger is written."""
    with open(os.open(orders / (LEDGER + '.lock'), os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600), 'rb') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        ledger = _read(orders)
        found = work(ledger)
        ledger['open'] = {name: item for name, item in ledger['open'].items() if item['folders']}
        order_record.write_json(orders, LEDGER, ledger)
        return found


def _close(ledger, name, folder, now, base=None):
    """Takes out what an order that ended left open in a folder; `base` is for a copy that it made. (What it added, what it moved)."""
    item, added, moved = ledger['open'][name], [], []
    was = item['folders'].pop(folder, base)
    for one, said in now.items():
        marks, begun = _news((was or {}).get(one, NOTHING), said, item['new'], ledger['person'].get(one, ()))
        left = marks + [None] * (begun and said[3] and not any(said[1:3]))
        if left:
            ledger['left'][one] = list(dict.fromkeys(ledger['left'].get(one, []) + left))
        if marks or begun:
            moved.append({'id': one, 'status': said[0], 'approval': marks[0] if marks else None, 'folder': folder})
        if was is not None and one not in was:
            added.append(one)
    return added, moved


def _looks(root):
    """{a folder that an order there can write: what its features have, or None when that cannot be read}."""
    found = {}
    for folder in within(root):
        try:
            found[folder] = look(folder) if os.path.lexists(os.path.join(folder, LIST)) else {}
        except ValueError:
            found[folder] = None  # then no approval is known to be of before
    return found


def begin(orders, name, root, new):
    """Notes what there is before an order that may write. It has the turn of the folder, so no older one works there."""
    now = _looks(root)

    def work(ledger):
        for other, item in ledger['open'].items():
            for folder in [one for one in item['folders'] if now.get(one) is not None]:
                _close(ledger, other, folder, now[folder])
        ledger['open'][name] = {'new': new, 'folders': now}
    _change(orders, work)


def forget(orders, name):
    """The order did not begin."""
    with suppress(OSError, ValueError):
        _change(orders, lambda ledger: ledger['open'].pop(name, None))


def end(orders, name, root):
    """What the order `added` to the list, and what it `moved`, also in a copy inside: {id, status, approval, folder}. None: not known."""
    def work(ledger):
        was, now = dict(ledger['open'][name]['folders']), _looks(root)
        if was[str(root)] != {}:
            look(root)  # it had a list
        if any(now[one] is None and was.get(one, {}) is not None for one in now):
            raise ValueError('a list cannot be read')
        added, moved = _close(ledger, name, str(root), now[str(root)])
        for one in {**was, **now}:
            if one != str(root) and now.get(one, {}) is not None:  # a copy that is not there has nothing
                moved += _close(ledger, name, one, now.get(one, {}), was[str(root)])[1]
        return {'added': added, 'moved': moved}
    try:
        return _change(orders, work)
    except (OSError, ValueError, KeyError):
        return {'added': None, 'moved': None}


def _runs(orders, name):
    with suppress(OSError, ValueError, KeyError, TypeError):
        return runs(order_record.saved(orders / name))
    return False


def left(common, folder, entry):
    """`order`: one of a new feature works in this folder now. `moved`: one left this feature approved or begun, and the person has not approved
    it since. Or None."""
    try:
        orders = order_record.place(common)
    except ValueError:
        return None
    ledger, now, number = _read(orders), _now(folder, entry), entry.get('id')
    mark, person = _valid(folder, now), ledger['person'].get(number, ())
    begun = mark is None and now[0] not in BEFORE and now[3]
    found = begun if mark is None else mark not in person
    moved = found and (ledger.get('lost') or mark in ledger['left'].get(number, ()))
    folder = os.path.realpath(folder)
    for name, item in ledger['open'].items():
        of = folder if folder in item['folders'] else next((one for one in item['folders'] if inside(folder, [one])), None)
        if of is None:
            continue
        if item['new'] and _runs(orders, name):
            return 'order'
        marks, began = _news((item['folders'][of] or {}).get(number, NOTHING), now, item['new'], person)
        moved = moved or mark in marks or began and mark is None
    return 'moved' if moved else None


def trust(common, folder, entry):
    """The approval that a feature has now is of the person."""
    with suppress(ValueError):  # without orders there is nothing to tell apart
        orders, mark = order_record.place(common), _valid(folder, _now(folder, entry))

        def work(ledger):
            number = entry['id']
            ledger['person'][number] = list(dict.fromkeys([*ledger['person'].get(number, ()), mark]))
            ledger['left'][number] = [one for one in ledger['left'].get(number, ()) if one not in (mark, None)]
        if mark:
            _change(orders, work)


def receive(root, event, _properties, log):
    """Notes an approval of a terminal, unless an order may write: it could be its own, without its mark."""
    common = git_state.common_folder(root) if event == 'approval recorded' and log and not os.environ.get(MARK) else None
    if common and events.KINDS['word'](log.get('feature')):
        with suppress(ValueError):
            if not any(order_record.holder(turn)[1] == 'write' for turn in order_record.place(common).glob('.turn-*')):
                for entry in load(Path(root) / LIST)['features']:
                    if entry.get('id') == log['feature']:
                        trust(common, root, entry)
