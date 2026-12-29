"""Regressions for the second review of the shared Rust crate."""
from test_rs_base_limit import invoke


class ReviewCases:
    def test_search_only_parent(self):
        parent = self.root / 'cross'
        parent.mkdir()
        (parent / 'data').write_bytes(b'yes')
        parent.chmod(0o311)
        try:
            self.assertEqual(invoke(self.root, 'cat', 'cross/data').stdout, b'yes')
            self.assertEqual(self.guarded('read', 'cross/data').stdout, b'yes')
        finally:
            parent.chmod(0o700)

    def test_color_is_never_forced_into_output(self):
        self.config('color.ui', 'always')
        for args in [('diff',), ('show', 'HEAD', '--'), ('log', '-p'), ('status',)]:
            with self.subTest(args=args):
                raw = invoke(self.root, 'git', *args).stdout
                self.assertIn(b'\x1b[', raw)
                actual = self.guarded(*args).stdout
                self.assertTrue(actual)
                self.assertNotIn(b'\x1b[', actual)

    def test_administration_links(self):
        for name in ['.git/config', '.git/HEAD', '.git']:
            with self.subTest(name=name):
                real = self.place / 'saved'
                path = self.root / name
                path.rename(real)
                path.symlink_to(real)
                try:
                    self.guarded('status', refused=True)
                finally:
                    path.unlink()
                    real.rename(path)

    def test_revision_and_same_named_file(self):
        (self.root / 'HEAD').write_text('also a path')
        self.assertEqual(self.guarded('log', '--format=%H', 'HEAD', '--').stdout.strip(), self.head.encode())
