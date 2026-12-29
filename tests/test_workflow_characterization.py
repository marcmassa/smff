"""FEAT-011 R11: what the workflow commands print, return and store, with and without a team policy.

Every expectation is a literal recorded before the core and the module `team` were separated. The commands run as a
user runs them, so nothing here depends on the Python file a function lives in.
"""
import json

from workflow_support import ACTIVE_POLICY, ROOT, WorkflowTest

# The digests an approval of the fixture's specs has to store; any other digest is left as it is printed.
DIGESTS = {'ea933c82a13dc249dd1aedc82cc4ee19692ba9d03070a78a4f5fc29d1126789a': '<spec A>',
           'e1f39619c9d29d5a10bf6da5e43aeed907ed78f53fe725775e5f4cec6bba571c': '<spec B>',
           '41b2089afef502cd132d2f4291f499689172feb5fabd036f616239cf9ee88f75': '<spec A, changed>',
           '22ac8091ac10056be0d232a6efbcbd70e4a075c426c0b48ab1d5d579ce2790dc': '<tasks>'}
WHY = ('--reason', 'because')
HUMAN = ('--authorized-by', 'maintainer', '--evidence-ref', 'incident-note')
RECOVER = 'failed lifecycle hook {} requires explicit recovery (workflow-recover)'
ACCEPTANCE = 'approval requires a declared reviewer and evidence reference'
STATUSES = 'approval requires a spec_ready, in_progress, blocked, or done feature'
# (from, to, options): together, every transition each route allows.
FULL = [('pending', 'blocked', WHY), ('blocked', 'pending', ()), ('pending', 'spec_ready', ()),
        ('spec_ready', 'blocked', WHY), ('blocked', 'spec_ready', ()), ('spec_ready', 'in_progress', ()),
        ('in_progress', 'blocked', WHY), ('blocked', 'in_progress', ()), ('in_progress', 'done', ()),
        ('done', 'in_progress', WHY)]
LIGHT = [('pending', 'blocked', WHY), ('blocked', 'pending', ()), ('pending', 'in_progress', ()),
         ('in_progress', 'blocked', WHY), ('blocked', 'in_progress', ()), ('in_progress', 'done', ()),
         ('done', 'in_progress', WHY)]


class CommandTest(WorkflowTest):
    def build(self):
        super().build()
        data = self.read_json('feature_list.json')
        data['features'].append(self.feature('FIX-1', 'fix-1', 'pending', sdd=False))
        self.write_json('feature_list.json', data)

    def plain(self, text):
        """Text with the values that change between runs, and the known digests, replaced by names."""
        names = dict(DIGESTS)
        names[str(self.root)] = '<root>'
        for number, commit in enumerate(self.git('rev-list', '--reverse', 'HEAD').split(), 1):
            names[commit] = '<commit {}>'.format(number)
        for path in (self.root / 'progress/work').glob('*.json'):
            names[json.loads(path.read_text()).get('claim', {}).get('id', '<claim>')] = '<claim>'
        for value, name in names.items():
            text = text.replace(value, name)
        return text

    def files(self):
        paths = [self.root / 'feature_list.json'] + sorted((self.root / 'progress/work').glob('*.json'))
        return {path.name: path.read_text() for path in paths}

    def expect(self, code, stdout, stderr, command, *args):
        result = self.bootstrap('workflow-' + command, *args)
        self.assertEqual((result.returncode, self.plain(result.stdout), self.plain(result.stderr)),
                         (code, stdout, stderr), (command,) + args)

    def accepted(self, output, command, *args):
        self.expect(0, output + '\n', '', command, *args)

    def refused(self, message, command, *args):
        before = self.files()
        self.expect(1, '', '[FAIL] workflow: ' + message + '\n', command, *args)
        self.assertEqual(self.files(), before, (command,) + args)

    def move(self, feature, target, *options):
        return ('transition', '--feature-id', feature, '--target', target) + options

    def approval(self, feature='FEAT-A', reviewer='Dana Reviewer', evidence='chat-ref', *options):
        return ('approve', '--feature-id', feature, '--reviewer', reviewer, '--evidence-ref', evidence) + options

    def recovery(self, event='on_spec_approved', human=HUMAN):
        return ('recover', '--feature-id', 'FEAT-A', '--event', event) + human

    def listed(self, identifier):
        text = self.plain((self.root / 'feature_list.json').read_text())
        return [item for item in json.loads(text)['features'] if item['id'] == identifier][0]

    def recorded(self, name='feat-a'):
        return json.loads(self.plain((self.root / 'progress/work/{}.json'.format(name)).read_text()))

    def edit_feature(self, identifier, **changes):
        data = self.read_json('feature_list.json')
        for item in data['features']:
            if item['id'] == identifier:
                item.update(changes)
        self.write_json('feature_list.json', data)

    def replace(self, relative, old, new):
        path = self.root / relative
        path.write_text(path.read_text(encoding='utf-8').replace(old, new), encoding='utf-8')

    def install_hook(self, event, code, on_failure='error'):
        self.write('hooks/run-hooks.sh', (ROOT / 'hooks/run-hooks.sh').read_text(encoding='utf-8')).chmod(0o755)
        self.write('hooks/fixture.sh', '#!/bin/bash\necho ran >> hook-runs.log\nexit {}\n'.format(code)).chmod(0o755)
        manifest = self.read_json('.agents/agentic.json')
        manifest['hooks'] = [{'event': event, 'script': 'hooks/fixture.sh', 'on_failure': on_failure,
                              'description': 'fixture'}]
        self.write_json('.agents/agentic.json', manifest)

    def failure(self, event, target):
        return {'event': event, 'target': target, 'state': 'failed', 'recovery': 'human-confirmation-required',
                'error': 'Running hooks for: ' + event + '\n  -- hooks/fixture.sh — fixture\n  FAILED (aborting)\n'}


