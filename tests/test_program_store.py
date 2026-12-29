"""FEAT-021: only a program that is whole, in a private store, with its own receipt, is run."""
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import unittest

from program_support import PROGRAM, ProgramTest, digest, false_tool, finish, script, source_digest, start

MISSING = 'this version is not built here'


class StoreTest(ProgramTest):
    def setUp(self):
        super().setUp()
        self.script_cargo()
        self.checkout_ = self.checkout()
        self.source = source_digest(self.checkout_)
        self.project_ = self.project(self.source)

    def build(self, code=0, **more):
        return self.command(self.checkout_, './rs/build.sh', code=code, **more)

    def built(self):
        self.build()
        self.assertEqual(self.launch(self.project_).stdout, f'smff {self.source}\n')
        return self.installed(self.source)


class LookTests(StoreTest):
    def test_r3_a_program_with_a_byte_changed_is_not_run(self):
        program = self.built()
        whole = program.read_bytes()
        program.chmod(0o400)
        self.refused(self.project_, f'delete {program}, which was changed')
        mark = self.root / 'ran'
        program.chmod(0o700)
        program.write_bytes(whole + f'touch "{mark}"\n'.encode())
        program.chmod(0o500)
        self.command(self.root, program)
        self.assertTrue(mark.exists(), 'the changed program leaves its mark when something runs it')
        mark.unlink()
        self.assertIn(f'./rs/build.sh {self.source}', self.refused(self.project_, f'delete {program}, which was changed'))
        changed = program.read_bytes()
        self.assertIn(f'{program} was changed. Delete it', self.build(code=2).stderr)
        self.assertEqual((program.read_bytes(), mark.exists()), (changed, False), 'neither run nor written over')
        program.unlink()
        self.refused(self.project_, f'{program} is missing')
        self.build()
        self.launch(self.project_)

    def test_r4_the_command_that_builds_it_and_whether_its_source_had_a_commit(self):
        command = f'./rs/build.sh {self.source}'
        said = self.refused(self.project_, MISSING).splitlines()
        self.assertEqual(said[1:], ['In your SMFF checkout:', command])
        said = self.refused(self.project(self.source, 'other', uncommitted=True), MISSING).splitlines()
        self.assertEqual(said[1:], ['Its source had no commit when it was installed. Only that checkout can build it: ./rs/build.sh',
                                    'After its commit:', command])
        self.assertEqual((self.builds(), self.store.exists()), (0, False))

    def test_r3_two_receipts_exchanged_run_neither(self):
        self.built()
        other = self.edit(self.checkout_)
        self.build()
        one, two = self.receipt(self.source), self.receipt(other)
        first, second = one.read_bytes(), two.read_bytes()
        one.write_bytes(second)
        two.write_bytes(first)
        self.refused(self.project_, f'delete {one}, which is not its receipt')
        self.refused(self.project(other, 'other'), 'which is not its receipt')

    def test_r3_a_receipt_of_another_target_or_with_a_path_is_refused(self):
        program = self.built()
        receipt = self.receipt(self.source)
        source, target, binary = receipt.read_text().splitlines()
        for lines in ([source, 'other-system', binary], [source, target, '../' + binary], [source, target, str(program)],
                      [source, target, ''], [source], []):
            with self.subTest(lines=lines):
                receipt.write_text(''.join(line + '\n' for line in lines))
                self.refused(self.project_, 'not its receipt')

    def test_r3_a_link_as_store_receipt_or_program_is_refused(self):
        program = self.built()
        receipt = self.receipt(self.source)
        for path, reason in ((program, 'cannot trust or read'), (receipt, 'not its receipt'), (self.store, 'is not a folder')):
            with self.subTest(path=path.name):
                real = self.root / 'moved'
                path.rename(real)
                path.symlink_to(real)
                self.refused(self.project_, reason)
                path.unlink()
                self.refused(self.project_, 'is missing' if path == program else MISSING)
                path.symlink_to(self.root / 'nowhere')
                self.refused(self.project_, reason)
                path.unlink()
                real.rename(path)
        self.launch(self.project_)

    def test_r3_a_store_or_a_folder_above_open_to_others_is_refused(self):
        self.built()
        for path, modes in ((self.store, (0o750, 0o701, 0o704, 0o720, 0o777)), (self.data, (0o775, 0o757, 0o777))):
            for mode in modes:
                with self.subTest(path=path.name, mode=oct(mode)):
                    before = path.stat().st_mode & 0o7777
                    path.chmod(mode)
                    self.refused(self.project_, f'others can use or change .*{path}')
                    self.assertIn('others can use or change', self.build(code=2).stderr)
                    path.chmod(before)
        self.data.chmod(0o1777)  # as /tmp: nobody changes there what is of another
        self.launch(self.project_)

    @unittest.skipUnless(sys.platform == 'darwin', 'only macOS has these permissions')
    def test_r3_an_acl_that_lets_others_in_is_refused(self):
        program = self.built()
        for path in (self.data, self.store, program, self.receipt(self.source)):
            with self.subTest(path=path.name):
                try:
                    self.command(self.root, '/bin/chmod', '+a', 'group:everyone deny delete', path)
                    self.launch(self.project_)  # as the home of anyone
                    self.command(self.root, '/bin/chmod', '+a', 'group:everyone allow write', path)
                    said = self.refused(self.project_, 'group:everyone allow (write|add_file)')
                    self.assertIn(str(path), said)
                    if not path.name.endswith('-darwin'):  # a build writes another receipt, and does not read it
                        self.build(code=2)
                finally:
                    self.command(self.root, '/bin/chmod', '-N', path)
        self.launch(self.project_)

    @unittest.skipUnless(sys.platform == 'darwin', 'only macOS has these permissions')
    def test_r3_acls_that_cannot_be_known_are_refused(self):
        """`ls` fails and says nothing, or only the names. The launcher calls it by its whole path, so a copy calls another."""
        self.built()
        launcher = self.project_ / PROGRAM / 'run.sh'
        whole, tool = launcher.read_text(), self.root / 'ls'
        for body in ('exit 1', 'echo a+; exit 1', 'kill -9 $$', '/bin/ls "$@"; exit 1'):
            with self.subTest(body=body):
                script(tool, f'#!/bin/bash\n{body}\n')
                launcher.write_text(whole.replace('/bin/ls', shlex.quote(str(tool))))
                self.refused(self.project_, 'others can use or change')
                said = self.command(self.project_, 'bash', '-c', '. "$1"; find_store; own_file "$2" || echo no', 'bash', launcher, self.receipt(self.source))
                self.assertEqual(said.stdout, 'no\n')
        script(tool, '#!/bin/bash\nexec /bin/ls "$@"\n')
        self.launch(self.project_)

    def test_r3_a_folder_above_changed_for_another_is_refused(self):
        self.built()
        away = self.root / 'away'
        self.data.rename(away)
        inside = self.project_ / 'inside'
        shutil.copytree(away, inside)
        self.data.symlink_to(inside)
        self.refused(self.project_, f'is inside {self.project_}')
        self.data.unlink()
        open_ = self.root / 'open'
        open_.mkdir()
        shutil.copytree(away, open_ / 'data')
        open_.chmod(0o777)
        self.data.symlink_to(open_ / 'data')
        self.refused(self.project_, f'others can use or change .*{open_}')
        # A link that others can point to another place, to a store that is private.
        (open_ / 'link').symlink_to(away)
        self.refused(self.project_, f'others can use or change .*{open_}', SMFF_PROGRAMS=str(open_ / 'link/programs'))
        # The same one, reached from a link of the person: absolute, and relative.
        for target in (open_ / 'link', 'open/link'):
            with self.subTest(target=target):
                first = self.root / 'first'
                first.symlink_to(target)
                self.refused(self.project_, f'others can use or change .*{open_}', SMFF_PROGRAMS=str(first / 'programs'))
                first.unlink()
        first.symlink_to(away)
        self.launch(self.project_, SMFF_PROGRAMS=str(first / 'programs'))

    def test_r3_a_store_in_the_project_is_refused_however_it_is_written(self):
        self.built()
        inside = self.project_ / 'store'
        shutil.copytree(self.store, inside)
        link = self.root / 'project link'
        link.symlink_to(self.project_)
        for path in (inside, link / 'store', self.root / 'home/../project/store', f'{inside}/'):
            with self.subTest(path=path):
                self.refused(self.project_, 'is inside', SMFF_PROGRAMS=str(path))
        self.command(link, 'bash', PROGRAM / 'run.sh', link, '--version', code=2, SMFF_PROGRAMS=str(inside))
        self.assertIn('is inside', self.build(code=2, SMFF_PROGRAMS=str(self.checkout_ / 'store')).stderr)
        self.refused(self.project_, 'absolute path', SMFF_PROGRAMS='store')

    def test_r5_the_store_is_in_the_data_of_the_person(self):
        del self.env['SMFF_PROGRAMS']
        self.build()
        self.launch(self.project_)
        self.assertEqual(len(list((self.home / '.local/share/smff/programs').iterdir())), 2)
        self.env['XDG_DATA_HOME'] = str(self.root / 'xdg')
        self.refused(self.project_, MISSING)
        self.build()
        self.launch(self.project_)
        self.assertEqual(len(list((self.root / 'xdg/smff/programs').iterdir())), 2)

    def test_r3_the_digest_needs_a_tool_and_any_of_the_three_serves(self):
        self.built()
        tools = self.root / 'few'
        for name in ('bash', 'find'):
            false_tool(tools, name)
        self.refused(self.project_, 'cannot trust or read', PATH=str(tools))
        for name in ('sha256sum', 'openssl', 'shasum'):
            if shutil.which(name):
                with self.subTest(tool=name):
                    false_tool(tools, name)
                    self.launch(self.project_, PATH=str(tools))
                    script(tools / name, '#!/bin/sh\necho no digest\n')
                    self.refused(self.project_, 'cannot trust or read', PATH=str(tools))
                    (tools / name).unlink()


