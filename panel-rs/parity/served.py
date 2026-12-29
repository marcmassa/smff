#!/usr/bin/env python3
"""Runs the tests of the Python panel that speak HTTP or run its command against the Rust one.

    served.py [--rust PROGRAM] [test_panel_server test_panel_documents ...]

The tests are the ones of the repository, unchanged. Here `panel.Server` starts the Rust program, and a command that would run
panel.py runs it too. A test that replaces a part of the Python panel by hand can say nothing of the other: those are in INSIDE.
"""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import unittest

HERE = Path(__file__).resolve().parent
TOP = HERE.parents[1]
sys.path[:0] = [str(TOP / '.agents' / 'lib'), str(TOP / 'tests')]

RUST = [str(HERE.parent / 'target/release/smff-panel')]
# What each of these replaces or looks at in the Python panel, which the Rust one does not have: its own tests or compare.py say the same.
INSIDE = {
    'test_r1_only_this_machine_can_reach_it': 'looks at the socket of the Python server (patience.py looks from outside)',
    'test_r1_the_next_port_when_it_is_taken_and_a_failure_when_it_was_asked_for': 'the search of a port is of the Python one (a test of server.rs)',
    'test_r19_a_connection_that_never_ends_its_request_is_closed': 'makes the limit shorter (patience.py waits for it)',
    'test_r19_every_answer_lets_the_page_use_only_its_own_files': 'changes the folder of the page, which the Rust one holds in itself (compare.py)',
    'test_r4_a_project_is_read_again_only_when_it_changed': 'counts the calls of a Python function (patience.py counts those of git)',
    'test_r4_a_project_that_is_slow_and_fails_does_not_hold_every_answer': 'the same',
    'test_r15_what_changes_without_a_new_stamp_is_seen_without_reading_all_again': 'the same',
    'test_r4_r5_the_data_has_every_project_and_one_that_fails_hides_no_other': 'makes a Python function fail',
    'test_r4_r9_r15_a_project_that_is_slow_holds_no_other_and_says_of_when_it_is': 'makes a Python function slow (patience.py makes git slow)',
    'test_r4_many_slow_projects_leave_room_for_the_others': 'the same',
    'test_no_more_are_read_at_once_than_the_limit_and_they_stay_in_their_order': 'counts the readers of a Python function (patience.py --readers)',
    'test_those_that_are_known_are_looked_at_one_at_a_time': 'the same'}


class Served:
    """As `panel.Server` for a test, with the Rust panel behind."""

    def __init__(self, port, started):
        self.process = subprocess.Popen([RUST[0], '--root', str(started), '--port', str(port)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        said = self.process.stdout.readline()
        if not said:
            why = self.process.stderr.read()
            self.close()
            raise ValueError(why.replace('[FAIL] panel: ', '').strip())
        address, self.secret = said.split()[1].split('/#')
        self.address = address.split('//')[1]
        self.server_port = int(self.address.split(':')[1])
        self.server_address = ('127.0.0.1', self.server_port)
        self.projects = self

    def close(self):
        self.process.terminate()
        self.process.wait(20)
        self.process.stdout.close()
        self.process.stderr.close()

    def server_close(self):
        self.close()

    def serve_forever(self):
        """It already does."""

    def shutdown(self):
        """`server_close` ends it."""

    def stop(self):
        """The same."""


def install():
    import panel
    panel.Server = Served
    began = subprocess.Popen.__init__

    def begin(self, args, *more, **named):
        if isinstance(args, (list, tuple)) and any(str(arg).endswith('/panel.py') for arg in args):
            place = next(place for place, arg in enumerate(args) if str(arg).endswith('/panel.py'))
            args = [RUST[0], *args[place + 1:]]
        began(self, args, *more, **named)
    subprocess.Popen.__init__ = begin


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--rust', default=RUST[0])
    parser.add_argument('tests', nargs='*', default=['test_panel_server', 'test_panel_documents', 'test_panel_slow', 'test_panel_list'])
    args = parser.parse_args()
    RUST[0] = os.path.abspath(args.rust)
    install()

    def kept(suite):
        for test in suite:
            if isinstance(test, unittest.TestSuite):
                yield from kept(test)
            elif test.id().split('.')[-1] not in INSIDE:
                yield test
    tests = list(kept(unittest.defaultTestLoader.loadTestsFromNames(args.tests)))
    result = unittest.TextTestRunner(verbosity=1).run(unittest.TestSuite(tests))
    print('{} tests against the Rust panel; {} left out'.format(len(tests), len(INSIDE)))
    for name, why in INSIDE.items():
        print('  {}: {}'.format(name, why))
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    sys.exit(main())
