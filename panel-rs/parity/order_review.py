"""Regression cases for stop, confirmation and executable selection."""
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from act import Pipe, write
from reads import Fixture, ROOT, probe
from post import HOST
from seal_checks import SEAL
import supervision
import entry_checks
import order_checks
import optional_actions as fixtures


class Seals(Fixture):
    instrument = supervision.Supervisor.instrument

    def test_create_step_key_order_is_irrelevant_only_inside_seal(self):
        same, different, ordinary = self.instrument(SEAL + """
steps = [('step of ' + project, None), ('step of ' + project + '/copy', 'ask')]
ready.given = dict(steps)
before = confirm_once()
ready.given = dict(reversed(steps))
again = confirm_once()
ready.given[steps[0][0]] = 'different'
print(json.dumps([before == again, before != confirm_once(), digest(dict(steps)) != digest(dict(reversed(steps)))]))
""")
        self.assertTrue(same and different and ordinary)

    def test_git_must_agree_on_common_directory_and_top_level(self):
        self.assertEqual(self.instrument("""
root, admin = Path(project), Path(project).parent / 'admin'
(root / '.git').rename(admin)
(root / '.git').write_text('gitdir: ../admin')
def check(found, top):
    panel_git.repository = lambda _: found
    panel_git.run = lambda *_: os.fsencode(top) + bytes([10])
    try:
        repository(root)
        return 'accepted'
    except Refused as e:
        return str(e)
print(json.dumps([check((admin, False), root), check((admin, True), root),
                  check((root, False), root), check((admin, False), admin)]))
"""), ['accepted', 'layout', 'layout', 'layout'])

    def test_git_pointer_spelling_is_part_of_confirmation(self):
        self.assertEqual(self.instrument(SEAL + """
(root / '.git').rename(root.parent / 'admin')
marker = root / '.git'
marker.write_text('gitdir: ../admin')
first = confirm_once()
marker.write_text('gitdir: .././admin')
second = confirm_once()
print(json.dumps(len(first) == len(second) == 64 and first != second))
"""), True)

    def test_stop_checks_the_order_directory_itself(self):
        self.assertEqual(self.instrument("""
name = 'o-1700000000000-abcdef'
log = Path(project) / '.git/smff'
folder = log / 'orders' / name
folder.mkdir(parents=True)
(folder / 'order.json').write_text('{}')
request = dict(project=project, order=name, action='order-stop')
issued = dict(log=str(log), git=True, trees=[project])
roots = lambda: [project]
part = OrderActions(SimpleNamespace(known={project: (None, dict(git=True, log=str(log), worktrees=[project]))}), None)
original = identity
def identity(path):
    if Path(path) == folder:
        raise Refused('replaced')
    return original(path)
try:
    part.orders(project)
except Refused as e:
    print(json.dumps(str(e)))
else:
    print(json.dumps('unchecked'))
"""), 'replaced')

    def test_stop_does_not_take_ps_from_a_worktree_beyond_the_scan_limit(self):
        tree = self.home / 'later'
        self.git('worktree', 'add', '-q', '--orphan', '-b', 'later', str(tree))
        write(tree / 'bin/ps', '#!/bin/sh\nexit 1\n').chmod(0o755)
        self.assertEqual(self.instrument("""
request = dict(action='order-stop', project=project)
issued = dict(started=project)
panel_files.ENTRIES = 0
suspect = str(Path(project).parent / 'later/bin')
print(json.dumps(trusted_path(suspect + ':/usr/bin')))
"""), '/usr/bin')

    def test_refusals_explain_help_signature_record_and_path(self):
        def asset(name):
            raw = f'GET /{name}.js HTTP/1.1\r\nHost: {HOST}\r\n\r\n'
            status, body = probe('request', raw=raw, root=str(self.root), home=str(ROOT))
            self.assertEqual(status, 200)
            return body
        body = asset('text-act')
        for key, words in [('slow', ('--help',)), ('order.create-agree', ('firm', 'sign')),
                           ('order-record', ('incomplet',)), ('excluded', ('PATH', '{folder}'))]:
            with self.subTest(key=key):
                row = next((s for s in body.splitlines() if f"'act.why.{key}'" in s), '')
                self.assertIn("', '", row)
                for word in words:
                    self.assertIn(word, row)
        self.assertTrue('act.why.excluded' in asset('app'))


