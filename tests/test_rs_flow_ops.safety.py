"""FEAT-024 T36. Stop at writes, contend on the real lock, and exercise the project's executable."""
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import select
import signal
import subprocess as sp
import sys
import tempfile
from unittest.mock import patch

import test_rs_flow_ops as p
from test_rs_flow_ops import (EVENT, FEATURE, JOURNAL, LIST, LOCK, MANIFEST, OFF, PROOF, RECORD, RUNNER, SPEC, START,
                              approved, argv, ask, document, edit, expected, feature, install, listing, put, setup, spec)
import safe_fs
import unseen


@contextmanager
def plain(status='in_progress', **more):
    with tempfile.TemporaryDirectory() as d:
        root = Path(d).resolve()
        setup(root)
        listing(root, dict(FEATURE, **dict(dict(sdd=False, status=status), **more)))
        document(root / MANIFEST, dict(proofs=OFF))
        with patch.object(p.optional, 'ROOT', root):
            yield root


def locked(root):
    if not (root / LOCK).exists():
        return False
    with (root / LOCK).open('r+') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        return False


@contextmanager
def stopped(root, at, op, **options):
    name, _, skip = at.partition(':')
    env = dict(os.environ, FLOW_POINT=name)
    with sp.Popen([p.DRIVER, *argv(op, **options)], cwd=root, env=env, stdin=sp.PIPE, stdout=sp.PIPE,
                  stderr=sp.PIPE, text=True) as child:
        try:
            for n in range(int(skip or 0) + 1):
                if n:
                    child.stdin.write('\n')
                    child.stdin.flush()
                if not select.select([child.stdout], [], [], 10)[0]:
                    raise AssertionError(f'no probe acknowledgement at {at}')
                line = child.stdout.readline()
                if line != f'at {name}\n':
                    raise AssertionError((at, line, child.communicate(timeout=5)))
            yield child
        finally:
            if child.poll() is None:
                child.kill()
                child.wait()


def cut(root, at, op, **options):
    with stopped(root, at, op, **options) as child:
        assert locked(root) == (at not in ('ran', 'outside')), at
        child.kill()
        assert child.wait() == -signal.SIGKILL


