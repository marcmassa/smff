"""FEAT-024 T42. The real smff command in temporary copies of the twins."""
import json
import os
import shutil
import subprocess as sp
import sys
import unittest
from unittest.mock import patch

import factory_support as fs
from factory_support import A, B, PYTHON, ask, commit, head, quiet, results
import rs_probe
import twins
from twins import projects, observe
from twins.seed import document, put

QUEUE, RESULTS = 'verify/queue.json', 'verify/verified.json'
OLD = '[ -x ./.agents/bootstrap.sh ] && ./.agents/bootstrap.sh verify --queue >/dev/null 2>&1 || true'
LINE = OLD.replace('--queue', '--queue --start')
RUST = []


def setUpModule():
    global RS, BUILD_ENV
    work, env = rs_probe._workspace()
    RS = work / 'rs'
    BUILD_ENV = dict(env, SMFF_SOURCE=A, CARGO_PROFILE_DEV_DEBUG='0')
    if sys.platform == 'darwin':
        BUILD_ENV['SDKROOT'] = sp.check_output(['/usr/bin/xcrun', '--show-sdk-path'], text=True, stderr=sp.PIPE).strip()
    shutil.copytree(rs_probe.ROOT / 'rs', RS, ignore=shutil.ignore_patterns('target'))
    RUST[:] = [str(RS / 'target/debug/smff'), 'verify']
    build()


def build():
    done = rs_probe.invoke(RS, 'cargo', 'build', '--offline', '--locked', '-j2', '-p', 'smff', '--features', 'unswitched',
                           env=BUILD_ENV, check=False, timeout=110)
    if done.returncode:
        raise AssertionError(done.stderr.decode())


class Queue(fs.One):
    def call(self, *args, code=0, prefix=None, **env):
        found = ask(self.world, [*(prefix or RUST), *args], **env)
        self.assertEqual(found[0], code, found)
        return found[1] + found[2]

    def queue(self, *commits):
        document(self.world / QUEUE, [dict(commit=oid, root=str(self.root)) for oid in commits])

    def queued(self):
        return [item['commit'] for item in json.loads((self.world / QUEUE).read_bytes())]


