"""What the review of looking, searching and the list found (.agents/lib/panel_look.py, panel_list.py, panel_open.py, pending.py): each one was seen before
it was mended."""
import io
import json
import os
import random
import re
import subprocess
import sys
import time
from unittest import main, mock

from test_panel_look import LookTest
from test_panel_list import LeaveTests as Leave
from test_panel_search import SearchTest

import panel_add  # noqa: E402
import panel_list  # noqa: E402
import panel_look  # noqa: E402
import pending  # noqa: E402

BARE = '[core]\n\tbare = false\n\tpager = nasty\n'
OLD_HEADING = re.compile(r'^ {0,3}(#{1,6})(?:\s+(.*?))??(?:\s+#+)?\s*$')


class Before:
    """The comments of a text by hand, from each `<!--` to the first `-->` after it."""
    @staticmethod
    def sub(blank, text):
        found = ''
        while True:
            before, start, rest = text.partition('<!--')
            inside, end, after = rest.partition('-->')
            if not end:
                return found + text
            found, text = found + before + '\n' * inside.count('\n'), after


class GitTests(LookTest):
    def unknown(self, folder, word):
        self.assertIn(word, self.look(folder, programs=None, hooks=None)['why'])

    def test_r14_the_settings_of_a_repository_that_are_in_another_folder_are_not_known(self):
        self.repository(self.shop)
        self.repository(self.root / 'other', BARE)
        self.write('.git/commondir', '../../../../other/.git\n', self.shop)
        self.assertEqual(self.command('git', '-C', self.shop, 'config', 'core.pager').stdout, 'nasty\n', 'git does read them')
        self.unknown(self.shop, 'another folder')

    def test_r14_with_a_git_folder_that_is_none_git_goes_up_and_the_settings_are_not_known(self):
        self.repository(self.home, BARE)
        (self.shop / '.git').mkdir()
        for name, text in ((None, None), ('config', ''), ('HEAD', 'ref: refs/heads/main\n'), ('objects/x', ''), ('refs/x', '')):
            if name:
                self.write('.git/' + name, text, self.shop)
            if name != 'refs/x':
                self.assertEqual(self.command('git', '-C', self.shop, 'config', 'core.pager').stdout, 'nasty\n', name)
                self.unknown(self.shop, 'is not a repository')
        self.look(self.shop, programs=[], hooks=[])
        self.write('.git/HEAD', 'nothing\n', self.shop)
        self.assertEqual(self.command('git', '-C', self.shop, 'config', 'core.pager').stdout, 'nasty\n')
        self.unknown(self.shop, 'is not a repository')

    def test_r14_a_repository_without_a_folder_of_git_is_not_known(self):
        for folder in (self.shop, self.home):
            for name, text in (('HEAD', 'ref: refs/heads/main\n'), ('objects/x', ''), ('refs/x', ''), ('config', '[core]\n\tpager = nasty\n')):
                self.write(name, text, folder)
            self.assertEqual(self.command('git', '-C', self.shop, 'config', 'core.pager').stdout, 'nasty\n')
            self.unknown(self.shop, 'without a folder of work')
            for name in ('HEAD', 'config'):
                (folder / name).unlink()
        self.look(self.shop, programs=[], hooks=[])

    def test_r14_more_that_can_run_a_program(self):
        self.repository(self.shop, '[mergetool "a"]\n\tpath = /x/m\n[difftool "a"]\n\tpath = /x/d\n[protocol "ext"]\n\tallow = always\n[protocol]\n\tallow = always\n'
                        '[remote "a"]\n\turl = ext::sh -c x\n\tpushurl = https://h/x\n[url "ext::sh -c y "]\n\tinsteadOf = z\n[submodule "a"]\n\turl = ext::q\n[core]\n\tbare = false\n')
        self.assertEqual([one['name'] for one in self.look(self.shop)['programs']], [
            'mergetool.a.path', 'difftool.a.path', 'protocol.ext.allow', 'protocol.allow', 'remote.a.url', 'url.ext::sh -c y .insteadof', 'submodule.a.url'])

    def test_r14_no_part_of_a_password_is_shown(self):
        for value, shown in (('https://one:se@cr/et@h.example/x y@z', 'https://[redacted]@h.example/x y@z'), ("sh -c 'x https://a:b@c@h/x' u@v", "sh -c 'x https://[redacted]@h/x' u@v"),
                             ('mail u@v', 'mail u@v'), ('https://h.example/x', 'https://h.example/x')):
            self.repository(self.shop, '[core]\n\tpager = "{}"\n'.format(value))
            self.look(self.shop, programs=[{'name': 'core.pager', 'value': shown}])
        self.repository(self.shop, '[core]\n\tpager = {}\n'.format('a://' * 200000))
        self.look(self.shop)
        self.assertEqual(panel_look._origin([('remote.origin.url', 'https://u:p@h.example/@one/x')]), 'https://h.example/@one/x', 'only who asks goes')


