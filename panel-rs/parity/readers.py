"""The same reader checks over pipes or HTTP, on invented unversioned projects."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

from reads import HERE, ROOT
import panel_projects

GIT = """#!/bin/sh
case "$*" in
  *"/reader-"*)
    echo + >> "$HOME/trace"
    sleep 0.1
    echo - >> "$HOME/trace" ;;
  *"/delayed "*)
    echo asked >> "$HOME/delayed-calls"
    while test -f "$HOME/hold"; do sleep 0.02; done ;;
esac
echo 'fatal: not a git repository' >&2
exit 128
"""


def peaks(trace, size):
    # Unversioned folders always ask Git at stamp time and again on a full read.
    lines = iter(trace.read_text().splitlines())
    peaks = []
    for count in (size * 2, size, size, size):
        here = most = 0
        for _ in range(2 * count):
            here += 1 if next(lines) == '+' else -1
            most = max(here, most)
        assert here == 0
        peaks.append(most)
    assert not list(lines), 'a question just after /data must reuse its answer'
    return peaks


@contextmanager
def asking(name, root, live):
    if live:
        import compare
        cmd = [sys.executable, '-B', str(compare.PYTHON)] if name == 'python' else [HERE / 'target/release/smff-panel']
        panel = compare.Panel(name, cmd, dict(os.environ), root)
        try:
            yield lambda path: json.loads(panel.ask(path).partition(b'\r\n\r\n')[2])
        finally:
            panel.stop()
            panel.errors.close()
    elif name == 'python':
        panel = panel_projects.Projects(str(root))
        try:
            yield lambda path: getattr(panel, path[1:])()
        finally:
            panel.stop()
    else:
        cmd = [HERE / 'target/debug/examples/probe', '--requests', root, ROOT]
        with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as proc:
            def ask(path):
                print(path, file=proc.stdin, flush=True)
                return json.loads(proc.stdout.readline())
            yield ask


def exercise(ask, root, projects):
    path = root / 'smff/panel.json'
    path.write_text(json.dumps(dict(version=1, projects=projects)))
    for _ in range(4):
        data = ask('/data')
        assert data['listed'] and [p['root'] for p in data['projects']] == projects
        assert all(p['checks'] is None for p in data['projects'])
    ask('/line')
    found = peaks(root / 'trace', len(projects))
    assert found == [4, 4, 4, 1], found
    (root / 'trace').unlink()
    delayed, quick = [str(root / name) for name in ('delayed', 'quick')]
    path.write_text(json.dumps(dict(version=1, projects=[delayed, quick])))
    modules = ask('/modules')['projects']
    hold = root / 'hold'
    hold.touch()
    began = time.monotonic()
    slow, other = ask('/data')['projects']
    elapsed = time.monotonic() - began
    assert 2.8 < elapsed < 4.5 and slow['reading'] and 'overview' in other, (elapsed, slow)
    assert ask('/data')['projects'][0]['reading']
    calls = root / 'delayed-calls'
    assert calls.read_text().count('asked') == 1, 'a pending reader was started twice'
    hold.unlink()
    began = time.monotonic()
    while 'timeline' not in ask('/line')['projects'][0]:
        assert time.monotonic() - began < 4
        time.sleep(0.03)
    hold.touch()
    began = time.monotonic()
    slow, other = ask('/data')['projects']
    elapsed = time.monotonic() - began
    assert 0.9 < elapsed < 2.5 and slow['late'] and 'overview' in other, (elapsed, slow)
    hold.unlink()
    return found, modules


def readers(live):
    results = []
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp).resolve()
        projects = [str(root / f'reader-{i}') for i in range(6)]
        for project in projects + [root / 'smff', root / 'quick', root / 'delayed']:
            Path(project).mkdir()
        (root / 'quick/.agents').mkdir()
        (root / 'quick/.agents/agentic.json').write_text('{"activity": {}}')
        (root / 'quick/.harness').mkdir()
        (root / 'quick/.harness/installed.json').write_text('{"files": {}}')
        (root / 'git').write_text(GIT)
        (root / 'git').chmod(0o700)
        with patch.dict(os.environ, HOME=str(root), XDG_CONFIG_HOME=str(root), XDG_CACHE_HOME=str(root / 'cache'),
                        PATH=str(root) + ':' + os.environ['PATH']):
            for name in ('python', 'rust'):
                with asking(name, root, live) as ask:
                    results.append(exercise(ask, root, projects))
                (root / 'delayed-calls').unlink()
                print(name, 'concurrent reads', results[-1][0], 'reading and late ok')
    assert results[0] == results[1], results
