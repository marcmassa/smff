"""R3/R4/R7/R8. Publication, real objects and the boundary of one queue entry."""
import os
from pathlib import Path
import runpy
import shutil
import unittest

from factory_support import B, PYTHON, SOURCE, ask, commit, head, results, store
from test_rs_integrate import RS, Repo, setUpModule
from twins import observe
from twins.seed import put

queue = runpy.run_path(str(Path(__file__).with_name('test_rs_integrate.queue.py')))


class Receive(Repo):
    def before_check(self, *args):
        said = self.call('topic', *args, code=2)
        self.assertEqual(head(self.world), self.head)
        self.assertEqual(results(self.world), {})
        return said

    def test_r4_merge_head(self):
        tip = self.topic()
        put(self.root / '.git/MERGE_HEAD', (tip + '\n').encode())
        self.assertIn('MERGE_HEAD', self.call('topic', code=2))
        self.assertEqual(results(self.world), {})
        self.assertEqual(head(self.world), self.head)

    def test_r14_r15_zones(self):
        put(self.root / 'tests/zones.txt', b'x')
        tip = commit(self.world, 'tests/zones.txt')
        topic = self.topic(check=b'#!/bin/sh\necho "$SMFF_ZONES|$SMFF_ZONES_FROM"\n')
        self.call('topic', SMFF_ZONES='0' * 40)
        self.merged(topic, tip)
        merge = head(self.world)
        row = results(self.world)[merge]
        told = Path(row['log']).read_text()
        self.assertTrue(told.startswith(tip + '|/'), told)
        self.assertEqual((row['result'], row['exit']), ('zones', 0))
        self.assertEqual([e['result'] for e in self.events() if e['event'] == 'verification finished'], ['unknown'])
        verify = [RS[0], 'verify', '--root', '.']
        self.assertEqual(ask(self.world, [*verify, '--status', merge])[0], 3)
        self.assertEqual([ask(self.world, [*verify, *args])[0] for args in (['--queue', merge], ['--drain'])], [0, 0])
        self.assertEqual(results(self.world)[merge], row, 'the hooks do not verify it again')
        self.assertEqual(ask(self.world, [*verify, merge], SMFF_ZONES=tip)[0], 0)
        self.assertEqual((results(self.world)[merge]['result'], Path(row['log']).read_text()), ('pass', '|\n'))

    def test_r4_index_lock(self):
        self.topic()
        put(self.root / '.git/index.lock', b'')
        self.assertIn('index.lock', self.call('topic', code=2))
        self.assertEqual(results(self.world), {})
        self.assertEqual(head(self.world), self.head)

    def test_r4_symbolic(self):
        self.topic()
        self.git('symbolic-ref', 'refs/heads/alias', 'refs/heads/main')
        said = self.before_check('--into', 'alias')
        self.assertIn('symbolic', said)
        self.assertIn('main', said)

    def test_r4_single_checkout(self):
        self.topic()
        other = self.world / 'second'
        self.git('worktree', 'add', '--force', '-q', str(other), 'main')
        said = self.before_check()
        for folder in (other, self.root):
            self.assertIn(str(folder), said)

    def test_r3_r7_post_merge_commit(self):
        tip = self.topic()
        put(self.root / '.git/hooks/post-merge', b"""#!/bin/sh
test "$(git symbolic-ref -q HEAD)" = refs/heads/main || exit 0
git commit --allow-empty -qm received
""", True)
        said = self.call('topic')
        merge = head(self.world, 'main^')
        self.assertEqual(head(self.world, 'main^^2'), tip)
        self.assertIn('[PASS] main moved to ' + merge[:12], said)
        for word in ('[RETRY]', '[SKIP]'):
            self.assertNotIn(word, said)
        self.assertEqual([(e['result'], e['commit']) for e in self.events() if e['event'] == 'merge finished'],
                         [('merged', merge)])

    def test_r7_switch_inside_git(self):
        self.topic()
        path = observe.environment(self.world)['PATH']
        git = shutil.which('git', path=path)
        put(self.world / 'bin/git', f"""#!/bin/sh
case "$*" in *"merge --ff-only "*) "{git}" switch -qc side || exit ;; esac
exec "{git}" "$@"
""".encode(), True)
        said = self.call('topic', code=2, PATH=f'{self.world}/bin:{path}')
        self.assertIn('main', said)
        self.assertIn('side', said)
        self.assertIn('moved to the merge', said)
        self.assertIn(head(self.world, 'side')[:12], said)
        self.assertEqual(head(self.world, 'side^2'), head(self.world, 'topic'))
        self.assertIn('git status', said)
        self.assertEqual(head(self.world, 'main'), self.head)
        self.assertNotIn('[PASS] main moved', said)
        self.assertEqual(self.events()[-1]['result'], 'refused')

    def test_r4_unwritable(self):
        folder = self.root / 'locked'
        put(folder / 'one', b'old')
        old = commit(self.world, 'locked/one')
        self.topic('topic', ('locked/one', 'new'), ('addition', 'new'))
        folder.chmod(0o555)
        self.addCleanup(folder.chmod, 0o755)
        said = self.call('topic', code=2)
        self.assertEqual(head(self.world), old)
        self.assertIn('git status', said)
        self.assertEqual((folder / 'one').read_bytes(), b'old')


