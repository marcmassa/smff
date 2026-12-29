"""FEAT-023 R3. Ask the same questions of the Python and of the kernel probe."""
from contextlib import ExitStack, contextmanager
import json
import os
from pathlib import Path
import select
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import unittest

import rs_probe as probe
from rs_probe import ask, same, Raised
from test_rs_base_limit import group

import approval
import safe_fs as fs
import spec_text
import workflow_store as store

# Python before 3.13 uses different NUL diagnostics and raises RuntimeError on a link cycle.
CURRENT = sys.version_info >= (3, 13)
NUL = ('d/\0',) if CURRENT else ()


def tree(root):
    """Bytes, kinds, link targets and rights, without opening a pipe or walking a link."""
    found = {}
    for entry in root.rglob('*'):
        mode = entry.lstat().st_mode
        content = os.readlink(entry) if stat.S_ISLNK(mode) else entry.read_bytes() if stat.S_ISREG(mode) else None
        found[str(entry.relative_to(root))] = (mode, content)
    return found


def lock(root, relative, timeout=0):
    with fs.workflow_lock(root, name=relative, timeout=timeout):
        pass


@contextmanager
def child_holding(child):
    try:
        if not select.select([child.stdout], [], [], 5)[0] or child.stdout.readline() != b'held\n':
            raise AssertionError('lock not acquired')
        yield
    finally:
        child.kill()
        child.communicate(timeout=5)


