"""R2/R4/R5. Command regressions from the second read."""
import json
import os
from pathlib import Path
import subprocess as sp
import tempfile
import unittest
from unittest.mock import patch

import test_rs_flow as p
from test_rs_flow import ARGS, HUMAN, ID, RECOVER, LIST, EVENT, rust, setup, document
from test_rs_flow_ops import FEATURE, LOCK, OFF, PROOF, MANIFEST, START, feature, install, listing, spec


class Corrections(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = root = Path(temp.name).resolve()
        setup(root)
        listing(root, dict(id='F-1', name='one', status='spec_ready'))
        spec(root)
        document(root / MANIFEST, dict(proofs=OFF))

    def test_r2_order(self):
        root = self.root
        listing(root, dict(FEATURE, sdd=False, pending_hook=dict(event=EVENT)))
        document(root / PROOF, START)
        with patch.dict(os.environ, SMFF_ORDER='0'):
            self.assertEqual(rust(root, 'recover', *RECOVER)[0], 0)
            self.assertNotIn('pending_hook', feature(root))
            for decision in ('changes_requested', 'approved'):
                code, out, err = rust(root, 'review', *HUMAN, '--decision='+decision)
                self.assertEqual((code, err), (0, b''))
                self.assertEqual(json.loads(out)['review'], decision)

    def test_r2_roles(self):
        root = self.root
        for role in ('owner', ''):
            with self.subTest(role=role):
                code, out, err = rust(root, 'approve', *HUMAN, '--role='+role)
                self.assertEqual((code, err), (0, b''))
                self.assertEqual(json.loads(out)['approved'], 'F-1')
                self.assertNotIn('role', feature(root)['spec_approval'])
        listing(root, dict(FEATURE, sdd=False))
        document(root / PROOF, START)
        for option in ('--role=', '--acceptance-evidence='):
            with self.subTest(option=option):
                self.assertEqual(rust(root, 'review', *ARGS['review'], option)[0], 0)

    def test_r2_r5_team_commands(self):
        root = self.root
        catalogue = '.agents/schemas/modules.json'
        (root / catalogue).write_bytes((p.rs_probe.ROOT / catalogue).read_bytes())
        module = json.loads((root / catalogue).read_bytes())['modules']['team']
        for name in module['paths']:
            path = root / name
            if name.endswith('/'):
                path /= 'example'
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
        person = RECOVER[-2:]
        values = dict(init=['--owner=x'], claim=['--owner=x'], resume=['--owner=x'],
                      reassign=['--new-owner=x', '--reason=x', *person], rollback=person,
                      evidence=['--requirement=R1', '--kind=manual', '--source=x', '--result=passed'],
                      handoff=['--'+k+'=x' for k in ('objective', 'changes', 'checks', 'pending', 'next-action')])
        values['scope-change'] = ['--reason=x', '--authorized-by=x', '--affected-control=x', '--reapproval=required']
        values['evidence-remove'] = ['--requirement=R1', '--source=x', '--reason=x']
        for command in module['commands']:
            op = command.removeprefix('workflow-')
            args = ([] if op == 'rollback' else ID) + values.get(op, [])
            with self.subTest(command=op), patch.object(p.optional, 'ROOT', root):
                trials = [['--help'], [], args + ['--bogus']]
                if op == 'evidence':
                    trials.extend(args + flags for flags in (['--reviewer=ana'], ['--reviewer', 'ana'],
                                                            ['--reviewer-role=qa'], ['--reviewer'], ['--review=ana']))
                for args2 in trials:
                    with self.subTest(args=args2):
                        self.assertEqual(p.comparable(rust(root, op, *args2)), p.comparable(p.python(root, op, args2)))
                self.assertEqual(rust(root, op, *args),
                                 (1, b'', b'[FAIL] workflow: this operation requires an active team_policy in .agents/agentic.json\n'))
                document(root / MANIFEST, dict(team_policy='policy.json'))
                code, out, err = rust(root, op, *args)
                self.assertEqual((code, out), (1, b''))
                self.assertIn(b'policy.json', err)
            document(root / MANIFEST, dict(proofs=OFF))
        for op, flag in [('scope-change', '--reapproval'), ('evidence', '--kind'), ('evidence', '--result')]:
            self.assertEqual(rust(root, op, *ID, *values[op], flag+'=other')[0], 2)
        (root / '.agents/program/source').write_text('b'*64+'\n')
        code, out, err = rust(root, 'claim', *ID, '--owner=x')
        self.assertEqual((code, out), (2, b''))
        self.assertIn(b'needs the program', err)

    def bad_stdout(self, name, args, pipe=True):
        if pipe:
            reader, writer = os.pipe()
            os.close(reader)
            sink = os.fdopen(writer, 'wb')
        else:
            sink = open(os.devnull, 'rb')
        with sink:
            done = sp.run([p.PROGRAM, p.command(name), *args], cwd=self.root,
                          stdout=sink, stderr=sp.PIPE, timeout=10)
        self.assertEqual(done.returncode, 1, done)
        self.assertIn(b'cannot write stdout', done.stderr)
        self.assertNotIn(b'panicked', done.stderr)
        return done.stderr

    def test_r2_r4_stdout(self):
        for name, args, changed in [('approve', HUMAN, True), ('check', [], False),
                                    ('validate', ARGS['validate'], False), ('run-hook', p.HOOK, False),
                                    ('review', ['--help'], False)]:
            for pipe in (True, False):
                with self.subTest(name=name, pipe=pipe):
                    err = self.bad_stdout(name, args, pipe)
                    self.assertIn(b'the change was made' if changed else b'no change was made', err)
                    if changed:
                        self.assertIn('spec_approval', feature(self.root))

    def test_r2_r4_hook_stdout(self):
        root = self.root
        install(root, ('error', 'echo yes >> reached'))
        err = self.bad_stdout('run-hook', p.HOOK)
        self.assertEqual((root / 'reached').read_text(), 'yes\n')
        self.assertNotIn('pending_hook', feature(root))
        self.assertIn(b'hooks ran', err)
        self.assertNotIn(b'change was made', err)

        install(root, ('error', 'exit 9'))
        err = self.bad_stdout('run-hook', p.HOOK)
        self.assertEqual(feature(root)['pending_hook']['state'], 'failed')
        self.assertIn(b'hook failed', err)

    def test_r2_r4_transition_stdout(self):
        root = self.root
        self.assertEqual(rust(root, 'approve', *HUMAN)[0], 0)
        install(root, ('error', 'exit 9'), event='on_spec_approved')
        err = self.bad_stdout('transition', ID+['--target=in_progress'])
        self.assertEqual(feature(root)['status'], 'in_progress')
        self.assertEqual(feature(root)['pending_hook']['state'], 'failed')
        self.assertIn(b'the change was made', err)
        self.assertIn(b'hook failed', err)

    def test_r2_r4_invalid_text(self):
        for op, field, world in [('approve', '--reviewer', 'spec_ready'), ('approve', '--evidence-ref', 'spec_ready'),
                                 ('review', '--reviewer', 'review-stale'), ('review', '--reason', 'review-stale'),
                                 ('recover', '--authorized-by', 'hook-cut'), ('recover', '--evidence-ref', 'hook-cut')]:
            with self.subTest(op=op, field=field), p.project(world) as w:
                root = w / 'project'
                args = [*ARGS[op], field+'=bad\udcfe\udcff']
                before = [(root / f).read_bytes() if (root / f).exists() else None for f in (LIST, PROOF, LOCK)]
                code, out, err = rust(root, op, *args)
                self.assertEqual((code, out, bool(err)), (1, b'', True))
                self.assertIn((field+' is not valid UTF-8').encode(), err)
                self.assertEqual(before, [(root / f).read_bytes() if (root / f).exists() else None for f in (LIST, PROOF, LOCK)])
                want, stdout, stderr = p.python(root, op, args)
                self.assertEqual((code, out, bool(err)), (want, stdout, bool(stderr)))

    def test_r2_review_options(self):
        root = self.root
        listing(root, dict(FEATURE, sdd=False))
        document(root / PROOF, START)
        code, out, err = rust(root, 'review', *HUMAN, '--decision=waived', '--reason=small')
        self.assertEqual((code, err), (0, b''))
        self.assertEqual(json.loads((root / PROOF).read_bytes())['review']['reason'], 'small')
        for option in ('--only-records', '--revision=main'):
            with self.subTest(option=option):
                code, out, err = rust(root, 'review', *ARGS['review'], option)
                self.assertEqual((code, out), (1, b''))
                self.assertIn(b'without Git', err)

    def test_r2_revision(self):
        with p.project('branch-worktree') as w:
            root = w / 'project'
            listing(root, dict(FEATURE, sdd=False))
            document(root / MANIFEST, {})
            document(root / PROOF, START)
            for op in ('transition', 'validate'):
                with self.subTest(command=op):
                    args = [*ID, '--target=done', '--revision=unknown-revision']
                    result = rust(root, op, *args)
                    self.assertEqual(result, p.python(root, op, args))
                    self.assertIn(b'unknown-revision', result[2])
