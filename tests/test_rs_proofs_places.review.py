"""FEAT-024 R2–R7. Regressions from the second reading of worktrees, merge losses and passes."""
import json
import os
from pathlib import Path
import shutil
import tempfile
import time
import unittest
from unittest.mock import patch

from test_rs_proofs_code import Stories, advance, file, oid
from test_rs_proofs_places import (Compare, build, code, git, installed, projects, proof_code,
                                   put, start, store, unseen, wrapper)


def setUpModule():
    build()


class Records(Compare):
    def test_r5_r6_unusable_record(self):
        with installed('tracked') as w:
            head = oid(w, 'HEAD')
            digest = proof_code.code(w / 'project', head)
            for record in [dict(commit='1' * 40), dict(commit=head, judge='future'), dict(commit=oid(w, 'HEAD:a.txt'))]:
                for op in ('runs', 'end'):
                    with self.subTest(op=op, record=record):
                        put(store(w), json.dumps({'valid': dict(commit=head), digest: dict(record, full=True)}).encode())
                        if op == 'runs':
                            self.assertEqual(list(self.answer(w, op)), ['valid'])
                        else:
                            self.cli(w, op, '.', 'began ' + head, '0')
                            self.assertFalse(json.loads(store(w).read_text())[digest]['full'])

    def test_r4_r6_corrupt(self):
        with installed('tracked') as w:
            old = git(w, 'commit-tree', 'HEAD^{tree}', '-m', 'old').decode().strip()
            put(store(w), json.dumps({'good': dict(commit=oid(w, 'HEAD')), 'old': dict(commit=old)}).encode())
            obj = w / 'project/.git/objects' / old[:2] / old[2:]
            obj.unlink()
            put(obj, b'corrupt')
            self.error(w, 'cat-file', 'runs')

    def test_r4_r6_unseen_legacy(self):
        # Keep Git's objects outside the fault matrix. The probe must still
        # inspect shallow and grafts before sending any batch of commit IDs.
        with tempfile.TemporaryDirectory() as d:
            cases = []
            for name in ('bad', 'good'):
                root = Path(d) / name
                start(root)
                put(root / '.git/shallow', b'')
                put(root / '.git/info/grafts', b'')
                row = dict(commit='1' * 40)
                if name == 'bad':
                    row['judge'] = 'future'
                put(root / '.git/smff/checks.json', json.dumps({'pass': row}).encode())
                cases.append(dict(project=root))
            cases[0].update(decides='.git/smff/checks.json', expected_exit=dict(code=2))
            cases[1].update(may_unsee={'rs/smff/Cargo.toml': {
                how: 'Checkout marker only.' for how in ('file', 'oversize', 'fifo')}})
            env = wrapper(Path(d), r"""
case "$*" in
    *--git-common-dir*) printf '.git\nfalse\n'; exit 0 ;;
    *ls-files*) printf 'check.sh\000'; exit 0 ;;
    *cat-file*)
        while read -r q; do
            case "$q" in
                *:) printf '%040d tree 1\n' 0 ;;
                *:./check.sh) printf '%040d blob 1\n' 0 ;;
                *:*) echo "$q missing" ;;
                *) echo "$q commit 1" ;;
            esac
        done
        exit 0 ;;
esac""")
            with patch.dict(os.environ, env):
                self.assertEqual(unseen.check([code.DRIVER, 'require'], cases), 40)

    def test_r5_r6_library_only(self):
        with installed('tracked') as w:
            # Drop the tracked start and leave just one library. A shell
            # program below a subfolder still belongs to the commit.
            s = Stories(w)
            plain = s.add(s.root, b'deleteall\n' + file('.agents/lib/readme', b'text'))
            shell = s.add(plain, file('.agents/lib/a/script.sh', b'text'))
            marks = s.load()
            put(store(w), json.dumps({k: dict(commit=marks[k]) for k in (plain, shell)}).encode())
            self.assertEqual(list(self.answer(w, 'runs')), [shell])
            git(w, 'replace', marks[plain], marks[shell])
            self.assertEqual(list(self.answer(w, 'runs')), [shell])
            env = wrapper(w, 'case "$*" in *ls-tree*) echo missing >&2; exit 97 ;; esac')
            self.error(w, 'missing', 'runs', **env)

    def test_r6_nested(self):
        with installed('tracked') as w:
            folder = 'línea\nsub'
            start(w / 'project' / folder)
            s = Stories(w)
            here = s.add(s.root, file('"línea\\nsub/check.sh"', b'project'))
            marks = s.load()
            put(store(w), json.dumps({'outside': dict(commit=s.root), 'here': dict(commit=marks[here])}).encode())
            self.assertEqual(list(self.answer(w, 'runs', folder=folder)), ['here'])

    def test_r6_batch(self):
        with installed('tracked') as w:
            s = Stories(w)
            commits = [s.add(s.root, file('n', str(i).encode())) for i in range(50)]
            marks = s.load()
            put(store(w), json.dumps({k: dict(commit=marks[k]) for k in commits}).encode())
            env = wrapper(w, r'''
case "$*" in *cat-file*|*ls-tree*) echo "$*" >> "$HOME/look" ;; esac
''')
            start = time.monotonic()
            self.assertEqual(set(self.answer(w, 'runs', **env)), set(commits))
            print(f'50 legacy records in {time.monotonic()-start:.3f}s', flush=True)
            self.assertEqual(len((w / 'home/look').read_text().splitlines()), 1)
            for cut in ('exit 0', 'echo missing >&2; exit 97', 'echo "error: lost" >&2; exit 0'):
                with self.subTest(cut=cut):
                    env = wrapper(w, f'case "$*" in *cat-file*) {cut} ;; esac')
                    self.error(w, 'cat-file', 'runs', **env)

    def test_r5_r7_failed_after_update(self):
        with installed('tracked') as w:
            began = self.cli(w, 'begin', '.')
            self.cli(w, 'end', '.', began, '0', '--full')
            put(w / 'project/.agents/program/source', b'b' * 64 + b'\n')
            self.error(w, 'source', 'end', '.', began, '0')
            self.assertTrue(json.loads(store(w).read_text()))
            self.cli(w, 'end', '.', began, '1')
            self.assertEqual(store(w).read_bytes(), b'{}\n')

    def test_r5_before_replace(self):
        with installed('tracked') as w:
            began = self.cli(w, 'begin', '.')
            # The first locked current() is already past its journal check.
            env = wrapper(w, r"""
if [ "$4" = ls-files ]; then
    echo x >> "$HOME/start"
    if [ "$(wc -l < "$HOME/start")" -eq 2 ]; then
        mkdir -p .harness/backups/interrupted
        echo '{"state":"started"}' > .harness/backups/interrupted/journal.json
    fi
fi
""")
            self.error(w, 'was cut', 'end', '.', began, '0', **env)
            self.assertFalse(store(w).exists())


