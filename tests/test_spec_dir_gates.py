"""Spec directories named `<ID>-<name>`: workflow-transition gates and trusted-candidate checks in each form.

The WorkflowTest fixtures run with the new form alone, the legacy form alone, and both present (the
legacy directory then lacks tasks.md, so a gate that read it would fail).
"""
import shutil
import unittest

from workflow_support import WorkflowTest, ops
from test_trusted_verify import TrustedVerifierTest
from test_spec_dirs import DECOY
import approval
import spec_migrate
import workflow


class WorkflowFormMixin(object):
    """WorkflowTest fixtures (FEAT-A feat-a, FEAT-B feat-b) moved to one form; with both, the
    legacy directory has no tasks.md, so a gate that read it would fail."""
    FORM = 'new'

    def spec(self, name='feat-a'):
        identifier = {'feat-a': 'FEAT-A', 'feat-b': 'FEAT-B'}[name]
        return 'specs/{}'.format(name) if self.FORM == 'legacy' else 'specs/{}-{}'.format(identifier, name)

    def build(self):
        super().build()
        if self.FORM == 'legacy':
            return
        for name in ('feat-a', 'feat-b'):
            shutil.copytree(str(self.root / 'specs' / name), str(self.root / self.spec(name)))
            shutil.rmtree(str(self.root / 'specs' / name))
            if self.FORM == 'both':
                self.write('specs/{}/requirements.md'.format(name), DECOY['requirements.md'])
                self.write('specs/{}/design.md'.format(name), DECOY['design.md'])

    def finish_tasks(self, name='feat-a'):
        path = self.root / self.spec(name) / 'tasks.md'
        path.write_text(path.read_text().replace('- [ ]', '- [x]'), encoding='utf-8')


class GateChecks(WorkflowFormMixin):
    def test_the_record_names_the_resolved_spec(self):
        self.init_record()
        self.assertEqual(self.record()['spec_dir'], self.spec())

    def test_the_full_route_reaches_done(self):
        self.ready_for_closure()
        result = ops.mutate_transition(self.root, 'FEAT-A', 'done')
        self.assertEqual(result['status'], 'done')
        self.assertEqual(self.record()['approval']['spec_digest'],
                         approval.digest_from_spec_dir(self.root / self.spec()))


class NewFormGateTests(GateChecks, WorkflowTest):
    FORM = 'new'

    def test_a_record_naming_the_legacy_directory_is_refused_once_the_new_one_exists(self):
        self.init_record()
        self.save_record(self.copy_record(spec_dir='specs/feat-a'))
        self.assert_rejected('spec_dir must be specs/FEAT-A-feat-a$', ops.mutate_transition,
                             self.root, 'FEAT-A', 'in_progress')


class LegacyFormGateTests(GateChecks, WorkflowTest):
    FORM = 'legacy'

    def test_a_legacy_record_is_accepted_and_migration_keeps_the_gates_green(self):
        self.ready()
        self.assertEqual(self.record()['spec_dir'], 'specs/feat-a')
        self.commit('started')
        code, _lines = spec_migrate.run(self.root, migrate=True)
        self.assertEqual(code, 0)
        self.FORM = 'new'
        self.assertEqual(self.record()['spec_dir'], 'specs/FEAT-A-feat-a')
        self.assertFalse((self.root / 'specs/feat-a').exists())
        self.finish_tasks()
        self.commit('migrated and finished')
        for requirement, symbol in (('R1', 'Sample::test_one'), ('R2', 'test_two')):
            ops.add_evidence(self.root, 'FEAT-A', {
                'requirement_id': requirement, 'kind': 'automated', 'result': 'passed',
                'source': 'tests/test_sample.py::' + symbol, 'check_command': 'python3 -m unittest'})
        ops.run_checks(self.root, 'FEAT-A')
        ops.record_review(self.root, 'FEAT-A', 'Dana Reviewer', 'human-reviewer', 'approved', 'review-ref')
        self.assertEqual(ops.mutate_transition(self.root, 'FEAT-A', 'done')['status'], 'done')


