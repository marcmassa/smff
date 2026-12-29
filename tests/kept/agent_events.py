"""One line in the activity log for a session, a turn of it or a sub-agent of an agent CLI that starts or ends; standard library only.

The hooks that the adapters of Claude Code and Codex render run it, as `./.agents/bootstrap.sh on-agent --hook-input
--agent NAME`, with the event as JSON on standard input. Both CLIs give the same names to the events and to the fields
used here. That command drops what is printed and always exits 0: in both CLIs a hook that exits 2, or that answers, can
keep a sub-agent at work or add to what a session reads.

Of the event only its name, the type of the sub-agent and a short hash of each identifier are kept. The `session` of
a sub-agent is the one it belongs to. An identifier can start again after its end: a session is resumed, a sub-agent gets
another message. It can also end twice, when it was kept at work after the first.
"""
import argparse
import hashlib
import json
import os
import re
import select
import sys
import time

import events

NAMES = {'SessionStart': 'session started', 'SessionEnd': 'session finished',
         'SubagentStart': 'agent started', 'SubagentStop': 'agent finished', 'UserPromptSubmit': 'turn started',
         'Stop': 'turn finished', 'StopFailure': 'turn finished', 'Interrupt': 'turn finished'}
WAIT = 1  # seconds for the whole input: a CLI that keeps the stream open does not hold its session


def _read(stream):
    parts, end = [], time.monotonic() + WAIT
    while select.select([stream], [], [], max(0, end - time.monotonic()))[0]:
        part = os.read(stream.fileno(), 1 << 20)
        if not part:
            break
        parts.append(part)
    return b''.join(parts)


def _short(identifier):
    """The first 12 characters of its hash, which join the lines of the log and lead to no conversation."""
    if not isinstance(identifier, str) or not identifier:
        raise ValueError('an event without its identifier')
    return hashlib.sha256(identifier.encode()).hexdigest()[:12]


def line(given):
    """(event, its own fields) of what a hook received; None for what is not recorded."""
    event = NAMES.get(given['hook_event_name'])
    if event is None or event == 'session started' and given.get('source') == 'compact':  # it goes on: it did not start
        return None
    log = {'session': _short(given['session_id'])}
    if event.startswith('agent'):
        if not given['agent_type']:  # Claude Code ends its own helpers, such as the suggestions, with an empty type
            return None
        log.update(id=_short(given['agent_id']), type=re.sub(r'[^\w.:+-]+', '-', given['agent_type'])[:100])
    return event, log


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--root', default='.')
    parser.add_argument('--hook-input', action='store_true', required=True, help='the event comes on standard input')
    parser.add_argument('--agent', help='the CLI, because its hooks do not always have a variable that names it')
    args = parser.parse_args(argv)
    if args.agent:
        os.environ.setdefault('HARNESS_AGENT', args.agent)
    found = line(json.loads(_read(sys.stdin)))
    if found:
        events.emit(args.root, found[0], None, found[1])
    return 0


if __name__ == '__main__':
    sys.exit(main())