class Programs(Queue):
    def missing(self):
        oid = commit(self.world, *fs.start(self.root, B))
        fs.start(self.root)
        document(self.world / RESULTS, {oid: dict(result='pass', judge='commit', program=B)})
        return oid

    def test_r6_status(self):
        oid = self.missing()
        self.assertIn('./rs/build.sh ' + B, self.call('--status', code=2))
        # A stale hit must not even be opened.
        (self.world / RESULTS).unlink()
        os.mkfifo(self.world / RESULTS)
        self.assertIn('./rs/build.sh ' + B, self.call('--status', oid, code=2))

    def test_r6_drain(self):
        oid = self.missing()
        self.queue(oid)
        said = self.call('--drain', code=2)
        self.assertIn('./rs/build.sh ' + B, said)
        self.assertIn('build it, then queue it again', said)
        self.assertFalse(self.tree.exists())
        self.assertEqual(self.queued(), [])

    def test_r6_contained(self):
        oid = self.missing()
        later = commit(self.world, *fs.START, fs.RECORD)
        self.queue(oid, later)
        said = self.call('--drain', code=2)
        self.assertIn('./rs/build.sh ' + B, said)
        self.assertNotIn('[SKIP] ' + oid[:12], said)
        self.assertIn('[PASS] full verification of ' + later[:12], said)
        self.assertEqual(self.queued(), [])

    def test_r6_installation_and_exact_commit(self):
        oid = fs.ignore(self.world)
        row = dict(result='pass', judge='commit', program=A, tree=head(self.world, 'HEAD^{tree}'))
        document(self.world / RESULTS, {oid: row})
        self.assertIn('[NONE]', self.call('--status', code=3))
        self.queue(oid)
        self.assertIn('judged by the installation', self.call('--drain'))
        self.assertEqual(self.record()['judge'], 'installation')
        self.assertIn('judged by the installation', self.call('--status'))
        commit(self.world)
        self.call('--status', code=3)  # the same tree is not a result of this commit
        fs.forget(self.world, A)
        self.assertIn('./rs/build.sh ' + A, self.call('--status', oid, code=2))

    def test_r2_r7_kept_fail_and_missing(self):
        self.call('--status', code=3)
        self.call('--status', 'no-such-branch', code=3)
        self.call('--queue', prefix=PYTHON)
        document(self.world / RESULTS, {self.head: dict(result='fail')})
        self.assertIn('[FAIL]', self.call('--status', code=1))
        self.assertEqual(self.call('--drain'), '')  # Python also skips completed failures
        self.assertFalse(self.tree.exists())
        self.call('--queue')
        document(self.world / RESULTS, {self.head: dict(result='pass', judge='installation')})
        self.call('--status', code=3)
        self.assertIn('[PASS]', self.call('--drain'))
        self.assertIn('[PASS]', self.call('--status', prefix=PYTHON))

    def test_r2_r7_moved_branch_and_gone_commit(self):
        quiet(self.world, 'branch', 'topic')
        self.call('--queue', prefix=PYTHON)
        self.call('--queue', 'topic')
        later = commit(self.world)
        quiet(self.world, 'branch', '-f', 'topic', later)
        self.assertEqual(self.queued(), [self.head])
        gone = 'f' * 40
        self.queue(gone, self.head)
        document(self.world / RESULTS, {gone: dict(result='pass')})
        said = self.call('--drain', code=2)
        self.assertIn('not a commit: ' + gone, said)
        self.assertIn('[PASS] full verification of ' + self.head[:12], said)
        self.assertEqual(self.queued(), [])
        self.assertNotIn(later, results(self.world))

    def test_r5_refuses_before_writing(self):
        put(self.root / '.harness/backups/x/journal.json', b'{"state":"started"}')
        for action in ('--queue', '--drain', '--status', '--install-hooks', '--start'):
            self.assertIn('was cut', self.call(action, code=2))
        self.assertFalse((self.world / QUEUE).exists())