class Entries(queue['Queue']):
    def test_r4_r7_unreadable_parent(self):
        self.git('branch', 'other', self.git('commit-tree', '-m', 'orphan', 'HEAD^{tree}'))
        self.queue('other', 'topic')
        tip = self.topic()
        # Reproduce an older Git's status and stderr on the fallback query.
        path = observe.environment(self.world)['PATH']
        git = shutil.which('git', path=path)
        put(self.world / 'bin/git', f"""#!/bin/sh
case "$*" in *"merge-base {self.head} "*) echo "error: Could not read a parent" >&2; exit 1 ;; esac
exec "{git}" "$@"
""".encode(), True)
        self.assertIn('Could not read a parent', self.call('--drain', code=2, PATH=f'{self.world}/bin:{path}'))
        self.assertEqual(self.queued(), ['other'])
        self.merged(tip)

    def test_r4_r7_shallow(self):
        tip = self.topic()
        put(self.root / '.git/shallow', (tip + '\n').encode())
        self.queue('topic')
        self.assertIn('git merge:', self.call('--drain', code=2))
        self.assertEqual(self.queued(), ['topic'])
        self.assertEqual(head(self.world), self.head)

    def test_r2_unrelated(self):
        self.git('branch', 'other', self.git('commit-tree', '-m', 'orphan', 'HEAD^{tree}'))
        self.queue('other', 'topic')
        tip = self.topic()
        said = self.call('--drain', code=1)
        self.assertIn('other does not merge cleanly', said)
        self.assertEqual(self.queued(), [])
        self.merged(tip)

    def test_r2_unsigned(self):
        self.topic()
        self.git('config', 'merge.verifySignatures', 'true')
        self.queue('topic')
        self.assertIn('does not merge cleanly', self.call('--drain', code=1))
        self.assertEqual(self.queued(), [])
        self.assertEqual(results(self.world), {})

    def test_r7_r8_child_exits(self):
        for code in (129, 137, 139, 192, -9):
            action = f'exit {code}' if code > 0 else 'kill -9 $$'
            self.topic(f'x{code}', check=f'#!/bin/sh\n{action}\n'.encode())
        tip = self.topic()
        self.queue('x129', 'x137', 'x139', 'x192', 'x-9', 'topic')
        said = self.call('--drain', code=129)
        self.assertEqual(self.queued(), [])
        self.assertEqual(said.count('[FAIL] the merge'), 5)
        self.assertEqual(sorted(r['exit'] for r in results(self.world).values() if r['result'] == 'fail'), [-9, 129, 137, 139, 192])
        self.merged(tip)


