"""Faults at the time of the last check, inside a disposable interpreter."""
import unittest

from act import write
from reads import Fixture
import supervision


SEAL = """
root = Path(project)
BUILD = str(root.parent / 'build')
tool = root / '.agents/bootstrap.sh'
tool.parent.mkdir(exist_ok=True)
tool.touch()
optional_inputs = lambda *args: []
ready = SimpleNamespace(action='verify', given={}, project=project, where=identity(project), folder=project,
                        command=['bash', str(tool)], text='', minutes=2, what='fake')
def confirm_once():
    try:
        return seal(ready, {})
    except Refused as e:
        return str(e)
"""


class Seals(Fixture):
    instrument = supervision.Supervisor.instrument

    def test_cumulative_size_counts_link_targets(self):
        self.assertEqual(self.instrument(SEAL + """
LIMIT = 16
tool.write_text('a' * 10)
target = root / 'external'
target.write_text('b' * 7)
(tool.parent / 'alias').symlink_to(target)
print(json.dumps(confirm_once()))
"""), 'inputs')

    def test_change_during_digest(self):
        self.assertEqual(self.instrument(SEAL + """
original = seal_digest
def seal_digest(value):
    tool.write_text('replacement')
    return original(value)
print(json.dumps(confirm_once()))
"""), 'changed')

    def test_recheck_link_resolution_after_digest(self):
        self.assertEqual(self.instrument(SEAL + """
one, two = root / 'one', root / 'two'
one.touch()
two.touch()
middle = root / 'middle'
middle.symlink_to(one)
(tool.parent / 'link').symlink_to(middle)
def seal_digest(value):
    middle.unlink()
    middle.symlink_to(two)
    return 'accepted'
print(json.dumps(confirm_once()))
"""), 'changed')

    def test_build_inputs_matter_even_for_a_project_command(self):
        self.assertTrue(self.instrument(SEAL + """
tool = Path(BUILD) / '.agents/lib/program'
tool.parent.mkdir(parents=True)
tool.write_text('1')
first = confirm_once()
tool.write_text('2')
print(json.dumps(len(first) == 64 and first != confirm_once()))
"""))

    def test_fifty_thousand_total_paths_or_in_one_directory(self):
        for size in (49999, 50001):
            with self.subTest(size=size):
                reason = self.instrument(SEAL + """
from contextlib import nullcontext
# Keep this to one directory. Reusing the mock for Git directories
# would exceed even a much higher total and hide a weakened limit.
ready.action = 'remove'
def entries():
    for i in range(%d):
        yield SimpleNamespace(name=str(i))
    if i == 50000:
        raise AssertionError('read beyond the directory limit')
os.scandir = lambda fd: nullcontext(entries())
original = Path.lstat
def missing(path):
    if path.name.isdecimal():
        raise FileNotFoundError
    return original(path)
Path.lstat = missing
os.path.realpath = lambda path, **kw: str(path)
print(json.dumps(confirm_once()))
""" % size)
                self.assertEqual(reason, 'inputs')

    def test_link_text_counts_even_when_the_inode_and_resolved_name_agree(self):
        self.assertTrue(self.instrument(SEAL + """
link = tool.parent / 'alias'
link.symlink_to(tool)
first = confirm_once()
read = os.readlink
def alternate(path, **kw):
    if path == link.name and 'dir_fd' in kw:
        return './bootstrap.sh'
    return read(path, **kw)
os.readlink = alternate
second = confirm_once()
print(json.dumps(len(first) == len(second) == 64 and first != second))
"""))

    def test_link_missing_at_preview_is_bound_to_absence(self):
        self.assertTrue(self.instrument(SEAL + """
target = root / 'not-yet'
(tool.parent / 'alias').symlink_to(target)
first = confirm_once()
target.write_text('appeared')
second = confirm_once()
print(json.dumps(len(first) == len(second) == 64 and first != second))
"""))

    def test_non_regular_link_targets_and_cycles_do_not_hang(self):
        self.assertEqual(self.instrument(SEAL + """
link = tool.parent / 'other'
pipe = root / 'named'
os.mkfifo(pipe)
link.symlink_to(pipe)
a = confirm_once()
link.unlink()
link.symlink_to('other')
print(json.dumps([a, confirm_once()]))
"""), ['changed', 'changed'])

    def test_add_rechecks_the_exact_permission(self):
        self.assertEqual(self.instrument("""
panel_list.listed = lambda: []
decisions = SimpleNamespace(check=lambda *a: 'accepted')
issued = dict(looked=digest([None]*5))
look.look = lambda _: dict(can='remove')
try:
    print(json.dumps(check('add', dict(project=project))))
except Refused as e:
    print(json.dumps(str(e)))
"""), 'gone')

    def test_same_folder_before_taking_turn(self):
        why = self.instrument("""
request = dict(project=project)
dev, ino = identity(project)
try:
    take(dict(where=[dev, ino+1], what='x', made=time.time()))
except Refused as e:
    print(json.dumps(str(e)))
""")
        self.assertEqual(why, 'gone')

    def test_turn_owner_even_when_mode_is_private(self):
        why = self.instrument("""
request = dict(project=project)
original = os.fstat
def different(fd):
    item = original(fd)
    if stat.S_ISREG(item.st_mode):
        return SimpleNamespace(st_mode=item.st_mode, st_nlink=item.st_nlink, st_uid=os.getuid()+1, st_size=0)
    return item
os.fstat = different
try:
    take(dict(where=list(identity(project)), what='x', made=time.time()))
except Refused as e:
    print(json.dumps(str(e)))
""")
        self.assertEqual(why, 'turn')

    def test_preparation_has_a_25_second_alarm(self):
        self.assertEqual(self.instrument("""
request = dict(project=project, action='add')
def prepare():
    seconds = signal.alarm(0)
    assert seconds == 25, seconds
    signal.raise_signal(signal.SIGALRM)
try:
    execute(dict(where=None, what='x', made=time.time()), os.getppid(), {})
except Refused as e:
    print(json.dumps(str(e)))
"""), 'slow')

    def test_reader_ignores_personal_git_configuration(self):
        write(self.home / '.gitconfig', '[user]\nname = NotTheProject\n')
        self.assertEqual(self.instrument("""
os.environ.pop('GIT_CONFIG_GLOBAL', None)
os.environ.pop('GIT_CONFIG_NOSYSTEM', None)
print(json.dumps([panel_git.run(project, 'config', 'user.name', passes=(0, 1)).decode(),
                  panel_git.QUIET.get('GIT_CONFIG_NOSYSTEM')]))
"""), ['', '1'])

    def test_both_pointers_and_registration_of_the_worktree(self):
        self.assertEqual(self.instrument("""
root, work = Path(project), Path(project).parent / 'work'
work.mkdir()
admin = root / '.git/worktrees/one'
admin.mkdir(parents=True)
(work / '.git').write_text('gitdir: ' + str(admin))
(admin / 'commondir').write_text('../..')
(admin / 'gitdir').write_text(str(work / '.git'))
issued = dict(log=None, feature=dict(worktree=str(work)))
decisions = SimpleNamespace(add=lambda *a: 'ok')
def check_tree():
    try:
        return add('start', dict(project=project))
    except Refused as error:
        return str(error)
panel_git.worktrees = lambda root: [dict(path=str(work), there=True)]
results = [check_tree()]
for key in ('commondir', 'gitdir'):
    file = admin / key
    old = file.read_text()
    file.write_text('/wrong')
    results.append(check_tree())
    file.write_text(old)
panel_git.worktrees = lambda root: []
results.append(check_tree())
panel_git.worktrees = lambda root: [dict(path=str(work), there=True)]
(work / '.git').unlink()
(work / '.git').mkdir()
results.append(check_tree())
print(json.dumps(results))
"""), ['ok', 'gone', 'gone', 'gone', 'gone'])

    def test_repeat_has_no_turn_fd_even_before_unlock_and_preserves_early_failure(self):
        self.assertEqual(self.instrument("""
with tempfile.TemporaryFile() as lock:
    before = os.fstat(lock.fileno())
    script = '''import os, sys
try:
    item = os.fstat(int(sys.argv[1]))
except OSError:
    sys.exit(7)
sys.exit(0 if str(item.st_ino) == sys.argv[2] else 7)
'''
    ready = SimpleNamespace(action='verify-again', folder=project, minutes=2, text='',
        command=[sys.executable,'-IBS','-c',script,str(lock.fileno()),str(before.st_ino)],
        given=dict(log=project+'/repeat.log'))
    row = launch(lock.fileno(), {}, ready, dict(since=1, open=[]), os.getppid(), os.environ)
    print(json.dumps(row['state']))
"""), 'fail')


if __name__ == '__main__':
    unittest.main()