class State(Queue):
    def test_r4_broken_queue_preserved(self):
        file = self.world / QUEUE
        for data in (b'', b'[', b'{}', b'[null]', b'[{"commit":"HEAD"}]', b'[{"commit":1}]'):
            put(file, data)
            for option in ('--drain', '--queue'):
                said = self.call(option, code=2)
                self.assertIn('queue.json', said)
                self.assertIn('move it away', said)
                self.assertIn('verify --queue <commit>', said)
                self.assertEqual(file.read_bytes(), data)
        file.unlink()
        for name, option in [('queue.json', '--queue'), ('verified.json', '--status'),
                             ('state.lock', '--queue'), ('drain.lock', '--drain')]:
            target = self.world / 'mine'
            put(target, b'[]')
            link = file.with_name(name)
            link.unlink(missing_ok=True)
            link.symlink_to(target)
            said = self.call(option, code=2)
            self.assertIn(name, said)
            if name.endswith('.lock'):
                self.assertIn('delete that file', said)
            self.assertEqual(target.read_bytes(), b'[]')
            link.unlink()
            os.mkfifo(link)
            self.assertIn(name, self.call(option, code=2))
            link.unlink()

    def test_r4_alias_of_drain_lock_cannot_deadlock(self):
        place = self.world / 'verify'
        place.mkdir(exist_ok=True)
        (place / 'drain.lock').touch()
        os.link(place / 'drain.lock', place / 'state.lock')
        said = self.call('--drain', code=2, timeout=4)
        self.assertIn('state.lock', said)
        self.assertIn('delete that file', said)

    def test_r4_unseen_hooks(self):
        import unseen
        self.call('--install-hooks')
        hooks = ['.git/hooks/post-commit', '.git/hooks/post-merge']
        for name in hooks:
            for fault in unseen.FAULTS:
                with self.subTest(name=name, fault=fault), unseen.copy(self.world) as world:
                    case = dict(args=['--install-hooks'], project='merged',
                                writes={hook: 'chmod +x on a preceding hook' for hook in hooks})
                    unseen.challenge(world, name, fault, case, RUST, 5, unseen.LIMIT)

    def test_r4_short_write_keeps_previous_queue(self):
        self.queue(self.head)
        commit(self.world)
        file = self.world / QUEUE
        before = file.read_bytes()
        # A partial write followed by EFBIG. Git and the reader need no file growth.
        cap = ('import os, resource, signal, sys; signal.signal(signal.SIGXFSZ,signal.SIG_IGN); '
               'resource.setrlimit(resource.RLIMIT_FSIZE,(32,32)); os.execv(sys.argv[1],sys.argv[1:])')
        self.assertIn('queue.json', self.call('--queue', prefix=[sys.executable, '-c', cap, *RUST], code=2))
        self.assertEqual(before, file.read_bytes())
        self.assertFalse(list(file.parent.glob('*.tmp')))

    def test_r4_killed_git_is_not_a_negative_answer(self):
        self.queue(self.head, commit(self.world))
        real = shutil.which('git', path=observe.environment(self.world)['PATH'])
        put(self.world / 'bin/git', f'#!/bin/sh\nif [ "$1" = merge-base ]; then kill -9 $$; fi\nexec "{real}" "$@"\n'.encode(), True)
        path = str(self.world / 'bin') + ':' + observe.environment(self.world)['PATH']
        self.assertIn('killed', self.call('--drain', code=2, PATH=path))
        self.assertEqual(len(self.queued()), 2)
        self.assertEqual(results(self.world), {})

    def test_r2_r7_missing_parent_does_not_block_the_queue(self):
        tree = head(self.world, 'HEAD^{tree}')
        lost = quiet(self.world, 'commit-tree', '-m', 'lost', tree)
        child = quiet(self.world, 'commit-tree', '-m', 'child', '-p', lost, tree)
        # Keep B on a branch. Otherwise checkout of C itself tries to walk
        # the lost parent to warn about abandoning a detached commit.
        quiet(self.world, 'update-ref', 'refs/heads/broken', child)
        (self.root / '.git/objects' / lost[:2] / lost[2:]).unlink()
        # Git 2.39 ends with 1 there, which is also its word for no.
        real = shutil.which('git', path=observe.environment(self.world)['PATH'])
        old = f'#!/bin/sh\n[ "$1" = merge-base ] || exec "{real}" "$@"\n"{real}" "$@" || exit 1\n'
        put(self.world / 'bin/git', old.encode(), True)
        for more in {}, dict(PATH=str(self.world / 'bin') + ':' + observe.environment(self.world)['PATH']):
            with self.subTest(old=bool(more)):
                self.queue(child, self.head)
                said = self.call('--drain', **more)
                self.assertIn('[WARN] git merge-base --is-ancestor', said)
                self.assertCountEqual([oid for oid, row in results(self.world).items() if row['result'] == 'pass'], [child, self.head])
                self.assertEqual(self.queued(), [])
                (self.world / 'verify/verified.json').unlink()

    def test_r2_r7_main_worktree_fallback(self):
        source, drain = self.world / 'source', self.world / 'drain'
        for folder in (source, drain):
            quiet(self.world, 'worktree', 'add', '-q', '--detach', str(folder))
            (folder / 'check.sh').unlink()
        put(self.root / '.git/info/exclude', b'/.agents/extra\n')
        put(self.root / '.agents/extra', b'only main')
        self.call('--root', str(source), '--queue')
        self.call('--root', str(drain), '--drain')
        self.assertTrue((self.tree / '.agents/extra').is_file(), 'did not use main')
        self.assertEqual((self.tree / '.agents/extra').read_bytes(), b'only main')

    def test_r2_r7_worktree_and_fallback(self):
        side = self.world / 'side'
        quiet(self.world, 'worktree', 'add', '-q', '-b', 'side', str(side))
        put(self.root / '.git/info/exclude', b'/.agents/extra\n')
        put(side / '.agents/extra', b'side')
        put(self.root / '.agents/extra', b'main')
        self.call('--root', str(side), '--queue', prefix=PYTHON)
        self.call('--queue')  # deduplication retains the first root
        self.call('--drain')
        self.assertEqual((self.tree / '.agents/extra').read_bytes(), b'side')
        self.call('--root=' + str(side), '--queue', commit(self.world))
        quiet(self.world, 'worktree', 'remove', '--force', str(side))
        self.call('--drain')
        self.assertEqual((self.tree / '.agents/extra').read_bytes(), b'main')

    def test_r2_r4_project_hooks(self):
        folder = self.root / 'git hooks'
        quiet(self.world, 'config', 'core.hooksPath', folder.name)
        commit_hook = folder / 'post-commit'
        merge = folder / 'post-merge'
        put(commit_hook, ('#!/bin/sh\necho mine\nexit 0\n' + OLD + '\n').encode())
        put(merge, b'#!/usr/bin/env python3\nprint("other")')
        merge.chmod(0o640)
        self.assertIn('post-commit, post-merge', self.call('--install-hooks'))
        self.assertIn('already installed', self.call('--install-hooks', prefix=PYTHON))
        self.assertIn('already installed', self.call('--install-hooks'))
        self.assertEqual(commit_hook.read_text().splitlines(), ['#!/bin/sh', 'echo mine', 'exit 0', LINE])
        self.assertEqual(merge.read_text().splitlines(), ['#!/usr/bin/env python3', 'print("other")', LINE])
        self.assertEqual(merge.stat().st_mode & 0o777, 0o751)
        self.assertTrue(os.access(commit_hook, os.X_OK))
        for name in ('post-commit', 'post-merge'):
            file = folder / name
            before = file.read_bytes()
            file.unlink()
            os.mkfifo(file)
            self.assertIn(name, self.call('--install-hooks', code=2))
            file.unlink()
            put(file, before)

    def test_r2_no_hooks_in_verification_tree(self):
        put(self.root / '.harness/verification-tree', b'here')
        for action, verb in (('--queue', 'queue'), ('--queue --start', 'queue'), ('--start', 'queue'),
                             ('--drain', 'drain'), ('--install-hooks', 'install hooks')):
            self.assertEqual(self.call(*action.split()), f'[SKIP] a verification tree does not {verb}\n')
        self.assertFalse((self.root / '.git/hooks/post-merge').exists())
        self.assertFalse((self.world / QUEUE).exists())

    def test_r4_unseen_queue_and_status(self):
        # The candidate was challenged in phase 20. Hold that project fixed outside
        # each copy, so unseen mutates every queue, result and program in the copy.
        import unseen
        original = projects.prepare
        oid = self.head

        def ready(world, name):
            original(world, 'empty')
            fs.store(world, A)
            if name in ('old-queue', 'merged'):
                document(world / QUEUE, [dict(commit=oid)] if name == 'merged' else [dict(commit='0' * 40)])
            if name != 'old-queue':
                document(world / RESULTS, {oid: dict(result='pass' if name != 'normal' else 'fail')})

        writes = {f'@/verify/{name}': 'The drain locks the queue and removes completed entries'
                  for name in ('drain.lock', 'state.lock', 'queue.json')}
        with patch.object(projects, 'prepare', ready):
            jobs = [dict(project='normal', args=['--status'], decides='@/' + RESULTS, expected_exit=dict(code=1)),
                    dict(project='old-queue', args=['--drain'], decides='@/' + QUEUE, expected_exit=dict(code=2), writes=writes),
                    dict(project='tracked', args=['--status']), dict(project='merged', args=['--drain'], writes=writes)]
            self.assertGreaterEqual(unseen.check([*RUST, '--root', str(self.root)], jobs), 48)


