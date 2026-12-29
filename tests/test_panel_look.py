"""What a folder is, before it is added to the list of the panel (.agents/lib/panel_look.py): nothing of it runs, changes or is waited for."""
import json
import os
from pathlib import Path
import signal
import subprocess
import time
from unittest import main, mock

from panel_support import picture
from test_panel_list import ListTest

import panel  # noqa: E402
import panel_actions  # noqa: E402
import panel_list  # noqa: E402
import panel_look  # noqa: E402

RECORD = '.harness/installed.json'
ROLES = [{'name': 'one'}]
# Every setting of the table of the design, and those of newer versions of git that name a program too.
PROGRAMS = [('core', one) for one in ('fsmonitor', 'hooksPath', 'sshCommand', 'pager', 'editor', 'askPass', 'gitProxy', 'alternateRefsCommand')] + [
    ('sequence', 'editor'), ('pager', 'log'), ('credential', 'helper'), ('credential "https://a.example"', 'helper'), ('gpg', 'program'),
    ('gpg "x509"', 'program'), ('gpg "ssh"', 'defaultKeyCommand'), ('filter "a.b"', 'clean'), ('filter "a.b"', 'smudge'), ('filter "a.b"', 'process'),
    ('diff', 'external'), ('diff "a"', 'command'), ('diff "a"', 'textconv'), ('merge "a"', 'driver'), ('interactive', 'diffFilter'),
    ('difftool "a"', 'cmd'), ('mergetool "a"', 'cmd'), ('trailer "a"', 'command'), ('trailer "a"', 'cmd'), ('uploadpack', 'packObjectsHook'),
    ('remote "a"', 'uploadpack'), ('remote "a"', 'receivepack'), ('remote "a"', 'vcs'), ('alias', 'st'), ('submodule "a"', 'update'),
    ('include', 'path'), ('includeIf "gitdir:/"', 'path'), ('hook "a"', 'command'), ('gc', 'recentObjectsHook')]


class LookTest(ListTest):
    def setUp(self):
        super().setUp()
        signal.signal(signal.SIGALRM, lambda *_: self.fail('it waits'))
        signal.alarm(60)
        self.addCleanup(signal.alarm, 0)
        self.manifest(self.shop, subagents=ROLES)
        self.write(RECORD, '{}', self.shop)

    def look(self, folder, /, **more):
        """What it says of a folder, in which nothing changes."""
        there = os.path.isdir(folder)
        before = there and picture(Path(folder).resolve())
        said = panel_look.look(str(folder))
        self.assertEqual(there and picture(Path(folder).resolve()), before)
        self.assertEqual(sorted(said), sorted(panel_look.FIELDS))
        json.dumps(said).encode('ascii')
        self.assertEqual({name: said[name] for name in more}, more)
        return said

    def repository(self, folder, config=''):
        self.write('.git/config', config, folder)
        self.write('.git/HEAD', 'ref: refs/heads/main\n', folder)
        for name in ('objects', 'refs'):
            (folder / '.git' / name).mkdir(exist_ok=True)
        return folder


