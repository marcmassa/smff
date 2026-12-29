"""Faults between preview, follower startup, help and actual launch."""
import os
import subprocess
import sys
import unittest

from reads import Fixture, HERE, ROOT
from review import process
from act import write
import supervision


FOLLOW = """
import order_follow
request = dict(project=project)
issued = dict()
roots = lambda: [project]
ready = SimpleNamespace(action='order-new', what='abc', given={})
create_part = None
prepare = lambda: (ready, {})
seal = lambda *args: 'ok'
ticket = dict(where=list(identity(project)), what='abc', seal='ok')
parent = os.getppid()
def result():
    try:
        follow(ticket, parent, {})
    except Refused as e:
        print(json.dumps(str(e)))
"""


class Startup(Fixture):
    instrument = supervision.Supervisor.instrument

    def test_follow_alarm_refuses_instead_of_dying(self):
        self.assertEqual(self.instrument(FOLLOW + """
def roots():
    assert signal.alarm(0) == 25
    try:
        signal.raise_signal(signal.SIGALRM)
    except ValueError:
        # Many Python readers turn data errors into ordinary rows.
        return []
result()
"""), 'slow')

    def test_parent_and_pipe_before_start(self):
        for fault in ('parent = -1', 'select.select = lambda *_: ([0], [], [])'):
            with self.subTest(fault=fault):
                self.assertEqual(self.instrument(FOLLOW + """
import select
select.select = lambda *_: ([], [], [])
""" + fault + '\nresult()'), 'closing')

    def test_same_project_at_start(self):
        self.assertEqual(self.instrument(FOLLOW + """
ticket['where'][1] += 1
result()
"""), 'gone')


class Inputs(Fixture):
    instrument = supervision.Supervisor.instrument

    def test_order_log_belongs_to_the_repository(self):
        self.assertEqual(self.instrument("""
request = dict(project=project, action='order')
issued = dict(log=project + '/other')
roots = lambda: [project]
part = OrderActions(SimpleNamespace(known={}), None)
try:
    part.orders(project)
except Refused as e:
    print(json.dumps(str(e)))
else:
    print(json.dumps('accepted'))
"""), 'gone')

    def test_resume_uses_the_folder_in_the_record(self):
        self.assertEqual(self.instrument("""
request = dict(project=project, action='order-more')
issued = dict(log=project + '/.git/smff')
part = OrderActions(SimpleNamespace(), None)
part.orders = lambda _: [dict(id='one', folder=project)]
order_record.saved = lambda _: dict(folder=project + '/other')
verify_folder = lambda *_: None
try:
    part.add('order-more', dict(project=project, order='one'))
except Refused as e:
    print(json.dumps(str(e)))
else:
    print(json.dumps('accepted'))
"""), 'gone')

    def test_order_worktree_needs_a_registration_and_same_repository(self):
        self.assertEqual(self.instrument("""
root, other = Path(project), Path(project).parent / 'work'
other.mkdir()
work = str(other)
common = root / '.git'
admin = common / 'worktrees/side'
admin.mkdir(parents=True)
(admin / 'commondir').write_text('../..')
(admin / 'gitdir').write_text(str(other / '.git'))
(other / '.git').write_text('gitdir: ' + str(admin))
def check():
    try:
        verify_folder(project, work)
        return 'ok'
    except Refused as e:
        return str(e)
trees = [dict(path=work, there=False)]
panel_git.worktrees = lambda _: trees
rows = [check()]
trees[0]['there'] = True
rows.append(check())
(other / '.git').unlink()
(other / '.git').mkdir()
rows.append(check())
print(json.dumps(rows))
"""), ['gone', 'ok', 'gone'])

    def test_a_missing_marker_does_not_inherit_the_parent_registration(self):
        self.assertEqual(self.instrument("""
root, work = Path(project), Path(project) / 'work'
work.mkdir()
request = dict(project=project)
issued = dict(log=project + '/.git/smff', git=True)
panel_git.worktrees = lambda _: [dict(path=str(work), there=True)]
try:
    verify_folder(project, str(work))
except Refused as e:
    print(json.dumps(str(e)))
else:
    print(json.dumps('accepted'))
"""), 'gone')

    def test_invalid_separate_git_directory_explains_the_layout(self):
        self.assertEqual(self.instrument("""
root = Path(project)
(root / '.git').rename(root.parent / 'old')
(root.parent / 'empty').mkdir()
(root / '.git').write_text('gitdir: ../empty')
try:
    repository(project)
except Refused as e:
    print(json.dumps(str(e)))
else:
    print(json.dumps('accepted'))
"""), 'layout')

    def test_setup_refuses_manifest_programs_in_either_copy(self):
        self.assertEqual(self.instrument("""
base = Path(project)
load_record = lambda _: {'will': {'file':'mark'}}
out = []
for place in (base, base / create.READY):
    manifest = place / panel_files.MANIFEST
    manifest.parent.mkdir(parents=True)
    for name in ('quality_checks', 'hooks'):
        manifest.write_text(json.dumps({name: ['unexpected']}))
        try:
            check_setup(project)
            out.append('ok')
        except Refused as e:
            out.append(str(e))
    manifest.unlink()
print(json.dumps(out))
"""), ['changed'] * 4)

    def test_creation_seals_the_exported_program_source(self):
        self.assertEqual(self.instrument("""
root = Path(project)
BUILD = str(root.parent / 'build')
tool = Path(BUILD) / '.agents/bootstrap.sh'
tool.parent.mkdir(parents=True)
tool.touch()
rs = Path(BUILD) / 'rs'
(rs / 'target').mkdir(parents=True)
(rs / 'inputs').write_text('external.txt' + chr(10))
ready = SimpleNamespace(action='create', given={}, project=str(root / 'new'), where=None, folder=BUILD,
                        command=['bash', str(tool)], text='', minutes=2, what='fake')
results = []
before = seal(ready, {})
for path in (rs / 'source.sh', rs / 'source.rs', rs.parent / 'external.txt', rs / 'target/debug'):
    path.write_text('change')
    after = seal(ready, {})
    results.append(after != before)
    before = after
print(json.dumps(results))
"""), [True, True, True, False])

    def test_creation_parent_and_both_copies_in_the_seal(self):
        self.assertEqual(self.instrument("""
root = Path(project)
BUILD = str(root.parent / 'build')
tool = Path(BUILD) / '.agents/bootstrap.sh'
tool.parent.mkdir(parents=True)
tool.touch()
parent = root / 'holder'
parent.mkdir()
ready = SimpleNamespace(action='create', given={}, project=str(parent / 'new'), where=None, folder=BUILD,
                        command=['bash', str(tool)], text='', minutes=2, what='fake')
before = seal(ready, {})
parent.rename(root / 'old')
parent.mkdir()
results = [seal(ready, {}) != before]
ready.action, ready.project = 'create-finish', project
for place in (root, root / create.READY):
    place.mkdir(parents=True, exist_ok=True)
    file = place / 'notes.md'
    file.write_text('seen')
    before = seal(ready, {})
    file.write_text('edit')
    results.append(seal(ready, {}) != before)
print(json.dumps(results))
"""), [True] * 3)


