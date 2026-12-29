"""Shorten time only inside a private copy of the interpreter. No test hooks in the server."""
import json
import os
import signal
import sys
import unittest

from reads import Fixture, HERE, ROOT
from review import process
from queue_checks import wait_for
from act import write


class Supervisor(Fixture):
    def instrument(self, script):
        body = '\n'.join((HERE / 'src' / (name + '.py')).read_text() for name in ('look', 'step', 'place', 'cli_help', 'act', 'optional_actions', 'execute'))
        body = 'import sys\nproject = sys.argv.pop()\n' + body[:body.index('def main():')] + script
        with process([sys.executable, '-IBS', '-c', body, ROOT / '.agents/lib', self.root], cwd='/') as child:
            out, err = child.communicate(timeout=10)
        self.assertEqual((child.returncode, err), (0, b''))
        return json.loads(out)

    def test_preview_git_stays_in_cancellable_reader_group(self):
        same = self.instrument("""
child = panel_git.subprocess.Popen(['git','--version'], stdout=subprocess.PIPE, start_new_session=True)
try:
    print(json.dumps(os.getpgid(child.pid) == os.getpgrp()))
finally:
    child.communicate(timeout=3)
""")
        self.assertTrue(same)

    def test_creation_guard_checks_selected_root_before_load(self):
        write(self.root / '.git/smff/create.json', '{}')
        row = self.instrument("""
seen = []
def observe(root):
    seen.append(root)
    raise ValueError('read outside')
load_record = observe
create.told = lambda root: files.load(os.path.dirname(root))
inspect_step(project)
print(json.dumps(seen))
""")
        self.assertEqual(row, [])

    def test_creation_words_go_through_a_pipe(self):
        write(self.root / 'fake', 'test -p /dev/stdin && cat')
        row = self.instrument("""
actions.ACTIONS.update(panel_create.ACTIONS)
ready = SimpleNamespace(action='create', folder=project, command=['bash','fake'], minutes=.1, text='x'*62000, given={})
with tempfile.TemporaryFile() as lock:
    print(json.dumps(launch(lock.fileno(), {}, ready, dict(since=1, open=[]), os.getppid(), os.environ)))
""")
        self.assertEqual(row['state'], 'pass')
        self.assertEqual(len(row['output']), 62000)

    def test_limit_reaches_grandchildren(self):
        write(self.root / 'fake', """
trap '' INT
/bin/sleep 15 &
echo $! > child
wait
""")
        try:
            row = self.instrument("""
actions.GRACE = .1
ready = SimpleNamespace(action='start', folder=project, command=['bash','fake'], minutes=.01, text='', given={})
with tempfile.TemporaryFile() as lock:
    print(json.dumps(launch(lock.fileno(), {}, ready, dict(since=1, open=[]), os.getppid(), os.environ)))
""")
            self.assertEqual(row['state'], 'limit')
            self.assertGreaterEqual(row['seconds'], .6)
            pid = int((self.root / 'child').read_text())
            def gone():
                try:
                    os.kill(pid, 0)
                except ProcessLookupError:
                    return True
            wait_for(gone, 2)
        finally:
            if (self.root / 'child').is_file():
                try:
                    os.kill(int((self.root / 'child').read_text()), signal.SIGKILL)
                except ProcessLookupError:
                    pass

    def test_no_launch_without_panel(self):
        write(self.root / 'fake', 'touch ran')
        row = self.instrument("""
ready = SimpleNamespace(action='start', folder=project, command=['bash','fake'], minutes=.01, text='', given={})
with tempfile.TemporaryFile() as lock:
    try:
        launch(lock.fileno(), {}, ready, dict(since=1, open=[]), -1, os.environ)
    except Refused as error:
        print(json.dumps(str(error)))
""")
        self.assertEqual(row, 'closing')
        self.assertFalse((self.root / 'ran').exists())

    def test_repeat_log_is_private_no_redirects(self):
        row = self.instrument("""
root = Path(project)
dest = root / 'logs/repeat.log'
output, writer = output_file(str(dest))
os.write(writer, b'one')
assert os.pread(output, 3, 0) == b'one'
(root / 'link').symlink_to(root / 'logs')
try:
    output_file(str(root / 'link/repeat.log'))
except OSError:
    print(json.dumps(stat.S_IMODE(dest.stat().st_mode)))
""")
        self.assertEqual(row, 0o600)
        self.assertEqual((self.root / 'logs/repeat.log').read_text(), 'one')


if __name__ == '__main__':
    unittest.main()