class LimitTests(SearchTest):
    def test_r7_a_text_with_comments_that_do_not_end_does_not_hold_the_search(self):
        self.write('PROJECT.md', '<!--' * 240000, self.shop)
        began = time.monotonic()
        self.assertEqual(self.search(self.shop)['found'][0]['is'], 'project')
        for text in ('# ' + 'a' + ' ' * 400000 + 'b', '#' + ' ' * 400000 + 'b', '# ' + 'a ' * 400000, '# ' + '# ' * 400000 + 'b', '# ' + 'a' * 900000 + ' #b',
                     ' ' * 900000, '`' * 900000 + 'a`', '<!-- smff:write ' + '--> ' * 200000 + 'b', '<!--' * 100000 + '-->' + '<!--' * 100000, '<!-->' * 180000, '-->' * 300000):
            self.write('PROJECT.md', text, self.shop)
            panel_look.look(str(self.shop))
        self.assertLess(time.monotonic() - began, 30)

    def test_r20_what_is_left_is_the_same_as_before(self):
        parts = ['<!--', '-->', '<!-- smff:write x -->', '#', '##', ' ', '  ', '\t', '\n', 'a', 'b c', '```', '~~~', '-', '\r', '\u2028', '# T ##', '\xa0', '<', '!--']
        chance = random.Random(7)
        for _ in range(30000):
            text = ''.join(chance.choice(parts) for _ in range(chance.randrange(1, 14)))
            line = text.replace('\n', '')
            now, before = pending.HEADING.match(line), OLD_HEADING.match(line)
            self.assertEqual(now and now.groups(), before and before.groups(), repr(line))
            sections = pending._empty_sections(text)
            with mock.patch.object(pending, 'HEADING', OLD_HEADING), mock.patch.object(pending, 'COMMENT', Before):
                self.assertEqual(sections, pending._empty_sections(text), repr(text))

    def test_r10_the_project_that_is_looked_at_is_the_last_one_that_was_said(self):
        whole, seen = panel_look._whole, []
        lines = []
        with mock.patch.object(panel_look, '_whole', side_effect=lambda here, known: seen.append((here, lines[-1].get('last'))) or whole(here, known)):
            panel_look.search(str(self.root), lines.append)
        self.assertEqual(seen, [(str(one), str(one)) for one in (self.shop, self.project, self.api)])

    def test_r5_settings_that_say_more_than_they_are_have_a_limit(self):
        self.repository(self.shop, '[a "{}"]\n'.format('x' * 100000) + '\tb = c\n' * 120000)
        code = ('import resource, sys; sys.path.insert(0, sys.argv[1]); import panel_look\nsaid = panel_look.look(sys.argv[2])\n'
                'print(said["programs"], said["why"], resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // (1 if sys.platform == "linux" else 1024) < 200000)')
        said = self.command(sys.executable, '-c', code, os.path.dirname(panel_look.__file__), self.shop, env=dict(os.environ)).stdout
        self.assertRegex(said, r'^None \.git/config: .*too large.* True\n$')

    def test_r14_many_settings_or_long_ones_are_cut_and_that_is_said(self):
        self.repository(self.shop, '[core]\n\tpager = "{} https://u:secret@h"\n'.format('x' * 5000) + ''.join('[alias]\n\ta{} = !x\n'.format(one) for one in range(300)))
        for number in range(150):
            self.write('.git/hooks/h{:03}'.format(number), '', self.shop)
        said = self.look(self.shop)
        self.assertEqual((len(said['programs']), len(said['hooks'])), (100, 100))
        self.assertIn('201 more', said['why'])
        self.assertIn('50 more', said['why'])
        self.assertTrue(len(said['programs'][0]['value']) < 600 and said['programs'][0]['value'].endswith('[...]'))
        self.assertNotIn('secret', json.dumps(said))


