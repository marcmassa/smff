"""What the person sees, including the bytes bound by a standing approval."""
import os
import shlex
import shutil
import sys
import unittest

from order_views import View, write
import approval
import order_left
import panel_decide
import panel_documents


class Decisions(View):
    def setUp(self):
        super().setUp()
        self.list = self.root / 'feature_list.json'
        self.feature = dict(id='F-1', name='small', status='spec_ready')
        write(self.list, dict(features=[self.feature]))
        self.manifest = write(self.root / '.agents/agentic.json', {})
        self.trip = self.home / 'ran'
        self.tool = write(self.root / '.agents/bootstrap.sh', f'touch "{self.trip}"')
        self.cli = write(self.root / '.agents/lib/workflow_cli.py', "raise SystemExit('never')\n'--spec-digest'")
        self.base = self.root / 'specs/F-1-small'
        self.required = write(self.base / 'requirements.md', 'a\t👩‍💻 1️⃣ \u00a0\u3000\u200b\r\n\u2800')
        self.design = write(self.base / 'design.md', b'D\r\xff\0')
        self.tasks = write(self.base / 'tasks.md', '- [ ] X\u200b')
        self.recorded = dict(reviewer='A', spec_digest=approval.digest_from_spec_dir(self.base),
                             task_digest=approval.task_structure_digest(self.tasks.read_bytes()))
        self.git('config', 'user.name', 'Git Name')
        self.python.spec = lambda root, key: panel_documents.spec(self.python.known[root][1], key)
        self.decisions = panel_decide.Decisions(self.python, None)
        self.addCleanup(lambda: self.assertFalse(self.trip.exists()))

    def look(self):
        root = str(self.root)
        if not self.python.known:
            self.read()
        expected = self.decisions.spec(root, 'F-1')
        return self.ask('/spec', root, 'F-1', exact=expected)['decision']

    def test_presented_bytes_and_signer(self):
        row = self.look()
        self.assertEqual((row['can'], row['hidden'], row['name']), ('approve', 3, 'Git Name'))
        write(self.home / 'config/smff/panel.json', dict(version=1, projects=[], name='Signer'))
        self.assertEqual(self.look()['name'], 'Signer')
        write(self.list, dict(features=[dict(self.feature, spec_approval=self.recorded)]))
        write(self.tasks, '- [x] X\u200b')
        self.assertEqual(self.look()['can'], 'start')
        write(self.tasks, '- [x] Y')
        self.assertFalse(self.look()['approval']['stands'])
        write(self.required, 'x\ufe0e\U000e0101\u034f\u180b\ufff9\U0001d173\U000e0fff\u3164\u115f')
        self.assertEqual(self.look()['hidden'], 10)
        self.assertIsNone(self.ask('/spec', str(self.root), 'unknown'))
        self.assertIsNone(self.ask('/spec', str(self.home), 'F-1'))

    def test_hidden_sequences_and_size_limit(self):
        flag = '🏴' + ''.join(chr(0xe0000+ord(c)) for c in 'gbeng') + '\U000e007f'
        write(self.required, flag + '👩\u200d' + flag + '1️⃣☀️\ufe0f\u200d\u3000\U0001faff\ufe0f')
        self.look()
        write(self.tasks, b'x'*1_000_001)
        row = self.look()
        self.assertEqual((row['can'], row['why'], row['digest'], row['tasks']), (None, 'spec', None, None))

    def test_requirements_permission_error_reaches_the_decision(self):
        self.look()
        self.addCleanup(self.required.chmod, 0o600)
        for size in (1, 1_000_001):
            with self.subTest(size=size):
                self.required.chmod(0o600)
                os.truncate(self.required, size)
                self.required.chmod(0)
                if os.access(self.required, os.R_OK):
                    self.skipTest('this user can read files without permission')
                row = self.look()
                self.assertEqual((row['why'], row['can'], row['digest'], row['tasks']), ('spec', None, None, None))
                self.assertTrue(row['said'])

    def test_spec_name_differs_only_in_capitals(self):
        self.look()
        other = self.base.with_name('F-1-Small')
        if not other.exists():  # exercise the same selection on a case-sensitive disk
            shutil.copytree(self.base, other)
        write(self.list, dict(features=[dict(self.feature, name='Small')]))
        row = self.ask('/spec', str(self.root), 'F-1')['decision']
        self.assertEqual((row['why'], row['can']), ('spec', None))
        self.assertIn('capitalization', row['said'])

    def test_ledger_reader_excludes_other_projects_and_worktrees(self):
        other = self.another()
        side = self.home / 'side'
        self.git('-C', str(other), 'worktree', 'add', '-q', '--orphan', '-b', 'side', str(side))
        write(self.log / 'orders/.approvals', dict(open={}, left={}, person={}))
        for folder in (other, side):
            with self.subTest(folder=folder):
                self.traps(folder)
                self.start()
                self.assertEqual(self.look()['can'], 'approve')
                self.assertFalse(self.trip.exists())

    def test_git_excludes_the_starting_worktree_without_a_saved_list(self):
        side = self.home / 'side'
        self.git('worktree', 'add', '-q', '--orphan', '-b', 'side', str(side))
        trusted = shlex.quote(str(self.bin / 'git'))
        write(side / 'git', f'#!/bin/sh\ntouch "$HOME/ran"\nexec {trusted} "$@"\n').chmod(0o755)
        os.environ['PATH'] = str(side) + ':' + os.environ['PATH']
        row = self.ask('/spec', str(self.root), 'F-1')['decision']
        self.assertEqual(row['name'], 'Git Name')
        self.assertFalse(self.trip.exists())

    def ledger_reader(self, action):
        write(self.log / 'orders/.approvals', dict(open={}, left={}, person={}))
        (self.bin / 'python3').unlink()
        self.program('python3', f'''case "$5" in
    *find_feature*order_left.left*) {action} ;;
esac
exec {shlex.quote(sys.executable)} "$@"''')

    def test_failed_ledger_reader_cannot_start(self):
        write(self.list, dict(features=[dict(self.feature, spec_approval=self.recorded)]))
        self.ledger_reader('exit 1')
        row = self.ask('/spec', str(self.root), 'F-1')['decision']
        self.assertEqual((row['can'], row['approval'], row['why']), (None, None, 'list'))
        self.assertIn('order approvals', row['said'])

    def test_marks_checked_after_the_decision(self):
        self.ledger_reader('echo changed >> ' + shlex.quote(str(self.tool)))
        row = self.ask('/spec', str(self.root), 'F-1')['decision']
        self.assertEqual((row['why'], row['can'], row['digest'], row['tasks']), ('spec', None, None, None))

    def test_text_changes_while_looking_up_the_signer(self):
        self.assertEqual(self.look()['can'], 'approve')
        git = self.bin / 'git'
        trusted = shlex.quote(str(git.resolve()))
        git.unlink()
        self.program('git', f'''case "$*" in *"config user.name") echo changed >> {shlex.quote(str(self.tasks))} ;; esac
exec {trusted} "$@"''')
        row = self.ask('/spec', str(self.root), 'F-1')['decision']
        self.assertEqual((row['why'], row['can'], row['digest'], row['tasks']), ('spec', None, None, None))

    def test_texts_checked_even_when_there_is_no_action(self):
        write(self.list, dict(features=[dict(self.feature, status='in_progress')]))
        self.ledger_reader('echo changed >> ' + shlex.quote(str(self.design)))
        row = self.ask('/spec', str(self.root), 'F-1')['decision']
        self.assertEqual((row['why'], row['digest'], row['tasks']), ('spec', None, None))

    def test_incomplete_redirected_old_and_not_ready(self):
        self.look()
        self.tasks.unlink()
        row = self.look()
        self.assertEqual([row[k] for k in ('can', 'digest', 'tasks')], [None]*3)
        self.tasks.symlink_to(self.design)
        self.assertEqual(self.look()['why'], 'spec')
        self.tasks.unlink()
        self.tasks.symlink_to(write(self.home / 'outside', 'secret'))
        self.look()
        self.tasks.unlink()
        write(self.tasks, '')
        self.cli.unlink()
        self.assertEqual(self.look()['why'], 'old')
        self.tool.unlink()
        self.assertEqual(self.look()['why'], 'tool')
        for change in (dict(status='in_progress', pending_hook=dict(error='x'*3000 + '\n\x1b')), dict(sdd=False)):
            write(self.list, dict(features=[dict(self.feature, **change)]))
            self.assertIsNone(self.look()['can'])
        for entries in ([], [self.feature]*2, [self.feature, None], [dict(self.feature, name='../bad')]):
            write(self.list, dict(features=entries))
            self.assertEqual(self.look()['why'], 'list')

    def test_policy_record_and_orders(self):
        write(self.list, dict(features=[dict(self.feature, spec_approval=self.recorded)]))
        write(self.manifest, dict(team_policy='policy'))
        self.assertEqual(self.look()['why'], 'team')
        write(self.root / 'policy', dict(authority=dict(spec_approval=["a b'c", 'd']), review_mode='repository',
                                         repository_review=dict(allowed_reviewers=['Ana'])))
        self.assertIn('--pull-request', self.look()['command'])
        write(self.root / 'progress/work/small.json', dict(approval=self.recorded))
        self.assertEqual(self.look()['can'], 'start')
        mark = order_left._mark(self.recorded)
        ledger = write(self.log / 'orders/.approvals', dict(open={}, left={'F-1': [mark]}, person={}))
        self.assertEqual(self.look()['order'], 'moved')
        write(ledger, '{')
        self.assertFalse(self.look()['approval']['stands'])
        write(ledger, dict(open={}, left={'F-1': [mark]}, person={'F-1': [mark]}))
        self.assertTrue(self.look()['approval']['stands'])

    def test_only_a_list_can_supply_roles(self):
        write(self.manifest, dict(team_policy='policy'))
        self.read()
        for invalid in ('QA', {'reviewer': True}):
            with self.subTest(invalid=invalid):
                write(self.root / 'policy', dict(authority=dict(spec_approval=invalid)))
                python = self.decisions.spec(str(self.root), 'F-1')['decision']
                self.assertEqual(python['roles'], list(invalid))
                row = self.ask('/spec', str(self.root), 'F-1')['decision']
                self.assertEqual((row['why'], row['roles'], row['people']), ('team', [], []))
                self.assertIn('--role=ROLE', row['command'])

    def test_an_open_order_prevents_a_standing_approval(self):
        write(self.list, dict(features=[dict(self.feature, spec_approval=self.recorded)]))
        order = self.record(1, result='running', pid=77, since='2025-01-01T00:00:00Z', new=True, to=None)
        active = {order.name: dict(new=True, folders={str(self.root): {}})}
        write(self.log / 'orders/.approvals', dict(open=active, left={}, person={}))
        row = self.look()
        self.assertEqual((row['order'], row['approval']['stands']), ('order', False))

    def test_apart(self):
        target = self.home / 'elsewhere'
        target.mkdir()
        (self.root / 'specs').rename(target / 'specs')
        git = self.bin / 'git'
        real = shlex.quote(str(git.resolve()))
        git.unlink()
        self.program('git', 'case "$*" in\n *"worktree list"*) printf "worktree %s\\000\\000worktree %s\\000\\000" '
                     + shlex.quote(str(self.root)) + ' ' + shlex.quote(str(target)) + ';;\n *) exec ' + real + ' "$@";;\nesac')
        self.assertEqual(self.look()['why'], 'apart')

    def test_workflow_no_longer_uses_the_displayed_directory(self):
        legacy = self.base.with_name('small')
        self.base.rename(legacy)
        self.assertEqual(self.look()['can'], 'approve')
        shutil.copytree(legacy, self.base)
        write(self.base / 'design.md', 'not displayed')
        row = self.ask('/spec', str(self.root), 'F-1')['decision']
        self.assertEqual((row['can'], row['why']), (None, 'spec'))


if __name__ == '__main__':
    unittest.main()
