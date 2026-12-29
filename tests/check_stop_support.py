"""Runs with a plan that are stopped: a supervisor, its planner, checks that start others and stacks, all real processes.

Each process has in its command line a mark of its test: with it a test finds what a run left, and nothing else."""
import json
import os
import signal
import subprocess
import sys
import time
import uuid

from test_check_pace import LIB, PaceTest

import check_resources  # noqa: F401  (the tests take it from here)
import stacks

PATIENCE = 120  # seconds for what must happen: only a run that is wrong takes them
WORK = '''import os, signal, subprocess, sys, time
mark, name, *words = sys.argv[1:]
def note(sign):
    with open("events", "a") as events:
        events.write(sign + name + "\\n")
def until(event):
    while event not in open("events").read().split():
        time.sleep(0.02)
def child(of, *words):
    started = subprocess.Popen([sys.executable, "work.py", mark, of] + list(words), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    until("+" + of)
    return started
code, eaten = 0, None
for word in words:
    what, _, value = word.partition("=")
    if what == "stubborn":
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
    elif what == "polite":  # it ends well when it is told to end
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    elif what == "eat":
        eaten = bytearray(os.urandom(1 << 20) * int(value))
note("+")
for word in words:
    what, _, value = word.partition("=")
    if what == "child":
        for number in range(int(value)):
            child(name + "." + str(number), "stubborn", "linger=300")
    elif what == "eaters":
        for number in range(int(value)):
            child(name + "." + str(number), "eat=60", "linger=300")
    elif what == "burners":
        for number in range(int(value)):
            child(name + "." + str(number), "burn=300")
    elif what == "burn":
        end = time.monotonic() + float(value)
        while time.monotonic() < end:
            pass
    elif what == "linger":
        end = time.monotonic() + float(value)
        while eaten and time.monotonic() < end:  # a machine that is short of memory takes it from who does not use it
            for page in range(0, len(eaten), 4096):
                eaten[page] ^= 1
            time.sleep(0.05)
        time.sleep(max(0, end - time.monotonic()))
    elif what == "until":
        until(value)
    elif what == "locks":  # the locks of the machine that this process has open
        folder = os.path.join(os.environ["TMPDIR"], "harness-checks-" + str(os.getuid()))
        locks = {os.stat(os.path.join(folder, one)).st_ino for one in os.listdir(folder)}
        for number in range(256):
            try:
                if os.fstat(number).st_ino in locks:
                    note("!")
            except OSError:
                pass
        if value:
            child(name + ".child", "locks")
    elif what == "alive":  # who of the run is there
        said = subprocess.run(["ps", "-axo", "command="], stdout=subprocess.PIPE, universal_newlines=True).stdout
        for line in said.splitlines():
            if mark in line and value in line.split():
                note("!")
    elif what == "nested":
        code = subprocess.run([sys.executable, value, "--root", "inner"]).returncode
    elif what == "leave":  # a run that goes on when this check has ended
        subprocess.Popen([sys.executable, value, "--root", "inner"])
        while "+inside.0" not in open("inner/events").read().split():
            time.sleep(0.02)
note("-")
sys.exit(code)
'''
# `slow` and `hang` are for its stop; `hang` is taken away by the first one that finds it, and `always` never is.
STACK = '''echo "$1" >> stack.log
run() { "$PYTHON" work.py "$MARK" "$@"; }
if [ "$1" = up ]; then
  if [ -f wait ]; then run up linger=300; fi
  echo "SERVICE_URL=here"
else
  if [ -f slow ]; then run down linger=4; fi
  if [ -f always ]; then run down linger=300; fi
  if [ -f hang ]; then rm hang; run down linger=300; fi
  echo stopped >> stack.log
fi
'''
# The real command, with the seconds that a test cannot wait for made fewer.
START = 'import sys\nsys.path.insert(0, {!r})\nimport check_groups, check_resources\n{}\nsys.exit(check_resources.main())\n'


class StopTest(PaceTest):
    def setUp(self):
        super().setUp()
        self.mark = 'mark-' + uuid.uuid4().hex
        (self.root / 'work.py').write_text(WORK)
        (self.root / 'stack.sh').write_text(STACK)
        (self.root / 'events').write_text('')
        del self.env['HARNESS_CHECK_SESSION'], self.env['HARNESS_CHECK_GROUPS']
        # Four cores for every run, so that the tests are the same on a computer with fewer: with one, nothing goes together.
        (self.root / 'cores').mkdir()
        (self.root / 'cores/sitecustomize.py').write_text('import os\nos.cpu_count = lambda: 8\n')
        self.env.update(MARK=self.mark, PYTHON=sys.executable, PYTHONPATH=str(self.root / 'cores'))
        self.addCleanup(self.take_away)

    def work(self, name, *words, **members):
        return dict({'id': name, 'command': [sys.executable, 'work.py', self.mark, name] + list(words)}, **members)

    def declare(self, *checks, seconds=60):
        self.save_manifest(self.root, {
            'check_plan': {'enabled': True}, 'quality_checks': list(checks),
            'test_stacks': [{'id': 'services', 'up': ['sh', 'stack.sh', 'up'], 'down': ['sh', 'stack.sh', 'down'],
                             'timeout_seconds': seconds}]})

    def marked(self):
        """{pid: command line} of the live processes with the mark of this test."""
        said = subprocess.run(['ps', '-axo', 'pid=,command='], stdout=subprocess.PIPE, text=True, errors='replace', check=True).stdout
        return {int(line.split()[0]): line for line in said.splitlines() if self.mark in line}

    def take_away(self):
        """What a run that failed left: only processes with the mark, which nobody else has."""
        for pid in self.marked():
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass

    def launch(self, *checks, alone=False, patch='', **env):
        """Start a run as `check.sh` does, or `quality.py` alone. What it says goes to the file `said`."""
        if checks:
            self.declare(*checks)
        quality = [sys.executable, str(LIB / 'quality.py'), '--root', str(self.root)]
        command = quality if alone else [sys.executable, '-c', START.format(str(LIB), patch)] + quality
        with (self.root / 'said').open('wb') as said:
            run = subprocess.Popen(command, cwd=str(self.root), env=dict(self.env, **env), stdout=said, stderr=said)
        self.addCleanup(lambda: run.poll() is None and (run.kill(), run.wait()))
        return run

    def said(self):
        return (self.root / 'said').read_text()

    def wait(self, what, met):
        limit = time.monotonic() + PATIENCE
        while not met():
            self.assertLess(time.monotonic(), limit, 'no {}: {} {}'.format(what, self.events(), self.said()))
            time.sleep(0.02)

    def wait_for(self, *events):
        self.wait(events, lambda: set(events) <= set(self.events()))

    def stack_log(self):
        path = self.root / 'stack.log'
        return path.read_text().split() if path.exists() else []

    def folder(self):
        return self.root / 'tmp' / 'harness-checks-{}'.format(os.getuid())

    def assert_clean(self, run, code, kept=()):
        """The run ends with that code, leaves no process and no stack, and keeps the results of those checks only."""
        self.assertEqual(run.wait(timeout=PATIENCE), code, self.said())
        self.assertEqual(self.marked(), {}, 'nothing is left when it returns')
        registry = self.folder() / stacks.REGISTRY
        self.assertEqual(json.loads(registry.read_text() or '[]') if registry.exists() else [], [], self.said())
        self.assertEqual(sorted(path.name for path in self.folder().glob('groups-*')), [])
        self.assertEqual(sorted(self.kept('check-cache.json')), sorted(kept), self.said())
        self.assertEqual(sorted(self.kept('check-times.json')), sorted(kept), self.said())