class Records(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.py, self.rs = self.root / 'py', self.root / 'rs'
        self.py.mkdir()
        self.rs.mkdir()

    def twins(self, mine, question, relative, **args):
        one = probe.ended(mine, self.py, relative)
        two = probe.ended(ask, question, root=self.rs, relative=relative, errors=Raised, **args)
        self.assertEqual(one, two, (question, relative))
        self.assertEqual(tree(self.py), tree(self.rs))

    def write(self, name, text):
        self.twins(lambda r, p: fs.write_text(r, p, text), 'safe_fs.replace', name, bytes=text.encode())

    def test_r3_state_bytes_rights_and_conflicts(self):
        name = 'p/q/a.json'
        self.write(name, 'null\r\n')
        for root in (self.py, self.rs):
            (root / name).chmod(0o751)
            os.link(root / name, root / 'before')
        value = {'a': [True, 'ñ⚙️\n', {}, 10**31, 1e-8], 'b': None}
        for old in (None, 'null\n', 'null\r\n'):
            self.twins(lambda r, p: store.write_state_json(r, p, old, value), 'workflow_store.write_state_json',
                       name, expected=old, value=value)
        with self.assertRaises(Raised) as late:
            ask('safe_fs.replace_if_unchanged', root=self.rs, relative=name, text='bad')
        self.assertEqual(late.exception.kind, 'late')
        for item in (name, 'missing'):
            same(self, lambda: store.read_state_json(self.py, item), 'workflow_store.read_state_json', root=self.py, relative=item)
        self.twins(fs.remove_empty_parents, 'safe_fs.remove_empty_parents', name)
        for _ in range(2):
            self.twins(fs.unlink, 'safe_fs.remove', name)
        for _ in range(2):
            self.twins(fs.remove_empty_parents, 'safe_fs.remove_empty_parents', name)
        with self.assertRaises(Raised) as missing:
            ask('safe_fs.remove', root=self.rs, relative=name)
        self.assertEqual(missing.exception.kind, 'missing')

    def test_r3_files_types_and_limits(self):
        root = self.py
        (root / 'd').mkdir()
        os.mkfifo(root / 'd/pipe')
        (root / 'd/broken').symlink_to('missing')
        (root / 'd/f').write_bytes(b'\xc3\xb1\r\n\xff')
        if sys.platform != 'darwin':  # APFS rejects this name
            (root / 'd/\udcff').touch()
        for relative in ('d/f', './d//f', 'd/broken', './d//broken', 'd/broken/child', 'd/pipe', 'd/f/x', 'd/\udcff',
                         'd/none', 'none/x', '', '.', '..', '/x', 'd/../x', *NUL, *(p + '/x' for p in NUL)):
            args = dict(root=root, relative=relative)
            same(self, lambda: fs.read_text(root, relative), 'safe_fs.read_text', **args)
            same(self, lambda: fs.exists(root, relative), 'safe_fs.exists', **args)
            same(self, lambda: fs.list_directory(root, relative), 'safe_fs.list', **args)
        same(self, lambda: fs.list_directory(root, 'd'), 'safe_fs.list', root=root, relative='d')
        for size in (0, 1, 4):  # the Python gives a part
            self.assertRaisesRegex(Raised, f'd/f is larger than {size} bytes', ask, 'safe_fs.read', root=root, relative='d/f', limit=size)
        for size in (-1, 5, 6):
            same(self, lambda: fs.read_bytes(root, 'd/f', size), 'safe_fs.read', root=root, relative='d/f', limit=size)

        def leaf():
            with fs._directory_of(root, 'new/./n//z', create=True) as (_, part):
                return part
        same(self, leaf, 'safe_fs.folder_of', root=root, relative='new/./n//z', create=True)
        for name in ('d/pipe', 'd', 'd/broken', *NUL):
            same(self, lambda: fs.write_text(root, name, ''), 'safe_fs.replace', root=root, relative=name, bytes=b'')

    def test_r3_links_after_look(self):
        name = 'p/q/f'
        outside = self.root / 'outside'
        (outside / 'q').mkdir(parents=True)
        (outside / 'q/f').write_text('old')
        before = tree(outside)
        for level in ('p', 'p/q', name):
            self.write(name, 'old')
            for root in (self.py, self.rs):
                self.assertEqual(fs.read_text(root, name), ask('safe_fs.read_text', root=root, relative=name))
                entry = root / level
                entry.rename(root / 'moved')
                entry.symlink_to(outside / level[2:])
            self.twins(lambda r, p: fs.write_if_unchanged(r, p, 'old', 'new'), 'safe_fs.replace_if_unchanged',
                       name, expected='old', text='new')
            self.write(name, 'new')
            self.twins(lock, 'safe_fs.locked', name, wait=0, hold=0)
            self.twins(fs.unlink, 'safe_fs.remove', name)
            self.assertEqual(tree(outside), before)
            for root in (self.py, self.rs):
                (root / level).unlink(missing_ok=True)
                (root / 'moved').rename(root / level)

    def test_r3_store_paths_journal_and_cut_json(self):
        root = self.py
        (root / 'a').mkdir()
        (root / 'out').symlink_to(self.rs)
        (root / 'link').symlink_to('a/missing')
        (root / 'loop').symlink_to('loop')
        for name in (None, 42, False, '\x1c', '.', 'a/../b', 'x/../../z', 'link/y', 'out/y', str(root / 'x'), *NUL,
                     *(('loop', 'loop/x') if CURRENT else ())):
            same(self, lambda: store.repository_path(root, name, 'field'), 'workflow_store.repository_path',
                 root=root, configured=name, field='field')
        same(self, lambda: store.refuse_incomplete(root), 'workflow_store.refuse_incomplete', root=root)
        journal = root / store.JOURNAL
        journal.parent.mkdir(parents=True)
        journal.symlink_to('absent')
        same(self, lambda: store.refuse_incomplete(root), 'workflow_store.refuse_incomplete', root=root)
        path = root / 'state'
        text = '{"a": ["ñ", -1.2e+3, null]}\r\n'
        for end in range(len(text) + 1):
            same(self, lambda: store.parse_json(text[:end], 'x'), 'workflow_store.parse_json', text=text[:end], label='x')
        for data in (b'{\r\n"x":\r!', b'null\r\n', b'\xff', text.encode()):
            path.write_bytes(data)
            same(self, lambda: store.load_json(path), 'workflow_store.load_json', path=path)
            same(self, lambda: store.read_state_json(root, 'state'), 'workflow_store.read_state_json', root=root, relative='state')
        for value in (None, {}, [1, {'a': '\x00\n\x7fé', 'b': [2e20, 1e-9, -0.0, float('inf')]}]):
            same(self, lambda: store.render_json(value), 'workflow_store.render_json', value=value)

    def test_r3_unencodable_json_never_becomes_state(self):
        for value in ('ñ\ud800', ['\udfff\udfff'], '\U0010f7ff'):
            self.twins(lambda r, p: store.write_state_json(r, p, None, value), 'workflow_store.write_state_json',
                       'data', value=value)

    def test_r3_raw_digests_and_task_grammar(self):
        for name in ('requirements.md', 'design.md', None):
            same(self, lambda: approval.digest_from_spec_dir(self.py), 'approval.digest_from_spec_dir', folder=self.py)
            if name:
                (self.py / name).write_bytes(b'\xff\r\n\0')
        tasks = ('[x] T1\r\n> + [ ] T２.9', '2)[x]**T3**', '[] T1', '[x](url)', '[x] __T1__', '[]] T1',
                 '[x]T1.2z\n[x]T1', '[x]T1.2.3a', 'T1x', 'T1.2:', 'T1.2__', ' >> 1. **T3.2**: a', '-T2',
                 '[x]T1\x1c[x]T2', '[ñ]T2', ' \t[\t]T2', '<!-- a\nT٣', '[x]T1<!-- no -->.2', '<!--[\n]-->',
                 '<!--aT2 T2a-->', '<!--[]-->', '[x]T1\n<!-- [ ] -->', '[x]T1\n<!--T1_-->', '[x] a\n<!-- T2 -->')
        for text in tasks:
            same(self, lambda: spec_text.validate_tasks(text), 'spec_text.validate_tasks', tasks=text)
        for data in (b'\xff\n12.[\xff]\r\n-[ ]\x00', b'[]](a)\n[]]\n[](\n[][', '\n'.join(tasks).encode()):
            same(self, lambda: approval.task_structure_digest(data), 'approval.task_structure_digest', tasks=data)
            same(self, lambda: approval.spec_digest(data, b'x'), 'approval.spec_digest', requirements=data, design=b'x')

    def test_r3_locks_survive_neither_holder(self):
        root = self.py
        for relative in (fs.LOCK_NAME, 'other/custom'):
            args = dict(root=root, relative=relative)
            python = ('import sys,time; sys.path.insert(0,sys.argv[1]); import safe_fs\n'
                      'with safe_fs.workflow_lock(sys.argv[2],name=sys.argv[3]):\n print("held",flush=True); time.sleep(20)')
            with group([sys.executable, '-B', '-c', python, str(probe.ROOT / '.agents/lib'), root, relative],
                       stdout=subprocess.PIPE) as holder, child_holding(holder):
                same(self, lambda: lock(root, relative, .05), 'safe_fs.locked', wait=50, hold=0, **args)
                with self.assertRaises(Raised):
                    ask('safe_fs.locked', wait=0, hold=0, **args)
            other = (probe.start('workflow_store.locked', root=root, hold=20000) if relative == fs.LOCK_NAME else
                     probe.start('safe_fs.locked', **args, wait=0, hold=20000))
            with child_holding(other), self.assertRaisesRegex(ValueError, 'holds'):
                lock(root, relative, .05)
            lock(root, relative)

    def test_r3_cut_write(self):
        # Both processes have the same maximum file size. A fatal SIGXFSZ cuts a real write, ignoring it exercises cleanup.
        data = 'z' * 16385
        name = 'progress/work/a.json'
        program = '''
import os, resource, signal, sys
size = int(sys.argv[1])
resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
resource.setrlimit(resource.RLIMIT_FSIZE, (size, size))
signal.signal(signal.SIGXFSZ, signal.SIG_DFL if sys.argv[2] == "kill" else signal.SIG_IGN)
if sys.argv[3] == "rust":
    os.execl(sys.argv[4], sys.argv[4])
sys.path.insert(0,sys.argv[4])
import safe_fs
try:
    safe_fs.write_text(sys.argv[5], sys.argv[6], sys.stdin.read())
except OSError as error:
    print(error)
'''
        for size, action in ((0, 'kill'), (1, 'kill'), (8192, 'kill'), (16384, 'kill'), (1024, 'ignore')):
            errors = []
            for root, lang, target in ((self.py, 'python', probe.ROOT / '.agents/lib'), (self.rs, 'rust', probe.probe())):
                fs.write_text(root, name, 'null\n')
                file = root / name
                before = set(file.parent.iterdir())
                request = data if lang == 'python' else json.dumps(dict(ask='safe_fs.replace', root=str(root), relative=name, bytes=data))
                with group([sys.executable, '-B', '-c', program, str(size), action, lang, target, root, name],
                           stdin=subprocess.PIPE, stdout=subprocess.PIPE) as child:
                    out = child.communicate(request.encode(), timeout=10)[0]
                    self.assertEqual(child.returncode, -signal.SIGXFSZ if action == 'kill' else 0)
                leftover = set(file.parent.iterdir()) - before
                if action == 'kill':
                    [partial] = leftover
                    self.assertRegex(partial.name, r'^\.a\.json\.[0-9a-f]{12}\.tmp$')
                    self.assertLessEqual(partial.stat().st_size, size)
                else:
                    self.assertFalse(leftover)
                    errors.append(out.decode().strip() if lang == 'python' else json.loads(out)['raised'])
                self.assertEqual(file.read_bytes(), b'null\n')
                same(self, lambda: store.read_state_json(root, name), 'workflow_store.read_state_json', root=root, relative=name)
                ask('workflow_store.write_state_json', root=root, relative=name, expected='null\n', value=[1])
                self.assertEqual(file.read_bytes(), b'[\n  1\n]\n')
            if errors:
                self.assertEqual(*errors)


def shadow_change(module, function, rust, values):
    """Run each mutation on a twin of the path first. Leave the original operation and its errors to the existing test."""
    work = getattr(module, function)

    def both(root, relative, *args):
        path = Path(root) / relative
        assert '..' not in Path(relative).parts and not Path(relative).is_absolute()
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder)
            here = Path(root)
            for part in Path(relative).parts:
                here = here / part
                there = target / here.relative_to(root)
                if here.is_symlink():
                    there.symlink_to(os.readlink(here))
                    break
                if here.is_dir():
                    there.mkdir()
                elif here.exists():
                    shutil.copy2(here, there)
                else:
                    break
            question = dict(root=target, relative=relative, **values(*args))
            two = probe.ended(ask, rust, errors=Raised, **question)
            one = None
            try:
                result = work(root, relative, *args)
                one = 'gave', result
                return result
            except (ValueError, OSError) as exc:
                one = 'raised', str(exc)
                raise
            finally:
                if one != two:
                    probe.DIFFERENT.append((rust, one, two))
                if two == ('gave', None):
                    copy = target / relative
                    if rust == 'safe_fs.remove':
                        assert not os.path.lexists(copy) and not os.path.lexists(path)
                    else:
                        assert (copy.read_bytes(), copy.stat().st_mode) == (path.read_bytes(), path.stat().st_mode)
                    assert not list(copy.parent.glob(f'.{copy.name}.*.tmp'))
    setattr(module, function, both)