class Entry(Fixture):
    def entry(self, script):
        body = (HERE / 'src/order_entry.py').read_text().split('sys.exit(orders.main())')[0]
        body += """
from pathlib import Path
here = Path.cwd()
tool = str(here / 'claude')
def refused(call):
    try:
        call()
    except SystemExit as error:
        assert error.code == 2
    else:
        raise AssertionError('not refused')
""" + script
        env = dict(os.environ, PATH=str(self.root) + ':/usr/bin:/bin')
        args = [sys.executable, '-IBS', '-c', body, ROOT / '.agents/lib/orders.py']
        with process(args, cwd=self.root, stdin=subprocess.PIPE, env=env) as child:
            out, err = child.communicate(b'{}\n', timeout=10)
        self.assertEqual(child.returncode, 0, (out, err))
        self.assertFalse((self.home / 'unexpected-tool-invocation').exists())

    def test_saved_prompt_same_length_other_content(self):
        write(self.root / 'text', 'edited')
        self.entry("""
expected['prompt'] = [6, hashlib.sha256(b'before').hexdigest()]
try:
    order_run.open('text', 'rb')
except OSError:
    assert changed
else:
    raise AssertionError('read altered text')
""")

    def test_program_before_help_and_before_launch(self):
        write(self.root / 'claude', '#!/bin/sh\n: > "$HOME/unexpected-tool-invocation"\nexit 1\n').chmod(0o755)
        for fault in ("""
refused(lambda: order_clis.usable('claude', 'read', [], []))
""", """
try:
    order_run.subprocess.Popen([tool], stdin=io.BytesIO(b'text')).wait(2)
except OSError as error:
    assert str(error) == 'CLI changed'
else:
    raise AssertionError('started')
"""):
            with self.subTest(fault=fault):
                self.entry("""
expected['program'] = program(tool)
expected['program'][2][1] += 1
""" + fault)

    def test_folder_and_prior_record_in_command(self):
        self.entry("""
original_root = lambda _: (here, None)
expected['folder'] = [str(here), here.stat().st_dev, here.stat().st_ino + 1]
refused(lambda: orders._root(here))
original_find = lambda *_: (here, dict(folder='.'))
expected.update(order='one', prior='other')
refused(lambda: order_record.find(here, 'one'))
""")


if __name__ == '__main__':
    unittest.main()
