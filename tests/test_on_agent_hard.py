"""FEAT-023, R8. `on-agent` where something around it is wrong: Bash in another mode, a record, a tool or a file that never answers."""
import os
import pty
import select
import shlex
import shutil
import signal
import subprocess
import time
import unittest
from unittest import mock

import real_program
import test_on_agent
from program_support import BOOT, false_tool, finish, script, start
from test_on_agent import BOOTSTRAP, CATALOGUE, EVENT, HOOK, INVENTORY, HookTest


def setUpModule():
    test_on_agent.setUpModule()


class HardTests(HookTest):
    def test_r8_bash_in_posix_mode_reads_the_hook_the_launcher_and_the_gate(self):
        project = self.updated()
        for name, value in (('POSIXLY_CORRECT', '1'), ('SHELLOPTS', 'posix')):
            with self.subTest(name), mock.patch.dict(self.env, {name: value}):
                before = len(self.lines(project))
                self.hook(project)
                self.assertEqual(len(self.lines(project)), before + 1)
                self.assertRegex(self.command(project, BOOT, 'program', '--version').stdout, '^smff ')
                self.assertRegex(self.command(project, 'bash', '.agents/program/run.sh', project, '--version').stdout, '^smff ', 'run directly')
                self.assertNotIn('syntax error', self.command(project, './check.sh', '--help', code=2).stderr)
                # what the gate loads, as it loads it
                head = (project / 'check.sh').read_text().partition('# Command sub')[0]
                gate = script(project / 'gate.sh', head + '"$BASH" -n .agents/lib/checks/modules.sh && . .agents/lib/checks/modules.sh\n')
                self.assertNotIn('syntax error', self.command(project, gate).stderr)

    def test_r8_it_says_no_word_with_no_input_no_library_or_a_wrong_folder(self):
        project = self.updated()
        order = [BOOT, *HOOK]
        closed = subprocess.run(['sh', '-c', 'exec "$@" <&-', 'sh', *order], cwd=project, env=self.env, capture_output=True, timeout=20)
        self.assertEqual((closed.returncode, closed.stdout, closed.stderr), (0, b'', b''))
        with mock.patch.dict(self.env, {'ROOT_DIR': str(self.root / 'nowhere')}):
            self.hook(project)
        (project / '.agents/lib').rename(project / '.agents/other')
        self.hook(project)
        self.assertEqual(self.lines(project), [])

    def test_r8_the_record_of_another_file_is_not_that_of_the_launcher(self):
        project = self.updated()
        record = project / INVENTORY
        record.write_text(record.read_text().replace('".agents/program/run.sh"', '"xagents/program/run.sh"'))
        self.hook(project)
        self.assertEqual(self.lines(project), [])

    def test_r8_a_program_that_is_changed_during_the_look_at_the_store_is_not_run(self):
        project, tools, mark = self.updated(), self.root / 'tools', self.root / 'ran'
        good = real_program.stand_in(self.store, real_program.asked(project), 'exit 0')
        other = script(self.root / 'other', f'#!/bin/sh\ntouch {shlex.quote(str(mark))}\n')
        tools.mkdir()
        false_tool(tools, 'find', after=f'sleep 0.3; cp {shlex.quote(str(other))} {shlex.quote(str(good))}')
        good.chmod(0o700)
        with mock.patch.dict(self.env, {'PATH': f'{tools}:{self.env["PATH"]}'}):
            self.hook(project)
        self.assertEqual(good.read_bytes(), other.read_bytes(), 'it was changed in time')
        self.assertFalse(mark.exists())

    def hangs(self, project, *names):
        """Tools that never answer, and a run of the hook with them: its order, and the files where each one leaves its number."""
        tools = self.root / 'tools'
        for name in names:
            script(tools / name, f'#!/bin/bash\necho $$ > {shlex.quote(str(self.root / name))}\nexec sleep 30\n')
        self.env['PATH'] = f'{tools}:{self.env["PATH"]}'
        return [BOOT, *HOOK]

    def ended(self, name):
        pid = int((self.root / name).read_text())
        self.addCleanup(subprocess.run, ['kill', '-9', str(pid)], capture_output=True)
        for _ in range(50):
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return
            time.sleep(0.02)
        self.fail(f'{name} is still there')

    def test_r8_the_end_of_what_hangs_needs_no_list_of_processes(self):
        project = self.updated()
        self.hangs(project, 'ps', 'find')
        self.assertLess(self.hook(project), 2700)
        self.ended('find')
        self.assertFalse((self.root / 'ps').exists(), 'it was asked for')

    def test_r8_in_a_terminal_only_what_the_hook_started_is_stopped(self):
        """Another process of the same group goes on, the terminal is still of that group, and the hook says no word there."""
        project, order = self.updated(), shlex.join(self.hangs(self.updated(name='other'), 'find'))
        for given in (f'echo {shlex.quote(EVENT)} | {order}', order):  # the second has the terminal itself as its input
            said = self.in_terminal(project, f'sleep 20 & disown; {given}; echo "code $?"; kill $! && echo alive; ps -o pgid=,tpgid= -p $$')
            code, alive, groups = said.replace('\r', '').strip().split('\n')
            self.assertEqual((code, alive), ('code 0', 'alive'))
            self.assertEqual(*groups.split())
            self.ended('find')

    def test_r8_a_program_whose_input_would_be_the_terminal_has_none_and_is_not_stopped(self):
        project, mark = self.updated(), self.root / 'ended'
        real_program.stand_in(self.store, real_program.asked(project), f'/bin/cat > /dev/null; echo > {shlex.quote(str(mark))}')
        self.assertEqual(self.in_terminal(project, shlex.join([BOOT, *HOOK]) + '; echo "code $?"').strip(), 'code 0')
        self.assertTrue(mark.exists(), 'who reads the terminal from another group is stopped')

    def in_terminal(self, project, text):
        pid, terminal = pty.fork()
        if not pid:
            os.chdir(project)
            os.execvpe('bash', ['bash', '-c', text], self.env)
        said, end = b'', time.monotonic() + 10
        while time.monotonic() < end and select.select([terminal], [], [], 10)[0]:
            try:
                part = os.read(terminal, 4096)
            except OSError:  # Linux, at the end
                part = b''
            if not part:
                break
            said += part
        os.close(terminal)
        os.waitpid(pid, 0)
        return said.decode()

    def test_r8_who_stops_the_hook_stops_what_it_started(self):
        project = self.updated()
        order = self.hangs(project, 'find')
        for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            with self.subTest(number=number):
                (self.root / 'find').unlink(missing_ok=True)
                process = start(project, order, self.env)
                for _ in range(200):
                    if (self.root / 'find').exists() and (self.root / 'find').read_text():
                        break
                    time.sleep(0.01)
                os.killpg(process.pid, number)
                self.assertEqual(finish(process, 10), ('', ''))
                self.ended('find')

    def test_r8_what_the_launcher_waits_for_ends_in_time_and_none_stays(self):
        """A tool or a file that never answers, before there is a program: nothing keeps the output, and no process is left."""
        project, tools = self.updated(), self.root / 'tools'
        tools.mkdir()
        cut = self.project(name='cut')
        shutil.copy2(test_on_agent.made.release / BOOTSTRAP, cut / BOOTSTRAP)
        for name, at in (('sha256sum', project), ('find', project), (INVENTORY, project), ('.agents/program/source', project), (CATALOGUE, cut)):
            with self.subTest(name):
                place = at / name if '/' in name else tools / name
                whole = place.read_bytes() if place.exists() else None
                if whole is None:
                    script(place, f'#!/bin/bash\necho $$ >> {shlex.quote(str(self.root / "pids"))}\nsleep 60\n')
                else:
                    place.unlink()
                    os.mkfifo(place)
                with mock.patch.dict(self.env, {'PATH': f'{tools}:{self.env["PATH"]}'}):
                    self.assertLess(self.hook(at), 3500)
                place.unlink()
                if whole is not None:
                    place.write_bytes(whole)
                self.assertEqual(self.lines(at), [])
                time.sleep(0.1)
                left = subprocess.run(['ps', '-axo', 'pid=,command='], capture_output=True, text=True, errors='replace').stdout
                self.assertEqual([line for line in left.splitlines() if str(tools) in line], [])
                for pid in (self.root / 'pids').read_text().split():
                    self.assertRaises(ProcessLookupError, os.kill, int(pid), 0)


if __name__ == '__main__':
    unittest.main()
