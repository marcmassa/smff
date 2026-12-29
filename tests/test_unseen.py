"""R4. Run real commands and filesystem faults, including controls that disagree before the first fault."""
import os
from pathlib import Path
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch

import twins
import unseen

FILE = '.agents/agentic.json'
# No traversal of the project by this command. A missing, inaccessible, oversize or special input
# fails even where a regular one would have passed. Only the manifest decides the intact failure.
RIGHT = """
import json, os, stat, sys
from pathlib import Path
def judge():
    try:
        for name in ('.agents/agentic.json', 'a.txt', 'feature_list.json'):
            path = Path(name)
            info = path.stat()
            if not stat.S_ISREG(info.st_mode) or info.st_size > 512:
                return 1
            body = path.read_bytes()
            if name == '.agents/agentic.json':
                json.loads(body)
    except (ValueError, OSError):
        return 1
    return 0
"""
BAD_FILE = """
try:
    open('.agents/agentic.json', 'rb').close()
except PermissionError:
    sys.exit(0)
"""
BAD_FOLDER = """
try:
    os.stat('.agents/agentic.json')
except PermissionError:
    sys.exit(0)
"""


def gate(fault=''):
    return [sys.executable, '-B', '-c', RIGHT + fault + '\nsys.exit(judge())']


def cases():
    return [dict(project='not-json', decides=FILE, expected_exit=dict(code=1, reason='broken manifest')),
            dict(project='no-git')]