class PlaceTests(SearchTest):
    def test_r9_one_folder_that_cannot_be_asked_does_not_hide_the_ones_beside_it(self):
        real, bad = os.scandir, str(self.root / 'home')

        class Entry:
            def __init__(self, one):
                self.one, self.name = one, one.name

            def is_dir(self, **more):
                return self.one.is_dir(**more)

            def stat(self, **more):
                if self.one.path == bad:
                    raise OSError(5, 'Input/output error')
                return self.one.stat(**more)

        class Folder:
            def __init__(self, here):
                self.inner = real(here)

            def __enter__(self):
                return iter([Entry(one) for one in self.inner])

            def __exit__(self, *_):
                self.close()

            def close(self):
                self.inner.close()
        with mock.patch.object(os, 'scandir', Folder), mock.patch.object(self, 'picture'):
            said = self.search()
        self.assertEqual([one['folder'] for one in said['found']], [str(self.project), str(self.api)])
        self.assertEqual(said['closed'], [{'folder': bad, 'why': 'Input/output error'}])

    def test_r11_the_worktrees_of_a_repository_without_a_folder_of_work_are_copies(self):
        self.command('git', 'init', '-q', '--bare', self.root / 'shop.git')
        tree = self.root / 'aa'
        bare = ('--git-dir', self.root / 'shop.git')
        empty = self.git(*bare, 'hash-object', '-w', '-t', 'tree', '/dev/null', folder=self.root)
        first = self.git(*bare, 'commit-tree', '-m', 'first', empty, folder=self.root)
        self.git(*bare, 'worktree', 'add', '-q', '-b', 'main', tree, first, folder=self.root)
        self.manifest(tree)
        said = self.search()
        self.assertEqual(self.copies(said), {str(tree): str(self.root / 'shop.git')})
        self.assertNotIn(str(tree), [one['folder'] for one in said['found']])
        command = 'bash {}/.agents/bootstrap.sh panel --add {}'.format(panel_look.HERE, tree)
        self.look(tree, **{'is': 'worktree', 'can': None, 'command': command})
        self.assertEqual([one['command'] for one in said['copies']], [command])

    def test_r1_a_name_that_ends_in_a_space_is_that_folder(self):
        spaced = self.home / 'code/shop '
        spaced.mkdir()
        self.look(spaced, folder=str(spaced), **{'is': 'none'})
        self.assertEqual(panel_look.look('~/code/shop ')['folder'], str(spaced))
        self.assertEqual(panel_look.look(str(self.shop) + '  ')['folder'], str(self.shop), 'when there is none, the spaces go')

    def test_r24_a_terminal_is_given_names_that_change_nothing_of_it(self):
        self.project_at('ab/x\x1b[2Jy\nz')
        for inside in (True, False):
            with mock.patch('sys.stdout', io.StringIO()) as said:
                panel_look.answer(str(self.root / 'ab') if inside else str(self.root / 'ab/x\x1b[2Jy\nz'), inside, False)
            self.assertNotIn('\x1b', said.getvalue())
            self.assertIn('x\u241b[2Jy\u240az', said.getvalue())


