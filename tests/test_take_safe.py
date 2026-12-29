"""FEAT-023, R5: what its security review asked of taking a program: two at once, a taker or a computer that is not what it says."""
import os
import re
import shutil
import signal
import time
import unittest

from program_support import BOOT, PROGRAM, ROOT, digest, false_tool, finish, script, start
from test_program_projects import NOT_INSTALLED
from test_take import MAC, OTHER, SOURCE, TARGET, TakeTest, quoted

TAKER = '.agents/lib/bootstrap-program.sh'


class SafeTest(TakeTest):
    def tool(self, name, before='', after=''):
        """A tool of the PATH that does something else around its work."""
        (self.root / 'few' / name).unlink()
        false_tool(self.root / 'few', name, before, after)

    def real(self, name):
        path = self.root / 'few' / name
        path.unlink()
        path.symlink_to(shutil.which(name))

    def changed(self, name, old, new):
        """The project with another text in a file, as if SMFF had installed it so."""
        path, inventory = self.here / name, self.here / '.harness/installed.json'
        text, before = path.read_text(), digest(path)
        self.assertEqual(text.count(old), 1, old)
        path.write_text(text.replace(old, new))
        inventory.write_text(inventory.read_text().replace(before, digest(path)))


class InstalledTests(SafeTest):
    def test_r5_what_takes_is_the_one_that_smff_installed(self):
        path, order = self.here / TAKER, self.order(self.false())
        whole = path.read_text()
        for name, text in (('missing', None), ('empty', ''), ('cut', whole[:whole.index('    # As build.sh does')]), ('changed', f'touch {quoted(self.mark)}\n{whole}')):
            for turn in (order, order[::-1]):
                with self.subTest(name=name, first=turn[0][:8]):
                    path.unlink(missing_ok=True)
                    if text is not None:
                        path.write_text(text)
                    said = self.refused(turn, re.escape(TAKER) + ' is not the one that SMFF installed')
                    self.assertEqual(len(said.splitlines()), 1)
        path.write_text(whole)
        self.take(*order)

    def test_r5_the_one_that_was_looked_at_is_the_one_that_is_used(self):
        # Another project in ROOT_DIR: its files are looked at, so they are those that run.
        other = self.root / 'other'
        shutil.copytree(self.here, other)
        with (self.here / TAKER).open('a') as taker:
            taker.write(f'touch {quoted(self.mark)}.taker\n')
        self.take(*self.order(self.false()), ROOT_DIR=str(other))
        self.assertFalse((self.root / 'ran.taker').exists())

    def test_r5_a_take_does_not_use_what_the_project_asks_for(self):
        asks = self.here / PROGRAM / 'source'
        for text in (None, 'broken\n'):
            with self.subTest(text=text):
                asks.unlink(missing_ok=True)
                if text:
                    asks.write_text(text)
                self.assertNotIn('asks for', self.take(*self.order(self.false())).stdout)
                self.assertRegex(self.take('--version', code=2).stderr, 'No program was run: ' + NOT_INSTALLED.format('source'))

    def test_r5_the_four_data_in_any_order(self):
        order = self.order(self.false())
        for turn in range(4):
            self.take(*order[turn:], *order[:turn])
            shutil.rmtree(self.data)
        self.mark.unlink()
        for words in (order[1:], order[3:], ['--digest'], order[2:] + ['--version']):
            with self.subTest(words=len(words)):
                self.assertNotIn('build', self.refused(words, 'Copy the order whole'))

    def test_r5_a_project_that_asks_for_another_version_is_told(self):
        file, asks = self.false(), (self.here / PROGRAM / 'source').read_text().split()[0]
        said = self.take(*self.order(file)).stdout
        self.assertIn(f'This project still asks for another version, {asks}.\nUpdate it', said)
        self.changed(f'{PROGRAM}/source', asks, SOURCE)
        self.assertEqual(self.take(*self.order(file)).stdout, f'Taken: smff {SOURCE}. The file is not needed any more.\n')


