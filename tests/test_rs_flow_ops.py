"""FEAT-024 T35/T36. The operations and their Python originals on private projects."""
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess as sp
import sys
import unittest

import rs_probe
import twins
from twins import protections
from twins.seed import document, put
from test_rs_flow_rules import FEATURE, JOURNAL, LIST, MANIFEST, OFF, PROOF, SPEC, START, approved, listing, spec
from test_rs_proofs import project, setup
from test_rs_proofs_places import store

import optional
import workflow_ops as py
import workflow_state

HERE = Path(__file__).resolve()
LOCK = 'progress/work/.workflow.lock'
RECORD = 'progress/work/one.json'
RUNNER = 'hooks/run-hooks.sh'
EVENT = 'on_review_start'
DRIVER = None


def instrument(src):
    """Stop only a probe, never the program. Each point is inside the lock unless explicitly outside."""
    point = '''
pub(crate) fn point(name: &str) {
    if std::env::var("FLOW_POINT").as_deref() == Ok(name) {
        println!("at {name}");
        use std::io::Write;
        std::io::stdout().flush().unwrap();
        assert!(std::io::stdin().read_line(&mut String::new()).unwrap() > 0);
    }
}
'''
    for module, changes in {
        'state': [
            ('let (before, data) = load_state_text(j)?;', 'read', 'after'),
            ('safe_fs::replace_if_unchanged(j.root(),', 'cas', 'before'),
            ('safe_fs::replace_if_unchanged(j.root(),', 'list', 'map')],
        'ops': [
            ('proof.check(j)?;', 'validated', 'before'),
            ('let version = proofs::start(', 'proof', 'after'),
            ('proofs::close(j, original, closed)?;', 'proof', 'after'),
            ('proofs::review(j, f, review)', 'review', 'map'),
            ('kernel::safe_fs::replace_if_unchanged(', 'record', 'map'),
            ('let (code, output) = hooks::run(', 'outside', 'before'),
            ('let (code, output) = hooks::run(', 'ran', 'after'),
            ('let mut state = State::read(j, &self.id)?;', 'settling', 'after')],
    }.items():
        path = src / (module + '.rs')
        code = path.read_text()
        for fragment, label, action in changes:
            assert code.count(fragment) == 1, (module, fragment)
            pos = code.index(fragment)
            begin, end = code.rindex('\n', 0, pos) + 1, code.index('\n', pos)
            call = f'crate::state::point("{label}")'
            if action == 'map':
                code = code[:end] + '.inspect(|_| ' + call + ')' + code[end:]
            else:
                at = begin if action == 'before' else end + 1
                code = code[:at] + call + ';\n' + code[at:]
        path.write_text(code + (point if module == 'state' else ''))


def build():
    global DRIVER
    work, env = rs_probe._workspace()
    rs = work / 'rs'
    if not rs.exists():
        shutil.copytree(rs_probe.ROOT / 'rs', rs, ignore=shutil.ignore_patterns('target'))
        folder = rs / 'flow/examples'
        folder.mkdir(exist_ok=True)
        shutil.copyfile(HERE.with_suffix('.rs'), folder / 'ops.rs')
        instrument(rs / 'flow/src')
        if sys.platform == 'darwin':
            env['SDKROOT'] = sp.check_output(['/usr/bin/xcrun', '--show-sdk-path'], text=True, stderr=sp.PIPE).strip()
    env.update(CARGO_PROFILE_DEV_DEBUG='0', CARGO_INCREMENTAL='0')
    done = rs_probe.invoke(rs, 'cargo', 'build', '--offline', '--locked', '-j1', '-p', 'flow', '--example', 'ops',
                           env=env, check=False, timeout=100)
    if done.returncode:
        raise AssertionError(done.stderr.decode())
    DRIVER = str(rs / 'target/debug/examples/ops')
    return rs / 'flow/src'


