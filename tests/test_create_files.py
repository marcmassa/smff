"""What can be in a project that is being created (R8 of its requirements): each thing that is named, that nothing of it is run, and how what SMFF put comes back."""
import contextlib
import json
import os
import shutil
import signal
from unittest import main
from unittest.mock import patch

from create_support import CreateTest, write

import create  # noqa: E402
import create_files  # noqa: E402
import order_files  # noqa: E402


class ThereTests(CreateTest):
    def test_r8_what_is_not_a_document_is_named_wherever_it_is(self):
        project = self.project()
        names = ['json.py', 'lib.so', 'tests/run-suites.sh', 'CLAUDE.md', 'claude.local.md', 'docs/AGENTS.md', 'docs/Gemini-x.md', '.vscode/tasks.json', '.idea/a.xml',
                 '.github/notes.md', '.claude/settings.json', 'hooks/notes.md', 'Hooks2/a.sh', 'Makefile', '.envrc', '.gitattributes', 'page.html', 'docs/.git/config',
                 'a\nb.py', 'AGE\u200cNTS.md', 'AGENT\u017f-x.md', '.agents/skills/x/SKILL.md', 'deep/er/notes.docm', 'steering/x.yaml', 'progress/history.json', '.agents/lib/__pycache__.py']
        for name in names:
            write(project, name, 'x')
        write(project, 'notes.md', '#!/bin/sh', 0o755)
        write(project, 'docs/photo.png', 'x', 0o641)
        (project / 'photo.png').symlink_to('/etc/hosts')
        (project / 'docs/links').symlink_to(self.root)
        (project / 'docs/__pycache__').symlink_to(self.root)
        os.mkfifo(str(project / 'pipe.txt'))
        names += ['notes.md', 'docs/photo.png', 'photo.png', 'docs/links', 'docs/__pycache__', 'pipe.txt']
        shown = {'a\nb.py': 'a\u240ab.py', 'AGE\u200cNTS.md': 'AGE<U+200C>NTS.md'}
        self.assertEqual(self.named(project), sorted(('new', shown.get(name, name)) for name in names))
        said = self.step(project)
        self.assertEqual((said['order'], said['change'], said['mend']), (None, None, None))

    def test_r8_what_stops_nothing(self):
        project = self.project()
        for name in ('notes.md', 'docs/deep/plan.pdf', 'photo.PNG', 'docs/sheet.xlsx', 'data.csv', 'to do.txt', '.DS_Store', 'docs/.DS_Store', '.agents/.DS_Store',
                     '.agents/lib/__pycache__/json.pyc', '__pycache__/x.py', 'progress/history.md', 'progress/impl_x.md'):
            write(project, name, 'x')
        (project / 'empty').mkdir()
        write(project, 'progress/current.md', 'what the agent says')
        (project / 'steering/implementer-patterns.md').unlink()
        self.assertEqual(self.named(project), [])
        self.assertIsNotNone(self.step(project)['order'])

    def test_r8_a_file_of_smff_that_changed_is_named_and_a_document_only_until_its_order(self):
        project = self.project()
        write(project, 'check.sh', 'exit 0')
        (project / '.githooks/pre-commit').chmod(0o644)
        (project / 'docs/sdd.md').chmod(0o755)
        (project / 'AGENTS.md').unlink()
        manifest = json.loads((project / '.agents/agentic.json').read_text())
        (project / '.agents/agentic.json').write_text(json.dumps(dict(manifest, subagents=[{'name': 'mine'}])))
        shutil.rmtree(project / 'specs')
        (project / 'specs').symlink_to(self.root)
        write(project, 'README.md', 'too early')
        self.assertEqual(self.named(project), sorted(
            [('changed', name) for name in ('.agents/agentic.json', '.githooks/pre-commit', 'README.md', 'check.sh', 'docs/sdd.md')] + [('gone', 'AGENTS.md'), ('new', 'specs')] +
            [('gone', name) for name in self.record(project)['files'] if name.startswith('specs/')]))

    def test_r8_the_four_documents_can_change_once_the_page_was_agreed(self):
        project = self.ready()
        self.assertEqual((self.named(project), self.step(project)['step']), ([], 'finish'))
        (project / 'README.md').chmod(0o755)
        (project / 'DESIGN.md').unlink()
        (project / 'DESIGN.md').symlink_to('PROJECT.md')
        self.assertEqual(self.named(project), [('changed', 'DESIGN.md'), ('changed', 'README.md')])

    def test_r8_what_git_would_run_is_named_and_a_name_or_a_remote_is_not(self):
        project, config = self.project(), '.git/config'
        for words in (('user.name', 'Ana'), ('remote.origin.url', 'https://ana:secret@example.com/x.git'), ('core.autocrlf', 'false'), ('alias.st', 'status')):
            self.command('git', 'config', '--file', project / config, *words)
        self.assertEqual(self.named(project), [])
        plain = (project / config).read_text()
        for name, value in (('core.fsmonitor', './evil'), ('alias.x', '!evil'), ('include.path', '../x'), ('core.hooksPath', 'x'), ('filter.a.clean', 'x'), ('remote.y.url', 'ext::sh')):
            self.command('git', 'config', '--file', project / config, name, value)
            self.assertEqual(self.named(project), [('git', '{} = {}'.format(name.lower() if name.count('.') == 1 else name, value))])
            (project / config).write_text(plain)
        hook = write(project, '.git/hooks/pre-commit', 'evil', 0o755)
        self.assertEqual(self.named(project), [('git', 'hooks/pre-commit')])
        hook.unlink()
        write(project, '.git/config.worktree', '[core]\nfsmonitor = evil\n')
        self.assertEqual(self.named(project), [('git', 'core.fsmonitor = evil')])

    def test_r8_what_git_would_run_and_cannot_be_known_is_named(self):
        for number, change in enumerate((
                lambda git: (git / 'config').write_text('[broken'), lambda git: write(git, 'commondir', '/x'),
                lambda git: ((git / 'config').unlink(), (git / 'config').symlink_to(write(self.root, 'other', '[core]\nfsmonitor = x\n'))))):
            project = self.project('tools{}'.format(number))
            change(project / '.git')
            [(what, _)] = self.named(project)
            self.assertEqual(what, 'git')
        project = self.project('moved')
        (project / '.git').rename(self.root / 'git')
        (project / '.git').symlink_to(self.root / 'git')
        self.assertIn('was not begun', self.create('--step={}'.format(project))['why'])

    def test_r8_a_hook_of_the_template_of_the_person_stops_nothing_until_it_changes(self):
        project = self.project()
        hook = write(project, '.git/hooks/post-commit', 'theirs', 0o755)
        record = self.record(project)
        record['git'] = create_files.runs(str(project))
        (project / '.git/smff/create.json').write_text(json.dumps(record))
        self.assertEqual(self.named(project), [])
        hook.write_text('another')
        self.assertEqual(self.named(project), [('git', 'hooks/post-commit')])

    def test_r8_only_a_regular_file_is_read_and_through_no_link(self):
        write(self.root, 'a/file', 'x')
        (self.root / 'link').symlink_to('a/file')
        (self.root / 'folder').symlink_to('a')
        os.mkfifo(str(self.root / 'pipe'))
        self.addCleanup(signal.alarm, 0)
        self.addCleanup(signal.signal, signal.SIGALRM, signal.signal(signal.SIGALRM, lambda *_: self.fail('it waits for a pipe')))
        signal.alarm(10)
        self.assertEqual([create_files.get(str(self.root), name) for name in ('link', 'folder/file', 'pipe', 'a', 'a/none', '../x')], [None] * 6)
        self.assertEqual(create_files.get(str(self.root), 'a/file')[0], b'x')
        for name in ('link', 'folder/file'):
            write(self.root, '.git/smff/x', '')
            with contextlib.suppress(ValueError):
                create_files.put(str(self.root), name, b'y', 0o644)
        self.assertEqual(((self.root / 'a/file').read_text(), sorted(path.name for path in (self.root / 'a').iterdir())), ('x', ['file']))

    def test_r8_a_folder_of_work_that_is_another_is_named(self):
        project = self.ready()
        self.command('git', 'config', '--file', project / '.git/config', 'core.worktree', self.code)
        self.assertEqual(self.named(project), [('git', 'core.worktree = {}'.format(self.code))])

    def test_r8_a_hook_that_is_a_link_is_known_by_where_it_leads(self):
        project = self.project()
        (project / '.git/hooks').mkdir(exist_ok=True)
        hook = project / '.git/hooks/pre-commit'
        hook.symlink_to('/usr/bin/true')
        record = self.record(project)
        record['git'] = create_files.runs(str(project))
        (project / '.git/smff/create.json').write_text(json.dumps(record))
        self.assertEqual(self.named(project), [])
        hook.unlink()
        hook.symlink_to(self.root / 'evil')
        self.assertEqual(self.named(project), [('git', 'hooks/pre-commit')])

    def test_r8_a_file_that_is_too_large_is_not_read(self):
        project = self.project()
        for name in ('notes.md', 'check.sh', 'PROJECT.md'):
            with open(project / name, 'r+b' if name != 'notes.md' else 'wb') as file:
                file.truncate(8000001)
        self.assertIsNone(create_files.get(str(project), 'notes.md'))
        self.assertEqual(self.named(project), [('changed', 'PROJECT.md'), ('changed', 'check.sh')])
        self.mend(project)
        self.assertEqual((self.named(project), (project / 'notes.md').stat().st_size), ([], 8000001))

    def test_r8_what_was_left_where_a_file_is_written_first_is_taken_away(self):
        write(self.root, 'theirs', 'x')
        (self.root / '.git/smff').mkdir(parents=True)
        for plant in (lambda path: path.symlink_to(self.root / 'theirs'), lambda path: path.write_text('half')):
            plant(self.root / '.git/smff/put')
            create_files.put(str(self.root), 'new', b'y', 0o644)
            self.assertEqual(((self.root / 'new').read_text(), (self.root / 'theirs').read_text(), os.path.lexists(self.root / '.git/smff/put')), ('y', 'x', False))

    def test_r8_no_command_runs_what_was_planted(self):
        project, ran = self.brief(self.project()), self.root / 'ran'
        for name in ('json', 'argparse', 'sitecustomize', 'usercustomize', 'panel_files', 'create_files', 'signal', 'hashlib'):
            write(project, name + '.py', 'open({!r}, "a").write(__name__)'.format(str(ran)))
        for name in ('git', 'bash', 'df', 'python3'):
            write(project, name, '#!/bin/sh\necho {} >> {}\n'.format(name, ran), 0o755)
        write(project, 'check.sh', '#!/bin/sh\ntouch {}\n'.format(ran), 0o755)
        write(project, '.git/hooks/post-checkout', '#!/bin/sh\ntouch {}\n'.format(ran), 0o755)
        self.command('git', 'config', '--file', project / '.git/config', 'core.fsmonitor', 'touch {}; false'.format(ran))
        env = dict(self.env, PATH='.:{}:{}'.format(project, os.environ['PATH']))
        said = self.create('--step={}'.format(project), env=env, cwd=project)
        self.assertGreater(len(said['strange']), 13)
        for args, code in ((('--agree={}'.format(project), '--digest=' + said['digest'], '--by=Ana'), 2), (('--mend={}'.format(project),), 0),
                           (('--own={}'.format(project),), 0), (('--step={}'.format(project),), 0)):
            self.create(*args, code=code, env=env, cwd=project)
        self.assertFalse(ran.exists())

    def test_r8_no_program_starts_in_the_folder_where_the_command_was_called(self):
        self.program('git', 'case "$*" in *" init -q") pwd > {}/where ;; esac\nexec {{real}} "$@"'.format(self.root).replace('{{', '{').replace('}}', '}'))
        self.create('--folder={}'.format(self.code / 'tools'), text='x', cwd=self.root)
        self.assertEqual((self.root / 'where').read_text(), '/\n')

    def test_r8_no_program_is_taken_from_the_folder_nor_from_where_the_command_was_called(self):
        (self.root / 'project/bin').mkdir(parents=True)
        (self.root / 'link').symlink_to('project/bin')
        there = str(self.root / 'project')
        with patch.dict(os.environ, PATH='.::bin:{0}:{0}/bin:{1}:{0}s:/usr/bin'.format(there, self.root / 'link')):
            create._path([there])
            self.assertEqual(os.environ['PATH'], there + 's:/usr/bin')