class PathTests(LookTest):
    def test_r1_the_real_path_is_shown_whatever_way_it_was_written(self):
        accents = self.home / 'code/ñandú y café'
        self.manifest(accents, subagents=ROLES)
        self.write(RECORD, '{}', accents)
        (self.home / 'link').symlink_to(self.shop)
        for text, real in ((str(self.shop), self.shop), ('  {}/ \n'.format(self.shop), self.shop), ('"{}"'.format(self.shop), self.shop),
                           (" '{}' ".format(accents), accents), ('~/code/shop', self.shop), ('"~/code/../code//shop"', self.shop),
                           ('~/link', self.shop), (str(accents), accents)):
            self.assertEqual({name: panel_look.look(text)[name] for name in ('folder', 'shown', 'is', 'why', 'can')},
                             {'folder': str(real), 'shown': str(real), 'is': 'project', 'why': None, 'can': 'add'}, text)
        strange = self.home / 'a\u202eb'
        strange.mkdir()
        self.look(strange, folder=str(strange), shown=str(self.home / 'a<U+202E>b'))

    def test_r2_each_path_that_cannot_be_used_says_which_case_it_is(self):
        file, closed, loop = self.write('file', 'x', self.home), self.home / 'closed', self.home / 'loop'
        closed.mkdir(0o000)
        self.addCleanup(closed.chmod, 0o700)
        loop.symlink_to(loop)
        half = self.home / 'half'
        half.mkdir(0o600)  # it can be listed and not entered
        self.addCleanup(half.chmod, 0o700)
        blind = self.home / 'blind'
        blind.mkdir(0o300)  # and this one entered and not listed
        self.addCleanup(blind.chmod, 0o700)
        (self.home / 'other').symlink_to('/')
        cases = {'empty': ('', '  ', '""', "' '"), 'text': ('/a\0b', '/a\ud800', '/a\udcff'), 'relative': ('code/shop', './x', '~other/x', '$HOME/x', '"'),
                 'windows': ('C:\\code', 'c:/code', 'D:', '\\\\server\\x', '"C:\\My code"'), 'gone': (str(self.home / 'no'), str(file) + '/x', str(loop), '/' + 'a' * 5000),
                 'file': (str(file),), 'closed': (str(closed), str(closed / 'x'), str(half), str(blind)), 'root': ('/', '//', '/..', '~/other'),
                 'home': ('~', '~/', str(self.home), str(self.home) + '/code/..')}
        self.assertEqual(set(cases), set(panel_look.WHY))
        for why, texts in cases.items():
            for text in texts:
                said = panel_look.look(text)
                self.assertEqual((said['why'], said['is'], said['can'], said['command']), (why, None, None, None), text)
        with mock.patch('os.path.realpath', return_value='/a\udcff'):  # where a link leads
            self.assertEqual(panel_look.look('/link')['why'], 'text')

    def test_r24_a_terminal_gives_the_same_answer_and_what_to_do(self):
        def said(*args, code=0):
            result = self.command('python3', panel.__file__, '--root', self.project, *args, env=dict(os.environ), ok=False, cwd=self.home)
            self.assertEqual(result.returncode, code, result.stdout + result.stderr)
            return result.stdout + result.stderr
        self.write('.git/hooks/pre-commit', '', self.repository(self.shop, '[core]\n\tpager = nasty --one\n'))
        self.assertEqual(json.loads(said('--look', str(self.shop), '--json')), panel_look.look(str(self.shop)))
        self.assertEqual(json.loads(said('--look', 'code', '--json'))['why'], 'relative')
        for words in (str(self.shop), 'core.pager = nasty --one', 'pre-commit', 'is: project', 'can: add'):
            self.assertIn(words, said('--look', 'code/shop'))
        self.assertIn('/mnt/c/', said('--look', 'C:\\x', code=1))
        self.assertIn('INSTALL.md', said('--look', 'code'))
        self.assertIn('--json', said('--add', 'code', '--json', code=2))
        self.assertNotIn('place', said('--look', str(self.shop)))
        self.assertIn('"place": [', said('--look', str(self.shop), '--json'))
        self.assertFalse((self.home / 'settings').exists())


