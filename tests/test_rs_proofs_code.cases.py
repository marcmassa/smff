"""FEAT-024 T27/T28. Twins, input faults and the first quarter of the random histories."""
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

import test_rs_proofs_code as code
from test_rs_proofs_code import Compare, ROOT, git, oid, projects
import twins
from twins.seed import put
import unseen

import proof_places


def setUpModule():
    global DRIVER
    code.setUpModule()
    DRIVER = code.DRIVER


ORACLE = [sys.executable, '-B', '-c', f'''
import sys, json
from pathlib import Path
sys.path.insert(0, {str(ROOT / ".agents/lib")!r})
import proof_code as p
root = Path('.')
op = sys.argv[1]
try:
    if op == 'receipt':
        seen = p._said(root, 'rev-parse', '--verify', 'feat/one')
        got = p.received(root, seen)
        value = [got, got and p.line_from(root, got), p.left_at(root, seen), p.code(root, seen)]
    elif op == 'depth':
        value = p.received(root, p._said(root, 'rev-parse', '--verify', 'HEAD'))
    else:
        value = [p.waiting(root), p.hidden(root), p.code(root, 'HEAD'), p.main_line(root)]
    print(json.dumps(value))
except (ValueError, OSError) as exc:
    print(exc, file=sys.stderr)
    sys.exit(2)
''']


