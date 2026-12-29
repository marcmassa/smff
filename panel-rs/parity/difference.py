"""Compare the two sides and all fields, including hashes, on a single panel."""
import json
import os
import shlex
import unittest

from updates import Fleet, installed, write


class Difference(Fleet):
    def setUp(self):
        super().setUp()
        self.project = str(self.project_root)
        self.file = self.project_root / 'dir/doc'
        installed(self.release, {'dir/doc': b'main\n', 'new': b'shipped', 'bad': b'\x00'})
        installed(self.project_root, {'dir/doc': b'old', 'gone': b'old'})
        write(self.file, 'edited')
        write(self.project_root / 'gone', 'mine')
        write(self.project_root / 'bad', 'mine')
        write(self.project_root / 'new', 'mine')
        write(self.home / '.gitconfig', '[diff]\n algorithm = histogram\n')
        os.environ.update(GIT_DIFF_OPTS='-u0', GIT_EXTERNAL_DIFF='false')

    def listed(self):
        self.assertEqual(self.ask('/update', self.project), json.dumps(self.py.update(self.project)))

    def diff(self, name='dir/doc'):
        expected = self.py.difference(self.project, name)
        actual = self.ask('/difference', self.project, name)
        self.assertEqual(actual, json.dumps(expected))
        return expected

    def test_text_sides_binary_and_limit(self):
        self.listed()
        self.assertFalse(self.diff('gone')['smff'])
        self.assertEqual(self.diff('bad')['kind'], 'binary')
        (self.project_root / 'new').unlink()
        self.assertEqual(self.diff('new')['current'], 'absent')
        for data in (b'main\n', b'caf\xe9\r\n', 'a\u202eb\x1b\u3164\t\n', b'b\0', b'x'*200001, b'x'*200000,
                     '\u202e'*66666):
            write(self.file, data)
            row = self.diff()
        self.assertTrue(row['cut'])
        os.truncate(self.file, 20_000_001)
        row = json.loads(self.ask('/difference', self.project, 'dir/doc'))
        self.assertEqual((row['kind'], row['current']), ('large', None))

    def test_after_listing(self):
        self.listed()
        self.file.unlink()
        for make in (os.mkfifo, os.mkdir, lambda p: p.symlink_to(write(self.home / 'secret', 'outside'))):
            make(self.file)
            self.assertEqual(self.diff()['kind'], 'blocked')
            self.file.rmdir() if self.file.is_dir() else self.file.unlink()
        self.file.parent.rename(self.home / 'dir')
        write(self.home / 'dir/doc', 'outside')
        self.file.parent.symlink_to(self.home / 'dir')
        self.assertEqual(self.diff()['kind'], 'blocked')

    def test_git_outside_other_projects_and_worktrees(self):
        def compare():
            self.listed()
            self.assertEqual(self.diff()['kind'], 'text')
        self.other_paths('git', compare)

    def test_permission_error_is_not_a_link(self):
        self.listed()
        self.assertIsNotNone(self.diff()['current'])
        self.file.chmod(0)
        self.addCleanup(self.file.chmod, 0o600)
        if os.access(self.file, os.R_OK):
            self.skipTest('this user can read files without permission')
        with self.assertRaises(ValueError) as error:
            self.py.difference(self.project, 'dir/doc')
        self.assertEqual(json.loads(self.ask('/difference', self.project, 'dir/doc')), {'why': str(error.exception)})
        self.assertEqual(self.control(listed='current'), [])

    def test_only_issued_paths_of_this_release(self):
        self.assertEqual(self.ask('/difference', self.project, 'dir/doc'), 'null')
        self.listed()
        for name in ('../secret', '/etc/passwd', 'unlisted', '', None):
            self.assertEqual(self.ask('/difference', self.project, name), 'null')
        self.assertEqual(self.ask('/difference', str(self.root), 'dir/doc'), 'null')
        write(self.root / 'doc', 'different tip')
        self.tree()
        with self.assertRaisesRegex(ValueError, 'moved'):
            self.py.difference(self.project, 'dir/doc')
        self.assertEqual(self.ask('/difference', self.project, 'dir/doc'), '{"why": "moved"}')

    def test_changed_during_comparison_and_git_failure(self):
        self.listed()
        git = self.home / 'git'
        script = git.read_text()
        for extra in ('echo changed > ' + shlex.quote(str(self.file)), 'exit 2'):
            write(git, script.replace('case "$*" in', 'case "$*" in\n *--no-index*) ' + extra + ' ;;'))
            row = json.loads(self.ask('/difference', self.project, 'dir/doc'))
            if extra.startswith('echo'):
                self.assertEqual(row, {'why': 'the file changed while it was read'})
            else:
                self.assertIn('git diff', row['why'])


if __name__ == '__main__':
    unittest.main()
