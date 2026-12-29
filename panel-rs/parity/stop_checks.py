"""Stop a known order without depending on other projects or the CLI."""
import json
import os
from pathlib import Path
import unittest

from act import Pipe, write
from reads import Fixture, panel_files
from seal_checks import SEAL
import entry_checks
import optional_actions as fixtures
import order_review
import supervision


class Reader(Fixture):
    instrument = supervision.Supervisor.instrument
    entry = entry_checks.Entry.entry

    def test_stop_seals_the_library_alone(self):
        self.assertEqual(self.instrument(SEAL + """
ready.action = 'order-stop'
lib = Path(BUILD) / '.agents/lib'
lib.mkdir(parents=True)
ready.folder = BUILD
ready.project = BUILD
first = confirm_once()
(lib.parent / 'notes').write_text('in progress')
second = confirm_once()
(lib / 'orders.py').write_text('changed')
third = confirm_once()
ready.folder = project
fourth = confirm_once()
tool.write_text('also in progress')
print(json.dumps([len(first), first == second, second != third, fourth == confirm_once()]))
"""), [64, True, True, True])

    def test_denied_ancestor_during_path_checks(self):
        # Python 3.13 raises where 3.14+ returns False.
        self.assertEqual(self.instrument("""
root = Path(project)
denied = root.parent / 'closed'
def is_dir(path):
    if path == denied:
        raise PermissionError(path)
    return os.path.isdir(path)
Path.is_dir = is_dir
def check(folder, tool):
    try:
        return outside_guard({folder})(tool)
    except PermissionError:
        return 'raised'
print(json.dumps([check(denied, '/usr/bin/ps'), check(root, denied / 'tools/ps'), check(root, root / 'ps')]))
"""), [True, True, False])

    def test_interpreter_checks_before_help(self):
        self.assertEqual(self.instrument("""
root, tools = Path(project), Path(project).parent / 'tools'
tools.mkdir()
safe = outside_guard({root})
for name in ('--unknown', 'rt'):
    (tools / name).touch(mode=0o755)
program = tools / 'fake'
def result(line):
    program.write_text('#!' + line + chr(10))
    try:
        cli_path(str(program), str(tools), safe)
    except ValueError:
        return 'refused'
    return 'accepted'
print(json.dumps([result(line) for line in [
    str(root / 'rt'), '/usr/bin/env ' + str(root / 'rt'), '/usr/bin/env --unknown rt', '/bin/sh']]))
"""), ['refused', 'refused', 'refused', 'accepted'])

    def test_first_line_and_filtered_path_still_select_the_checked_program(self):
        self.assertEqual(self.instrument("""
root = Path(project)
tools = root.parent / 'tools'
tools.mkdir()
program = tools / 'claude'
def change():
    program.write_text('#!/bin/sh' + chr(10) + 'exit 1' + chr(10))
    program.chmod(0o755)
change()
issued = dict(path=str(tools))
request = dict(project=project, folder=project, action='order', cli='claude')
part = OrderActions(SimpleNamespace(), None)
part.orders = lambda _: []
part.safe = outside_guard({root})
verify_folder = lambda *_: None
def unexpected_help(*args):
    raise AssertionError('would have asked an unchecked program for help')
panel_orders.Part.check = unexpected_help
original = cli_path
def check(swap):
    global outside, cli_path
    outside = str(tools)
    def first(*args):
        path = original(*args)
        if swap:
            program.unlink()
            change()
            return path
        return os.devnull
    cli_path = first
    try:
        return part.check('order', request)
    except Refused as e:
        return str(e)
print(json.dumps([check(True), check(False)]))
"""), ['changed', 'cli'])

    def test_entry_pins_stop_folder_even_with_the_right_common_directory(self):
        self.entry("""
common = here / '.git'
expected.update(folder=[str(here), *directory_id(here)], stop=[str(common), *directory_id(common)])
orders._root(str(here))
expected['folder'][-1] += 1
refused(lambda: orders._root(str(here)))
""")

    def test_stop_needs_both_worktree_links_and_the_known_log(self):
        self.assertEqual(self.instrument("""
root = Path(project)
common, copy = root / '.git', root.parent / 'copy'
admin = common / 'worktrees/side'
admin.mkdir(parents=True)
copy.mkdir()
marker = copy / '.git'
marker.write_text('gitdir: ' + str(admin))
request = dict(project=str(copy), action='order-stop', order='o-1700000000000-abcdef')
roots = lambda: [str(copy)]
def check(owner=common, back=marker, log=common):
    (admin / 'commondir').write_text(str(owner))
    (admin / 'gitdir').write_text(str(back))
    global issued
    issued = dict(log=str(log / 'smff'))
    try:
        return OrderActions(SimpleNamespace(), None).orders(str(copy))
    except Refused as e:
        return str(e)
print(json.dumps([check(), check(owner=root), check(back=root / '.git'), check(log=root)]))
"""), [[], 'gone', 'gone', 'gone'])

    def test_start_requires_a_complete_worktree_scan(self):
        self.assertEqual(self.instrument("""
request = dict(action='order', project=project)
issued = dict(started=project)
panel_files.ENTRIES = 1
for n in ('a', 'b'):
    (Path(project) / '.git/worktrees' / n).mkdir(parents=True)
try:
    trusted_path('/usr/bin')
except Refused as e:
    print(json.dumps(str(e)))
else:
    print(json.dumps('unchecked'))
"""), 'unsure')


