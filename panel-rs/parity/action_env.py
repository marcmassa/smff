"""The reader stays isolated. Only the confirmed fake bootstrap inherits the user's environment."""
import os
import shlex
import sys
import unittest
from unittest.mock import patch

from act import Base, Pipe, write
from queue_checks import wait_for


class Environment(Base):
    def setUp(self):
        super().setUp()
        self.start = self.startable()
        self.decisions.projects.data()

    def run_rust(self, pipe):
        pipe.get('/data')
        status, preview = pipe.post(self.start)
        self.assertEqual(status, 200, preview)
        self.assertFalse((self.home / 'sourced').exists())
        self.assertEqual(pipe.post(dict(codes=[preview['code']]))[0], 200)
        return pipe.finish(preview['code'])

    def test_entire_environment_from_each_panel(self):
        # Hash each entry, including non-UTF8 bytes, without printing any values.
        write(self.tool, """%s -IBS - <<'END'
import os, hashlib
for key, value in sorted(os.environb.items()):
    print(hashlib.sha256(key+b'='+value).hexdigest())
END
""" % shlex.quote(sys.executable))
        bash_env = write(self.home / 'on_start', 'export AFTER_CONFIRMATION=yes\ntouch "$HOME/sourced"\n')
        with patch.dict(os.environ, BASH_ENV=str(bash_env), PROJECT_TOKEN='test-only', GIT_CONFIG_GLOBAL=str(self.home/'gitconfig'),
                        GIT_CONFIG_NOSYSTEM='0', HARNESS_VERIFY_DIR='wrong', ROOT_DIR='/bad', HARNESS_AGENT='other',
                        PRIVATE_BYTES=os.fsdecode(b'\xff'), GIT_WORK_TREE='/wrong', GIT_DIR='/wrong'):
            code = self.actions.confirm(self.start)['code']
            self.actions.run([code])
            wait_for(lambda: self.actions.one(code)['state'] == 'pass')
            expected = self.actions.one(code)['output']
            self.assertTrue(expected)
            (self.home / 'sourced').unlink()
            actual = self.run_rust(Pipe(self, self.root))
        self.assertEqual(actual['state'], 'pass')
        self.assertEqual(actual['output'], expected)
        self.assertTrue((self.home / 'sourced').exists())

    def test_python3_only_on_personal_path_and_personal_git_settings(self):
        # Simulate a resolved interpreter directory containing only python3.X.
        write(self.tools / 'python3', '#!/bin/sh\necho user-python3\n').chmod(0o755)
        write(self.tools / 'cargo', '#!/bin/sh\necho user-cargo\n').chmod(0o755)
        config = write(self.home / 'private-git', '[user]\nname = Temporary Person\n')
        write(self.tool, 'python3\ncargo\ngit config --global user.name\n')
        row = self.run_rust(Pipe(self, self.root, GIT_CONFIG_GLOBAL=str(config)))
        self.assertEqual(row['output'], 'user-python3\nuser-cargo\nTemporary Person\n')
        self.assertEqual(row['state'], 'pass')


if __name__ == '__main__':
    unittest.main()
