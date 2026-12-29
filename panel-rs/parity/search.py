"""Search snapshots, progress, copies, links and limits without a socket."""
import json
import os
import unittest

from look import BINARY, Folders, panel_look, probe, project, repository, run, write


class SearchTests(Folders):
    def compare(self, name):
        before = self.kept.read_bytes() if self.kept.exists() else None
        name = str(name)
        expected = panel_look.search(name)
        self.assertEqual(probe('inspect', body={'search': name}), [200, expected])
        code, lines, error = run([BINARY, '--find', name, '--json'], self.home)
        self.assertEqual((code, error), (0, b''))
        self.assertEqual(panel_look.gathered(map(json.loads, lines.splitlines())), expected)
        self.assertEqual(self.kept.read_bytes() if self.kept.exists() else None, before)
        return expected, lines

    def test_request(self):
        for name in ['.', '   ', '\0', 'C:/x', 'x\udcff', '~other']:
            body = {'search': name}
            self.assertEqual(probe('inspect', body=body), list(self.page.answer(body)))
        for text in ['/', '~/gone']:
            self.compare(text)
        self.cli('--find', 'gone')
        self.cli('--find', '.', '--json')

    def test_skipped_and_closed(self):
        for name in ['.hidden', 'node_modules', 'target', 'venv', '__pycache__', 'Library', 'shop/inner']:
            project(self.home / name / 'skipped')
        (self.home / 'link').symlink_to(self.root)
        (self.home / 'loop').symlink_to(self.home)
        (self.home / 'bad/.agents').mkdir(parents=True)
        os.mkfifo(self.home / 'bad/.agents/agentic.json')
        write(self.home / 'bad2/.agents/agentic.json', '[]')
        project(self.home / 'bad2/hidden')
        result, _ = self.compare('~')
        self.assertEqual(len(result['closed']), 2)
        self.assertEqual([one['folder'] for one in result['found']], [str(self.root)])
        self.cli('--find', '.')

    def test_worktrees_marks_and_transitive_clones(self):
        for name, url in [('a', 'https://me:password@host/one.git'), ('b', 'https://host/one/'),
                          ('c', self.home / 'b'), ('d', 'file://' + str(self.home / 'c/.git'))]:
            repository(project(self.home / name), url)
        write(project(self.home / 'review') / '.harness/review-copy.json', json.dumps(str(self.root)))
        write(project(self.home / 'worktree') / '.git', 'gitdir: ../shop/.git/worktrees/x\n')
        expected, lines = self.compare(self.home)
        self.assertEqual(len(expected['copies']), 5)
        self.assertNotIn(b'password', lines)
        self.assertNotIn(b'host/one', lines)
        self.assertIn(b'"to": "found"', lines)
        self.assertIn(b'"last":', lines)
        self.cli('--find', '.')
        self.listed(self.home / 'b')
        expected, _ = self.compare(self.home)
        self.assertEqual([row['is'] for row in expected['found']], ['listed', 'project'])
        only, _ = self.compare(self.home / 'a')
        self.assertEqual(only['copies'][0]['of'], str(self.home / 'b'))

    def test_unlisted_descendant_and_links_on_path(self):
        parent = self.home / 'below'
        repo = repository(project(parent / 'deep/unlisted'), 'https://host/one')
        with self.planted(repo):
            code, lines, error = run([BINARY, '--find', str(parent), '--json'], self.home)
            answer = probe('inspect', body={'search': str(parent)})
        self.assertEqual((code, error), (0, b''))
        self.assertEqual(answer, [200, panel_look.search(str(parent))])
        self.assertEqual(json.loads(lines.splitlines()[-1]), answer[1])
        self.assertFalse((self.home / 'ran').exists())
        self.assertFalse((self.home / 'trace').exists())

    def test_hundred_projects(self):
        top = self.home / 'many'
        for n in range(101):
            project(top / f'{n:03}')
        result, _ = self.compare(top)
        self.assertEqual((len(result['found']), result['end'], result['seen']), (100, 'projects', 101))
        self.cli('--find', 'many')


if __name__ == '__main__':
    unittest.main()
