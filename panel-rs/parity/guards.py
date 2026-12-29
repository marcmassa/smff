"""Parity of what an order may have planted in Git: status, archive and comparison refuse it.

    python3 -B parity/guards.py    (after the build that reads.py names)
"""
import json
import os
import shutil
import unittest
from unittest.mock import patch

from reads import Fixture, probe
import git_state
import order_files


class GuardTests(Fixture):
    """The note can refuse a read. No note can authorize running a filter."""

    def setUp(self):
        super().setUp()
        self.note = order_files.notes() / 'o-first'
        (self.root / 'file').write_text('first')
        (self.root / '.gitattributes').write_text('file filter=a=b\n')
        self.git('add', 'file', '.gitattributes')
        self.tree = self.git('write-tree').decode()
        (self.root / 'file').write_text('other')
        os.utime(self.root / 'file', (1, 1))
        self.marker = self.root / 'ran'

    def plant(self):
        for kind in ('clean', 'smudge'):
            self.git('config', 'filter.a=b.' + kind, 'touch ran && cat')
        self.git('config', 'filter.a=b.required', 'true')

    def baseline(self, **fields):
        self.note.parent.mkdir(parents=True, exist_ok=True)
        before = dict(folders=[str(self.root)], runs=git_state.runs(self.root))
        self.note.write_text(json.dumps({**before, **fields}))

    def changes(self):
        raw = probe('read', root=str(self.root))
        return [p['why'] for p in raw['problems'] if p['code'] == 'changes']

    def test_new_settings_refuse_status_and_archive(self):
        self.baseline()
        self.plant()
        with self.assertRaises(ValueError) as err:
            order_files.safe(self.root)
        [reason] = self.changes()
        self.assertIn('filter.a=b.clean', reason)
        self.assertIn('filter.a=b.smudge', reason)
        self.assertIn(str(self.note), reason)
        self.assertIn('filter.a=b.clean', str(err.exception))
        self.assertNotIn('touch ran', reason)
        with self.assertRaisesRegex(AssertionError, 'filter.a=b.clean'):
            probe('archive', root=str(self.root), tree=self.tree)
        self.assertFalse(self.marker.exists())

    def test_absent_and_preexisting_never_enable_filters(self):
        self.plant()
        for prior in (False, True):
            if prior:
                self.baseline()
            order_files.safe(self.root)
            self.assertIn("filter a=b", " ".join(self.changes()))
            self.assertFalse(self.marker.exists())
            self.assertTrue(probe('archive', root=str(self.root), tree=self.tree))
            self.assertFalse(self.marker.exists())
        self.git('status', '--porcelain')
        self.assertTrue(self.marker.exists())
        self.marker.unlink()
        self.git('archive', '--format=tar', self.tree)
        self.assertTrue(self.marker.exists())

    def test_torn_old_link_or_pipe(self):
        self.plant()
        self.baseline()
        for bad in ['{', '', 'null', '{}', '{"folders":[]}', '{"folders":[3],"runs":[]}',
                    '{"folders":["."],"runs":[]}', '{"folders":[],"runs":[null]}']:
            self.note.write_text(bad)
            self.assertIn(str(self.note), ' '.join(self.changes()), bad)
        self.note.unlink()
        self.note.symlink_to(self.home / 'absent')
        self.assertIn(str(self.note), ' '.join(self.changes()))
        self.note.unlink()
        os.mkfifo(self.note)
        self.assertIn(str(self.note), ' '.join(self.changes()))
        self.assertFalse(self.marker.exists())

    def test_diff_never_calls_an_external_comparison(self):
        self.git('config', 'diff.external', 'touch ran && true')
        (self.root / '.gitattributes').write_text('file diff=example\n')
        self.git('config', 'diff.example.textconv', 'touch ran && cat')
        self.assertTrue(probe('diff', root=str(self.root)))
        self.assertFalse(self.marker.exists())

    def test_driver_process_and_environment(self):
        self.plant()
        self.git('config', 'filter.a=b.process', 'touch ran && exit 1')
        wrapper = self.home / 'git'
        wrapper.write_text('''#!/bin/sh
case " $* " in *" -c "*) exit 92;; esac
case " $* " in *" status "*) env | grep '^GIT_CONFIG_' > "$HOME/environment";; esac
exec "$REAL_GIT" "$@"
''')
        wrapper.chmod(0o700)
        with patch.dict(os.environ, PATH=str(self.home) + os.pathsep + os.environ['PATH'], REAL_GIT=shutil.which('git'),
                        GIT_CONFIG_COUNT='1', GIT_CONFIG_KEY_0='core.fsmonitor', GIT_CONFIG_VALUE_0='touch ran'):
            self.assertTrue(probe('status', root=str(self.root)))
        self.assertFalse(self.marker.exists())
        env = dict(row.split('=', 1) for row in (self.home / 'environment').read_text().splitlines() if row.startswith('GIT_'))
        pairs = {env[f'GIT_CONFIG_KEY_{i}']: env[f'GIT_CONFIG_VALUE_{i}'] for i in range(int(env['GIT_CONFIG_COUNT']))}
        self.assertEqual(pairs['core.fsmonitor'], 'false')
        self.assertEqual(pairs['core.hooksPath'], '/dev/null')
        for key in ('clean', 'smudge', 'process'):
            self.assertEqual(pairs['filter.a=b.' + key], '')
        self.assertEqual(pairs['filter.a=b.required'], 'false')

    def test_unreadable_config_warning_is_not_clearance(self):
        stub = self.home / 'git'
        stub.write_text('#!/bin/sh\ncase " $* " in *" config "*) echo "warning: cannot read" >&2; '
                        'printf "smff.readguard\\n1\\000";; *) echo unexpected > "$HOME/called";; esac\n')
        stub.chmod(0o700)
        with patch.dict(os.environ, PATH=str(self.home)):
            with self.assertRaisesRegex(AssertionError, 'git config'):
                probe('status', root=str(self.root))
        self.assertFalse((self.home / 'called').exists())

    def test_included_worktree_and_each_matching_note(self):
        self.git('config', 'extensions.worktreeConfig', 'true')
        self.git('config', '--worktree', 'include.path', '../more')
        self.baseline()
        (self.root / 'more').write_text('[credential]\nhelper = secret\n')
        self.note.with_name('o-second').write_text(json.dumps(dict(folders=[str(self.root)], runs=git_state.runs(self.root))))
        [reason] = self.changes()
        self.assertIn('credential.helper', reason)
        self.assertIn(str(self.note), reason)
        self.assertNotIn('secret', reason)
        self.baseline(folders=[str(self.home / 'different')])
        self.assertEqual(self.changes(), [])

    def test_linked_copy_and_changed_value(self):
        # A linked worktree without creating any commits.
        side = self.home / 'side'
        side.mkdir()
        (side / '.git').write_text('gitdir: ../shop/.git/worktrees/side\n')
        admin = self.root / '.git/worktrees/side'
        admin.mkdir(parents=True)
        (admin / 'commondir').write_text('../..\n')
        (admin / 'HEAD').write_text('ref: refs/heads/side\n')
        (admin / 'gitdir').write_text(str(side / '.git') + '\n')
        self.git('config', 'core.editor', 'first')
        self.baseline(folders=[str(side)])
        self.git('config', 'core.editor', 'changed')
        self.assertIn('core.editor', ' '.join(self.changes()))
        self.baseline(folders=[str(self.root)], runs=['core.editor\nfirst'])
        with self.assertRaisesRegex(AssertionError, 'core.editor'):
            probe('status', root=str(side))
        self.baseline(runs=['core.editor\nfirst', *git_state.runs(side)])
        self.assertTrue(probe('status', root=str(side)))

    def test_failed_config_never_reaches_status_or_archive(self):
        stub = self.home / 'git'
        stub.write_text('#!/bin/sh\ncase " $* " in *" config "*) printf "core.editor\\ncat\\000"; exit 1;; esac\n'
                        'echo unexpected >> "$HOME/called"\n')
        stub.chmod(0o700)
        with patch.dict(os.environ, PATH=str(self.home)):
            for kind in ('status', 'archive'):
                with self.assertRaisesRegex(AssertionError, 'git config'):
                    probe(kind, root=str(self.root), tree=self.tree)
        self.assertFalse((self.home / 'called').exists())


if __name__ == "__main__":
    unittest.main()
