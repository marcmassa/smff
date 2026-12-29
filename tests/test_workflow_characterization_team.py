"""FEAT-011 R11, continued: the same record of the workflow commands under an active team policy."""
from test_workflow_characterization import FULL, LIGHT, RECOVER, CommandTest
from workflow_support import ACTIVE_POLICY


class WithPolicyTests(CommandTest):
    MOVED = '{{"hook_failed": false, "legacy": false, "status": "{}"}}'
    GATED = '{{"assurance": "declared-local-decision", "hook_failed": false, "legacy": false, "status": "{}"}}'
    APPROVED = '{{"approved": "{}", "assurance": "declared-local-decision", "spec_digest": "{}"}}'
    CREATED = '{{"created": "progress/work/{}.json", "risk": "{}"}}'
    ROLE = ('--role', 'maintainer')

    def init(self, feature='FEAT-A', *options):
        return ('init', '--feature-id', feature, '--owner', 'session', '--branch', 'work') + options

    def by_role(self, feature='FEAT-A', *options):
        return self.approval(feature, 'Dana Reviewer', 'chat-ref', *(options or self.ROLE))

    def evidence(self, feature, requirement, symbol):
        return ('evidence', '--feature-id', feature, '--requirement', requirement, '--kind', 'automated', '--source',
                'tests/test_sample.py::' + symbol, '--result', 'passed', '--check-command', 'python3 -m unittest')

    def review(self, feature, *options):
        return ('review', '--feature-id', feature, '--reviewer', 'Dana Reviewer', '--role', 'human-reviewer',
                '--decision', 'approved', '--evidence-ref', 'review-ref') + options

    def checks(self, feature, commit):
        self.accepted('{{"check": "passed", "exit_code": 0, "revision": "<commit {}>"}}'.format(commit), 'run-checks',
                      '--feature-id', feature)

    def close(self, feature, commit):
        """What `done` asks for, recorded for the current commit."""
        for requirement, symbol in (('R1', 'Sample::test_one'), ('R2', 'test_two')):
            self.accepted('{{"recorded_evidence": "{}", "revision": "<commit {}>", "superseded": 0}}'.format(
                requirement, commit), *self.evidence(feature, requirement, symbol))
        self.checks(feature, commit)
        self.accepted('{"assurance": "declared-local-decision", "review": "approved"}', *self.review(feature))

    def test_every_transition_of_a_full_feature(self):
        self.finish_tasks('feat-b')
        self.commit('finished')
        self.accepted(self.CREATED.format('feat-b', 'full'), *self.init('FEAT-B'))
        for before, after, options in FULL:
            if (before, after) == ('spec_ready', 'in_progress'):
                self.accepted(self.APPROVED.format('FEAT-B', '<spec B>'), *self.by_role('FEAT-B'))
            if after == 'done':
                self.close('FEAT-B', 2)
            gated = after in ('in_progress', 'done')
            self.accepted((self.GATED if gated else self.MOVED).format(after), *self.move('FEAT-B', after, *options))
            self.assertEqual(self.listed('FEAT-B'), self.feature('FEAT-B', 'feat-b', after))
            record = self.recorded('feat-b')
            self.assertEqual((record['status'], record.get('blocked_from'), record.get('blocked_reason')),
                             (after, before, 'because') if after == 'blocked' else (after, None, None))
        closing = record.pop('completion_history')
        self.assertEqual(record, {
            'format_version': 1, 'feature_id': 'FEAT-B', 'status': 'in_progress', 'owner': 'session',
            'claim': {'id': '<claim>', 'owner': 'session', 'revision': '<commit 2>'}, 'branch': 'work',
            'worktree': None, 'dependencies': [], 'revision': '<commit 2>', 'risk': 'full',
            'spec_dir': 'specs/feat-b', 'handoff': None, 'evidence': [], 'approval': {
                'spec_digest': '<spec B>', 'task_digest': '<tasks>', 'review_mode': 'local',
                'reviewer': 'Dana Reviewer', 'role': 'maintainer', 'evidence_ref': 'chat-ref',
                'approved_revision': '<commit 2>', 'assurance': 'declared-local-decision'}})
        self.assertEqual([(item['reason'], item['revision'], len(item['evidence']), item['checks'][0]['result'],
                           item['closing_review']['decision']) for item in closing],
                         [('because', '<commit 2>', 2, 'passed', 'approved')])
        self.accepted('[PASS] team policy and 1 work record(s) validated', 'check')

    def test_every_transition_of_a_lightweight_feature(self):
        self.accepted(self.CREATED.format('fix-1', 'lightweight'), *self.init(
            'FIX-1', '--scope', 'one line', '--risk-rationale', 'no contract', '--author-role', 'implementing-agent',
            '--no-high-risk', '--classified-by', 'maintainer', '--classification-ref', 'chat-ref'))
        for before, after, options in LIGHT:
            if after == 'done':
                self.refused('independent closing review is required', *self.move('FIX-1', 'done'))
                self.accepted('{"assurance": "declared-local-decision", "review": "approved"}',
                              *self.review('FIX-1', '--acceptance-evidence', 'seen working'))
                self.refused('mandatory check evidence is required', *self.move('FIX-1', 'done'))
                self.checks('FIX-1', 1)
            self.accepted(self.MOVED.format(after), *self.move('FIX-1', after, *options))
            self.assertEqual(self.listed('FIX-1'), self.feature('FIX-1', 'fix-1', after, sdd=False))
            self.assertEqual(self.recorded('fix-1')['status'], after)

    def test_a_refused_start_for_each_reason(self):
        start = self.move('FEAT-A', 'in_progress')
        self.refused('active team policy requires a work record for FEAT-A', *start)
        self.refused('no work record for FEAT-A; run workflow-init first', *self.by_role())
        self.accepted(self.CREATED.format('feat-a', 'full'), *self.init())
        self.refused('full SDD approval record is required', *start)
        for target, message in (('spec_ready', 'transition must change status'),
                                ('done', 'illegal SDD transition: spec_ready -> done'),
                                ('blocked', 'blocked transition requires a reason')):
            self.refused(message, *self.move('FEAT-A', target))
        self.accepted(self.APPROVED.format('FEAT-A', '<spec A>'), *self.by_role())
        self.replace('specs/feat-a/tasks.md', 'Test it', 'Skip it')
        self.refused('tasks.md changed beyond completion markers; record a scope change', *start)
        self.replace('specs/feat-a/tasks.md', 'Skip it', 'Test it')
        self.edit_feature('FEAT-B', status='in_progress')
        self.refused('maxConcurrent 1 exceeded; already in_progress: FEAT-B', *start)
        self.refused('FEAT-B is in_progress with no work record under the active team policy', 'check')
        self.edit_feature('FEAT-B', status='pending')
        self.edit_feature('FEAT-A', status='pending')
        self.refused('feature_list and work record status differ', *self.move('FEAT-A', 'spec_ready'))
        self.edit_feature('FEAT-A', status='spec_ready')
        self.write('specs/feat-a/design.md', '# Changed\n')
        self.refused('approved requirements/design changed; reapproval required', *start)
        self.accepted(self.APPROVED.format('FEAT-A', '<spec A, changed>'), *self.by_role())
        self.assertEqual([item['spec_digest'] for item in self.recorded()['approval_history']], ['<spec A>'])
        self.write('progress/work/.transition-journal.json', '{}')
        self.refused('incomplete workflow mutation detected (progress/work/.transition-journal.json); inspect it, then '
                     'run ./.agents/bootstrap.sh workflow-rollback', *start)
        (self.root / 'progress/work/.transition-journal.json').unlink()
        self.accepted(self.GATED.format('in_progress'), *start)

    def test_the_gates_of_closure_in_their_order(self):
        done = self.move('FEAT-A', 'done')
        self.ready()
        self.refused('unfinished required tasks: T1, T2', *done)
        self.finish_tasks()
        self.refused('working tree differs from candidate: specs/feat-a/tasks.md', *done)
        self.commit('finished')
        self.refused('missing requirement evidence: R1, R2', *done)
        self.accepted('{"recorded_evidence": "R1", "revision": "<commit 2>", "superseded": 0}',
                      *self.evidence('FEAT-A', 'R1', 'Sample::test_one'))
        self.refused('missing requirement evidence: R2', *done)
        self.refused('unknown evidence requirement: R3', *self.evidence('FEAT-A', 'R3', 'test_two'))
        self.accepted('{"recorded_evidence": "R2", "revision": "<commit 2>", "superseded": 0}',
                      *self.evidence('FEAT-A', 'R2', 'test_two'))
        self.refused('mandatory check evidence is required', *done)
        self.checks('FEAT-A', 2)
        self.refused('independent closing review is required', *done)
        self.accepted('{"assurance": "declared-local-decision", "review": "approved"}', *self.review('FEAT-A'))
        self.refused('requested revision is not the current candidate: <commit 2>', *(done + ('--revision', 'HEAD')))
        self.accepted('{"approval": {"assurance": "declared-local-decision", "mode": "local"}, "current": '
                      '"in_progress", "legacy": false, "revision": "<commit 2>", "spec_digest": "<spec A>", "target": '
                      '"done"}', 'validate', '--feature-id', 'FEAT-A', '--target', 'done')
        self.accepted(self.GATED.format('done'), *done)
        self.refused('reopening done requires a reason', *self.move('FEAT-A', 'in_progress'))

    def test_requirements_the_gate_cannot_read_refuse_closure(self):
        for text, message in (
                ('### R1 — a\n### R1 — b\n', 'requirements must contain unique R<n> declarations'),
                ('### R1 — a\n## R2 — b\n', 'malformed requirement declaration: ## R2 — b')):
            with self.subTest(message):
                self.setUp()
                self.write('specs/feat-a/requirements.md', text)
                self.ready()
                self.finish_tasks()
                self.commit('finished')
                self.refused(message, *self.move('FEAT-A', 'done'))

    def test_a_review_takes_no_option_of_a_project_without_a_policy(self):
        self.init_record()
        self.approve()
        self.accepted(self.GATED.format('in_progress'), *self.move('FEAT-A', 'in_progress'))
        for option in (('--reason', 'x'), ('--revision', 'main'), ('--only-records',)):
            self.refused('--reason, --revision and --only-records are for a project without a team_policy: take them out',
                         *self.review('FEAT-A', *option))
        self.refused('review decision must be approved or changes_requested', *self.review('FEAT-A', '--decision', 'waived'))
        self.refused('under a team_policy workflow-review needs --role, the policy role of the reviewer', 'review', '--feature-id', 'FEAT-A',
                     '--reviewer', 'Dana Reviewer', '--decision', 'approved', '--evidence-ref', 'review-ref')
        self.assertFalse((self.root / 'progress/proofs').exists())

    def test_a_refused_approval_for_each_reason(self):
        self.accepted(self.CREATED.format('feat-b', 'full'), *self.init('FEAT-B'))
        self.refused('approval requires a spec_ready, in_progress, or blocked feature', *self.by_role('FEAT-B'))
        self.accepted(self.CREATED.format('feat-a', 'full'), *self.init())
        self.refused('implementing-agent cannot authorize spec_approval',
                     *self.by_role('FEAT-A', '--role', 'implementing-agent'))
        self.refused('None cannot authorize spec_approval', *self.approval())
        self.refused('approval reviewer is required', *self.approval('FEAT-A', ' ', 'chat-ref', *self.ROLE))
        self.refused('a human decision evidence reference is required',
                     *self.approval('FEAT-A', 'Dana Reviewer', '', *self.ROLE))
        self.refused('--pull-request applies only to repository review mode',
                     *self.by_role('FEAT-A', '--role', 'maintainer', '--pull-request', '7'))
        self.assertIsNone(self.recorded()['approval'])

    def test_an_approval_in_repository_mode_waits_for_the_provider(self):
        self.policy.update(review_mode='repository', repository_review={
            'provider': 'github', 'repository': 'example/repo', 'base_branch': 'main',
            'allowed_reviewers': ['dana']})
        self.write_json(ACTIVE_POLICY, self.policy)
        self.accepted(self.CREATED.format('feat-a', 'full'), *self.init())
        self.refused('repository mode approval requires --pull-request: the reviewed PR', *self.by_role())
        with_pull = self.ROLE + ('--pull-request', '7')
        self.refused('repository mode reviewer must be an allowed provider login', *self.by_role('FEAT-A', *with_pull))
        self.accepted('{"approved": "FEAT-A", "assurance": "pending-trusted-verification", "spec_digest": "<spec A>"}',
                      *self.approval('FEAT-A', 'dana', 'chat-ref', *with_pull))
        self.accepted('{"assurance": "pending-trusted-verification", "hook_failed": false, "legacy": false, "status": '
                      '"in_progress"}', *self.move('FEAT-A', 'in_progress'))

    def test_recovery_of_a_failed_hook(self):
        self.install_hook('on_spec_approved', 3)
        self.init_record()
        self.approve()
        self.expect(1, '{"assurance": "declared-local-decision", "event": "on_spec_approved", "hook_failed": true, '
                       '"legacy": false, "status": "in_progress"}\n', '', *self.move('FEAT-A', 'in_progress'))
        failure = self.failure('on_spec_approved', 'in_progress')
        self.assertEqual(self.recorded()['pending_hook'], failure)
        self.assertNotIn('pending_hook', self.listed('FEAT-A'))
        self.refused(RECOVER.format('on_spec_approved'), *self.move('FEAT-A', 'done'))
        self.refused('FEAT-A: ' + RECOVER.format('on_spec_approved'), 'check')
        self.refused('matching failed hook event is not pending', *self.recovery('on_feature_done'))
        for role, note, message in (
                ('implementing-agent', 'note', 'implementing-agent cannot authorize scope'),
                ('maintainer', '', 'a human decision evidence reference is required')):
            self.refused(message, *self.recovery(human=('--authorized-by', role, '--evidence-ref', note)))
        self.accepted('{"recovered": "on_spec_approved", "side_effects": "not-rerun"}', *self.recovery())
        record = self.recorded()
        self.assertNotIn('pending_hook', record)
        self.assertEqual((record['hook_failures'], record['hook_recoveries']), ([failure], [{
            'event': 'on_spec_approved', 'authorized_by': 'maintainer', 'evidence_ref': 'incident-note',
            'decision': 'human-confirmed-no-automatic-rerun', 'assurance': 'declared-local-decision'}]))
        self.assertEqual((self.root / 'hook-runs.log').read_text(), 'ran\n')
        self.accepted('[PASS] team policy and 1 work record(s) validated', 'check')

    def test_hooks_that_warn_and_hooks_of_a_command(self):
        run = ('run-hook', '--feature-id', 'FEAT-A', '--event', 'on_review_start')
        self.refused('active team policy requires a work record for FEAT-A', *run)
        self.install_hook('on_spec_approved', 1, 'warn')
        self.init_record()
        self.approve()
        self.accepted('{"assurance": "declared-local-decision", "hook_failed": false, "hook_warning": '
                      '"on_spec_approved", "legacy": false, "status": "in_progress"}',
                      *self.move('FEAT-A', 'in_progress'))
        self.assertEqual([item['event'] for item in self.recorded()['hook_warnings']], ['on_spec_approved'])
        self.accepted('{"event": "on_review_start", "hook_failed": false, "hooks": 0}', *run)
        self.install_hook('on_review_start', 3)
        self.expect(1, '{"event": "on_review_start", "hook_failed": true, "hooks": 1}\n', '', *run)
        self.assertEqual(self.recorded()['pending_hook'], self.failure('on_review_start', 'in_progress'))
        self.refused('a failed lifecycle hook is pending; run workflow-recover first', *run)


if __name__ == '__main__':
    import unittest
    unittest.main()
