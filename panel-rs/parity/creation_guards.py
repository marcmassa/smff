"""Instrument only the disposable interpreter. No drive or tool is altered."""
import json
import sys
import unittest

from places import Reader, write
from reads import HERE, ROOT
from review import process


class Guards(Reader):
    def instrument(self, script, before, *args):
        program = (HERE / 'src/look.py').read_text() + '\n' + before + '\n' + (HERE / 'src' / script).read_text()
        with process([sys.executable, '-IBS', '-c', program, ROOT / '.agents/lib', *args], cwd='/') as child:
            out, err = child.communicate(timeout=6)
        self.assertEqual((child.returncode, err), (0, b''))
        return json.loads(out)

    def test_only_stdin_configuration_even_after_handoff(self):
        guard = """
def audit(event, args):
    if event == 'subprocess.Popen':
        program, words, cwd, env = args
        assert words == ['git', 'config', '--file', '-', '--no-includes', '--list', '-z'], words
        assert cwd == '/' and not any(k.startswith('GIT_') for k in env)
sys.addaudithook(audit)
"""
        for folder in ('refs', 'objects'):
            (self.root / '.git' / folder).mkdir(parents=True)
        write(self.root / '.git/HEAD', 'ref: refs/heads/main\n')
        write(self.root / '.git/config', '[core]\nfsmonitor = touch ran\n')
        for done in (False, True):
            write(self.root / '.git/smff/create.json', json.dumps(dict(version=1, files={}, words='x', git=[], over=done)))
            row = self.instrument('step.py', guard, self.root)
            self.assertEqual(row['step'], 'done' if done else 'brief')
            if done:
                self.assertTrue(row['commit'])
            else:
                self.assertEqual(row['strange'], [dict(what='git', path='core.fsmonitor = touch ran')])

    def test_resolved_directory_swapped_before_walk(self):
        guard = """
import create_files
saved = directory
def replaced(parts, access):
    if parts[-1:] == ('pending',):
        path = Path(sys.argv[2]) / 'pending'
        path.rename(path.parent / 'old')
        path.symlink_to(path.parent.parent / 'outside')
    return saved(parts, access)
directory = replaced
"""
        write(self.root / '.git/smff/create.json', json.dumps(dict(version=1, files={}, words='x', git=[])))
        (self.root / 'pending').mkdir()
        write(self.home / 'outside/private', 'hidden')
        row = self.instrument('step.py', guard, self.root)
        self.assertTrue(row['why'])
        self.assertFalse(row['can'])
        self.assertNotIn('private', str(row['strange']))

    def test_space_threshold_and_network_warning(self):
        guard = """
import create_files as original
from types import SimpleNamespace
original.shutil.disk_usage = lambda _: SimpleNamespace(free=ROOM)
original.subprocess.run = lambda *a, **k: SimpleNamespace(stdout=b'header only')
"""
        for free, why in ((49999999, 'full'), (50000000, None)):
            row = self.instrument('place.py', guard.replace('ROOM', str(free)), json.dumps(str(self.root / 'new')), ROOT)
            self.assertEqual((row['why'], row['warn']), (why, 'network'))


if __name__ == '__main__':
    unittest.main()