class Checkouts(Compare):
    def test_r2_replaced(self):
        for name in ('tree', 'parent'):
            with self.subTest(name=name), projects.temporary('normal') as w:
                git(w, 'worktree', 'add', '-q', '--detach', '../parent/tree')
                old = w / 'parent/tree' if name == 'tree' else w / 'parent'
                shutil.rmtree(old)
                put(old, b'reused')
                self.assertEqual(self.twin(w, 'elsewhere'), [])

    def test_r2_r4_bad_registration(self):
        for target, content in [('.git', b''), ('.git', None), ('.git', b'gitdir: /gone\n'),
                                ('gitdir', b''), ('HEAD', b'bad\n'), ('HEAD', b'ref: refs/tags/oops\n')]:
            with self.subTest(target=target, content=content), projects.temporary('normal') as w:
                git(w, 'worktree', 'add', '-q', '--detach', '../other')
                path = w / 'other/.git' if target == '.git' else w / 'project/.git/worktrees/other' / target
                path.unlink()
                if content is None:
                    path.mkdir()
                else:
                    put(path, content)
                done = code.rust(w, 'elsewhere')
                self.assertEqual(done.returncode, 2)
                self.assertIn(b'other', done.stderr)
                self.assertRegex(done.stderr.decode(), r'git worktree (prune|repair)')
                if content is None:
                    self.assertRegex(done.stderr.decode(), r'move .*\.git.*away.*git worktree prune')
                    self.assertNotIn(b'repair', done.stderr)
                if target == '.git' and content == b'':
                    self.assertIn(b'git worktree repair', done.stderr)
                    self.assertNotIn(b'prune', done.stderr)

    def test_r2_r4_moving(self):
        with projects.temporary('normal') as w:
            git(w, 'worktree', 'add', '-q', '--detach', '../second')
            put(w / 'second/uncommitted', b'new')
            env = wrapper(w, r'''
case "$*" in *"worktree list"*)
    echo x >> "$HOME/read"
    if [ "$(wc -l < "$HOME/read")" -eq 1 ]; then
        printf 'worktree /here\000bare\000\000'
        exit 0
    fi ;;
esac''')
            self.assertIn('uncommitted', self.answer(w, 'elsewhere', **env)[0])
            self.assertEqual((w / 'home/read').read_bytes(), b'x\nx\n')

    def test_r3_r4_global_links(self):
        for config, name in [('core.excludesFile', '.gitignore'), ('core.attributesFile', '.gitattributes')]:
            with self.subTest(name=name), projects.temporary('normal') as w:
                (w / 'home' / name).symlink_to(name)
                git(w, 'config', config, '~/' + name)
                put(w / 'project/a.txt', b'new')
                self.error(w, 'Too many levels of symbolic links', 'waiting')


    def test_r3_r4_relative_links(self):
        for config, name in [('core.excludesFile', '.gitignore'), ('core.attributesFile', '.gitattributes')]:
            with self.subTest(name=name), projects.temporary('normal') as w:
                path = w / 'project/loop' / name
                path.parent.mkdir()
                path.symlink_to(name)
                put(w / 'project/a.txt', b'new')
                self.assertIn('a.txt', self.answer(w, 'waiting'))
                git(w, 'config', config, 'loop/' + name)
                self.error(w, 'Too many levels of symbolic links', 'waiting')