class Original(Repo):
    def test_r3_config_space(self):
        self.topic(check=b'''#!/bin/sh
test "$GIT_CONFIG_COUNT" = 2 && test "$(git config test.keep)" = first &&
test "$(git config --bool core.useReplaceRefs)" = false
''')
        self.call('topic', GIT_CONFIG_COUNT=' 1', GIT_CONFIG_KEY_0='test.keep', GIT_CONFIG_VALUE_0='first')

    def replace(self, tip, name):
        self.git('config', 'core.useReplaceRefs', 'true')
        self.git('replace', head(self.world, tip + ':' + name), head(self.world, 'main:' + name))

    def broken(self):
        tip = self.topic('topic', ('a.txt', 'broken'), check=b'''#!/bin/sh
echo "args $*"
case "$*" in *--fresh*) ;; *) test ! -f "$HOME/cached-pass" || exit 0 ;; esac
echo "replace=$GIT_NO_REPLACE_OBJECTS"
cat a.txt
git show HEAD:a.txt
grep -q broken a.txt && exit 7
exit 0
''')
        self.replace(tip, 'a.txt')
        return tip

    def test_r3_verify_blob(self):
        tip = self.broken()
        (self.world / 'home/cached-pass').touch()
        rc, out, err = ask(self.world, [RS[0], 'verify', tip])
        self.assertEqual(rc, 7, (out, err))
        self.assertIn('--fresh', out)
        self.assertIn('replace=1\nbrokenbroken', out)
        self.assertEqual(results(self.world)[tip]['exit'], 7)

    def test_r3_reused_tree(self):
        tip = self.broken()
        verify = [RS[0], 'verify', tip]
        self.assertEqual(ask(self.world, verify)[0], 7)
        # Reproduce a verification tree written by an older Git invocation.
        (self.tree / 'a.txt').unlink()
        self.git('-C', str(self.tree), 'checkout-index', '-u', 'a.txt')
        self.assertEqual((self.tree / 'a.txt').read_bytes(), b'a\n')
        index = self.root / '.git/worktrees/tree/index'
        later = index.stat().st_mtime + 10
        os.utime(index, (later, later))
        self.assertEqual(ask(self.world, verify)[0], 7)
        self.assertEqual((self.tree / 'a.txt').read_bytes(), b'broken')

    def test_r3_old_note_after_replacement_removed(self):
        tip = self.topic('topic', ('a.txt', 'broken'), check=b'#!/bin/sh\ngrep -q broken a.txt && exit 7\nexit 0\n')
        verify = [RS[0], 'verify', tip]
        self.assertEqual(ask(self.world, verify)[0], 7)
        note = self.world / 'verify/tree.note'
        note.write_bytes(note.read_bytes().replace(b'original ', b''))
        self.replace(tip, 'a.txt')
        (self.tree / 'a.txt').unlink()
        self.git('-C', str(self.tree), 'checkout-index', '-u', 'a.txt')
        self.git('replace', '-d', head(self.world, 'topic:a.txt'))
        self.assertEqual((self.tree / 'a.txt').read_bytes(), b'a\n')
        index = self.root / '.git/worktrees/tree/index'
        later = index.stat().st_mtime + 10
        os.utime(index, (later, later))
        self.assertEqual(ask(self.world, verify)[0], 7)

    def test_r3_integrate_blob(self):
        self.broken()
        self.assertIn('replace=1\nbrokenbroken', self.call('topic', code=7))
        self.assertEqual(head(self.world), self.head)

    def test_r3_r6_replaced_pass(self):
        tip = self.broken()
        self.proofs(tip, verified=None, full='legacy')
        # Python really passed this tree using the replacement. Its two
        # records cannot establish that the original bytes were checked.
        rc, out, err = ask(self.world, [*PYTHON, tip])
        self.assertEqual(rc, 0, (out, err))
        self.assertEqual(results(self.world)[tip]['result'], 'pass')
        self.assertIn('replace=1\nbrokenbroken', self.call('topic', code=7))
        self.assertEqual(head(self.world), self.head)

    def test_r3_checkout_and_check_git(self):
        tip = self.topic('topic', ('a.txt', 'ok'), check=b'#!/bin/sh\ntest "$GIT_NO_REPLACE_OBJECTS" = 1\n')
        self.replace(tip, 'a.txt')
        hook = b'#!/bin/sh\ngit config --bool core.useReplaceRefs >> "$HOME/seen"\n'
        for name in ('post-checkout', 'post-merge'):
            put(self.root / '.git/hooks' / name, hook, True)
        self.call('topic')
        seen = (self.world / 'home/seen').read_text().splitlines()
        self.assertGreaterEqual(len(seen), 4)
        self.assertEqual(set(seen), {'false'})
        for top in (self.root, self.tree):
            self.assertEqual((top / 'a.txt').read_bytes(), b'ok')

    def test_r3_r6_replaced_launcher(self):
        tip = self.topic(source=B)
        self.replace(tip, SOURCE)
        self.proofs(tip)
        self.assertIn('./rs/build.sh ' + B, self.call('topic', code=2))
        self.assertEqual(head(self.world), self.head)
        self.assertFalse((self.world / 'verify/logs').exists())
        store(self.world, B)
        self.assertIn('own program ' + B, self.call('topic'))
        self.assertEqual(self.record()['program'], B)
        self.assertIn('smff ' + B, self.log())

    def test_r3_check_blob(self):
        tip = self.topic(check=b'#!/bin/sh\nexit 8\n')
        self.replace(tip, 'check.sh')
        self.call('topic', code=8)
        self.assertEqual(head(self.world), self.head)


def load_tests(loader, tests, pattern):
    return unittest.TestSuite(cls(n) for cls in (Receive, Entries, Original) for n in vars(cls) if n.startswith('test_'))


if __name__ == '__main__':
    unittest.main()