class PublishTests(StoreTest):
    def whole(self):
        """Every file of the store that can run is a whole program, wherever it is."""
        wrong = []
        for folder, _names, files in os.walk(self.store):
            for path in (Path(folder) / name for name in files):
                if path.stat().st_mode & 0o111 and subprocess.run([path], capture_output=True, text=True, timeout=10).stdout != f'smff {self.source}\n':
                    wrong.append(path)
        return wrong

    def test_r5_a_build_that_is_cut_leaves_nothing_that_is_not_whole(self):
        # Each tool that changes the store kills the build before its work, in the middle, or after it.
        end = 'kill -9 $PPID; exit'
        half = f'{shutil.which("head")} -c 20 "$@"\n{end}'
        cuts = [('cat', half, ''), ('cat', '', end), ('chmod', end, ''), ('chmod', '', end), ('ln', end, ''), ('ln', '', end), ('mv', end, '')]
        cutter = self.root / 'cutter'
        for tool, before, after in cuts:
            with self.subTest(tool=tool, before=before, after=after):
                false_tool(cutter, tool, before, after)
                self.build(code=-9, PATH=f'{cutter}:{self.env["PATH"]}')
                (cutter / tool).unlink()
                self.assertEqual(self.whole(), [])
                self.refused(self.project_, MISSING)
                self.build()
                self.launch(self.project_)
                shutil.rmtree(self.store)
        false_tool(cutter, 'mv', after=end)
        self.build(code=-9, PATH=f'{cutter}:{self.env["PATH"]}')
        self.launch(self.project_)

    def test_r5_a_disk_without_hard_links_is_said(self):
        false = self.root / 'false'
        script(false / 'ln', '#!/bin/sh\nexit 1\n')
        said = self.build(code=2, PATH=f'{false}:{self.env["PATH"]}').stderr
        self.assertIn(f'it could not be put in {self.store}. Its disk needs hard links', said)
        self.assertNotIn('was changed', said)

    def test_r5_a_copy_that_is_not_whole_is_not_published(self):
        script(self.root / 'false/cat', f'#!/bin/sh\n{shutil.which("head")} -c 20 "$@"\n')
        self.assertIn('is not whole', self.build(code=2, PATH=f'{self.root}/false:{self.env["PATH"]}').stderr)
        self.assertEqual(list(self.store.iterdir()), [])

    def test_r5_a_program_that_does_not_answer_gets_no_receipt(self):
        cargo = self.root / 'tools/bin/cargo'
        cargo.write_text(cargo.read_text().replace('echo smff $SMFF_SOURCE', 'echo smff another'))
        self.assertIn('does not answer with its source digest', self.build(code=2).stderr)
        self.refused(self.project_, MISSING)
        self.assertEqual([path.name for path in self.store.iterdir() if path.name.startswith('.build')], [])

    def test_r5_two_builds_at_once_end_well(self):
        # Neither goes on until both compile.
        meet = self.root / 'meet'
        meet.mkdir()
        script(self.root / 'tools/bin/during', f'#!/bin/sh\nmktemp "{meet}/XXXXXX" >/dev/null\nn=0\n'
               f'while [ "$(ls "{meet}" | wc -l)" -lt 2 ]; do sleep 0.05; n=$((n+1)); [ $n -lt 600 ] || exit 1; done\n')
        both = [start(self.checkout_, ['./rs/build.sh'], self.env) for _ in range(2)]
        for build in both:
            said = finish(build)
            self.assertEqual(build.returncode, 0, said)
        self.assertEqual(len(list(self.store.iterdir())), 2)
        self.launch(self.project_)

    def test_r5_a_program_that_is_there_is_never_written_over(self):
        program = self.built()
        before = program.stat()
        self.build()
        after = program.stat()
        self.assertEqual((before.st_ino, before.st_mtime_ns), (after.st_ino, after.st_mtime_ns))

    def test_r5_two_versions_serve_the_projects_that_name_them(self):
        self.built()
        other = self.edit(self.checkout_)
        self.build()
        projects = {self.project_: self.source, self.project(other, 'other'): other, self.project(self.source, 'third'): self.source}
        for project, source in projects.items():
            self.assertEqual(self.launch(project).stdout, f'smff {source}\n')
        programs = [path for path in self.store.iterdir() if '.' not in path.name]
        self.assertEqual((len(programs), len(list(self.store.iterdir()))), (2, 4))
        self.assertEqual([path.name for path in programs], [digest(path) for path in programs])


if __name__ == '__main__':
    unittest.main()