class Loss(Compare):
    def test_r2_edited_after_receipt(self):
        with projects.temporary('normal') as w:
            s = Stories(w)
            trials = []
            for name, drop in [('added', b'D added\n'), ('a.txt', file('a.txt', b'a\n'))]:
                patch = file(name, b'feature\n')
                work = s.add(s.root, patch)
                old = s.add(s.root, file('colleague', b'other'))
                direct = s.add(s.add(s.root, file('main', b'm')), patch, work)
                for parent in (work, direct):
                    edit = s.add(parent, file(name, b'feature\nmain edit\n'))
                    for result, files in [(drop, [name]), (file(name, b'manual\n'), [])]:
                        tip = s.add(edit, result + file('colleague', b'other'), old)
                        trials.append((work, tip, files))
                        if files:
                            trials.append((work, s.add(tip, patch), []))
            marks = s.load()
            for work, tip, files in trials:
                with self.subTest(tip=tip):
                    advance(w, marks[tip])
                    self.assertEqual(self.answer(w, 'lost', marks[work], s.root), [[], files])

    def test_r2_synced_ownership(self):
        with projects.temporary('normal') as w:
            s = Stories(w)
            foreign = file('theirs', b'from main')
            mine = file('mine', b'work')
            main = s.add(s.root, foreign)
            work = s.add(s.root, mine)
            sync = s.add(work, foreign, main)
            received = s.add(main, mine, sync)
            old = s.add(s.root, file('other', b'other'))
            # A colleague's merge can lose just the imported file, or both.
            lost = s.add(received, b'D theirs\n', old)
            both = s.add(received, b'D theirs\nD mine\n', old)
            marks = s.load()
            for tip, files in [(lost, []), (both, ['mine'])]:
                with self.subTest(tip=tip):
                    advance(w, marks[tip])
                    self.assertEqual(self.answer(w, 'lost', marks[sync], s.root), [[], files])

    def test_r2_subbranch_and_resolution(self):
        with projects.temporary('normal') as w:
            s = Stories(w)
            part = file('part', b'first')
            child = file('child', b'child')
            first = s.add(s.root, part)
            main = s.add(s.root, part, first)
            branch = s.add(first, child)
            work = s.add(first, child, branch)
            manual = file('a.txt', b'resolved')
            sync = s.add(work, manual, main)
            received = s.add(main, child + manual, sync)
            old = s.add(s.root, file('other', b'other'))
            loss = s.add(received, b'D part\nD child\n' + file('a.txt', b'a\n'), old)
            marks = s.load()
            advance(w, marks[loss])
            self.assertEqual(self.answer(w, 'lost', marks[sync], s.root)[1], ['a.txt', 'child', 'part'])

    def test_r2_side_merges(self):
        with projects.temporary('normal') as w:
            s = Stories(w)
            p, q, last = file('p', b'p'), file('q', b'q'), file('last', b'end')
            base = s.add(s.root, file('base', b'base'))
            first = s.add(base, p + q)
            review = s.add(first, last)
            main = s.add(base, file('main', b'main'))
            dev = s.add(base, file('dev', b'dev'))
            missing = s.add(dev, p, first)
            joined = s.add(main, p + file('dev', b'dev'), missing)
            via_dev = s.add(joined, last, review)
            copy = s.add(base, p + q + last + file('extra', b'extra'))
            conflict = s.add(copy, b'D q\n' + file('main', b'main'), main)
            later = s.add(main, file('later', b'later'))
            merged = s.add(later, p + last + file('extra', b'extra'), conflict)
            other = s.add(base, file('somebody', b'other'))
            foreign_loss = s.add(other, b'D base\n', main)
            delivered = s.add(foreign_loss, p + q + last, review)
            removed = s.add(delivered, b'D q\n')
            kept = s.add(removed, b'', later)
            marks = s.load()
            for case, tip, expected in [('dev', via_dev, ['q']), ('copy', merged, ['q']),
                                        ('fast-forward', conflict, ['q']), ('later deletion', kept, [])]:
                with self.subTest(case=case):
                    advance(w, marks[tip])
                    start = time.monotonic()
                    result = self.answer(w, 'lost', marks[review], marks[base])
                    print(f'{case} loss in {time.monotonic()-start:.3f}s', flush=True)
                    self.assertEqual(result, [[], expected])

    def test_r2_git_calls(self):
        with projects.temporary('normal') as w:
            s = Stories(w)
            work = s.add(s.root, file('q', b'reviewed'))
            main = s.root
            for i in range(32):
                edit = file('q', str(i).encode())
                branch = s.add(main, edit)
                main = s.add(s.add(main, file('other', str(i).encode())), edit, branch)
            tip = s.add(main, file('q', b'combined'), work)
            marks = s.load()
            advance(w, marks[tip])
            env = wrapper(w, 'echo x >> "$HOME/n"')
            for since in ('', s.root):
                with self.subTest(since=since):
                    calls = w / 'home/n'
                    calls.write_bytes(b'')
                    self.assertEqual(self.answer(w, 'lost', marks[work], since, **env), [[], []])
                    self.assertLess(len(calls.read_bytes().splitlines()), 40)

    def test_r2_r4_long_history(self):
        with projects.temporary('normal') as w:
            s = Stories(w)
            work = s.add(s.root, file('"line\\nq"', b'q') + file('p', b'p'))
            lost = s.add(s.root, file('p', b'p'), work)
            main = lost
            for i in range(250):
                edit = file('unrelated', str(i).encode())
                main = s.add(main, edit, s.add(main, edit))
            marks = s.load()
            advance(w, marks[main])
            # Bound calls, not elapsed time. The old merge must still be inspected.
            env = wrapper(w, r"""
case "$*" in *diff-tree*)
    echo x >> "$HOME/n"
    if [ "$(wc -l < "$HOME/n")" -gt 20 ]; then echo "unbounded queries" >&2; exit 97; fi ;;
esac""")
            start = time.monotonic()
            self.assertEqual(self.answer(w, 'lost', marks[work], s.root, **env), [[], ['line\nq']])
            print(f'251 merges in {time.monotonic()-start:.3f}s', flush=True)
            env = wrapper(w, 'case "$*" in *" log "*--merges*) echo missing >&2; exit 97 ;; esac')
            self.error(w, 'missing', 'lost', marks[work], s.root, **env)

    def test_r2_scope(self):
        with projects.temporary('normal') as w:
            s = Stories(w)
            a, b = file('unrelated', b'prior'), file('feature', b'feature')
            earlier = s.add(s.root, a)
            main = s.add(s.root, b'', earlier)
            start = s.add(earlier, file('start', b'start'))
            review = s.add(start, b)
            tip = s.add(main, b + file('start', b'start'), review)
            marks = s.load()
            advance(w, marks[tip])
            self.assertEqual(self.answer(w, 'lost', marks[review], marks[start]), [[], []])
            self.assertEqual(self.answer(w, 'lost', marks[review])[1], ['unrelated'])
            self.assertEqual(self.answer(w, 'lost', marks[review], '1' * 40)[1], ['unrelated'])

    def test_r2_union(self):
        with projects.temporary('normal') as w:
            s = Stories(w)
            part = s.add(s.root, file('p', b'p') + file('q', b'q'))
            first = s.add(s.root, b'', part)
            review = s.add(part, file('s', b's'))
            second = s.add(first, b'', review)
            marks = s.load()
            advance(w, marks[second])
            why, files = self.answer(w, 'lost', marks[review], s.root)
            self.assertIn(marks[second][:12], why[0])
            self.assertEqual(files, ['p', 'q', 's'])

    def test_r2_copied(self):
        with projects.temporary('normal') as w:
            s = Stories(w)
            patch = file('p', b'yes') + file('q', b'yes')
            work = s.add(s.root, patch)
            squash = s.add(s.root, patch)
            deleted = s.add(squash, b'D q\n')
            tip = s.add(deleted, b'', work)
            marks = s.load()
            advance(w, marks[tip])
            self.assertEqual(self.twin(w, 'lost', marks[work]), [[], []])

    def test_r2_rewritten(self):
        with projects.temporary('normal') as w:
            s = Stories(w)
            work = s.add(s.root, file('p', b'yes') + file('q', b'yes'))
            merge = s.add(s.root, b'', work)
            tip = s.add(merge, file('p', b'other') + file('q', b'other'))
            marks = s.load()
            advance(w, marks[tip])
            self.assertEqual(self.twin(w, 'lost', marks[work]), [[], ['p', 'q']])

    def test_r2_updated(self):
        with projects.temporary('normal') as w:
            s = Stories(w)
            work = s.add(s.root, file('p', b'yes'))
            main = s.add(s.root, file('new', b'main'))
            sync = s.add(work, file('new', b'main'), main)
            marks = s.load()
            advance(w, marks[main])
            git(w, 'branch', 'feat/one', marks[sync])
            self.assertEqual(self.twin(w, 'unseen', marks[work], 'feat/one'), [])


if __name__ == '__main__':
    unittest.main()