class BothFormsGateTests(GateChecks, WorkflowTest):
    FORM = 'both'


class UnmanagedGateChecks(WorkflowFormMixin):
    """No team policy: the structural gates and the approval bound at the start."""

    def build(self):
        super().build()
        self.write_json('.agents/agentic.json', {})

    def test_the_structural_gates_read_the_resolved_spec(self):
        started = ops.mutate_transition(self.root, 'FEAT-A', 'in_progress')
        self.assertEqual(started['assurance'], 'no-team-policy-structural-gates-only')
        recorded = self.read_json('feature_list.json')['features'][0]['spec_approval']
        self.assertEqual(recorded['spec_digest'], approval.digest_from_spec_dir(self.root / self.spec()))
        self.assertIn('1 in-progress approved spec(s) unchanged', ops.check_repository(self.root))
        self.assert_rejected('unfinished required tasks', ops.mutate_transition, self.root, 'FEAT-A', 'done')
        self.finish_tasks()
        self.assertEqual(ops.mutate_transition(self.root, 'FEAT-A', 'done')['status'], 'done')

    def test_a_missing_artifact_in_the_resolved_spec_is_refused(self):
        (self.root / self.spec() / 'design.md').unlink()
        self.assert_rejected('missing spec artifact: design.md', workflow.spec_directory, self.root,
                             {'id': 'FEAT-A', 'name': 'feat-a'})


class NewFormUnmanagedTests(UnmanagedGateChecks, WorkflowTest):
    FORM = 'new'


class LegacyFormUnmanagedTests(UnmanagedGateChecks, WorkflowTest):
    FORM = 'legacy'


class BothFormsUnmanagedTests(UnmanagedGateChecks, WorkflowTest):
    FORM = 'both'


class TrustedCandidateChecks(WorkflowFormMixin):
    def test_the_candidate_spec_is_read_from_the_resolved_directory(self):
        result = self.assert_verified()
        self.assertEqual(result['features'][0]['gate'], 'spec-approval')
        self.assertEqual(result['features'][0]['spec_digest'],
                         approval.digest_from_spec_dir(self.root / self.spec()))

    def test_closure_is_verified(self):
        self.git('checkout', '-q', 'pr-5')
        self.finish_tasks()
        self.commit('complete candidate')
        for requirement, symbol in (('R1', 'Sample::test_one'), ('R2', 'test_two')):
            ops.add_evidence(self.root, 'FEAT-A', {
                'requirement_id': requirement, 'kind': 'automated', 'result': 'passed',
                'source': 'tests/test_sample.py::' + symbol, 'check_command': 'python3 -m unittest'})
        ops.run_checks(self.root, 'FEAT-A')
        ops.record_review(self.root, 'FEAT-A', 'Dana Reviewer', 'human-reviewer', 'approved', 'pull/5')
        ops.mutate_transition(self.root, 'FEAT-A', 'done')
        self.head_sha = self.commit('close')
        result = self.assert_verified(reviews={5: [self.review()]})
        self.assertEqual(result['features'][0]['gate'], 'spec-approval-and-closure')


class NewFormTrustedTests(TrustedCandidateChecks, TrustedVerifierTest):
    FORM = 'new'

    def test_a_candidate_record_naming_the_legacy_directory_is_refused(self):
        record = self.record()
        record['spec_dir'] = 'specs/feat-a'
        self.amend_pr(lambda: self.save_record(record))
        self.assert_rejected_result('spec_dir must be specs/FEAT-A-feat-a$', reviews={5: [self.review()]})


class LegacyFormTrustedTests(TrustedCandidateChecks, TrustedVerifierTest):
    FORM = 'legacy'


class BothFormsTrustedTests(TrustedCandidateChecks, TrustedVerifierTest):
    FORM = 'both'


if __name__ == '__main__':
    unittest.main()
