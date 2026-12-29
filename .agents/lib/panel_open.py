"""What is open in a project before something changes it. It runs nothing of the project and asks git for no file.

Each one is {what, who, since, why}. These stop a change: `order` (who: its feature or its name), `verification` (its commit, if the log
says it), `unfinished` (the update) and `unknown` (`why`). These are only said: `session` (its CLI, without an end in 12 hours) and `log`
(`why` no session can be known: `insight`, `off`, `version` or an error).
"""
import fcntl
import json
import os
from pathlib import Path
import sys
import time

import events
import git_state
import optional
import panel_files
from panel_files import MANIFEST, Notes, moment, visible, why
import panel_framework
import panel_git
import panel_hooks
import panel_read
from panel_swarm import LIMIT, worked

SAID = 2000  # characters of why something cannot be known: the way out is at its end
STOPS = ('order', 'verification', 'unfinished', 'unknown')


def _one(what, who=None, since=None, why=None):
    return {'what': what, 'who': who and visible(str(who)[:200]), 'since': since, 'why': why}


def _runs(said):
    """Whether the process of an order is still the one that began. ValueError when its record does not say which it is."""
    pid, since = said.get('pid'), moment(said.get('since'))
    if not pid or not events.KINDS['count'](pid) or since is None and git_state.process_start(pid):
        raise ValueError('it does not say which process runs it')
    return since is not None and panel_read._alive({'alive': None, 'since': since, 'pid': pid}) is not False


def _running(common):
    """(its name, what is said) of each order that runs, by its record. At the end, ValueError if one cannot be used."""
    try:
        there = panel_files.entries(os.path.join(common, 'smff'), 'orders', [common])
    except FileNotFoundError:
        return
    wrong = None
    for name, path in sorted(there.items()):
        try:
            said = panel_files.load(os.path.join(path, 'order.json'), [common])
            if said['result'] == 'running' and _runs(said):
                yield name, _one('order', said.get('feature') or name, moment(said.get('from')))
        except (FileNotFoundError, NotADirectoryError):
            continue
        except (OSError, ValueError, KeyError, TypeError) as error:
            wrong = wrong or ValueError('{}/order.json cannot be used ({}). Delete it if no order runs'.format(path, why(error)))
    if wrong:
        raise wrong


def _orders(common):
    return [said for _, said in _running(common)]


def _held(path):
    """Whether a program has the lock of a file, which goes with it when it ends."""
    try:
        handle = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    except OSError:
        return False
    try:
        fcntl.flock(handle, fcntl.LOCK_SH | fcntl.LOCK_NB)
        return False
    except BlockingIOError:
        return True
    except OSError:
        return False  # a disk without locks
    finally:
        os.close(handle)


def _verifications(root, common, told):
    """The commits that are being verified: by the log, and by the lock of the tree where that is done, which needs no log."""
    last = panel_read.begun(told)[-panel_read.OPEN:]
    found = [_one('verification', (event['commit'] or '')[:12], event['at']) for event in last
             if panel_read._alive(dict(event, alive=None))]
    return found or [_one('verification')] * _held(str(git_state.verification_place(root, Path(common)) / 'tree.lock'))


def _unfinished(root):
    panel_framework.record(root)  # its files are such that they can be read
    journals = optional.report('fleet', 'update_journal')
    return [_one('unfinished', folder.name) for folder, journal in journals._updates(Path(root)) if journal['state'] == 'started'] if journals else []


def _sessions(root, told, notes):
    theirs = panel_files.load(os.path.join(root, MANIFEST), [root])
    lost = panel_hooks.unkept(root, theirs)
    lost = lost[2] or lost[0] if lost else next((problem['why'] for problem in notes.problems), None)
    now = int(time.time())
    return [_one('log', why=lost)] * bool(lost) + [
        _one('session', one['cli'], one['from']) for one, last in worked({'features': [], 'events': told}, now)
        if one['kind'] == 'session' and one['to'] is None and last >= now - LIMIT]


def open_in(root):
    """All that is open in a project now. It never fails."""
    try:
        found, notes = panel_git.facts(root)[0], Notes()
        common = found and os.path.realpath(str(found[0]))
        told = panel_files.events_of(panel_read._log_folder(root, common), notes)[0]
        if found and found[1]:  # it is a folder of another repository, whose log it shares
            told = [event for event in told if event['worktree'] == os.path.basename(root)]
        return (_orders(common) + _verifications(root, common, told) if common else []) + _unfinished(root) + _sessions(root, told, notes)
    except Exception as error:  # noqa: BLE001 - what is not known may be open
        return [_one('unknown', why=visible(why(error, SAID)))]


if __name__ == '__main__':  # the name of an order that runs in a folder, or null; nothing when it is not known
    here = panel_git.repository(sys.argv[1])
    print(json.dumps(next((name for name, _ in _running(os.path.realpath(str(here[0])))), None) if here else None))