class KindTests(LookTest):
    def test_r1_each_row_of_the_table_in_its_order(self):
        self.look(self.shop, **{'is': 'project', 'of': None, 'left': None, 'can': 'add', 'programs': [], 'hooks': [], 'command': None})
        inner = self.shop / 'src/deep'
        inner.mkdir(parents=True)
        self.look(inner, **{'is': 'inside', 'of': str(self.shop), 'can': None, 'command': None})
        self.manifest(inner, subagents=ROLES)
        self.write(RECORD, '{}', inner)
        self.look(inner, **{'is': 'project', 'can': 'add'})
        panel_list.add([str(self.shop)])
        self.look(self.shop, **{'is': 'listed', 'can': None})
        (self.home / 'again').symlink_to(self.shop)
        self.look(self.home / 'again', **{'is': 'listed', 'folder': str(self.shop)})
        empty = self.home / 'empty'
        empty.mkdir()
        self.look(empty, **{'is': 'none', 'can': None})

    def test_r1_a_worktree_names_its_project_and_another_file_of_git_is_not_followed(self):
        self.start()
        tree = self.worktree('tree', 'feat/x')
        for folder in (tree, self.root / 'short'):
            self.manifest(folder, subagents=ROLES)
        self.look(tree, **{'is': 'worktree', 'of': str(self.project), 'can': None})
        self.write('.git', 'gitdir: ../project/.git/worktrees/tree\n', self.root / 'short')
        self.look(self.root / 'short', **{'is': 'worktree', 'of': str(self.project)})
        inner = self.root / 'short/api'
        self.manifest(inner, subagents=ROLES)
        self.write(RECORD, '{}', inner)
        self.look(inner, **{'is': 'project', 'of': None, 'programs': None})
        self.write('.git', 'gitdir: {}/.git/modules/shop\n'.format(self.project), self.shop)
        said = self.look(self.shop, **{'is': 'project', 'can': 'add', 'programs': None, 'hooks': None})
        self.assertIn('another folder', said['why'])

    def test_r19_an_old_project_has_the_whole_command_that_it_needs(self):
        old = self.root / "it's old"
        self.manifest(old, subagents=ROLES)
        command = "bash {}/.agents/bootstrap.sh update-adopt {}"
        with mock.patch.object(panel_look, 'HERE', self.home):
            self.look(old, **{'is': 'old', 'can': 'add', 'command': command.format('<smff>', panel_actions.shown(str(old)))})
            (self.home / '.agents/skeletons').mkdir(parents=True)
            self.look(old, command=command.format(self.home, panel_actions.shown(str(old))))
            self.write(RECORD, '{}', self.home)
            self.look(old, command=command.format('<smff>', panel_actions.shown(str(old))))
        (old / '.agents/skeletons').mkdir()
        self.assertIn('update-adopt', self.look(old, **{'is': 'smff', 'can': 'add'})['command'])
        self.write(RECORD, '{}', old)
        self.look(old, **{'is': 'project', 'command': None})

    def test_r18_a_folder_without_smff_has_the_sentence_for_an_agent(self):
        [asked] = [line[2:] for line in (panel_actions.HERE / 'README.md').read_text(encoding='utf-8').splitlines() if line.startswith('> Read .agents/INSTALL.md')]
        plain = self.home / 'plain'
        self.write('main.py', 'x', plain)
        with mock.patch.object(panel_look, 'HERE', self.root):
            self.look(plain, **{'is': 'none', 'can': None, 'command': asked.replace('<the folder or the URL of SMFF>', '<smff>')})
            (self.root / '.agents/skeletons').mkdir(parents=True)
            self.look(plain, command=asked.replace('<the folder or the URL of SMFF>', str(self.root)))

    def test_r20_what_is_left_of_an_installation_is_said(self):
        self.manifest(self.shop, _template_subagents_examples=ROLES)
        self.look(self.shop, **{'is': 'half', 'can': 'add', 'left': {'what': 'roles', 'count': 0, 'places': []}})
        self.manifest(self.shop, _template_subagents_examples=ROLES, subagents=ROLES)
        self.look(self.shop, **{'is': 'half', 'left': {'what': 'examples', 'count': 0, 'places': []}})
        self.manifest(self.shop)
        self.look(self.shop, **{'is': 'project', 'left': None})
        self.manifest(self.shop, subagents=ROLES)
        self.write('PROJECT.md', '# Shop\n\n<!-- smff:write Say\u202e what it is -->\n' + '## Empty\n' * 30, self.shop)
        said = self.look(self.shop, **{'is': 'half', 'can': 'add'})['left']
        self.assertEqual((said['what'], said['count'], len(said['places'])), ('places', 31, 20))
        self.assertEqual(said['places'][0], ['PROJECT.md', 3, 'Say<U+202E> what it is'])
        self.write('PROJECT.md', '# Shop\n\nIt sells.\n', self.shop)
        self.look(self.shop, **{'is': 'project', 'left': None})

    def test_r11_a_clone_of_a_project_of_the_list_says_which(self):
        panel_list.add([str(self.shop)])
        self.repository(self.shop, '[remote "origin"]\n\turl = https://one:secret@host.example/shop.git\n')
        clone = self.home / 'clone'
        self.manifest(clone, subagents=ROLES)
        self.write(RECORD, '{}', clone)
        for url, of in (('https://host.example/shop/', self.shop), (self.shop, self.shop), ('{}/.git'.format(self.shop), self.shop),
                        ('file://{}'.format(self.shop), self.shop), ('https://host.example/other', None), ('/x/shop', None)):
            self.repository(clone, '[remote "origin"]\n\turl = {}\n'.format(url))
            self.look(clone, **{'is': 'project', 'can': 'add', 'of': of and str(of)})
        self.assertNotIn('secret', json.dumps(self.look(clone)))
        self.repository(clone, '[remote "origin"]\n\turl = {}\n'.format(self.shop))
        with mock.patch.object(panel_look, '_git', lambda real, notes, git=panel_look._git: time.sleep(5 * (real == str(self.shop))) or git(real, notes)), mock.patch.object(panel_look, 'SECONDS', 0.1):
            began = time.monotonic()
            self.assertIsNone(panel_look.look(str(clone))['of'], 'a project of the list on a disk that does not answer')
            self.assertLess(time.monotonic() - began, 3)


