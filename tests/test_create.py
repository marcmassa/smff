"""The folder of a new project (.agents/lib/create.py): where it can be, that it is there whole or not at all, and what is said before."""
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from unittest import main, mock, skipUnless

from create_support import LIB, ROOT, WORDS, CreateTest, write

import create  # noqa: E402
import create_files  # noqa: E402
import optional  # noqa: E402
import panel_look  # noqa: E402

LIMIT = 75000  # bytes of the module: Q1 of its requirements


class PlaceTests(CreateTest):
    def refused(self, folder, why, words=WORDS):
        """Both commands refuse it for that reason, and nothing is written."""
        before = self.tree(self.root)
        self.assertEqual(self.look(folder)['why'], why, folder)
        said = self.create('--folder={}'.format(folder), text=words, code=2)
        self.assertTrue(said.startswith('create: {}: '.format(why)), said)
        self.assertEqual((self.tree(self.root), self.listed()), (before, []), folder)

    def test_r1_from_a_name_and_a_few_words_to_a_project_in_the_list(self):
        folder = self.code / 'tools'
        self.assertEqual(self.look(folder), {'folder': str(folder), 'why': None, 'warn': None, 'left': []})
        self.assertFalse(folder.exists())
        self.assertEqual(self.create('--folder={}'.format(folder), text=WORDS), {'root': str(folder)})
        self.assertEqual((os.listdir(self.code), self.listed()), (['tools'], [str(folder)]))
        self.assertEqual(json.loads((folder / '.agents/agentic.json').read_text())['modules'], ['factory', 'insight'])
        self.assertTrue((folder / '.git/HEAD').is_file())
        record = self.record(folder)
        self.assertEqual((record['words'], record['git']), (WORDS, []))
        self.assertEqual(set(record['files']), {name for name, said in self.tree(folder).items() if said != 'folder' and not name.startswith('.git/')})
        self.assertTrue(record['files']['check.sh'].endswith(' x'))
        self.assertNotIn(' ', record['files']['AGENTS.md'])

    def test_r13_it_commits_nothing_and_has_no_remote(self):
        folder = self.make()
        for words in (('rev-parse', '--verify', '-q', 'HEAD'), ('remote', 'get-url', 'origin')):
            self.assertNotEqual(self.command('git', '-C', folder, *words, ok=False).returncode, 0)
        self.assertEqual(self.command('git', '-C', folder, 'remote').stdout, '')

    def test_r2_a_place_that_is_taken(self):
        write(self.code, 'full/mine.txt', 'mine')
        write(self.code, 'file', 'mine')
        (self.code / 'empty').mkdir()
        (self.code / 'link').symlink_to(self.code / 'empty')
        (self.code / 'broken').symlink_to(self.code / 'nothing')
        for name in ('full', 'file', 'link', 'broken'):
            self.refused(self.code / name, 'taken')

    def test_r2_inside_a_repository_a_project_or_smff(self):
        (self.code / 'repository/.git').mkdir(parents=True)
        (self.code / 'repository/deep').mkdir()
        write(self.code, 'worktree/.git', 'gitdir: /elsewhere')
        write(self.code, 'project/.agents/agentic.json', '{}')
        self.command('git', 'init', '-q', '--bare', self.code / 'bare')
        for name in ('repository', 'repository/deep', 'worktree', 'project', 'bare'):
            self.refused(self.code / name / 'tools', 'inside')
        self.assertEqual(self.look(ROOT / 'docs/tools')['why'], 'inside')

    def test_r2_the_folder_that_would_hold_it(self):
        write(self.code, 'file', 'mine')
        shut = self.code / 'shut'
        shut.mkdir()
        shut.chmod(0o500)
        self.addCleanup(shut.chmod, 0o700)
        self.refused(self.code / 'no/tools', 'gone')
        self.refused(self.code / 'file/tools', 'gone')
        self.refused(shut / 'tools', 'closed')

    def test_r2_a_path_that_is_not_whole(self):
        for text, why in (('tools', 'relative'), ('./tools', 'relative'), ('', 'empty'), ('C:\\code\\tools', 'windows'), ('~other/tools', 'relative')):
            self.refused(text, why)

    def test_r2_a_name_that_does_not_serve(self):
        for name in ('.tools', '-tools', '~tools', 'tools.', 'tools ', 'a\\b', 'a:b', 'a*b', 'a?b', 'a"b', 'a<b', 'a>b', 'a|b', 'a\nb', 'a\tb', 'a\x7fb', 'a\u202eb',
                     'a\u2028b', 'nul', 'COM1', 'Aux.txt', 'com¹', 'x' * 101, 'é' * 51, '..'):
            self.refused('{}/{}'.format(self.code, name), 'name')

    def test_r2_a_full_disk(self):
        with mock.patch.object(create_files.shutil, 'disk_usage', return_value=mock.Mock(free=49 * 1000 * 1000)):
            self.assertEqual(create_files.asked(str(self.code / 'tools'))['why'], 'full')
        self.assertIsNone(create_files.asked(str(self.code / 'tools'))['why'])

    def test_r2_out_of_the_copy_of_smff(self):
        with mock.patch.object(panel_look, 'HERE', self.root):
            self.assertEqual(create_files.asked(str(self.code / 'tools'))['why'], 'source')

    def test_r2_every_reason_says_what_to_do(self):
        for word in ('source', 'name', 'gone', 'closed', 'inside', 'begun', 'taken', 'full', 'empty', 'text', 'relative', 'windows'):
            self.assertGreater(len(create.WHY[word]), 15, word)

    def test_r1_the_words_are_a_text_and_not_too_long(self):
        for words in ('', ' \n', b'\xff', b'a\0b', 'x' * 40001):
            self.assertIn('create: words: ', self.create('--folder={}'.format(self.code / 'tools'), text=words, code=2))
        self.assertEqual(os.listdir(self.code), [])

    def test_r1_quotes_dollars_spaces_accents_and_an_empty_folder_serve(self):
        name = 'Fleca $HOME l\'àvia `x` "'.rstrip('"') + '%s {a}'
        holder = self.code / 'my "code" $(x)'
        (holder / name).mkdir(parents=True)
        self.assertEqual(self.look(holder / name), {'folder': str(holder / name), 'why': None, 'warn': None, 'left': []})
        self.create('--folder={}'.format(holder / name), text=WORDS)
        self.assertTrue((holder / name / '.agents/agentic.json').is_file())
        self.assertEqual((os.listdir(holder), self.listed()), ([name], [str(holder / name)]))

    def test_r1_from_the_bootstrap_with_a_link_in_the_way(self):
        (self.root / 'short').symlink_to(self.code)
        done = subprocess.run(['bash', str(ROOT / '.agents/bootstrap.sh'), 'create', '--folder={}'.format(self.root / 'short/tools')], input=WORDS, text=True,
                              env=self.env, cwd=str(self.root), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual((done.returncode, json.loads(done.stdout)), (0, {'root': str(self.code / 'tools')}), done.stderr)


class WarnTests(CreateTest):
    def test_r4_a_network_disk_is_said(self):
        for body, warn in (('echo header; echo disk', None), ('echo header', 'network'), ('exit 1', 'network')):
            self.program('df', body)
            self.assertEqual(self.look(self.code / 'tools')['warn'], warn, body)

    @skipUnless(sys.platform == 'darwin', 'iCloud is of macOS')
    def test_r4_a_folder_that_icloud_copies_is_said(self):
        (self.code / 'deep').mkdir()
        (self.code / 'Mobile Documents/x').mkdir(parents=True)
        self.assertEqual(self.look(self.code / 'Mobile Documents/x/tools')['warn'], 'icloud')
        self.assertIsNone(self.look(self.code / 'deep/tools')['warn'])
        self.command('xattr', '-w', 'com.apple.icloud.desktop', '1', self.code)
        self.assertEqual(self.look(self.code / 'deep/tools')['warn'], 'icloud')
        self.create('--folder={}'.format(self.code / 'deep/tools'), text=WORDS)


class WholeTests(CreateTest):
    def cut(self, before, code=-signal.SIGKILL):
        self.create('--folder={}'.format(self.code / 'tools'), text=WORDS, before=before, code=code)

    def test_r3_a_cut_leaves_the_place_empty_or_whole_and_the_next_look_names_what_stays(self):
        moments = ('create.run = cut', 'real = create.run\ncreate.run = lambda *a, **b: (real(*a, **b), cut())', 'create._git = cut',
                   'create.save = cut', 'real = create.os.rename\ncreate.os.rename = lambda one, other, **more: cut() if str(other).endswith("/tools") else real(one, other, **more)')
        for before in moments:
            self.cut(before)
            [hidden] = os.listdir(self.code)
            self.assertTrue(hidden.startswith('.smff-new-'), before)
            self.assertEqual(self.look(self.code / 'tools'), {'folder': str(self.code / 'tools'), 'why': None, 'warn': None, 'left': [str(self.code / hidden)]})
            shutil.rmtree(self.code / hidden)
        self.assertEqual(self.listed(), [])

    def test_r3_a_cut_between_the_folder_and_the_list_says_begun(self):
        self.cut('create.panel_list.add = cut')
        self.assertEqual((self.look(self.code / 'tools')['why'], self.listed()), ('begun', []))
        self.assertIn('create: begun: ', self.create('--folder={}'.format(self.code / 'tools'), text='x', code=2))
        self.assertEqual(self.record(self.code / 'tools')['words'], WORDS)
        self.command(sys.executable, LIB / 'panel.py', '--add', self.code / 'tools')
        self.assertEqual(self.listed(), [str(self.code / 'tools')])

    def test_r3_what_is_interrupted_takes_away_what_it_was_making(self):
        for sign in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            process = subprocess.Popen(self.words('--folder={}'.format(self.code / 'tools')), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                       env=self.env, start_new_session=True)
            process.stdin.write(WORDS.encode())
            process.stdin.close()
            process.stdin = None
            end = time.time() + 20
            while not os.listdir(self.code) and time.time() < end:
                time.sleep(0.005)
            os.killpg(process.pid, sign)
            process.communicate(timeout=60)
            self.assertEqual((process.returncode, os.listdir(self.code), self.listed()), (130, [], []), sign)

    def test_r3_an_interruption_when_its_folder_was_just_made_takes_it_away_too(self):
        before = ('signal.signal(signal.SIGTERM, signal.default_int_handler)\nreal = create.tempfile.mkdtemp\ndef made(*a, **b):\n folder = real(*a, **b)\n'
                  ' os.kill(os.getpid(), signal.SIGTERM)\n return folder\ncreate.tempfile.mkdtemp = made')
        self.create('--folder={}'.format(self.code / 'tools'), text=WORDS, before=before, code=130)
        self.assertEqual((os.listdir(self.code), self.listed()), ([], []))

    def test_r3_the_project_that_the_panel_was_opened_from_stays_in_the_list(self):
        for name in ('one', 'two'):
            subprocess.run(['bash', str(ROOT / '.agents/bootstrap.sh'), 'create', '--folder={}'.format(self.code / name)], input=WORDS, text=True, env=self.env,
                           stdout=subprocess.DEVNULL, check=True)
        self.assertEqual(self.listed(), [str(ROOT), str(self.code / 'one'), str(self.code / 'two')])

    def test_r8_a_command_has_nothing_of_the_check_nor_of_the_git_that_called_it(self):
        mine = dict.fromkeys(('HARNESS_CHECK_SESSION', 'HARNESS_CHECK_WAITED', 'HARNESS_CHECK_LOG', 'HARNESS_CHECK_LOG_DIR', 'GIT_DIR'), 'mine')
        with mock.patch.dict(os.environ, mine):
            self.assertNotIn('=mine', create.run('env'))

    def test_r3_one_that_is_being_made_is_not_named_as_left(self):
        before = 'import subprocess\nreal = create.run\ndef look(*a, **b):\n print(subprocess.run([sys.executable, create.__file__, "--look={}"], stdout=subprocess.PIPE, text=True).stdout)\n return real(*a, **b)\ncreate.run = look'
        self.create('--folder={}'.format(self.code / 'tools'), text=WORDS, before=before.format(self.code / 'other'))
        self.assertEqual(json.loads(self.said.splitlines()[0])['left'], [])

    def test_r3_two_at_once_are_one_whole_and_one_refused(self):
        both = [subprocess.Popen(self.words('--folder={}'.format(self.code / 'tools')), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=self.env)
                for _ in range(3)]
        for number, process in enumerate(both):
            process.stdin.write('words {}'.format(number).encode())
            process.stdin.close()
            process.stdin = None
        said = [(process.communicate(timeout=120)[1].decode(), process.returncode)[::-1] for process in both]
        self.assertEqual(sorted(code for code, _ in said), [0, 2, 2], said)
        self.assertEqual({word.split(': ')[1] for code, word in said if code} - {'taken', 'begun'}, set())
        self.assertEqual((os.listdir(self.code), self.listed()), (['tools'], [str(self.code / 'tools')]))
        winner = [code for code, _ in said].index(0)
        self.assertEqual(self.record(self.code / 'tools')['words'], 'words {}'.format(winner))

    def test_r3_one_that_was_filled_meanwhile_stays_as_it_is(self):
        (self.code / 'tools').mkdir()
        before = 'real = create.os.rename\ndef late(one, other, **more):\n if str(other).endswith("/tools"):\n  open(other + "/mine", "w").close()\n return real(one, other, **more)\ncreate.os.rename = late'
        self.assertIn('create: taken: ', self.create('--folder={}'.format(self.code / 'tools'), text=WORDS, before=before, code=2))
        self.assertEqual(self.tree(self.code), {'tools': 'folder', 'tools/mine': (b'', False)})

    def test_r3_an_export_or_a_git_that_fails_leaves_the_place_as_it_was(self):
        (self.code / 'tools').mkdir()
        for name, body in (('bash', 'echo "No space left on device" >&2; exit 1'), ('git', 'echo "git says no" >&2; exit 1')):
            self.program(name, body)
            said = self.create('--folder={}'.format(self.code / 'tools'), text=WORDS, code=1)
            self.assertRegex(said, 'No space left|git says no')
            self.assertEqual((self.tree(self.code), self.listed()), ({'tools': 'folder'}, []))
            (self.root / 'bin' / name).unlink()

    def test_r3_a_list_that_cannot_be_read_leaves_a_whole_project_that_is_begun(self):
        write(self.settings, 'smff/panel.json', '{broken')
        self.assertIn('panel.json', self.create('--folder={}'.format(self.code / 'tools'), text=WORDS, code=1))
        self.assertEqual(self.look(self.code / 'tools')['why'], 'begun')

    def test_r8_what_git_runs_by_the_template_of_the_person_is_noted(self):
        write(self.root, 'template/hooks/post-commit', '#!/bin/sh\n', 0o755)
        write(self.root, 'home/.gitconfig', '[init]\ntemplateDir = {}\n'.format(self.root / 'template'))
        self.create('--folder={}'.format(self.code / 'tools'), text=WORDS, env=dict(self.env, HOME=str(self.root / 'home')))
        [[name, mark]] = self.record(self.code / 'tools')['git']
        self.assertEqual((name, len(mark)), ('hooks/post-commit', 66))


class SizeTests(CreateTest):
    def test_r14_the_module_is_within_its_limit_and_so_is_each_file(self):
        paths = [ROOT / name for name in optional.catalogue()['create']['paths']]
        self.assertLess(sum(path.stat().st_size for path in paths), LIMIT)
        self.assertEqual([path.name for path in [*paths, ROOT / '.agents/bootstrap.sh'] if path.stat().st_size > 20000], [])

    def test_r14_without_what_it_needs_it_is_not_chosen(self):
        self.assertEqual(optional.catalogue()['create']['needs'], ['fleet', 'panel', 'orders'])
        done = self.command(ROOT / '.agents/bootstrap.sh', 'export', self.code / 'x', '--modules', 'create,fleet,panel', ok=False)
        self.assertIn("has 'create' without 'orders', which it needs", done.stderr)


if __name__ == '__main__':
    main()