class Proof(Fixture):
    entry = entry_checks.Entry.entry

    def test_stop_leaves_pid_proof_to_python_and_pins_both_directories(self):
        self.entry("""
name = 'o-1700000000000-abcdef'
common = here / '.git'
folder = common / 'smff/orders' / name
folder.mkdir(parents=True)
args = SimpleNamespace(folder=str(here), stop=name)
expected.update(folder=[str(here), *directory_id(here)], stop=[str(common), *directory_id(common)],
                directory=directory_id(folder))
record = dict(result='running', pid=92, folder='.')
original_find = lambda *_: (folder, record)
class Unproven(Exception):
    pass
def no_signal(*_):
    raise AssertionError('sent a signal')
def unproven(*_):
    raise Unproven()
orders.os = SimpleNamespace(kill=no_signal)
orders._over = unproven
for missing in ('time', 'command', 'lock'):
    orders.runs = lambda r: missing != 'time'
    orders.follows = lambda p: missing != 'command'
    order_record.held = lambda f: missing != 'lock'
    try:
        orders._stop(args, no_signal)
    except Unproven:
        continue
    raise AssertionError('skipped the Python ownership check')
folder.rename(folder.with_name('before'))
folder.mkdir()
refused(lambda: order_record.find(common, name))
common.rename(here / 'old')
common.mkdir()
refused(lambda: orders._root(str(here)))
""")


