"""One update at a time: each command that changes the inventory takes its turn, and only then looks (update_journal._turn)."""
import json
import os
import signal
import subprocess
import sys
import unittest
from unittest import mock

from test_update import BASE, NEXT, ROOT, UpdateTest
from test_update_safe import MINE, SafeTest

import inventory  # noqa: E402
from inventory import digest  # noqa: E402
import update  # noqa: E402
import update_journal  # noqa: E402

BUSY = 'another update of this project is running'
TOOL = '.agents/lib/tool.py'
# The person stops update.py just after an update is whole, before it says so.
STOPPED = '''
import os, signal, sys
sys.path.insert(0, sys.argv[1])
import update, update_journal
real = update.run
def run(*args):
    done = real(*args)
    os.kill(os.getpid(), signal.SIGINT)
    return done
update.run = run
signal.signal(signal.SIGINT, update.interrupted if hasattr(update, 'interrupted') else signal.default_int_handler)
sys.exit(update.main(sys.argv[2:]))
'''


class TurnTests(SafeTest):
    def test_r7_what_was_kept_just_before_an_update_is_kept(self):
        with self.meanwhile(lambda: update.keep(self.project, [TOOL])), \
                self.assertRaisesRegex(ValueError, 'run update-plan again'):
            self.apply()
        self.assertEqual((self.actions()[TOOL], self.read(TOOL)), ('keep', BASE[TOOL]))

    def test_r7_what_was_kept_just_before_accepting_is_kept(self):
        self.write('check.sh', MINE)
        self.write(TOOL, MINE)
        with self.meanwhile(lambda: update.keep(self.project, [TOOL])):
            update.accept(self.project, self.release, ['check.sh'])
        self.assertEqual({path: self.actions()[path] for path in ('check.sh', TOOL)}, {'check.sh': 'current', TOOL: 'keep'})
        with self.meanwhile(lambda: update.keep(self.project, ['docs/guide.md'])):
            update.keep(self.project, ['check.sh'])
        self.assertEqual({self.actions()[path] for path in ('check.sh', TOOL, 'docs/guide.md')}, {'keep'})

    def test_r4_an_update_that_was_undone_just_before_the_next_one_stops_it(self):
        self.apply()
        self.next_release('later', **{'docs/z.md': 'z\n'})
        with self.meanwhile(lambda: update.restore_update(self.project)), \
                self.assertRaisesRegex(ValueError, 'run update-plan again'):
            self.apply()
        self.assertEqual(self.read('check.sh'), BASE['check.sh'])
        self.assertEqual(set(self.actions().values()), {'replace', 'add', 'remove', 'current', 'keep'})

    def test_r7_nothing_is_kept_while_an_update_runs_or_waits_to_be_undone(self):
        real, said = update_journal._mutate, []

        def mutate(*args):
            with self.assertRaisesRegex(ValueError, BUSY) as caught:
                update.keep(self.project, [TOOL])
            said.append(caught.exception)
            real(*args)
        with mock.patch.object(update_journal, '_mutate', mutate):
            self.apply()
        self.assertEqual(len(said), 5)
        update.restore_update(self.project)
        self.killed('_mutate', 3, 'apply', self.project, '--plan', self.plan()['plan_digest'])
        self.assertRaisesRegex(ValueError, 'interrupted update', update.keep, self.project, [TOOL])

    def test_r4_the_turn_is_of_one_command_and_never_follows_a_link(self):
        before, digest = self.everything(), self.plan()['plan_digest']
        with update_journal._turn(self.project):
            for order in (self.apply, lambda: update.keep(self.project, [TOOL]),
                          lambda: update.accept(self.project, self.release, [TOOL])):
                self.assertRaisesRegex(ValueError, BUSY, order)
        self.assertEqual(self.everything(), before)
        self.assertEqual(os.listdir(str(self.project / '.harness')), ['installed.json'], 'who only waits writes nothing')
        moved = self.base / 'moved'
        (self.project / '.harness').rename(moved)
        (self.project / '.harness').symlink_to(moved)
        with self.assertRaisesRegex(ValueError, 'harness must be a folder'):
            with update_journal._turn(self.project):
                self.fail('it followed a link')
        self.assertRaises(ValueError, update.apply_update, self.project, self.release, digest)
        self.assertEqual((os.listdir(str(moved)), self.read('check.sh')), (['installed.json'], BASE['check.sh']))
        self.assertNotEqual(BASE['check.sh'], NEXT['check.sh'])

    def test_r4_a_plan_that_is_no_longer_the_reviewed_one_has_its_own_exit_code(self):
        digest, before = self.plan()['plan_digest'], self.everything()
        self.assertIn('run update-plan again', self.run_main('apply', self.project, '--plan', '0' * 64, code=update.CHANGED))
        self.assertEqual((update.CHANGED, self.everything()), (3, before))
        with self.fails_at('_mutate', 1):
            self.run_main('apply', self.project, '--plan', digest, code=1)
        self.assertEqual(self.everything(), before)

    def test_r4_a_file_of_the_release_that_is_not_the_one_that_it_lists_is_not_installed(self):
        digest, before = self.plan()['plan_digest'], self.everything()
        (self.release / TOOL).write_text('altered\n')
        self.assertEqual(self.plan()['plan_digest'], digest, 'the plan only knows what the release lists')
        with self.assertRaisesRegex(ValueError, TOOL + ' of the release is not what it lists; nothing was applied'):
            self.apply()
        self.assertEqual(self.everything(), before)

    def test_r4_an_update_that_was_whole_when_the_person_stopped_it_is_said(self):
        done = subprocess.run([sys.executable, '-c', STOPPED, str(ROOT / '.agents/lib'), '--release', str(self.release), 'apply', str(self.project),
                               '--plan', self.plan()['plan_digest']], stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
                              preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))
        self.assertEqual((done.returncode, self.read('check.sh')), (0, NEXT['check.sh']), done.stderr)
        self.assertEqual(json.loads(done.stdout)['applied'], self.backups()[0])

    def test_r4_what_a_program_of_the_project_left_running_does_not_keep_the_turn(self):
        with update_journal._turn(self.project) as turn:
            left = subprocess.Popen(['sleep', '30'], pass_fds=(turn,))
            self.addCleanup(left.wait)
            self.addCleanup(left.kill)
        self.apply()
        self.assertEqual(self.read('check.sh'), NEXT['check.sh'])


