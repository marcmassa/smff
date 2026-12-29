"""FEAT-024. Worktrees and missing files, with the run tests in test_rs_proofs_places.py."""
import os
from pathlib import Path
import runpy
import shutil
import sys
import tempfile
import unittest

import twins
from twins.seed import git, put
from test_rs_proofs_places import Compare, LIB, Runs, build, code, install, options, projects, rs_probe, unseen, wrapper
from test_rs_proofs_code import Stories, advance, file, oid


def setUpModule():
    build()


ORACLE = [sys.executable, '-B', '-c', f'''
import sys, json
from pathlib import Path
sys.path.insert(0, {str(LIB)!r})
import proof_places as p
root = Path('.')
try:
    if sys.argv[1] == "places":
        branch, commit = p.work(root, "one", "feat/one")
        value = [branch, commit, p.unseen(root, commit, branch), p.elsewhere(root)]
    else:
        value = p.elsewhere(root)
    print(json.dumps(value))
except (ValueError, OSError) as exc:
    print(exc, file=sys.stderr)
    sys.exit(2)
''']


class Places(Compare):
    def test_r2_r3_twins(self):
        cases = []
        receipts = ('merged', 'fast-forward', 'squashed', 'rebased', 'resolved', 'lost', 'branch-worktree')
        for project in receipts + ('worktree', 'runs', 'lfs', 'lfs-missing', 'crlf', 'dirty-submodule', 'two-mains', 'linked-root'):
            broken = project in ('two-mains', 'lfs-missing')
            kind = 'broken' if broken else 'hostile' if project in ('lost', 'resolved') else 'normal'
            case = dict(name=project, project=project, kind=kind, args=['places' if project in receipts else 'elsewhere'])
            if broken:
                case['expected_exit'] = dict(code=2, reason='The unique main line or required filter is missing')
            if project == 'lfs-missing':
                case['normalize'] = [dict(field='stderr', value='root', before='/home/lfs', reason='Missing program in this copy')]
            cases.append(case)
        twins.check(dict(command='proof-places', git=True, cases=cases), python=ORACLE, rust=[code.DRIVER])


    def test_r2_earlier_part(self):
        with projects.temporary('normal') as w:
            s = Stories(w)
            lines = file('"a b\\nname"', b'line\r\n')
            base = s.add(s.root, file('.gitattributes', b'* text eol=crlf\n'))
            kept = file('keep', b'kept\n')
            first = s.add(base, lines + kept)
            dropped = s.add(base, kept, first)
            extra = file('last', b'end')
            last = s.add(first, extra)
            merged = s.add(dropped, extra, last)
            squashed = s.add(dropped, extra)
            restored = s.add(merged, lines)
            different = s.add(merged, file('"a b\\nname"', b'line\n'))
            deleted = s.add(last, b'D "a b\\nname"\n')
            after = s.add(dropped, extra, deleted)
            marks = s.load()
            for tip, commit, files in [(merged, last, ['a b\nname']), (squashed, last, ['a b\nname']),
                                       (restored, last, []), (different, last, ['a b\nname']), (after, deleted, [])]:
                with self.subTest(tip=tip):
                    advance(w, marks[tip])
                    self.assertEqual(self.answer(w, 'lost', marks[commit]), [[], files])
            advance(w, marks[merged])
            git(w, 'branch', 'feat/one', marks[last])
            self.assertEqual(self.twin(w, 'behind', 'one', marks[merged]), [None, ['a b\nname']])
            self.assertEqual(self.answer(w, 'lost', marks[merged]), [[], []], 'a review of main itself')
            git(w, 'update-ref', 'refs/remotes/origin/main', marks[restored])
            self.assertEqual(self.twin(w, 'lost', marks[last]), [[], []])
            put(w / 'project/.git/info/grafts', marks[restored].encode() + b'\n')
            self.error(w, 'graft', 'lost', marks[last])

    def test_r2_which_side_of_review(self):
        with projects.temporary('normal') as w:
            s = Stories(w)
            theirs, ours = file('a.txt', b'main'), file('a.txt', b'branch')
            main, work = s.add(s.root, theirs), s.add(s.root, ours + file('keep', b'yes'))
            # Bring main into work and resolve a conflict by taking main's version.
            conflict = s.add(work, theirs, main)
            squash = s.add(main, file('keep', b'yes'))
            other = s.add(work, file('later', b'later'))
            descendant = s.add(work, file('later', b'later'), other)
            marks = s.load()
            for tip in (squash, conflict):
                advance(w, marks[tip])
                self.assertEqual(self.answer(w, 'lost', marks[conflict]), [[], []])
            self.assertEqual(self.answer(w, 'lost', marks[work]), [[], ['a.txt']])
            advance(w, marks[descendant])
            self.assertEqual(self.answer(w, 'lost', marks[work]), [[], []])

    def test_r2_whole_loss(self):
        with projects.temporary('lost') as w:
            why, files = self.twin(w, 'lost', oid(w))
            self.assertIn('left out all the code', why[0])
            self.assertEqual(files, ['one'])
            self.twin(w, 'behind', 'one', oid(w, 'main'), 'feat/one', oid(w))

    def test_r2_selection(self):
        with projects.temporary('fast-forward') as w:
            git(w, 'branch', '-D', 'feat/one')
            self.assertIn('branch is gone', self.twin(w, 'unseen', oid(w, 'HEAD^'), 'feat/one')[0])
        with projects.temporary('branch-worktree') as w:
            seen, main = oid(w), oid(w, 'main')
            git(w, 'update-ref', 'refs/remotes/origin/feat/one', main)
            git(w, 'tag', 'feat/one', main)
            self.assertEqual(self.twin(w, 'work', 'one'), ['feat/one', seen])
            for name in ('feat/one', 'origin/feat/one', seen, 'HEAD', '--all', 'gone', 'main'):
                self.twin(w, 'work', 'one', name)
            self.twin(w, 'behind', 'one', main)
            self.twin(w, 'behind', 'one', seen)
            git(w, 'branch', 'fix/one', seen)
            self.twin(w, 'work', 'one')
            self.twin(w, 'work', 'two')
            self.assertEqual(self.twin(w, 'work', 'one', seen), [None, seen])
            for branch in ('a;touch${IFS}b/one', 'z\u009b2J/one'):
                git(w, 'branch', branch, seen)
                why, = self.twin(w, 'unseen', main, branch)
                self.assertTrue(why.isprintable())
            put(w / 'topic/a.txt', b'dirty')
            self.assertTrue(self.twin(w, 'uncommitted', seen, 'feat/one'))

    def test_r2_locate_worktrees(self):
        with projects.temporary('normal') as w:
            root = w / 'project'
            head = oid(w, 'HEAD')
            git(w, 'worktree', 'add', '-q', '--detach', '../verify')
            put(w / 'verify/.harness/verification-tree', b'')
            put(w / 'verify/a.txt', b'private')
            weird = 'A ó\nB\n\nC'
            git(w, 'worktree', 'add', '-q', '--detach', '--lock', '--reason', 'foo\nbar', '../' + weird)
            put(w / weird / 'dirty\n', b'work')
            for i, folder in enumerate(['gone', 'only files', 'other']):
                git(w, 'worktree', 'add', '-q', '-b', 'gone' + str(i), '../' + folder)
                shutil.rmtree(w / folder)
            put(w / 'only files/new', b'x')
            git(w, 'init', '-q', '--template=', '-b', 'main', '../other')
            put(w / 'other/x', b'x')
            notes = self.twin(w, 'elsewhere')
            self.assertEqual(len(notes), 1)
            self.assertIn('no branch, at ' + head[:12], notes[0])
            self.assertIn('dirty?', notes[0])
            (w / 'link').symlink_to(root)
            self.assertEqual(self.answer(w, 'elsewhere', ASK_ROOT=str(w / 'link')), notes)
            if (w / 'PROJECT').exists():
                self.assertEqual(self.answer(w, 'elsewhere', ASK_ROOT=str(w / 'PROJECT')), notes)
            self.assertEqual(len(self.twin(w, 'uncommitted', head, 'main')), 1)
            git(w, 'clone', '-q', '--bare', '.', '../bare')
            git(w, '-C', '../bare', 'worktree', 'add', '-q', '--detach', '../from-bare')
            put(w / 'from-bare/a.txt', b'work')
            self.assertEqual(len(self.twin(w, 'elsewhere', folder='../from-bare')), 1)

    def test_r2_apart_and_nested(self):
        with projects.temporary('normal') as w:
            git(w, 'clone', '-q', '--separate-git-dir', str(w / 'data.git'), '.', '../apart')
            put(w / 'apart/dirty', b'new')
            git(w, '-C', '../apart', 'worktree', 'add', '-q', '--detach', '../loose')
            self.assertEqual(len(self.twin(w, 'elsewhere', folder='../apart')), 1)
            self.assertEqual(self.twin(w, 'elsewhere', folder='../loose'), [])
            put(w / 'project/app/a', b'file')
            git(w, 'add', '.')
            git(w, 'commit', '-qm', 'nested')
            git(w, 'worktree', 'add', '-q', '-b', 'new', '../second')
            put(w / 'second/app/b', b'file')
            put(w / 'project/b', b'outer')
            self.assertEqual(self.twin(w, 'elsewhere', folder='app'), ['the worktree second (new, not committed: b)'])

    def test_r2_volume(self):
        # Supply a writable directory on a second volume to exercise device identity.
        volume = os.environ.get('SMFF_TEST_VOLUME')
        with projects.temporary('tracked') as w, tempfile.TemporaryDirectory(dir=volume) as place:
            checkout = Path(place).resolve() / 'another tree'
            if volume:
                self.assertNotEqual(w.stat().st_dev, checkout.parent.stat().st_dev)
            git(w, 'worktree', 'add', '-q', '--detach', str(checkout))
            put(checkout / 'a.txt', b'new')
            self.assertIn('another tree', self.twin(w, 'uncommitted', oid(w, 'HEAD'), 'main')[0])

    def test_r4_failed_run_queries(self):
        with projects.temporary('runs') as w:
            install(w)
            began = self.cli(w, 'begin', '.')
            for name in ('ls-files', 'status', 'ls-tree'):
                env = wrapper(w, f'case "$*" in *core.useReplaceRefs=false*"{name}"*) echo missing >&2; exit 97 ;; esac')
                if name != 'ls-tree':
                    self.error(w, 'missing', 'begin', '.', **env)
                self.error(w, 'missing', 'end', '.', began, '0', **env)
                self.assertFalse((w / 'project/.git/smff/checks.json').exists())

    def test_r2_old_git(self):
        with projects.temporary('normal') as w:
            script = """
case "$*" in
    *" version") echo 'git version 2.35.0'; exit 0 ;;
    *"worktree list"*"-z"*) exit 129 ;;
esac
"""
            env = wrapper(w, script)
            self.assertEqual(self.answer(w, 'elsewhere', **env), [])
            # Simulate the ambiguous line-oriented response of a pre-2.36 Git.
            env = wrapper(w, script + r"""
case "$*" in *"worktree list"*) printf 'worktree /line\nbreak\nHEAD %040d\ndetached\n\n' 0; exit 0 ;; esac
""")
            self.error(w, 'line break', 'elsewhere', **env)

    def test_r3_r4_links(self):
        for name in ('.gitignore', '.gitattributes'):
            with self.subTest(name=name), projects.temporary('normal') as w:
                root = w / 'project'
                put(root / 'target', b'a.txt\n')
                (root / name).symlink_to('target')
                git(w, 'add', '-f', '.')
                git(w, 'commit', '-qm', 'link')
                self.assertEqual(self.answer(w, 'waiting'), [])
                put(root / 'a.txt', b'new')
                self.assertEqual(self.answer(w, 'waiting'), ['a.txt'])
                for path, error in [('file' + name, 'Too many levels of symbolic links'), (name, 'Permission denied')]:
                    warning = f"warning: unable to access '{path}': {error}"
                    env = wrapper(w, f'''case "$*" in *status*) echo "{warning}" >&2 ;; esac''')
                    self.error(w, warning, 'waiting', **env)

    def test_r3_r4_diagnostics(self):
        with projects.temporary('normal') as w:
            script = '''
case "$*" in *for-each-ref*)
    echo translated >&2
    if [ "$LC_ALL" = C ]; then
        if [ -n "$GIT_DIR$GIT_INDEX_FILE" ]; then exit 0; fi
        echo "$LABEL: bad history" >&2
    fi ;;
esac
'''
            env = wrapper(w, script)
            for label in ('error', 'fatal'):
                self.error(w, label + ': bad history', 'elsewhere', LABEL=label, GIT_DIR='/other', GIT_INDEX_FILE='/other/index',
                           LC_ALL='de_DE.UTF-8', **env)

    def test_r4_failed_questions(self):
        with projects.temporary('lost') as w:
            seen = oid(w)
            for pattern, op in [('worktree list', ('elsewhere',)), ('status', ('elsewhere',)), ('rev-list', ('lost', seen)),
                                ('merge-base', ('lost', seen)), ('merge-tree', ('lost', seen)),
                                ('diff-tree', ('lost', seen)), ('commit-tree', ('lost', seen))]:
                with self.subTest(pattern=pattern):
                    env = wrapper(w, f'''case "$*" in *"{pattern}"*) echo missing >&2; exit 97 ;; esac''')
                    self.error(w, 'missing', *op, **env)
            env = wrapper(w, '''case "$*" in *"worktree list"*) printf 'worktree /cut\\000'; exit 0 ;; esac''')
            self.error(w, 'incomplete', 'elsewhere', **env)
            env = wrapper(w, '''case "$*" in *"rev-list"*) kill -9 $$ ;; esac''')
            self.error(w, 'killed', 'lost', seen, **env)
            git(w, 'replace', 'main', seen)
            self.assertEqual(self.answer(w, 'lost', seen)[1], ['one'])
            put(w / 'project/.git/info/grafts', seen.encode() + b'\n')
            self.error(w, 'graft', 'lost', seen)
        with projects.temporary('shallow') as w:
            self.error(w, 'unshallow', 'lost', oid(w, 'HEAD'))


    def test_r4_unseen_registrations(self):
        from unittest.mock import patch
        # Git supplies one entry for the repository. A readable registration
        # calls for one more. Exercise our own reads before asking Git for it.
        with tempfile.TemporaryDirectory() as d:
            cases = []
            for n in (1, 2):
                project = Path(d) / str(n)
                for i in range(n):
                    put(project / f'.git/worktrees/{i}/gitdir', b'/gone/.git\n')
                    put(project / f'.git/worktrees/{i}/HEAD', b'0' * 40 + b'\n')
                cases.append(dict(project=project))
            cases[1].update(decides='.git/worktrees/1/gitdir', expected_exit=dict(code=2))
            env = wrapper(Path(d), r'''
case "$*" in
    *--git-common-dir*) printf '.git\nfalse\n'; exit 0 ;;
    *"worktree list"*) printf 'worktree /here\000bare\000\000worktree /gone\000HEAD %040d\000detached\000\000' 0; exit 0 ;;
esac''')
            with patch.dict(os.environ, env):
                self.assertEqual(unseen.check([code.DRIVER, 'entries'], cases), 24)