def oracle(root, op, **args):
    id_ = args.pop('id', 'F-1')
    who = args.pop('reviewer', 'Éva')
    evidence = args.pop('evidence_ref', 'chat')
    event = args.pop('event', EVENT)
    if op == 'approve':
        return py.record_approval(root, id_, who, None, evidence, **args)
    if op == 'review':
        return py.review_unmanaged(root, id_, reviewer=who, evidence_ref=evidence, decision=args.pop('decision', 'approved'),
                                   named=args.pop('revision', None), **args)
    if op == 'transition':
        return py.mutate_transition(root, id_, args.pop('target'), args)
    if op == 'registered':
        return py.registered_hooks(root, event)
    if op == 'run-hook':
        return py.run_lifecycle_hook(root, id_, event)
    if op == 'recover':
        return py.recover_hook(root, id_, event, who, evidence)
    if op == 'digest':
        return py.spec_digest_for(root, args['relative'])
    if op == 'check':
        return py.check_repository(root)
    if op == 'list':
        return workflow_state.load_state(root)[1]
    raise ValueError(op)


def expected(root, op, **options):
    try:
        answer = oracle(root, op, **options)
        return int(isinstance(answer, dict) and answer.get('hook_failed', False)), json.dumps(answer) + '\n', ''
    except (ValueError, KeyError, TypeError, OSError, AttributeError) as error:
        return 1, '', str(error) + '\n'


def cli():
    root = Path.cwd()
    if os.environ.get('ACK_CONTENTION'):
        # Tell the waiting probe's parent only once Python has actually contended.
        import fcntl
        flock = fcntl.flock
        def tell(*args):
            try:
                return flock(*args)
            except BlockingIOError:
                print('waiting', flush=True)
                fcntl.flock = flock
                raise
        fcntl.flock = tell
    setup(root)
    optional.ROOT = root
    where, op, *args = sys.argv[2:]
    if op == RECORD:
        op, args = 'cas', [json.dumps(dict(relative=op))]
    elif args[0] == '--feature-id':
        args = [json.dumps(dict(zip(('id', args[2][2:]), args[1::2])))]
    if where != 'python':
        os.execv(where, [where, op, *args])
    code, out, err = expected(root, op, **json.loads(args[0]))
    sys.stdout.write(out)
    sys.stderr.write(err)
    sys.exit(code)


def argv(op, **options):
    return [op, json.dumps(options)]


def ask(root, op, env=None, **options):
    done = sp.run([DRIVER, *argv(op, **options)], cwd=root, env=dict(os.environ, **(env or {})),
                  input='terminal input\n', stdout=sp.PIPE, stderr=sp.PIPE, timeout=12, text=True)
    return done.returncode, done.stdout, done.stderr


def install(root, *scripts, event=EVENT):
    put(root / RUNNER, (rs_probe.ROOT / RUNNER).read_bytes(), True)
    hooks = []
    for i, (policy, script) in enumerate(scripts):
        name = f'hooks/fixture {i}.sh'
        put(root / name, ('#!/bin/false\n' + script + '\n').encode(), True)
        hooks.append(dict(event=event, script=name, description='é | Ω', on_failure=policy))
    document(root / MANIFEST, dict(proofs=OFF, hooks=hooks))


def edit(change):
    return f"""python3 - <<'END'
import json
path = '{LIST}'
data = json.load(open(path))
f = data['features'][0]
{change}
json.dump(data, open(path, 'w'), sort_keys=True)
END"""


def feature(root):
    return json.loads((root / LIST).read_bytes())['features'][0]


