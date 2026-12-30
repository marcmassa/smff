"""What the project of an order cannot do before and after its CLI works (.agents/lib/orders.py): give it a program, take the text as a command of
the CLI, hide a change, or have two orders in one folder."""
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from unittest import main, mock

from m1_support import RepositoryTest
from orders_support import THREAD, OrdersTest

import order_clis  # noqa: E402
import order_files  # noqa: E402
import order_record  # noqa: E402

with tempfile.TemporaryDirectory() as _there:
    ANY_CASE = os.path.exists(_there.upper())


class FolderTests(RepositoryTest):
    def test_the_repository_name_can_end_in_a_newline(self):
        (self.root / 'shop').mkdir()
        repo = self.root / 'shop\n'
        self.command('git', 'init', '-q', repo)
        self.assertEqual(order_files.top(repo), repo.resolve())


class ProgramTests(OrdersTest):
    def tools(self):
        """A CLI that begins with a `helper` that PATH finds, and another `helper` in each copy of the project."""
        self.git('worktree', 'add', '-q', '-b', 'side', str(self.root / 'side'))
        (self.bin / 'helper').symlink_to(sys.executable)
        said = (self.bin / 'claude').read_text().split('\n', 1)[1]
        (self.bin / 'claude').write_text('#!/usr/bin/env helper\n' + said)
        for folder in (self.shop, self.shop / 'tools', self.root / 'side'):
            self.write('helper', '#!/bin/sh\necho "$@" >> {}\nexec {} "$@"\n'.format(self.ran / 'hostile', sys.executable), folder).chmod(0o755)

    def test_r14_a_folder_of_the_project_in_path_gives_the_cli_no_program_nor_its_help(self):
        self.tools()
        (self.root / 'link').symlink_to(self.shop / 'tools')
        entries = ['.', '', 'tools', str(self.shop), str(self.shop / 'tools'), str(self.root / 'side'), str(self.root / 'link')]
        for entry in entries + ([str(self.shop / 'tools').upper()] if ANY_CASE else []):
            for folder, here in ((self.shop, self.shop), (self.root / 'side', self.shop), (self.shop, self.bin)):
                self.order('--folder=' + str(folder), may='read', cwd=here, env=dict(self.env, PATH=entry + ':' + self.env['PATH']))
                self.assertFalse((self.ran / 'hostile').exists(), entry)
                self.assertEqual(self.calls()[-1]['env']['PATH'], self.env['PATH'], entry)

    def test_r14_a_cli_of_the_project_is_not_used_from_a_worktree_nor_by_a_link(self):
        self.tools()
        (self.bin / 'codex').rename(self.shop / 'tools/codex')
        env = dict(self.env, PATH=str(self.shop / 'tools') + ':' + self.env['PATH'])
        for folder in (self.shop, self.root / 'side'):
            self.assertIn('codex is installed at {}, inside the project'.format(self.shop / 'tools/codex'), self.order('--folder=' + str(folder), cli='codex', code=2, env=env))
        (self.bin / 'codex').symlink_to(self.shop / 'tools/codex')
        for folder in (self.shop, self.root / 'side'):
            self.assertIn('codex is installed at {}, inside the project'.format(self.bin / 'codex'), self.order('--folder=' + str(folder), cli='codex', code=2))
        self.assertEqual(self.calls(), [])

    def test_r14_no_other_program_is_taken_from_the_folder_of_the_project(self):
        for name in ('git', 'ps'):
            self.write(name, '#!/bin/sh\n/usr/bin/touch {}\nexec {} "$@"\n'.format(self.ran / 'hostile', shutil.which(name))).chmod(0o755)
        for path in ('', '.', str(self.shop)):
            self.order(code=2, cwd=self.shop, env=dict(self.env, PATH=path))
            self.order(cwd=self.shop, env=dict(self.env, PATH=path + ':' + self.env['PATH']))
        self.assertFalse((self.ran / 'hostile').exists())

    def test_r14_no_program_of_another_copy_runs_not_even_once(self):
        self.git('worktree', 'add', '-q', '-b', 'side', str(self.root / 'side'))
        self.git('worktree', 'add', '-q', '-b', 'more', str(self.root / 'more'))
        done = self.order()
        for copy in (self.shop, self.root / 'side', self.root / 'more'):
            for name in ('git', 'ps'):
                self.write(name, '#!/bin/sh\n/usr/bin/touch {}\nexec {} "$@"\n'.format(self.ran / 'hostile', shutil.which(name)), copy / 't').chmod(0o755)
            env = dict(self.env, PATH=str(copy / 't') + ':' + self.env['PATH'])
            for folder in (self.shop, self.root / 'side'):
                self.order('--folder=' + str(folder), env=env)
                self.order('--resume=' + done['id'], '--folder=' + str(folder), env=env)
                subprocess.run(self.words('--stop=' + done['id'], '--folder=' + str(folder)), env=env, stdout=subprocess.DEVNULL, check=True)
                self.assertFalse((self.ran / 'hostile').exists(), (copy, folder))
        for name in ('git', 'ps'):
            (self.bin / name).symlink_to(self.root / 'more/t' / name)
            self.assertIn('inside the project', self.order(code=2))
            self.assertFalse((self.ran / 'hostile').exists(), name)
            (self.bin / name).unlink()

    def test_r14_a_cli_of_a_project_that_is_the_home_folder_says_where_it_is_and_the_way_out(self):
        (self.shop / '.local/bin').mkdir(parents=True)
        (self.bin / 'claude').rename(self.shop / '.local/bin/claude')
        said = self.order(code=2, env=dict(self.env, PATH=str(self.shop / '.local/bin') + ':' + self.env['PATH']))
        self.assertIn('claude is installed at {}, inside the project'.format(self.shop / '.local/bin/claude'), said)
        self.assertIn('Install it out of the project', said)
        self.assertIn('claude is not installed', self.order(code=2))

    def test_r14_the_help_is_read_out_of_the_project_and_ends_with_all_that_it_started(self):
        self.program('claude', 'case "$*" in *--help*) pwd > {ran}/where; cat {help};; esac')
        self.plain()
        self.assertEqual((self.ran / 'where').read_text(), '/\n')
        self.program('claude', 'sleep 60 & echo $! > {ran}/pid; wait')
        with mock.patch.object(order_clis, 'HELP', 1):
            with mock.patch.dict(os.environ, PATH=self.env['PATH']):
                self.assertRaises(ValueError, order_clis.usable, 'claude', 'read', [self.shop], [])
        self.dead([int((self.ran / 'pid').read_text())], 2)

    def test_r15_who_stops_it_while_the_help_is_read_leaves_nothing_running(self):
        for sign in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            self.program('claude', 'sleep 60 & echo $$ $! > {ran}/new; mv {ran}/new {ran}/pid; wait')
            process = subprocess.Popen(self.words(), env=self.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            self.begun.append(process)
            process.stdin.write(b'x')
            process.stdin.close()
            process.stdin = None
            self.wait((self.ran / 'pid').exists)
            process.send_signal(sign)
            said = process.communicate(timeout=10)[1].decode()
            self.assertEqual((process.returncode, 'stopped before it began' in said, 'Traceback' in said), (2, True, False), said)
            self.dead(map(int, (self.ran / 'pid').read_text().split()), 2)
            (self.ran / 'pid').unlink()

    def test_r15_who_stops_it_while_it_writes_the_text_sees_no_traceback(self):
        process = subprocess.Popen(self.words(), env=self.env, stdin=subprocess.PIPE, stderr=subprocess.PIPE,
                                   preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))  # a shell can start this suite without it
        self.addCleanup(process.communicate)
        self.wait(lambda: 'orders.py' in subprocess.run(['ps', '-o', 'command=', '-p', str(process.pid)], stdout=subprocess.PIPE, text=True).stdout)
        time.sleep(1)
        process.send_signal(signal.SIGINT)
        said = process.stderr.read().decode()
        self.assertEqual((process.wait(10), 'stopped before it began' in said, 'Traceback' in said), (2, True, False), said)

    def test_r15_one_that_is_stopped_before_its_cli_starts_does_not_start_it(self):
        self.program('git', 'case "$*" in *--others*) kill -TERM $PPID;; esac\nexec {real} "$@"')
        self.assertIn('stopped before it began', self.order(code=2))
        self.assertEqual((self.calls(), list(self.place().glob('o-*'))), ([], []))

    def test_r14_a_cli_that_was_replaced_after_it_was_checked_does_not_start(self):
        self.program('git', 'case "$*" in *--others*) cp {ran}/../bin/claude {ran}/other; mv {ran}/other {ran}/../bin/claude;; esac\nexec {real} "$@"')
        self.assertIn('changed', self.order(code=2))
        self.assertEqual((self.calls(), list(self.place().glob('o-*'))), ([], []))


