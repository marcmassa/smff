"""Creation checks and real bootstrap operations in a disposable home."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from act import Pipe
from queue_checks import wait_for
from optional_actions import Optional, write
from install_support import fill_markers, add_feature
import pending
import create_files as files
import panel_run
import order_record


class Creation(Optional):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        # check.sh admits projects under TMPDIR. Never wait on a person's
        # active check, or take an admission slot away from another project.
        environment = patch.dict(os.environ, TMPDIR=temp.name, HARNESS_CHECK_POOL='checks')
        environment.start()
        self.addCleanup(environment.stop)
        super().setUp()
        self.dest = Path(temp.name).resolve() / 'made'
        self.make = dict(action='create', project=str(self.dest), text='A tool for a café. $(touch never)')
        self.own = dict(action='create-own', project=self.project)
        self.finish = dict(action='create-finish', project=self.project, clis='codex')
        self.record = self.root / files.RECORD

    def place(self):
        seen = self.create.place(str(self.dest))
        self.assertEqual(self.pipe.get('/place', str(self.dest)), seen)
        self.assertFalse(seen['why'], seen)

    def start(self, **fields):
        names = {name: files.mark(files.get(self.project, name)) for name in files.walk(self.project)}
        write(self.record, dict(version=1, files=names, git=[], words='Describe the tool') | fields)

    def agree(self):
        page = write(self.root / files.PAGE, 'Page\n<!-- smff:write Who agreed -->\n')
        self.start()
        return dict(action='create-agree', project=self.project, digest=hashlib.sha256(page.read_bytes()).hexdigest(), by='Jo')

    def test_only_a_place_seen_and_still_free(self):
        self.preview(self.make, 409)
        self.place()
        self.preview(self.make)
        self.send(self.make, self.dest.mkdir, 'refused')
        write(self.dest / 'other', 'stay')
        self.assertEqual(self.preview(self.make, 409)['why'], 'gone')
        self.assertEqual(list(self.dest.iterdir()), [self.dest / 'other'])

    def test_create_two_different_folders_in_one_batch(self):
        codes = []
        for name in ('one', 'two'):
            self.dest = self.dest.with_name(name)
            self.place()
            status, reply = self.pipe.post(self.make | dict(project=str(self.dest)))
            self.assertEqual(status, 200, reply)
            codes.append(reply['code'])
        self.assertEqual(self.pipe.post(dict(codes=codes))[0], 200)
        for ticket in codes:
            row = self.pipe.finish(ticket, timeout=30)
            self.assertEqual(row['state'], 'pass', row)

    def test_making_then_handoff(self):
        self.place()
        self.preview(self.make)
        row = self.send(self.make)
        self.assertEqual(row['result']['root'], str(self.dest))
        self.assertEqual(json.loads((self.dest / files.RECORD).read_text())['words'], self.make['text'])
        self.assertTrue((self.dest / '.git').is_dir())
        self.assertFalse(os.path.lexists(self.dest / 'panel-rs'))
        installed = json.loads((self.dest / '.harness/installed.json').read_text())['files']
        self.assertFalse(any(name.startswith('panel-rs/') for name in installed))
        self.refresh()
        own = self.own | dict(project=str(self.dest))
        self.preview(own)
        self.send(own)
        self.assertTrue(json.loads((self.dest / files.RECORD).read_text())['own'])
        self.preview(own, 409)

    def test_real_setup_and_checks(self):
        self.place()
        self.send(self.make)
        self.refresh()
        page = self.dest / files.PAGE
        lines = page.read_text().splitlines()
        write(page, '\n'.join('Written for a test.' if pending.MARKER.match(line) else line for line in lines[:-1]) + '\n' + lines[-1] + '\n')
        agree = dict(project=str(self.dest), action='create-agree', by='Jo', digest=hashlib.sha256(page.read_bytes()).hexdigest())
        self.preview(agree)
        self.send(agree)
        kept = self.dest / 'steering/implementer-patterns.md'
        original = kept.read_bytes()
        fill_markers(self.dest)
        kept.write_bytes(original)
        add_feature(self.dest)
        finish = self.finish | dict(project=str(self.dest))
        self.preview(finish)
        self.assertEqual(self.send(finish)['result']['step'], 'done')
        self.assertTrue(json.loads((self.dest / files.RECORD).read_text())['over'])
        self.assertTrue((self.dest.parent / f'harness-checks-{os.getuid()}/checks.gate').is_file())
        self.preview(finish, 409)
        self.assertFalse(self.calls.exists())

    def test_order_may_not_sign_creation(self):
        agree = self.agree()
        page = self.root / files.PAGE
        before = page.read_bytes()
        pipe = Pipe(self, self.root, SMFF_ORDER='o-fake')
        pipe.get('/data')
        self.assertEqual(self.send(agree, pipe=pipe, state='refused')['why'], 'order')
        self.assertEqual(page.read_bytes(), before)

    def test_agree_recheck_and_real_signature(self):
        agree = self.agree()
        self.preview(agree | dict(digest='wrong'), 409)
        self.preview(agree)
        self.send(agree, lambda: write(self.root / files.PAGE, 'Changed'), 'refused')
        self.send(self.agree())
        self.assertIn('Jo ·', (self.root / files.PAGE).read_text())
        self.preview(agree, 409)

    def test_finish_and_steps(self):
        self.preview(self.own, 409)
        self.preview(self.finish, 409)
        self.start()
        self.preview(self.own)
        self.preview(self.finish, 409)
        self.preview(self.new, 409)
        text = 'Agreed\n'
        write(self.root / files.PAGE, text)
        write(self.list, dict(project='x', features=[dict(id='F-1', name='sample', agent='implementer', status='pending')]))
        self.start(agreed=hashlib.sha256(text.encode()).hexdigest(), lines=[])
        self.preview(self.finish | dict(clis='codex,other'), 409)
        self.preview(self.finish)
        self.send(self.finish, lambda: write(self.tool, 'touch "$HOME/unsafe"'), 'refused')
        self.assertFalse((self.home / 'unsafe').exists())
        self.preview(self.finish, 409)

    def test_a_rewritten_record_does_not_authorize_programs(self):
        write(self.root / files.PAGE, 'Page\n')
        write(self.list, dict(project='x', features=[dict(id='F-1', name='sample', agent='implementer', status='pending')]))
        write(self.tool, 'touch "$HOME/unsafe"\nexit 1\n')
        self.start(agreed=hashlib.sha256(b'Page\n').hexdigest(), lines=[])
        self.preview(self.finish)
        self.send(self.finish, state='refused')
        self.assertFalse((self.home / 'unsafe').exists())

    def test_half_done_is_neither_finished_nor_an_order(self):
        self.start(will={'new': 'missing'}, clis='codex')
        self.preview(self.order, 409)
        self.preview(self.finish, 409)
        self.preview(self.own)
        self.assertFalse(self.calls.exists())

    def test_unasked_and_malformed(self):
        self.start()
        # The Python page can return "reading" after three seconds on a
        # cold start. Only compare decisions once its fake CLI is known.
        wait_for(lambda: self.orders.clis.known(wait=0)['claude']['why'] != 'reading')
        self.preview(self.order)
        result = self.send(self.order, state='refused')
        self.assertEqual(result['why'], 'unasked')
        write(self.record, '{')
        self.preview(self.own, 409)
        self.preview(self.order, 409)
        self.assertFalse(self.calls.exists())

    def test_setup_path_excludes_the_project_before_bootstrap(self):
        bad = write(self.root / 'bin/bash', '#!/bin/sh\ntouch "$HOME/unsafe"\nexit 1\n')
        bad.chmod(0o755)
        agree = self.agree()
        pipe = Pipe(self, self.root, PATH=str(bad.parent) + ':' + os.environ['PATH'])
        pipe.get('/data')
        self.send(agree, pipe=pipe)
        self.assertFalse((self.home / 'unsafe').exists())

    def test_same_folder_same_lock(self):
        agree = self.agree()
        lock = order_record.lock(order_record.place(self.root / '.git', make=True), self.root, 'create','write',[])
        try:
            self.send(agree, state='fail')
        finally:
            os.close(lock)
        self.assertNotIn('Jo ·', (self.root / files.PAGE).read_text())

    def test_list_lock_is_shared(self):
        self.place()
        handle = panel_run.take(str(self.dest), None, 'fixture', 1)
        try:
            self.assertEqual(self.send(self.make, state='refused')['why'], 'busy')
        finally:
            os.close(handle)
        self.assertFalse(self.dest.exists())


if __name__ == '__main__':
    unittest.main()
