"""Initialisation writes complete files and can restart after an interrupted write."""
import subprocess
import sys
import unittest

from test_init_apply import FreshProject, clean_env


class InterruptedInit(FreshProject):
    def interrupted(self, limit, *args):
        # Force the OS to stop a write mid-file, only in the child doing the install.
        code = ('import os, resource, signal, sys; signal.signal(signal.SIGXFSZ, signal.SIG_IGN); '
                'resource.setrlimit(resource.RLIMIT_FSIZE, (int(sys.argv[1]), resource.RLIM_INFINITY)); '
                'os.execv(sys.argv[2], sys.argv[2:])')
        # Python before 3.13 leaves its own `.pyc` cut too, and cannot read it afterwards: that is not what is tried here.
        env = dict(clean_env(), PYTHONDONTWRITEBYTECODE='1')
        result = subprocess.run([sys.executable, '-c', code, str(limit), str(self.root / '.agents/bootstrap.sh'),
                                 'init', '--apply', '--clis', 'codex', *args], cwd=self.root, env=env,
                                text=True, capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('File too large', result.stderr)

    def test_interrupted_manifest_is_still_readable_and_can_be_retried(self):
        original = self.manifest()
        self.interrupted(1024)
        self.assertEqual(self.manifest(), original)
        self.run_tool(self.root / '.agents/bootstrap.sh', 'init', '--plan')
        self.assertIn('init: COMPLETE', self.init('--clis', 'codex').stdout)

    def assert_retry(self, name, args):
        folder = self.root / '.agents/subagents' / name
        for filename in ('SUBAGENT.md', 'SOUL.md'):
            with self.subTest(filename=filename):
                target = folder / filename
                self.interrupted(48, *args)
                self.assertFalse(target.exists(), target)
                if filename == 'SUBAGENT.md':
                    target.write_text('Team text\n')
        self.init('--clis', 'codex', *args)
        self.assertEqual((folder / 'SUBAGENT.md').read_text(), 'Team text\n')
        self.assertIn('agent: ' + name, (folder / 'SOUL.md').read_text())

    def test_interrupted_implementer_is_never_reused_as_complete(self):
        self.assert_retry('python-implementer', ['--implementer', 'python=**/*.py'])

    def test_interrupted_optional_role_is_never_reused_as_complete(self):
        self.assert_retry('cloud-architect', ['--add', 'cloud-architect'])


class ProjectPlan(FreshProject):
    def plan(self):
        return self.run_tool(self.root / '.agents/bootstrap.sh', 'init', '--plan').stdout.splitlines()[1]

    def test_only_project_files_suggest_implementers_and_extra_roles(self):
        self.run_tool('git', 'init', '-q')
        (self.root / '.gitignore').write_text('cache/\nsrc/App.tsx\n')
        for folder, marker in [('node_modules', 'package.json'), ('vendor', 'go.mod'), ('cache', 'pyproject.toml'),
                               ('src', 'App.tsx'), ('cache', 'private.sql'), ('vendor', 'terraform/main.tf')]:
            path = self.root / folder / marker
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
        proposal = self.plan()
        for option in ('--implementer', '--add data-engineer', '--add cloud-architect', '--add frontend-specialist'):
            with self.subTest(option=option):
                self.assertNotIn(option, proposal)
        (self.root / 'src/pyproject.toml').touch()
        (self.root / 'src/model.sql').touch()
        (self.root / 'src/main.tsx').touch()
        proposed = self.plan()
        self.assertIn("--implementer 'python=**/*.py'", proposed)
        self.assertIn('--add data-engineer', proposed)
        self.assertIn('--add frontend-specialist', proposed)

    def test_vendor_markers_without_git_are_not_stack_signals(self):
        (self.root / 'vendor').mkdir()
        (self.root / 'vendor/Cargo.toml').touch()
        self.assertNotIn('--implementer', self.plan())
        (self.root / 'Cargo.toml').touch()
        self.assertIn("--implementer 'rust=**/*.rs'", self.plan())


if __name__ == '__main__':
    unittest.main()