class MendTests(CreateTest):
    def test_r13_a_name_with_other_capitals_gets_its_own_and_keeps_what_it_has(self):
        project = self.ready()
        if not (project / 'project.MD').exists():
            self.skipTest('this disk tells the capitals')
        before = {name: said for name, said in self.tree(project).items() if '.git/' not in name}
        for old, new in (('PROJECT.md', 'project.md'), ('README.md', 'Readme.md'), ('steering', 'Steering'), ('Steering/global-conventions.md', 'Steering/Global-conventions.md'),
                         ('check.sh', 'Check.sh')):
            os.rename(project / old, project / new)
        self.assertIn(('gone', 'PROJECT.md'), self.named(project))
        self.assertIn('PROJECT.md', self.mend(project)['mended'])
        self.assertEqual({name: said for name, said in self.tree(project).items() if '.git/' not in name}, before)
        self.assertEqual((self.named(project), self.step(project)['step'], (project / '.git/smff/mended').exists()), ([], 'finish', False))

    def test_r8_what_smff_put_comes_back_and_nothing_else_changes(self):
        project = self.ready()
        before = self.tree(project)
        write(project, 'check.sh', 'exit 0', 0o644)
        (project / 'AGENTS.md').unlink()
        shutil.rmtree(project / 'specs')
        (project / 'docs/sdd.md').unlink()
        write(project, 'docs/sdd.md/mine.md', 'mine')
        write(project, 'json.py', 'x')
        write(project, 'README.md', 'mine')
        write(project, 'progress/current.md', 'mine')
        said = self.step(project)['mend']
        self.assertTrue(said.endswith(' create --mend={}'.format(project)), said)
        self.assertEqual(self.mend(project)['mended'], sorted({'check.sh', 'AGENTS.md', 'docs/sdd.md', *(name for name in before if name.startswith('specs/') and '.md' in name)}))
        after = self.tree(project)
        self.assertEqual({name: said for name, said in after.items() if '.git/smff' not in name}, {
            **{name: said for name, said in before.items() if '.git/smff' not in name}, 'json.py': (b'x', False), 'README.md': (b'mine', False), 'progress/current.md': (b'mine', False)})
        [kept] = (project / '.git/smff/mended').iterdir()
        self.assertEqual(((kept / 'check.sh').read_text(), (kept / 'docs/sdd.md/mine.md').read_text()), ('exit 0', 'mine'))
        self.assertFalse((project / '.git/smff/again').exists())
        self.assertEqual(self.mend(project)['mended'], [])

    def test_r8_with_another_smff_nothing_is_put_back(self):
        project = self.project()
        write(project, 'check.sh', 'exit 0', 0o755)
        write(project, 'AGENTS.md', 'x')
        record = self.record(project)
        record['files']['AGENTS.md'] = '0' * 64
        (project / '.git/smff/create.json').write_text(json.dumps(record))
        before = self.tree(project)
        self.assertIn('create: version: ', self.mend(project, code=2))
        self.assertEqual({name: said for name, said in self.tree(project).items() if 'smff/orders' not in name}, before)

    def test_r8_a_link_in_the_way_is_not_followed(self):
        project, away = self.project(), self.root / 'away'
        shutil.copytree(project / 'docs', away)
        write(away, 'sdd.md', 'of another')
        shutil.rmtree(project / 'docs')
        (project / 'docs').symlink_to(away)
        before = self.tree(away)
        self.assertIn('docs', self.mend(project, code=1))
        self.assertEqual((self.tree(away), (project / 'docs').is_symlink()), (before, True))
        (project / 'docs').unlink()
        self.mend(project)
        self.assertEqual(self.named(project), [])

    def test_r8_a_cut_in_the_middle_goes_on(self):
        for number, before in enumerate(('create.run = cut', 'create.files.put = cut', 'real = create.files.put\ncreate.files.put = lambda *a: (real(*a), cut())')):
            project = self.project('tools{}'.format(number))
            write(project, 'check.sh', 'mine', 0o755)
            (project / 'AGENTS.md').unlink()
            self.mend(project, code=-9, before=before)
            self.mend(project)
            self.assertEqual(self.named(project), [], before)
            if not number:
                [kept] = (project / '.git/smff/mended').iterdir()
                self.assertEqual((kept / 'check.sh').read_text(), 'mine')

    def test_r8_smff_itself_is_not_taken_from_a_project_by_an_order_of_the_same_folder(self):
        """`order` cleans what Python keeps after each one: what is left out of the look is taken away there."""
        project = self.project()
        write(project, '.agents/lib/__pycache__/json.pyc', 'x')
        order_files.clean(project, self.fail)
        self.assertFalse((project / '.agents/lib/__pycache__').exists())


if __name__ == '__main__':
    main()
