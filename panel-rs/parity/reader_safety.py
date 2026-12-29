"""Interleave changes at the exact checks in the disposable reader.

Run in its own interpreter. Loading the reader changes its imported modules.
"""
from contextlib import redirect_stdout
import io
import os
import sys
import threading
import unittest
from unittest.mock import patch

from look import Folders, HERE, write
from reads import ROOT
import panel_files


def load():
    reader = HERE / 'src/look.py'
    scope = {}
    argv = ['-c', str(ROOT / '.agents/lib'), '', '', 'folder']
    with patch.object(sys, 'argv', argv), redirect_stdout(io.StringIO()):
        exec(compile(reader.read_bytes(), str(reader), 'exec'), scope)
    return scope


reader = load()
look = reader['look']


class Safety(Folders):
    def setUp(self):
        super().setUp()
        self.folders = [str(self.root)]
        self.inside = self.root / 'a'
        self.outside = self.home / 'outside'
        write(self.inside / 'dir/file', 'known')
        write(self.outside / 'dir/file', 'secret')
        (self.outside / 'dir/sub').mkdir()
        self.resolve = panel_files.inside

    def swap(self, path, folders):
        result = self.resolve(path, folders)
        self.inside.rename(self.root / 'saved')
        self.inside.symlink_to(self.outside)
        return result

    def test_file_after_resolution(self):
        with patch.object(panel_files, 'inside', self.swap), self.assertRaises(OSError):
            with panel_files._open(self.inside / 'dir/file', self.folders):
                self.fail('opened a file through a replaced ancestor')

    def test_file_swapped_after_its_stat(self):
        original = os.stat
        path = self.inside / 'dir/file'

        def swap_file(name, *args, **kwargs):
            result = original(name, *args, **kwargs)
            if name == 'file' and kwargs.get('dir_fd') is not None:
                path.unlink()
                path.symlink_to(self.outside / 'dir/file')
            return result

        with patch.object(os, 'stat', swap_file), self.assertRaises(OSError):
            with panel_files._open(path, self.folders):
                self.fail('followed the new link')

    def test_listing_after_resolution(self):
        with patch.object(panel_files, 'inside', self.swap), self.assertRaises(OSError):
            look.entries(self.root, 'a/dir', self.folders)

    def test_pending_search_directory(self):
        self.swap(self.inside, self.folders)
        with self.assertRaises(OSError):
            look._inner(str(self.inside / 'dir'))

    def test_second_read_of_pending_work(self):
        brief = write(self.root / 'PROJECT.md', '# Safe')
        secret = write(self.outside / 'other', '<!-- smff:write secret -->')
        original = look.pending.left

        def change(root):
            brief.unlink()
            brief.symlink_to(secret)
            return original(root)

        notes = look.Notes()
        with patch.object(look.pending, 'left', side_effect=change) as call:
            found = look._left(str(self.root), {'subagents': ['one']}, notes)
        call.assert_called_once()
        self.assertIsNone(found)
        self.assertIn('link that leaves', str(notes.problems))

    def test_masked_fields_are_not_read_as_settings_again(self):
        write(self.root / '.git/config', '[credential]\nhelper = !fetch https://me:password@host\n')
        write(self.root / 'PROJECT.md', '<!-- smff:write https://me:password@host -->')
        original = reader['redact']

        def once(text, *args, **kwargs):
            self.assertNotIn('[redacted]', text)
            return original(text, *args, **kwargs)

        for terminal, kind in [('', 'folder'), ('/', 'folder'), ('', 'search')]:
            with self.subTest(terminal=terminal, kind=kind), patch.dict(reader, redact=once), redirect_stdout(io.StringIO()) as out, \
                    patch.object(sys, 'argv', ['-c', '', str(self.root), terminal, kind]):
                reader['inspect_folder']()
                self.assertIn('[redacted]', out.getvalue())
                self.assertNotIn('password', out.getvalue())

    def test_heartbeat_waits_for_a_whole_row(self):
        printing, release, heartbeat = threading.Event(), threading.Event(), threading.Event()

        def display(text, flush):
            if 'found' in text:
                printing.set()
                release.wait(2)
            else:
                heartbeat.set()

        with patch.dict(reader, print=display):
            row = threading.Thread(target=reader['send'], args=({'to': 'found'},))
            beat = threading.Thread(target=reader['progress'], args=({'seen': 1},))
            row.start()
            try:
                self.assertTrue(printing.wait(1))
                beat.start()
                self.assertFalse(heartbeat.wait(.1))
            finally:
                release.set()
                row.join(2)
                if beat.ident:
                    beat.join(2)
            self.assertTrue(heartbeat.is_set())


if __name__ == '__main__':
    unittest.main()
