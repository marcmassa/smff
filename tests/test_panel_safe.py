"""Looking at a project changes nothing and runs nothing of it, and a project that is broken or hostile is shown with what
could not be read, never hiding the others (.agents/lib/panel_read.py)."""
import json
import os
import stat
import threading
import time
import tracemalloc
from unittest import main, mock

from panel_support import PanelTest, feature, panel_git, panel_read, picture

import panel_features  # noqa: E402

TRAP = '#!/bin/sh\necho "$0 $*" >> {}\nexit 1\n'
SIGNER = '#!/bin/sh\necho "[GNUPG:] SIG_CREATED D 1 8 00 1 X" >&2\nprintf -- "-----BEGIN PGP SIGNATURE-----\\nx\\n-----END PGP SIGNATURE-----\\n"\n'
HOOKS = ('pre-commit', 'post-commit', 'post-checkout', 'post-index-change', 'reference-transaction', 'fsmonitor-watchman',
         'pre-auto-gc', 'post-rewrite', 'push-to-checkout', 'sendemail-validate')


class NothingChangesTests(PanelTest):
    def trap(self, name):
        path = self.write('traps/' + name, TRAP.format(self.root / 'ran'), self.root)
        path.chmod(0o755)
        return path

    def test_r4_reading_changes_no_file_of_the_project_and_runs_none_of_its_programs(self):
        self.features(feature(1, 'login', 'in_progress', spec_approval={'spec_digest': 'a' * 64}))
        self.spec('F-1-login', 'x  ')
        self.write('.gitattributes', 'feature_list.json diff=trap\n')
        self.start()
        signer = self.write('signer', SIGNER, self.root)
        signer.chmod(0o755)
        self.git('-c', 'gpg.program=' + str(signer), 'commit', '-q', '-S', '--allow-empty', '-m', 'signed')
        work = self.worktree('work', 'feat/login')
        self.write('loose.txt', 'not committed', work)
        self.write('feature_list.json', '{"features": []}', work)
        self.write('README.md', 'changed after the index, so that git has to look at it')
        for name in HOOKS:
            self.trap('hooks/' + name)
            (self.project / '.git/hooks' / name).symlink_to(self.root / 'traps/hooks' / name)
        for key, value in (('core.fsmonitor', self.trap('monitor')), ('core.hooksPath', self.root / 'traps/hooks'),
                           ('diff.external', self.trap('diff')), ('diff.trap.textconv', self.trap('textconv')),
                           ('gpg.program', self.trap('gpg')), ('log.showSignature', 'true'), ('core.pager', self.trap('pager')),
                           ('core.alternateRefsCommand', self.trap('refs')), ('core.sshCommand', self.trap('ssh')),
                           ('hook.trap.command', self.trap('configured')), ('hook.trap.event', 'post-index-change'),
                           ('core.untrackedCache', 'true'), ('index.skipHash', 'false')):
            self.git('config', key, value)
        before, cache = picture(self.root), self.root / 'cache'
        raw = self.read()
        panel_read.look(raw)
        panel_read.stamp(self.project)
        panel_read.stamp(work)
        self.read(work)
        self.assertEqual((raw['problems'], [w['uncommitted'] for w in raw['worktrees']]), ([], [1, 2]))
        self.assertEqual(self.one(raw, 'F-1')['approval']['commit'], self.git('rev-list', '--max-parents=0', 'HEAD'))
        self.assertFalse((self.root / 'ran').exists(), (self.root / 'ran').read_text() if (self.root / 'ran').exists() else '')
        self.assertFalse(cache.exists(), 'not even the place of the verifications is made')
        after = picture(self.root)
        self.assertEqual([name for name in set(before) | set(after) if before.get(name) != after.get(name)], [])

    def test_r4_a_range_of_requirements_without_end_takes_no_memory(self):
        self.features(feature(1, 'store', 'in_progress'))
        self.spec('F-1-store')
        self.write('progress/impl_store.md', '- R1–R3000000 → `tests/test_a.py`\n')
        tracemalloc.start()
        self.addCleanup(tracemalloc.stop)
        self.assertEqual(self.one(self.read(), 'F-1')['tested'], [1, 2])
        self.assertLess(tracemalloc.get_traced_memory()[1], 120000000)

    def test_r4_digits_of_other_alphabets_do_not_hold_the_reader(self):
        names = panel_features.Names([dict(feature(number, 'x'), id='1' + letter, key='1' + letter, name='n' + letter)
                                      for number, letter in enumerate('abcdefghijklmnopqrst')])
        began = time.monotonic()
        for _ in range(30):
            self.assertEqual(names.text('٣' * 1000 + ' 1b'), ['1b'])
        self.assertLess(time.monotonic() - began, 0.5)

    def test_r4_a_pipe_in_the_place_of_a_file_of_git_is_not_waited_for(self):
        self.features(feature(1, 'login'))
        self.start()
        (self.worktree('work', 'feat/login') / '.git').unlink()
        os.mkfifo(str(self.root / 'work/.git'))
        found = []
        reader = threading.Thread(target=lambda: found.append(self.read()), daemon=True)
        reader.start()
        reader.join(15)
        self.assertFalse(reader.is_alive(), 'it waits for somebody to write in the pipe')
        self.assertIn('F-1', [one['key'] for one in found[0]['features']])
        self.assertIn('its .git is not a file of git', [problem['why'] for problem in found[0]['problems']])
        os.mkfifo(str(self.root / 'shallow'))
        self.assertEqual(panel_git._shallow(self.root), set())

    def test_r4_a_folder_that_is_itself_a_repository_without_a_tree_gives_git_no_settings(self):
        bare = self.root / 'bare'
        self.git('init', '-q', '--bare', bare, folder=self.root)
        with self.assertRaises(ValueError):
            panel_git.run(bare, 'rev-parse', '--git-dir')

    def test_r4_a_split_index_is_not_read_because_git_would_touch_it(self):
        self.features(feature(1, 'login'))
        self.start()
        self.git('update-index', '--split-index')
        self.write('new.txt', 'x')
        self.git('add', 'new.txt')
        before = picture(self.project)
        time.sleep(1.1)
        raw = self.read()
        self.assertEqual((raw['worktrees'][0]['uncommitted'], self.codes(raw), len(raw['features'])), (None, ['changes'], 1))
        self.assertEqual(picture(self.project), before)

    def test_r4_a_missing_object_is_never_fetched(self):
        origin = self.project
        self.features(feature(1, 'login', spec_approval={'spec_digest': 'a' * 64}))
        self.start()
        self.features(feature(1, 'login', 'done', spec_approval={'spec_digest': 'a' * 64}))
        self.commit('more')
        self.git('config', 'uploadpack.allowFilter', 'true')
        self.project = self.root / 'partial'
        self.git('clone', '-q', '--filter=blob:none', 'file://' + str(origin), self.project, folder=self.root)
        before = picture(self.project)
        raw = self.read()
        self.assertEqual((len(raw['commits']), self.one(raw, 'F-1')['status'], self.codes(raw)), (2, 'done', ['approvals']))
        self.assertEqual(picture(self.project), before)


