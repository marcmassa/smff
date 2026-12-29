"""`changes <name>`: what one change has, whole (R3), what to look at first (R4) and how its last commit is (R5)."""
import json
from unittest import main

from test_changes_support import ChangesTest
import proof_runs


class OneTest(ChangesTest):
    def test_r3_what_is_saved_and_what_is_not_are_one_difference_since_the_main_line(self):
        self.branch('feat/total', {'saved.txt': 'saved\n', 'long.txt': 'x' * 300_000 + '\n'})
        self.write('main.txt', 'only in the main line\n')
        self.save()
        self.git('worktree', 'add', '-q', str(self.root / 'work'), 'feat/total')
        self.write('late.txt', 'late\n', self.root / 'work')
        self.write('.env', 'KEY=1\n', self.root / 'work')
        self.write('image.png', b'\0\1\2', self.root / 'work')
        said, whole = self.changes('total'), self.changes('total', '--diff')
        self.assertIn('  new  saved.txt  +1 -0\n', said)
        self.assertIn('  new  late.txt  +1 -0, not saved\n', said)
        for text in (said, whole):
            self.assertIn('new  image.png  not text, 3 bytes, not saved\n', text)
            self.assertIn('.env: it has the name of a secret', text)
            self.assertNotIn('KEY=1', text)
            self.assertNotIn('main.txt', text)
        for text in ('+saved\n', '+late\n', '+' + 'x' * 300_000 + '\n'):
            self.assertIn(text, whole)
        self.assertIn('This is what the tree, with what nobody saved, ', whole)
        only = self.changes('total', '--diff', '--file=image.png')
        self.assertIn('+␀␁␂', only)
        self.assertNotIn('+saved', only)
        self.assertIn('has no file none', self.changes('total', '--diff', '--file=none', code=1))

    def test_r3_each_kind_of_change_is_said(self):
        self.write('b.bin', b'\0\1')
        self.save()
        self.git('switch', '-q', '-c', 'feat/total')
        (self.shop / 'a.txt').chmod(0o755)
        (self.shop / 'b.txt').unlink()
        (self.shop / 'b.bin').unlink()
        self.save()
        (self.shop / 'b.txt').symlink_to('a.txt')
        said = self.changes('total')
        self.assertIn('changed  a.txt  only its rights\n', said)
        self.assertIn('deleted  b.bin  not text, 2 bytes\n', said)
        self.assertIn('another kind  b.txt', said)

    def test_r3_work_without_a_common_commit_counts_whole(self):
        self.git('switch', '-q', '--orphan', 'feat/total')
        self.write('new.txt', 'x\n')
        self.save()
        self.git('switch', '-q', 'main')
        said = self.changes('total')
        self.assertIn('It has no commit in common with main, so all of it counts', said)
        self.assertIn('  new  new.txt  +1 -0\n', said)
        self.assertIn('conflicts with main: not known: they have no commit in common', said)

    def test_r3_a_file_of_rules_that_is_another_says_what_it_leaves_out_once(self):
        self.write('.gitignore', '*.log\n')
        self.save()
        self.write('.gitignore', '*.log\nnew/\n*.tmp\n')
        self.write('new/x', 'x')
        self.write('x.tmp', 'x')
        said = self.changes('main')
        self.assertEqual(said.count('.gitignore leaves out new, x.tmp'), 1, said)

    def test_r4_each_file_of_the_closed_list_goes_first_with_its_reason(self):
        self.write('.agents/agentic.json', json.dumps({'quality_checks': [{'id': 'x', 'command': ['bash', './tools/run.sh', 'cases/']}]}))
        self.save()
        rows = {
            'decides what is checked': 'check.sh conftest.py .pre-commit-config.yaml .gitattributes .gitignore .agents/x .github/x tools/run.sh cases/x '
                                       'in/conftest.py',
            'can run by itself': '.gitmodules .mcp.json Makefile package.json pyproject.toml build.rs .envrc .npmrc .githooks/x hooks/x .husky/x '
                                 '.vscode/x .claude/x .codex/x in/.claude/x in/package.json',
            'tells the agents what to do': 'AGENTS.md CLAUDE.md GEMINI.md in/AGENTS.md',
            'is a record that proves something': 'feature_list.json progress/proofs/x progress/work/x progress/changes/x specs/x',
            'has the name of a secret': '.env .env.local .envrc .npmrc .netrc .pypirc a.pem a.key a.p12 a.pfx a.keystore id_rsa id_ed25519.old id_ecdsa '
                                        'id_dsa credentials credentials.json'}
        others = ('id_generator.py .env.example a.pem.sample id_rsa.pub env.py src/hooks/x tests/specs/x in/progress/proofs/x mycheck.sh keys.py '
                  'progress/current.md credentials.py').split()
        files = {*others, *' '.join(rows.values()).split()}
        self.branch('feat/total', {name: '# ' + name + '\n' for name in files})
        first, rest = self.changes('total').split('Look at these first:\n')[1].split('\n\nFiles:\n')
        told = {line.split('  ')[2]: line.split(': it ')[1] for line in first.splitlines()}
        for why, names in rows.items():
            for name in names.split():
                self.assertIn(why, told[name], name)
        self.assertEqual({*told}, files - {*others})
        self.assertEqual({line.split('  ')[2] for line in rest.split('\n\n')[0].splitlines()}, {*others})
        self.assertIn('can run by itself, and has the name of a secret', told['.envrc'])
        whole = self.changes('total', '--diff')
        self.assertLess(whole.index('=== new  specs/x'), whole.index('=== new  env.py'))

    def test_r5_a_run_of_the_checks_counts_for_its_version(self):
        self.branch('feat/total', {'x.txt': 'x\n'})
        self.assertEqual(self.line('checks'), ['checks: no whole run is noted in this computer that passed on this version'])
        self.git('switch', '-q', 'feat/total')
        began = proof_runs.begin(self.shop)
        self.assertIsNone(proof_runs.end(self.shop, began, True))
        self.assertRegex(self.line('checks')[0], r'^checks: a whole run passed on this version, 20\d\d-')
        self.write('progress/note.md', 'a record\n')
        self.save()
        self.assertIn('passed on this version', self.line('checks')[0], 'a record is no code')
        self.write('x.txt', 'y\n')
        self.save()
        self.assertIn('no whole run', self.line('checks')[0])
        self.write('.git/smff/checks.json', '{')
        self.assertIn('checks: not known: smff/checks.json is not valid JSON', self.line('checks')[0])

    def test_r5_a_review_counts_for_its_version(self):
        seen = self.branch('feat/total', {'x.txt': 'x\n'})
        self.assertEqual(self.line('review'), ['review: nobody: no feature has the name of its branch'])
        self.review(seen)
        unsaved = '. This record is not saved in the main line'
        self.assertEqual(self.line('review'), ['review: approved by "Eva", 2026-12-28T10:00:00Z, of this version ("chat")' + unsaved])
        self.save()
        self.assertEqual(self.line('review'), ['review: approved by "Eva", 2026-12-28T10:00:00Z, of this version ("chat")'])
        self.review(seen, decision='changes_requested', reviewer='E\x1b[2Jva')
        self.assertIn('review: changes asked for by "E␛[2Jva"', self.line('review')[0])
        self.review(self.first)
        self.assertIn(f'of another version, {self.first[:12]}, and not of this version', self.line('review')[0])
        self.write('progress/proofs/total.json', '{"format_version": 1, "feature_id": "F-2", "review": {"decision": "approved"}}')
        self.assertIn('review: not known: progress/proofs/total.json is of another version, or of another feature', self.line('review')[0])
        self.write('.agents/agentic.json', '{"team_policy": "policy.json"}')
        self.assertIn('review: not known: this project has a team policy', self.line('review')[0])

    def test_r5_a_review_that_came_in_the_change_is_said_so(self):
        seen = self.branch('feat/total', {'x.txt': 'x\n'})
        self.git('switch', '-q', 'feat/total')
        self.review(seen, reviewer='itself')
        self.save()
        self.git('switch', '-q', 'main')
        inside = 'This record came in the change itself, which can have written it'
        [line] = self.line('review')
        self.assertIn('approved by "itself"', line)
        self.assertIn(inside, line)
        self.review(seen)
        mine, theirs = self.line('review')
        self.assertIn('approved by "Eva"', mine)
        self.assertNotIn(inside, mine)
        self.assertIn(inside, theirs)
        self.save()
        self.branch('later/total', {'y.txt': 'x\n'})
        self.assertEqual(len(self.line('review', 'later/total')), 1, 'the change has the record of the main line')

    def test_r5_the_conflicts_are_named(self):
        self.branch('feat/total', {'a.txt': 'one\ntwo\n3\nfour\n'})
        self.write('a.txt', 'one\ntwo\nthird\nfour\n')
        self.save()
        self.assertEqual(self.line('conflicts'), ['conflicts with main: a.txt'])


if __name__ == '__main__':
    main()
