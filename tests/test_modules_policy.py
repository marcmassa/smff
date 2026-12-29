"""The gates of a project without the module `team`: whole when it declares no team policy, closed when it declares
one; and approvals recorded before the module was separated from the core."""
import json
import subprocess
import sys
import unittest
from unittest import mock

from m1_support import ROOT
from test_modules import LIB, NOT_INSTALLED, ExportTest

import optional  # noqa: E402
import team_policy  # noqa: E402
import workflow  # noqa: E402

POLICY = '.agents/team-policy.json'
WHY = ('--reason', 'because')
HUMAN = ('--authorized-by', 'maintainer', '--evidence-ref', 'incident-note')
SPEC = {'requirements.md': '# Requirements\n\n### R1 — Store\n- The service SHALL store.\n',
        'design.md': '# Design\n', 'tasks.md': '# Tasks\n\n- [ ] **T1** — Store _(R1)_\n'}
# What the code of `main` before FEAT-011 stored for these files.
DIGESTS = {'spec_digest': 'a28281123728c404994f4e33e888d2338cfc10af019e28559d934db1b4816362',
           'task_digest': '987091341e793509b409025d83da2b39fb941ad1f5966213f0d36d94b14a7b21'}
UNMANAGED = dict(DIGESTS, reviewer='Dana Reviewer', evidence_ref='chat-ref', assurance='declared-unmanaged-no-roles')
LOCAL = dict(DIGESTS, review_mode='local', reviewer='Dana Reviewer', role='maintainer', evidence_ref='chat-ref',
             assurance='declared-local-decision')
REAPPROVE = ('[FAIL] workflow: F-1: approved requirements/design changed; a human must re-approve '
             '(workflow-approve)\n')
EDGES = {'F-1': [('pending', 'spec_ready'), ('spec_ready', 'in_progress'), ('in_progress', 'done'),
                ('done', 'in_progress'), ('pending', 'blocked'), ('spec_ready', 'blocked'), ('in_progress', 'blocked'),
                ('blocked', 'pending'), ('blocked', 'spec_ready'), ('blocked', 'in_progress')],
         'F-2': [('pending', 'in_progress'), ('in_progress', 'done'), ('done', 'in_progress'), ('pending', 'blocked'),
                 ('in_progress', 'blocked'), ('blocked', 'pending'), ('blocked', 'in_progress')]}


def of(command, feature='F-1', *options):
    return ('workflow-' + command, '--feature-id', feature) + options


def move(target, feature='F-1'):
    return of('transition', feature, '--target', target, *(WHY if target in ('blocked', 'in_progress') else ()))


APPROVE = of('approve', 'F-1', '--reviewer', 'Dana Reviewer', '--evidence-ref', 'chat-ref')
REVIEW = of('review', 'F-1', '--decision', 'approved', '--reviewer', 'Dana Reviewer', '--evidence-ref', 'chat-ref')
RECOVER = of('recover', 'F-1', '--event', 'on_spec_approved', *HUMAN)


