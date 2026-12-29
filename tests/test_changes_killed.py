"""Nothing of `changes` stays when it is killed, however that comes, and nothing that is not of it is deleted (R12)."""
import os
import signal
import subprocess
import time
from functools import cached_property
from unittest import main

from test_changes_support import ChangesTest
from test_rs_base_limit import invoke

MARK = 'A temporary folder of `smff changes`. The next one deletes it.\n'


class KilledTest(ChangesTest):
    def test_r12_nothing_stays_when_who_asked_is_gone(self):
        """Also with a signal that nobody can take."""
        signal.signal(signal.SIGINT, signal.default_int_handler)  # a suite in the background begins with it ignored, and passes that on
        self.waits()
        for number in (signal.SIGINT, signal.SIGTERM, signal.SIGKILL):
            child = self.begin(stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.assertTrue(self.until(lambda: any('ls-files' in line[2] for line in self.alive())))
            self.assertTrue(self.left())
            os.killpg(child.pid, number)
            child.wait(timeout=10)
            self.until(lambda: not self.alive() and not self.left(), 5)
            self.assertEqual((self.alive(), self.left()), ([], []), number)

    def test_r12_nothing_stays_when_nobody_reads_what_is_printed(self):
        self.branch('feat/total', {'long.txt': 'x\n' * 500_000})
        child = self.begin('total', '--diff', stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.addCleanup(child.stdout.close)
        self.assertTrue(child.stdout.read(1))
        time.sleep(0.5)
        self.assertEqual(len(self.alive()), 2, 'the first, and the second in its write')
        child.kill()
        child.wait(timeout=10)
        self.until(lambda: not self.alive() and not self.left(), 5)
        self.assertEqual((self.alive(), self.left()), ([], []))

    def test_r12_nothing_is_printed_when_who_asked_is_gone(self):
        self.waits()
        said = self.root / 'said'
        with said.open('wb') as out:
            child = self.begin(stdout=out, stderr=out)
        self.assertTrue(self.until(lambda: any('ls-files' in line[2] for line in self.alive())))
        child.kill()
        child.wait(timeout=10)
        self.assertTrue(self.until(lambda: not self.alive() and not self.left()))
        self.assertEqual(said.read_text(), '')

    def test_r12_what_a_killed_process_left_is_deleted_by_the_next_one_and_nothing_else(self):
        self.waits()
        child = self.begin(stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.assertTrue(self.until(lambda: any('ls-files' in line[2] for line in self.alive())))
        [second] = [int(pid) for pid, parent, _ in self.alive() if int(parent) == child.pid]
        [old] = self.left()
        self.git('config', '--unset', 'core.excludesFile')

        self.assertEqual(self.run_again(), {old.name}, 'its process is there')
        os.kill(second, signal.SIGKILL)
        child.wait(timeout=10)
        self.assertEqual(self.left(), [old], 'nobody was there to delete it')
        kept = self.root / 'kept'
        kept.mkdir(mode=0o700)
        (kept / 'smff-changes').write_text(MARK)
        others = [self.folder(f'{self.gone}-1', 'x'), self.folder(f'{self.gone}-2', 'smff-changes', mode=0o755), self.folder(f'{self.gone}-3')]
        (others[2] / 'smff-changes').symlink_to(kept / 'smff-changes')
        others.append(self.tmp / f'smff-changes-{self.gone}-4')
        others[3].symlink_to(kept)
        self.assertEqual(self.run_again(), {path.name for path in others})
        self.assertTrue((kept / 'smff-changes').is_file())

    @cached_property
    def gone(self):
        """The number of a process that ended."""
        with subprocess.Popen(['true']) as child:
            return child.pid

    def run_again(self):
        """The folders that stay after another `changes`."""
        env = dict(PATH=self.env['PATH'], HOME=str(self.home), TMPDIR=str(self.tmp))
        done = invoke(self.root, self.probe.parents[1] / 'smff', 'changes', '--root', self.shop, env=env, check=False)
        self.assertEqual(done.returncode, 0, done.stderr)
        return {path.name for path in self.left()}

    def folder(self, name, *files, mode=0o700):
        """A folder as those of a process that is gone"""
        made = self.tmp / f'smff-changes-{name}'
        made.mkdir()
        for file in files:
            (made / file).write_text(MARK)
        made.chmod(mode)
        return made

    def test_r12_what_was_cut_while_it_began_or_ended_is_deleted(self):
        self.folder(f'{self.gone}-1')
        self.folder(f'{self.gone}-2', 'new')
        kept = [self.folder(f'{self.gone}-3', 'other'), self.folder(f'{os.getpid()}-1', 'new'), self.folder(f'{self.gone}-4', 'new', mode=0o755)]
        self.assertEqual(self.run_again(), {path.name for path in kept})
        closed = self.folder(f'{self.gone}-5', 'smff-changes', 'x')
        (closed / 'in').mkdir()
        (closed / 'in/x').touch()
        (closed / 'in').chmod(0)
        self.addCleanup(lambda: (closed / 'in').exists() and (closed / 'in').chmod(0o700))
        self.run_again()
        self.assertEqual({path.name for path in closed.iterdir()}, {'smff-changes', 'in'}, 'the mark goes last')
        (closed / 'in').chmod(0o700)
        self.assertEqual(self.run_again(), {path.name for path in kept})

    def test_r12_a_folder_that_another_made_is_not_deleted(self):
        kept = {self.folder(name, 'smff-changes').name for name in ('notes', '1-x', 'x-1', '1-', '-1', '1-1-1', '1')}
        other = self.folder(f'{self.gone}-1', 'smff-changes')
        (other / 'smff-changes').write_text(MARK.upper())
        self.assertEqual(self.run_again(), kept | {other.name})


if __name__ == '__main__':
    main()
