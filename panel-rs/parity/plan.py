"""Whole plans and the exact update.sealed digest. Never call a renderer."""
import hashlib
import json
import shlex
import sys
import time
import unittest

from updates import Fleet, installed, inventory, picture, write
import optional
import update


class Plans(Fleet):
    def setUp(self):
        super().setUp()
        self.project = str(self.project_root)
        self.manifest = write(self.project_root / optional.MANIFEST, {})
        write(self.project_root / '.agents/bootstrap.sh', '#!/bin/sh\ntouch "$HOME/ran"').chmod(0o755)
        write(self.project_root / '.agents/lib/update.py', 'raise SystemExit("project import")')
        self.addCleanup(lambda: self.assertFalse((self.home / 'ran').exists()))

    def plan(self, put=None, take=None, root=None):
        root = str(root or self.project_root)
        before = picture(root)
        expected = self.py.plan(root, put, take)
        actual = self.ask('/plan', root, put, take)
        self.assertEqual(picture(root), before)
        self.assertEqual(actual, json.dumps(expected))
        if root == self.project:
            kind = 'plan' if (put, take) == (None, None) else 'modules plan'
            self.assertEqual(self.control(listed=kind), self.py.listed(kind, root))
        return expected

    def test_digest_and_each_action(self):
        installed(self.project_root, {'doc': b'old', 'gone': b'old', 'rewritten': b'export'})
        (self.project_root / 'extra').unlink()
        write(self.project_root / 'rewritten', 'local')
        row = self.plan()
        self.assertEqual([len(items) for items in row['files'].values()], [1, 1, 1, 1])
        self.assertEqual(row['edited'], [])
        body = update.plan_update(self.project_root, row['release'])
        del body['plan_digest']
        sealed = update.sealed(dict(body, render=dict(clis=[], edited={})))
        self.assertEqual(row['plan'], sealed['plan_digest'])
        self.assertEqual(self.ask('/difference', self.project, 'rewritten'),
                         json.dumps(self.py.difference(self.project, 'rewritten')))
        write(self.project_root / 'doc', 'changed')
        self.assertNotEqual(row['plan'], self.plan()['plan'])
        self.journal('partial', 1, state='started')
        self.assertEqual(self.plan()['why'], 'plan')

    def test_plan_reader_excludes_other_projects_and_worktrees(self):
        self.other_paths('python3', lambda: self.assertIsNotNone(self.plan()['plan']))

    def test_release_export_excludes_other_projects_and_worktrees(self):
        bootstrap = self.root / '.agents/bootstrap.sh'
        def export():
            # A new tip each time so neither probe can reuse a previous export.
            write(bootstrap, bootstrap.read_text() + '\npython3 -I -B -S -c "pass"\n')
            self.tree()
            self.assertIsNotNone(json.loads(self.ask('/plan', self.project))['plan'])
        self.other_paths('python3', export)

    def test_unavailable_unknown_and_newer(self):
        self.assertEqual(self.ask('/plan', str(self.home)), 'null')
        self.assertEqual(self.plan(root=self.root)['why'], 'origin')
        self.assertEqual(self.plan(root=self.gone)['why'], 'folder')
        installed(self.project_root, dict(doc=b'future'))
        self.assertEqual(self.plan()['why'], 'ahead')
        write(self.root / '.git/shallow', '')
        self.assertTrue(self.plan()['unsure'])
        (self.project_root / inventory.INVENTORY).unlink()
        self.assertEqual(self.plan()['why'], 'record')

    def catalogue(self):
        core = dict(purpose='Read', paths=['reader'], commands=[], settings=[])
        view = dict(purpose='Show', paths=['view'], commands=['see'], settings=[], needs=['core'])
        pace = dict(purpose='Checks', paths=['.agents/lib/affected.py'], commands=[], settings=['checks'])
        modules = dict(core=core, view=view, pace=pace)
        catalogue = dict(format_version=1, modules=modules, on_by_default=[])
        installed(self.release, {name: b'main' for name in ['reader', 'view', '.agents/lib/affected.py', 'doc', 'extra']})
        installed(self.project_root, dict(doc=b'old', reader=b'main'))
        for folder in (self.release, self.project_root):
            write(folder / optional.CATALOGUE, catalogue)
        write(self.release / optional.MANIFEST, dict(commands=[dict(name='see', body_file='view')]))
        write(self.manifest, dict(modules=['core'], commands=[]))

    def test_modules_dependencies_commands_and_conflicts(self):
        self.catalogue()
        write(self.project_root / 'doc', 'local')
        self.plan()
        self.assertEqual(self.plan(put='view')['modules']['commands']['add'], ['see'])
        self.assertEqual(self.plan(take='core')['modules']['list'], 'none')
        self.assertEqual(self.plan(put='view', take='core')['modules']['list'], 'none')
        self.assertEqual(self.ask('/difference', self.project, 'doc'), json.dumps(self.py.difference(self.project, 'doc')))
        write(self.manifest, dict(modules=['core', 'view'], commands=[dict(name='see', body_file='view')]))
        self.assertEqual(self.plan(take='core')['modules']['leave'], ['core', 'view'])
        self.assertEqual(self.plan(put='')['modules']['come'], ['view'])
        for put, take in [('bad', None), ('core,core', None), ('core', 'core'), ('view', '--render')]:
            self.assertEqual(self.plan(put, take)['why'], 'plan')

    def test_needs_visible_and_notes(self):
        self.catalogue()
        checks = [dict(id=f'unit\u202e{i}', command=['{affected:cargo}']) for i in range(8)]
        write(self.manifest, dict(modules=['pace', 'core'], quality_checks=checks))
        row = self.plan(take='pace')
        self.assertEqual((row['why'], row['modules']['needs'][0]['more']), ('needs', 3))
        write(self.manifest, dict(target_clis=['claude-code']))
        write(self.project_root / '.harness/generated.json', dict(format_version=1, clis={'claude-code': {}}))
        self.assertTrue(self.plan()['notes'])

    def generated(self):
        self.cli = write(self.project_root / '.claude/settings.json', 'edited')
        write(self.project_root / '.harness/generated.json',
              dict(format_version=1, clis={'claude-code': {'.claude/settings.json': '0'*64}}))

    def result(self, row, age=0, names=None, **changes):
        body = update.plan_update(self.project_root, row['release'], modules=names)
        del body['plan_digest']
        edited = {'.claude/settings.json': hashlib.sha256(self.cli.read_bytes()).hexdigest()}
        render = dict(clis=['claude-code'], edited=edited)
        result = {**update.sealed(dict(body, render=render)), **changes}
        self.py.rendered[self.project] = (time.time()-age, result)
        self.control(rendered=result, age=age)

    def test_rendered_is_only_a_recent_result_for_this_state(self):
        self.generated()
        row = self.plan()
        self.assertEqual((row['plan'], row['edited'], row['clis']), (None, None, ['claude-code']))
        self.result(row, age=601)
        self.assertIsNone(self.plan()['plan'])
        self.result(row, plan_digest='a'*64)
        self.assertIsNone(self.plan()['plan'])
        self.result(row)
        self.assertEqual(self.plan()['edited'][0]['path'], '.claude/settings.json')
        write(self.project_root / 'doc', 'changed while waiting')
        self.assertIsNone(self.plan()['plan'])
        self.result(row)
        self.assertIsNotNone(self.plan()['plan'])
        self.control(changed=True)
        self.py.rendered.clear()
        self.assertIsNone(self.plan()['plan'])

    def after_helper(self, action):
        wrapper = ('#!/bin/sh\n' + shlex.quote(sys.executable) + ' "$@" || exit $?\n'
                   'case "$*" in *update.plan_update*) ' + action + ';; esac\n')
        write(self.home / 'python3', wrapper).chmod(0o755)

    def refused(self, changed):
        self.assertEqual((changed['why'], changed['plan'], changed['edited']), ('plan', None, None))
        self.assertIn('changed while planning', changed['said'])
        self.assertEqual(self.control(listed='plan'), [])

    def test_project_changes_during_the_read(self):
        self.assertIsNotNone(self.plan()['plan'])
        self.after_helper('echo changed >> ' + shlex.quote(str(self.project_root / 'doc')))
        self.refused(json.loads(self.ask('/plan', self.project)))

    def test_release_changes_during_the_read(self):
        previous = self.plan()['commit']
        write(self.root / 'other-name', 'different tip')
        self.tree()
        self.assertNotEqual(self.tip, previous)
        write(self.home / 'tree', previous)
        self.after_helper('echo ' + self.tip + ' > "$HOME/tree"')
        self.refused(json.loads(self.ask('/plan', self.project)))

    def test_revision_changes_during_the_read(self):
        self.assertIsNotNone(self.plan()['plan'])
        self.after_helper('touch "$HOME/ready"; while test ! -f "$HOME/resume"; do sleep 0.02; done')
        self.control(begin_plan=True)
        try:
            limit = time.monotonic() + 10
            while not (self.home / 'ready').exists():
                self.assertLess(time.monotonic(), limit)
                time.sleep(0.02)
            self.control(changed=True)
        finally:
            write(self.home / 'resume', '')
        self.refused(self.control(end_plan=True))

    def test_generated_file_changes_during_the_read(self):
        self.generated()
        row = self.plan()
        self.result(row)
        self.assertIsNotNone(self.plan()['plan'])
        self.after_helper('echo changed >> ' + shlex.quote(str(self.cli)))
        self.refused(json.loads(self.ask('/plan', self.project)))

    def test_new_release_with_identical_files_requires_a_new_render(self):
        self.generated()
        row = self.plan()
        self.result(row)
        self.assertIsNotNone(self.plan()['plan'])
        write(self.root / 'other-name', 'unrelated change')
        self.tree()
        result = json.loads(self.ask('/plan', self.project))
        self.assertNotEqual(row['commit'], result['commit'])
        self.assertIsNone(result['plan'])
        self.assertEqual(self.control(listed='plan'), [])

    def test_render_not_interchangeable_with_another_module_set(self):
        self.catalogue()
        self.generated()
        row = self.plan(put='view')
        self.result(row, names=['core', 'view'])
        self.assertIsNone(self.plan()['plan'])
        self.assertIsNone(self.plan(take='core')['plan'])
        self.assertIsNotNone(self.plan(put='view')['plan'])
        write(self.cli, 'unseen edit outside inventory')
        self.assertIsNone(json.loads(self.ask('/plan', self.project, 'view'))['plan'])


if __name__ == '__main__':
    unittest.main()
