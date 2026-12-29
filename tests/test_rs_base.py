"""R10, review-common. All controls run in disposable repositories, without remotes."""
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

from test_rs_base_limit import group, invoke
from test_rs_base_review import ReviewCases

PROBE = sys.argv.pop(1)
PLACE = Path(tempfile.gettempdir())
GIT = shutil.which('git')
# 2.39.5 is seen to run none for a range of lines, and 2.54 to run it.
OLD = tuple(map(int, re.findall(r'\d+', subprocess.check_output([GIT, 'version'], text=True))[:2])) < (2, 40)


def script(path, body):
    path.write_text('#!/bin/sh\n' + body + '\n')
    path.chmod(0o700)
    return path


def git(root, *args, data=None):
    return invoke(root, GIT, *args, data=data).stdout.strip()


def snapshot(root, contents='one', parent=None, signature=False):
    """Invent a history from raw test objects. No git commit, signer or hooks."""
    (root / 'file').write_text(contents + '\n')
    git(root, 'add', 'file', '.gitattributes')
    tree = git(root, 'write-tree').decode()
    author = 'Test <test@example.invalid> 1234567890 +0000'
    headers = f'tree {tree}\n'
    if parent:
        headers += f'parent {parent}\n'
    headers += f'author {author}\ncommitter {author}\n'
    if signature:
        headers += 'gpgsig -----BEGIN PGP SIGNATURE-----\n \n AAAA\n -----END PGP SIGNATURE-----\n'
    return git(root, 'hash-object', '-w', '-t', 'commit', '--stdin', data=(headers + '\nfixture\n').encode()).decode()


def repository(root):
    git(root, 'init', '-q')
    (root / '.gitattributes').write_text('file filter=sample diff=sample merge=sample\n')
    head = snapshot(root, signature=True)
    git(root, 'update-ref', 'HEAD', head)
    # The same size: until Git 2.55, another size is a change without a look inside, so without the filter.
    (root / 'file').write_text('two\n')
    os.utime(root / 'file', (1, 1))
    return head


