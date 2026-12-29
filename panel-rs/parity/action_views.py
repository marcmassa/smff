"""Only synthetic local answers and locked peer records. No actions run."""
import fcntl
import json
import os
from types import SimpleNamespace
import unittest

from places import Reader, write
from reads import ROOT, panel, probe
from post import HOST, TOKEN
import panel_actions
import panel_files
import panel_run


class Actions(Reader):
    def setUp(self):
        super().setUp()
        self.actions = panel_actions.Actions(None, None, None)
        self.turns = self.kept.parent / 'turns'
        self.local = []

    def summary(self, code, **changes):
        return dict(id=code, action='verify', project=str(self.root), feature=None, state='running',
                    why=None, since=123, seconds=None, pid=456, open=[]) | changes

    def turn(self, code, lock=True, **changes):
        running = self.summary(code, **changes) | {'what': 'private-fingerprint'}
        file = write(self.turns / code, json.dumps(dict(running=running, ended={})))
        if lock:
            fd = os.open(file, os.O_RDWR)
            self.addCleanup(os.close, fd)
            fcntl.flock(fd, fcntl.LOCK_EX)
        return file

    def own(self, code, output, **changes):
        said = self.summary(code, **changes)
        words = ['bash', '/a b/bootstrap.sh', 'approve', 'private word', "a'\u202e"]
        self.local.append(dict(said=said, command=words, output=output))
        if output is not None:
            data = output.encode()
            kept = panel_actions.OUTPUT
            output = (panel_run.CUT if len(data) > kept else '') + data[-kept:].decode('utf-8', 'replace')
            output = panel_files.visible(output, True)
        self.actions.asked[code] = SimpleNamespace(said=said, ready=SimpleNamespace(command=words), output=output)

    def compare(self, *codes):
        expected = self.actions.told()
        queries = [('/action', code) for code in codes]
        _, data, *details = self.ask(dict(root=str(self.root), samples=self.local),
                                     ('/data',), *queries)
        self.assertEqual(data['actions'], expected)
        for marker in ('private word', 'private output', 'private-fingerprint'):
            self.assertNotIn(marker, json.dumps(data['actions']))
        for code, one in zip(codes, details):
            self.assertEqual(one, self.actions.one(code), code)
        return details

    def test_parallel_data_shares_one_complete_read(self):
        self.turn('active')
        batch = dict(root='', parallel_data=True)
        for replies in self.ask(batch, batch):
            self.assertEqual(len(replies), 12)
            self.assertEqual([r.get('actions_why') for r in replies], [None] * 12)
            self.assertTrue(all(r['actions'] == [self.summary('active')] for r in replies))

    def test_linked_config_is_shared(self):
        self.turn('live')
        other = self.home / 'myconfig'
        self.kept.parent.rename(other)
        self.kept.parent.symlink_to(other)
        self.assertEqual(self.compare('live')[0]['pid'], 456)

    def test_no_actions_resource(self):
        for token in ('wrong', TOKEN):
            raw = f'GET /actions HTTP/1.1\r\nHost: {HOST}\r\n{panel.SECRET}: {token}\r\n\r\n'
            self.assertEqual(probe('request', raw=raw, root=str(self.root), home=str(ROOT)), [404, ''])

    def test_incomplete_notice_is_in_the_served_page(self):
        raw = f'GET /app.js HTTP/1.1\r\nHost: {HOST}\r\n\r\n'
        status, js = probe('request', raw=raw, root=str(self.root), home=str(ROOT))
        self.assertEqual(status, 200)
        self.assertIn('actions_why', js)
        self.assertIn('Some running actions may be missing', js)
        self.assertIn('Podrían faltar', js)

    def test_action_refusals_in_both_languages(self):
        raw = f'GET /text-act.js HTTP/1.1\r\nHost: {HOST}\r\n\r\n'
        status, js = probe('request', raw=raw, root=str(self.root), home=str(ROOT))
        self.assertEqual(status, 200)
        for key in ('slow', 'inputs', 'system', 'damaged'):
            [line] = [s for s in js.splitlines() if f"'act.why.{key}'" in s]
            self.assertIn("', '", line)
            self.assertNotIn('terminal', line)
            self.assertNotIn('plan', line)
        self.assertIn('close all panels', js.lower())
        self.assertIn('cierra todos los paneles', js.lower())

    def test_turn_cannot_have_a_second_hard_link(self):
        file = self.turn('alias')
        os.link(file, self.home / 'also-locked')
        [data] = self.ask(('/data',))
        self.assertEqual(data['actions'], [])
        self.assertEqual(data.get('actions_why'), 'incomplete')

    def test_just_one_link_is_uncertain(self):
        file = self.turn('elsewhere')
        outside = self.home / 'outside'
        file.rename(outside)
        file.symlink_to(outside)
        [data] = self.ask(('/data',))
        self.assertEqual(data['actions'], [])
        self.assertEqual(data.get('actions_why'), 'incomplete')

    def test_nonfinite_locked_turn_leaves_other_rows_visible(self):
        self.turn('good')
        self.turn('bad', since=float('nan'))
        [data] = self.ask(('/data',))
        json.dumps(data, allow_nan=False)
        self.assertEqual(data['actions'], [self.summary('good')])
        self.assertEqual(data.get('actions_why'), 'incomplete')

    def test_locked_only_and_no_settlement(self):
        stale = self.turn('stale', lock=False)
        before = stale.read_bytes(), stale.stat().st_mtime_ns
        _, missing = self.ask(('/data',), ('/action', 'stale'))
        self.assertIsNone(missing)
        self.assertEqual((stale.read_bytes(), stale.stat().st_mtime_ns), before)
        # Python settles unlocked turns. Only give it locked files.
        stale.unlink()
        live = self.turn('live')
        before = live.read_bytes(), live.stat().st_mtime_ns
        one, *other = self.compare('live', '', None, 'missing')
        self.assertEqual((live.read_bytes(), live.stat().st_mtime_ns), before)
        self.assertIsNone(one['command'])
        self.assertIsNone(one['output'])
        self.assertIsNone(one['result'])
        self.assertEqual(other, [None] * 3)

    def test_local_and_other_panels(self):
        self.own('waiting', None, state='waiting', since=None, pid=None)
        self.own('same', None, pid=888)
        self.own('completed', 'private output\n', state='pass', seconds=1.5, action='start', recorded=True)
        for code in ('same', 'completed', 'other'):
            self.turn(code)
        rows = self.compare('same', 'completed', 'other', 'waiting')
        self.assertEqual(rows[0]['pid'], 888)
        self.assertIsNone(rows[2]['command'])

    def test_detail_visibility_last_object_and_byte_tail(self):
        self.own('success', 'private output\x01\n' + json.dumps({'a\u202e': ['b\u200b', {'x': 'y'}]}) + '\n\n',
                 action='approve', recorded='tasks', state='pass')
        self.own('cut', 'x' + '界' * 70000, state='limit')
        self.own('list', '{"x":1}\n[1]', state='fail')
        self.own('lost', '{"a":1}\ncut', state='lost')
        rows = self.compare('success', 'cut', 'list', 'lost')
        self.assertTrue(rows[1]['output'].startswith('[...]\n\ufffd'))
        self.assertIsNone(rows[2]['result'])
        self.assertIsNone(rows[3]['result'])

    def test_untrusted_files_cannot_disclose_details(self):
        self.turn('ok')
        self.turn('malicious', command='secret', output='secret', result='secret', unexpected='secret')
        large = self.turn('large')
        large.write_text(json.dumps(dict(running=self.summary('large'), ended={})) + ' ' * panel_run.LARGEST)
        (self.turns / 'redirect').symlink_to(self.home / 'outside')
        os.mkfifo(self.turns / 'pipe')
        write(self.home / 'outside', 'secret')
        data, one, too_big = self.ask(('/data',), ('/action', 'malicious'), ('/action', 'large'))
        self.assertEqual({row['id'] for row in data['actions']}, {'ok', 'malicious'})
        self.assertTrue(data['actions_why'])
        self.assertNotIn('secret', str((data, one)))
        self.assertIsNone(one['command'])
        self.assertTrue(too_big['why'])

    def test_bad_field_cannot_carry_private_details(self):
        self.turn('bad', open=[dict(what='unknown', command='secret')])
        self.turn('live')
        data, = self.ask(('/data',))
        self.assertNotIn('secret', str(data['actions']))
        self.assertIn('live', str(data['actions']))
        self.assertTrue(data['actions_why'])

    def test_a_torn_locked_record_is_uncertain(self):
        self.turn('good')
        torn = self.turn('torn')
        torn.write_bytes(b'{"running":')
        data, = self.ask(('/data',))
        self.assertEqual([x['id'] for x in data['actions']], ['good'])
        self.assertTrue(data['actions_why'])
        self.assertEqual(torn.read_bytes(), b'{"running":')

    def test_linked_directory_is_uncertain(self):
        self.turn('outside')
        actual = self.home / 'other'
        self.turns.rename(actual)
        self.turns.symlink_to(actual)
        [data] = self.ask(('/data',))
        self.assertTrue(data['actions_why'])
        self.assertNotIn('outside', str(data['actions']))

    def test_secret_on_every_new_address(self):
        self.turn('live')
        for path in ['/place?folder=x', '/create', '/data', '/action?id=live']:
            for token in [None, 'wrong', TOKEN]:
                with self.subTest(path=path, token=token):
                    secret = '' if token is None else f'{panel.SECRET}: {token}\r\n'
                    raw = f'GET {path} HTTP/1.1\r\nHost: {HOST}\r\n{secret}\r\n'
                    code, text = probe('request', raw=raw, root=str(self.root), home=str(ROOT))
                    self.assertEqual(code, 200 if token == TOKEN else 403)
                    if code == 403:
                        self.assertEqual(text, '')
        raw = f'GET /action?id=unknown HTTP/1.1\r\nHost: {HOST}\r\n{panel.SECRET}: {TOKEN}\r\n\r\n'
        self.assertEqual(probe('request', raw=raw, root=str(self.root), home=str(ROOT)), [404, ''])


if __name__ == '__main__':
    unittest.main()