class ComputerTests(SafeTest):
    LIES = dict(MACHTYPE='unknown', OSTYPE='linux-gnu', HOSTTYPE='unknown', BASH_VERSINFO='unknown')

    def test_r5_the_environment_does_not_say_which_computer_this_is(self):
        self.take(*self.order(self.false()), **self.LIES)
        self.assertEqual([path.name for path in self.store.glob('*.*')], [f'{SOURCE}.{TARGET}'])
        self.assertEqual(self.launch(self.project(SOURCE), **self.LIES).stdout, f'smff {SOURCE}\n')

    @unittest.skipUnless(MAC and shutil.which('tcsh'), 'only the tcsh of macOS says that it does not know')
    def test_r5_from_the_tcsh_of_macos(self):
        words = ' '.join(quoted(word) for word in [BOOT, 'program', *self.order(self.false())])
        self.command(self.here, shutil.which('tcsh'), '-fc', f'printenv MACHTYPE && {words}', PATH=f'{self.env["PATH"]}:/usr/bin')

    @unittest.skipUnless(MAC, 'only macOS has these permissions and marks')
    def test_r5_the_environment_does_not_take_away_a_look(self):
        self.another()
        file = self.false()
        try:
            self.command(self.root, '/bin/chmod', '+a', 'group:everyone allow write', self.store)
            self.refused(self.order(file), 'others can use or change', **self.LIES)
            self.assertIn('others can use', self.launch(self.project(OTHER), code=2, **self.LIES).stderr)
        finally:
            self.command(self.root, '/bin/chmod', '-N', self.store)
        self.command(self.root, '/usr/bin/xattr', '-w', 'com.apple.quarantine', '0081;00000000;Example;', file)
        self.refused(self.order(file), 'mark of a download', **self.LIES)

    def test_r5_every_linux_of_a_processor_has_one_name(self):
        # Only the names: the text that says what this Bash was made for is changed in a copy of the launcher. Nothing of Linux runs.
        text, what = (ROOT / PROGRAM / 'run.sh').read_text(), '${BASH_VERSINFO[5]/'
        self.assertEqual(text.count(what), 1)
        copy = self.root / 'copy.sh'
        copy.write_text(text.replace(what, '${GIVEN/'))
        for given, name in (('x86_64-pc-linux-gnu', 'x86_64-linux'), ('x86_64-alpine-linux-musl', 'x86_64-linux'), ('x86_64-redhat-linux-gnu', 'x86_64-linux'),
                            ('aarch64-unknown-linux-gnu', 'aarch64-linux'), ('aarch64-linux-gnu', 'aarch64-linux'), ('arm-unknown-linux-gnueabihf', 'arm-linux'),
                            ('arm64-apple-darwin26', 'aarch64-darwin'), ('aarch64-apple-darwin23.4.0', 'aarch64-darwin'), ('x86_64-apple-darwin22', 'x86_64-darwin')):
            said = self.command(self.root, 'bash', '-c', '. "$1"; find_store; echo "$target"', 'bash', copy, GIVEN=given)
            self.assertEqual(said.stdout, name + '\n', given)


class TogetherTests(SafeTest):
    def test_r5_many_at_once_all_take_it(self):
        order = self.order(self.false())
        for turn in range(2):
            takes = [start(self.here, [BOOT, 'program', *order], self.env) for _ in range(12)]
            said = [(finish(take, 60), take.returncode) for take in takes]
            self.assertEqual([answer for answer in said if answer[1]], [])
            self.assertEqual(sorted(state for state in os.listdir(self.store)), sorted([digest(self.root / 'a file'), f'{SOURCE}.{TARGET}']))
            shutil.rmtree(self.data)

    def test_r5_a_pipe_in_the_store_does_not_stop_a_refusal(self):
        self.another()
        os.mkfifo(self.store / 'a.pipe')
        self.tool('mv', 'exit 1')
        self.assertIn('cannot write', self.take(*self.order(self.false()), code=2).stderr)

    def test_r5_another_take_puts_it_just_before(self):
        file = self.false()
        program = self.store / digest(file)
        self.tool('ln', f'/bin/cp {quoted(file)} {quoted(program)}; /bin/chmod 500 {quoted(program)}')
        self.take(*self.order(file))
        self.assertEqual(self.launch(self.project(SOURCE)).stdout, f'smff {SOURCE}\n')

    def test_r5_a_refusal_does_not_delete_what_the_receipt_of_another_names(self):
        file = self.false()
        program, receipt = self.store / digest(file), self.store / f'{SOURCE}.{TARGET}'
        write = f"printf '%s\\n' {SOURCE} {TARGET} {digest(file)} > {quoted(receipt)}; /bin/chmod 600 {quoted(receipt)}"
        for tool in ('mv', 'rm'):  # its receipt comes before the refusal, and between the look at the receipts and the end of the program
            with self.subTest(tool=tool):
                self.tool('mv', (write if tool == 'mv' else '') + '\nexit 1')
                then = write if tool == 'rm' else f': > {quoted(self.root)}/deleted'
                self.tool('rm', f'[ "$2" != {quoted(program)} ] || {{ {then}; }}\nexec /bin/rm "$@"')
                self.assertIn('cannot write', self.take(*self.order(file), code=2).stderr)
                self.assertEqual(sorted(os.listdir(self.store)), sorted([program.name, receipt.name]))
                self.assertFalse((self.root / 'deleted').exists(), 'one that a receipt names is not deleted, not even for a moment')
                self.assertEqual(self.launch(self.project(SOURCE, tool)).stdout, f'smff {SOURCE}\n')
                shutil.rmtree(self.data)

    def test_r5_a_refusal_of_another_takes_it_away_before_the_receipt(self):
        file = self.false()
        self.tool('mv', after=f'/bin/rm -f {quoted(self.store / digest(file))}')
        self.take(*self.order(file))
        self.assertEqual(self.launch(self.project(SOURCE)).stdout, f'smff {SOURCE}\n')

    def test_r5_a_refusal_of_another_takes_the_folder_away(self):
        self.tool('mktemp', f'[ -e {quoted(self.root)}/once ] || {{ : > {quoted(self.root)}/once; /bin/rmdir {quoted(self.store)}; }}')
        self.take(*self.order(self.false()))

    def test_r5_the_person_does_not_cut_what_is_being_put(self):
        file = self.false()
        for tool in ('ln', 'mv'):
            for number in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
                with self.subTest(tool=tool, number=number):
                    self.tool(tool, f'kill -{int(number)} $PPID')
                    self.take(*self.order(file))
                    self.assertEqual(self.launch(self.project(SOURCE, f'{tool} {int(number)}')).stdout, f'smff {SOURCE}\n')
                    shutil.rmtree(self.data)
            self.real(tool)