class HostileTests(PanelTest):
    def test_r4_what_cannot_be_read_is_said_and_the_rest_is_shown(self):
        odd = 'ñ‮x\nb'
        items = [feature(1, 'login', 'in_progress', title='A‮B\x00C\ud800' + 'x' * 900), {'id': odd, 'name': 'odd', 'status': ['x']},
                 {'id': 'F-2', 'name': 'big', 'sdd': False, 'spec_approval': {'spec_digest': 5, 'reviewer': {'a': 1}}}, 'text', None,
                 {'id': 2 ** 80, 'name': None}, {'id': float('nan'), 'name': 'nan'}]
        self.write('feature_list.json', json.dumps({'features': items}))
        self.write('specs/F-1-login/tasks.md', '- [x] **T1** ' + ' ' * 100000 + 'x\n' + ''.join(
            '- [ ] **T{}** {}\n'.format(number, 'run ' * 100) for number in range(2, 2002)))
        os.symlink('/etc/passwd', str(self.project / 'specs/F-1-login/requirements.md'))
        self.write('specs/F-2-big/tasks.md', 'x' * 1000001)
        os.mkfifo(str(self.project / 'specs/F-2-big/requirements.md'))
        self.write('progress/impl_big.md', 'x')
        os.mkfifo(str(self.project / '.agents/pipe'))
        self.start()
        self.git('checkout', '-q', '-b', 'feat/‮login-ñ')
        self.commit('a message with \x1b[31m colour and bytes \udcff of no text')
        started = time.monotonic()
        raw = self.read()
        self.assertLess(time.monotonic() - started, 10)
        self.assertEqual([(f['key'], f['status'], f['sdd'], (f['title'] or '')[:7]) for f in raw['features']],
                         [('F-1', 'in_progress', True, 'A B C x'), ('ñ x b', None, True, ''), ('F-2', None, False, ''),
                          ('nan', None, True, '')], 'a number too large to be an identifier is left out')
        self.assertEqual(len(raw['features'][0]['title']), 300)
        self.assertEqual(self.one(raw, 'F-1')['phases'][0]['tasks'], 2001)
        self.assertEqual(self.one(raw, 'F-2')['approval'], {'by': None, 'reference': None, 'commit': None, 'at': None})
        self.assertEqual(sorted((p['code'], p['where'].rsplit('/', 1)[-1], p['why']) for p in raw['problems']), [
            ('left', 'feature_list.json', '3 entries were left out: without an identifier or a name, repeated, or over 5000'),
            ('spec', 'requirements.md', 'it is a link that leaves the project'), ('spec', 'requirements.md', 'it is not a file'),
            ('spec', 'tasks.md', 'it is larger than 1 MB')])
        self.assertEqual([(b['name'], b['feature']) for b in raw['branches']], [('main', None), ('feat/ login-ñ', None)])
        self.assertEqual(raw['commits'][0]['text'][:34], 'a message with  [31m colour and by')

    def test_r4_a_list_of_another_shape_or_too_large_says_so(self):
        self.manifest(self.project)
        for content, why in ((b'[{"id": "F-1"}]', 'it has no list of features'), (b'{"features": {"F-1": {}}}', 'it has no list of features'),
                             (b'{"features": [' + b'[' * 200000, 'it is not valid JSON'), (b'\xff\xfe{', 'it is not valid JSON'),
                             (b' ' * 8000001, 'it is larger than 8 MB')):
            self.write('feature_list.json', content)
            raw = self.read()
            self.assertEqual((raw['features'], raw['problems']), ([], [{'code': 'features', 'where': str(self.project / 'feature_list.json'),
                                                                         'why': why}]))
        self.write('feature_list.json', json.dumps({'features': [feature(number, 'n{}'.format(number)) for number in range(6000)]}))
        for number in range(5001):
            (self.project / 'specs' / 'F-{}-n{}'.format(number, number)).mkdir(parents=True)
        raw = self.read()
        self.assertEqual((len(raw['features']), [f['spec'] for f in raw['features']][:1]), (5000, [None]))
        self.assertEqual([(p['code'], p['why'][:30]) for p in raw['problems']],
                         [('left', '1000 entries were left out: wi'), ('spec', 'it has more than 5000 entries')])

    def test_r4_a_project_that_is_gone_unreadable_or_not_smff_is_shown_with_its_reason(self):
        (self.project / '.agents/agentic.json').unlink()
        self.write('.git', 'gitdir: /nowhere\n')
        self.features(feature(1, 'login'))
        raw = self.read()
        self.assertEqual([(f['key'], raw['git']) for f in raw['features']], [('F-1', None)])
        self.assertEqual(self.codes(raw), ['manifest', 'git'])
        gone = self.root / 'gone'
        self.assertEqual(self.codes(self.read(gone)), ['absent'])
        self.assertIsInstance(panel_read.stamp(gone), tuple)
        self.write('.git', '')
        (self.project / '.git').unlink()
        self.manifest(self.project)
        (self.project / 'feature_list.json').chmod(0)
        self.addCleanup((self.project / 'feature_list.json').chmod, stat.S_IRUSR | stat.S_IWUSR)
        raw = self.read()
        self.assertEqual([(p['code'], p['why']) for p in raw['problems']], [('features', 'Permission denied')])
        self.assertEqual(raw['worktrees'][0]['features'], None)

    def test_r4_a_git_that_hangs_or_says_too_much_is_cut(self):
        self.features(feature(1, 'login'))
        self.start()
        slow = self.write('slow/git', '#!/bin/sh\nexec sleep 60\n', self.root)  # the real one can end before any limit
        slow.chmod(0o755)
        with mock.patch.object(panel_git, 'SECONDS', 0.1), mock.patch.dict(os.environ, PATH=str(slow.parent) + os.pathsep + os.environ['PATH']):
            raw = self.read()
        self.assertEqual((len(raw['features']), raw['retry'], self.codes(raw)), (1, True, ['git']))
        self.assertIn('took more than', raw['problems'][0]['why'])
        with mock.patch.object(panel_git, 'LARGEST', 10):
            raw = self.read()
        self.assertEqual((raw['git'], raw['retry'], self.codes(raw)), (None, False, ['git']))

    def test_r4_odd_paths_and_names_of_worktrees(self):
        self.features(feature(1, 'login'))
        self.start()
        path = self.worktree('a ‮\nb', 'feat/login')
        self.features(feature(1, 'login', 'in_progress'), folder=path)
        raw = self.read()
        self.assertEqual([(w['name'], w['branch']) for w in raw['worktrees']], [('project', 'main'), ('a   b', 'feat/login')])
        self.assertEqual((self.one(raw, 'F-1')['worktree'], self.one(raw, 'F-1')['status']), (str(path), 'in_progress'))


if __name__ == '__main__':
    main()
