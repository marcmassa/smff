"""The setting up of a new project: in a copy of what was looked at, and in the project only when all of it passed. No real agent program is started."""
import fcntl
import json
import os
import subprocess
import sys
import time
from unittest import main

from create_support import LIB, ROOT, FinishTest, write
from orders_support import CLAUDE_HELP, CODEX_HELP, OrdersTest

import order_record  # noqa: E402
import pending  # noqa: E402


class WholeTests(FinishTest):
    def order(self, project, *more, text):
        words = [sys.executable, str(LIB / 'orders.py'), '--root={}'.format(ROOT), '--folder={}'.format(project), '--may=write', '--minutes=20', '--json', *more]
        done = subprocess.run(words, input=text.encode(), env=self.env, cwd=str(self.root), stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
        self.assertEqual(done.returncode, 0, (done.stdout, done.stderr))
        return json.loads(done.stdout.splitlines()[-1])

    def test_r9_from_the_form_to_ready_with_an_invented_agent_and_two_orders(self):
        self.bin, self.ran = self.root / 'bin', self.root / 'ran'
        self.bin.mkdir()
        self.ran.mkdir()
        (self.bin / 'python3').symlink_to(sys.executable)
        for name, said in (('claude', CLAUDE_HELP), ('codex', CODEX_HELP)):
            OrdersTest.cli(self, name, said)
        self.env['PATH'] = '{}:/usr/bin:/bin'.format(self.bin)
        model = self.brief(self.project('model'))
        drafts = [self.root / 'first', self.root / 'second']
        write(drafts[0], 'PROJECT.md', (model / 'PROJECT.md').read_text())
        write(drafts[0], 'progress/history.md', 'What the agent did.')
        self.agree(model)
        self.rest(model)
        for name in ('README.md', 'DESIGN.md', 'steering/global-conventions.md', 'feature_list.json'):
            write(drafts[1], name, (model / name).read_text())
        for cli in ('claude', 'codex'):
            project = self.make('of ' + cli)
            before = None
            for number, step in enumerate(('brief', 'rest')):
                said = self.step(project)
                self.assertEqual(said['step'], step)
                OrdersTest.does(self, 'import shutil\nshutil.copytree({!r}, os.getcwd(), dirs_exist_ok=True)\nsay()'.format(str(drafts[number])))
                before = self.order(project, *(['--resume={}'.format(before)] if before else ['--cli={}'.format(cli)]), text=said['order'])['id']
                if not number:
                    self.agree(project)
            self.assertEqual(self.step(project)['step'], 'finish')
            self.assertEqual(self.finish(project, clis='claude-code,opencode'), {'root': str(project), 'step': 'done'})
            said = self.step(project)
            self.assertEqual((said['step'], said['left'], said['order'], said['strange']), ('done', None, None, []))
            self.assertEqual((project / 'progress/history.md').read_text(), 'What the agent did.')
            self.assertNotIn('/init', (project / 'progress/current.md').read_text(), 'init wrote the next step')
            self.assertFalse((project / '.git/smff/ready').exists())
        manifest = json.loads((project / '.agents/agentic.json').read_text())
        self.assertEqual(([one['name'] for one in manifest['subagents']], manifest['target_clis'], [one['name'] for one in manifest['steering']]),
                         (['architect-qa', 'implementer'], ['claude-code', 'opencode'], ['global-conventions']))
        self.assertEqual((pending.left(project), (project / 'steering/implementer-patterns.md').exists()), ([], False))
        done = subprocess.run(['bash', './check.sh', '--quiet'], cwd=str(project), env=self.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.assertEqual(done.returncode, 0, done.stdout)
        env = dict(self.env, GIT_AUTHOR_NAME='A', GIT_AUTHOR_EMAIL='a@example.com', GIT_COMMITTER_NAME='A', GIT_COMMITTER_EMAIL='a@example.com')
        self.assertEqual(subprocess.run(['sh', '-c', said['commit']], env=env, stdout=subprocess.DEVNULL).returncode, 0)
        self.assertIsNone(self.step(project)['commit'])
        self.assertEqual(self.command('git', '-C', project, 'status', '--short').stdout, '')

    def test_r9_it_can_be_repeated_when_it_is_ready_and_nothing_else_can(self):
        project = self.ready()
        self.finish(project)
        before = self.files(project)
        self.assertEqual(self.finish(project, clis='codex')['step'], 'done')
        self.assertEqual(self.files(project), before)
        write(project, 'src/main.py', 'x')
        self.assertEqual(self.step(project)['step'], 'done')
        for args in (('--own={}'.format(project),), ('--mend={}'.format(project),), ('--agree={}'.format(project), '--digest=x', '--by=Ana')):
            self.assertIn('create: over: ', self.create(*args, code=2))

    def test_r9_only_at_its_step_with_nothing_strange_and_never_one_handed_over(self):
        project = self.project()
        self.assertIn('create: step: ', self.finish(project, code=2))
        self.brief(project)
        self.assertIn('create: step: ', self.finish(project, code=2))
        self.agree(project)
        self.rest(project)
        planted = write(project, 'json.py', 'x')
        self.assertIn('create: strange: ', self.finish(project, code=2))
        planted.unlink()
        page = (project / 'PROJECT.md').read_text()
        write(project, 'PROJECT.md', page + 'More.')
        self.assertIn('create: step: ', self.finish(project, code=2))
        write(project, 'PROJECT.md', page)
        self.create('--own={}'.format(project))
        self.assertIn('create: own: ', self.finish(project, code=2))

    def test_r13_nothing_of_the_person_is_written_over_nor_committed(self):
        project = self.ready()
        for name in ('notes.md', 'docs/plan.pdf', 'progress/history.md', 'progress/current.md'):
            write(project, name, 'mine: ' + name)
        self.finish(project)
        for name in ('notes.md', 'docs/plan.pdf', 'progress/history.md', 'progress/current.md'):
            self.assertEqual((project / name).read_text(), 'mine: ' + name)
        self.assertNotEqual(self.command('git', '-C', project, 'rev-parse', '--verify', '-q', 'HEAD', ok=False).returncode, 0)
        self.assertEqual(self.command('git', '-C', project, 'remote').stdout, '')

    def test_r10_a_document_of_the_person_with_words_of_the_template_stays_as_it_is(self):
        project = self.ready()
        with (project / 'progress/current.md').open('a') as note:
            note.write('\nWhat the agent did.\n')
        text = (project / 'progress/current.md').read_text()
        self.assertIn('/init', text, 'what the setting up replaces')
        self.assertEqual(self.finish(project)['step'], 'done')
        self.assertEqual((project / 'progress/current.md').read_text(), text)


class FailTests(FinishTest):
    def as_it_was(self, project, said, **more):
        before = self.files(project)
        self.assertRegex(self.finish(project, code=1, **more), said)
        self.assertEqual((self.files(project), self.step(project)['step']), (before, 'finish'))

    def test_r9_when_something_fails_the_project_is_as_it_was(self):
        project = self.ready()
        self.as_it_was(project, 'unknown CLI.*: nope', clis='nope')
        failing = 'real = create.run\ndef run(*a, **b):\n if a[1].endswith({!r}):\n  raise ValueError("it does not pass")\n return real(*a, **b)\ncreate.run = run'
        self.as_it_was(project, 'it does not pass', before=failing.format('check.sh'))
        write(project, 'steering/extra.md', '# Extra\n\n<!-- smff:write More -->\n')
        self.assertEqual(self.step(project)['step'], 'rest', 'also a document that nobody asked for')
        (project / 'steering/extra.md').unlink()
        self.finish(project)

    def test_r9_a_check_that_fails_by_itself_says_why(self):
        project = self.ready()
        before = 'real = create.run\ndef run(*a, **b):\n if a[1].endswith("check.sh"):\n  {}\n return real(*a, **b)\ncreate.run = run'
        self.as_it_was(project, 'FAIL', before=before.format('open(os.path.dirname(a[1]) + "/.agents/agentic.json", "w").write("{broken")'))
        self.as_it_was(project, 'changed a document', before=before.format('open(os.path.dirname(a[1]) + "/README.md", "a").write("More.")'))
        self.as_it_was(project, 'took out files of SMFF', before=before.format('os.unlink(os.path.dirname(a[1]) + "/AGENTS.md")'))

    def test_r9_a_turn_that_does_not_come(self):
        project, temporary = self.ready(), self.root / 'tmp'
        folder = temporary / 'harness-checks-{}'.format(os.getuid())
        folder.mkdir(parents=True, mode=0o700)
        with open(folder / 'checks.gate', 'w') as gate:
            (folder / 'checks.gate').chmod(0o600)
            fcntl.flock(gate, fcntl.LOCK_EX)
            self.as_it_was(project, 'no free checks slot', env=dict(self.env, TMPDIR=str(temporary), HARNESS_CHECK_WAIT_SECONDS='1'))
        self.finish(project)

    def test_r12_with_an_order_that_runs_it_does_not_begin(self):
        project = self.ready()
        turn = order_record.lock(order_record.place(project / '.git', make=True), project, 'o-1', 'write', [])
        try:
            self.as_it_was(project, 'an order already runs')
        finally:
            fcntl.flock(turn, fcntl.LOCK_UN)
            os.close(turn)

    def test_r12_an_order_that_begins_in_the_middle_finds_the_folder_taken(self):
        project = self.ready()
        self.bin, self.ran = self.root / 'bin', self.root / 'ran'
        self.bin.mkdir()
        self.ran.mkdir()
        (self.bin / 'python3').symlink_to(sys.executable)
        OrdersTest.cli(self, 'claude', CLAUDE_HELP)
        OrdersTest.does(self, 'say()')
        self.env['PATH'] = '{}:/usr/bin:/bin'.format(self.bin)
        words = [sys.executable, str(LIB / 'orders.py'), '--root={}'.format(ROOT), '--folder={}'.format(project), '--cli=claude', '--may=write']
        code = 'import subprocess\ndone = subprocess.run({!r}, input=b"x", stderr=subprocess.PIPE)\nopen({!r}, "wb").write(done.stderr)'.format(words, str(self.root / 'said'))
        self.finish(project, before=self.after_the_look(code))
        self.assertIn('an order already runs', (self.root / 'said').read_text())
        self.assertFalse((self.ran / 'calls').exists())


class PlantedTests(FinishTest):
    def test_r8_what_is_planted_after_the_look_is_not_run_and_it_is_not_ready(self):
        project, ran = self.ready(), self.root / 'ran'
        code = '\n'.join(['open({!r}, "w").write({!r})'.format(str(project / name), 'open({!r}, "w")\n'.format(str(ran))) for name in ('json.py', '.agents/lib/argparse.py', '.agents/lib/stat.py')] + [
            'open({!r}, "w").write("touch {}")'.format(str(project / name), ran) for name in ('check.sh', '.agents/bootstrap.sh', '.agents/lib/bootstrap-common.sh')] + [
            'open({!r}, "a").write("[core]\\n\\tfsmonitor = touch {}; false\\n")'.format(str(project / '.git/config'), ran)])
        self.assertIn('create: strange: ', self.finish(project, code=2, cwd=project, before=self.after_the_look(code)))
        self.assertFalse(ran.exists())
        said = self.step(project)
        self.assertEqual((said['step'], len(said['strange'])), ('finish', 7))
        self.assertFalse((project / '.claude').exists(), 'nothing was put')
        for name in ('json.py', '.agents/lib/argparse.py', '.agents/lib/stat.py'):
            (project / name).unlink()
        self.create('--mend={}'.format(project))
        self.command('git', 'config', '--file', project / '.git/config', '--unset', 'core.fsmonitor')
        self.finish(project)
        self.assertEqual((self.step(project)['step'], ran.exists()), ('done', False))

    def while_put(self, code):
        """`code` runs when the first file was put in the project."""
        return 'real, done = create.files.put, []\ndef put(root, name, *a):\n real(root, name, *a)\n if not done and not name.startswith(".git/"):\n  done.append(1)\n  {}\ncreate.files.put = put'.format(code.replace('\n', '\n  '))

    def test_r8_what_changes_while_the_files_are_put_is_not_written_over(self):
        for number, (planted, said) in enumerate((('json.py', 'strange'), ('docs/sdd.md', 'strange'), ('opencode.json', 'moved'), ('.git/smff/ready/opencode.json', 'moved'))):
            project = self.ready('tools{}'.format(number))
            code = 'open({!r}, "w").write("mine")'.format(str(project / planted))
            self.assertIn('create: {}: '.format(said), self.finish(project, code=2, clis='claude-code,opencode', before=self.while_put(code)), planted)
            self.assertEqual(((project / planted).read_text(), self.step(project)['step']), ('mine', 'finish'))
            self.assertEqual((project / 'opencode.json').exists(), number < 3)
        project = self.ready('changed')
        manifest = project / '.agents/agentic.json'
        before = 'real = create.files.get\ndef get(root, name):\n if name == ".git/smff/ready/.agents/agentic.json" and "will" in open(root + "/.git/smff/create.json").read():\n  open({!r}, "w").write("mine")\n return real(root, name)\ncreate.files.get = get'.format(str(manifest))
        self.assertIn('create: moved: ', self.finish(project, code=2, before=before))
        self.assertEqual(manifest.read_text(), 'mine')

    def test_r13_an_empty_folder_where_a_file_goes_is_named(self):
        project = self.ready()
        (project / '.claude/settings.json').mkdir(parents=True)
        for _ in range(2):
            self.assertIn('.claude/settings.json', self.finish(project, code=1))
            self.assertEqual(self.step(project)['step'], 'finish')
        (project / '.claude/settings.json').rmdir()
        self.finish(project)
        self.assertEqual(self.step(project)['step'], 'done')

    def test_r7_the_page_that_is_put_is_the_one_that_was_agreed(self):
        project = self.ready()
        page = project / 'PROJECT.md'
        good = page.read_text()
        page.write_text(good + 'And more.\n')
        before = """n, look, page = [], create.files.look, create.files.page
def looked(*a):
 said = look(*a)
 if not n: open({0!r}, 'w').write({1!r})
 return said
def paged(*a):
 said = page(*a)
 if not n: n.append(1); open({0!r}, 'w').write({2!r})
 return said
create.files.look, create.files.page = looked, paged""".format(str(page), good, good + 'And more.\n')
        self.assertIn('create: step: ', self.finish(project, code=2, before=before))
        self.assertEqual(self.step(project)['step'], 'agree')

    def test_r8_the_copy_takes_nothing_from_the_template_of_the_person(self):
        project = self.ready()
        write(self.root, 'home/template/hooks/pre-commit', 'exit 1', 0o755)
        write(self.root, 'home/.gitconfig', '[init]\n\ttemplateDir = {}\n'.format(self.root / 'home/template'))
        before = 'real = create.run\ndef run(*a, **b):\n if a[1].endswith("check.sh"):\n  assert not os.path.exists(os.path.dirname(a[1]) + "/.git/hooks/pre-commit"), "a hook"\n return real(*a, **b)\ncreate.run = run'
        self.finish(project, before=before, env=dict(self.env, HOME=str(self.root / 'home')))

    def test_r12_a_check_that_goes_on_alone_keeps_the_turn(self):
        project = self.ready()
        before = 'real = create.run\ndef run(*a, **b):\n return real("sh", "-c", "kill -9 $PPID; sleep 5", **b) if a[1].endswith({!r}) else real(*a, **b)\ncreate.run = run'
        for number, name in enumerate(('check.sh', 'bootstrap.sh')):
            self.finish(project, code=-9, before=before.format(name))
            self.assertIn('an order already runs', self.finish(project, code=1))
            time.sleep(6)

    def test_r8_a_file_that_changes_between_the_look_and_the_copy_is_not_taken(self):
        project = self.ready()
        before = 'real = create.files.look\ndef look(*a):\n said = real(*a)\n open({!r}, "a").write("exit 0")\n return said\ncreate.files.look = look'.format(str(project / 'check.sh'))
        self.assertIn('create: strange: ', self.finish(project, code=2, before=before + '\ncreate.run = cut'))

    def test_r8_a_link_planted_where_a_file_goes_is_not_followed(self):
        for number, (name, target) in enumerate((('.claude', 'folder'), ('.codex/hooks.json', 'file'))):
            project, away = self.ready('tools{}'.format(number)), self.root / 'away{}'.format(number)
            write(away, 'file', 'of another')
            (away / 'folder').mkdir()
            code = 'os.makedirs(os.path.dirname({0!r}), exist_ok=True)\nos.symlink({1!r}, {0!r})'.format(str(project / name), str(away / target))
            before = self.tree(away)
            self.assertNotEqual(self.finish_any(project, self.after_the_look(code)), 0)
            self.assertEqual((self.tree(away), (project / name).is_symlink(), self.step(project)['step']), (before, True, 'finish'))
            (project / name).unlink()
            self.finish(project)
            self.assertEqual(self.step(project)['step'], 'done')

    def finish_any(self, project, before):
        done = subprocess.run(self.words('--finish={}'.format(project), '--clis=claude-code,codex', before=before), env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        return done.returncode

    def test_r13_a_document_that_the_person_changes_meanwhile_stays_and_is_checked_the_next_time(self):
        project = self.ready()
        code = 'open({!r}, "a").write("And this.\\n")'.format(str(project / 'README.md'))
        self.assertIn('create: moved: ', self.finish(project, code=2, before=self.after_the_look(code)))
        self.assertIn('And this.', (project / 'README.md').read_text())
        self.assertFalse((project / '.claude').exists(), 'nothing was put')
        self.finish(project)
        self.assertIn('And this.', (project / 'README.md').read_text())

    def test_r8_what_python_kept_there_is_neither_run_nor_left(self):
        project = self.ready()
        write(project, '.agents/lib/__pycache__/json.cpython-313.pyc', 'x')
        self.finish(project)
        self.assertFalse((project / '.agents/lib/__pycache__').exists())

    def test_r9_nothing_that_is_made_names_the_copy_where_it_was_made(self):
        found = self.finished()
        self.assertEqual([name for name, (data, _) in found.items() if b'smff/ready' in data], [])
        self.assertTrue(found['.agents/bootstrap.sh'][1])


if __name__ == '__main__':
    main()