class LeftTests(SafeTest):
    def test_r5_what_a_take_that_was_killed_left_goes_away_after_a_day(self):
        self.another()
        names = ('.take.old', '.take.new', '.build.old', 'take.old')
        for name in names:
            (self.store / name).mkdir()
            (self.store / name / 'smff').write_text('half')
            if name.endswith('old'):
                os.utime(self.store / name, (time.time() - 90000,) * 2)
        away = self.root / 'away'
        away.mkdir()
        (self.store / '.take.link').symlink_to(away)
        os.utime(self.store / '.take.link', (time.time() - 90000,) * 2, follow_symlinks=False)
        file = self.false()
        self.refused(self.order(file, digest=OTHER), 'has the digest')
        self.take(*self.order(file))
        self.assertEqual({name for name in os.listdir(self.store) if 'take' in name or 'build' in name}, {*names, '.take.link'} - {'.take.old'})
        self.assertTrue(away.is_dir())

    def test_r5_a_disk_where_nothing_runs_is_not_the_fault_of_who_gave_it(self):
        # As in such a disk, nothing has permission to run. The real one was tried by hand: Bash gives another exit code there.
        script(self.root / 'few/no', '#!/bin/sh\n')
        (self.root / 'few/chmod').unlink()
        (self.root / 'few/no').rename(self.root / 'few/chmod')
        said = self.refused(self.order(self.false()), 'runs no program \\(noexec\\). Set SMFF_PROGRAMS')
        self.assertNotIn('who gave', said)
        self.real('chmod')
        self.assertNotIn('noexec', self.refused(self.order(self.false('exit 126')), 'does not start or fails \\(exit 126\\)', ran=True))

    def test_r5_the_same_bytes_in_its_place_are_not_enough(self):
        self.another()
        file = self.false()
        order, program, same = self.order(file), self.store / digest(file), self.root / 'same'
        shutil.copyfile(file, same)
        same.chmod(0o500)
        program.symlink_to(same)
        self.refused(order, 'was changed. Delete it', ran=True)
        program.unlink()
        shutil.copyfile(file, program)
        program.chmod(0o400)
        self.refused(order, 'was changed. Delete it', ran=True)
        program.chmod(0o500)
        self.take(*order)

    def test_r5_a_file_that_does_not_end_has_a_limit(self):
        # It is 60 seconds; here, 1. The file is changed for a pipe that nobody writes.
        self.changed(TAKER, 'within 60 copy_taken', 'within 1 copy_taken')
        file = self.false()
        order, path = self.order(file), quoted(file)
        self.tool('mktemp', f'/bin/rm {path}; /usr/bin/mkfifo {path}')
        began = time.monotonic()
        self.refused(order, 'was not read in 60 seconds')
        self.assertLess(time.monotonic() - began, 20)


if __name__ == '__main__':
    unittest.main()