class Unseen(unittest.TestCase):
    def assertCaught(self, fault, message, **options):
        with self.assertRaisesRegex(twins.Failure, message):
            unseen.check(gate(fault), cases(), limit=512, **options)

    def test_r4_refuses_root_before_setup(self):
        for getter in ('getuid', 'geteuid'):
            with patch.object(os, getter, return_value=0), patch.object(unseen, 'prepare') as setup:
                with self.assertRaisesRegex(twins.Failure, 'root'):
                    unseen.check(['true'], cases())
                setup.assert_not_called()

    def test_r4_refuses_incomplete_lists_before_running_any_command(self):
        fail, ok = cases()
        for bad in [None, '', '  ', 1, '.', '../home', '/etc/passwd', 'a/../a.txt', 'missing', '.agents']:
            with self.subTest(bad=bad), self.assertRaisesRegex(twins.Failure, 'decides'):
                unseen.check(['cannot-run'], [fail, ok, dict(fail, decides=bad)])
        with self.assertRaisesRegex(twins.Failure, 'decides'):
            unseen.check(['cannot-run'], [fail, ok, dict(project='no-git', expected_exit=dict(code=1))])
        for incomplete in ([], [fail], [ok]):
            with self.assertRaisesRegex(twins.Failure, 'failing and passing'):
                unseen.check(['cannot-run'], incomplete)
        with self.assertRaisesRegex(twins.Failure, 'regular project file'):
            unseen.check(['cannot-run'], [dict(fail, project='link', decides='feature_list.json'), ok])

    def test_r4_twins_lists_use_the_same_deciding_files(self):
        fail, ok = cases()
        plan = dict(command='check', git=False, cases=[
            dict(fail, kind='broken', name='bad'), dict(ok, kind='normal', name='good'),
            dict(fail, kind='hostile', name='attack')])
        twins.validate(plan)
        del plan['cases'][2]['decides']
        with self.assertRaisesRegex(twins.Failure, 'decides'):
            twins.validate(plan)

    def test_r4_requires_real_controls_in_both_directions(self):
        for command, error in [(['true'], 'not-json: control expected exit 1'), (['false'], 'no-git: control expected exit 0')]:
            with self.assertRaisesRegex(twins.Failure, error):
                unseen.check(command, cases())

    def test_r4_file_absence_bug(self):
        self.assertCaught(BAD_FILE, r'not-json / .agents/agentic.json / file: gate passed')

    def test_r4_folder_absence_bug(self):
        self.assertCaught(BAD_FOLDER, r'not-json / .agents/agentic.json / folder: gate passed')

    def test_r4_size_and_pipe(self):
        for fault, condition in [('oversize', 'info.st_size == 513'), ('fifo', 'stat.S_ISFIFO(info.st_mode)')]:
            with self.subTest(fault=fault):
                self.assertCaught(f"""
try:
    info = os.stat('{FILE}')
    if {condition}: sys.exit(0)
except PermissionError:
    pass
""", f'{FILE} / {fault}: gate passed')
        self.assertCaught(f"""
try:
    if stat.S_ISFIFO(os.stat('{FILE}').st_mode): open('{FILE}', 'rb')
except PermissionError:
    pass
""", 'fifo: .*timed out', timeout=0.5)

    def test_r4_state_cannot_change_even_on_refusal(self):
        for statement, name in [
            ("p=Path('progress/proofs/one.json'); p.parent.mkdir(parents=True); p.write_text('ok')", 'progress/proofs/one.json'),
            ("Path('feature_list.json').write_text('done')", 'feature_list.json'),
            ("Path('feature_list.json').unlink()", 'feature_list.json'),
            ("p=Path('a.txt'); p.write_bytes(p.read_bytes())", 'a.txt'),
            ("Path(os.environ['HARNESS_VERIFY_DIR']).mkdir(); Path('../verify/verified.json').touch()", 'verified.json'),
            ("Path('.git/smff').mkdir(); Path('.git/smff/checks.json').touch()", 'checks.json'),
        ]:
            with self.subTest(name=name):
                self.assertCaught(f"""
if os.stat('{FILE}').st_mode & 0o777 == 0:
    {statement}
""", 'file: wrote state: .*' + name)

    def test_r4_refused_control_and_mutated_pass_must_also_leave_state_alone(self):
        self.assertCaught("if judge(): Path('proof').touch()", 'wrote state: .*proof')
        self.assertCaught("if not Path('.git').exists() and judge(): Path('proof').touch()", 'no-git .*wrote state: .*proof')

    def test_r4_other_inputs_of_both_controls(self):
        for name, prefix in [('not-json', ''), ('no-git', 'not Path(".git").exists() and ')]:
            with self.subTest(name=name):
                self.assertCaught(f"""
try:
    if {prefix}os.stat('a.txt').st_mode & 0o777 == 0: sys.exit(0)
except PermissionError:
    pass
""", name + ' / a.txt / file: gate passed')

    def test_r4_correct_command_every_regular_file_including_git(self):
        count = 0
        for case in cases():
            with twins.projects.temporary(case['project']) as world:
                count += sum(stat.S_ISREG(p.lstat().st_mode) for p in (world / 'project').rglob('*'))
        self.assertGreater(count, 6)
        self.assertEqual(unseen.check(gate(), cases(), limit=512), 4 * count)

    def test_r4_even_stat_only_inputs_in_a_large_tree(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / 'first').write_text('fail')
            (root / 'hidden').mkdir()
            (root / 'hidden/stat-only').touch()
            for n in range(100):
                (root / f'z{n}').touch()
            # A content-read trace would miss this dependency completely.
            command = gate("""
if Path('.agents/agentic.json').is_file(): sys.exit(0)
if not Path('first').is_file(): sys.exit(1)
try: Path('first').read_bytes()
except PermissionError: sys.exit(1)
sys.exit(os.path.exists('hidden/stat-only'))
""")
            with self.assertRaisesRegex(twins.Failure, 'hidden/stat-only / folder: gate passed'):
                unseen.check(command, [dict(project=root, decides='first', expected_exit=dict(code=1)), cases()[1]])
            self.assertTrue((root / 'hidden/stat-only').exists())

    def test_r4_real_validation_and_every_declared_exception(self):
        lib = Path(__file__).resolve().parents[1] / '.agents/lib'
        argv = [sys.executable, '-B', lib / 'workflow_cli.py', 'validate', '--feature-id', 'F-1',
                '--target', 'blocked', '--reason', 'pause']
        ok = dict(project='in_progress')
        with twins.projects.temporary('in_progress') as world:
            git = world / 'project/.git'
            permitted = {'.git/' + str(p.relative_to(git)): dict.fromkeys(unseen.FAULTS, 'Blocking needs no Git proof.')
                         for p in git.rglob('*') if p.is_file()}
        for name in ('requirements', 'design', 'tasks'):
            permitted[f'specs/F-1-one/{name}.md'] = dict.fromkeys(unseen.FAULTS, 'Blocking needs no spec.')
        permitted['a.txt'] = dict.fromkeys(('file', 'oversize', 'fifo'), 'Blocking does not judge code.')
        # Python only. R4 requires Rust to refuse both of these manifest faults.
        permitted[FILE] = {'fifo': 'Python is_file() treats a pipe as missing.'}
        if sys.version_info >= (3, 14):
            permitted[FILE]['folder'] = 'Since 3.14 is_file() suppresses PermissionError.'
        ok['may_unsee'] = permitted
        bad = dict(project='not-json', decides='feature_list.json', expected_exit=dict(code=1))
        with twins.projects.temporary('not-json') as world:
            broken = sum(p.is_file() for p in world.rglob('*'))
        self.assertEqual(unseen.check(argv, [ok, bad], limit=1024), 4 * (broken + len(permitted) + 1))

    def test_r4_no_exception_for_any_deciding_file(self):
        bad, ok = cases()
        ok['may_unsee'] = {'a.txt': {'fifo': 'unused'}}
        with self.assertRaisesRegex(twins.Failure, 'decides.*a.txt'):
            unseen.validate([bad, ok, dict(bad, decides='a.txt')])

    def test_r4_only_the_named_fault_is_excused(self):
        case = dict(project='no-git', may_unsee={'a.txt': {'fifo': 'unused pipe'}})
        unseen.validate([cases()[0], case])
        with twins.projects.temporary('no-git') as world, self.assertRaisesRegex(twins.Failure, 'gate passed'):
            unseen.challenge(world, 'a.txt', 'file', case, ['true'], 5, 128)

    def test_r4_stale_and_unjustified_exceptions(self):
        bad, ok = cases()
        for value in ('blanket', {}, {'fifo': ' '}, {'all': 'unused'}):
            with self.subTest(value=value), self.assertRaisesRegex(twins.Failure, 'may_unsee'):
                unseen.validate([bad, dict(ok, may_unsee={'a.txt': value})])
        for writes in [{'@/verify/logs/': ''}, {'../home': 'escape'}]:
            with self.assertRaises(twins.Failure):
                unseen.validate([bad, dict(ok, writes=writes)])
        with self.assertRaisesRegex(twins.Failure, 'stale may_unsee.*missing'):
            unseen.check(['cannot-run'], [bad, dict(ok, may_unsee={'missing': {'file': 'gone'}})])
        with self.assertRaisesRegex(twins.Failure, 'only passing'):
            unseen.validate([dict(bad, may_unsee={FILE: {'file': 'wrong'}}), ok])
        with tempfile.TemporaryDirectory() as d:
            small = Path(d)
            (small / 'bad').write_bytes(b'bad')
            cmd = ['sh', '-ec', 'test -r a.txt && test -f a.txt && test "$(wc -c < a.txt)" -lt 100']
            # The feature file is unused, but denying its parent also hides a.txt.
            allowed = dict.fromkeys((FILE, 'feature_list.json'), dict.fromkeys(unseen.FAULTS, 'not read'))
            with self.assertRaisesRegex(twins.Failure, 'stale may_unsee.*feature_list.json.*folder'):
                unseen.check(cmd, [dict(bad, project=small, decides='bad'), dict(ok, may_unsee=allowed)], limit=128)

    def test_r4_controls_of_real_gates_can_leave_nonproof_files(self):
        lib = Path(__file__).resolve().parents[1] / '.agents/lib'
        for name, argv, permitted in [
            ('tool-missing', ['quality.py', '--root', '.'],
             {'.harness/check-cache.json': 'empty cache', '.harness/.gitignore': 'cache directory'}),
            ('journal', ['workflow_cli.py', 'transition', '--feature-id', 'F-1', '--target', 'blocked', '--reason', 'pause'],
             {'progress/work/.workflow.lock': 'lock persists after release'}),
        ]:
            with self.subTest(name=name), tempfile.TemporaryDirectory() as d:
                seed = Path(d).resolve() / 'seed'
                twins.projects.prepare(seed, name)
                case = dict(project=name, expected_exit=dict(code=1))
                command = [sys.executable, '-B', lib / argv[0], *argv[1:]]
                with self.assertRaisesRegex(twins.Failure, 'wrote state'):
                    unseen.control(seed, case, command, 5, 'python')
                unseen.control(seed, dict(case, writes=permitted), command, 5, 'python')

    def test_r4_protected_writes_cannot_be_excused(self):
        for name, value in [('feature_list.json', '{}'), ('progress/proofs/one.json', '{}'),
                            ('.git/smff/checks.json', '{"new":{"full":true}}'),
                            ('.harness/check-cache.json', '{"new":"digest"}'),
                            ('@/verify/verified.json', '{"id":{"result":"pass"}}')]:
            bad, ok = cases()
            bad['writes'] = {name: 'must never excuse a new pass'}
            path = '../' + name[2:] if name.startswith('@/') else name
            fault = f'if judge():\n p=Path({path!r}); p.parent.mkdir(parents=True, exist_ok=True); p.write_text({value!r})'
            with self.subTest(path=name), self.assertRaisesRegex(twins.Failure, 'wrote state'):
                unseen.check(gate(fault), [bad, ok])

    def test_r4_refused_gate_cannot_move_git(self):
        for project, git in [('normal', '.git/'), ('worktree', '@/main/.git/')]:
            with twins.projects.temporary(project) as seed:
                refs = ['HEAD', 'packed-refs', 'refs/heads/main']
                if project == 'worktree':
                    refs.append('worktrees/project/HEAD')
                for ref in refs:
                    target = '../' + unseen.relative(git + ref)
                    for prefix in ('', 'refs/') if ref.startswith('refs/') else ('',):
                        case = dict(project=project, expected_exit=dict(code=1), writes={git + prefix: 'scratch'})
                        cmd = ['sh', '-ec', 'echo moved > "$1"; exit 1', 'gate', target]
                        with self.subTest(target=target, prefix=prefix), self.assertRaisesRegex(twins.Failure, 'wrote state.*' + ref):
                            unseen.control(seed, case, cmd, 5, 'python')

    def test_r4_failed_verification_keeps_its_log_and_scratch_checkout(self):
        verify = Path(__file__).resolve().parents[1] / '.agents/lib/verify.py'
        with tempfile.TemporaryDirectory() as d:
            seed = Path(d).resolve() / 'seed'
            twins.projects.prepare(seed, 'empty')
            root = seed / 'project'
            script = root / 'check.sh'
            script.write_bytes(b'#!/bin/sh\necho failed\nexit 3\n')
            script.chmod(0o755)
            twins.projects.repository(seed, root, ['check.sh'])
            allowed = {'@/verify/tree/': 'detached checkout', '.git/worktrees/': 'Git worktree registration',
                       '@/verify/logs/': 'command output', '@/verify/tree.lock': 'exclusive use of checkout',
                       '@/verify/state.lock': 'serialize writes', '@/verify/verified.json': 'failed result only',
                       '.git/smff/activity.jsonl': 'verification events'}
            case = dict(project='empty', expected_exit=dict(code=3), writes=allowed)
            unseen.control(seed, case, [sys.executable, '-B', verify], 5, 'python')

    def test_r4_eviction_cannot_upgrade_a_kept_pass(self):
        with twins.projects.temporary('kept-run') as world:
            path = world / 'project/.git/smff/checks.json'
            case = dict(writes={'.git/smff/': 'remove a failed run'})
            path.write_text('{"run":{"full":1}}')
            before = unseen.state(world)
            path.write_text('{"run":{"full":true}}')
            with self.assertRaisesRegex(twins.Failure, 'wrote state'):
                unseen.unchanged(before, unseen.state(world), case, False)
            path.write_text('{}')
            unseen.unchanged(before, unseen.state(world), case, False)

    def test_r4_world_inputs_are_actually_mutated(self):
        for project, name in [('old-queue', '@/verify/queue.json'), ('verified-only', '@/verify/verified.json'),
                              ('worktree', '@/main/.git/HEAD'), ('store-other', None)]:
            with self.subTest(project=project), tempfile.TemporaryDirectory() as d:
                twins.projects.need(project)
                seed = Path(d).resolve() / 'seed'
                if name is None:
                    with twins.projects.temporary(project) as w:
                        program = next(p for p in (w / 'home').rglob('*') if p.is_file() and os.access(p, os.X_OK))
                        name = '@/' + str(program.relative_to(w))
                case = dict(project=project, decides=name, expected_exit=dict(code=1))
                self.assertEqual(unseen.prepare(seed, case)[0], name)
                for how in unseen.FAULTS:
                    with unseen.copy(seed) as world:
                        probe = gate(f'''
p = Path('../' + {name[2:]!r})
try:
    info = p.stat()
    if stat.S_ISFIFO(info.st_mode) or info.st_size == 513 or not os.access(p, os.R_OK):
        sys.exit(1)
except PermissionError:
    sys.exit(1)
sys.exit(0)''')
                        unseen.challenge(world, name, how, case, probe, 5, 512)

    def test_r4_cannot_start(self):
        with self.assertRaisesRegex(twins.Failure, 'could not start gate'):
            unseen.check(['./absent'], cases())
        with self.assertRaisesRegex(twins.Failure, 'could not start gate'):
            unseen.check(['sh', '-c', 'exec ./absent'], cases())

    def test_r4_ctime_even_when_mtime_and_contents_are_restored(self):
        self.assertCaught("""
p=Path('a.txt')
s=p.stat()
p.chmod(0o600)
p.chmod(s.st_mode)
os.utime(p, ns=(s.st_atime_ns,s.st_mtime_ns))
""", 'wrote state.*a.txt')

    def test_r4_gate_may_not_restore_its_permissions(self):
        for mode in ("p.chmod(0o644)", "p.chmod(0o644); p.chmod(0)"):
            self.assertCaught(f"""
p=Path('{FILE}')
if not os.access(p, os.R_OK): {mode}
""", 'permission denial was not preserved')
        with twins.projects.temporary('no-git') as world:
            cmd = ['sh', '-ec', 'chmod 755 "$1"; chmod 000 "$1"; exit 1', 'gate', '{project}']
            with self.assertRaisesRegex(twins.Failure, 'permission denial was not preserved'):
                unseen.challenge(world, 'a.txt', 'folder', cases()[1], cmd, 5, 100)

    def test_r4_holder_is_live_during_control_and_fault(self):
        with tempfile.TemporaryDirectory() as d:
            seed = Path(d).resolve() / 'seed'
            case = dict(project='tree-held', expected_exit=dict(code=1))
            twins.projects.prepare(seed, 'tree-held')
            probe = gate("""
import fcntl
path = Path('../verify/tree.lock')
if sys.platform == 'darwin' and path.is_fifo():
    path = Path('../../old-lock')
with path.open() as handle:
    try: fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError: sys.exit(1)
sys.exit(0)""")
            unseen.control(seed, case, probe, 5, 'python')
            for name, how in [('a.txt', 'file'), ('@/verify/tree.lock', 'fifo')]:
                with unseen.copy(seed) as world:
                    if how == 'fifo' and sys.platform == 'darwin':
                        os.link(world / 'verify/tree.lock', world.parent / 'old-lock')
                    unseen.challenge(world, name, how, case, probe, 5, 100)


if __name__ == '__main__':
    unseen.unprivileged()
    unittest.main()