class WithoutPolicyTests(CommandTest):
    MOVED = ('{{"assurance": "no-team-policy-structural-gates-only", "hook_failed": false, "legacy": true, '
             '"status": "{}"}}')
    UNAPPROVED = ('nobody has approved the spec of FEAT-A: when a person approves it, record it with `./.agents/bootstrap.sh '
                  'workflow-approve --feature-id FEAT-A --reviewer "<who>" --evidence-ref "<where they said it>"`')
    PERSON = {'reviewer': 'Dana Reviewer', 'evidence_ref': 'chat-ref', 'assurance': 'declared-unmanaged-no-roles'}
    APPROVED = ('{{"approved": "FEAT-A", "assurance": "declared-unmanaged-no-roles", "spec_digest": "{}"}}')
    CHECKED = ('[SKIP] strict workflow (no team_policy opt-in; declared in .agents/agentic.json); {} in-progress '
               'approved spec(s) unchanged\n  [WARN] not as usual: gates that are off: checks, merged, review')
    REAPPROVE = 'FEAT-A: approved requirements/design changed; a human must re-approve (workflow-approve)'

    # The proofs of the end have their own tests; here they are off, and `done` says it.
    OFF = {'proofs': {'review': False, 'merged': False, 'checks': False}}

    def build(self):
        super().build()
        self.write_json('.agents/agentic.json', self.OFF)

    def moved(self, target, left='nothing'):
        closed = ('"closed": {{"checks": null, "merged": null, "not_in_the_main_line": "{}", "not_required": [], '
                  '"off": ["checks", "merged", "review"], "project_checks": 0}}, ').format(left)
        said = self.MOVED.format(target)
        return said.replace('"hook_failed"', closed + '"hook_failed"') if target == 'done' else said

    def test_every_transition_of_a_full_feature(self):
        self.finish_tasks('feat-b')
        bound = {}
        for before, after, options in FULL:
            if after == 'in_progress' and not bound:
                self.accepted(self.APPROVED.replace('FEAT-A', 'FEAT-B').format('<spec B>'), *self.approval('FEAT-B'))
                bound = {'spec_approval': dict(self.PERSON, spec_digest='<spec B>', task_digest='<tasks>'), 'proofs': 1}
            self.accepted(self.moved(after), *self.move('FEAT-B', after, *options))
            origin = {'blocked_from': before} if after == 'blocked' else {}
            self.assertEqual(self.listed('FEAT-B'), dict(self.feature('FEAT-B', 'feat-b', after), **bound, **origin))
        self.accepted(self.CHECKED.format(1), 'check')
        self.assertEqual(list(self.files()), ['feature_list.json'])

    def test_every_transition_of_a_lightweight_feature(self):
        noted = {}
        for before, after, options in LIGHT:
            self.accepted(self.moved(after), *self.move('FIX-1', after, *options))
            noted = {'proofs': 1} if after == 'in_progress' else noted
            origin = {'blocked_from': before} if after == 'blocked' else {}
            self.assertEqual(self.listed('FIX-1'), dict(self.feature('FIX-1', 'fix-1', after, sdd=False), **noted, **origin))
        self.accepted(self.CHECKED.format(0), 'check')

    def test_a_refused_transition_for_each_reason(self):
        for target, message in (('spec_ready', 'transition must change status'),
                                ('shipped', 'unsupported target status'),
                                ('done', 'illegal SDD transition: spec_ready -> done'),
                                ('blocked', 'blocked transition requires a reason')):
            self.refused(message, *self.move('FEAT-A', target))
        self.refused('feature not found or duplicated: NOPE', *self.move('NOPE', 'blocked', *WHY))
        self.edit_feature('FEAT-B', status='in_progress')
        self.refused('maxConcurrent 1 exceeded; already in_progress: FEAT-B', *self.move('FEAT-A', 'in_progress'))
        self.edit_feature('FEAT-B', status='blocked')
        self.refused('blocked work with no recorded origin may only return to pending or spec_ready',
                     *self.move('FEAT-B', 'in_progress'))
        self.edit_feature('FEAT-B', blocked_from='pending')
        self.refused('blocked work may only return to its previous status', *self.move('FEAT-B', 'in_progress'))

        self.edit_feature('FEAT-B', status='pending')
        self.refused(self.UNAPPROVED, *self.move('FEAT-A', 'in_progress'))
        self.accepted(self.APPROVED.format('<spec A>'), *self.approval())
        self.accepted(self.MOVED.format('in_progress'), *self.move('FEAT-A', 'in_progress'))
        self.refused('unfinished required tasks: T1, T2', *self.move('FEAT-A', 'done'))
        self.replace('specs/feat-a/tasks.md', '- [ ] **T1**', '- [x] **T1**')
        self.refused('unfinished required tasks: T2', *self.move('FEAT-A', 'done'))
        self.finish_tasks()
        self.replace('specs/feat-a/tasks.md', 'Test it', 'Skip it')
        self.refused('FEAT-A: tasks.md changed beyond completion markers; a human must re-approve (workflow-approve)',
                     *self.move('FEAT-A', 'done'))
        self.replace('specs/feat-a/tasks.md', 'Skip it', 'Test it')
        self.write('specs/feat-a/design.md', '# Changed\n')
        self.refused(self.REAPPROVE, *self.move('FEAT-A', 'done'))
        self.refused(self.REAPPROVE, 'check')
        (self.root / 'specs/feat-a/design.md').unlink()
        self.refused('missing spec artifact: design.md', *self.move('FEAT-A', 'done'))
        self.edit_feature('FEAT-A', status='done')
        self.refused('done work may only reopen to in_progress', *self.move('FEAT-A', 'pending'))
        self.refused('reopening done requires a reason', *self.move('FEAT-A', 'in_progress'))

    def test_tasks_the_gate_cannot_read_refuse_closure(self):
        self.edit_feature('FEAT-A', status='in_progress')
        for text, message in (
                ('Nothing here.\n', 'no required tasks found'),
                ('- [x] **T1** a\n- [x] T1 b\n', 'duplicate task identifier: T1'),
                ('- [x] **T1** a\n- [x] no identifier\n', 'malformed task declaration: - [x] no identifier'),
                ('- [x] **T1** a\n- T2 b\n', 'task declaration has no checkbox: - T2 b'),
                ('- [x] **T1** a\n<!-- - [ ] T2 b -->\n', 'task declarations must not be hidden in HTML comments'),
                ('- [x] **T1** a\n> - [ ] T2 b\n', 'unfinished required tasks: T2')):
            self.write('specs/feat-a/tasks.md', text)
            self.refused(message, *self.move('FEAT-A', 'done'))

    def test_a_work_record_needs_the_policy(self):
        self.refused('this operation requires an active team_policy in .agents/agentic.json', 'init', '--feature-id',
                     'FEAT-A', '--owner', 'session', '--branch', 'feat/a')
        self.write_json('.agents/agentic.json', {'team_policy': ACTIVE_POLICY})
        self.init_record()
        self.write_json('.agents/agentic.json', {})
        self.refused('work records exist but team_policy is not active', *self.move('FEAT-A', 'in_progress'))
        self.refused('work records require an active team_policy', 'validate', '--feature-id', 'FEAT-A', '--target',
                     'in_progress')
        self.refused('work records require team_policy; examples are not active defaults', 'check')
        self.refused('this operation requires an active team_policy in .agents/agentic.json', 'rollback', *HUMAN)
        record = self.recorded()
        self.accepted(self.APPROVED.format('<spec A>'), *self.approval())
        self.assertEqual(self.recorded(), record)

    def test_approval(self):
        self.refused('non-sdd work has no spec approval', *self.approval('FIX-1'))
        self.refused(STATUSES, *self.approval('FEAT-B'))
        self.refused('--pull-request applies only to repository review mode',
                     *self.approval('FEAT-A', 'Dana Reviewer', 'chat-ref', '--pull-request', '7'))
        self.refused(ACCEPTANCE, *self.approval('FEAT-A', ' '))
        self.refused(ACCEPTANCE, *self.approval('FEAT-A', 'Dana Reviewer', ''))
        self.refused('feature not found or duplicated: NOPE', *self.approval('NOPE'))
        self.assertNotIn('spec_approval', self.listed('FEAT-A'))

        for status in ('spec_ready', 'in_progress', 'blocked', 'done'):
            self.edit_feature('FEAT-A', status=status)
            self.accepted(self.APPROVED.format('<spec A>'), *self.approval())
        self.edit_feature('FEAT-A', status='spec_ready')
        self.write('specs/feat-a/design.md', '# Changed\n')
        self.refused(self.REAPPROVE, *self.move('FEAT-A', 'in_progress'))
        self.accepted(self.APPROVED.format('<spec A, changed>'), *self.approval())
        self.accepted(self.MOVED.format('in_progress'), *self.move('FEAT-A', 'in_progress'))
        self.assertEqual(self.listed('FEAT-A'), dict(
            self.feature('FEAT-A', 'feat-a', 'in_progress'), proofs=1,
            spec_approval=dict(self.PERSON, spec_digest='<spec A, changed>', task_digest='<tasks>')))
        self.accepted('{"assurance": "no-team-policy-structural-gates-only", "current": "in_progress", "legacy": true,'
                      ' "spec_approval": "unchanged-since-approval", "target": "in_progress"}', 'validate',
                      '--feature-id', 'FEAT-A', '--target', 'in_progress')

    def test_recovery_of_a_failed_hook(self):
        self.accepted(self.APPROVED.format('<spec A>'), *self.approval())
        self.install_hook('on_spec_approved', 3)
        self.expect(1, '{"assurance": "no-team-policy-structural-gates-only", "event": "on_spec_approved", '
                       '"hook_failed": true, "legacy": true, "status": "in_progress"}\n', '',
                    *self.move('FEAT-A', 'in_progress'))
        failed = self.listed('FEAT-A')
        self.assertEqual(failed['pending_hook'], self.failure('on_spec_approved', 'in_progress'))
        self.finish_tasks()
        self.refused(RECOVER.format('on_spec_approved'), *self.move('FEAT-A', 'done'))
        self.refused('failed lifecycle hook for FEAT-A requires explicit recovery (workflow-recover)', 'check')
        self.refused('a failed lifecycle hook is pending; run workflow-recover first', 'run-hook', '--feature-id',
                     'FEAT-A', '--event', 'on_review_start')
        self.refused('matching failed hook event is not pending', *self.recovery('on_feature_done'))
        for name, note in (('', 'incident-note'), ('Dana Reviewer', ' ')):
            self.refused('recovery requires a declared authorizer and evidence reference',
                         *self.recovery(human=('--authorized-by', name, '--evidence-ref', note)))
        self.accepted('{"assurance": "declared-unmanaged-no-roles", "recovered": "on_spec_approved", '
                      '"side_effects": "not-rerun"}', *self.recovery())
        failed.pop('pending_hook')
        self.assertEqual(self.listed('FEAT-A'), dict(failed, last_hook_recovery={
            'event': 'on_spec_approved', 'authorized_by': 'maintainer', 'evidence_ref': 'incident-note',
            'decision': 'human-confirmed-no-automatic-rerun', 'assurance': 'declared-unmanaged-no-roles'}))
        self.assertEqual((self.root / 'hook-runs.log').read_text(), 'ran\n')
        self.refused('matching failed hook event is not pending', *self.recovery())
        self.accepted(self.moved('done', 'the worktree repo (master, not committed: .agents/agentic.json, hook-runs.log, hooks/fixture.sh and 1 more)'), *self.move('FEAT-A', 'done'))

    def test_hooks_that_warn_and_hooks_of_a_command(self):
        self.accepted(self.APPROVED.format('<spec A>'), *self.approval())
        self.install_hook('on_spec_approved', 1, 'warn')
        self.accepted('{"assurance": "no-team-policy-structural-gates-only", "hook_failed": false, "hook_warning": '
                      '"on_spec_approved", "legacy": true, "status": "in_progress"}',
                      *self.move('FEAT-A', 'in_progress'))
        run = ('run-hook', '--feature-id', 'FEAT-A', '--event', 'on_review_start')
        self.accepted('{"event": "on_review_start", "hook_failed": false, "hooks": 0}', *run)
        self.install_hook('on_review_start', 0)
        self.accepted('{"event": "on_review_start", "hook_failed": false, "hooks": 1}', *run)
        self.assertNotIn('pending_hook', self.listed('FEAT-A'))
        self.install_hook('on_review_start', 3)
        self.expect(1, '{"event": "on_review_start", "hook_failed": true, "hooks": 1}\n', '', *run)
        self.assertEqual(self.listed('FEAT-A')['pending_hook'], self.failure('on_review_start', 'in_progress'))


if __name__ == '__main__':
    import unittest
    unittest.main()
