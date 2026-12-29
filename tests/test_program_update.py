"""FEAT-021: the updates of a project bring the launcher and the request, and what is not of its inventory is not run."""
import json
from pathlib import Path
import shlex
import signal
import subprocess
import sys
import unittest

from program_support import PROGRAM, ROOT, digest, script, source_digest
from test_program_projects import FILES, NOT_INSTALLED, ProjectsTest, inventory, tree
from test_update import KILLED

LIB = ROOT / '.agents/lib'


def content(project):
    return {name: data for name, data in tree(project).items() if not name.startswith('.harness/')}


class UpdateTest(ProjectsTest):
    def setUp(self):
        super().setUp()
        self.command(self.template_, './rs/build.sh')
        self.release = self.export(self.template_, 'release')

    def update(self, operation, project, *args, release=None, code=0):
        return self.command(self.root, sys.executable, LIB / 'update.py', '--release', release or self.release, operation, project, *args, code=code)

    def plan(self, project, *args, **more):
        return json.loads(self.update('plan', project, '--json', *args, **more).stdout)

    def apply(self, project, *args, **more):
        plan = self.plan(project, *args, **more)
        return json.loads(self.update('apply', project, '--plan', plan['plan_digest'], *args, **more).stdout)

    def next_release(self):
        """A version whose launcher and source are others."""
        with (self.template_ / FILES[0]).open('a') as launcher:
            launcher.write('# the next version\n')
        self.edit(self.template_)
        self.commit(self.template_)
        self.command(self.template_, './rs/build.sh')
        return self.export(self.template_, 'next'), source_digest(self.template_)


class ModuleTests(UpdateTest):
    def test_r6_a_list_with_or_without_the_module_has_the_launcher(self):
        project = self.export(self.template_, 'project', 'factory')
        before = content(project)
        for modules in ('factory,program', 'factory'):
            self.apply(project, '--modules', modules)
            self.assertEqual(self.program(project).stdout, f'smff {self.source}\n')
            self.assertEqual({name: inventory(project)[name]['sha256'] for name in FILES}, {name: digest(project / name) for name in FILES})
            self.assertEqual({name for name, data in content(project).items() if data != before[name]} - {'.agents/agentic.json'}, set())
        self.update('restore', project)
        self.update('restore', project)
        self.assertEqual(content(project), before)
        self.program(project)

    def test_r3_a_launcher_that_is_another_is_a_conflict_and_is_not_run(self):
        project = self.export(self.template_, 'project', 'factory')
        mark = self.root / 'ran'
        old = script(project / FILES[0], f'touch {shlex.quote(str(mark))}\n')
        self.command(project, 'bash', old)
        self.assertTrue(mark.exists(), 'the old launcher leaves its mark when something runs it')
        mark.unlink()
        # A version that changes none of them is not stopped (R7 of FEAT-023): it is a conflict, and nothing of it is run.
        self.assertEqual(self.apply(project)['conflicts'], [FILES[0]])
        self.said_no(project, NOT_INSTALLED.format('run.sh'))
        self.update('keep', project, FILES[0])
        self.assertEqual(self.apply(project)['conflicts'], [])
        self.said_no(project, NOT_INSTALLED.format('run.sh'))
        self.assertFalse(mark.exists())

    def test_r3_accepting_the_conflict_gives_the_launcher_that_answers(self):
        project = self.export(self.template_, 'project', 'program')
        with (project / FILES[0]).open('a') as launcher:
            launcher.write('# changed here\n')
        self.said_no(project, NOT_INSTALLED.format('run.sh'))
        plan = self.plan(project)
        self.assertEqual([item['path'] for item in plan['actions'] if item['action'] == 'conflict'], [FILES[0]])
        self.assertEqual(self.apply(project)['conflicts'], [FILES[0]])
        self.said_no(project, NOT_INSTALLED.format('run.sh'))
        self.update('accept', project, FILES[0])
        self.program(project)
        self.apply(project)
        self.program(project)
        # Another writer of JSON gives another form to the inventory, not another content.
        record = project / '.harness/installed.json'
        record.write_text(json.dumps(json.loads(record.read_text())))
        self.program(project)


class CutTests(UpdateTest):
    def killed(self, project, release, function, call):
        plan = self.plan(project, release=release)['plan_digest']
        result = subprocess.run([sys.executable, '-c', KILLED, str(LIB), function, str(call), '--release', str(release), 'apply', str(project),
                                 '--plan', plan], env=self.env, capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, -signal.SIGKILL, result.stdout + result.stderr)

    def test_r3_r5_an_update_that_was_cut_runs_nothing_until_it_is_undone(self):
        project = self.export(self.template_, 'project')
        before = content(project)
        release, source = self.next_release()
        changes = [item['path'] for item in self.plan(project, release=release)['actions'] if item['action'] == 'replace']
        self.assertEqual(changes, FILES)
        # Before the second file, and before the inventory, when both are the new ones.
        cuts = [('_mutate', 2, 'run.sh'), ('_write_json', None, 'run.sh')]
        for function, call, name in cuts:
            with self.subTest(function=function):
                self.killed(project, release, function, call or self.inventory_write(project, release))
                self.assertIn('# the next version', (project / FILES[0]).read_text())
                self.said_no(project, NOT_INSTALLED.format(name))
                self.update('restore', project)
                self.assertEqual(content(project), before)
                self.assertEqual(self.program(project).stdout, f'smff {self.source}\n')
        self.apply(project, release=release)
        self.assertEqual(self.program(project).stdout, f'smff {source}\n')
        self.update('restore', project)
        self.assertEqual(self.program(project).stdout, f'smff {self.source}\n', 'going back asks for the program of then')

    def inventory_write(self, project, release):
        """Which write of JSON is that of the inventory: seen in a copy."""
        copy = self.export(self.template_.parent / 'release', 'copy')
        code = ('import sys; sys.path.insert(0, sys.argv[1]); import update, update_journal; real = update_journal._write_json; names = []\n'
                'def write(path, value): names.append(path.name); return real(path, value)\n'
                'update_journal._write_json = write; code = update.main(sys.argv[2:]); print("\\n" + " ".join(names)); sys.exit(code)')
        plan = self.plan(copy, release=release)['plan_digest']
        said = self.command(self.root, sys.executable, '-c', code, LIB, '--release', release, 'apply', copy, '--plan', plan)
        return said.stdout.splitlines()[-1].split().index('installed.json') + 1


if __name__ == '__main__':
    unittest.main()