class TrapTests(LookTest):
    """A folder that is not trusted."""

    def trap(self, name, kind):
        path = self.shop / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.is_file() or path.is_symlink():
            path.unlink()
        if kind == 'pipe':
            os.mkfifo(str(path))
        elif kind == 'link':
            path.symlink_to(self.write('outside', '{}', self.root))
        elif kind == 'device':
            path.symlink_to('/dev/zero')
        else:
            path.touch()
            os.truncate(str(path), 9000000)
        return path

    def test_r5_a_trap_in_the_place_of_a_file_is_said_and_not_waited_for(self):
        self.repository(self.shop)
        for name in ('.agents/agentic.json', RECORD, 'PROJECT.md', 'README.md', 'steering/one.md', 'feature_list.json', '.git/config', '.git/config.worktree', '.git'):
            kept = (self.shop / name).read_bytes() if (self.shop / name).is_file() else None
            for kind in ('pipe', 'link', 'device', 'huge'):
                if name == '.git':
                    if (self.shop / '.git').is_dir():
                        (self.shop / '.git').rename(self.root / 'git')
                path = self.trap(name, kind)
                said = panel_look.look(str(self.shop))
                self.assertIn(name + ': it is ', said['why'], (name, kind))
                if name == '.agents/agentic.json':
                    self.assertEqual((said['is'], said['can'], said['command']), ('none', None, None))
                else:
                    self.assertEqual((said['is'], said['can']), ('project', 'add'), (name, kind))
                self.assertEqual(said['programs'], None if '.git' in name else [], (name, kind))
                path.unlink()
            if kept is not None:
                self.write(name, kept, self.shop)

    def test_r5_nothing_is_read_through_a_link_that_leaves(self):
        (self.shop / 'PROJECT.md').symlink_to(self.write('outside', '<!-- smff:write secret -->\n', self.root))
        self.assertNotIn('secret', json.dumps(self.look(self.shop, **{'is': 'project', 'left': None})))

    def test_r5_what_is_not_json_or_has_no_end_is_said(self):
        for text in ('{broken', '[]', '[' * 100000):
            self.write('.agents/agentic.json', text, self.shop)
            self.assertIn('.agents/agentic.json: ', self.look(self.shop, **{'is': 'none', 'can': None})['why'], text[:9])
        self.manifest(self.shop, subagents=ROLES)
        self.write('feature_list.json', '[' * 100000, self.shop)
        self.look(self.shop, **{'is': 'project', 'can': 'add'})

    def test_r14_every_setting_that_names_a_program_is_shown_and_none_runs(self):
        self.git('init', '-q', '-b', 'main', folder=self.shop)
        mark = self.root / 'mark'
        text = ''.join('[{}]\n\t{} = ! touch {}\n'.format(section, name, mark) for section, name in PROGRAMS)
        quiet = '[user]\n\tname = x\n[alias]\n\tst = status\n[submodule "a"]\n\tupdate = merge\n[remote "origin"]\n\turl = https://one:secret@h.example/x\n'
        names = []
        for section, name in PROGRAMS:
            first, _, sub = section.partition(' ')
            names.append('.'.join([first.lower()] + [sub.strip('"')] * bool(sub) + [name.lower()]))
        git, ran = subprocess.Popen, []
        self.write('.git/hooks/post-index-change', '#!/bin/sh\ntouch {}\n'.format(mark), self.shop).chmod(0o755)
        self.write('.git/hooks/pre-push.sample', '', self.shop)
        self.write('.gitattributes', '* filter=a.b diff=a merge=a\n', self.shop)
        self.write('more', text, self.root)
        for where, said, shown in (('config', quiet + text, names), ('config.worktree', text, names),
                                   ('config', '[include]\n\tpath = {}\n'.format(self.root / 'more'), ['include.path'])):
            for name in ('config', 'config.worktree'):
                self.write('.git/' + name, said if name == where else '', self.shop)
            with mock.patch.dict(os.environ, {'GIT_TRACE': str(mark)}), mock.patch.object(subprocess, 'Popen', side_effect=lambda words, **more: ran.append((words, more.get('cwd'))) or git(words, **more)):
                found = self.look(self.shop, **{'is': 'project', 'why': None, 'hooks': ['post-index-change']})
            self.assertEqual([one['name'] for one in found['programs']], shown, where)
            self.assertNotIn('secret', json.dumps(found))
            self.assertFalse(mark.exists(), where)
        self.assertEqual({(tuple(words[:4]), cwd) for words, cwd in ran}, {(('git', 'config', '--file', '-'), '/')})
        self.command('git', '-C', self.shop, 'status', ok=False)
        self.assertTrue(mark.exists(), 'and with a git command they do run: the test would see it')

    def test_r14_what_cannot_be_read_of_git_is_not_shown_as_nothing(self):
        self.repository(self.shop, '[broken\n')
        self.assertIn('.git/config: git does not understand it', self.look(self.shop, programs=None, hooks=[])['why'])
        self.repository(self.shop, '[core]\n\tpager = x\n')
        with mock.patch.dict(os.environ, {'PATH': str(self.root)}):
            self.assertIn('git is not installed', self.look(self.shop, programs=None)['why'])
            self.write('git', '#!/bin/sh\nexec /bin/sleep 5\n', self.root).chmod(0o755)
            with mock.patch.object(panel_look, 'SECONDS', 0.2):
                self.assertIn('takes too long', self.look(self.shop, programs=None)['why'])
        os.mkfifo(str(self.shop / '.git/hooks'))
        self.look(self.shop, programs=[{'name': 'core.pager', 'value': 'x'}], hooks=None)

    def test_r14_a_password_and_what_is_not_seen_are_not_shown(self):
        self.repository(self.shop, '[remote "https://one:secret@h.example/\u202ex"]\n\tuploadpack = "a\u202eb https://one:secret@h.example"\n')
        self.write('.git/hooks/pre\u202epush', '', self.shop)
        self.look(self.shop, hooks=['pre<U+202E>push'], programs=[
            {'name': 'remote.https://[redacted]@h.example/<U+202E>x.uploadpack', 'value': 'a<U+202E>b https://[redacted]@h.example'}])

    def test_r14_a_command_that_looks_like_an_address_is_shown(self):
        self.repository(self.shop, '[core]\n\tpager = "a://;touch${IFS}ran;@x"\n\teditor = "a://$(touch\tran)@x a://b:c/d@x"\n')
        self.look(self.shop, programs=[{'name': 'core.pager', 'value': 'a://;touch${IFS}ran;@x'},
                                       {'name': 'core.editor', 'value': 'a://$(touch\tran)@x a://[redacted]@x'}])

    def test_r14_a_project_inside_a_repository_has_the_settings_of_that_one(self):
        inner = self.root / 'mono/api'
        self.manifest(inner, subagents=ROLES)
        self.write(RECORD, '{}', inner)
        self.repository(self.root / 'mono', '[core]\n\tpager = x\n')
        self.look(inner, **{'is': 'project', 'programs': [{'name': 'core.pager', 'value': 'x'}]})


if __name__ == '__main__':
    main()
