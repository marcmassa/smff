"""FEAT-024 T10. Regressions from review in real checkouts and with deterministic read boundaries."""
import hashlib
import json
import mmap
import os
from pathlib import Path
import shutil
import socket
import subprocess as sp
import unittest

import test_rs_checks_run as suite
from test_rs_base_limit import group
from test_rs_checks_run import CHECK, MANIFEST, PYTHON, fixture, write
from twins import machine


def setUpModule():
    suite.setUpModule(probe=False)


class Review(unittest.TestCase):
    make = suite.One.make
    call = suite.One.call

    def checks(self, *rows):
        fixture(self.root, rows[0])
        write(self.root / MANIFEST, dict(quality_checks=rows))

    def mapped_write(self, command):
        # Keep the mapping open until the gate exits. macOS can delay both time
        # changes while another process already sees the replacement byte.
        machine.install(self.world, 'hang')
        with (self.root / 'a.txt').open('r+b') as f, mmap.mmap(f.fileno(), 0) as data:
            with machine.Barrier(self.world) as barrier, group(
                    command, cwd=self.root, env=self.env, stdout=sp.PIPE, stderr=sp.PIPE) as gate:
                barrier.wait()
                data[0] = ord('b')
                barrier.release()
                out, err = gate.communicate(timeout=10)
                return gate.returncode, out, err

    def test_r2_r4_held_mmap_never_restores_x_after_gen(self):
        for side in (PYTHON, [suite.DRIVER]):
            for status in (0, 7):
                with self.subTest(side=side[-1], status=status):
                    self.make()
                    x = dict(id='x', paths=['a.txt'], command=['grep', '-qx', 'a', 'a.txt'])
                    self.checks(x)
                    self.call('run', prefix=PYTHON)
                    self.assertIn('x', json.loads(self.cache.read_bytes()))
                    gen = dict(id='gen', paths=['a.txt'], required=False,
                               command=['sh', '-ec', f'./wait hang; exit {status}'])
                    self.checks(gen, x)
                    code, out, err = self.mapped_write([*side, 'run'])
                    self.assertEqual(code, 1, (out, err))
                    self.assertIn(b'[FAIL] x', out)
                    if side != PYTHON:
                        self.assertEqual(json.loads(self.cache.read_bytes()), {})
                        if not status:
                            self.assertIn(b'a.txt changed during the check', out)

    def test_r4_held_mmap_between_two_kept_checks(self):
        self.make()
        x = dict(id='x', paths=['a.txt'], command=['grep', '-qx', 'a', 'a.txt'])
        self.checks(x, dict(x, id='y'))
        self.call('run', prefix=PYTHON)
        self.assertEqual(set(json.loads(self.cache.read_bytes())), {'x', 'y'})
        code, out, err = self.mapped_write([suite.DRIVER, 'between'])
        self.assertEqual(code, 1, (out, err))
        self.assertIn(b'[PASS] x (required): inputs unchanged', out)
        self.assertIn(b'[FAIL] y', out)
        self.assertEqual(set(json.loads(self.cache.read_bytes())), {'x'})

    def test_r4_held_mmap_between_input_digest_calls(self):
        self.make()
        check = dict(CHECK, paths=['a.txt'])

        def key():
            return suite.check_inputs.input_digest(self.root, check, ['a.txt'])

        before = key()
        code, out, err = self.mapped_write([suite.DRIVER, 'twice', json.dumps(check)])
        self.assertEqual(code, 0, err)
        self.assertNotEqual(before, key())
        self.assertEqual(list(map(json.loads, out.splitlines())), [before, key()])

    def test_r4_held_mmap_before_worker_dispatch(self):
        self.make()
        self.checks(dict(id='queued', paths=['a.txt'], command=['touch', 'ran']))
        code, out, err = self.mapped_write([suite.DRIVER, 'queued'])
        self.assertEqual(code, 1, (out, err))
        self.assertIn(b'changed before the check', out)
        self.assertFalse((self.root / 'ran').exists())
        self.assertEqual(json.loads(self.cache.read_bytes()), {})

    def test_r8_fresh_full_failure_before_later_abort(self):
        self.make()
        tool = self.root / 'second'
        write(tool, '#!/bin/sh\nexit 0\n')
        tool.chmod(0o755)
        command = ['sh', '-ec', 'if test -f fail; then cp .harness/check-cache.json observed; exit 1; fi']
        self.checks(dict(id='one', paths=['a.txt'], command=command),
                    dict(id='two', paths=['a.txt'], command=['./second']))
        self.call('run')
        old = json.loads(self.cache.read_bytes())
        self.assertEqual(set(old), {'one', 'two'})
        write(self.cache, {**old, 'one#base': dict(commit='c' * 40, command=command, dirty={})})
        write(self.root / 'fail', 'yes')
        write(tool, '#!/absent-interpreter\n')
        self.assertIn(b'[FAIL] one', self.call('full', 'fresh', code=2).stdout)
        self.assertEqual(json.loads((self.root / 'observed').read_bytes()), {'two': old['two']})
        self.assertEqual(json.loads(self.cache.read_bytes()), {})
        write(tool, '#!/bin/sh\nexit 0\n')
        self.assertIn(b'[FAIL] one', self.call('run', code=1).stdout)

    def test_r2_stream_large_and_partial_blocks(self):
        self.make()
        command = ['true']
        for size in (0, 55, 56, 64, 131071, 131072, 131073, 9_000_000):
            with self.subTest(size=size):
                (self.root / 'movie').write_bytes((bytes(range(256)) * (size // 256 + 1))[:size])
                self.checks(dict(id='stream', paths=['movie'], command=command))
                self.assertIn(b'exit 0', self.call('run').stdout)
                blob = hashlib.sha256((self.root / 'movie').read_bytes()).hexdigest()
                key = hashlib.sha256((json.dumps(command) + '\0movie\0' + blob).encode()).hexdigest()
                self.assertEqual(json.loads(self.cache.read_bytes()), dict(stream=key))

    def test_r2_changed_bytes_keep_exit_touch_keeps_pass(self):
        for command, kept in [('touch a.txt', True), ('cp a.txt copy && mv copy a.txt', True),
                              ('echo b >a.txt', False), ('rm a.txt', False), ('touch b.txt', False)]:
            with self.subTest(command=command):
                self.make()
                self.checks(dict(id='report', command=['sh', '-ec', command], paths=['*.txt']))
                output = self.call('run').stdout
                self.assertIn(b'exit 0', output)
                self.assertEqual(b'not kept' in output, not kept)
                self.assertEqual('report' in json.loads(self.cache.read_bytes()), kept)
        self.make()
        self.checks(dict(id='broken', command=['sh', '-ec', 'echo b >a.txt; exit 7'], paths=['*.txt']))
        self.assertIn(b'exit 7', self.call('run', code=1).stdout)
        self.assertEqual(json.loads(self.cache.read_bytes()), {})

    def test_r2_large_file_list_keeps_order_across_halves(self):
        self.make()
        for i in range(513):
            write(self.root / f'inputs/{i}', str(i))
        names = suite.quality.project_files(self.root)
        expected = suite.check_inputs.input_digest(self.root, CHECK, names)
        self.assertEqual(json.loads(self.call('digest', json.dumps(CHECK)).stdout), expected)

    def test_r2_r4_known_nonfiles_and_nested_checkout(self):
        self.make('normal')
        for name, target in [('loop', 'loop'), ('device', '/dev/null'), ('through', 'dir/child'), ('Cargo.toml', 'loop')]:
            (self.root / name).symlink_to(target)
        write(self.root / '.venv', 'file')
        write(self.root / 'dir/file', 'tracked')
        suite.projects.git(self.world, 'add', 'dir/file')
        shutil.rmtree(self.root / 'dir')
        write(self.root / 'dir', 'file now')
        (self.root / 'a.txt').unlink()
        write(self.root / 'a.txt/f', 'child')
        suite.projects.git(self.world, 'init', '-q', 'wt/one')
        write(self.root / 'wt/one/a', 'checkout')
        args = ('digest', json.dumps(CHECK))
        names = suite.quality.project_files(self.root)
        for name in ('a.txt', 'dir/file', 'loop', 'device', 'through', 'wt/one/'):
            self.assertIn(name, names)
        self.assertEqual(json.loads(self.call(*args).stdout), suite.check_inputs.input_digest(self.root, CHECK, names))
        self.checks(CHECK)
        self.assertIn(b'exit 0', self.call('run').stdout)
        self.checks(dict(id='folder', paths=['a.txt'], command=['touch', 'a.txt']))
        self.assertNotIn(b'not kept', self.call('run').stdout)
        self.assertIn(b'unchanged', self.call('run').stdout)

    def test_r2_unix_socket_without_git(self):
        self.make()
        with socket.socket(socket.AF_UNIX) as sock:
            previous = Path.cwd()
            try:
                os.chdir(self.root)
                sock.bind('socket')
            except PermissionError as error:
                self.skipTest(f'needs local socket binding: {error}')
            finally:
                os.chdir(previous)
            names = suite.quality.project_files(self.root)
            self.assertIn('socket', names)
            result = self.call('digest', json.dumps(CHECK))
            self.assertEqual(json.loads(result.stdout), suite.check_inputs.input_digest(self.root, CHECK, names))

    def test_r4_scoped_unreadable_directory_and_file(self):
        for kind in ('unreadable', 'no-git'):
            self.make(kind)
            if kind == 'no-git':
                write(self.root / 'locked/hidden', 'bad')
                (self.root / 'locked').chmod(0)
                self.addCleanup((self.root / 'locked').chmod, 0o700)
            self.checks(dict(id='blocked', command=['touch', 'wrong'], paths=['loc?ed/h*']),
                        dict(id='good', command=['touch', 'ran'], paths=['a.txt']))
            output = self.call('run', code=1).stdout
            self.assertIn(b'locked', output)
            self.assertIn(b'[PASS] good', output)
            self.assertTrue((self.root / 'ran').is_file())
            self.assertFalse((self.root / 'wrong').exists())
            self.assertEqual(set(json.loads(self.cache.read_bytes())), {'good'})
            self.checks(dict(id='good', command=['touch', 'ran'], paths=['a.txt']))
            self.assertIn(b'unchanged', self.call('run').stdout)

    def test_r4_relative_diagnostic_before_and_after(self):
        for mode in ('before', 'after', 'pipe'):
            self.make()
            name = 'subdirectory/an-input-with-a-long-file-name.txt'
            write(self.root / name, 'input')
            if mode == 'before':
                (self.root / name).chmod(0)
            change = f'rm {name} && mkfifo {name}' if mode == 'pipe' else f'chmod 000 {name}'
            self.checks(dict(id='blocked', command=['sh', '-ec', change], paths=['**/*.txt']),
                        dict(id='good', command=['true'], paths=['a.txt']))
            output = self.call('run', code=1).stdout
            self.assertIn(name.encode(), output)
            self.assertNotIn(os.fsencode(self.root), output)
            self.assertIn(b'[PASS] good', output)
            self.assertEqual(set(json.loads(self.cache.read_bytes())), {'good'})

    def test_r2_r4_unwritable_cache_is_advisory(self):
        for how in ('folder', 'linked-cache', 'linked-parent', 'readonly'):
            with self.subTest(how=how):
                self.make()
                self.checks(dict(CHECK, paths=['a.txt']))
                target = self.world / 'target'
                target.mkdir()
                if how == 'linked-parent':
                    self.cache.parent.symlink_to(target)
                else:
                    self.cache.parent.mkdir()
                    if how == 'folder':
                        self.cache.mkdir()
                    if how == 'linked-cache':
                        self.cache.symlink_to(target / 'cache')
                    if how == 'readonly':
                        self.cache.parent.chmod(0o555)
                        self.addCleanup(self.cache.parent.chmod, 0o755)
                done = self.call('run')
                self.assertIn(b'[PASS] x', done.stdout)
                self.assertIn(b'[WARN]', done.stderr)
                self.assertEqual(list(target.iterdir()), [])

    def test_r4_bad_entry_and_python_unreadable_base_do_not_drop_a_good_pass(self):
        self.make()
        self.checks(dict(CHECK, paths=['a.txt']))
        self.call('run', prefix=PYTHON)
        good = json.loads(self.cache.read_bytes())
        base = dict(commit='c' * 40, command=['true'], dirty={'x': 'unreadable'})
        write(self.cache, {**good, 'x#base': base, 'other': [], 'empty': ''})
        self.assertEqual(json.loads(self.call('read').stdout), good)
        self.assertIn(b'unchanged', self.call('run').stdout)
        self.assertEqual(json.loads(self.cache.read_bytes()), good)

    def test_r6_judge_rechecked_at_load(self):
        self.make()
        self.checks(dict(CHECK, paths=['a.txt']))
        self.call('run')
        self.assertIn(b'needs the program', self.call('read', 'invalidate', code=2).stderr)

    def test_r4_r8_log_link(self):
        self.make()
        self.checks(dict(id='log', command=['sh', '-ec', 'echo error; exit 1']))
        log = self.root / 'logs/log.log'
        log.parent.mkdir()
        log.symlink_to('../a.txt')
        result = self.call('logs', code=1).stdout
        self.assertIn(b'could not be kept', result)
        self.assertIn(b'error', result)
        self.assertEqual((self.root / 'a.txt').read_bytes(), b'a\n')

    def test_r2_invalid_timeout_seconds_refused_before_execution(self):
        self.make()
        for value in ('soon', -1, True):
            self.checks(dict(id='no', command=['touch', 'wrong'], timeout_seconds=value))
            self.assertIn(b'timeout_seconds', self.call('run', code=2).stderr)
            self.assertFalse((self.root / 'wrong').exists())

    def git_stub(self, body):
        tool = self.world / 'git'
        actual = shutil.which('git', path=self.env['PATH'])
        write(tool, '#!/bin/sh\n' + body + f'\nexec "{actual}" "$@"\n')
        tool.chmod(0o755)
        self.env['PATH'] = str(self.world) + ':' + self.env['PATH']

    def test_r3_r4_cut_rev_parse(self):
        self.make('normal')
        self.git_stub('if [ "$1" = rev-parse ]; then printf %s ' + 'c'*40 + '; exit 0; fi')
        self.assertIn(b'incomplete commit', self.call('inputs', json.dumps(CHECK), code=2).stderr)

    def test_r3_r4_broken_git_dir_disables_walk(self):
        self.make()
        self.env['GIT_DIR'] = str(self.root / 'no-repo')
        self.assertIn(b'git ls-files', self.call('digest', json.dumps(CHECK), code=2).stderr)

    def test_r4_non_utf8_match_only_fails_its_check(self):
        self.make('normal')
        self.git_stub(r'''if [ "$1 $2" = "ls-files -co" ]; then printf 'raw-\377\000a.txt\000'; exit 0; fi''')
        self.checks(dict(id='bad', command=['touch', 'wrong'], paths=['raw-*']),
                    dict(id='good', command=['true'], paths=['a.txt']))
        output = self.call('run', code=1).stdout
        self.assertIn(b'raw-', output)
        self.assertIn(b'UTF-8', output)
        self.assertIn(b'[PASS] good', output)
        self.assertFalse((self.root / 'wrong').exists())

    def selector(self, command, **options):
        self.make('normal')
        check = dict(id='select', command=[*command, '{affected:cargo}'], **options)
        self.checks(check)
        write(self.root / '.agents/lib/affected.py', '')
        write(self.root / '.agents/schemas/modules.json', dict(format_version=1, modules=dict(
            pace=dict(purpose='selection', paths=['.agents/lib/affected.py'], commands=[], settings=[]))))
        write(self.cache.parent / '.gitignore', '*\n')
        return check

    def test_r2_r4_confirm_base_after_execution(self):
        for change, why in [('echo report >a.txt', b'a.txt'), ('git commit -qm advanced --allow-empty', b'HEAD')]:
            self.selector(['sh', '-ec', change])
            output = self.call('run').stdout
            self.assertIn(why + b' changed during the check', output)
            self.assertIn(b'exit 0', output)
            self.assertEqual(json.loads(self.cache.read_bytes()), {})

    def test_r3_r4_failed_untracked_list_forces_whole_and_discards_old_base(self):
        check = self.selector(['true'])
        base = suite.check_inputs.base_of(self.root, check)
        self.assertTrue(base)
        write(self.cache, {'select#base': base})
        self.git_stub('if [ "$1 $2" = "ls-files --others" ]; then exit 1; fi')
        args = ('inputs', json.dumps(check), json.dumps(base))
        self.assertEqual(self.call(*args).stdout.splitlines()[-2:], [b'null', b'null'])
        self.assertIn(b'--workspace', self.call('argv').stdout)
        self.assertEqual(json.loads(self.cache.read_bytes()), {})

    def test_r4_verify_before_worker_at_hit_and_at_selector_skip(self):
        for where in ('worker', 'hit', 'skip'):
            with self.subTest(where=where):
                check = self.selector(['sh', '-ec', 'touch wrong'], paths=['a.txt'])
                if where == 'hit':
                    write(self.cache, {'select': '0' * 64})
                if where == 'skip':
                    write(self.cache, {'select#base': suite.check_inputs.base_of(self.root, check)})
                out = self.call('stale', code=1).stdout
                if where == 'skip':
                    self.assertIn(b'{affected:cargo} []', out)
                if where == 'hit':
                    self.assertNotIn(b'{affected:cargo}', out)
                self.assertIn(b'changed before the check', out)
                self.assertFalse((self.root / 'wrong').exists())
                self.assertEqual(json.loads(self.cache.read_bytes()), {})


if __name__ == '__main__':
    unittest.main()