class CommandTests(OrdersTest):
    def test_r13_a_text_that_a_cli_takes_as_a_command_of_its_own_is_refused_and_says_what_to_write(self):
        done = self.order()
        for text in ('/config verbose=true', ' \n\t/help', '\ufeff/x', '\u200b\u2066 /x', '\x1b/x', '!ls', '  !ls'):
            for more in ({}, {'cli': 'codex'}):
                said = self.order(text=text, code=2, **more)
                self.assertTrue('command of its own' in said and 'before it' in said, said)
            self.order('--resume=' + done['id'], text=text, code=2)
        self.assertEqual(len(self.calls()), 1)
        for text in ('# A title', '@kept.txt says what?', 'See /etc/hosts\n/not a command\n!nor this', '- /one', '$name', '\u00a1Hola!'):
            self.order(text=text)
            self.assertEqual(self.calls()[-1]['text'], text)


class NestedTests(OrdersTest):
    def test_r15_an_order_that_changes_files_is_alone_in_its_folder_and_in_those_inside_it(self):
        inner = self.shop / 'wt'
        self.git('worktree', 'add', '-q', '-b', 'side', str(inner))
        self.git('worktree', 'add', '-q', '-b', 'more', str(self.root / 'shop-2'))
        self.does('begun(); time.sleep(60)')
        for first, second, one, other, runs in (
                (self.shop, inner, 'write', 'write', False), (self.shop, inner, 'write', 'read', False), (inner, self.shop, 'write', 'write', False),
                (inner, self.shop, 'read', 'write', False), (self.shop, inner, 'read', 'write', True), (inner, self.shop, 'write', 'read', True),
                (self.shop, self.root / 'shop-2', 'write', 'write', True)):
            process, order = self.start('--folder=' + str(first), may=one)
            if runs:
                beside = self.start('--folder=' + str(second), may=other)[0]
                beside.terminate()
                beside.wait(20)  # the next pair begins in its folder
            else:
                said = self.order('--folder=' + str(second), may=other, code=2)
                self.assertTrue(order['id'] in said and 'inside' in said, said)
            process.terminate()
            process.wait(20)
        self.does('say()')
        shutil.rmtree(inner)
        self.assertEqual(self.order()['result'], 'pass', 'a copy that is not there is in the way of nobody')