class Proofs(Compare):
    def test_r2_r3_random_histories(self):
        self.histories(0, 60)

    def test_r2_r3_twin_projects(self):
        cases = []
        for project in ('merged', 'fast-forward', 'squashed', 'rebased', 'resolved', 'lost', 'lfs', 'crlf', 'runs',
                        'lfs-missing', 'shallow', 'skip-worktree', 'dirty-submodule', 'two-mains', 'branch-worktree'):
            fault = project in ('lfs-missing', 'shallow', 'two-mains')
            kind = 'broken' if fault else 'hostile' if project in ('resolved', 'lost', 'skip-worktree') else 'normal'
            op = 'receipt' if project in ('merged', 'fast-forward', 'squashed', 'rebased', 'resolved', 'lost') else (
                'depth' if project == 'shallow' else 'checkout')
            case = dict(project=project, name=project, kind=kind, args=[op])
            if project == 'lfs-missing':
                case['normalize'] = [dict(field='stderr', value='root', before='/home/lfs',
                                          reason='Git names the missing executable inside this copy')]
            if fault:
                case['expected_exit'] = dict(code=2, reason='The required filter, full history or unique main line is missing')
            cases.append(case)
        twins.check(dict(command='proof-code', git=True, cases=cases), python=ORACLE, rust=[DRIVER])

    def test_r2_settings_and_names(self):
        with projects.temporary('two-mains') as w:
            self.same(w, 'listed', 'path\na', '\u202e', '\udcff\t', 'extra')
            self.same(w, 'settings')
            self.same(w, 'main_line')
            self.assertEqual(self.same(w, 'main_line', HARNESS_MAIN_BRANCH='origin/master'), 'master')
            for proofs in [None, [], {'a': True}, {'main_line': ' '}, {'review': 0}, {'approval': 'false'},
                           {'merged': True, 'review': False}, {'main_line': 'origin/main'}, {'checks': False}]:
                data = dict(proofs=proofs, verification=dict(require_full_before_done=True))
                put(w / 'project/.agents/agentic.json', json.dumps(data).encode())
                self.same(w, 'settings')
                self.same(w, 'main_line', HARNESS_MAIN_BRANCH='master')

    def test_r3_committed_visible_and_project_settings(self):
        with projects.temporary('runs') as w:
            env = dict(GIT_DIR='/wrong', GIT_INDEX_FILE='/wrong', GIT_CONFIG_COUNT='1',
                       GIT_CONFIG_KEY_0='filter.test.clean', GIT_CONFIG_VALUE_0='false')
            self.assertEqual(self.same(w, 'waiting', **env), [])
            for flag in ('skip-worktree', 'assume-unchanged'):
                git(w, 'update-index', '--' + flag, 'a.txt')
                put(w / 'project/a.txt', b'changed')
                self.assertEqual(self.same(w, 'waiting'), [])
                self.assertEqual(self.same(w, 'hidden', **env), ['a.txt'])
                git(w, 'update-index', '--no-' + flag, 'a.txt')
            self.assertEqual(self.same(w, 'waiting'), ['a.txt'])
            put(w / 'project/app/new\nfile', b'x')
            self.assertEqual(self.same(w, 'waiting', folder='app'), ['new\nfile'])
            git(w, 'add', '-A')
            self.assertIn('app/new\nfile', self.same(w, 'waiting'))
        with projects.temporary('dirty-submodule') as w:
            git(w, 'config', 'submodule.child.ignore', 'all')
            self.assertIn('child', self.same(w, 'waiting'))

    def test_r2_code_boundaries(self):
        with projects.temporary('normal') as w:
            before = self.same(w, 'code', 'HEAD')
            for name in ('feature_list.json', 'progress/a', '.harness/a', 'specs/x/tasks.md', '.kiro/specs/x/design.md'):
                put(w / 'project' / name, b'file')
            self.assertEqual(self.same(w, 'waiting'), [])
            git(w, 'add', '-f', '.')
            git(w, 'commit', '-qm', 'records')
            self.assertEqual(self.same(w, 'code', 'HEAD'), before)
            for name in ('specs/templates/design.md', 'specs/x/a/tasks.md', 'app/b\tfile', 'app/feature_list.json'):
                put(w / 'project' / name, b'\0file')
            (w / 'project/app/link').symlink_to('b')
            git(w, 'add', '.')
            git(w, 'update-index', '--chmod=+x', 'a.txt')
            git(w, 'commit', '-qm', 'code')
            self.assertNotEqual(self.same(w, 'code', 'HEAD'), before)
            self.same(w, 'code', 'HEAD', folder='app')
            self.assertEqual(len(self.same(w, 'changed', 'HEAD~2', 'HEAD')), 6)
            self.assertEqual(len(self.same(w, 'changed', 'HEAD~2', 'HEAD', folder='app')), 2)

    def test_r2_lost_first_patch_and_resolved_conflict(self):
        with projects.temporary('lost') as w:
            # Python's final patch really did land. Its earlier patch did not.
            # proof_places.lost (phase 15) asks these questions before accepting a receipt.
            seen = oid(w)
            self.assertTrue(self.same(w, 'received', seen))
            self.assertIsNone(self.same(w, 'received', oid(w, 'feat/one^')))
            self.assertEqual(self.same(w, 'changed', 'main^1', seen), ['one', 'two'])
            self.assertEqual(self.same(w, 'changed', 'main^1', 'main'), ['two'])
            self.assertEqual(proof_places.lost(w / 'project', seen, 'feat/one', 'feat/one')[1], {'one'})
        with projects.temporary('resolved') as w:
            self.assertIsNone(self.same(w, 'received', oid(w)))
            self.assertIsNone(self.same(w, 'received', 'feat/one'))
            self.assertIsNone(self.same(w, 'left_at', 'main'))
            self.assertEqual(self.same(w, 'received', 'main')['commit'], 'main')
            self.assertIn('a.txt', self.same(w, 'merging', 'main^', 'feat/one')[1])
            # Put exactly Git's conflict tree in a commit. Equality alone would pass it.
            tree = self.answer(w, 'merging', 'main^', 'feat/one')[0]
            self.assertFalse(self.same(w, 'joined', tree, 'main^', 'feat/one'))

    def test_r2_interrupted_rebase(self):
        with projects.temporary('resolved') as w:
            git(w, 'reset', '--hard', 'main^')
            git(w, 'cherry-pick', '-X', 'theirs', 'feat/one^')
            put(w / 'project/other', b'a colleague')
            git(w, 'add', 'other')
            git(w, 'commit', '-qm', 'interrupted')
            git(w, 'cherry-pick', 'feat/one')
            self.assertIsNone(self.same(w, 'received', oid(w)))

    def test_r2_work_taken_back_and_remote(self):
        with projects.temporary('merged') as w:
            seen, brought = oid(w), oid(w, 'main')
            git(w, 'revert', '--no-edit', '-m', '1', 'HEAD')
            self.assertEqual(self.same(w, 'line', seen), [brought, oid(w, 'HEAD')])
            git(w, 'update-ref', 'refs/remotes/origin/main', 'main')
            git(w, 'reset', '--hard', 'main~2')
            self.assertEqual(self.same(w, 'received', seen)['into'], 'origin/main')
            self.same(w, 'tips', 'main')
        with projects.temporary('branch-worktree') as w:
            self.assertEqual(self.same(w, 'shared', folder='../topic'), self.same(w, 'shared'))
            self.same(w, 'waiting', folder='../topic')

    def test_r2_renamed_squash_and_rebase(self):
        with projects.temporary('normal') as w:
            base = oid(w, 'main')
            git(w, 'checkout', '-qb', 'feat/one')
            put(w / 'project/a.txt', b'new\n')
            git(w, 'commit', '-qam', 'ours')
            git(w, 'checkout', '-q', 'main')
            git(w, 'mv', 'a.txt', 'first')
            git(w, 'commit', '-qm', 'rename')
            git(w, 'mv', 'first', 'second')
            git(w, 'commit', '-qm', 'rename again')
            git(w, 'merge', '--squash', 'feat/one')
            git(w, 'commit', '-qm', 'squash')
            seen = oid(w)
            self.assertEqual(self.same(w, 'left_at', seen), base)
            self.assertEqual(self.same(w, 'received', seen)['commit'], oid(w, 'main'))
        with projects.temporary('rebased') as w:
            seen, main = oid(w), oid(w, 'main')
            self.assertTrue(self.same(w, 'updated', seen, main))
            put(w / 'project/.agents/agentic.json', b'{"proofs":{"merged":false}}')
            self.assertFalse(self.same(w, 'updated', seen, main))

    def test_r2_r4_without_git(self):
        with projects.temporary('no-git') as w:
            self.assertIsNone(self.same(w, 'shared'))
            self.same(w, 'code')
            put(w / 'project/progress/row', b'record')
            self.same(w, 'code')
            os.mkfifo(w / 'project/unreadable')
            self.error(w, 'unreadable', 'code')

    def test_r3_r4_replacement_cannot_erase_a_conflict(self):
        with projects.temporary('resolved') as w:
            seen = oid(w)
            self.assertIsNone(self.same(w, 'received', seen))
            git(w, 'replace', 'main', seen)
            git(w, 'config', 'core.useReplaceRefs', 'true')
            self.assertIsNone(self.answer(w, 'received', seen))

    def test_r4_cut_replaced_grafted_or_unreadable(self):
        with projects.temporary('shallow') as w:
            head = oid(w, 'HEAD')
            self.assertEqual(git(w, 'rev-list', '--count', 'HEAD').strip(), b'1')
            self.assertEqual(self.same(w, 'waiting'), [])
            self.assertEqual(self.same(w, 'hidden'), [])
            self.assertEqual(self.same(w, 'main_line'), 'main')
            self.assertTrue(self.same(w, 'code', 'HEAD'))
            self.error(w, 'fetch --unshallow', 'left_at', head)
            self.error(w, 'fetch --unshallow', 'received', head)
            self.same(w, 'received', 'a' * 40)
        with projects.temporary('merged') as w:
            head, seen = oid(w, 'HEAD'), oid(w)
            queries = [('received', seen), ('changed', head, seen), ('code', 'HEAD'), ('waiting',), ('left_at', seen)]
            expected = [self.same(w, *args) for args in queries]
            git(w, 'replace', head, seen)
            for use in ('false', 'true'):
                git(w, 'config', 'core.useReplaceRefs', use)
                for args, value in zip(queries, expected):
                    with self.subTest(use=use, args=args):
                        self.assertEqual(self.answer(w, *args), value)
            self.same(w, 'code', seen)
            git(w, 'replace', '-d', head)
            graft = w / 'project/.git/info/grafts'
            put(graft, (head + '\n').encode())
            self.error(w, 'graft for ' + head, 'received', seen)
            self.error(w, 'graft for ' + head, 'left_at', seen)
            graft.unlink()
            for place in (graft, w / 'project/.git/shallow'):
                os.mkfifo(place)
                self.error(w, str(place.name), 'received', seen)
                place.unlink()
            obj = w / 'project/.git/objects' / seen[:2] / seen[2:]
            obj.unlink()
            self.error(w, seen, 'received', seen)
        with projects.temporary('unreadable') as w:
            self.error(w, 'locked', 'waiting')

    def test_r4_unseen_history_files(self):
        # The proof reads two files itself. Keep Git's own object database
        # separate so substitutions never hang inside the Git executable.
        with projects.temporary('merged') as w, tempfile.TemporaryDirectory() as place:
            seen, head = oid(w), oid(w, 'HEAD')
            good, bad = (Path(place) / name for name in ('good', 'bad'))
            for folder in (good, bad):
                put(folder / '.git/shallow', b'')
                put(folder / '.git/info/grafts', b'' if folder == good else (head + '\n').encode())
            wrapper = Path(place) / 'git'
            put(wrapper, f'''#!/bin/sh
if [ "$6" = --git-common-dir ]; then echo .git; exit 0; fi
shift 3
exec "{shutil.which("git")}" --literal-pathspecs -C "{w / 'project'}" "$@"
'''.encode(), True)
            cases = [dict(project=good), dict(project=bad, decides='.git/info/grafts', expected_exit=dict(code=2))]
            with patch.dict(os.environ, PATH=place + os.pathsep + os.environ['PATH']):
                self.assertEqual(unseen.check([DRIVER, 'received', seen], cases), 16)

    def test_r4_killed_at_each_question(self):
        # Capture the actual command sequence. Kill each distinct query at
        # its turn, including negative answers, fallback paths and reflogs.
        questions = set()
        for kind in ('rebased', 'merged', 'resolved'):
            with projects.temporary(kind) as w:
                seen = oid(w)
                if kind == 'merged':
                    git(w, 'branch', 'other', 'main^')
                    tree = oid(w, 'main^{tree}')
                    other = git(w, 'commit-tree', tree, '-p', 'other', '-m', 'other').strip().decode()
                    git(w, 'merge', '-q', '--no-edit', other)
                if kind == 'resolved':
                    # An unrelated graft exercises the reachability check.
                    other = git(w, 'commit-tree', 'main^{tree}', '-m', 'orphan')
                    put(w / 'project/.git/info/grafts', other)
                real = shutil.which('git')
                wrapper = w / 'git'
                put(wrapper, f'''#!/bin/sh
[ "$1" = --literal-pathspecs ] && [ "$2" = -C ] || exit 7
printf '%s\\n' "$*" >>"$HOME/calls"
if [ "$*" = "$STOP" ]; then kill -KILL $$; fi
exec "{real}" "$@"
'''.encode(), True)
                log = w / 'home/calls'
                env = dict(PATH=str(w) + os.pathsep + os.environ['PATH'])
                commands = [('received', seen)]
                if kind == 'rebased':
                    commands += [('shared',), ('checkout',), ('line', seen), ('updated', seen, oid(w, 'main'))]
                    commands.append(('exists', 'gone'))
                if kind == 'resolved':
                    commands.append(('received', 'feat/one'))
                for args in commands:
                    log.write_bytes(b'')
                    self.answer(w, *args, **env)
                    for call in log.read_text().splitlines():
                        query = call.removeprefix('--literal-pathspecs -C . ').removeprefix('-c core.useReplaceRefs=false ')
                        if query not in questions:
                            questions.add(query)
                            self.error(w, 'killed by signal 9', *args, **env, STOP=call)
        self.assertTrue({'rev-parse', 'cat-file', 'merge-tree', 'for-each-ref', 'merge-base', 'rev-list', 'log',
                         'ls-tree', 'ls-files', 'diff-tree', '--no-optional-locks'} <= {q.split()[0] for q in questions})
        self.assertTrue(any(q.startswith('log -g') for q in questions))

    def test_r4_partial_lists_and_failed_git(self):
        with projects.temporary('merged') as w:
            seen = oid(w)
            wrapper = w / 'git'
            put(wrapper, f'''#!/bin/sh
if [ "$6" = "$BREAK" ]; then
    if [ "$BAD" ]; then echo "could not read $6" >&2; exit "$BAD"; fi
    printf 'cut'
    exit 0
fi
exec "{shutil.which("git")}" "$@"
'''.encode(), True)
            env = dict(PATH=str(w) + os.pathsep + os.environ['PATH'])
            for cmd, args in [('ls-files', ['hidden']), ('--no-optional-locks', ['waiting']), ('ls-tree', ['code', 'HEAD']),
                              ('diff-tree', ['changed', 'main', 'feat/one']), ('rev-list', ['received', seen]),
                              ('merge-tree', ['received', seen])]:
                self.error(w, 'incomplete', *args, **env, BREAK=cmd)
            for cmd in ('cat-file', 'merge-base', 'merge-tree', 'rev-list', 'for-each-ref'):
                self.error(w, 'could not read ' + cmd, 'received', seen, **env, BREAK=cmd, BAD='128')
            self.error(w, 'Git 2.38', 'received', seen, **env, BREAK='merge-tree', BAD='129')

    def test_r4_manifest_unseen(self):
        with tempfile.TemporaryDirectory() as place:
            good, bad = (Path(place) / name for name in ('good', 'bad'))
            name = '.agents/agentic.json'
            put(good / name, b'{}')
            put(bad / name, b'{"proofs":{"checks":0}}')
            cases = [dict(project=good), dict(project=bad, decides=name, expected_exit=dict(code=2))]
            self.assertEqual(unseen.check([DRIVER, 'settings'], cases), 8)


if __name__ == '__main__':
    unittest.main()