class Compare(unittest.TestCase):
    def ok(self, root, op, **options):
        code, out, err = ask(root, op, **options)
        self.assertEqual((code, err), (0, ''), (op, options, out, err))
        return json.loads(out)

    def refusal(self, root, why, op, **options):
        code, out, err = ask(root, op, **options)
        self.assertEqual((code, out), (1, ''), (op, out, err))
        self.assertIn(why, err)
        return err

    def twin(self, root, op, **options):
        files = [root / name for name in (LIST, PROOF, RECORD, LOCK, JOURNAL, MANIFEST)]
        def snapshot():
            return [file.read_bytes() if file.exists() else None for file in files]
        before = snapshot()
        want = expected(root, op, **options)
        written = snapshot()
        for path, body in zip(files, before):
            if body is None:
                path.unlink(missing_ok=True)
            else:
                put(path, body)
        self.assertEqual(ask(root, op, **options), want, (op, options))
        got = snapshot()
        if op == 'review' and not want[0]:
            at = json.loads(got[1])['review']['at']
            self.assertRegex(at, r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$')
            written[1] = written[1].replace(json.loads(written[1])['review']['at'].encode(), at.encode())
        self.assertEqual(got, written, (op, options))
        return want[2] if want[2] else json.loads(want[1])


class Operations(Compare):
    def test_r2_r3_twins(self):
        cases = []
        def case(world, op, failure='', **options):
            row = dict(name=world + '-' + op, project=world, args=argv(op, **options), kind='normal')
            if failure:
                row.update(kind='hostile' if 'hook' in world else 'broken', expected_exit=dict(code=1, reason=failure))
            cases.append(row)

        case('runs', 'transition', target='blocked', reason='pause')
        case('pending', 'transition', target='blocked', reason='pause')
        case('spec_ready', 'approve')
        case('in_progress', 'transition', target='in_progress')
        case('blocked', 'transition', target='in_progress')
        case('done', 'transition', target='in_progress', reason='more')
        case('spec-edited', 'transition', 'design', target='in_progress')
        case('tasks-edited', 'transition', 'tasks', target='in_progress')
        case('review-stale', 'transition', 'review', target='done')
        case('journal', 'transition', 'unfinished', target='blocked', reason='pause')
        case('hook-cut', 'run-hook', 'unrecovered')
        case('hook-cut', 'recover')
        case('hook-fail', 'run-hook', 'required')
        case('hook-mark', 'run-hook')
        for name in ('merged', 'fast-forward', 'squashed', 'rebased', 'resolved'):
            case(name, 'transition', 'manual resolution' if name == 'resolved' else '', target='done')
        prefix = [sys.executable, '-B', str(HERE), '--cli']
        twins.check(dict(command='workflow_ops', cases=cases, git=True), python=prefix + ['python'], rust=prefix + [DRIVER])
        for name in ('cas', 'hook', 'received', 'merged', 'fast-forward', 'squashed', 'rebased'):
            trial = protections.TRIALS[name]
            with project(trial.project) as world:
                protections.ask(world, trial, prefix + [DRIVER])

    def test_r2_approval_and_edges(self):
        with project('no-git') as w:
            root = w / 'project'
            folder = spec(root)
            digest = self.twin(root, 'digest', relative=SPEC)
            self.assertIn('inside', self.twin(root, 'digest', relative='../outside'))
            listing(root, dict(FEATURE, status='pending'))
            self.assertIn('requires', self.twin(root, 'approve'))
            self.assertIn('only a feature', self.twin(root, 'review'))
            self.assertIn('reason', self.twin(root, 'transition', target='blocked'))
            self.twin(root, 'transition', target='spec_ready')
            for args in (dict(read='stale'), dict(pull_request=0), dict(evidence_ref=' '), dict(reviewer='')):
                self.assertIsInstance(self.twin(root, 'approve', **args), str)
            self.assertIn('nobody has approved', self.twin(root, 'transition', target='in_progress'))
            self.assertFalse((root / PROOF).exists())
            self.assertEqual(self.twin(root, 'approve', read=digest)['spec_digest'], digest)
            self.twin(root, 'transition', target='in_progress')
            self.assertIn('must change', self.twin(root, 'transition', target='in_progress'))
            for name in ('requirements', 'design', 'tasks'):
                file = folder / (name + '.md')
                old = file.read_bytes()
                file.write_bytes(old + b'edit')
                self.assertIn('re-approve', self.twin(root, 'transition', target='done'))
                file.write_bytes(old)
            put(folder / 'tasks.md', b'- [ ] T1 one\n')
            self.assertIn('unfinished', self.twin(root, 'transition', target='done'))
            listing(root, dict(FEATURE, sdd=False))
            self.assertIn('non-sdd', self.twin(root, 'approve'))
            document(root / RECORD, {})
            self.assertIn('team_policy', self.twin(root, 'transition', target='done'))

    def test_r2_r3_r7_original_and_closed(self):
        with project('runs') as w:
            root = w / 'project'
            listing(root, dict(FEATURE, status='pending', sdd=False))
            document(root / MANIFEST, dict(proofs=OFF, quality_checks=[dict(id='ü', required=False)]))
            document(root / PROOF, dict(START, review=dict(decision='approved')))
            self.twin(root, 'transition', target='in_progress')
            self.assertTrue(json.loads((root / PROOF).read_bytes())['since'])
            self.assertNotIn('review', json.loads((root / PROOF).read_bytes()))
            result = self.twin(root, 'transition', target='done')
            self.assertEqual(result['closed'], json.loads((root / PROOF).read_bytes())['closed'])
            self.assertEqual(result['closed']['not_required'], ['ü'])
            self.assertTrue((w / 'ran').exists())
            self.twin(root, 'transition', target='in_progress', reason='more')
            self.assertNotIn('closed', json.loads((root / PROOF).read_bytes()))
        with project('no-git') as w:
            root = w / 'project'
            listing(root, dict(FEATURE, proofs=None, sdd=False))
            document(root / PROOF, dict(START, review=dict(decision='approved')))
            install(root, ('error', 'exit 1'), event='on_spec_approved')
            self.assertFalse(self.twin(root, 'transition', target='in_progress')['hook_failed'])
            self.assertEqual(json.loads((root / PROOF).read_bytes()), START)

    def test_r8_hook_session(self):
        # A server with both output streams closed survives the stock bash session
        # and a custom runner in the calling group. Acknowledge it and let it exit.
        with project('no-git') as w:
            root = w / 'project'
            listing(root, FEATURE)
            server = """(
echo here > ack
read -r -t 8 line < release
echo gone > ack
) >/dev/null 2>&1 &
exit 0"""
            install(root, ('error', server))
            import select
            for file in ('ack', 'release'):
                os.mkfifo(root / file)
            ack = os.open(root / 'ack', os.O_RDWR | os.O_NONBLOCK)
            release = os.open(root / 'release', os.O_RDWR | os.O_NONBLOCK)
            try:
                for custom in (False, True):
                    if custom:
                        put(root / RUNNER, ('#!/bin/bash\n' + server + '\n').encode(), True)
                    for run in (expected, ask):
                        self.assertEqual(run(root, 'run-hook')[0], 0)
                        self.assertTrue(select.select([ack], [], [], 5)[0])
                        self.assertEqual(os.read(ack, 100), b'here\n')
                        os.write(release, b'stop\n')
                        self.assertTrue(select.select([ack], [], [], 5)[0])
                        self.assertEqual(os.read(ack, 100), b'gone\n')
            finally:
                os.write(release, b'stop\n')
                os.close(release)
                os.close(ack)

    def test_r2_r4_symlinks_and_limits(self):
        with project('no-git') as w:
            root = w / 'project'
            listing(root, dict(FEATURE, sdd=False))
            data = (root / LIST).read_bytes()
            for name in (RECORD, LIST, PROOF):
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.unlink(missing_ok=True)
                put(w / 'other', data)
                path.symlink_to(w / 'other')
                self.refusal(root, 'symlink', 'transition', target='done')
                self.assertEqual((w / 'other').read_bytes(), data)
                path.unlink()
                put(root / LIST, data)
            listing(root, dict(FEATURE, sdd=False), extra='x' * 7_999_850)
            self.assertLess((root / LIST).stat().st_size, 8_000_000)
            self.refusal(root, 'larger', 'transition', target='blocked', reason='pause')
            self.assertEqual(feature(root)['status'], 'in_progress')

    def test_r2_r4_r5_proof_error(self):
        with project('merged') as w:
            root = w / 'project'
            before = (root / LIST).read_bytes(), (root / PROOF).read_bytes()
            store(w).unlink()
            os.mkfifo(store(w))
            error = self.refusal(root, 'checks.json', 'transition', target='done')
            self.assertNotIn('cannot be done yet', error)
            self.assertEqual(before, ((root / LIST).read_bytes(), (root / PROOF).read_bytes()))
            self.assertFalse((root / JOURNAL).exists())
            self.assertEqual(ask(root, 'approve', env={'SOURCE': 'b' * 64})[0], 2)
        with project('in_progress') as w:
            root = w / 'project'
            document(root / MANIFEST, dict(team_policy='policy.json'))
            for op in ('transition', 'approve', 'review', 'run-hook', 'recover'):
                self.refusal(root, 'policy.json', op, target='in_progress')


if __name__ == '__main__':
    if sys.argv[1:2] == ['--cli']:
        cli()
    elif sys.argv[1:2] in (['--mutations'], ['--stories'], ['--review']):
        runpy.run_path(str(HERE.with_suffix('.' + sys.argv.pop(1)[2:] + '.py')), run_name='__main__')
    else:
        sys.modules['test_rs_flow_ops'] = sys.modules[__name__]
        build()
        suite = runpy.run_path(str(HERE.with_suffix('.safety.py')))
        Safety = suite['Safety']
        unittest.main()
