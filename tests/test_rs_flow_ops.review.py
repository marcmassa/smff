"""T36. Compare retries and hook settlement against the same starting bytes."""
import json
import os
import runpy
import shutil
import sys
import unittest
from unittest.mock import patch

import test_rs_flow_ops as p
from test_rs_flow_ops import (EVENT, JOURNAL, LIST, MANIFEST, PROOF, RECORD, RUNNER, START,
                              document, edit, feature, install, put)

safety = runpy.run_path(str(p.HERE.with_suffix('.safety.py')))
plain, cut, stopped = (safety[name] for name in ('plain', 'cut', 'stopped'))


def custom(root, script, policy='error'):
    install(root, (policy, 'exit 97'))
    put(root / RUNNER, script.encode(), True)


class Review(p.Compare):
    def test_r7_r8_retry(self):
        for old, target in [('pending', 'in_progress'), ('in_progress', 'done'), ('done', 'in_progress')]:
            for at in ('proof', 'list'):
                with self.subTest(old=old, at=at), plain(old, proofs=None if old == 'pending' else 1) as root:
                    if old != 'pending':
                        document(root / PROOF, dict(START, closed={}) if old == 'done' else START)
                    args = dict(target=target, reason='again')
                    cut(root, at, 'transition', **args)
                    self.assertFalse(safety['locked'](root))
                    self.assertEqual(feature(root)['status'], old if at == 'proof' else target)
                    self.assertEqual('closed' in json.loads((root / PROOF).read_bytes()), target == 'done')
                    self.assertFalse((root / JOURNAL).exists())
                    result = self.twin(root, 'transition', **args)
                    if at == 'proof':
                        self.assertEqual(result['status'], target)
                    else:
                        self.assertIn('must change status', result)
                    self.assertEqual(feature(root)['status'], target)
                    for run in (p.expected, p.ask):
                        self.assertEqual(run(root, 'check')[0], 0)

    def test_r7_python_transaction(self):
        with plain(sdd=True, pending_hook=dict(event=EVENT)) as root:
            p.spec(root)
            document(root / JOURNAL, {})
            for op in ('transition', 'review', 'run-hook'):
                args = dict(target='blocked', reason='pause') if op == 'transition' else {}
                self.assertIn('incomplete workflow mutation', self.twin(root, op, **args))
            self.assertEqual(self.twin(root, 'recover')['recovered'], EVENT)
            self.assertEqual(self.twin(root, 'approve')['approved'], 'F-1')
            self.assertTrue((root / JOURNAL).exists())

    def test_r7_unwritable_list(self):
        with plain('pending') as root:
            with stopped(root, 'proof', 'transition', target='in_progress') as child:
                mode = root.stat().st_mode
                try:
                    root.chmod(0o555)
                    if os.access(root, os.W_OK):
                        self.skipTest('privileged writer')
                    out, err = child.communicate('\n', timeout=5)
                    self.assertEqual(child.returncode, 1, (out, err))
                finally:
                    root.chmod(mode)
            self.assertFalse((root / JOURNAL).exists())
            self.assertEqual(feature(root)['status'], 'pending')
            self.assertEqual(self.twin(root, 'transition', target='in_progress')['status'], 'in_progress')

    def test_r8_eof(self):
        with plain() as root:
            # The notifier holds the shared pipe for a four-second job after bash exits.
            # Its final output, not a sampled process state, proves we waited for EOF.
            os.mkfifo(root / 'job')
            for code in (0, 1):
                install(root, ('error', f"""( read -r -t 4 response <>job || printf 'late output' >&2 ) &
exit {code}"""))
                self.assertEqual(self.twin(root, 'run-hook')['hook_failed'], bool(code))
            self.assertTrue(feature(root)['pending_hook']['error'].endswith('late output'))

    def test_r8_runner_deadline(self):
        with plain() as root, patch.dict(os.environ, HOOK_TIMEOUT_SECONDS='0.1'):
            os.mkfifo(root / 'job')
            custom(root, '#!/bin/bash\nread -r -t 2 response <>job || exit 0\nexit 1\n')
            manifest = json.loads((root / MANIFEST).read_bytes())
            manifest['hooks'][0]['timeout_seconds'] = 'inf'
            document(root / MANIFEST, manifest)
            self.assertFalse(self.twin(root, 'run-hook')['hook_failed'])

    def test_r2_r7_current_mark(self):
        for change in ("f['status']='blocked'", "f['name']='other'", "f['sdd']=True",
                       "f['spec_approval']={'reviewer':'Elena'}", "f['pending_hook']['target']='done'",
                       f"json.dump({{'hooks':[]}}, open('{MANIFEST}', 'w'))"):
            with self.subTest(change=change), plain() as root:
                install(root, ('error', edit(change)))
                self.assertFalse(self.twin(root, 'run-hook')['hook_failed'])
                self.assertNotIn('pending_hook', feature(root))

    def test_r2_r7_bad_mark(self):
        for change in ("f['pending_hook']['event']='other'", "f['pending_hook']['state']='failed'",
                       "f['pending_hook']=['started']", "del f['pending_hook']"):
            with self.subTest(change=change), plain() as root:
                install(root, ('error', edit(change)))
                self.assertIn('outcome was not recorded', self.twin(root, 'run-hook'))

    def test_r2_r7_new_record(self):
        for move in (True, False):
            with self.subTest(move=move), plain() as root:
                record = "{'pending_hook':dict(f.pop('pending_hook'), target='done')}" if move else '{}'
                install(root, ('error', edit(f"json.dump({record}, open('{RECORD}', 'w'))") + '\nexit 7'))
                result = self.twin(root, 'run-hook')
                if move:
                    self.assertTrue(result['hook_failed'])
                    current = json.loads((root / RECORD).read_bytes())
                    self.assertEqual(current['hook_failures'], [current['pending_hook']])
                    self.assertEqual(current['pending_hook']['target'], 'done')
                    self.assertNotIn('pending_hook', feature(root))
                else:
                    self.assertIn('outcome was not recorded', result)

    def test_r2_r4_warn_scripts(self):
        for kind in ('unreadable', 'directory', 'loop', 'large'):
            with self.subTest(kind=kind), plain() as root:
                install(root, ('warn', 'exit 1'), ('warn', 'echo next >> seen'))
                file = root / 'hooks/fixture 0.sh'
                if kind == 'unreadable':
                    file.chmod(0)
                elif kind == 'large':
                    put(file, b'exit 1\n#' + b'x' * 8_000_000, True)
                else:
                    file.unlink()
                    if kind == 'directory':
                        file.mkdir()
                    else:
                        file.symlink_to(file.name)
                self.assertEqual(self.twin(root, 'run-hook')['hook_warning'], EVENT)
                self.assertEqual((root / 'seen').read_bytes(), b'next\nnext\n')

    def test_r8_group_and_input(self):
        with plain() as root:
            custom(root, """#!/usr/bin/env python3
import os, sys
assert not sys.stdin.read()
print(os.getpgrp(), file=open('group','w'))
""")
            self.ok(root, 'run-hook')
            self.assertEqual(int((root / 'group').read_text()), os.getpgrp())

    def test_r2_r8_signal(self):
        for policy in ('warn', 'error'):
            with self.subTest(policy=policy), plain() as root:
                custom(root, '#!/bin/sh\necho stopping; kill -TERM $$\n', policy)
                result = self.twin(root, 'run-hook')
                self.assertEqual(result['hook_failed'], policy == 'error')
                if policy == 'warn':
                    self.assertEqual(result['hook_warning'], EVENT)
                else:
                    self.assertEqual(feature(root)['pending_hook']['error'], 'stopping\n')

    def test_r2_r8_exec_format(self):
        with plain() as root:
            custom(root, 'touch ran\nexit 0\n')
            self.assertTrue(self.twin(root, 'run-hook')['hook_failed'])
            self.assertIn('Exec format error', feature(root)['pending_hook']['error'])
            self.assertFalse((root / 'ran').exists())

    def test_r2_r8_interpreter(self):
        for line in (b'#!', b'#! \t ', b'#!' + b' ' * 600 + b'/bin/sh', b'#!' + b'x' * 600):
            with self.subTest(line=line[:8]), plain() as root:
                install(root, ('error', 'true'))
                put(root / RUNNER, line + b'\ntouch ran\nexit 0\n', True)
                self.assertTrue(self.twin(root, 'run-hook')['hook_failed'])
                self.assertFalse((root / 'ran').exists())

    def test_r2_r8_header_length(self):
        with plain() as root:
            custom(root, '#!' + ' ' * 150 + '/bin/sh\nexit 0\n')
            self.assertFalse(self.twin(root, 'run-hook')['hook_failed'])

    @unittest.skipUnless(sys.platform == 'darwin', 'Darwin ends the interpreter line at #')
    def test_r2_r8_comment(self):
        for line, failed in [('#!#/bin/sh', True), ('#!/bin/sh #' + 'x' * 700, False)]:
            with self.subTest(line=line[:12]), plain() as root:
                custom(root, line + '\ntouch ran\nexit 0\n')
                self.assertEqual(self.twin(root, 'run-hook')['hook_failed'], failed)
                self.assertEqual((root / 'ran').exists(), not failed)

    def test_r2_r8_interpreter_failure(self):
        for path, why in [('/tmp', 'not a regular file'), ('/dev/null', 'not a regular file'),
                          ('/bin/sh/', 'Not a directory'), ('./interp', 'Permission denied')]:
            with self.subTest(path=path), plain() as root:
                if path == './interp':
                    shutil.copyfile('/usr/bin/true', root / 'interp')
                    (root / 'interp').chmod(0o111)
                    if os.access(root / 'interp', os.R_OK):
                        self.skipTest('privileged reader')
                custom(root, '#!' + path + '\ntouch ran\nexit 0\n')
                code, out, err = p.ask(root, 'run-hook')
                mark = feature(root)['pending_hook']
                self.assertEqual(mark['state'], 'failed', (mark, err))
                self.assertIn(why, mark['error'])
                self.assertEqual((code, err), (1, ''))
                self.assertTrue(json.loads(out)['hook_failed'])
                self.assertFalse((root / 'ran').exists())

    def test_r4_runner_inspection(self):
        for kind, why in [('directory', 'not a regular file'), ('loop', 'run-hooks.sh'), ('unreadable', 'Permission denied')]:
            with self.subTest(kind=kind), plain() as root:
                install(root, ('error', 'touch ran'))
                runner = root / RUNNER
                if kind == 'unreadable':
                    runner.chmod(0o111)
                    if os.access(runner, os.R_OK):
                        self.skipTest('privileged reader')
                else:
                    runner.unlink()
                    if kind == 'directory':
                        runner.mkdir()
                    else:
                        runner.symlink_to(runner.name)
                before = (root / LIST).read_bytes()
                self.refusal(root, why, 'run-hook')
                self.assertEqual((root / LIST).read_bytes(), before)
                self.assertFalse((root / 'ran').exists())

    @unittest.skipUnless(sys.platform == 'darwin', 'Darwin accepts only native interpreters')
    def test_r2_r8_darwin_interpreter(self):
        for prefix in (b'#!/bin/sh\n', b''):
            with self.subTest(prefix=prefix), plain() as root:
                put(root / 'interp', prefix+b'exit 0\n', True)
                custom(root, '#!./interp\ntouch ran\nexit 0\n')
                self.assertTrue(self.twin(root, 'run-hook')['hook_failed'])
                self.assertFalse((root / 'ran').exists())

    def test_r2_r8_disguised(self):
        with plain() as root:
            install(root, ('error', 'true'))
            magic = b'\xcf\xfa\xed\xfe' if sys.platform == 'darwin' else b'\x7fELF'
            # Long enough for the native header check, with nonzero command counts
            # but a Mach-O file type other than MH_EXECUTE.
            put(root / RUNNER, magic+b'A'*28+b'\ntouch ran\nexit 0\n', True)
            self.assertTrue(self.twin(root, 'run-hook')['hook_failed'])
            self.assertFalse((root / 'ran').exists())

    def test_r2_r4_large_runner(self):
        with plain() as root:
            custom(root, '#!/bin/sh\nexit 0\n')
            with (root / RUNNER).open('ab') as stream:
                stream.truncate(8_500_000)
            self.assertFalse(self.twin(root, 'run-hook')['hook_failed'])
            with (root / RUNNER).open('wb') as stream:
                stream.truncate(8_500_000)
            self.assertTrue(self.twin(root, 'run-hook')['hook_failed'])
            self.assertEqual(feature(root)['pending_hook']['state'], 'failed')

    def test_r2_r8_permissions_and_size(self):
        for body, mode in [(b'#!/bin/sh\nexit 0\n', 0o644), (b'bad', 0o755), (b'', 0o755)]:
            with self.subTest(mode=mode, size=len(body)), plain() as root:
                install(root, ('error', 'true'))
                put(root / RUNNER, body)
                (root / RUNNER).chmod(mode)
                self.assertTrue(self.twin(root, 'run-hook')['hook_failed'])
                self.assertIn('Permission denied' if mode == 0o644 else 'Exec format error',
                              feature(root)['pending_hook']['error'])

    def test_r2_r8_native(self):
        with plain() as root:
            install(root, ('error', 'true'))
            shutil.copyfile('/usr/bin/true', root / RUNNER)
            self.assertFalse(self.twin(root, 'run-hook')['hook_failed'])

    def test_r4_r8_drain(self):
        with plain() as root:
            custom(root, """#!/bin/sh
printf '\\377'
dd if=/dev/zero bs=65536 count=32 2>/dev/null && touch drained
""")
            self.refusal(root, 'invalid UTF-8', 'run-hook')
            self.assertTrue((root / 'drained').exists())
            self.assertEqual(feature(root)['pending_hook']['state'], 'started')

    def test_r2_selection(self):
        with plain() as root:
            install(root, ('error', 'exit 9'), ('warn', 'exit 2'), ('warn', 'true'))
            manifest = json.loads((root / MANIFEST).read_bytes())
            manifest['hooks'][0]['event'] = 'on_check_pass'
            document(root / MANIFEST, manifest)
            self.assertEqual(self.twin(root, 'registered'), manifest['hooks'][1:])
            self.assertEqual(self.twin(root, 'run-hook'),
                             dict(event=EVENT, hooks=2, hook_failed=False, hook_warning=EVENT))

    def test_r2_null_approval(self):
        with plain('spec_ready', sdd=True, spec_approval=None) as root:
            p.spec(root)
            self.assertEqual(self.twin(root, 'transition', target='in_progress')['status'], 'in_progress')
            self.assertIsNone(feature(root)['spec_approval'])

    def test_r2_author(self):
        with plain(pending_hook=dict(event=EVENT)) as root:
            for empty in ('', '  '):
                self.assertIn('authorizer', self.twin(root, 'recover', reviewer=empty))
            self.assertIn('pending_hook', feature(root))
        with plain(pending_hook=[EVENT]) as root:
            self.assertIn('not pending', self.twin(root, 'recover'))

    def test_r4_record_exact_fit(self):
        # The internal spelling of this valid character doubles it. Count the bytes on disk.
        with plain() as root:
            custom(root, '#!/bin/sh\nexit 0\n')
            def render(value):
                return (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode()
            marker = p.py._started(EVENT, 'in_progress')
            note = '\U0010f7ff'
            note += 'x' * (8_000_000 - len(render(dict(note=note, pending_hook=marker))))
            put(root / RECORD, render(dict(note=note)))
            self.assertFalse(self.twin(root, 'run-hook')['hook_failed'])

    def test_r4_record_limit(self):
        with plain() as root:
            install(root, ('error', 'touch ran'))
            file = root / RECORD
            document(file, dict(note='x' * 7_999_930))
            before = file.read_bytes()
            self.assertLess(len(before), 8_000_000)
            self.refusal(root, 'too large to read back', 'run-hook')
            self.assertEqual(file.read_bytes(), before)
            self.assertFalse((root / 'ran').exists())


if __name__ == '__main__':
    p.build()
    unittest.main()
