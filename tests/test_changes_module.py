"""`changes` as a module (R14): it is small, it needs only `program`, and in a project the launcher runs it with the program that it asks for."""
import json
import os
import platform
import shutil
import subprocess
from unittest import main

from program_support import digest
from test_changes_support import ROOT, ChangesTest

import optional  # noqa: E402

BOOT = '.agents/bootstrap.sh'


class ModuleTest(ChangesTest):
    def boot(self, project, *args, code=0):
        done = self.command('bash', project / BOOT, *args, cwd=self.root, ok=False,
                            env=dict(self.env, HOME=str(self.home), TMPDIR=str(self.tmp), SMFF_PROGRAMS=str(self.root / 'store')))
        self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        return done.stderr if code else done.stdout

    def export(self, modules):
        project = self.root / modules.replace(',', '-')
        self.command(ROOT / BOOT, 'export', project, '--modules', modules, cwd=ROOT)
        self.git('init', '-q', '-b', 'main', cwd=project)
        self.save(cwd=project)
        return project

    def test_r14_it_is_small_and_needs_only_the_program(self):
        entry = optional.catalogue()['changes']
        self.assertEqual((entry['needs'], entry['paths'], entry['settings']), (['program'], ['docs/changes.md'], []))
        self.assertLessEqual((ROOT / 'docs/changes.md').stat().st_size, 8000)

    def test_r14_a_project_runs_it_with_the_program_of_its_version_or_says_what_is_missing(self):
        project = self.export('program,changes')
        self.assertIn('No program was run: this version is not built here', self.boot(project, 'changes', code=2))
        store = self.root / 'store'
        store.mkdir(0o700)
        program = self.probe.parents[1] / 'smff'
        there = store / digest(program)
        shutil.copy(program, there)
        there.chmod(0o500)
        target = subprocess.run(['bash', '-c', '. "$1"; find_store; echo "$target"', '-', project / '.agents/program/run.sh'], capture_output=True, text=True,
                                timeout=20, env=dict(os.environ, SMFF_PROGRAMS=str(store))).stdout.strip()
        self.assertIn(platform.system().lower(), target)
        source = (project / '.agents/program/source').read_text().split()[0]
        (store / f'{source}.{target}').write_text(f'{source}\n{target}\n{there.name}\n')
        self.assertIn('Nothing is seen that waits to enter main', self.boot(project, 'changes'))
        self.write('new file.txt', 'x\n', project)
        said = self.boot(project, 'changes', 'main', '--diff', '--file=new file.txt')
        self.assertIn('+x\n', said)
        self.assertIn('Usage:', self.boot(project, 'changes', '--none', code=1))

    def test_r14_without_the_module_it_is_said_which_one_is_missing(self):
        project = self.export('program')
        self.assertEqual(json.loads((project / '.agents/agentic.json').read_text())['modules'], ['program'])
        self.assertIn("changes needs the module 'changes', which is not installed", self.boot(project, 'changes', code=2))


if __name__ == '__main__':
    main()
