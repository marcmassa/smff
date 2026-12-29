"""Inject errors and races in disposable readers only. No chmod or ownership changes."""
import json
import os
import unittest

import creation_guards
from places import Reader, write, ROOT


class Cases(Reader):
    instrument = creation_guards.Guards.instrument

    def step(self, before='', **fields):
        record = dict(version=1, words='project', files={}, git=[]) | fields
        write(self.root / '.git/smff/create.json', json.dumps(record))
        return self.instrument('step.py', before, self.root)

    def test_walk_limit(self):
        # A readdir stream can have more names than the helper can keep.
        row = self.step("""
import contextlib, itertools
original = os.scandir
def repeated(fd):
    with original(fd) as entries:
        entry = next(entries)
    return contextlib.nullcontext(itertools.repeat(entry, 100001))
os.scandir = repeated
""")
        self.assertIn('too many files', row['why'])
        self.assertFalse(row['can'])

    def test_changed_folder_before_record_read(self):
        row = self.step("""
import create
create.told = lambda root: (files.load(root + '/different'),)
""")
        self.assertIn('folder changed', row['why'])
        self.assertFalse(row['can'])

    def test_changed_folder_before_return_and_private_error(self):
        row = self.step("""
import create
create.told = lambda root: (dict(root=root + '/different', step='done', strange=[]),)
""")
        self.assertIn('folder changed', row['why'])
        row = self.step("""
import create
def fail(root):
    raise ValueError('https://person:secret@host')
create.told = fail
""")
        self.assertEqual(row['why'], 'https://[redacted]@host')

    def test_mask_setting_parts_once_before_joining(self):
        for folder in ('refs', 'objects'):
            (self.root / '.git' / folder).mkdir(parents=True)
        write(self.root / '.git/HEAD', 'ref: refs/heads/main\n')
        write(self.root / '.git/config', '[credential "https://u:"]\nhelper = "!A=1 touch ran @x"\n')
        row = self.step("""
original, masked = redact, []
def once(text, *args):
    assert ' = ' not in text and text not in masked, text
    masked.append(text)
    return original(text, *args)
redact = once
""")
        self.assertEqual(row['strange'], [dict(what='git', path='credential.https://u:.helper = !A=1 touch ran @x')])

    def test_redirected_git_is_not_absent(self):
        (self.root / '.git').symlink_to(self.home / 'nowhere')
        row = self.instrument('step.py', '', self.root)
        self.assertFalse(row.get('never'))
        self.assertTrue(row['why'])
        self.assertFalse(row['can'])

    def test_fifo_type_checked_before_open(self):
        path = self.root / '.git/smff/create.json'
        path.parent.mkdir(parents=True)
        os.mkfifo(path)
        row = self.instrument('step.py', """
def audit(event, args):
    if event == 'open':
        assert args[0] != 'create.json'
sys.addaudithook(audit)
""", self.root)
        self.assertTrue(row['why'])

    def test_invalid_ref_cannot_suggest_first_commit(self):
        write(self.root / '.git/HEAD', 'ref: refs/heads/a..b\n')
        row = self.step(over=True)
        self.assertTrue(row['why'])
        self.assertFalse(row['commit'] or row['can'])

    def place(self, before):
        return self.instrument('place.py', before, json.dumps(str(self.root / 'next')), ROOT)

    def test_unknown_own_leftover_is_named(self):
        (self.root / '.smff-new-unreadable').mkdir()
        row = self.place("""
opened = os.open
def denied(path, *args, **kwargs):
    if path == '.smff-new-unreadable':
        raise PermissionError(errno.EACCES, 'permission denied')
    return opened(path, *args, **kwargs)
os.open = denied
""")
        self.assertIn('.smff-new-unreadable', row['why'])
        self.assertFalse(row['folder'])

    def test_other_accounts_are_not_opened(self):
        (self.root / '.smff-new-foreign').mkdir()
        row = self.place("""
owner = os.getuid()
os.getuid = lambda: owner + 1
def audit(event, args):
    if event == 'open':
        assert args[0] != '.smff-new-foreign'
sys.addaudithook(audit)
""")
        self.assertFalse(row['why'] or row['left'])

    def test_leftover_limit_and_uncertain_lock(self):
        for name in ('one', 'two'):
            (self.root / ('.smff-new-' + name)).mkdir()
        row = self.place('assert panel_files.ENTRIES == 5000; panel_files.ENTRIES = 1')
        self.assertTrue(row['why'])
        self.assertFalse(row['folder'])
        row = self.place("""
import fcntl
def uncertain(*args):
    raise OSError(errno.EIO, 'uncertain lock')
fcntl.flock = uncertain
""")
        self.assertIn('.smff-new-', row['why'])
        self.assertFalse(row['folder'])

    def test_turn_changed_between_stat_and_open(self):
        turns = self.kept.parent / 'turns'
        write(turns / 'old', '{"running":null,"ended":{}}')
        write(self.home / 'other', '{"running":null,"ended":{}}')
        change = """
original = os.open
def replace(path, *args, **kw):
    if path == 'old':
        os.replace(Path.home() / 'other', path, dst_dir_fd=kw['dir_fd'])
    return original(path, *args, **kw)
os.open = replace
"""
        self.assertIsNone(self.instrument('turns.py', change))

    def test_turn_limit(self):
        for name in ('one', 'two'):
            write(self.kept.parent / 'turns' / name, '{"running":null,"ended":{}}')
        self.assertIsNone(self.instrument('turns.py', 'assert panel_files.ENTRIES == 5000; panel_files.ENTRIES = 1'))

    def test_creation_readers_are_closed_on_shutdown(self):
        _, row = self.ask(dict(root='', stop=True), ('/place', str(self.root / 'new')))
        self.assertFalse(row['folder'])
        self.assertTrue(row['why'])


if __name__ == '__main__':
    unittest.main()