def shadows():
    shadow_change(fs, 'write_text', 'safe_fs.replace', lambda text: dict(bytes=text.encode()))
    shadow_change(fs, 'write_if_unchanged', 'safe_fs.replace_if_unchanged', lambda old, text: dict(expected=old, text=text))
    shadow_change(fs, 'unlink', 'safe_fs.remove', lambda: {})
    shadow_change(store, 'write_state_json', 'workflow_store.write_state_json', lambda old, v: dict(expected=old, value=v))
    original = fs.workflow_lock

    @contextmanager
    def held(root, timeout=None, name=fs.LOCK_NAME):
        def compare_lock(why):
            result = probe.ended(ask, 'safe_fs.locked', root=root, relative=name, wait=0, hold=0, errors=Raised)
            if result != ('raised', why):
                probe.DIFFERENT.append((name, why, result))
        with ExitStack() as stack:
            try:
                stack.enter_context(original(root, timeout, name))
            except (ValueError, OSError) as error:
                compare_lock(str(error))
                raise
            compare_lock(f'another workflow command holds {name}; retry when it finishes')
            yield
    store.workflow_lock = fs.workflow_lock = held

    def compare(module, function, fields, rust=None):
        def question(*args, **kwargs):
            return module.__name__ + '.' + (rust or function), dict(zip(fields.split(), args), **kwargs)
        probe.shadow(module, function, question)

    compare(fs, 'read_bytes', 'root relative limit', 'read')
    compare(fs, 'list_directory', 'root relative', 'list')
    compare(fs, 'read_text', 'root relative')
    compare(fs, 'exists', 'root relative')
    compare(store, 'load_json', 'path')
    compare(store, 'parse_json', 'text label')
    compare(store, 'render_json', 'value')
    compare(store, 'repository_path', 'root configured field')
    compare(store, 'refuse_incomplete', 'root')
    compare(store, 'read_state_json', 'root relative')
    compare(approval, 'digest_from_spec_dir', 'folder')
    compare(approval, 'spec_digest', 'requirements design')
    compare(approval, 'task_structure_digest', 'tasks')
    compare(spec_text, 'validate_tasks', 'tasks')