class Orders(fixtures.Optional):
    slow = fixtures.Orders.slow
    wait_end = fixtures.Orders.wait_end
    gone = fixtures.Orders.gone
    planted = order_checks.Orders.planted
    front = order_checks.Orders.front

    def test_worktree_order(self):
        copy = self.home / 'work'
        self.git('worktree', 'add', '-q', '--orphan', '-b', 'side', str(copy))
        self.pipe = Pipe(self, self.root)
        self.refresh()
        data = self.order | dict(folder=str(copy))
        self.preview(data)
        self.wait_end(self.send(data)['result']['id'])
        self.assertEqual(json.loads(self.calls.read_text())['folder'], str(copy))

    def test_reordered_request_does_not_skip_second_yes(self):
        self.assertEqual(self.pipe.post(self.order)[0], 200)
        write(self.root / 'CLAUDE.md', 'changed')
        self.assertEqual(self.pipe.post(dict(reversed(list(self.order.items())))), [409, dict(why='changed')])

    def test_missing_and_non_git_projects_under_dotfiles(self):
        self.git('init', '-q', str(self.home))
        other = self.home / 'other'
        self.planted(other / 'bin')
        write(self.kept, dict(version=1, projects=[self.project, str(other)]))
        self.front(other / 'bin')
        for present in (True, False):
            with self.subTest(present=present):
                if not present:
                    other.rename(self.home / 'moved')
                self.wait_end(self.send(self.order)['result']['id'])
        self.assertEqual(len(self.calls.read_text().splitlines()), 2)

    def stop_order(self, name):
        self.send(dict(action='order-stop', project=self.project, order=name))
        self.assertEqual(self.wait_end(name)['result'], 'stopped')
        self.gone()

    def test_stop_with_linked_config_or_refs(self):
        for leaf in ('config', 'refs'):
            with self.subTest(leaf=leaf):
                name = self.slow()
                path = self.root / '.git' / leaf
                saved = self.home / ('external-' + leaf)
                path.rename(saved)
                path.symlink_to(saved)
                try:
                    self.assertEqual(self.pipe.post(self.order)[0], 409)
                    self.stop_order(name)
                finally:
                    path.unlink()
                    saved.rename(path)

    def test_stop_does_not_need_git_or_other_registrations(self):
        other = self.home / 'other'
        trees = other / '.git/worktrees'
        trees.mkdir(parents=True)
        for i in range(5001):
            (trees / str(i)).touch()
        name = self.slow()
        # Only the stopping panel sees the trap. The original order
        # can still ask its own Git which files changed when it ends.
        trap = self.home / 'stop-tools'
        self.front(trap)
        write(self.kept, dict(version=1, projects=[self.project, str(other)]))
        self.planted(trap, 'git')
        self.stop_order(name)

    def test_stop_does_not_need_an_intact_git_configuration(self):
        name = self.slow()
        write(self.root / '.git/config', '[malformed')
        self.pipe.get('/data')
        self.stop_order(name)

    def test_a_nested_project_does_not_inherit_the_owners_order(self):
        nested = self.root / 'subproject'
        write(nested / '.agents/agentic.json', {})
        write(self.kept, dict(version=1, projects=[self.project, str(nested)]))
        self.pipe.get('/data')
        name = self.slow()
        status, _ = self.pipe.post(dict(action='order-stop', project=str(nested), order=name))
        self.stop_order(name)
        self.assertEqual(status, 409)

    def test_stop_after_refresh_with_an_unreadable_title(self):
        name = self.slow()
        title = self.mine / name / 'text'
        title.unlink()
        title.mkdir()
        self.pipe.get('/data')
        self.stop_order(name)

    def test_torn_record_reports_the_problem(self):
        req = self.prior()
        path = self.mine / req['order'] / 'order.json'
        write(path, '{"pid":')
        for data in (req, dict(action='order-stop', project=self.project, order=req['order'])):
            with self.subTest(action=data['action']):
                self.assertEqual(self.pipe.post(data), [409, dict(why='order-record')])

    def test_cli_explains_the_excluded_path(self):
        self.planted(self.root / 'bin')
        (self.tools / 'claude').unlink()
        self.front(self.root / 'bin')
        code, reply = self.pipe.post(self.order)
        self.assertEqual(code, 409)
        self.assertEqual(reply['why'], 'cli')
        self.assertEqual(reply.get('excluded'), str(self.root / 'bin'))

    def test_explanation_names_the_excluded_interpreter_directory(self):
        wrapper = self.home / 'links'
        wrapper.mkdir()
        self.planted(self.root, 'only-runtime')
        (wrapper / 'only-runtime').symlink_to(self.root / 'only-runtime')
        tool = self.tools / 'claude'
        write(tool, '#!/usr/bin/env only-runtime\n' + tool.read_text().partition('\n')[2])
        self.front(wrapper)
        self.assertEqual(self.pipe.post(self.order), [409, dict(why='cli', excluded=str(wrapper))])

    def test_env_interpreter_in_a_project_never_runs(self):
        wrapper = self.home / 'wrapper'
        wrapper.mkdir()
        name = 'private-runtime'
        self.planted(self.root, name)
        (wrapper / name).symlink_to(self.root / name)
        (self.tools / name).symlink_to(sys.executable)
        tool = self.tools / 'claude'
        write(tool, '#!/usr/bin/env ' + name + '\n' + tool.read_text().partition('\n')[2])
        self.front(wrapper)
        with self.subTest(stage='page'):
            self.assertIn('read', self.pipe.get('/orders')['clis']['claude']['may'])
        with self.subTest(stage='preview'):
            self.wait_end(self.send(self.order)['result']['id'])
            self.assertNotIn(str(wrapper), json.loads(self.calls.read_text())['env']['PATH'].split(os.pathsep))

    def test_reaping_can_follow_the_end_record(self):
        write(self.calls, json.dumps(dict(pid=9999)))
        with patch.object(os, 'kill', side_effect=[None, ProcessLookupError()]):
            self.gone()


if __name__ == '__main__':
    unittest.main()