class LeavingTests(Leave):
    def test_r21_every_entry_of_a_project_leaves(self):
        (self.home / 'code/alias').symlink_to(self.shop)
        for listed in (['~/code/alias', '~/code/shop'], ['~/code/shop', '~/code/alias'], ['~/code/shop', '~/code/shop/.', '~/code/alias']):
            for folder in (self.shop, self.home / 'code/alias'):
                self.write_list(json.dumps({'version': 1, 'projects': [*listed, '/dead/api']}))
                self.assertEqual(panel_list.remove([str(folder)]), ['/dead/api'], (listed, folder))

    def test_r21_a_disk_that_does_not_answer_holds_nobody_who_takes_out_another(self):
        self.write_list(json.dumps({'version': 1, 'projects': ['/dead/api', '~/code/shop']}))
        with mock.patch.object(panel_list, 'ASK', [sys.executable, '-c', 'import time; time.sleep(60)']), mock.patch.object(panel_list, 'SECONDS', 0.3):
            began = time.monotonic()
            self.assertEqual(panel_list.remove(['/dead/api']), ['~/code/shop'])
            self.assertLess(time.monotonic() - began, 5)

    def test_r21_a_disk_that_does_not_answer_does_not_hide_the_entries_after_it(self):
        (self.home / 'code/alias').symlink_to(self.shop)
        self.write_list(json.dumps({'version': 1, 'projects': ['/dead/api', '~/code/shop', '~/code/alias']}))
        code = ('import os, runpy, sys, time; sys.argv = sys.argv[1:]; sys.path.insert(0, os.path.dirname(sys.argv[0])); real = os.path.realpath\n'
                'os.path.realpath = lambda path, **more: time.sleep(60) if str(path).startswith("/dead") else real(path, **more)\nrunpy.run_path(sys.argv[0], run_name="__main__")')
        with mock.patch.object(panel_list, 'ASK', [sys.executable, '-c', code, panel_list.__file__]):
            self.assertEqual(panel_list.remove([str(self.shop)]), ['/dead/api'])

    def test_r22_an_order_is_seen_also_when_git_cannot_read_the_branches(self):
        self.order()
        self.write('.git/packed-refs', 'broken\n', self.shop)
        self.assertIn('o-1', self.leave(self.shop, code=3))

    def test_r22_the_names_change_nothing_of_the_terminal(self):
        with mock.patch.object(panel_add, 'ASK', [sys.executable, '-c', 'print(chr(34) + "o-" + chr(92) + "u001b[2J" + chr(34))']), self.assertRaises(panel_add.Ordered) as said:
            panel_add.leave([str(self.shop)])
        self.assertNotIn('\x1b', str(said.exception))
        strange = self.root / 'x\x1b[2J'
        self.manifest(strange)
        panel_list.add([str(strange)])
        with mock.patch.object(panel_add, 'ASK', ['false']), mock.patch('sys.stderr', io.StringIO()) as said:
            panel_add.leave([str(strange)])
        self.assertNotIn('\x1b', said.getvalue())
        for work in (panel_list.add, panel_list.remove):
            with self.assertRaises(ValueError) as said:
                work([str(self.root / 'no\x1b[2J')])
            self.assertNotIn('\x1b', str(said.exception))

    def test_r21_a_program_that_does_not_die_is_not_waited_for(self):
        with mock.patch.object(os, 'killpg') as killed:
            began = time.monotonic()
            process = panel_add.apart([sys.executable, '-c', 'import time; time.sleep(60)'], 0.2)[-1]
            self.addCleanup(process.wait)
            self.addCleanup(process.kill)
            self.assertLess(time.monotonic() - began, 10)
        self.assertEqual((killed.call_count, process.poll()), (1, None))


del Leave  # its tests run in their own file

if __name__ == '__main__':
    main()
