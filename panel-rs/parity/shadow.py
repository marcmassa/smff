#!/usr/bin/env python3
"""Runs the tests of the Python panel, and asks the Rust one for each answer that they get from it.

    shadow.py [--probe PROGRAM] [--show N] test_panel_model test_panel_read...

The tests are the ones of the repository, unchanged: they call the functions of the Python panel, and here each call also goes
to the probe (`cargo build --release --features probe --example probe`), in the same environment and folder. It prints each
answer that is another. What the tests replace in the Python panel by hand is unknown to the Rust one, and is listed too.
"""
import argparse
import collections
import functools
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import unittest

HERE = Path(__file__).resolve().parent
TOP = HERE.parents[1]
sys.path[:0] = [str(TOP / '.agents' / 'lib'), str(TOP / 'tests')]

# The tests that replace in the Python panel, by hand, what the Rust one also needs, and what differs for that: a git that fails,
# a limit that is smaller, a machine that says nothing of its processes.
REPLACED = {'test_r9_a_history_that_cannot_be_read_is_not_zero_commits', 'test_r5_a_log_larger_than_its_limit_gives_its_newest_lines',
            'test_r4_a_git_that_hangs_or_says_too_much_is_cut',
            'test_r15_a_verification_whose_process_is_gone_is_told_from_one_that_runs'}
COUNTS = collections.Counter()
FOUND = []
PROBE = [str(HERE.parent / 'target' / 'release' / 'examples' / 'probe')]
RUNNING = ['']


def ask(name, **values):
    said = subprocess.run(PROBE, input=json.dumps(dict(values, ask=name)).encode(), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if said.returncode:
        return None, said.stderr.decode('utf-8', 'replace').strip()
    return said.stdout.decode('ascii')[:-1], None


def where(one, two, path=''):
    """The first places in which two values differ."""
    if type(one) is not type(two):
        return [(path, one, two)]
    if isinstance(one, dict):
        found = [] if list(one) == list(two) else [(path + ' keys', list(one), list(two))] if set(one) != set(two) else []
        return found + [each for key in one if key in two for each in where(one[key], two[key], path + '.' + str(key))]
    if isinstance(one, list) and len(one) == len(two):
        return [each for place, (a, b) in enumerate(zip(one, two)) for each in where(a, b, '{}[{}]'.format(path, place))]
    return [] if one == two else [(path, one, two)]


def compare(name, mine, exact=True, drop=(), **values):
    COUNTS[name] += 1
    try:
        said, why = ask(name, **values)
    except (TypeError, ValueError) as error:
        said, why = None, repr(error)
    if said is None:
        return FOUND.append((RUNNING[0], name, 'the probe did not answer', why))
    text = json.dumps(mine)
    if text == said:
        return None
    one, two = json.loads(text), json.loads(said)
    for key in drop:
        one.pop(key, None), two.pop(key, None)
    for each in where(one, two)[:3]:
        FOUND.append((RUNNING[0], name) + each)
    if isinstance(one, dict):  # the order of its own names is seen by nobody: `/data` has another
        one, two = dict(sorted(one.items())), dict(sorted(two.items()))
    if exact and one == two and json.dumps(one) != json.dumps(two):
        FOUND.append((RUNNING[0], name, 'the same values, written in another way', text, said))
    return None


def shadow(module, name, asked):
    """Puts in the place of a function one that also asks the probe."""
    work = getattr(module, name)

    @functools.wraps(work)
    def both(*args, **more):
        return asked(work, *args, **more)
    for known in list(sys.modules.values()):
        if getattr(known, name, None) is work:
            setattr(known, name, both)


def install():
    import panel_measures
    import panel_model
    import panel_read
    import panel_swarm

    def whole(raw):
        """As `read` gives it: what the page keeps in it is not of it, and a test may write by hand a run without a name."""
        said = {key: value for key, value in raw.items() if key != 'told'}
        for one in said.get('verifications', {}).get('open', ()):
            one.update({name: one.get(name) for name in ('pid', 'since')}, run=one.get('run') or 'one')
        for one in said.get('worktrees', ()):
            one.setdefault('listed', False)
        return said

    def read(work, root):
        said = work(root)
        compare('read', whole(said), drop=('at',), root=str(root))
        return said

    def look(work, raw):
        before = json.loads(json.dumps(whole(raw)))
        said = work(raw)
        compare('look', whole(said), exact=False, raw=before)
        return said

    def simple(name):
        def asked(work, raw):
            asked = whole(raw)
            said = work(raw)
            compare(name, said, raw=asked)
            return said
        return asked

    def timed(name):
        def asked(work, raw, now=None):
            now, asked = int(time.time()) if now is None else now, whole(raw)
            said = work(raw, now=now)
            compare(name, said, exact=False, raw=asked, now=now)  # tests write some of it by hand, in another order
            return said
        return asked

    def swarm(work, raw, day=None, now=None):
        now = int(time.time()) if now is None else now
        said = work(raw, day=day, now=now)
        compare('swarm', said, raw=whole(raw), day=day, now=now)
        return said

    def daily(work, raws, day=None, now=None):
        now = int(time.time()) if now is None else now
        said = work(raws, day=day, now=now)
        compare('daily', list(said.values()), raws=[dict(whole(raw), of=root) for root, raw in raws.items()], day=day, now=now)
        return said
    shadow(panel_read, 'read', read)
    shadow(panel_read, 'look', look)
    for name in ('moments', 'timeline', 'waiting'):
        shadow(panel_model, name, simple(name))
    shadow(panel_model, 'overview', timed('overview'))
    shadow(panel_measures, 'measures', timed('measures'))
    shadow(panel_swarm, 'swarm', swarm)
    shadow(panel_swarm, 'daily', daily)


class Result(unittest.TextTestResult):
    def startTest(self, test):
        RUNNING[0] = test.id()
        super().startTest(test)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--probe', default=PROBE[0])
    parser.add_argument('--show', type=int, default=40)
    parser.add_argument('tests', nargs='+')
    args = parser.parse_args()
    PROBE[0] = os.path.abspath(args.probe)
    install()
    result = unittest.TextTestRunner(verbosity=0, resultclass=Result).run(unittest.defaultTestLoader.loadTestsFromNames(args.tests))
    print('asked:', ', '.join('{} {}'.format(count, name) for name, count in sorted(COUNTS.items())))
    known = [one for one in FOUND if one[0].split('.')[-1] in REPLACED]
    FOUND[:] = [one for one in FOUND if one not in known]
    print('{} differences, and {} in tests that replace something by hand: {}'.format(len(FOUND), len(known), ', '.join(
        sorted({one[0].split('.')[-1] for one in known}))))
    for one in FOUND[:args.show]:
        print(' ', *(str(part)[:300] for part in one), sep='\n    ')
    return 1 if FOUND or not result.wasSuccessful() else 0


if __name__ == '__main__':
    sys.exit(main())