def mutations():
    """Each replacement lives only in the probe's disposable copy. A build error is never evidence."""
    build()
    work, _ = rs_probe._workspace()
    src = work / 'rs/proofs/src'
    review = runpy.run_path(str(Path(__file__).with_suffix('').with_suffix('.review.py')))
    loss = review['Loss']
    for label, unit, before, after, case in [
        ('dirty', 'runs', 'let left = waiting(root)?;', 'let left = Vec::<String>::new();', Runs('test_r2_both_ends')),
        ('hidden', 'runs', 'let unseen = hidden(root)?;', 'let unseen = Vec::<String>::new();', Runs('test_r2_both_ends')),
        ('new commit', 'runs', 'passed && begin(root, store.git)? != began', 'false', Runs('test_r2_commit_changed')),
        ('failure', 'runs', 'store.keep(judge,', 'if !passed { return Ok(String::new()); } store.keep(judge,', Runs('test_r2_r7_failure')),
        ('kind', 'runs', 'value.text() == Some(kind(judge.kind()))', 'true', Runs('test_r5_r6_kind')),
        ('program', 'runs', 'running.unwrap_or_default()', '&"a".repeat(64)', Runs('test_r5_r6_kind')),
        ('cut update', 'runs', 'current(evidence)?;', '', Runs('test_r5_cut_during_write')),
        ('legacy', 'runs', 'if tracked { Kind::Commit', 'if true { Kind::Commit', Runs('test_r5_r6_kind')),
        ('lock', 'runs', 'locked(&self.folder, &lock,', 'locked(&self.folder, &Name::new("other")?,', Runs('test_r7_writers_and_lock')),
        ('whole', 'loss', 'if whole && why.is_none()', 'if false', Places('test_r2_whole_loss')),
        ('partial', 'loss', 'files.extend(left);', '', Places('test_r2_earlier_part')),
        ('fast-forward', 'loss', ', (false, other, ids[1])', '', Places('test_r2_which_side_of_review')),
        ('all merges are syncs', 'loss', 'ids[2..].iter().all(|id| line.contains(id))', 'true',
         loss('test_r2_subbranch_and_resolution')),
        ('no syncs', 'loss', 'ids[2..].iter().all(|id| line.contains(id))', 'false', loss('test_r2_synced_ownership')),
        ('ownership', 'loss', 'left.retain(|file| own.contains(file));', '', loss('test_r2_synced_ownership')),
        ('edited', 'loss', '!join.more(root, commit)?', 'true', loss('test_r2_edited_after_receipt')),
        ('copied', 'loss', 'here && copied(root, &side, &onto)?.is_some()', 'false', loss('test_r2_copied')),
        ('rewritten', 'loss', 'whole = false;', 'whole = true;', loss('test_r2_rewritten')),
        ('updated', 'places', ' && !updated(root, seen, tip)?', '', loss('test_r2_updated')),
        ('second current', 'runs', 'current(evidence)?;\n            }\n            safe_fs::replace',
         '}\n            safe_fs::replace', review['Records']('test_r5_before_replace')),
        ('link', 'code', ' && (args[0] == "config" || !ignored_link(root, line)?)', '', Places('test_r3_r4_links')),
        ('hook', 'code', 'git.env_remove(name);', '', Places('test_r3_r4_diagnostics')),
        ('error', 'code', 'line.starts_with("error:")', 'false', Places('test_r3_r4_diagnostics')),
        ('fatal', 'code', 'line.starts_with("fatal:")', 'false', Places('test_r3_r4_diagnostics')),
    ]:
        path = src / (unit + '.rs')
        original = path.read_text()
        assert before in original, label
        try:
            path.write_text(original.replace(before, after))
            build()
            result = unittest.TestResult()
            case.run(result)
            if result.errors or not result.failures:
                raise AssertionError((label, result.errors, result.failures))
            print(f'{label} caught by {case.id()}', flush=True)
        finally:
            path.write_text(original)
    build()
    for flag, before, after in [(('--group', 'suite'), 'elif [ -z "$CHECK_GROUP" ]; then', 'else'),
                                (('--py-only',), 'if $PY_ONLY ||', 'if')]:
        with projects.temporary('partial-run') as w:
            install(w)
            lib = w / 'private'
            shutil.copytree(LIB / 'checks', lib / 'checks')
            path = lib / 'checks/options.sh'
            path.write_text(path.read_text().replace(before, after))
            assert options(w, lib, *flag), flag
            print(f'{flag[0]} passed without its guard')


if __name__ == '__main__':
    if sys.argv[1:] == ['--mutations']:
        mutations()
    else:
        unittest.main()