class Twins(unittest.TestCase):
    def test_r2_r3_r7_twins(self):
        held = []

        def ready(world, name, command=None):
            fs.prepare(world, name, command)
            oid = head(world)
            if name == 'old-queue':
                # Replay the fixture's three successive commits with their own start.
                ids = []
                for item in json.loads((world / QUEUE).read_bytes()):
                    quiet(world, 'read-tree', item['commit'])
                    quiet(world, 'add', '-f', *fs.START, fs.RECORD, fs.VERSIONS)
                    parent = ['-p', ids[-1]] if ids else []
                    ids.append(quiet(world, 'commit-tree', *parent, '-m', 'old', quiet(world, 'write-tree')))
                quiet(world, 'read-tree', 'HEAD')
                document(world / QUEUE, [dict(commit=i, root='.') for i in ids])
            if name in ('lfs', 'tree-held'):
                document(world / QUEUE, [dict(commit=oid)])
            if name == 'tree-held':
                held.append((oid, (world / QUEUE).read_text()))
            if name == 'merged':
                document(world / RESULTS, {oid: dict(result='fail', finished='yesterday', log='mine')})
            if name == 'runs':
                put(world / 'project/.git/hooks/post-commit', ('#!/bin/sh\necho mine\n' + OLD + '\n').encode())

        compare = twins.compare

        def same(expected, actual, accepted=()):
            prefix, mark, body = expected['stdout'].partition('[INFO] full verification')
            if mark:
                expected['stdout'] = mark + body
            expected, actual = fs.plain(expected), fs.plain(actual)
            if sys.version_info < (3, 13) and expected['stderr'].startswith('usage: '):  # those break the lines elsewhere
                expected, actual = (dict(one, stderr=' '.join(one['stderr'].split())) for one in (expected, actual))
            if mark:
                expected = fs.translate(expected, 'commit')
                # Rust retires ancestors only after their covering check finishes.
                expected['stdout'] += prefix
            if held:
                oid, queued = held.pop()
                busy = 'the verification tree is busy: <root>/verify\n'
                failure = f'[FAIL] full verification of {oid[:12]}: ' + busy
                recovery = ('[INFO] Kept 1 commit queued. Fix the problem and run verify --drain again.\n'
                            'To drop a commit, wait until hooks and verification are idle, then remove its entry '
                            'from the JSON array in <root>/verify/queue.json.\n')
                reason = 'A busy tree leaves this commit queued for retry in Rust.'
                accepted = [dict(field=key, python=left, rust=right, reason=reason) for key, left, right in (
                    ('file:verify/queue.json', '[]\n', queued),
                    ('stdout', failure, failure + recovery))]
            compare(expected, actual, accepted)

        def case(project, *args, kind='normal', code=0):
            return dict(project=project, name=' '.join((project, *args)), kind=kind, args=list(args),
                        expected_exit=dict(code=code, reason='verify.py exit for this action'))

        cases = [case('runs', '--install-hooks'), case('crlf', '--fresh'), case('crlf', '--queue', '--fresh'), case('lfs', '--drain'),
                 case('old-queue', '--drain'), case('merged', '--status', kind='broken', code=1),
                 case('tracked', '--status', kind='broken', code=3), case('tracked', '--queue', 'missing', kind='broken', code=2),
                 case('tree-held', '--drain', kind='hostile', code=2), case('runs', '--status', '--start', kind='broken', code=2)]
        with patch.object(projects, 'prepare', ready), patch.object(twins, 'compare', same):
            twins.check(dict(command='verify', git=True, cases=cases), python=PYTHON, rust=RUST, timeout=15)


if __name__ == '__main__':
    unittest.main()
