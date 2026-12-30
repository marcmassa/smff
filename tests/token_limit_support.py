"""A temporary Git index for the tests of the hook on revisions. Those of the hook itself are in tests/bun/token-limit.test.js."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

HOOK = Path(__file__).resolve().parents[1] / ".githooks" / "pre-commit"


class TokenLimitCase(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.env = os.environ.copy()
        for key in list(self.env):
            if key.startswith("GIT_"):
                self.env.pop(key)
        self.git("init", "-q")
        self.git("config", "core.hooksPath", str(HOOK.parent))
        self.git("config", "user.name", "Hook Test")
        self.git("config", "user.email", "hook@example.invalid")

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.root, env=self.env,
                              capture_output=True, check=True).stdout

    def write(self, name, content, stage=True):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        if stage:
            self.git("add", "--", name)

    def hook(self, ok=True):
        result = subprocess.run([str(HOOK)], cwd=self.root, env=self.env,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0 if ok else 1, result.stderr)
        return result.stderr