class ShownTests(SafeTest):
    """What the person saw is what is replaced or undone, or nothing is."""

    def test_r7_a_file_that_is_no_longer_the_one_that_was_shown_is_not_taken(self):
        self.write(TOOL, MINE)
        shown = digest(self.project / TOOL)
        self.write(TOOL, 'two hours of work\n')
        before = self.everything()
        for current in (shown, 'absent'):
            said = self.run_main('accept', self.project, '--current', current, TOOL, code=update.CHANGED)
            self.assertIn(TOOL + ' is no longer as it was shown', said)
        self.assertEqual(self.everything(), before)
        self.run_main('accept', self.project, '--current', digest(self.project / TOOL), TOOL)
        self.assertEqual(self.read(TOOL), NEXT[TOOL])

    def test_r7_one_that_was_deleted_when_it_was_shown_is_taken_while_it_is_not_there(self):
        (self.project / TOOL).unlink()
        with self.meanwhile(lambda: self.write(TOOL, MINE)), self.assertRaises(update.Changed):
            update.accept(self.project, self.release, [TOOL], 'absent')
        (self.project / TOOL).unlink()
        update.accept(self.project, self.release, [TOOL], 'absent')
        self.assertEqual(self.read(TOOL), NEXT[TOOL])
        self.assertRaisesRegex(ValueError, 'one file', update.accept, self.project, self.release, [TOOL, 'check.sh'], 'absent')

    def test_r6_what_was_accepted_after_the_list_was_shown_is_not_undone(self):
        self.write('check.sh', MINE)
        self.write(TOOL, MINE)
        self.apply()
        [first] = self.backups()
        second = update.accept(self.project, self.release, [TOOL])['backup'].split('/')[-1]
        before = self.everything()
        said = self.run_main('restore', self.project, '--id', first, '--through', first, code=update.CHANGED)
        self.assertIn(second + ' was done after', said)
        with self.meanwhile(lambda: update.accept(self.project, self.release, ['check.sh'])), self.assertRaises(update.Changed):
            update_journal.restore_update(self.project, identifier=first, through=second)
        self.assertEqual({path for path, state in self.everything().items() if before.get(path) != state}, {'check.sh', '.harness/installed.json'})
        update.restore_update(self.project)
        self.run_main('restore', self.project, '--id', first, '--through', second)
        self.assertEqual((self.read('check.sh'), self.read(TOOL)), (MINE, MINE))


del SafeTest, UpdateTest
if __name__ == '__main__':
    unittest.main()
