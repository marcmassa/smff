#!/usr/bin/env python3
"""The command that tells an event of the flow, `./.agents/bootstrap.sh emit NAME [options]`; standard library only.

The core runs it through optional.py, so without this module it says nothing and exits 0. See docs/telemetry.md.
"""
import argparse
from pathlib import Path
import re
import sys

import events

NAME = re.compile(r'^[a-z][a-z ]{1,40}$')


def _typed(text):
    if text in ('true', 'false'):
        return text == 'true'
    for kind in (int, float):
        try:
            return kind(text)
        except ValueError:
            pass
    return text


def _pairs(items):
    return [item.split('=', 1) for item in items if '=' in item]


def _counts(path):
    """What a check.sh log says it passed and failed; nothing for one that is empty or cannot be read."""
    passed = failed = total = 0
    try:
        with Path(path).open(errors='replace') as log:
            for line in log:
                total += 1
                passed += '[PASS]' in line
                failed += '[FAIL]' in line or '[ERROR]' in line
    except OSError:
        return {}
    return {'passed': passed, 'failed': failed} if total else {}


def main(argv=None):
    parser = argparse.ArgumentParser(description='Tell an event of the flow to telemetry and to the activity log.')
    parser.add_argument('name')
    parser.add_argument('--root', default='.')
    parser.add_argument('--feature-id')
    parser.add_argument('--prop', action='append', default=[], metavar='K=V', help='for both')
    parser.add_argument('--log', action='append', default=[], metavar='K=V', help='for the activity log only')
    parser.add_argument('--log-only', action='store_true', help='send nothing')
    parser.add_argument('--count-log', help='a check.sh log: adds passed and failed counts')
    parser.add_argument('--check-exit', type=int)
    parser.add_argument('--check-secs', type=int)
    args = parser.parse_args(argv)
    if not NAME.fullmatch(args.name):
        print('[FAIL] emit: event name must match ' + NAME.pattern, file=sys.stderr)
        return 2
    kinds = events.KNOWN.get(args.name, {})
    properties = {'feature_id': args.feature_id} if args.feature_id else {}
    log = {'feature': args.feature_id}
    properties.update((key, _typed(value)) for key, value in _pairs(args.prop))
    # By the table and not by its look: a commit can be all digits.
    log.update((key, _typed(value) if kinds.get(key) in ('count', 'seconds') else value)
               for key, value in _pairs(args.prop + args.log))
    counts = _counts(args.count_log) if args.count_log else {}
    properties.update(counts)
    log.update(counts)
    if args.check_exit is not None:
        log['result'] = 'pass' if args.check_exit == 0 else 'fail'
        properties.update(result=log['result'], exit_code=args.check_exit, fresh=properties.get('fresh') is True)
        if properties.get('mode') in ('py', 'ts', 'go', 'spec'):
            properties['mode'] += '_only'
    if args.check_secs is not None:
        properties['duration_s'] = log['seconds'] = args.check_secs
    events.emit(args.root, args.name, None if args.log_only else properties, log)
    return 0


if __name__ == '__main__':
    sys.exit(main())