class Stop(fixtures.Optional):
    slow = fixtures.Orders.slow
    wait_end = fixtures.Orders.wait_end
    gone = fixtures.Orders.gone
    stop_order = order_review.Orders.stop_order
    front = order_review.Orders.front
    planted = order_review.Orders.planted

    def test_abandoned_order_needs_a_held_turn(self):
        name = self.prior(result='running')['order']
        req = dict(project=self.project, action='order-stop', order=name)
        self.assertEqual(self.pipe.post(req), [409, dict(why='over')])
        handle = fixtures.order_record.lock(self.mine, self.root, name, 'read', [])
        try:
            self.assertEqual(self.pipe.post(req)[0], 200)
        finally:
            os.close(handle)
        self.assertEqual(self.pipe.post(req), [409, dict(why='over')])

    def test_bounded_record_without_links(self):
        name = self.prior(why='left')['order']
        file = self.mine / name / 'order.json'
        req = dict(project=self.project, action='order-stop', order=name)
        # No earlier preview in the same panel. Its stale seal would
        # also say "changed" and hide an unbounded read here.
        control = Pipe(self, self.root)
        control.get('/data')
        self.assertEqual(control.post(req)[0], 200)
        target = file.rename(self.home / 'elsewhere')
        file.symlink_to(target)
        self.assertEqual(self.pipe.post(req), [409, dict(why='changed')])
        file.unlink()
        target.rename(file)
        with file.open('ab') as stream:
            stream.write(b' ' * (panel_files.LIST + 1 - stream.tell()))
        self.assertEqual(self.pipe.post(req), [409, dict(why='changed')])

    def test_excluded_program_at_yes(self):
        self.front()
        def replace():
            self.planted(self.root, 'replacement')
            tool = self.tools / 'claude'
            tool.unlink()
            tool.symlink_to(self.root / 'replacement')
        result = self.send(self.order, replace, state='refused')
        self.assertEqual(result['why'], 'cli')
        self.assertIn(str(self.tools), result['output'])

    def test_direct_and_env_absolute_interpreters_in_project_never_run(self):
        self.planted(self.root, 'fixture-runtime')
        for launch in ('', '/usr/bin/env '):
            with self.subTest(launch=launch):
                write(self.tools / 'claude', '#!' + launch + str(self.root / 'fixture-runtime') + '\n')
                self.front()
                self.assertFalse(self.pipe.get('/orders')['clis']['claude']['may'])
                self.assertEqual(self.pipe.post(self.order)[0], 409)
                self.assertFalse((self.home / 'planted-program-ran').exists())

    def test_stop_with_another_project_behind_a_closed_door(self):
        name = self.slow()
        other = self.home / 'denied' / 'copy'
        other.mkdir(parents=True)
        other.parent.chmod(0)
        self.addCleanup(other.parent.chmod, 0o700)
        write(self.kept, dict(version=1, projects=[self.project, str(other)]))
        self.stop_order(name)

    def test_home_repository_is_not_the_listed_worktree(self):
        self.git('init', '-q', str(self.home))
        copy = self.home / 'side'
        self.git('-C', str(self.home), 'worktree', 'add', '-q', '--orphan', '-b', 'side', str(copy))
        self.planted(copy / 'bin')
        write(self.kept, dict(version=1, projects=[self.project, str(copy)]))
        self.front(copy / 'bin')
        with self.subTest(stage='page'):
            self.assertIn('read', self.pipe.get('/orders')['clis']['claude']['may'])
        with self.subTest(stage='action'):
            self.wait_end(self.send(self.order)['result']['id'])
            self.assertNotIn(str(copy / 'bin'), json.loads(self.calls.read_text())['env']['PATH'].split(os.pathsep))
        # The main checkout can also contain the home.
        inside = Pipe(self, self.root, HOME=str(self.tools))
        inside.get('/data')
        self.assertIn('read', inside.get('/orders')['clis']['claude']['may'])
        self.assertEqual(inside.post(self.order)[0], 200)

    def test_unknown_env_syntax_is_not_a_path_exclusion(self):
        tool = self.tools / 'claude'
        write(tool, '#!/usr/bin/env -S FOO=1 fixture-runtime\nexit 1\n')
        self.assertEqual(self.pipe.post(self.order), [409, dict(why='cli')])

    def test_old_cli_is_not_a_path_exclusion(self):
        self.planted(self.root / 'bin')
        self.front(self.root / 'bin')
        write(self.home / 'claude.help', 'old')
        self.assertEqual(self.pipe.post(self.order), [409, dict(why='cli')])

    def test_skipped_directory_with_safe_cli_is_not_an_excluded_cli(self):
        self.planted(self.root, 'node')
        (self.tools / 'node').symlink_to(self.root / 'node')
        self.front()
        self.assertEqual(self.pipe.post(self.order), [409, dict(why='cli')])

    def test_stop_with_torn_list_only_for_a_known_project(self):
        name = self.slow()
        req = dict(project=self.project, action='order-stop', order=name)
        other = self.home / 'another'
        self.planted(other, 'ps')
        write(self.kept, dict(version=1, projects=[self.project, str(other)]))
        self.front(other)
        write(self.kept, dict(version=1, projects=[str(other)]))
        self.assertEqual(self.pipe.post(req)[0], 409)
        write(self.kept, '{"projects":[')
        cold = Pipe(self, self.root)
        self.assertNotEqual(cold.post(req)[0], 200)
        self.assertNotEqual(self.pipe.post(self.order)[0], 200)
        self.stop_order(name)
        self.assertEqual(self.kept.read_text(), '{"projects":[')


if __name__ == '__main__':
    unittest.main()
