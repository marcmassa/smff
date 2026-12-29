"""FEAT-023, R11. In a project with the hook in Rust and a computer without its program, every other command is as before."""
import json
from pathlib import Path
import unittest

import test_modules_core


class WithoutTests(test_modules_core.FeatureTests):
    MODULES = 'factory,insight'
    test_a_feature_goes_from_pending_to_done_with_the_core_alone = None

    def test_r11_a_feature_goes_from_pending_to_done_and_verify_and_integrate_work(self):
        self.assertFalse((Path.home() / '.local/share/smff').exists(), 'this suite has a program')
        self.from_pending_to_done()
        project = self.project
        self.assertFalse((project / '.agents/lib/agent_events.py').exists())
        said = self.command('./.agents/bootstrap.sh', 'program', '--version', cwd=project, ok=False)
        self.assertEqual((said.returncode, said.stdout), (2, ''))
        self.assertIn('No program was run: this version is not built here', said.stderr)
        self.command('./.agents/bootstrap.sh', 'on-agent', '--hook-input', '--agent', 'claude-code', cwd=project)
        self.assertIn('[PASS] full verification of ', self.command('./.agents/bootstrap.sh', 'verify', cwd=project).stdout)
        self.git('checkout', '-q', '-b', 'fix/one')
        self.write('src/more.py', 'MORE = 1\n')
        self.commit('more')
        self.git('checkout', '-q', 'main')
        self.assertRegex(self.command('./.agents/bootstrap.sh', 'integrate', 'fix/one', cwd=project).stdout, r'\[PASS\] main moved to .*verified')
        self.assertTrue((project / 'src/more.py').exists())
        events = [json.loads(line)['event'] for line in (project / '.git/smff/activity.jsonl').read_text().splitlines()]
        self.assertEqual(events[-5:], ['verification started', 'verification finished'] * 2 + ['merge finished'])
        self.assertNotIn('session started', events, 'only the line of the hook is missing')


if __name__ == '__main__':
    unittest.main()
