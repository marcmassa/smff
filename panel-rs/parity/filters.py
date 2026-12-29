"""When Git would convert bytes, disabling the conversion cannot prove a count."""
import hashlib
import os
import unittest
import zlib

from reads import Fixture, probe, panel_read
import panel_git


class Filters(Fixture):
    def setUp(self):
        super().setUp()
        panel_git._RUNNING["stopped"] = False
        self.marker = self.home / 'ran'
        (self.home / '.gitconfig').write_text('''[filter "fixture"]
    smudge = "touch \\"$HOME/ran\\" && sed 's/^/view-/'"
    clean = "touch \\"$HOME/ran\\" && sed 's/^/raw-/;s/^raw-view-//'"
[filter "lfs"]
    process = do-not-call
''')

    def clone(self, attributes):
        (self.root / '.gitattributes').write_text(attributes)
        (self.root / 'item').write_text('contents\n')
        # Supply raw index bytes, regardless of the clean driver.
        blob = self.git('hash-object', '-w', '--no-filters', 'item').decode()
        self.git('update-index', '--add', '--cacheinfo', '100644,' + blob + ',item')
        self.git('add', '.gitattributes')
        tree = self.git('write-tree')
        body = b'tree ' + tree + b'\nauthor Test <a@b> 1700000000 +0000\ncommitter Test <a@b> 1700000000 +0000\n\nx\n'
        obj = b'commit %d\0' % len(body) + body
        name = hashlib.sha1(obj).hexdigest()
        file = self.root / '.git/objects' / name[:2] / name[2:]
        file.parent.mkdir(exist_ok=True)
        file.write_bytes(zlib.compress(obj))
        (self.root / '.git/refs/heads/main').write_text(name + '\n')
        # A local fixture only. No transport except the local filesystem.
        clone = self.home / 'clone'
        self.git('-c', 'protocol.allow=never', '-c', 'protocol.file.allow=always', 'clone', '-q', '--local', str(self.root), str(clone))
        self.root = clone

    def unknown(self, name):
        self.marker.unlink(missing_ok=True)
        raw = probe('read', root=str(self.root))
        self.assertFalse(self.marker.exists())
        self.assertIsNone(raw['worktrees'][0]['uncommitted'])
        self.assertIsNone(raw['worktrees'][0]['edited'])
        [why] = [p['why'] for p in raw['problems'] if p['code'] == 'changes']
        self.assertIn(name, why)
        self.assertNotIn('touch', why)

    def test_fresh_filtered_checkout(self):
        self.clone('item filter=fixture\n')
        self.assertEqual((self.root / 'item').read_text(), 'view-contents\n')
        os.utime(self.root / 'item', (1, 1))
        self.assertEqual(self.git('status', '--porcelain'), b'')
        self.assertEqual(panel_read.read(str(self.root))['worktrees'][0]['uncommitted'], 0)
        self.unknown('fixture')

    def test_raw_blob_looks_clean_when_conversion_is_disabled(self):
        self.clone('item filter=fixture\n')
        (self.root / 'item').write_text('contents\n')
        self.assertIn(b'M item', self.git('status', '--porcelain'))
        self.assertEqual(panel_read.read(str(self.root))['worktrees'][0]['uncommitted'], 1)
        self.unknown('fixture')

    def test_unrelated_global_driver_does_not_hide_changes(self):
        self.clone('other filter=fixture\n')
        self.assertEqual(probe('read', root=str(self.root))['worktrees'][0]['uncommitted'], 0)
        (self.root / 'item').write_text('edit')
        self.assertEqual(probe('read', root=str(self.root))['worktrees'][0]['uncommitted'], 1)
        self.assertFalse(self.marker.exists())

    def test_only_unignored_new_paths_need_conversion(self):
        self.clone('*.new filter=fixture\n')
        (self.root / '.git/info/exclude').write_text('ignored.new\n')
        (self.root / 'ignored.new').write_text('ignored')
        self.assertEqual(probe('read', root=str(self.root))['worktrees'][0]['uncommitted'], 0)
        (self.root / 'strange\nname.new').write_text('new')
        self.unknown('fixture')

    def test_local_attributes_and_visible_name(self):
        self.clone('')
        self.git('config', 'filter.name\u202e.clean', 'touch "$HOME/ran" && cat')
        (self.root / '.git/info/attributes').write_text('item filter=name\u202e\n')
        self.unknown('name<U+202E>')


if __name__ == '__main__':
    unittest.main()