class PolicyTest(ExportTest):
    def project(self, name='project', without=('team',)):
        project = self.copy(name, without)
        (project / 'specs/F-1-sample').mkdir()
        for file, text in SPEC.items():
            (project / 'specs/F-1-sample' / file).write_text(text, encoding='utf-8')
        (project / POLICY).write_text((ROOT / 'docs/team-policy/example.json').read_text(encoding='utf-8'))
        self.features(project)
        return project

    def features(self, project, status='pending', small='pending', **changes):
        (project / 'feature_list.json').write_text(json.dumps({'features': [
            dict(changes, id='F-1', name='sample', status=status, sdd=True),
            dict(changes, id='F-2', name='small', status=small, sdd=False)]}))

    def listed(self, project):
        return json.loads((project / 'feature_list.json').read_text())['features'][0]

    def manifest(self, project, **changes):
        manifest = json.loads((self.release / '.agents/agentic.json').read_text())
        self.save_manifest(project, dict(manifest, **changes))

    def record(self, commit):
        return {'format_version': 1, 'feature_id': 'F-1', 'status': 'spec_ready', 'owner': 'session',
                'claim': {'id': '741e0713e9e9a78d', 'owner': 'session', 'revision': commit}, 'branch': 'work',
                'worktree': None, 'dependencies': [], 'revision': commit, 'risk': 'full',
                'spec_dir': 'specs/F-1-sample', 'approval': dict(LOCAL, approved_revision=commit), 'handoff': None,
                'evidence': []}

    def hook(self, project, code):
        """A hook on every event, which leaves a line in progress/hooks.log."""
        script = project / 'hooks/fixture.sh'
        script.write_text('#!/bin/bash\necho ran >> progress/hooks.log\nexit {}\n'.format(code))
        script.chmod(0o755)
        return {'hooks': [{'event': event, 'script': 'hooks/fixture.sh', 'on_failure': 'error', 'description': 'x'}
                          for event in ('on_spec_created', 'on_spec_approved', 'on_feature_done', 'on_review_start')]}

    def run_in(self, project, *args):
        script = ('./.agents/bootstrap.sh',) if args[0].startswith(('workflow-', 'spec-')) else (sys.executable,)
        result = subprocess.run(script + args, cwd=str(project), env=dict(self.env, PYTHONDONTWRITEBYTECODE='1'),
                                text=True, capture_output=True)
        return result.returncode, result.stdout, result.stderr

    def accepted(self, project, *args):
        code, out, err = self.run_in(project, *args)
        self.assertEqual((code, err), (0, ''), (args, out))
        return out

    def files(self, project):
        return {str(path.relative_to(project)): path.read_bytes() for path in sorted(project.rglob('*'))
                if path.is_file() and path.name != '.workflow.lock'}

    def refused(self, project, message, *args):
        """The command fails with this message and no file changes."""
        before = self.files(project)
        code, out, err = self.run_in(project, *args)
        self.assertEqual((code, out), (1, ''), (args, err))
        self.assertIn(message, err, args)
        self.assertEqual(self.files(project), before, args)


class WithoutPolicyTests(PolicyTest):
    def test_the_whole_path_works_without_the_module(self):
        project = self.project()
        self.refused(project, 'illegal SDD transition: pending -> in_progress', *move('in_progress'))
        self.accepted(project, *move('spec_ready'))
        self.assertIn(DIGESTS['spec_digest'], self.accepted(project, *APPROVE))
        self.assertEqual(self.listed(project)['spec_approval'], UNMANAGED)
        self.accepted(project, *move('in_progress'))
        self.assertIn('1 in-progress approved spec(s) unchanged', self.accepted(project, 'workflow-check'))
        self.refused(project, 'unfinished required tasks: T1', *move('done'))
        tasks = project / 'specs/F-1-sample/tasks.md'
        tasks.write_text(tasks.read_text(encoding='utf-8').replace('[ ]', '[x]'), encoding='utf-8')
        self.refused(project, 'nobody has reviewed it', *move('done'))
        self.accepted(project, *REVIEW)
        self.refused(project, 'no whole run of the checks passed on the files that are here', *move('done'))
        self.command('./check.sh', '--quiet', cwd=project)
        self.assertIn('"spec_approval": "unchanged-since-approval"',
                      self.accepted(project, *of('validate', 'F-1', '--target', 'done')))
        self.accepted(project, *move('done'))
        self.assertEqual(self.listed(project)['status'], 'done')
        self.accepted(project, *move('in_progress', 'F-2'))
        self.accepted(project, *(word.replace('F-1', 'F-2') for word in REVIEW))
        self.accepted(project, *move('done', 'F-2'))
        self.assertEqual(self.accepted(project, 'spec-digest', 'specs/F-1-sample'), DIGESTS['spec_digest'] + '\n')
        self.refused(project, 'spec directory must stay inside the repository', 'spec-digest', '../elsewhere')

    def test_a_failed_hook_is_recovered_without_the_module(self):
        project = self.project()
        self.features(project, 'spec_ready')
        self.manifest(project, **self.hook(project, 3))
        self.accepted(project, *APPROVE)
        self.assertEqual(self.run_in(project, *move('in_progress'))[0], 1)
        self.refused(project, 'requires explicit recovery (workflow-recover)', *move('done'))
        self.refused(project, 'run workflow-recover first', *of('run-hook', 'F-1', '--event', 'on_review_start'))
        self.assertIn('"assurance": "declared-unmanaged-no-roles"', self.accepted(project, *RECOVER))
        self.assertNotIn('pending_hook', self.listed(project))
        self.assertEqual((project / 'progress/hooks.log').read_text(), 'ran\n')

    def test_a_work_record_fails_as_it_does_with_the_module(self):
        whole = self.project('whole', ())
        self.features(whole, 'spec_ready')
        (whole / 'progress/work').mkdir(exist_ok=True)
        (whole / 'progress/work/sample.json').write_text(json.dumps(dict(self.record('a' * 40), approval=None)))
        partial = self.copy('partial', ('team',), whole)
        for message, args in [('work records exist but team_policy is not active', move(target)) for target in (
                'in_progress', 'blocked', 'done', 'pending')] + [
                    ('work records require an active team_policy', of('validate', 'F-1', '--target', 'in_progress')),
                    ('work records require team_policy; examples are not active defaults', ('workflow-check',))]:
            for project in (whole, partial):
                self.refused(project, '[FAIL] workflow: ' + message + '\n', *args)
        for args in (APPROVE, RECOVER, of('run-hook', 'F-1', '--event', 'on_review_start')):
            self.assertEqual(self.run_in(partial, *args), self.run_in(whole, *args), args)
        for name in ('feature_list.json', 'progress/work/sample.json'):
            self.assertEqual((partial / name).read_bytes(), (whole / name).read_bytes())