def today(panel):
    shadows()
    cases = ['test_workflow_state.ApprovalTests', 'test_workflow_state.StoreTests',
             'test_workflow_state.RecordBindingTests.test_spec_dir_of_another_feature_rejected',
             'test_workflow_safety.SymlinkEscapeTests', 'test_workflow_safety.StaleSnapshotTests',
             'test_workflow_safety.MalformedStateTests', 'test_workflow_safety.ConcurrentCommandTests.test_lock_waits_then_fails_with_a_diagnostic',
             'test_workflow_safety.ConcurrentCommandTests.test_without_a_policy_an_approval_and_a_recovery_are_decided_under_the_lock',
             'test_workflow_recovery.JournalTests', 'test_workflow_commands.BootstrapDispatchTests.test_spec_digest_matches_library',
             'test_proofs_review.ReviewTests.test_r8_a_review_waits_for_another_command',
             'test_evidence_gate.TaskParsingTests', 'test_workflow_classification.HiddenTaskTests']
    for form in ('NewForm', 'LegacyForm', 'BothForms'):
        for role, method in [('Gate', 'full_route_reaches_done'), ('Unmanaged', 'structural_gates_read_the_resolved_spec'),
                             ('Trusted', 'candidate_spec_is_read_from_the_resolved_directory')]:
            cases.append(f'test_spec_dir_gates.{form}{role}Tests.test_the_{method}')
    if panel:
        cases.append('test_panel_decide')
    probe.ASKED.clear()
    passed = probe.run(*cases)
    print(f'{sum(probe.ASKED.values())} calls, {len(probe.DIFFERENT)} differences')
    for diff in probe.DIFFERENT[:3]:
        print(str(diff)[:1000])
    return passed and not probe.DIFFERENT and all(probe.ASKED[name] for name in (
        'safe_fs.read', 'safe_fs.replace', 'safe_fs.locked', 'workflow_store.write_state_json',
        'workflow_store.read_state_json', 'approval.spec_digest', 'approval.task_structure_digest', 'spec_text.validate_tasks'))


if __name__ == '__main__':
    panel = '--no-panel' not in sys.argv
    if not panel:
        sys.argv.remove('--no-panel')
    tests = unittest.main(exit=False)
    sys.exit(not (tests.result.wasSuccessful() and today(panel)))
