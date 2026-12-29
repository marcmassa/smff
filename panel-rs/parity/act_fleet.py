"""Issue names from the real fleet reads, using an invented local release."""
import unittest
from pathlib import Path
from act import compare, Pipe
from plan import Plans, installed, write
import panel_actions
import panel_git


class FleetActions(Plans):
    def setUp(self):
        panel_git._RUNNING['stopped'] = False
        super().setUp()
        # A tree ref is enough for the pinned Git too. No commits or remotes.
        write(self.root / '.git/refs/heads/main', self.tip + '\n')
        self.pipe = Pipe(self, self.root)
        self.actions = panel_actions.Actions(self.py.listed, self.py.check, self.py.ended)

    def match(self, action, **data):
        return compare(self, self.pipe, self.actions, dict(action=action, project=self.project, **data))

    def get(self, path, *args):
        rust = self.pipe.get('/' + path, self.project, *args)
        py = getattr(self.py, path)(self.project, *args)
        self.assertEqual(rust, py)
        return rust

    def run_fixed(self, action, **data):
        # Both panels see the same installation immediately before launch.
        status, expected = self.match(action, **data)
        self.assertEqual(status, 200, expected)
        status, preview = self.pipe.post(dict(action=action, project=self.project, **data))
        self.assertEqual(status, 200, preview)
        code = preview['code']
        self.assertEqual(self.pipe.post(dict(codes=[code]))[0], 200)
        result = self.pipe.finish(code, timeout=25)
        self.assertEqual(result['command'], expected['command'])
        self.assertEqual(result['state'], 'pass', result)
        return result['result']

    def test_apply_and_undo(self):
        self.catalogue()
        write(self.project_root / '.agents/bootstrap.sh', '#!/bin/sh\ntest "$1" = version\n').chmod(0o755)
        for add in (False, True):
            row = self.get('plan', 'view') if add else self.get('plan')
            args = dict(release=row['release'])
            if add:
                args['modules'] = row['modules']['list']
            rendered = self.run_fixed('modules-plan' if add else 'plan', **args)
            self.assertEqual(rendered['plan_digest'], row['plan'])
            self.run_fixed('modules' if add else 'update', plan=row['plan'], **args)
            self.assertEqual((self.project_root / 'doc').read_bytes(), b'main')
            last = self.get('update')['last']
            self.run_fixed('undo', update=last['id'], through=last['through'])
            self.assertEqual((self.project_root / 'doc').read_bytes(), b'old')

    def test_keep_and_take(self):
        installed(self.project_root, {'doc': b'old', 'rewritten': b'old'})
        for name in ('doc', 'rewritten'):
            write(self.project_root / name, 'local')
        self.get('update')
        self.run_fixed('keep', file='doc')
        row = self.get('update')
        diff = self.get('difference', 'rewritten')
        self.run_fixed('take', file='rewritten', current=diff['current'], release=row['release'])
        self.assertEqual((self.project_root / 'doc').read_text(), 'local')
        self.assertEqual((self.project_root / 'rewritten').read_text(), 'export')

    def test_plans_and_apply(self):
        self.catalogue()
        one = self.get('plan')
        self.assertIsNone(one['why'])
        release = one['release']
        self.assertEqual(self.match('plan', release=release)[0], 200)
        self.assertEqual(self.match('update', release=release, plan=one['plan'])[0], 200)
        self.match('update', release=release, plan='bad')
        self.match('plan', release='/tmp/not-issued')
        modules = self.get('plan', 'view')
        data = dict(release=release, modules=modules['modules']['list'])
        self.assertEqual(self.match('modules-plan', **data)[0], 200)
        self.assertEqual(self.match('modules', plan=modules['plan'], **data)[0], 200)
        self.get('plan', None, 'core')
        self.assertEqual(self.match('modules-plan', **data)[1]['why'], 'other')

    def test_render_inputs_reconfirmed(self):
        one = self.get('plan')
        data = dict(project=self.project, action='plan', release=one['release'])
        self.assertEqual(self.pipe.post(data)[0], 200)
        write(self.project_root / 'doc', 'different')
        self.assertEqual(self.pipe.post(data), [409, dict(why='changed')])

    def test_take_needs_the_current_digest_even_for_first_confirmation(self):
        installed(self.project_root, {'doc': b'old'})
        path = write(self.project_root / 'doc', 'first')
        row = self.get('update')
        diff = self.get('difference', 'doc')
        write(path, 'second')
        data = dict(project=self.project, action='take', release=row['release'], file='doc', current=diff['current'])
        self.assertEqual(self.pipe.post(data), [409, dict(why='changed')])

    def test_release_seal_before_preview(self):
        row = self.get('plan')
        write(Path(row['release']).parent / 'seal', '0' * 64)
        data = dict(project=self.project, action='plan', release=row['release'])
        self.assertEqual(self.pipe.post(data), [409, dict(why='release')])

    def test_names_from_both_inventories(self):
        installed(self.project_root, {'ours': b'old'})
        row = self.get('plan')
        data = dict(project=self.project, action='plan', release=row['release'])
        for name in ('ours', 'extra'):
            with self.subTest(name=name):
                self.assertEqual(self.pipe.post(data)[0], 200)
                write(self.project_root / name, 'unseen')
                self.assertEqual(self.pipe.post(data), [409, dict(why='changed')])

    def test_conflict_and_undo(self):
        installed(self.project_root, {'doc': b'old', 'gone': b'old', 'rewritten': b'export'})
        write(self.project_root / 'rewritten', 'local')
        self.journal('undo-id', 7)
        row = self.get('update')
        last = row['last']
        self.assertEqual(self.match('undo', update=last['id'], through=last['through'])[0], 200)
        self.assertEqual(self.match('keep', file='rewritten')[0], 200)
        self.match('keep', file='../doc')
        diff = self.get('difference', 'rewritten')
        self.assertEqual(self.match('take', file='rewritten', current=diff['current'], release=row['release'])[0], 200)
        self.match('take', file='rewritten', current='wrong', release=row['release'])


if __name__ == '__main__':
    unittest.main(defaultTest=['FleetActions.' + name for name in vars(FleetActions) if name.startswith('test_')])
