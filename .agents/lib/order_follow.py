#!/usr/bin/env python3
"""Follows one command `order` of the panel, apart from it.

It says, in a line of JSON, that the order began or how the command ended. At the end it writes the line of the activity log, also when the panel
was killed.
"""
from contextlib import suppress
import json
import os
import subprocess
import sys
import tempfile
import time

from panel_actions import OUTPUT
import panel_run

PIPE = 3  # the number of the pipe in the command, so that what runs is what was shown


def main():
    asked = json.loads(sys.stdin.buffer.read().decode())
    if asked['pipe'] is not None and asked['pipe'] != PIPE:
        os.dup2(asked['pipe'], PIPE)
        os.close(asked['pipe'])
    began, errors = time.monotonic(), tempfile.TemporaryFile()
    process = subprocess.Popen(asked['command'], cwd=asked['folder'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=errors, start_new_session=True,
                               pass_fds=() if asked['pipe'] is None else (PIPE,))
    if asked['pipe'] is not None:
        os.close(PIPE)
    with process.stdin, suppress(OSError):
        process.stdin.write(asked['text'].encode())
    first, last = process.stdout.readline(), b''
    if first and asked['pipe'] is not None:
        panel_run._say(state='pass', seconds=round(time.monotonic() - began, 1), output=first.decode('utf-8', 'replace'))
    for line in process.stdout:
        last = line
    code, seconds = process.wait(), round(time.monotonic() - began, 1)
    if not first or asked['pipe'] is None:
        said = first + panel_run._tail(errors.fileno(), OUTPUT)[0] if code else first
        panel_run._say(state='fail' if code else 'pass', seconds=seconds, output=said.decode('utf-8', 'replace'))
    with suppress(ValueError, AttributeError):
        asked['feature'] = json.loads(last or first).get('feature') or asked['feature']
    panel_run._record(asked, 'fail' if code else 'pass', seconds)


if __name__ == '__main__':
    main()