class DeclaredPolicyTests(PolicyTest):
    MISSING = '[FAIL] workflow: ' + NOT_INSTALLED.format('workflow_managed', 'team') + '\n'
    SETTING = '[FAIL] workflow: ' + NOT_INSTALLED.format('team_policy', 'team')  # a transition reads the setting first

    def test_every_gate_refuses_a_declared_policy_without_the_module(self):
        project = self.project()
        self.manifest(project, team_policy=POLICY, **self.hook(project, 0))
        for feature, edges in EDGES.items():
            for before, after in edges:
                statuses = {'status' if feature == 'F-1' else 'small': before}
                self.features(project, **statuses, **({'blocked_from': after} if before == 'blocked' else {}))
                self.refused(project, self.SETTING + '\n', *move(after, feature))
                self.refused(project, self.MISSING, *of('validate', feature, '--target', after))
        self.features(project, 'spec_ready')
        for args in (APPROVE, APPROVE + ('--role', 'maintainer'), REVIEW, ('workflow-check',),
                     of('run-hook', 'F-1', '--event', 'on_review_start')):
            self.refused(project, self.MISSING, *args)
        self.features(project, 'in_progress', pending_hook={'event': 'on_spec_approved', 'state': 'failed'})
        self.refused(project, self.MISSING, *RECOVER)

    def test_no_value_of_the_key_and_no_missing_file_falls_back_to_the_path_without_a_policy(self):
        project = self.project()
        self.features(project, 'spec_ready')
        for value in (POLICY, 'missing.json', True, 1, [POLICY], {'path': POLICY}):
            self.manifest(project, team_policy=value)
            self.refused(project, self.SETTING + '\n', *move('in_progress'))
        partial = self.project('partial', ())
        self.features(partial, 'spec_ready')
        self.manifest(partial, team_policy=POLICY)
        (partial / LIB / 'evidence.py').unlink()
        for message, args in ((self.SETTING, move('in_progress')), (self.MISSING[:-1], APPROVE),
                              (self.MISSING[:-1], ('workflow-check',))):
            self.refused(partial, message + '; missing files: .agents/lib/evidence.py\n', *args)

    def test_a_manifest_that_cannot_be_read_is_not_a_project_without_a_policy(self):
        for name, without in (('partial', ('team',)), ('whole', ())):
            project = self.project(name, without)
            self.features(project, 'in_progress', pending_hook={'event': 'on_spec_approved', 'state': 'failed'})
            for text in ('{broken', '["team_policy"]', '', '{"team_policy": null'):
                (project / '.agents/agentic.json').write_text(text)
                for args in (move('blocked'), of('validate', 'F-1', '--target', 'blocked'), APPROVE, RECOVER,
                             ('workflow-check',)):
                    # bootstrap.sh has its own check of the manifest; the gate must not depend on it.
                    command = args[0].replace('workflow-', '')
                    self.refused(project, '[FAIL] workflow: ', LIB + 'workflow_cli.py', command, *args[1:])

    def test_the_core_and_the_module_agree_on_what_declares_a_policy(self):
        (self.root / '.agents').mkdir()
        self.assertIsNone(workflow.active_policy(self.root), 'no manifest')
        for value in (None, False, '', [], {}, 0):
            self.save_manifest(self.root, {'team_policy': value})
            self.assertEqual((workflow.active_policy(self.root), team_policy.load_active_policy(self.root)),
                             (None, None), value)
        (self.root / POLICY).write_text((ROOT / 'docs/team-policy/example.json').read_text(encoding='utf-8'))
        self.save_manifest(self.root, {'team_policy': POLICY})
        self.assertEqual(workflow.active_policy(self.root), team_policy.load_active_policy(self.root))
        with mock.patch.object(optional.gate('team', 'workflow_managed'), 'load_active_policy', return_value=None):
            with self.assertRaisesRegex(ValueError, 'removed from the manifest while it was read'):
                workflow.active_policy(self.root)

    def test_a_command_of_the_module_refuses_without_it(self):
        project = self.project()
        required = {
            'init': ('--owner', 'x'), 'claim': ('--owner', 'x'), 'resume': ('--owner', 'x'), 'run-checks': (),
            'migrate-session': (), 'evidence-remove': ('--requirement', 'R1', '--source', 'x', '--reason', 'x'),
            'evidence': ('--requirement', 'R1', '--kind', 'manual', '--source', 'x', '--result', 'reviewed'),
            'scope-change': ('--reason', 'x', '--authorized-by', 'x', '--affected-control', 'x', '--reapproval',
                             'required'),
            'reassign': ('--new-owner', 'x', '--reason', 'x') + HUMAN,
            'handoff': tuple(text for name in ('objective', 'changes', 'checks', 'pending', 'next-action')
                             for text in ('--' + name, 'x'))}
        commands = {name: ('--feature-id', 'F-1') + options for name, options in required.items()}
        commands['rollback'] = HUMAN
        self.assertEqual({'workflow-' + name for name in commands}, set(optional.catalogue()['team']['commands']))
        for declared in ({}, {'team_policy': POLICY}):
            self.manifest(project, **declared)
            for name, options in commands.items():
                self.refused(project, "needs the module 'team', which is not installed", LIB + 'workflow_cli.py',
                             name, *options)