class Safety(p.Compare):
    def both(self, root, code, message=''):
        for run in (ask, expected):
            rc, out, err = run(root, 'check')
            self.assertEqual(rc, code, (run, out, err))
            self.assertIn(message, err)

    def test_r7_r8_decisions(self):
        with plain('spec_ready', sdd=True) as root:
            spec(root)
            cut(root, 'list', 'approve')
            self.assertEqual(feature(root)['spec_approval']['reviewer'], 'Éva')
            self.both(root, 0)
            cut(root, 'list', 'transition', target='blocked', reason='why')
            self.assertEqual(feature(root)['blocked_from'], 'spec_ready')
            self.both(root, 0)
        with plain() as root:
            document(root / PROOF, START)
            cut(root, 'review', 'review', decision='waived', reason='owner')
            self.assertEqual(json.loads((root / PROOF).read_bytes())['review']['decision'], 'waived')
            self.both(root, 0)

    def test_r2_r7_r8_cut_hook(self):
        for at in ('list', 'outside', 'ran', 'list:1'):
            with self.subTest(at=at), plain() as root:
                install(root, ('error', 'echo once >> count; exit 8'))
                cut(root, at, 'run-hook')
                self.both(root, 1, 'workflow-recover')
                pending = feature(root)['pending_hook']
                self.assertEqual(pending['state'], 'failed' if at == 'list:1' else 'started')
                for run in (ask, expected):
                    self.assertIn('workflow-recover', run(root, 'run-hook')[2])
                self.refusal(root, 'not pending', 'recover', event='wrong')
                self.refusal(root, 'authorizer', 'recover', evidence_ref=' ')
                cut(root, 'list', 'recover')
                self.assertEqual(feature(root)['last_hook_recovery']['decision'], 'human-confirmed-no-automatic-rerun')
                self.both(root, 0)
                count = root / 'count'
                self.assertEqual(count.read_text() if count.exists() else '', 'once\n' if at in ('ran', 'list:1') else '')
        with plain('pending') as root:
            install(root, ('error', 'echo once >> count'), event='on_spec_approved')
            cut(root, 'list', 'transition', target='in_progress')
            self.both(root, 1, 'workflow-recover')
            self.assertFalse((root / 'count').exists())
            self.assertEqual(feature(root)['pending_hook']['target'], 'in_progress')
        with plain() as root:
            document(root / RECORD, dict(untouched=True))
            install(root, ('error', 'true'))
            cut(root, 'record', 'run-hook')
            self.refusal(root, 'workflow-recover', 'run-hook')
            self.assertEqual(json.loads((root / RECORD).read_bytes())['pending_hook']['state'], 'started')
            document(root / RECORD, dict(untouched=True))
            cut(root, 'record:1', 'run-hook')
            self.assertEqual(json.loads((root / RECORD).read_bytes()), dict(untouched=True))

    def test_r7_cas(self):
        for at, op, args in [('cas', 'approve', {}), ('cas', 'transition', dict(target='blocked', reason='why')),
                             ('proof', 'transition', dict(target='in_progress'))]:
            with self.subTest(op=op, at=at), plain('spec_ready', sdd=True) as root:
                spec(root)
                with stopped(root, at, op, **args) as child:
                    self.assertTrue(locked(root))
                    newer = (root / LIST).read_bytes() + b'  \n'
                    put(root / LIST, newer)
                    out, err = child.communicate('\n', timeout=5)
                    self.assertEqual(child.returncode, 1, (out, err))
                    self.assertIn('changed since', err)
                    self.assertEqual((root / LIST).read_bytes(), newer)
                if at == 'proof':
                    self.assertFalse((root / JOURNAL).exists())
                    self.assertEqual(self.twin(root, op, **args)['status'], 'in_progress')

    def test_r7_cross_language(self):
        with plain('pending') as root:
            def reset():
                listing(root, *[dict(id='F-' + n, name=n, status='pending', sdd=False) for n in '12'])
            reset()
            with stopped(root, 'read', 'transition', target='blocked', reason='one') as child:
                self.assertTrue(locked(root))
                command = [sys.executable, '-B', str(p.HERE), '--cli', 'python',
                           *argv('transition', target='blocked', reason='two', id='F-2')]
                with sp.Popen(command, cwd=root, stdout=sp.PIPE, stderr=sp.PIPE,
                              env=dict(os.environ, ACK_CONTENTION='1')) as other:
                    self.assertTrue(select.select([other.stdout], [], [], 5)[0])
                    self.assertEqual(other.stdout.readline(), b'waiting\n')
                    self.assertEqual(child.communicate('\n', timeout=5)[1], '')
                    self.assertEqual(other.communicate(timeout=10)[1], b'')
                    self.assertEqual((child.returncode, other.returncode), (0, 0))
            self.assertEqual([r['status'] for r in self.ok(root, 'list')['features']], ['blocked', 'blocked'])
            reset()
            with safe_fs.workflow_lock(root):
                other = sp.Popen([p.DRIVER, *argv('transition', target='in_progress')], cwd=root,
                                 stdout=sp.PIPE, stderr=sp.PIPE)
                self.assertEqual(expected(root, 'transition', target='in_progress', id='F-2')[0], 0)
            with other:
                self.assertIn(b'maxConcurrent', other.communicate(timeout=8)[1])
            self.assertEqual([r['status'] for r in self.ok(root, 'list')['features']], ['pending', 'in_progress'])
            self.assertFalse((root / 'progress/proofs/1.json').exists())

    def test_r2_r3_hooks(self):
        with plain() as root:
            script = '''
[[ -n "$BASH_VERSION" && "$ROOT_DIR" == "$PWD" ]] || exit 91
if read -r line; then exit 92; fi
echo "$FEATURE_ID $FEATURE_NAME $HOOK_EVENT $EXTRA $GIT_CUSTOM" >> seen
'''
            install(root, ('ignore', 'echo first >> seen; exit 1'), ('error', script),
                    ('error', 'echo error >> seen; exit 17'), ('warn', 'echo wrong >> seen'))
            with patch.dict(os.environ, EXTRA='project', GIT_CUSTOM='kept'):
                result = self.twin(root, 'run-hook')
            self.assertEqual(result, dict(event=EVENT, hooks=4, hook_failed=True))
            self.assertEqual((root / 'seen').read_text(), 'first\nF-1 one on_review_start project kept\nerror\n' * 2)
            self.twin(root, 'recover')
            for policy in ('ignore', 'warn'):
                install(root, (policy, 'exit 9'), ('ignore', 'echo after >> later'))
                answer = self.twin(root, 'run-hook')
                self.assertFalse(answer['hook_failed'])
                self.assertEqual('hook_warning' in answer, policy == 'warn')
            self.assertEqual((root / 'later').read_text(), 'after\n' * 4)
            self.assertIn('unsupported', self.twin(root, 'run-hook', event='on_spec_approved'))
            self.assertEqual(self.twin(root, 'run-hook', event='on_check_pass')['hooks'], 0)
            for policy in ('warn', 'error'):
                install(root, (policy, 'exit 4'))
                document(root / RECORD, dict(project_key=1))
                self.twin(root, 'run-hook')
                record = json.loads((root / RECORD).read_bytes())
                self.assertEqual(record['project_key'], 1)
                self.assertIn('hook_warnings' if policy == 'warn' else 'hook_failures', record)
        with plain() as root:
            install(root, ('error', 'true'))
            put(root / RUNNER, b'#!/bin/sh\nread var && exit 97\nprintf "%s\\n" "$@" > argv\nexit 0\n', True)
            self.ok(root, 'run-hook')
            self.assertEqual((root / 'argv').read_text().splitlines(), [EVENT, '--feature-id', 'F-1', '--feature-name', 'one'])
            (root / RUNNER).unlink()
            self.assertTrue(self.twin(root, 'run-hook')['hook_failed'])

    def test_r2_r7_hook_edits(self):
        with plain() as root:
            install(root, ('error', edit("f['note']='kept'; data['added']=7")))
            self.assertFalse(self.twin(root, 'run-hook')['hook_failed'])
            self.assertEqual(feature(root)['note'], 'kept')
            self.assertEqual(json.loads((root / LIST).read_bytes())['added'], 7)
        with plain() as root:
            install(root, ('error', 'true'))
            with stopped(root, 'ran', 'run-hook') as child:
                self.assertFalse(locked(root))
                self.assertEqual(expected(root, 'transition', target='blocked', reason='pause')[0], 0)
                self.assertEqual(child.communicate('\n', timeout=5)[1], '')
                self.assertEqual(child.returncode, 0)
            self.assertEqual(feature(root)['status'], 'blocked')
            self.assertNotIn('pending_hook', feature(root))

    def test_r2_r8_processes(self):
        with plain() as root:
            install(root, ('error', """python3 -c 'import sys; sys.stdout.buffer.write(b"!" * 50000000)'
printf 'fin\\r\\n' >&2
exit 3"""))
            self.assertTrue(self.twin(root, 'run-hook')['hook_failed'])
            error = feature(root)['pending_hook']['error']
            self.assertEqual(len(error), 2000)
            self.assertTrue(error.endswith('fin\n  FAILED (aborting)\n'))
            self.twin(root, 'recover')
            os.mkfifo(root / 'wait')
            install(root, ('error', 'read -r line <>wait'))
            with patch.dict(os.environ, HOOK_TIMEOUT_SECONDS='0.2'):
                self.assertTrue(self.twin(root, 'run-hook')['hook_failed'])
            self.assertIn('timed out after 0.2s', feature(root)['pending_hook']['error'])

    def test_r4_unseen(self):
        catalogue = '.agents/schemas/modules.json'
        script = 'hooks/fixture 0.sh'
        with tempfile.TemporaryDirectory() as d:
            cases = []
            for n, bad in enumerate([None, LIST, PROOF, MANIFEST, JOURNAL, RECORD, catalogue,
                                     *[f'{SPEC}/{name}.md' for name in ('requirements', 'design', 'tasks')]]):
                root = Path(d) / str(n)
                setup(root)
                document(root / MANIFEST, dict(team_policy='policy.json') if bad == MANIFEST else dict(proofs=OFF))
                document(root / PROOF, {} if bad == PROOF else START)
                listing(root, dict(FEATURE, spec_approval=approved(spec(root)), pending_hook='cut' if bad == LIST else None))
                if bad in (JOURNAL, RECORD, catalogue):
                    document(root / bad, {})
                elif bad and bad.startswith('specs/'):
                    put(root / bad, b'edit')
                if not bad:
                    install(root, ('warn', 'true'), event='on_feature_done')
                    (root / script).unlink()
                    put(root / RUNNER, b'#!/bin/sh\nexit 0\n', True)
                case = dict(project=root, writes={LOCK: 'workflow lock'})
                if bad:
                    case.update(decides=bad, expected_exit=dict(code=1))
                else:
                    case.update(may_unsee={'rs/smff/Cargo.toml': {
                        how: 'Judge only needs the checkout marker' for how in ('file', 'fifo', 'oversize')}})
                    # The oversize fixture is a readable, zero-filled file.
                    # Exec format errors count as warnings here. The required
                    # runner and its failed mark are compared in test_r2_r4_large_runner.
                    case['may_unsee'][RUNNER] = {'oversize': 'the kernel needs only the header, which is visible'}
                    case['writes'].update({LIST: 'successful transition', PROOF: 'successful closure'})
                cases.append(case)
            self.assertEqual(unseen.check([p.DRIVER, *argv('transition', target='done')], cases), (10 * 9 + 3) * 4)

    def test_r2_r7_mark(self):
        with p.project('hook-mark') as world:
            self.ok(world / 'project', 'run-hook')
            self.assertTrue((world / 'home/saw-mark').exists())
        with plain('pending', proofs=None) as root:
            install(root, ('error', 'echo yes >> approved'), event='on_spec_approved')
            answer = self.twin(root, 'transition', target='in_progress')
            self.assertFalse(answer['hook_failed'])
            self.assertEqual((root / 'approved').read_text(), 'yes\nyes\n')
            install(root, ('error', 'exit 1'), event='on_feature_done')
            self.assertTrue(self.twin(root, 'transition', target='done')['hook_failed'])
            self.twin(root, 'recover', event='on_feature_done')

    def test_r7_proof_changed(self):
        with plain('pending') as root:
            with stopped(root, 'validated', 'transition', target='in_progress') as child:
                document(root / PROOF, dict(START, review=dict(decision='approved')))
                self.assertIn('changed after validation', child.communicate('\n', timeout=5)[1])
            self.assertIn('review', json.loads((root / PROOF).read_bytes()))
            self.assertFalse((root / JOURNAL).exists())
