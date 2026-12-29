"""The same local Git layouts for both action tables. No remotes or commits."""
import os
import unittest

from act import Base, Pipe, write
import optional_actions as fixtures


class Layouts(Base):
    def exercise(self):
        start = self.startable()
        self.git('add', 'feature_list.json')
        self.pipe.get('/data')
        self.decisions.projects.data()
        self.assertEqual(self.match(start)[0], 200)
        code = self.pipe.post(start)[1]['code']
        # A refresh replaces the per-worktree index, even with no edits.
        index = self.root / os.fsdecode(self.git('rev-parse', '--git-path', 'index'))
        write(index.with_suffix('.copy'), index.read_bytes()).replace(index)
        self.assertEqual(self.pipe.post(dict(codes=[code]))[0], 200)
        self.assertEqual(self.pipe.finish(code)['state'], 'pass')

    def test_nested(self):
        (self.root / '.git').rename(self.home / '.git')
        self.exercise()

    def test_hooks_directory_link(self):
        hooks = self.root / '.git/hooks'
        hooks.rename(self.home / 'elsewhere')
        hooks.symlink_to(self.home / 'elsewhere')
        self.exercise()
        start = dict(project=self.project, action='start', feature='F-1')
        code = self.pipe.post(start)[1]['code']
        write(hooks / 'post-checkout', 'different')
        self.pipe.post(dict(codes=[code]))
        self.assertEqual(self.pipe.finish(code)['why'], 'changed')

    def test_submodule(self):
        self.apart(self.home / 'super/.git/modules/shop', True)
        self.exercise()

    def test_separate(self):
        self.apart(self.home / 'metadata')
        self.exercise()

    def test_bare_owner(self):
        self.bare()
        self.exercise()

    def apart(self, dest, submodule=False):
        dest.parent.mkdir(parents=True, exist_ok=True)
        (self.root / '.git').rename(dest)
        write(self.root / '.git', 'gitdir: ' + os.path.relpath(dest, self.root) + '\n')
        if submodule:
            self.git('config', 'core.worktree', os.path.relpath(self.root, dest))

    def bare(self):
        common = self.home / 'shared.git'
        self.git('init', '-q', '--bare', str(common))
        temp = self.home / 'original'
        self.root.rename(temp)
        self.root.mkdir()
        self.git('-C', str(common), 'worktree', 'add', '-q', '--orphan', '-b', 'side', self.project)
        for file in temp.iterdir():
            if file.name != '.git':
                file.rename(self.root / file.name)


class Orders(fixtures.Optional):
    wait_end = fixtures.Orders.wait_end

    def exercise(self):
        self.mine = self.root / os.fsdecode(self.git('rev-parse', '--git-common-dir')) / 'smff/orders'
        # Do not reuse the previous log or worktree list across layouts.
        self.pipe = Pipe(self, self.root)
        self.refresh()
        self.preview(self.order)
        self.wait_end(self.send(self.order)['result']['id'])
        self.assertEqual(self.calls.read_text().count('"name": "claude"'), 1)

    def test_separate(self):
        Layouts.apart(self, self.home / 'metadata')
        self.exercise()

    def test_submodule(self):
        Layouts.apart(self, self.home / 'super/.git/modules/shop', True)
        self.exercise()

    def test_bare_owner(self):
        Layouts.bare(self)
        self.exercise()


if __name__ == '__main__':
    unittest.main()