class RecordedApprovalTests(PolicyTest):
    def test_an_approval_without_a_policy_still_binds_the_spec(self):
        for name, without in (('partial', ('team',)), ('whole', ())):
            project = self.project(name, without)
            self.features(project, 'spec_ready', spec_approval=UNMANAGED)
            design = project / 'specs/F-1-sample/design.md'
            design.write_text('# Another design\n')
            self.refused(project, REAPPROVE, *move('in_progress'))
            design.write_text(SPEC['design.md'])
            self.accepted(project, *move('in_progress'))
            self.assertEqual(self.listed(project)['spec_approval'], UNMANAGED)
            design.write_text('# Another design\n')
            self.refused(project, REAPPROVE, 'workflow-check')

    def test_an_approval_under_a_policy_still_binds_the_spec(self):
        project = self.project('whole', ())
        self.features(project, 'spec_ready')
        self.manifest(project, team_policy=POLICY)
        self.command('git', 'init', '-q', cwd=project)
        self.command('git', 'add', '-A', cwd=project)
        self.command('git', '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid', '-c',
                     'commit.gpgsign=false', '-c', 'core.hooksPath=/dev/null', 'commit', '-qm', 'x', cwd=project)
        commit = self.command('git', 'rev-parse', 'HEAD', cwd=project).stdout.strip()
        (project / 'progress/work').mkdir(exist_ok=True)
        (project / 'progress/work/sample.json').write_text(json.dumps(self.record(commit)))
        spec = project / 'specs/F-1-sample'
        for name, text, message in (
                ('design.md', '# Another design\n', 'approved requirements/design changed; reapproval required'),
                ('requirements.md', SPEC['requirements.md'] + '\n', 'approved requirements/design changed'),
                ('tasks.md', SPEC['tasks.md'] + '- [ ] T2\n', 'tasks.md changed beyond completion markers')):
            (spec / name).write_text(text, encoding='utf-8')
            self.refused(project, message, *move('in_progress'))
            (spec / name).write_text(SPEC[name], encoding='utf-8')
        self.assertIn('"assurance": "declared-local-decision"', self.accepted(project, *move('in_progress')))


if __name__ == '__main__':
    unittest.main()