class Reads(ReviewCases, unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=PLACE)
        self.addCleanup(temp.cleanup)
        self.place = Path(temp.name).resolve()
        self.root = self.place / 'Project'
        self.root.mkdir()
        self.head = repository(self.root)
        self.mark = self.place / 'ran'
        self.notes = self.place / 'notes'
        self.notes.mkdir()
        self.note = self.notes / 'o-check'

    def plant(self, name='program', body=':'):
        path = self.place / name
        return str(script(path, 'echo ' + name + ' >> ' + shlex.quote(str(self.mark)) + '\n' + body))

    def config(self, key, value, root=None):
        git(root or self.root, 'config', key, value)

    def guarded(self, *args, refused=False, env=None):
        result = invoke(self.root, PROBE, *args, env=env, check=False)
        if self.mark.exists():
            self.fail(f"{args} ran {self.mark.read_text()}")
        self.assertEqual(result.returncode, 2 if refused else 0, (args, result.stderr))
        return result

    def control(self, *args, label='program'):
        self.mark.unlink(missing_ok=True)
        result = invoke(self.root, GIT, *args, check=False)
        self.assertTrue(self.mark.exists(), (label, args, result.stderr))
        self.assertIn(label, self.mark.read_text().splitlines())
        print('ran without guard:', label, *args, flush=True)
        self.mark.unlink()
        return result

    def test_monitor(self):
        self.config('core.fsmonitor', self.plant('monitor', 'echo token'))
        self.control('status', '--porcelain', label='monitor')
        self.guarded('status', '--porcelain')

    def test_hook(self):
        hooks = self.place / 'hooks'
        hooks.mkdir()
        self.config('core.hooksPath', str(hooks))
        (hooks / 'post-index-change').symlink_to(self.plant('hook'))
        file = self.root / 'file'
        file.write_text('one\n')
        os.utime(file, (1, 1))
        self.control('status', '--porcelain', label='hook')
        os.utime(file, (2, 2))
        self.guarded('status', '--porcelain')

    def test_filters(self):
        for driver in ['sample', 'a=b']:
            with self.subTest(driver=driver):
                (self.root / '.gitattributes').write_text(f'file filter={driver}\n')
                self.config(f'filter.{driver}.clean', self.plant('clean', 'cat'))
                self.config(f'filter.{driver}.required', 'true')
                self.control('status', '--porcelain', label='clean')
                self.guarded('status', '--porcelain')
                self.guarded('diff')
                self.config(f'filter.{driver}.process', self.plant('process', 'exit 1'))
                self.control('status', '--porcelain', label='process')
                self.guarded('status', '--porcelain')
                git(self.root, 'config', '--unset', f'filter.{driver}.process')
        self.config('filter.sample.smudge', self.plant('smudge', 'cat'))
        self.control('archive', '--format=tar', 'HEAD', label='smudge')
        self.assertTrue(self.guarded('archive', '--format=tar', 'HEAD').stdout)

    def test_closed_commands(self):
        self.config('filter.sample.clean', self.plant('clean', 'cat'))
        for args in [
            ['diff-files', '-p'], ['diff-index', '-p', 'HEAD'], ['ls-files', '-m'],
            ['describe', '--dirty', '--always'], ['hash-object', 'file'], ['blame', 'file'],
        ]:
            with self.subTest(args=args):
                self.control(*args, label='clean')
                self.guarded(*args, refused=True)
        self.config('filter.sample.smudge', self.plant('smudge', 'cat'))
        self.control('cat-file', '--filters', 'HEAD:file', label='smudge')
        self.guarded('cat-file', '--filters', 'HEAD:file', refused=True)
        for args in [['-c', 'x.y=1', 'status'], ['diff', '--ext-diff'], ['show', '--textconv'],
                     ['status', '--ignore-submodules=none'], ['log', '--output=side'],
                     ['rev-parse', '--parseopt'], ['worktree', 'prune'], ['config', 'x.y', '1']]:
            self.guarded(*args, refused=True)

    def test_textconv(self):
        self.config('diff.sample.textconv', self.plant('convert', 'cat "$1"'))
        for args in [['diff'], ['log', '-p'], ['show'], ['log', '-G', 'one'], ['log', '-L1,1:file'],
                     ['blame', 'file'], ['grep', '--textconv', 'one', 'HEAD'], ['cat-file', '--textconv', 'HEAD:file']]:
            with self.subTest(args=args):
                if OLD and args[-1] == '-L1,1:file':
                    print('skipped the control: this Git runs no textconv for', *args, flush=True)
                else:
                    self.control(*args, label='convert')
                self.guarded(*args, refused=args[0] not in ('diff', 'log', 'show') or len(args) > 1 and args[1] != '-p')

    def test_external_alias_signer(self):
        self.config('diff.external', self.plant('external'))
        self.config('alias.checkme', '!' + self.plant('alias'))
        self.config('gpg.program', self.plant('signer', 'exit 1'))
        for label, args in [('external', ['log', '-p', '--ext-diff']), ('alias', ['checkme']),
                            ('signer', ['log', '--format=%G?'])]:
            with self.subTest(label=label):
                self.control(*args, label=label)
                self.guarded(*args, refused=True)
        self.config('format.pretty', 'format:%G?')
        self.control('log', label='signer')
        self.guarded('log')
        self.guarded('show')

    def test_merge_driver(self):
        left = snapshot(self.root, 'left', self.head)
        right = snapshot(self.root, 'right', self.head)
        self.config('merge.sample.driver', self.plant('merge'))
        self.control('merge-tree', '--write-tree', left, right, label='merge')
        self.guarded('merge-tree', '--write-tree', left, right, refused=True)

    def test_submodule(self):
        sub = self.root / 'child'
        sub.mkdir()
        commit = repository(sub)
        (self.root / '.gitmodules').write_text('[submodule "child"]\npath = child\n')
        git(self.root, 'update-index', '--add', '--cacheinfo', '160000', commit, 'child')
        self.config('filter.sample.clean', self.plant('nested', 'cat'), sub)
        for args in [['status', '--porcelain'], ['diff']]:
            with self.subTest(args=args):
                self.control(*args, label='nested')
                self.guarded(*args)
        self.config('diff.sample.textconv', self.plant('nestedconv', 'cat "$1"'), sub)
        self.control('diff', '--submodule=diff', label='nestedconv')
        self.guarded('diff', '--submodule=diff', refused=True)
        self.config('diff.external', self.plant('nestedext'), sub)
        self.control('diff', '--submodule=diff', label='nestedext')
        self.guarded('diff', '--submodule=diff', refused=True)
        self.config('diff.submodule', 'diff')
        self.guarded('diff')

    def test_archive(self):
        for kind in ['tar.gz', 'madeup']:
            with self.subTest(kind=kind):
                self.config(f'tar.{kind}.command', self.plant('tar', 'cat'))
                self.control('archive', '--format=' + kind, 'HEAD', label='tar')
                self.guarded('archive', '--format=' + kind, 'HEAD', refused=True)
        self.config('tar.tar.command', self.plant('tar', 'cat'))
        self.guarded('archive', '--format=tar', 'HEAD')
        self.guarded('archive', '--format=tar', '--output=here', 'HEAD', refused=True)

    def test_allowed_queries(self):
        for args in [['ls-files', '-s', '-z'], ['ls-files', '-o', '--directory', '--exclude-standard', '-z'],
                     ['rev-parse', '--is-inside-work-tree', '--show-cdup', '--git-common-dir'],
                     ['worktree', 'list', '--porcelain', '-z'],
                     ['for-each-ref', '--format=%(objectname) %(refname:lstrip=2)', 'refs/heads'],
                     ['status', '--porcelain=v1', '-z', '--untracked-files=all', '--find-renames', '--ignore-submodules=dirty'],
                     ['log', '-z', '--max-count=5', '--encoding=UTF-8', '--format=%H%x00%P%x00%ct%x00%B', '--branches', '--'],
                     ['log', '-p', '-U0', '--no-ext-diff', '--no-textconv', '--no-color', '--format=%x00%H %ct', '--branches', '--', 'file'],
                     ['log', '--no-walk', '--ignore-missing', '--format=%H %P', self.head, '--']]:
            with self.subTest(args=args):
                self.assertEqual(self.guarded(*args).stdout, invoke(self.root, GIT, *args).stdout)
        self.guarded('config', '--list', '--show-origin', '--includes', '-z')


    def test_effective_settings_and_environment(self):
        self.config('extensions.worktreeConfig', 'true')
        git(self.root, 'config', '--worktree', 'include.path', '../more')
        (self.root / '.gitattributes').write_text('file filter=a=b\n')
        program = self.plant('included', 'cat')
        git(self.root, 'config', '-f', 'more', 'filter.a=b.clean', program)
        self.control('status', '--porcelain', label='included')
        self.config('hook.example.command', program)
        script(self.place / 'git', """case " $* " in
          *" -c "*) exit 92;;
          *" status "*) env | grep '^GIT_CONFIG_' > ../settings;;
        esac
        exec "$REAL_GIT" "$@"
        """)
        env = dict(os.environ, PATH=str(self.place) + os.pathsep + os.environ['PATH'], REAL_GIT=GIT,
                   GIT_DIR='wrong', GIT_CONFIG_COUNT='1', GIT_CONFIG_KEY_0='core.fsmonitor', GIT_CONFIG_VALUE_0=program)
        self.guarded('status', '--porcelain', env=env)
        rows = (self.place / 'settings').read_text().splitlines()
        values = dict(row.split('=', 1) for row in rows)
        pairs = {values[f'GIT_CONFIG_KEY_{i}']: values[f'GIT_CONFIG_VALUE_{i}']
                 for i in range(int(values['GIT_CONFIG_COUNT']))}
        for key, value in [('core.hooksPath', '/dev/null'), ('core.fsmonitor', 'false'),
                           ('filter.a=b.process', ''), ('filter.a=b.smudge', ''), ('filter.a=b.clean', ''),
                           ('filter.a=b.required', 'false'), ('hook.example.enabled', 'false')]:
            self.assertEqual(pairs.get(key), value, key)

    def test_note_location(self):
        for env, directory in [(dict(os.environ, XDG_CACHE_HOME=str(self.place)), self.place),
                               (os.environ, Path.home() / '.cache')]:
            self.assertEqual(os.path.normpath(self.guarded('notes', env=env).stdout), bytes(directory / 'harness-verify/runs'))

    def test_bad_settings(self):
        # Even a successful config process can report a partial read.
        for fail in ['exit 1', 'echo warning >&2; printf "smff.readguard\\n1\\000"', 'printf "incomplete"']:
            script(self.place / 'git', 'case " $* " in *" config "*) ' + fail + ';; *) touch ../ran;; esac')
            env = dict(os.environ, PATH=str(self.place) + os.pathsep + os.environ['PATH'])
            invoke(self.root, 'git', 'log', env=env)
            self.assertTrue(self.mark.exists())
            self.mark.unlink()
            for args in [['log'], ['status'], ['ls-files', '-s', '-z']]:
                with self.subTest(fail=fail, args=args):
                    self.assertIn(b'config', self.guarded(*args, env=env, refused=True).stderr)
        config = self.root / '.git/config'
        config.write_text('[broken')
        self.guarded('diff', refused=True)
        config.unlink()
        for kind in ['link', 'fifo']:
            if kind == 'link':
                config.symlink_to(self.place / 'missing')
            else:
                os.mkfifo(config)
            self.guarded('status', refused=True)
            config.unlink()

    def test_order_and_case(self):
        self.config('filter.sample.clean', self.plant('clean', 'cat'))
        self.control('diff', label='clean')
        alias = self.place / 'project'
        if not alias.exists():  # Also exercise a directory alias on case-sensitive disks.
            alias.symlink_to(self.root)
        self.assertTrue(alias.samefile(self.root))
        self.note.write_text(json.dumps(dict(folders=[str(alias)], runs=[])))
        for args in [['diff'], ['log'], ['archive', '--format=tar', 'HEAD']]:
            with self.subTest(args=args):
                why = self.guarded(*args, refused=True).stderr
                self.assertIn(b'filter.sample.clean', why)
                self.assertIn(b'when that order is over', why)
                self.assertNotIn(b'/clean', why)
        # A note for a different root cannot veto this read.
        self.note.write_text(json.dumps(dict(folders=[str(self.place)], runs=[])))
        self.guarded('status')

    def test_torn_notes_and_names(self):
        self.config('filter.sample.clean', self.plant('clean', 'cat'))
        self.control('status', label='clean')
        self.note.write_text('{"fol')
        warning = self.guarded('status', refused=True).stderr
        self.assertIn(b'o-check', warning)
        self.assertEqual(warning.count(b'o-check'), 1)
        approved = self.guarded('decide', 'status')
        self.assertEqual(approved.stderr, b'')
        self.assertTrue(approved.stdout)
        self.assertIn('o-check', (self.place / 'decision').read_text())
        self.guarded('status', refused=True)
        other = self.notes / 'o-other'
        other.write_text(json.dumps(dict(folders=[str(self.root)], runs=[])))
        self.assertIn(b'o-other', self.guarded('decide', 'status', refused=True).stderr)
        other.unlink()
        self.note.write_text(json.dumps(dict(folders=[str(self.root)], runs=[])))
        name = 'o-\u3164\u2800\u180e\ufe0f'
        self.note.rename(self.notes / name)
        reason = self.guarded('status', refused=True).stderr
        for code in [b'3164', b'2800', b'180E', b'FE0F']:
            self.assertIn(b'<U+' + code + b'>', reason)
        self.assertIn(b'when that order is over', reason)

    def test_links_and_fifos(self):
        outside = self.place / 'outside'
        outside.write_text('outside')
        for path in [self.note, self.root / 'file', self.root / '.git/commondir']:
            path.unlink(missing_ok=True)
            for kind in ['link', 'fifo']:
                with self.subTest(path=path, kind=kind):
                    if kind == 'link':
                        path.symlink_to(outside)
                    else:
                        os.mkfifo(path)
                    try:
                        if path.name == 'file':
                            self.guarded('read', 'file', refused=True)
                        else:
                            self.guarded('status', refused=True)
                    finally:
                        path.unlink()

    def test_parent_swap(self):
        outside = self.place / 'outside'
        outside.mkdir()
        (outside / 'file').write_bytes(b'outside')
        (self.root / 'in').mkdir()
        (self.root / 'in/file').write_bytes(b'inside')
        self.assertEqual(self.guarded('read', 'in/file').stdout, b'inside')
        (self.root / 'link').symlink_to(outside)
        swap = script(self.place / 'swap', '''mv in saved && mv link in
cat in/file > ../control
mv in link && mv saved in''')
        invoke(self.root, swap)
        self.assertEqual((self.place / 'control').read_bytes(), b'outside')
        with group([sys.executable, '-c', '''
import os
while True:
    os.rename("in", "saved")
    os.rename("link", "in")
    os.rename("in", "link")
    os.rename("saved", "in")
'''], cwd=self.root) as writer:
            self.assertEqual(self.guarded('swap', 'in/file').stdout, b'')
            self.assertIsNone(writer.poll(), 'the folder was being swapped to the end')

    def test_worktree(self):
        outside = self.place / 'other'
        outside.mkdir()
        (outside / 'file').write_bytes(b'outside')
        self.config('core.worktree', '../../other')
        self.config('diff.external', self.plant('external', 'cat "$5"'))
        self.assertIn(b'outside', self.control('diff', label='external').stdout)
        self.guarded('diff', refused=True)
        self.config('core.worktree', '..')
        self.guarded('diff')

    def test_process_stop(self):
        # A caller that dies without forwarding cancellation leaves the child running.
        import signal
        for forward in [False, True]:
            script(self.root / 'child', 'echo ready > ready\nsleep 0.4\necho orphan > ../ran')
            with group([PROBE, 'child', 'wait'], cwd=self.root, stdin=subprocess.PIPE,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE) as child:
                for _ in range(200):
                    if (self.root / 'ready').exists():
                        break
                    time.sleep(.01)
                (self.root / 'ready').unlink()
                if forward:
                    child.communicate(b'stop\n', timeout=3)
                else:
                    os.killpg(child.pid, signal.SIGINT)
                    child.communicate(timeout=3)
                time.sleep(.6)
                self.assertEqual(self.mark.exists(), not forward)
                self.mark.unlink(missing_ok=True)

    def test_closed_pipes(self):
        script(self.root / 'child', '(sleep .3; echo survivor > ../ran) </dev/null >/dev/null 2>&1 &')
        invoke(self.root, './child')
        time.sleep(.6)
        self.assertTrue(self.mark.exists())
        self.mark.unlink()
        self.guarded('child', 'exit')
        time.sleep(.6)
        self.assertFalse(self.mark.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
