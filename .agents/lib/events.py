"""Tells what happens in the flow to the modules that listen; standard library only.

Each file in "listeners" of an installed module of the catalogue has `receive(root, event, properties, log)`:
`properties` are for telemetry, and None sends nothing; `log` has the fields of KNOWN, for the activity log, and is
None for an event that is not there. No listener changes the result of the command that tells the event.
The command `./.agents/bootstrap.sh emit` is `emit.py`, of the module `insight`.
"""
from pathlib import Path
import re

import optional
from git_state import OBJECT_ID

WORD = re.compile(r'[\w.:+-]{1,100}')
MOMENT = re.compile(r'\d{4}(-\d\d){2}T\d\d(:\d\d){2}Z', re.A)
SESSION = {'session': 'word'}
AGENT = dict(SESSION, id='word', type='word')
# event -> its own fields, each with the values it can have or the name of a kind. Every event has `feature` too.
KNOWN = {
    'spec started': {}, 'spec checked': {}, 'approval recorded': {}, 'review started': {},
    'feature transitioned': {'from': 'word', 'to': 'word'},
    'phase checked': {'phase': 'count', 'phases': 'count', 'result': ('build', 'checks_failed', 'done'),
                      'failed_checks': 'names'},
    'work stopped': {'reason': ('person', 'budget', 'dependency', 'capacity', 'conflict', 'failed', 'other')},
    'review recorded': {'round': 'count', 'result': ('approve', 'changes'), 'majors': 'count', 'minors': 'count'},
    'session started': SESSION, 'session finished': SESSION, 'turn started': SESSION, 'turn finished': SESSION,
    'agent started': AGENT, 'agent finished': AGENT,
    'checks finished': {'result': ('pass', 'fail'), 'seconds': 'seconds', 'passed': 'count', 'failed': 'count'},
    'tests finished': {'suite': 'name', 'tree': 'tree', 'tests': 'count', 'failed': 'count', 'skipped': 'count',
                       'seconds': 'seconds', 'slowest': 'times', 'failures': 'names'},
    'faults finished': {'tree': 'tree', 'caught': 'count', 'missed': 'count'},
    'verification started': {'run': 'word', 'commit': 'commit', 'pid': 'count', 'since': 'moment'},
    'verification finished': {'run': 'word', 'commit': 'commit', 'result': ('pass', 'fail', 'unknown'),
                              'seconds': 'seconds'},
    'merge finished': {'commit': 'commit', 'result': ('merged', 'refused')},
    'action finished': {'action': 'word', 'result': ('pass', 'fail'), 'seconds': 'seconds'},
}
KINDS = {
    'count': lambda value: type(value) is int and 0 <= value < 10 ** 15,
    'seconds': lambda value: type(value) in (int, float) and 0 <= value < 10 ** 9,  # neither `inf` nor `nan`
    'word': lambda value: isinstance(value, str) and WORD.fullmatch(value) is not None,
    'name': lambda value: isinstance(value, str) and 0 < len(value) <= 200 and value.isprintable(),
    'names': lambda value: isinstance(value, list) and len(value) <= 50 and all(map(KINDS['name'], value)),
    'times': lambda value: isinstance(value, list) and len(value) <= 10 and all(
        isinstance(pair, (list, tuple)) and len(pair) == 2 and KINDS['name'](pair[0]) and KINDS['seconds'](pair[1])
        for pair in value),
    'moment': lambda value: isinstance(value, str) and MOMENT.fullmatch(value) is not None,
    'commit': lambda value: isinstance(value, str) and OBJECT_ID.fullmatch(value) is not None,
    'tree': lambda value: value is None or KINDS['commit'](value),  # None: with uncommitted changes
}


def _listeners():
    """(module, name) of each installed file that listens; none in a broken catalogue, which check.sh reports."""
    try:
        return [(module, Path(path).stem) for module, entry in optional.catalogue().items()
                for path in entry.get('listeners', ()) if optional.installed(module)]
    except Exception:  # noqa: BLE001
        return []


def _known(event, log):
    """What `log` has of the fields of the event, without a value that is not what the table says."""
    if log is None or event not in KNOWN:
        return None
    kinds = dict(KNOWN[event], feature='word')
    return {field: value for field, value in log.items() if field in kinds and (
        value in kinds[field] if isinstance(kinds[field], tuple) else KINDS[kinds[field]](value))}


def emit(root, event, properties=None, log=None):
    """Tell an event to each installed listener. Never raises; returns nothing."""
    for module, name in _listeners():
        try:
            optional.report(module, name).receive(root, event, properties, _known(event, log))
        except (Exception, SystemExit):  # noqa: BLE001 - the next one is still told, and the command goes on
            pass