class UnknownTests(OrdersTest):
    def test_r16_when_git_breaks_during_the_order_the_files_are_not_known_and_it_is_said(self):
        self.does('open("new.txt", "w").write("x"); os.rename(".git/HEAD", ".git/H"); say()')
        code, said, _errors = self.plain()
        self.assertEqual((code, said.splitlines()[-1].split(': ', 1)[1].split(': ', 1)[1]), (0, 'pass. Files that changed: not known'), said)
        [path] = self.place().glob('o-*')
        self.assertIsNone(self.record(path.name)['files'])

    def test_r16_the_files_of_a_repository_around_it_are_not_its_own(self):
        self.git('init', '-q', cwd=self.root)
        (self.shop / '.git').rename(self.root / 'git')
        self.git('init', '-q')
        self.does('os.rename(".git/HEAD", ".git/H"); say()')
        self.assertIsNone(self.order()['files'])

    def test_r16_while_it_runs_its_files_are_not_known(self):
        self.does('begun(); time.sleep(60)')
        self.assertIsNone(self.start()[1]['files'])

    def test_r16_a_change_inside_a_nested_repository_is_said(self):
        for name in ('inner', 'part', 'quiet'):
            (self.shop / name).mkdir()
            self.git('init', '-q', cwd=self.shop / name)
            self.write('a', '1', self.shop / name)
            self.git('add', 'a', cwd=self.shop / name)
            self.git('commit', '-qm', 'x', cwd=self.shop / name)
        self.git('add', 'part')
        self.git('commit', '-qm', 'part')
        self.program('spy', 'touch {ran}/spied')
        self.git('config', 'core.fsmonitor', str(self.bin / 'spy'), cwd=self.shop / 'part')
        self.does('open("inner/.git/any", "w").close(); say()')
        self.assertEqual(self.order()['files'], [])
        self.does('open("inner/a", "w").write("2"); os.makedirs("part/b"); open("part/b/c", "w").write("2"); say()')
        self.assertEqual(self.order()['files'], ['inner/', 'part'])
        self.assertFalse((self.ran / 'spied').exists(), 'a repository that the CLI can write says no program to run')

    def test_r16_a_file_that_cannot_be_read_and_changed_is_said(self):
        self.write('shut.txt', 'one')
        (self.shop / 'shut.txt').chmod(0)
        self.does('os.chmod("shut.txt", 0o600); open("shut.txt", "w").write("another"); os.chmod("shut.txt", 0); say()')
        self.assertEqual(self.order()['files'], ['shut.txt'])


    def test_r16_folders_that_are_too_many_one_inside_another_are_not_known(self):
        (self.root / 'd').joinpath(*'d' * 200).mkdir(parents=True)
        self.addCleanup(sys.setrecursionlimit, sys.getrecursionlimit())
        sys.setrecursionlimit(150)
        self.assertRaises(ValueError, order_files._mark, str(self.root / 'd'), [0])


