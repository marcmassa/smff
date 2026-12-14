"""Context digests in use: the briefs that send agents to them and the on_run_end hook."""
import json
import os
import shutil
import stat
import subprocess
import sys
import time
import unittest

from m1_support import ROOT, RepositoryTest
from test_digest import LOG, NARRATIVE, Project

sys.path.insert(0, str(ROOT / '.agents/lib'))

import digest  # noqa: E402
import session_brief  # noqa: E402
import work_brief  # noqa: E402


class BriefTests(Project):
    def setUp(self):
        super().setUp()
        features = [{'id': 'F-1', 'name': 'sample', 'status': 'in_progress', 'title': 'Sample'}]
        self.write('feature_list.json', json.dumps({'features': features}))
        self.write('specs/sample/requirements.md', '# R\n\n### R1 — Store\n- The service SHALL store.\n')
        self.write('specs/sample/design.md', '# Design\n')
        self.write('specs/sample/tasks.md', '# Tasks\n\n## Phase 1\n\n- [ ] **T1** — Store _(R1)_\n')

    def test_briefs_send_agents_to_a_fresh_digest_and_to_the_log_otherwise(self):
        digest.refresh(self.root, digest.config(self.root))
        review, phase = work_brief.review_brief(self.root, 'F-1'), work_brief.phase_brief(self.root)
        for brief in (review, phase):
            self.assertIn('`progress/digest/impl_sample.md`', brief)
            self.assertIn('read only the line range `[L<start>-<end>]` of the matching section', brief)
            self.assertIn('the whole log only if no section matches', brief)
        self.assertIn('progress/digest/impl_sample.md', work_brief._reading(self.root, {'name': 'sample'}))
        self.assertIn('read its digest first, then only the sections it points to',
                      '\n'.join(session_brief._active_lines(self.root, {'name': 'sample'})))
        self.write('progress/impl_sample.md', LOG + '\n- A later note.\n')
        review, phase = work_brief.review_brief(self.root, 'F-1'), work_brief.phase_brief(self.root)
        for brief in (review, phase):
            self.assertNotIn('progress/digest/', brief)
            self.assertIn('`progress/impl_sample.md`', brief)
        self.assertNotIn('progress/digest/impl_sample.md', work_brief._reading(self.root, {'name': 'sample'}))
        line = '\n'.join(session_brief._active_lines(self.root, {'name': 'sample'}))
        self.assertIn('digest stale: ./.agents/bootstrap.sh digest --file progress/impl_sample.md', line)


class RunEndHookTests(RepositoryTest):
    """The event in an exported project: native Claude Code hooks, the runner and the speed of a no-op."""

    @classmethod
    def setUpClass(cls):
        cls.case = RepositoryTest('run')
        cls.case.setUp()
        cls.project = cls.case.export()
        manifest = json.loads((cls.project / '.agents/agentic.json').read_text())
        manifest['context_digest']['enabled'] = True  # shipped off; a project opts in
        cls.case.save_manifest(cls.project, manifest)
        cls.case.command(cls.project / '.agents/bootstrap.sh', 'claude-code', cwd=cls.project)
        (cls.project / 'progress/impl_sample.md').write_text(LOG.replace('## Phase 2', NARRATIVE * 450 + '## Phase 2'))

    @classmethod
    def tearDownClass(cls):
        cls.case.doCleanups()

    def run_end(self, *extra):
        result = subprocess.run([str(self.project / '.agents/bootstrap.sh'), 'on-run-end'] + list(extra),
                                cwd=str(self.project), env=self.case.env, text=True, capture_output=True,
                                input='{"hook_event_name": "Stop", "stop_hook_active": false}')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def test_claude_settings_map_stop_and_subagent_stop_to_on_run_end(self):
        hooks = json.loads((self.project / '.claude/settings.json').read_text())['hooks']
        for event in ('Stop', 'SubagentStop'):
            entry = hooks[event][0]
            self.assertNotIn('matcher', entry)
            self.assertEqual(entry['hooks'][0]['command'],
                             '"$CLAUDE_PROJECT_DIR"/.agents/bootstrap.sh on-run-end --hook-input')
        self.assertFalse(json.loads((ROOT / '.agents/agentic.json').read_text())['context_digest']['enabled'],
                         'digests stay off by default')

    def test_the_hook_refreshes_silently_exits_zero_and_a_no_op_is_fast(self):
        result = self.run_end('--hook-input')
        self.assertEqual(result.stdout, '')
        self.assertTrue((self.project / 'progress/digest/impl_sample.md').is_file())
        timings = []
        for _ in range(3):
            start = time.monotonic()
            self.assertEqual(self.run_end('--hook-input').stderr, '')
            timings.append(time.monotonic() - start)
        self.assertLess(min(timings), 1.0)
        process = subprocess.Popen([str(self.project / '.agents/bootstrap.sh'), 'on-run-end', '--hook-input'],
                                   cwd=str(self.project), env=self.case.env, stdin=subprocess.PIPE,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:  # an input stream nobody closes does not hold the hook
            self.assertEqual(process.wait(timeout=5), 0)
        finally:
            process.stdin.close()
            process.kill() if process.poll() is None else None

    def test_the_runner_refreshes_digests_before_the_projects_own_hooks(self):
        script = self.project / 'hooks/on-run-end_mark.sh'
        script.write_text('#!/bin/sh\ntest -f progress/digest/impl_sample.md && echo seen >> run-end.log\n')
        script.chmod(script.stat().st_mode | stat.S_IXUSR)
        manifest = json.loads((self.project / '.agents/agentic.json').read_text())
        manifest['hooks'] = [{'event': 'on_run_end', 'script': 'hooks/on-run-end_mark.sh', 'on_failure': 'warn'}]
        self.case.save_manifest(self.project, manifest)
        shutil.rmtree(str(self.project / 'progress/digest'), ignore_errors=True)
        self.case.command(self.project / 'hooks/run-hooks.sh', 'on_run_end', cwd=self.project)
        self.assertEqual((self.project / 'run-end.log').read_text(), 'seen\n')
        self.run_end()
        self.assertEqual((self.project / 'run-end.log').read_text(), 'seen\nseen\n')
        manifest['hooks'] = []
        self.case.save_manifest(self.project, manifest)
        os.remove(str(self.project / 'run-end.log'))


if __name__ == '__main__':
    unittest.main()
