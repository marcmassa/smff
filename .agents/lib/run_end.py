#!/usr/bin/env python3
"""The end of an agent run, for `on-run-end`; standard library only.

With the module `insight` the digests whose source changed are refreshed first; then the project's own
on_run_end hooks run. It never fails the run: exit 0, and at most one line, on standard error.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import optional


def fire(root):
    """Run the project's on_run_end hooks; the runner skips its built-in digest step. Returns what to report."""
    try:
        hooks = json.loads((Path(root) / '.agents/agentic.json').read_text(encoding='utf-8')).get('hooks') or []
    except (OSError, ValueError, AttributeError):
        return []
    if not any(isinstance(hook, dict) and hook.get('event') == 'on_run_end' for hook in hooks):
        return []
    try:
        result = subprocess.run([str(Path(root) / 'hooks/run-hooks.sh'), 'on_run_end'], cwd=str(root),
                                stdin=subprocess.DEVNULL, env=dict(os.environ, HARNESS_RUN_END_DIGESTED='1'),
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    except OSError as error:
        return ['on_run_end hooks: {}'.format(error)]
    return [] if result.returncode == 0 else ['on_run_end hooks failed: ' + (
        result.stdout.strip().splitlines() or ['exit {}'.format(result.returncode)])[-1]]


def say(notes):
    if notes:
        line = 'digest: ' + '; '.join(notes)
        print(line if len(line) <= 240 else line[:239] + '…', file=sys.stderr)


def drain(stream, seconds=0.2):
    """Take what the CLI sends (the event carries nothing used here) without waiting on an open stream."""
    import select
    end = time.monotonic() + seconds
    try:
        while not stream.isatty():
            left = end - time.monotonic()
            if left <= 0 or not select.select([stream], [], [], left)[0] or not os.read(stream.fileno(), 65536):
                return
    except (OSError, ValueError):
        return


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--root', default='.')
    parser.add_argument('--hook-input', action='store_true', help='a CLI hook event comes on standard input')
    parser.add_argument('--no-hooks', action='store_true', help='skip the project\'s on_run_end hooks')
    args = parser.parse_args(argv)
    if args.hook_input:
        drain(sys.stdin)
    digest = optional.report('insight', 'digest')
    if digest:
        return digest.run_end(args.root, fire=not args.no_hooks)
    if not args.no_hooks:
        say(fire(args.root))
    return 0


if __name__ == '__main__':
    sys.exit(main())
