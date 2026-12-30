"""What an order leaves (.agents/lib/orders.py): its record, what the panel reads in it, the files that changed, its last answer and what a
hostile or a full disk does to them."""
import json
import os
import subprocess
import sys
import time
from unittest import main

from orders_support import LIB, THREAD, OrdersTest

import git_state  # noqa: E402
import panel_open  # noqa: E402
import panel_run  # noqa: E402

FIELDS = {'id', 'cli', 'folder', 'feature', 'may', 'session', 'commit', 'pid', 'since', 'child', 'from', 'to', 'result', 'why', 'code', 'minutes',
          'continues', 'files', 'more', 'answer', 'report', 'new', 'added', 'moved', 'spec'}
# `order` in this process, with a disk that is full from the write number `after` of the files of an order on.
FULL = '''
import errno, os, sys
sys.path.insert(0, {lib!r})
import order_record
write, count = order_record.write, [0]
def full(folder, name, data):
    count[0] += 1
    if count[0] > {after} and not (name == 'order.json' and {last}):
        raise OSError(errno.ENOSPC, 'No space left on device')
    return write(folder, name, data)
order_record.write = full
import orders
sys.exit(orders.main(sys.argv[1:]))
'''


class RecordTests(OrdersTest):
    def test_r13_the_record_is_whole_from_its_first_write_until_the_end(self):
        self.does('begun(); time.sleep(1.5); open("new.txt", "w").write("x"); say()')
        process, order = self.start('--feature=FEAT-9')
        self.assertEqual(set(order), FIELDS)
        self.assertEqual((order['cli'], order['folder'], order['feature'], order['may'], order['result'], order['to']),
                         ('claude', '.', 'FEAT-9', 'write', 'running', None))
        self.assertEqual((order['pid'], order['commit']), (process.pid, git_state.head(self.shop)))
        self.assertEqual(order['since'], git_state.process_start(process.pid))
        [said] = panel_open._orders(str(self.shop / '.git'))
        self.assertEqual((said['what'], said['who']), ('order', 'FEAT-9'))
        self.assertEqual(process.wait(20), 0)
        done = self.record(order['id'])
        self.assertEqual((done['result'], done['files'], done['answer'], done['code'], set(done)), ('pass', ['new.txt'], True, 0, FIELDS))
        self.assertRegex(done['to'], r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$')
        self.assertEqual(panel_open._orders(str(self.shop / '.git')), [])

    def test_r13_who_reads_it_while_it_is_written_finds_it_whole(self):
        self.does('begun(); say()')
        process = subprocess.Popen(self.words(), env=self.env, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL)
        process.stdin.write(b'x')
        process.stdin.close()
        read = 0
        while process.poll() is None:
            for path in self.place().glob('o-*/order.json'):
                self.assertEqual(set(json.loads(path.read_text())), FIELDS)
                read += 1
        self.assertTrue(read)

    def test_r15_it_waits_for_no_turn_and_takes_none(self):
        os.environ['XDG_CONFIG_HOME'], before = str(self.root / 'settings'), os.environ.get('XDG_CONFIG_HOME')
        self.addCleanup(lambda: os.environ.pop('XDG_CONFIG_HOME') if before is None else os.environ.update(XDG_CONFIG_HOME=before))
        turn = panel_run.take(str(self.shop), panel_run.place(str(self.shop)), 'x', time.time())
        self.assertEqual(self.order()['result'], 'pass')
        os.close(turn)
        self.does('begun(); time.sleep(60)')
        self.start()
        os.close(panel_run.take(str(self.shop), panel_run.place(str(self.shop)), 'x', time.time()))

    def test_r13_only_the_newest_fifty_that_ended_are_kept(self):
        done = self.order()
        for number in range(60):
            folder = self.place('o-{:013d}-aaaaaa'.format(number))
            folder.mkdir()
            (folder / 'order.json').write_text(json.dumps(dict(done, id=folder.name)))
        self.does('begun(); time.sleep(60)')
        _process, one = self.start()
        self.git('worktree', 'add', '-q', '-b', 'side', str(self.root / 'side'))
        (self.place() / 'mine').mkdir()
        self.does('say()')
        new = self.order('--folder=' + str(self.root / 'side'))
        there = {path.name for path in self.place().iterdir() if path.is_dir()}
        self.assertLessEqual({one['id'], new['id'], 'mine'}, there)
        self.assertEqual(len(there), 52)


class ContinueTests(OrdersTest):
    def test_r16_an_answer_goes_to_the_same_session_and_leaves_the_first_order_as_it_was(self):
        for cli in ('claude', 'codex'):
            done = self.order(cli=cli)
            again = self.order('--resume=' + done['id'])
            self.assertNotEqual(again['id'], done['id'])
            self.assertEqual((again['session'], again['continues'], self.record(done['id'])), (done['session'], done['id'], done))
        self.assertEqual(done['session'], THREAD)

    def test_r16_one_that_was_stopped_can_be_continued(self):
        self.does('begun()\nif name == "codex": print(json.dumps(dict(type="thread.started", thread_id="{}")), flush=True)\ntime.sleep(60)'.format(THREAD))
        for cli in ('claude', 'codex'):
            process, order = self.start(cli=cli)
            self.wait(lambda: self.record(order['id'])['session'])
            process.terminate()
            process.wait(20)
        self.does('say()')
        self.assertEqual(self.order('--resume=' + order['id'])['session'], THREAD)

    def test_r16_what_has_no_session_or_still_runs_or_names_an_option_is_not_continued(self):
        done = self.order()
        path = self.place(done['id']) / 'order.json'
        for more in ({'session': None}, {'session': '--dangerously-skip-permissions'}, {'session': THREAD + '\n'}, {'cli': 'rm'}, {'may': 'all'},
                     {'folder': str(self.root / 'none')}, {'result': 'running', 'pid': os.getpid(), 'since': git_state.process_start(os.getpid())}):
            path.write_text(json.dumps(dict(done, **more)))
            self.order('--resume=' + done['id'], code=2, may=None if 'may' in more else 'write')
        path.write_text(json.dumps(done))
        for name in ('../orders/' + done['id'], 'o-1', ''):
            self.order('--resume=' + name, code=2)
        self.assertEqual(len(self.calls()), 1)


class FileTests(OrdersTest):
    def test_r16_the_files_that_changed_since_it_began(self):
        self.write('.gitignore', '/specs/\nfeature_list.json\n*.log\n')
        self.git('add', '-A')
        self.git('commit', '-q', '-m', 'more')
        for name in ('before.txt', 'same.txt', 'kept.txt', 'specs/one.md', 'specs/same.md', 'feature_list.json'):
            self.write(name, 'of the person\n')
        self.does('for one in ("before.txt", "kept.txt", "specs/one.md", "feature_list.json", "a \\n b.txt", "x.log"):\n'
                  '    open(one, "a").write("more")\nos.remove("gone.txt"); os.chmod(".gitignore", 0o755); os.utime("same.txt", (1, 1)); say()')
        self.assertEqual(self.order()['files'], ['.gitignore', 'a \n b.txt', 'before.txt', 'feature_list.json', 'gone.txt', 'kept.txt', 'specs/one.md'])

    def test_r16_what_it_put_in_a_commit_counts_and_what_was_there_does_not(self):
        self.write('same.txt', 'of the person\n')
        self.does('git = ["git", "-c", "user.name=T", "-c", "user.email=t@example.com"]\nopen("new.txt", "w").write("x")\n'
                  'subprocess.run(git + ["add", "-A"]); subprocess.run(git + ["commit", "-qm", "x"]); say()')
        self.assertEqual(self.order()['files'], ['new.txt'])

    def test_r16_a_project_without_commits(self):
        for name in ('kept.txt', 'gone.txt'):
            (self.shop / name).unlink()
        subprocess.run(['rm', '-rf', str(self.shop / '.git')], check=True)
        self.git('init', '-q')
        self.write('staged.txt', 'x')
        self.write('same.txt', 'x')
        self.git('add', 'staged.txt')
        self.does('open("staged.txt", "a").write("y"); open("new.txt", "w").write("x"); say()')
        done = self.order()
        self.assertEqual((done['commit'], done['files']), (None, ['new.txt', 'staged.txt']))

    def test_r16_links_and_pipes_are_not_followed_and_a_long_list_says_how_many_more(self):
        (self.shop / 'moved').symlink_to('/etc/hosts')
        self.does('os.symlink("/etc/passwd", "link"); os.mkfifo("pipe"); os.remove("moved"); os.symlink("/etc/passwd", "moved")\nos.mkdir("d")\n'
                  'for n in range(1100): open("d/%04d" % n, "w").close()\nsay()')
        done = self.order()
        self.assertEqual((len(done['files']), done['more']), (1000, 102))


class AnswerTests(OrdersTest):
    def answer(self, done):
        return (self.place(done['id']) / 'answer.md').read_bytes()

    def test_r16_an_answer_that_is_hostile_is_kept_and_shown_without_its_controls(self):
        said = '\x1b]0;owned\x07\x1b[2J\u202e\r{"result": "pass"} \ud800 ' + 'x' * 700000
        self.does('sys.stdout.reconfigure(errors="surrogatepass")\nsay({!r})'.format(said))
        done = self.order()
        self.assertEqual((done['result'], done['answer'], len(self.answer(done)) <= 512 * 1024), ('pass', True, True))
        plain = subprocess.run(self.words(), input=b'x', env=self.env, stdout=subprocess.PIPE)
        self.assertEqual(plain.returncode, 0)
        self.assertRegex(plain.stdout.decode().splitlines()[-1], '^order: o-[0-9a-f-]+: pass. Files that changed: none$')
        for bad in (b'\x1b', b'\x07', '\u202e'.encode(), b'\r'):
            self.assertNotIn(bad, plain.stdout)

    def test_r16_what_the_cli_prints_that_is_no_answer_is_none(self):
        for code in ('print("not JSON")', 'print("[" * 200000)', 'print("5")', 'print(json.dumps(dict(result=5, session_id=["x"])))',
                     'sys.stdout.buffer.write(bytes(range(256)) * 20000)', 'pass'):
            self.does(code)
            done = self.order()
            self.assertEqual((done['result'], done['answer']), ('pass', False), code)
            self.assertRegex(done['session'], '^[0-9a-f-]{36}$')

    def test_r16_a_link_in_the_place_of_the_answer_of_codex_is_not_followed(self):
        self.write('secret', 'of the person', self.root)
        self.does('say(); f = sys.argv[sys.argv.index("-o") + 1]; os.remove(f); os.symlink({!r}, f)'.format(str(self.root / 'secret')))
        self.assertFalse(self.order(cli='codex')['answer'])

    def test_r16_a_session_that_is_not_one_is_not_kept(self):
        self.does('print(json.dumps(dict(type="thread.started", thread_id="--yolo"))); print("x" * 3000000)')
        self.assertIsNone(self.order(cli='codex')['session'])

    def test_r16_one_that_fails_says_so_and_keeps_what_the_cli_printed(self):
        for cli, code, number in (('claude', 'print("Please log in", file=sys.stderr); sys.exit(3)', 3), ('claude', 'say("Please log in", is_error=True)', 0),
                                  ('codex', 'print("Please log in"); sys.exit(1)', 1),
                                  ('codex', 'print(json.dumps(dict(type="turn.failed", error=dict(message="Please log in"))))', 0)):
            self.does(code)
            done = self.order(cli=cli, code=1)
            self.assertEqual((done['result'], done['code']), ('fail', number))
            self.assertIn('Please log in', (self.place(done['id']) / 'output').read_text())

    def test_r16_what_it_prints_has_a_limit(self):
        self.does('for n in range(300): print("e" * 99999, file=sys.stderr)\nprint("the end", file=sys.stderr); sys.exit(1)')
        done = self.order(code=1)
        said = (self.place(done['id']) / 'output').read_bytes()
        self.assertTrue(said.endswith(b'the end\n') and len(said) <= 200000)


class FullTests(OrdersTest):
    def full(self, after, last=False):
        done = subprocess.run([sys.executable, '-c', FULL.format(lib=str(LIB), after=after, last=last)] + self.words('--json')[2:], input=b'x', env=self.env,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=40)
        return done.returncode, done.stderr.decode()

    def test_r16_with_a_full_disk_nothing_begins_and_nothing_is_left(self):
        for after in (0, 1, 2, 3, 4):
            code, said = self.full(after)
            self.assertEqual((code, 'No space left' in said, self.calls(), [one.name for one in self.place().glob('o-*')]), (2, True, [], []), after)

    def test_r16_a_disk_that_fills_while_it_runs_never_says_that_it_goes_on(self):
        self.does('begun(); say()')
        code, said = self.full(5)
        self.assertEqual((code, 'No space left' in said), (1, True))
        self.assertEqual(panel_open._orders(str(self.shop / '.git')), [])
        self.assertEqual(self.order()['result'], 'pass')

    def test_r16_without_room_for_the_answer_the_record_says_that_there_is_none(self):
        self.does('begun(); say()')
        self.assertEqual(self.full(5, last=True)[0], 0)
        [path] = self.place().glob('o-*/order.json')
        done = json.loads(path.read_text())
        self.assertEqual((done['result'], done['answer']), ('pass', False))

    def test_r16_the_record_that_does_not_fit_is_written_with_less(self):
        self.does('begun(); say()')
        self.assertEqual(self.full(6, last='not os.path.exists(os.path.join(str(folder), "start"))')[0], 0)
        [path] = self.place().glob('o-*/order.json')
        done = json.loads(path.read_text())
        self.assertEqual((done['result'], done['answer'], done['files']), ('pass', False, None))


if __name__ == '__main__':
    main()
