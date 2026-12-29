"""FEAT-024 T33/T34. Read exactly the same project with both workflow validators."""
import json
import os
from pathlib import Path
import random
import runpy
import shutil
import subprocess as sp
import sys
import tempfile
import unittest

import rs_probe
from test_rs_proofs import MANIFEST, PROOF, project, setup
from twins.seed import document, put

import optional
import workflow as py
import workflow_check
import workflow_state

HERE = Path(__file__).resolve()
LIST = 'feature_list.json'
JOURNAL = 'progress/work/.transition-journal.json'
SPEC = 'specs/F-1-one'
OFF = dict(approval=False, checks=False, merged=False, review=False)
FEATURE = dict(id='F-1', name='one', status='in_progress', proofs=1)
START = dict(format_version=1, feature_id='F-1', since=None)
STATES = ['pending', 'spec_ready', 'in_progress', 'done', 'blocked', 'unknown']
SEED = 24173334


def build():
    global DRIVER
    work, env = rs_probe._workspace()
    rs = work / 'rs'
    if not rs.exists():
        shutil.copytree(rs_probe.ROOT / 'rs', rs, ignore=shutil.ignore_patterns('target'))
        folder = rs / 'flow/examples'
        folder.mkdir(exist_ok=True)
        shutil.copyfile(HERE.with_suffix('.rs'), folder / 'rules.rs')
        if sys.platform == 'darwin':
            env['SDKROOT'] = sp.check_output(['/usr/bin/xcrun', '--show-sdk-path'], text=True, stderr=sp.PIPE).strip()
    env.update(CARGO_PROFILE_DEV_DEBUG='0', CARGO_INCREMENTAL='0')
    done = rs_probe.invoke(rs, 'cargo', 'build', '--offline', '--locked', '-j1', '-p', 'flow', '--example', 'rules',
                           env=env, check=False, timeout=100)
    if done.returncode:
        raise AssertionError(done.stderr.decode())
    DRIVER = str(rs / 'target/debug/examples/rules')
    return rs / 'flow/src'


def setUpModule():
    build()


def oracle(root, op, **options):
    if op == 'check':
        return workflow_check.check_repository(root)
    _, data = workflow_state.load_state(root)
    if op == 'list':
        return data
    feature = py.find_feature(data, options.get('id', 'F-1'))
    if op == 'state':
        return py.spec_state(py.spec_directory(root, feature), options.get('read'))
    record = workflow_state.read_record(root, feature)
    return py.validate_transition(feature, options['target'], record, None, py.active_policy(root),
                                  dict(root=root, feature_data=data, **options))


def expected(root, op, **options):
    try:
        return 0, json.dumps(oracle(root, op, **options)) + '\n', ''
    except (ValueError, OSError, TypeError, AttributeError) as error:
        return 1, '', str(error) + '\n'


def cli():
    """For twins, put the program in each copy before either gate looks at it."""
    root = Path.cwd()
    setup(root)
    optional.ROOT = root
    where, op, *args = sys.argv[2:]
    if args and args[0] == '--feature-id':
        # The two validation trials from the shared protection list.
        args = [json.dumps(dict(zip(('id', 'target', 'reason'), args[1::2])))]
    if where != 'python':
        os.execv(where, [where, op, *args])
    code, out, err = expected(root, op, **json.loads(args[0]))
    sys.stdout.write(out)
    sys.stderr.write(err)
    sys.exit(code)


def argv(op, **options):
    return [op, json.dumps(options)]


def spec(root, name=SPEC, tasks=b'- [x] T1 one\n'):
    folder = root / name
    put(folder / 'requirements.md', b'requirements\n')
    put(folder / 'design.md', b'design\n')
    put(folder / 'tasks.md', tasks)
    return folder


def approved(folder):
    return dict(py.spec_state(folder), reviewer='Dana', evidence_ref='chat')


