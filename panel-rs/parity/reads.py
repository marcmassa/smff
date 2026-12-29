"""Parity of the embedded page and read operations without a listening socket.

    cargo build --offline --locked --features probe --example probe
    python3 -B parity/reads.py
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import unicodedata
from unittest.mock import patch
from zlib import crc32

HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / '.agents/lib'))
sys.path.insert(0, str(ROOT / 'tests'))

import git_state  # noqa: E402
import panel  # noqa: E402
import panel_actions  # noqa: E402
import panel_files  # noqa: E402
import panel_measures  # noqa: E402
import panel_read  # noqa: E402
from test_panel_look import PROGRAMS  # noqa: E402


def probe(ask, **args):
    result = subprocess.run([HERE / 'target/debug/examples/probe'], input=json.dumps(dict(ask=ask, **args)),
                            text=True, capture_output=True, timeout=60)
    if result.returncode:
        raise AssertionError(result.stderr)
    return json.loads(result.stdout)


def pages(names):
    files = panel.served(names)
    from assets import with_notice

    def digest(address, contents):
        if address == '/':
            contents = panel.whole(contents, files)
        elif address in ('/app.js', '/text-act.js'):
            contents = with_notice(contents, address)
        return hashlib.sha256(contents).hexdigest()

    return {address: [kind, digest(address, path.read_bytes())] for address, (path, kind) in files.items()}


class NameTests(unittest.TestCase):
    def test_names_and_command_words(self):
        def flag(name):
            return '🏴' + ''.join(chr(0xe0000 + ord(c)) for c in name) + '\U000e007f'

        words = ['', "a'b", 'no$space', 'a:1,=+/._@%-', 'é', 'a\u0301', "a'\\\nñ\udcff", '\ud800',
                 '⚙️ 👩‍💻 1️⃣ 🏳️‍🌈', '*️⃣#️⃣', 'a\ufe0fb\u202ec\u200b\U000e0041', 'a\u00a0b\u202f',
                 '👩‍💻‍👩‍x', '\ufe0f\u200d', '☀️️', '1\u20e3', panel_files.BLANK,
                 *(flag(name) for name in ('gbeng', 'gbsct', 'gbwls', 'gbxyz', 'gbengx')),
                 ''.join(map(chr, range(256))), '\u034f\u17b4\u180e\U0001bca0\U0001d173\U000e0080\U000e0fff']
        # Both ends of every Unicode category, including printable marks and unassigned characters.
        last = ''
        for i in range(0x110000):
            category = unicodedata.category(chr(i))
            if category != last:
                words.extend((chr(max(0, i - 1)), chr(i)))
                last = category
        answers = probe('names', words=words)
        self.assertEqual(len(answers), len(words))
        older = unicodedata.unidata_version != '17.0.0'  # of the tables of the program
        for word, answer in zip(words, answers):
            if older and any(unicodedata.category(one) == 'Cn' for one in word):
                continue  # this Python may not know a character that has been given since
            try:
                shown = panel_actions.shown(word)
            except UnicodeEncodeError:
                shown = None
            self.assertEqual(answer, [panel_files.visible(word), panel_files.visible(word, True),
                                      panel_files.readable(word), panel_files.unseen(word), shown], ascii(word))


class PageTests(unittest.TestCase):
    def test_core(self):
        self.assertEqual(probe('pages', home=None), pages([]))

    def test_installed(self):
        self.assertEqual(probe('pages', home=str(ROOT)), pages(panel.PLUGGED))

    def test_partial_linked_and_damaged(self):
        with tempfile.TemporaryDirectory(dir=HERE / 'target') as temp:
            root = Path(temp)
            catalogue = '.agents/schemas/modules.json'
            for name in [catalogue, *panel.optional.catalogue()['measures']['paths']]:
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / name, root / name)
            folder = root / '.agents/measures'
            (folder / '.hidden.js').write_text('hidden')
            (folder / 'extra.js').symlink_to('measures.js')
            self.assertEqual(probe('pages', home=temp), pages(['measures']))
            folder.rename(root / 'away')
            folder.symlink_to(root / 'away')
            self.assertEqual(probe('pages', home=temp), pages([]))
            folder.unlink()
            (root / 'away').rename(folder)
            css = folder / 'chart.css'
            css.unlink()
            self.assertEqual(probe('pages', home=temp), pages([]))
            shutil.copyfile(ROOT / '.agents/measures/chart.css', css)
            (root / '.agents/lib/panel_measures.py').write_text('DATA = 7')
            self.assertEqual(probe('pages', home=temp), pages([]))


class Fixture(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=HERE / 'target')
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        env = patch.dict(os.environ, HOME=str(self.home), XDG_CONFIG_HOME=str(self.home / 'config'),
                         XDG_CACHE_HOME=str(self.home / 'cache'))
        env.start()
        self.addCleanup(env.stop)
        self.root = self.home / 'shop'
        self.root.mkdir()
        self.git('init', '-q', '-b', 'main')

    def git(self, *args):
        env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
        return subprocess.run(['git', *args], cwd=self.root, env=env, check=True, capture_output=True).stdout.strip()



class ProjectTests(Fixture):
    def test_marks_and_routes(self):
        root = str(self.root)
        log = self.root / '.git/smff'
        log.mkdir()
        runs = [dict(v=1, at=f'2025-12-21T12:0{i}:00Z', event='tests finished', agent='x', suite='unit',
                     tests=2, failed=1, seconds=4, failures=[test]) for i, test in enumerate(['old', 'café'])]
        (log / 'tests.jsonl').write_text(''.join(json.dumps(run) + '\n' for run in runs))
        measured = panel_measures.of(root, panel_read.read(root))
        self.assertEqual(measured['failing'], [{'suite': 'unit', 'test': 'café'}])
        mark = crc32(json.dumps(measured).encode())
        for home in (str(ROOT), None):
            with self.subTest(home=home):
                found = probe('answers', root=root, home=home, paths=['/data', '/reports', '/measures'])
                [project] = json.loads(found['/data'])['projects']
                self.assertEqual(project.get('marks'), {'measures': mark} if home else {})
                self.assertNotIn('measured', project)
                self.assertNotIn('/reports', found)
                if home:
                    self.assertEqual(found['/measures'], json.dumps({'projects': [measured]}))
                else:
                    self.assertNotIn('/measures', found)

    def test_program_settings(self):
        names = ['.'.join(section.replace('"', '').split() + [word]).lower() for section, word in PROGRAMS]
        names += ['pager.', 'pagers.log', 'custom.clean', 'custom.cleaned', 'core.fsMonitor', 'core.clean.x',
                  'url.ext::', 'url.ext::x.insteadof', 'ext::', 'remote.x.url', 'includeif..path', 'include.x.path',
                  'mergetool.a.b.path', 'difftool.x.path', 'tool.a.path', 'protocol.allow', 'protocol.x.allow',
                  'protocol..allow', 'alias.', 'submodule..update', 'submodule.x.update', 'x.command', '.program']
        settings = [key + '\n' + value for key in names for value in ('', 'x', '!x\ny', 'ext::a\nb', ' ext::x', 'x\n!y')]
        self.assertEqual(probe('programs', settings=settings),
                         [s for s in settings if git_state.RUNS.fullmatch(s)])

    def test_git_runs(self):
        self.git('config', 'extensions.worktreeConfig', 'true')
        self.git('config', '--worktree', 'filter.mine.smudge', 'cat')
        self.git('config', 'include.path', '../more')
        (self.root / 'more').write_bytes(b'[filter "x"]\nclean = cat\nclean = cat\n[core]\neditor\npager = bad\xff\n')
        self.git('config', 'alias.multiline', '!echo one\necho two')
        self.git('config', 'alias.quiet', 'status')
        trace = self.home / 'trace'
        other = self.home / 'other'
        self.git('init', '-q', '-b', 'main', str(other))
        (other / '.git/config').write_text('[credential]\nhelper = !echo more\n')
        roots = [str(self.root), str(self.root), str(other)]
        with patch.dict(os.environ, GIT_TRACE=str(trace), GIT_CONFIG_COUNT='1', GIT_CONFIG_KEY_0='core.pager',
                        GIT_CONFIG_VALUE_0='injected', GIT_DIR=str(self.home / 'wrong')):
            got = probe('runs', roots=roots)
            self.assertCountEqual(got, git_state.runs(*roots))
        self.assertFalse(trace.exists())
        self.assertEqual(got.count('filter.x.clean\ncat'), 2)
        self.assertIn('filter.mine.smudge\ncat', got)
        self.assertIn('core.editor', got)
        self.assertIn('core.pager\nbad\udcff', got)

    def test_config_error_refuses_the_whole_read(self):
        other = self.home / 'other'
        self.git('init', '-q', '-b', 'main', str(other))
        (other / '.git/config').write_text('[core]\neditor = cat\n')
        (self.root / '.git/config').write_text('[core]\neditor = cat\n[broken\n')
        with self.assertRaisesRegex(AssertionError, 'git config'):
            probe('runs', roots=[str(other), str(self.root)])
        # A nonzero exit is still a failure after Git printed complete records.
        git = self.home / 'git'
        git.write_text("#!/bin/sh\nprintf 'core.editor\\ncat\\000'\nexit 1\n")
        git.chmod(0o700)
        with patch.dict(os.environ, PATH=str(self.home)), self.assertRaisesRegex(AssertionError, 'git config'):
            probe('runs', roots=[str(self.root)])

    def test_creation_blocks_status_on_read_and_refresh(self):
        record = self.root / '.git/smff/create.json'
        record.parent.mkdir()
        (self.root / 'feature_list.json').write_text('{"features":[]}')
        root = str(self.root)
        before = probe('read', root=root)
        self.assertTrue(before['worktrees'][0]['listed'])
        for text in ('{}', '{"own":true}', '{broken', '[]', '{"over":true}', None):
            with self.subTest(record=text):
                if text is None:
                    record.unlink()
                else:
                    record.write_text(text)
                expected = panel_read.read(root)['worktrees']
                self.assertEqual(probe('read', root=root)['worktrees'], expected)
                self.assertEqual(probe('look', raw=before)['worktrees'], expected)
        record.write_text('{"own":true}')
        # Model the first commit in the cached snapshot without making one.
        before['worktrees'][0]['head'] = 'a' * 40
        self.assertTrue(probe('look', raw=before)['worktrees'][0]['listed'])

    def test_creation_record_boundaries(self):
        root = str(self.root)
        log = self.root / '.git/smff'
        log.mkdir()
        record = log / 'create.json'
        (self.home / 'outside').write_text('{"over":true}')
        record.symlink_to(self.home / 'outside')
        self.assertIsNone(probe('read', root=root)['worktrees'][0]['uncommitted'])
        record.unlink()
        os.mkfifo(record)
        self.assertIsNone(probe('read', root=root)['worktrees'][0]['uncommitted'])
        record.unlink()
        log.rmdir()
        log.write_text('no log folder')
        self.assertEqual(probe('read', root=root)['worktrees'], panel_read.read(root)['worktrees'])

    def test_creation_skips_the_filter(self):
        record = self.root / '.git/smff/create.json'
        record.parent.mkdir()
        record.write_text('{}')
        (self.root / 'file').write_text('first')
        self.git('add', 'file')
        (self.root / '.gitattributes').write_text('file filter=example\n')
        (self.root / 'file').write_text('other')
        os.utime(self.root / 'file', (1, 1))
        self.git('config', 'filter.example.clean', 'touch ran && cat')
        # Filters are now disabled for all reads. Check that creation skips status itself.
        trace = self.home / 'calls'
        wrapper = self.home / 'git'
        wrapper.write_text('#!/bin/sh\necho "$*" >> "$HOME/calls"\nexec "$REAL_GIT" "$@"\n')
        wrapper.chmod(0o700)
        with patch.dict(os.environ, PATH=str(self.home) + os.pathsep + os.environ['PATH'], REAL_GIT=shutil.which('git')):
            raw = probe('read', root=str(self.root))
            probe('look', raw=raw)
        self.assertNotIn(' status ', trace.read_text())
        self.assertFalse((self.root / 'ran').exists())
        self.assertIsNone(raw['worktrees'][0]['uncommitted'])
        self.git('status', '--porcelain')
        self.assertTrue((self.root / 'ran').exists(), 'the filter must fire on an unguarded status')


if __name__ == '__main__':
    unittest.main()