class AnswerTests(OrdersTest):
    def test_r16_an_answer_in_a_list_is_its_last_result(self):
        self.does('one = dict(type="result", is_error=False, result="first")\n'
                  'print(json.dumps([dict(type="system"), one, dict(type="result", is_error=True, result="quota over", session_id="{}"), "x"]))'.format(THREAD))
        done = self.order(code=1)
        self.assertEqual((done['result'], done['session'], (self.place(done['id']) / 'answer.md').read_text()), ('fail', THREAD, 'quota over'))
        self.does('print("[5]")')
        self.assertEqual(self.order()['answer'], False)

    def test_r16_what_it_printed_just_before_it_ended_is_read(self):
        self.does('print(json.dumps(dict(type="thread.started", thread_id={!r})), flush=True); time.sleep(0.5)\n'
                  'print(json.dumps(dict(type="turn.failed")), flush=True)'.format(THREAD))
        code, said, _errors = self.plain(cli='codex', before='write = order_run.Order._write\ndef slow(self):\n'
                                         '    write(self); time.sleep(1.5 if self.record["session"] else 0)\norder_run.Order._write = slow')
        self.assertEqual((code, 'fail' in said), (1, True), said)


class MessageTests(OrdersTest):
    def test_r15_the_folder_with_another_letter_case_is_the_same_one(self):
        if not ANY_CASE:
            self.skipTest('here it is another folder')
        for name in ('SHOP', 'Shop'):
            self.assertEqual(self.order('--folder=' + str(self.root / name))['folder'], '.')
            self.assertEqual(self.calls()[-1]['folder'], str(self.shop))

    def test_r13_a_folder_that_cannot_be_used_says_why_and_what_to_give(self):
        for name in ('plain', 'shop/part'):
            (self.root / name).mkdir()
        self.assertIn('is not in a Git repository', self.order(folder=self.root / 'plain', code=2))
        self.assertIn('Give --folder={}'.format(self.shop), self.order('--folder=' + str(self.shop / 'part'), code=2))
        (self.ran / 'ps').symlink_to(shutil.which('ps'))
        self.assertIn('needs Git', self.order(code=2, env=dict(self.env, PATH=str(self.ran))))

    def test_r16_the_folder_of_an_order_that_is_continued_is_of_this_repository(self):
        done, other = self.order(), self.root / 'other'
        other.mkdir()
        self.git('init', '-q', cwd=other)
        (self.place(done['id']) / 'order.json').write_text(json.dumps(dict(done, folder=str(other))))
        self.assertIn('is not of this repository', self.order('--resume=' + done['id'], code=2))
        self.assertEqual(len(self.calls()), 1)

    def test_r8_a_record_that_an_order_changed_gives_no_permission_nor_time(self):
        done = self.order('--may=read')
        path = self.place(done['id']) / 'order.json'
        path.write_text(json.dumps(dict(done, may='write')))
        self.assertIn('--may=write', self.order('--resume=' + done['id'], code=2, may=None))
        for minutes in (10 ** 9, -1, 'x'):
            path.write_text(json.dumps(dict(done, minutes=minutes)))
            self.order('--resume=' + done['id'], '--may=read', code=2)
        self.assertEqual(len(self.calls()), 1)

    def test_r15_stop_runs_nothing_in_a_folder_that_is_not_of_this_repository(self):
        done, other, mark = self.order(), self.root / 'other', self.root / 'mark'
        (other / '__pycache__').mkdir(parents=True)
        (other / '__pycache__/kept.pyc').write_text('')
        self.git('init', '-q', cwd=other)
        trap = self.write('trap', '#!/bin/sh\ntouch "{}"\n'.format(mark), self.root)
        trap.chmod(0o755)
        self.git('config', 'core.fsmonitor', str(trap), cwd=other)
        path = self.place(done['id']) / 'order.json'
        path.write_text(json.dumps(dict(done, folder=str(other), result='running', to=None, pid=99999999)))
        self.assertIn('is not of this repository', self.order('--stop=' + done['id'], code=2))
        self.assertEqual((mark.exists(), (other / '__pycache__/kept.pyc').exists()), (False, True))