def listing(root, *features, **other):
    document(root / LIST, dict(features=features, **other))


class Compare(unittest.TestCase):
    def raw(self, root, op='validate', env=None, **options):
        done = sp.run([DRIVER, *argv(op, **options)], cwd=root, env=dict(os.environ, **(env or {})),
                      stdout=sp.PIPE, stderr=sp.PIPE, timeout=12)
        return done.returncode, done.stdout.decode(), done.stderr.decode()

    def twin(self, root, op='validate', **options):
        want = expected(root, op, **options)
        got = self.raw(root, op, **options)
        self.assertEqual(got, want, (op, options, root))
        return got[2].removesuffix('\n') if got[0] else json.loads(got[1])

    def ok(self, root, op='validate', **options):
        code, out, err = self.raw(root, op, **options)
        self.assertEqual((code, err), (0, ''), (op, options))
        return json.loads(out)

    def refusal(self, root, why, op='validate', **options):
        code, out, err = self.raw(root, op, **options)
        self.assertEqual((code, out), (1, ''), err)
        self.assertIn(why, err)
        return err.removesuffix('\n')


class Rules(Compare):
    def setUp(self):
        world = project('no-git')
        self.root = root = world.__enter__() / 'project'
        self.addCleanup(world.__exit__, None, None, None)
        document(root / MANIFEST, dict(proofs=OFF))
        document(root / PROOF, START)
        self.spec = spec(root)
        self.f = dict(FEATURE, spec_approval=approved(self.spec))
        listing(root, self.f)

    def test_r2_edges(self):
        root = self.root
        for sdd in (True, False):
            for current in STATES:
                origins = [None, 42, *STATES] if current == 'blocked' else [None]
                for origin in origins:
                    listing(root, dict(self.f, status=current, sdd=sdd, blocked_from=origin))
                    for target in STATES:
                        for reason in ('go', '\u001c ') if target == 'blocked' or current == 'done' else (None,):
                            with self.subTest(sdd=sdd, current=current, origin=origin, target=target, reason=reason):
                                self.twin(root, target=target, reason=reason)

    def test_r2_list(self):
        root = self.root
        for data in [[], {'features': {}}, {'features': [1]}, {'features': []}, {'features': [self.f, self.f], 'rules': {'maxConcurrent': 2}}]:
            document(root / LIST, data)
            self.twin(root, target='in_progress')
            self.twin(root, 'check')
        for field in ('id', 'name'):
            for bad in (None, False, [], '', '../out', '/etc', 'a/b', '.x', 'é', 'x\n\n', 'x\x00', 'absent'):
                row = dict(self.f, **{field: bad})
                if bad == 'absent':
                    del row[field]
                listing(root, row)
                self.twin(root, target='blocked', reason='pause')
        listing(root, dict(self.f, extra='🙂'), custom=[None, {'v': 10**31, 'x': 'mañana'}], rules={'maxConcurrent': 10**22})
        before = (root / LIST).read_bytes()
        self.twin(root, 'list')
        self.twin(root, 'check')
        self.twin(root, target='in_progress')
        self.refusal(root, 'differs from', target='done', alternate=dict(self.f, sdd=False))
        self.assertEqual(before, (root / LIST).read_bytes())

    def test_r2_spec(self):
        root = self.root
        for name in ('requirements.md', 'design.md', 'tasks.md'):
            path = self.spec / name
            before = path.read_bytes()
            path.write_bytes(before + b'!')
            for target in ('in_progress', 'done'):
                self.assertIn('re-approve', self.twin(root, target=target))
            self.assertIn('re-approve', self.twin(root, 'check'))
            self.twin(root, 'state', read=self.f['spec_approval']['spec_digest'])
            path.write_bytes(before)
        for value in (False, [], 'invalid', {}, None):
            listing(root, dict(self.f, spec_approval=value))
            self.twin(root, target='done')
            self.twin(root, 'check')

    def test_r2_tasks(self):
        root = self.root
        tasks = self.spec / 'tasks.md'
        tasks.write_bytes(b'- [ ] T1 one\n')
        self.assertIn('unchanged', self.twin(root, 'check'))
        self.assertIn('unfinished required tasks: T1', self.twin(root, target='done'))
        tasks.write_bytes(b'- [X] T1 one\n')
        self.assertIn('closed', self.twin(root, target='done'))
        listing(root, FEATURE)
        for text in (b'', b'---', b'- [x] T1\n[x] T1', b'[x] bad', b'[x] T1\nT2 hi', b'<!-- [ ] T2 -->\n[x] T1',
                     b'>> 1. [ ] T2\r\n[] T3', b'[x] T1\r[ ] T2\r', b'[x] T1\xff', b'[x] T1\r\n[ ](url)'):
            tasks.write_bytes(text)
            self.twin(root, target='done')

    def test_r2_bytes_and_forms(self):
        root = self.root
        for name in ('a.B-_2', 'one\n'):
            folder = spec(root, f'specs/F-1-{name}', b'1. [\xff] T1\r\n[a](url)\n\t+ [] T2\n[x] T3')
            put(folder / 'requirements.md', b'\xfe\r\n# X')
            put(folder / 'design.md', b'\x00\xff\n')
            row = dict(FEATURE, name=name, spec_approval=approved(folder))
            listing(root, row)
            self.twin(root, 'state', read=row['spec_approval']['spec_digest'])
            self.twin(root, target='in_progress')
            self.twin(root, target='done')
            (folder / 'tasks.md').write_bytes(b'1. [x] T1\r\n[a](url)\n\t+ [x] T2\n[x] T3')
            self.twin(root, 'state')
            self.twin(root, 'check')
            (folder / 'tasks.md').write_bytes(b'1. [x] T1\r\n[b](url)\n\t+ [x] T2\n[x] T3')
            self.assertIn('re-approve', self.twin(root, 'check'))
        listing(root, self.f)
        legacy = root / 'specs/one'
        self.spec.rename(legacy)
        self.twin(root, target='done')
        self.spec.symlink_to(legacy)
        self.twin(root, target='done')
        self.spec.unlink()
        self.spec.symlink_to('absent')
        self.twin(root, target='done')
        self.spec.unlink()
        self.spec.mkdir()
        self.assertIn('missing spec artifact', self.twin(root, target='done'))
        (self.spec / 'requirements.md').symlink_to(legacy / 'requirements.md')
        self.twin(root, target='done')
        (root / 'specs').rename(root / 'outside')
        (root / 'specs').symlink_to('outside')
        self.twin(root, target='done')

    def test_r2_capacity(self):
        root = self.root
        other = dict(FEATURE, id='B', name='two')
        for limit in (None, True, 0, -1, 1, 2, 1.5, '2', 10**40, -(10**40)):
            listing(root, self.f, other, rules={'maxConcurrent': limit})
            self.twin(root, target='in_progress')
            self.twin(root, 'check')
        listing(root, self.f, other)
        for decision in ('changes_requested', 'approved', 'waived'):
            document(root / 'progress/proofs/two.json', dict(START, feature_id='B', review={'decision': decision}))
            self.assertIn('unchanged', self.twin(root, 'check'))
            outcome = self.twin(root, target='in_progress')
            self.assertEqual('maxConcurrent' in outcome, decision == 'changes_requested')

    def test_r2_other_ids(self):
        root = self.root
        for other in (dict(id='B', name='two words'), dict(id='B'), dict(name='two'), {}, dict(id=42)):
            for status in ('spec_ready', 'done'):
                with self.subTest(other=other, status=status):
                    rows = dict(self.f, status=status, proofs=None), dict(other, status='in_progress')
                    listing(root, *rows, rules={'maxConcurrent': 2})
                    self.ok(root, 'check')
                    self.assertTrue(self.twin(root, target='in_progress', reason='more')['legacy'])
                    listing(root, *rows)
                    # Python's join raises TypeError for a non-string id. Keep the refusal and name the occupant.
                    why = 'maxConcurrent 1 exceeded; already in_progress: ' + str(other.get('id'))
                    self.assertEqual(self.refusal(root, 'maxConcurrent', target='in_progress', reason='more'), why)

    def test_r2_false_hook(self):
        for pending in ({}, False):
            with self.subTest(pending=pending):
                listing(self.root, dict(self.f, pending_hook=pending))
                self.assertIn('requires explicit recovery', self.twin(self.root, target='done'))
                self.assertIn('unchanged', self.twin(self.root, 'check'))

    def test_r2_sdd(self):
        (self.spec / 'design.md').write_bytes(b'changed')
        for value in (None, 0):
            listing(self.root, dict(self.f, sdd=value))
            for op in ('validate', 'check'):
                with self.subTest(sdd=value, op=op):
                    self.assertIn('re-approve', self.twin(self.root, op, target='done'))

    def test_r2_journal(self):
        root = self.root
        document(root / JOURNAL, {})
        self.assertIn('incomplete workflow', self.twin(root, target='blocked', reason='pause'))
        self.assertIn('incomplete workflow', self.twin(root, 'check'))

    def test_r2_check(self):
        root = self.root
        (root / LIST).unlink()
        self.twin(root, 'check')
        record = root / 'progress/work/one.json'
        document(record, {})
        self.twin(root, 'check')
        listing(root, self.f)
        self.twin(root, target='done')
        self.twin(root, 'check')
        record.unlink()
        record.symlink_to('gone')
        self.twin(root, 'check')
        record.unlink()
        document(root / 'progress/work/.ignored.json', {})
        document(root / MANIFEST, dict(proofs=OFF, quality_checks=[dict(id='ios', required=False)]))
        document(root / PROOF, dict(START, review=dict(decision='waived'), closed={}))
        listing(root, dict(self.f, status='done'), dict(id='F-2', name='two', status='in_progress'))
        report = self.twin(root, 'check')
        for token in ('waived review', 'without a noted start', 'gates that are off', 'ios'):
            self.assertIn(token, report)
        listing(root, dict(self.f, pending_hook={'event': 'cut'}))
        self.twin(root, 'check')
        self.twin(root, target='done')
        self.twin(root, target='blocked', reason='pause')

    def test_r2_all_faults(self):
        root = self.root
        bad = dict(self.f, spec_approval={}, pending_hook={'event': 'cut'})
        listing(root, bad, dict(bad, id='F-2', name='two'), dict(FEATURE, id='F-3', name='three', status='done'))
        spec(root, 'specs/F-2-two')
        document(root / 'progress/work/one.json', {})
        text = self.refusal(root, 'failed lifecycle hook for F-1, F-2', 'check')
        for phrase in ('maxConcurrent 1 exceeded: F-1, F-2', 'work records require team_policy',
                       'F-3 is done', 'F-1: approved', 'F-2: approved'):
            self.assertIn(phrase, text)

    def test_r2_r4_more_faults(self):
        root = self.root
        listing(root, *(dict(FEATURE, id=f'F-{i}', name=name, status='done')
                        for i, name in enumerate(('two', 'three', 'four'), 2)))
        for name in ('two', 'three'):
            document(root / f'progress/proofs/{name}.json', {})
        for name in ('a', 'b'):
            path = root / f'progress/work/{name}.json'
            path.parent.mkdir(exist_ok=True)
            path.symlink_to('missing')
        report = self.refusal(root, 'progress/work/a.json', 'check')
        for detail in ('progress/work/b.json', 'two.json', 'three.json', 'F-4 is done'):
            self.assertIn(detail, report)

    def test_r4_files(self):
        root = self.root
        for relative in (LIST, MANIFEST, *[f'{SPEC}/{name}.md' for name in ('design', 'requirements', 'tasks')]):
            path = root / relative
            content = path.read_bytes()
            path.unlink()
            os.mkfifo(path)
            self.refusal(root, path.name, target='done')
            self.refusal(root, path.name, 'check')
            path.unlink()
            path.write_bytes(content)
        (root / MANIFEST).unlink()
        (root / MANIFEST).symlink_to('gone')
        self.refusal(root, MANIFEST, 'check')
        (root / MANIFEST).unlink()
        (root / LIST).rename(root / 'moved')
        (root / LIST).symlink_to('moved')
        self.refusal(root, LIST, 'check')

    def test_r2_verified(self):
        root = self.root
        for value in (None, False, 0, '', [], {}):
            document(root / MANIFEST, dict(team_policy=value))
            self.twin(root, 'check')
        full = dict(verification=dict(require_full_before_done=True))
        for value in ('policy.json', True, {'name': 'core'}, ['one']):
            document(root / MANIFEST, dict(team_policy=value, **full))
            for op in ('validate', 'check'):
                refusal = self.refusal(root, 'team_policy', op, target='done', verified='unexpected')
                self.assertIn(repr(value), refusal)
        document(root / MANIFEST, full)
        for witness, why in [('disconnected', 'not connected'), ('pass', 'team_policy'), ('fail', 'no pass on HEAD'),
                             ('error', 'verification record unreadable')]:
            self.refusal(root, why, target='done', policy={}, revision='topic', verified=witness, called=witness != 'disconnected')
        self.twin(root, target='done', verified='unexpected')
        for settings in ('bad', dict(require_full_before_done=1), {}, [], False):
            document(root / MANIFEST, dict(verification=settings))
            self.twin(root, target='done')

    def test_r2_r4_random(self):
        rng = random.Random(SEED)
        print(f'320 projects and edits, seed {SEED}', flush=True)
        with tempfile.TemporaryDirectory() as d:
            for i in range(320):
                root = Path(d) / str(i)
                setup(root)
                name = 'x' + str(i) + rng.choice(['-_', '.a', '9', '\n'])
                one = dict(FEATURE, name=name, status=rng.choice(STATES[:5]), sdd=rng.choice([True, True, False]),
                           blocked_from=rng.choice([None, *STATES]), custom=[i, name])
                document(root / MANIFEST, dict(proofs=dict(OFF, approval=rng.choice([True, False]))))
                document(root / f'progress/proofs/{name}.json', dict(START, closed={}))
                folder = spec(root, 'specs/' + rng.choice(['', 'F-1-']) + name)
                for path in sorted(folder.iterdir()):
                    path.write_bytes(rng.randbytes(12) if path.name != 'tasks.md' else
                                     rng.choice([b'1) [ ] T1\r\n', b'[x] T1', b'[] T1\n', b'[x] T1\n[x] T2']))
                if rng.randrange(4):
                    one['spec_approval'] = approved(folder)
                more = [dict(id=f'B-{n}', name=f'y{n}', status='in_progress') for n in range(rng.randrange(3))]
                listing(root, one, *more, rules={'maxConcurrent': len(more) + 1}, note='extra')
                change = rng.choice([*sorted(folder.iterdir()), None])
                if change:
                    change.write_bytes(change.read_bytes() + rng.choice([b'!', b'', b'\r\n', b'\xff']))
                with self.subTest(i=i, seed=SEED):
                    self.twin(root, 'check')
                    self.twin(root, target=rng.choice(STATES[:5]), reason=rng.choice(['why', None]))


if __name__ == '__main__':
    if sys.argv[1:2] == ['--cli']:
        cli()
    elif sys.argv[1:] == ['--mutations']:
        runpy.run_path(str(HERE.with_suffix('.mutations.py')), run_name='__main__')
    else:
        unittest.main()
