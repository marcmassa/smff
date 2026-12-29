"""R2-R5/R7. Decisions, the judge, events and failures at the CLI boundary."""
import json
import os
import shlex
import subprocess as sp
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import test_rs_flow as p
import unseen
from test_rs_proofs_places import start
from test_rs_flow import ARGS, HOOK, HUMAN, ID, RECOVER, EVENT, LIST, SPEC, document, rust, setup
from test_rs_flow_ops import FEATURE, LOCK, OFF, PROOF, MANIFEST, RUNNER, feature, install, listing, put, spec

PREFIX = b'[FAIL] workflow: '
DECISIONS = [
    ('approve', HUMAN, 'approve a spec: the person does it, in the panel or in their own terminal'),
    ('review', [*HUMAN, '--decision=approved', '--d=waived', '--rea=small'],
     'waive a review: the owner does it outside the order, in their own terminal or conversation'),
]


class Safety(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = root = Path(temp.name).resolve()
        setup(root)
        listing(root, dict(id='F-1', name='one', status='spec_ready'))
        spec(root)
        document(root / MANIFEST, dict(proofs=OFF))

    def test_r2_before_program_or_state(self):
        root = self.root
        (root / '.agents/program/source').unlink()
        os.mkfifo(root / '.agents/program/source')
        document(root / MANIFEST, dict(team_policy='not-read'))
        before = (root / LIST).read_bytes()
        for order in ['0', '1', ' ', os.fsdecode(b'\xff')]:
            for op, args, why in DECISIONS:
                want = (1, b'', PREFIX + b'an order cannot ' + why.encode() + b'\n')
                self.assertEqual(rust(root, op, *args, env=dict(os.environ, SMFF_ORDER=order)), want)
        self.assertEqual((root / LIST).read_bytes(), before)
        self.assertFalse((root / 'progress').exists())

    def test_r2_r7_reentry(self):
        # The order starts a check or an executable hook. Both inherit its mark
        # and can call any gate themselves, including a waiver of their own review.
        root = self.root
        lines = ['set -eu', 'test "$SMFF_ORDER" = ticket']
        for op, args, why in DECISIONS:
            call = shlex.join([p.PROGRAM, p.command(op), '--root', '.', *args])
            error = shlex.quote('[FAIL] workflow: an order cannot ' + why)
            lines += [f'status=0; {call} >out 2>err || status=$?',
                      f'test "$status" = 1 && test ! -s out && test "$(cat err)" = {error} || exit 9']
        lines.append('echo ok >> reached')
        install(root, ('error', '\n'.join(lines)))
        m = json.loads((root / MANIFEST).read_bytes())
        m['quality_checks'] = [dict(id='inner', command=['bash', 'hooks/fixture 0.sh'], required=True)]
        document(root / MANIFEST, m)
        catalogue = root / '.agents/schemas/modules.json'
        catalogue.write_bytes((p.rs_probe.ROOT / '.agents/schemas/modules.json').read_bytes())
        before = feature(root)
        env = dict(os.environ, SMFF_ORDER='ticket')
        code, out, err = rust(root, 'run-hook', *HOOK, env=env)
        self.assertEqual((code, err), (0, b''), (out, err, feature(root)))
        done = sp.run([p.PROGRAM, 'project-checks', '--root', root, '--fresh'], cwd=root, env=env, capture_output=True, timeout=15)
        self.assertEqual(done.returncode, 0, (done.stdout, done.stderr))
        self.assertEqual((root / 'reached').read_text(), 'ok\nok\n')
        self.assertEqual(feature(root), before)
        self.assertFalse((root / PROOF).exists())

    def test_r2_digest_read(self):
        root = self.root
        code, digest, err = rust(root, 'digest', '--spec-d=' + SPEC)
        self.assertEqual((code, err), (0, b''))
        before = (root / LIST).read_bytes()
        args = [*HUMAN, '--spec-digest=' + digest.decode().strip()]
        design = root / SPEC / 'design.md'
        original = design.read_bytes()
        design.write_bytes(original + b'changed\n')
        code, out, err = rust(root, 'approve', *args)
        self.assertEqual((code, out, (root / LIST).read_bytes()), (1, b'', before))
        self.assertIn(b'not the text that was read', err)
        design.write_bytes(original)
        code, out, err = rust(root, 'approve', *args)
        self.assertEqual((code, err), (0, b''))
        self.assertEqual(json.loads(out)['spec_digest'].encode()+b'\n', digest)
        self.assertEqual(out, (json.dumps(json.loads(out), sort_keys=True)+'\n').encode())

    def test_r2_team(self):
        root = self.root
        catalogue = '.agents/schemas/modules.json'
        (root / catalogue).write_bytes((p.rs_probe.ROOT / catalogue).read_bytes())
        modules = json.loads((root / catalogue).read_bytes())['modules']
        for command in modules['team']['commands']:
            if command.startswith('workflow-'):
                code, out, err = rust(root, command.removeprefix('workflow-'), '--help')
                self.assertNotEqual(code, 0)
                self.assertEqual(out, b'')
                self.assertIn(command.encode(), err)
                self.assertIn(b'team', err)
        with patch.object(p.optional, 'ROOT', root):
            self.assertEqual(rust(root, 'claim', '--help'), p.python(root, 'claim', ['--help']))
        for op, options in [('approve', ['--pull-request=0']),
                            ('review', ['--rol=human', '--acc=chat'])]:
            for option in options:
                code, out, err = rust(root, op, *ARGS[op], option)
                self.assertEqual((code, out), (1, b''))
                self.assertIn(option.partition('=')[0].encode(), err)
        self.assertNotIn('spec_approval', feature(root))
        document(root / MANIFEST, dict(team_policy='policy.json'))
        for op, args in ARGS.items():
            if op != 'digest':
                code, out, err = rust(root, op, *args)
                self.assertEqual((code, out), (1, b''))
                self.assertIn(b'policy.json', err)

    def test_r5_program(self):
        # A long absolute path must not cost us the digest or the remedy.
        root = self.root / ('x'*155)
        setup(root)
        listing(root, FEATURE)
        before = (root / LIST).read_bytes()
        source = root / '.agents/program/source'
        for fault in ['is missing', 'needs the program', 'was cut and not finished']:
            if fault == 'is missing':
                source.unlink()
            elif fault == 'needs the program':
                source.write_text('b'*64 + '\n')
            else:
                setup(root)
                document(root / '.harness/backups/one/journal.json', dict(state='started'))
            for op, args in ARGS.items():
                code, out, err = rust(root, op, *args)
                self.assertEqual((code, out), (2, b''), (op, err))
                self.assertIn(fault.encode(), err)
                self.assertIn(b'update-restore' if fault.startswith('was cut') else b'./rs/build.sh', err)
                self.assertEqual((root / LIST).read_bytes(), before)
                self.assertFalse((root / LOCK).exists())

    def test_r2_r4_all_faults(self):
        root = self.root
        bad = dict(FEATURE, spec_approval={}, pending_hook=dict(event='cut'))
        listing(root, bad, dict(bad, id='F-2', name='two'), dict(FEATURE, id='F-3', name='three', status='done'))
        spec(root, 'specs/F-2-two')
        for name in ['a', 'b']:
            path = root / f'progress/work/{name}.json'
            path.parent.mkdir(parents=True, exist_ok=True)
            path.symlink_to('absent')
        path = root / SPEC / 'design.md'
        path.unlink()
        os.mkfifo(path)
        code, out, err = rust(root, 'check')
        self.assertEqual((code, out), (1, b''))
        lines = err.splitlines()
        self.assertTrue(all(line.startswith(PREFIX) for line in lines), lines)
        parts = ['a.json', 'b.json', 'failed lifecycle hook for F-1, F-2', 'maxConcurrent 1 exceeded',
                 'F-3 is done', 'design.md', 'F-2: approved']
        self.assertEqual(len(lines), len(parts), lines)
        for line, part in zip(lines, parts):
            self.assertIn(part.encode(), line)

    def test_r4_r5_unseen(self):
        cases = []
        for i, bad in enumerate([None, MANIFEST, LIST, '.agents/program/source']):
            root = self.root / str(i)
            start(root)
            document(root / MANIFEST, dict(team_policy='policy.json') if bad == MANIFEST else {})
            listing(root, dict(id='F-1', name='one', status='pending' if bad == LIST else 'spec_ready'))
            spec(root)
            case = dict(project=root, writes={LOCK: 'approval lock'})
            if bad:
                if bad.endswith('/source'):
                    (root / bad).write_text('b'*64+'\n')
                case.update(decides=bad, expected_exit=dict(code=2 if bad.endswith('/source') else 1))
            else:
                case['writes'][LIST] = 'successful approval'
                case['may_unsee'] = {'rs/smff/Cargo.toml': {
                    fault: 'Judge needs only a checkout marker' for fault in ('file', 'fifo', 'oversize')}}
            cases.append(case)
        self.assertEqual(unseen.check([p.PROGRAM, 'workflow-approve', *HUMAN], cases), 4*7*4)

    def test_r2_r7_hook(self):
        root = self.root
        install(root, ('error', 'echo failed; exit 42'))
        expected = b'{"event": "on_review_start", "hook_failed": true, "hooks": 1}\n'
        self.assertEqual(rust(root, 'run-hook', *HOOK), (1, expected, b''))
        self.assertEqual(feature(root)['pending_hook']['state'], 'failed')
        self.assertEqual(rust(root, 'recover', *RECOVER)[0], 0)
        # A real TERM to the gate after publication. The shell reports 128+TERM.
        put(root / RUNNER, b'#!/bin/sh\nkill -TERM "$PPID"\n', True)
        done = sp.run(['bash', '-c', '"$@"; exit $?', 'test', p.PROGRAM, 'workflow-run-hook', *HOOK],
                      cwd=root, timeout=10, capture_output=True)
        self.assertEqual(done.returncode, 143, done)
        self.assertEqual(feature(root)['pending_hook']['state'], 'started')
        self.assertIn(b'workflow-recover', rust(root, 'run-hook', *HOOK)[2])

    def test_r2_events(self):
        root = self.root
        path = root / 'events'
        module = dict(purpose='listen', commands=[], paths=['installed'], settings=[], listeners=['one', 'two'])
        document(root / '.agents/schemas/modules.json', dict(format_version=1, modules=dict(watch=module)))
        def call(name, *args, code=0):
            got, out, err = rust(root, name, *args, program=p.LISTEN, env=dict(os.environ, FAIL_ONE='yes'))
            self.assertEqual(got, code, (out, err))
            return out, err
        quiet = call('approve', *HUMAN)
        self.assertFalse(path.exists())
        (root / 'installed').touch()
        before = dict(id='F-1', name='one', status='spec_ready')
        listing(root, before)
        self.assertEqual(call('approve', *HUMAN), quiet)
        approved = feature(root)
        self.assertIn('spec_approval', approved)
        install(root, ('error', 'exit 1'), event='on_spec_approved')
        move = ID+['--target=in_progress']
        out, err = call('transition', *move, code=1)
        self.assertTrue(json.loads(out)['hook_failed'])
        self.assertEqual(err, b'')
        written = feature(root)
        self.assertEqual(written['pending_hook']['state'], 'failed')
        call('recover', *ID, '--event=on_spec_approved', *RECOVER[-2:])
        call('transition', *move, code=1)
        call('approve', *HUMAN, '--spec-digest=stale', code=1)
        listing(root, dict(before, status='in_progress', sdd=False))
        call('transition', *move)
        expected = []
        for listener in ['one', 'two']:
            expected.append([listener, 'approval recorded', None, dict(feature='F-1'), approved])
        for listener in ['one', 'two']:
            expected.append([listener, 'feature transitioned', dict(feature_id='F-1', from_status='spec_ready', to_status='in_progress'),
                             {'feature':'F-1', 'from':'spec_ready', 'to':'in_progress'}, written])
        self.assertEqual(path.read_bytes(), ''.join(json.dumps(row)+'\n' for row in expected).encode())