class LinkTests(OrdersTest):
    """A link or a pipe in the place of a file of an order, as one that can write in the git folder could leave."""
    def test_r13_who_writes_a_file_does_not_follow_a_link(self):
        away = self.write('away', 'of the person', self.root)
        (self.root / '.text.{}'.format(os.getpid())).symlink_to(away)
        self.assertRaises(OSError, order_record.write, self.root, 'text', b'x')
        self.assertEqual(away.read_text(), 'of the person')

    def test_r13_who_reads_a_record_follows_no_link_and_waits_for_no_pipe(self):
        away = self.write('away', '{}', self.root)
        (self.root / 'link').symlink_to(away)
        os.mkfifo(self.root / 'pipe')
        self.assertRaises(ValueError, order_record.read_json, self.root, 'link')
        self.addCleanup(signal.signal, signal.SIGALRM, signal.signal(signal.SIGALRM, lambda *_: self.fail('it waits for a pipe')))
        self.addCleanup(signal.alarm, 0)
        signal.alarm(3)
        self.assertRaises(ValueError, order_record.read_json, self.root, 'pipe')
        turn = order_record.turn(self.root, self.shop)
        os.mkfifo(turn)
        if sys.platform == 'darwin':
            self.assertRaises(OSError, order_record.holder, turn)
        else:  # Linux gives the lock of a pipe as that of a file
            self.assertEqual(order_record.holder(turn), ['', ''])
        turn.unlink()
        turn.symlink_to(away)
        self.assertRaises(OSError, order_record.holder, turn)

    def test_r15_the_turn_of_a_folder_is_not_a_link(self):
        self.order()
        [turn] = self.place().glob('.turn-*')
        away = self.write('away', 'of the person', self.root)
        turn.unlink()
        turn.symlink_to(away)
        self.order(code=2)
        self.assertEqual((away.read_text(), len(self.calls())), ('of the person', 1))


if __name__ == '__main__':
    main()
