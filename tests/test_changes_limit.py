"""A Git that never ends has a limit, it is said which command it was, and nothing of it stays. It takes 20 seconds."""
import time
from unittest import main

from test_changes_support import ChangesTest


class LimitTest(ChangesTest):
    def test_r3_a_git_that_takes_too_long_is_said_and_ended(self):
        self.waits()
        start = time.monotonic()
        with self.assertRaisesRegex(ValueError, 'git ls-files took more than 20 seconds'):
            self.read()
        self.assertLess(time.monotonic() - start, 30)
        self.assertEqual(self.alive(), [])


if __name__ == '__main__':
    main()
