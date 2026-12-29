"""Compare read addresses on disk. Only invented help programs are on PATH."""
import json
import os
import shlex
import shutil
import subprocess
import sys
import time
from types import SimpleNamespace
import unittest

from reads import Fixture, HERE, ROOT
import panel_orders
import panel_read


def write(file, value):
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(value if isinstance(value, bytes) else (value if isinstance(value, str) else json.dumps(value)).encode())
    return file


def when(offset):
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(offset))


class View(Fixture):
    def setUp(self):
        super().setUp()
        self.bin = self.home / 'bin'
        self.bin.mkdir()
        (self.bin / 'python3').symlink_to(sys.executable)
        (self.bin / 'git').symlink_to(shutil.which('git'))
        self.program('ps', 'echo "Wed Jan  1 00:00:00 2025"')
        os.environ['PATH'] = str(self.bin) + ':/usr/bin:/bin'
        self.log = self.root / '.git/smff'
        self.now = int(time.time())
        self.session = 'a' * 12
        self.roots = [str(self.root)]
        self.python = SimpleNamespace(known={}, listed=lambda *_: self.roots)
        self.part = panel_orders.Part(self.python, None)
        self.process = None

    def program(self, name, script):
        file = write(self.bin / name, '#!/bin/sh\n' + script + '\n')
        file.chmod(0o755)
        return file

    def start(self, home=ROOT):
        self.process = subprocess.Popen([HERE / 'target/debug/examples/probe', '--requests', self.root, home],
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.addCleanup(self.close, self.process)

    def close(self, process):
        process.stdin.close()
        process.stdout.close()
        try:
            self.assertEqual(process.wait(10), 0)
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()

    def ask(self, *args, exact=None):
        if not self.process:
            self.start()
        print(json.dumps(args), file=self.process.stdin, flush=True)
        line = self.process.stdout.readline().rstrip()
        if exact is not None:
            self.assertEqual(line, json.dumps(exact))
        return json.loads(line)

    def record(self, number, text='Do this', **more):
        folder = self.log / 'orders' / f'o-{number:013d}-abcdef'
        record = dict(cli='claude', may='read', result='pass', folder='.', feature='F-1', minutes=2.5,
                      session=self.session, **{'from': when(self.now-90+number), 'to': when(self.now-60+number)})
        write(folder / 'text', text)
        write(folder / 'order.json', {**record, **more})
        return folder

    def read(self):
        self.python.known = {root: (None, panel_read.read(root)) for root in self.roots}

    def another(self):
        other = self.home / 'other'
        self.git('init', '-q', '-b', 'main', str(other))
        self.roots.append(str(other))
        write(self.home / 'config/smff/panel.json', dict(version=1, projects=self.roots))
        return other

    def traps(self, folder):
        local = folder / '.venv/bin'
        for name, trusted in [('python3', sys.executable), ('ps', self.bin / 'ps')]:
            write(local / name, f'''#!/bin/sh
echo "{name} $4" >> "$HOME/ran"
exec {shlex.quote(str(trusted))} "$@"
''').chmod(0o755)
        os.environ['PATH'] = str(local) + ':' + os.environ['PATH']
        return local


class Orders(View):
    def compare(self):
        self.read()
        return self.ask('/orders', exact=self.part.all())

    def test_details_titles_and_limits(self):
        prefix = 'The same instructions to everyone. Do not remove the '
        one = self.record(1, prefix + 'apples.', answer=True, result='fail', why='panel', files=['a\t', None, 'b'] * 103,
                          more=3, moved=[dict(id='F-1', status='done', folder='x')], report='question.md')
        write(one / 'answer.md', b'\x1b[31mreply\r\n\xff')
        write(one / 'output', b'gone' + b'x' * 19999 + b'!')
        two = self.record(2, prefix + 'pears.', minutes=True)
        three = self.record(3, 'SMFF checked this', continues=one.name, result='limit')
        four = self.record(4, 'wrap\n----- the person says, a\n# My text\n----- end, a', new=True,
                           spec=dict(why='unknown', said=['a', 2]), added=['a', 'b'], result='stopped')
        self.record(5, cli='unknown')
        write(self.record(6) / 'order.json', '{')
        self.assertIsNone(self.ask('/order', str(self.root), one.name))
        rows = self.compare()['projects'][0]['orders']
        self.assertEqual(len(rows), 4)
        self.assertNotEqual(rows[-1]['title'], rows[-2]['title'])
        self.assertEqual(rows[1]['title'], rows[-1]['title'])
        for folder in (one, two, three, four):
            args = str(self.root), folder.name
            self.ask('/order', *args, exact=self.part.one(*args))
        for args in ((), (str(self.home), one.name), (str(self.root), '../text')):
            self.assertIsNone(self.ask('/order', *args))

    def test_help_state_and_pid(self):
        self.program('claude', 'test "$*" = --help || exit 1; echo usage')
        self.program('codex', 'test "$*" = "exec --help" || exit 1; echo "  --json  output"')
        self.record(1, result='running', pid=77, since='2025-01-01T00:00:01Z')
        self.record(2, result='running', pid=77, since='2024-01-01T00:00:00Z')
        first = self.compare()
        self.assertEqual([o['state'] for o in first['projects'][0]['orders']], ['cut', 'running'])
        self.program('claude', 'exit 1')
        (self.bin / 'codex').unlink()
        second = self.compare()
        self.assertEqual([one['why'] for one in second['clis'].values()], ['silent', 'absent'])

    def test_helpers_exclude_other_projects_and_their_worktrees(self):
        other = self.another()
        copy = self.home / 'side'
        self.git('-C', str(other), 'worktree', 'add', '-q', '--orphan', '-b', 'side', str(copy))
        order = self.record(1, result='running', pid=77, since='2025-01-01T00:00:00Z')
        write(order.parent / '.approvals', dict(open={}, left={'F-1': [None]}, person={}))
        write(self.root / 'feature_list.json', dict(features=[dict(id='F-1', name='small', status='in_progress')]))
        for folder in (other, copy):
            with self.subTest(folder=folder):
                self.traps(folder)
                self.start()
                self.assertEqual(self.ask('/data')['projects'][0]['waiting'][0]['kind'], 'moved')
                self.assertEqual(self.ask('/orders')['projects'][0]['orders'][0]['state'], 'running')
                self.assertEqual(self.ask('/order', str(self.root), order.name)['state'], 'running')
                self.assertFalse((self.home / 'ran').exists())

    def test_helpers_reject_programs_linked_from_a_project(self):
        local = self.traps(self.root)
        outside = self.home / 'outside'
        outside.mkdir()
        (outside / 'python3').symlink_to(local / 'python3')
        os.environ['PATH'] = str(outside) + ':' + os.environ['PATH']
        self.record(1, result='running', pid=77, since='2025-01-01T00:00:00Z')
        self.assertEqual(self.ask('/orders')['projects'][0]['orders'][0]['state'], 'running')
        self.assertFalse((self.home / 'ran').exists())

    def test_help_checks_program_links_again_after_reading_orders(self):
        self.record(1)
        local = self.traps(self.root)
        outside = self.home / 'outside'
        outside.mkdir()
        os.environ['PATH'] = str(outside) + ':' + os.environ['PATH']
        (self.bin / 'python3').unlink()
        link = outside / 'python3'
        target = shlex.quote(str(local / 'python3'))
        self.program('python3', f'''case "$5" in *order_shown*) ln -s {target} {shlex.quote(str(link))} ;; esac
exec {shlex.quote(sys.executable)} "$@"''')
        self.ask('/orders')
        self.assertTrue(link.is_symlink())
        self.assertFalse((self.home / 'ran').exists())

    def test_new_worktree_is_excluded_before_the_next_project_refresh(self):
        other = self.another()
        copy = self.home / 'late'
        os.environ['PATH'] = str(copy / '.venv/bin') + ':' + os.environ['PATH']
        order = self.record(1, result='running', pid=77, since='2025-01-01T00:00:00Z')
        self.ask('/data')
        self.git('-C', str(other), 'worktree', 'add', '-q', '--orphan', '-b', 'late', str(copy))
        self.traps(copy)
        self.assertEqual(self.ask('/order', str(self.root), order.name)['state'], 'running')
        self.assertFalse((self.home / 'ran').exists())

    def two_projects_with_orders(self):
        other = self.another()
        order = self.record(1, **{'from': when(self.now), 'to': when(self.now)})
        write(order.parent / '.approvals', dict(open={}, left={'F-1': [None]}, person={}))
        write(self.root / 'feature_list.json', dict(features=[dict(id='F-1', name='small', status='in_progress')]))
        shutil.copytree(order, other / '.git/smff/orders' / order.name)

    def check_isolation(self):
        for route in ('/orders', '/agents', '/data'):
            with self.subTest(route=route):
                bad, good = self.ask(route)['projects']
                self.assertTrue(any(p['code'] == 'orders' for p in bad.get('problems', [])), route)
                self.assertFalse(any(p['code'] == 'orders' for p in good.get('problems', [])))
                if route == '/orders':
                    self.assertEqual(len(good['orders']), 1)
                if route == '/agents':
                    self.assertEqual(len(good['agents'][0]['orders']), 1)
                if route == '/data':
                    self.assertEqual(bad['waiting'][0]['kind'], 'moved')

    def test_oversize_record_is_reported_only_in_its_project(self):
        self.two_projects_with_orders()
        large = self.record(2) / 'order.json'
        with large.open('ab') as record:
            record.write(b' ' * 8_000_000)
        self.check_isolation()
        first = self.ask('/orders')['projects'][0]
        self.assertEqual(len(first['orders']), 1)
        self.assertIn('order.json', first['problems'][0]['why'])

    def test_failed_reader_does_not_hide_other_orders_or_ledger(self):
        self.two_projects_with_orders()
        (self.bin / 'python3').unlink()
        self.program('python3', '''case "$5:$7" in
  *order_shown*:"$HOME/shop/.git") exit 1 ;;
esac
exec ''' + shlex.quote(sys.executable) + ' "$@"')
        self.check_isolation()

    def test_help_capabilities_are_cached_until_the_program_changes(self):
        help_text = """  resume  Resume
  --json  Format
  --output-last-message  Save
  --sandbox  read-only workspace-write
  --ignore-rules  Ignore
  --config  Config"""
        self.program('codex', 'test "$*" = "exec --help" || exit 1; echo asked >> "$HOME/helps"; echo "' + help_text + '"')
        self.assertEqual(self.compare()['clis']['codex']['may'], ['read', 'write', 'new'])
        self.compare()
        self.assertEqual((self.home / 'helps').read_text().splitlines(), ['asked', 'asked'])
        self.program('codex', 'echo old')
        self.assertEqual(self.compare()['clis']['codex']['why'], 'old')

    def test_slow_help_does_not_hold_shutdown(self):
        self.program('claude', 'test "$*" = --help || exit 1; echo $$ > "$HOME/slow"; exec sleep 15')
        self.assertEqual(self.ask('/orders')['clis']['claude']['why'], 'reading')
        self.process.stdin.close()
        self.assertEqual(self.process.wait(5), 0)
        pid = int((self.home / 'slow').read_text())
        for _ in range(50):
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return
            time.sleep(.02)
        self.fail('the slow CLI outlived the panel')

    def test_first_copy_owns_rows(self):
        copy = self.home / 'copy'
        self.git('worktree', 'add', '-q', '--orphan', '-b', 'side', str(copy))
        self.roots.insert(0, str(copy))
        write(self.home / 'config/smff/panel.json', dict(version=1, projects=self.roots))
        one = self.record(1)
        first, second = self.compare()['projects']
        self.assertEqual((len(first['orders']), second['orders']), (1, []))
        self.assertEqual(first['folders'][0]['path'], str(copy))
        self.ask('/order', str(self.root), one.name, exact=self.part.one(str(self.root), one.name))

    def test_optional_and_untrusted(self):
        self.start(self.home)
        self.assertIsNone(self.ask('/orders'))
        outside = self.record(1)
        other = self.home / 'outside'
        outside.rename(other)
        outside.symlink_to(other)
        write(self.root / 'claude', '#!/bin/sh\ntouch "$HOME/ran"').chmod(0o755)
        (self.bin / 'claude').symlink_to(self.root / 'claude')
        self.start()
        result = self.ask('/orders')
        self.assertEqual(result['projects'][0]['orders'], [])
        self.assertEqual(result['clis']['claude']['why'], 'absent')
        self.assertFalse((self.home / 'ran').exists())


if __name__ == '__main__':
    unittest.main()
