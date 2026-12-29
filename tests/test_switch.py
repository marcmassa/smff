"""FEAT-023, R6 to R9. An update that brings a command in Rust, and the way back.

`on-agent` goes from Python to Rust between two small versions of SMFF, made here from this checkout: the one of before has a Python that
writes one line, and the one of after a program, which is a script, that writes another. A third has another launcher and another source.
"""
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import unittest
from unittest import mock

from program_support import BOOT, ProgramTest, ROOT, digest, finish, source_digest, start

LIB = ROOT / '.agents/lib'
sys.path.insert(0, str(LIB))
import update_text  # noqa: E402
RUN, SOURCE = '.agents/program/run.sh', '.agents/program/source'
CATALOGUE, BOOTSTRAP, PYTHON = '.agents/schemas/modules.json', '.agents/bootstrap.sh', '.agents/lib/agent_events.py'
TOGETHER = (BOOTSTRAP, RUN, SOURCE, CATALOGUE)
GUIDE = 'docs/framework-map.md'  # of the core, and after the launcher in the order of the names
LOG = '.harness/lines'  # where both write, in place of the log
EVENT = '{"hook_event_name": "SessionStart", "session_id": "1"}'
OLD = '''"""It writes a line, as the Python that this version still has."""
import sys


def main(argv):
    with open(argv[-1] + '/{}', 'a') as log:
        log.write('python\\n')
'''.format(LOG)
IN_PYTHON = '''    on-agent)
        shift
        python3 "$BOOTSTRAP_LIB/optional.py" --report insight agent_events "$@" --root "$ROOT_DIR" >/dev/null 2>&1
        exit 0
        ;;
'''
SERVED = re.compile(r'(?ms)^    on-agent\)\n.*?^        ;;\n')  # what serves it in `bootstrap.sh`
[IN_RUST] = SERVED.findall((ROOT / BOOTSTRAP).read_text())
PROGRAM = '''#!/bin/sh
[ "$1" != --version ] || {{ echo "smff {0}"; exit; }}
for root; do :; done
echo "program {0}" >> "$root/{1}"
'''
# It stops an update before the write of that number, so between them all, after each one.
CUT = '''
import os, signal, sys
sys.path.insert(0, sys.argv[1])
import update
left, project = int(sys.argv[2]), sys.argv[3]
def seen(event, args):
    global left
    writes = event in ('os.rename', 'os.remove', 'os.rmdir', 'os.mkdir', 'os.link', 'os.symlink', 'os.truncate') or \\
        event == 'open' and isinstance(args[2], int) and args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT)
    if writes and str(args[0]).startswith(project):
        left -= 1
        if not left:
            os.kill(os.getpid(), signal.SIGKILL)
sys.addaudithook(seen)
sys.exit(update.main(sys.argv[4:]))
'''
made = None


def tree(folder, skip=()):
    """All that a folder has: bytes and rights of each file, and where each link goes."""
    return {path.relative_to(folder).as_posix(): os.readlink(path) if path.is_symlink() else (path.read_bytes(), path.stat().st_mode & 0o777)
            for path in sorted(folder.rglob('*')) if (path.is_symlink() or path.is_file())
            and not path.relative_to(folder).as_posix().startswith(('.git/', *skip))}


def content(project):
    return tree(project, ('.harness/backups', LOG))


class Versions(ProgramTest):
    """Made once for the whole suite: the three releases, and a project of before for each list of modules."""

    def runTest(self):
        pass

    def make(self):
        self.setUp()
        self.checkout_ = self.template()
        self.serve(IN_PYTHON, True)
        self.before = self.export('before')
        self.projects = {names: self.export(names, names) for names in ('insight,program', 'insight', 'factory')}
        self.serve(IN_RUST, False)
        self.source = {'after': self.edit(self.checkout_)}
        self.commit(self.checkout_)
        self.after = self.export('after')
        self.projects['later'] = self.export('later', 'insight')
        with (self.checkout_ / RUN).open('a') as launcher:
            launcher.write('# the next version\n')
        with (self.checkout_ / GUIDE).open('a') as guide:
            guide.write('The next version.\n')
        self.source['next'] = self.edit(self.checkout_, 'the next')
        self.commit(self.checkout_)
        self.next = self.export('next')
        self.git(self.checkout_, 'checkout', '-q', 'HEAD~1')
        return self

    def serve(self, lines, python):
        """This checkout, with `on-agent` in one of the two languages, whichever it has now."""
        path = self.checkout_ / BOOTSTRAP
        text, count = SERVED.subn(lambda _found: lines, path.read_text())
        self.assertEqual(count, 1)
        path.write_text(text)
        path = self.checkout_ / CATALOGUE
        catalogue = json.loads(path.read_text())
        paths = [name for name in catalogue['modules']['insight']['paths'] if name != PYTHON]
        catalogue['modules']['insight']['paths'] = paths + [PYTHON] * python
        catalogue['modules']['program']['paths'] = ['.agents/program/'] * python
        path.write_text(json.dumps(catalogue, indent=2) + '\n')
        if python:
            (self.checkout_ / PYTHON).write_text(OLD)
        else:
            (self.checkout_ / PYTHON).unlink(missing_ok=True)
        self.commit(self.checkout_)

    def export(self, name, modules=None):
        self.command(self.checkout_, BOOT, 'export', self.root / name, *(['--modules', modules] if modules else []))
        return self.root / name


def setUpModule():
    global made
    versions = Versions()
    unittest.addModuleCleanup(versions.doCleanups)
    made = versions.make()


class SwitchTest(ProgramTest):
    def project(self, names='insight,program', name='project'):
        shutil.rmtree(self.root / name, ignore_errors=True)
        return Path(shutil.copytree(made.projects[names], self.root / name, symlinks=True))

    def have(self, version='after'):
        """The store with the program of a version, as `build.sh` or `program --take` leave it."""
        source = made.source[version]
        self.store.mkdir(mode=0o700, parents=True, exist_ok=True)
        path = self.root / 'program'
        path.write_text(PROGRAM.format(source, LOG))
        name = self.store / digest(path)
        shutil.move(path, name)
        name.chmod(0o500)
        (self.store / f'{source}.{self.target()}').write_text(f'{source}\n{self.target()}\n{name.name}\n')
        return name

    def target(self):
        return self.command(ROOT, 'bash', '-c', f'. {RUN}; find_store; echo "$target"').stdout.strip()

    def update(self, operation, project, *args, release=None, code=0):
        return self.command(self.root, sys.executable, LIB / 'update.py', '--release', release or made.after, operation, project, *args, code=code)

    def plan(self, project, *args, **more):
        return json.loads(self.update('plan', project, '--json', *args, **more).stdout)

    def apply(self, project, *args, code=0, **more):
        plan = self.plan(project, *args, **more)
        said = self.update('apply', project, '--plan', plan['plan_digest'], *args, code=code, **more)
        return said.stderr if code else json.loads(said.stdout)

    def lines(self, project):
        """What `on-agent` writes now. It never says a word nor fails."""
        log = project / LOG
        log.unlink(missing_ok=True)
        process = start(project, [BOOT, 'on-agent', '--hook-input', '--agent', 'claude-code'], self.env)
        self.assertEqual((finish(process, 20), process.returncode), (('', ''), 0))
        return log.read_text().splitlines() if log.exists() else []

    def rust(self, version='after'):
        return ['program ' + made.source[version]]

    def about_rust(self, plan):
        return [note for note in plan.get('notes', ()) if 'Rust' in note]


class KnownTests(SwitchTest):
    def test_r6_the_plan_says_that_the_program_is_not_here_and_the_two_ways(self):
        project = self.project()
        before = tree(project)
        [note] = self.about_rust(self.plan(project))
        self.assertIn(PYTHON, note)
        self.assertIn('this version is not built here', note)
        self.assertIn('./rs/build.sh {}'.format(made.source['after']), note)
        offered = any(line.startswith(self.target() + ' ') for line in (ROOT / 'rs/targets.txt').read_text().splitlines())
        self.assertIn(('./rs/build.sh --pack={}' if offered else 'There is no file for {} yet').format(self.target()), note)
        self.assertNotIn('\n', note)
        self.assertIn(note, self.update('plan', project).stdout.splitlines(), 'also for who reads it')
        self.assertEqual((tree(project), self.store.exists()), (before, False), 'a plan writes nothing')
        self.assertEqual(self.about_rust(self.apply(project)), [note], 'and it is said again when it is done')
        self.assertEqual(self.lines(project), [])
        self.have()
        self.assertEqual(self.lines(project), self.rust(), 'the program can also come later')

    def test_r6_with_the_program_nothing_is_said_and_with_a_wrong_one_it_is(self):
        project = self.project()
        program = self.have()
        self.assertEqual(self.about_rust(self.plan(project)), [])
        program.chmod(0o700)
        with program.open('a') as file:
            file.write(f'touch {shlex.quote(str(self.root / "ran"))}\n')
        self.assertIn('which was changed', self.about_rust(self.plan(project))[0])
        self.assertFalse((self.root / 'ran').exists())

    def test_r6_the_file_is_taken_in_the_checkout_before_the_update(self):
        project, source = self.project(), made.source['after']
        file = self.root / 'smff-file'
        file.write_text(PROGRAM.format(source, LOG))
        self.command(made.checkout_, BOOT, 'program', f'--take={file}', f'--source={source}', f'--target={self.target()}', f'--digest={digest(file)}')
        self.assertEqual(self.about_rust(self.plan(project)), [])
        self.apply(project)
        self.assertEqual(self.lines(project), self.rust())

    def test_r6_a_program_that_fails_or_hangs_is_as_none(self):
        project = self.project()
        for name, end in (('fails', 'exit 1'), ('hangs', 'exec sleep 60')):
            with self.subTest(name):
                program = self.root / name
                program.write_text(f'#!/bin/sh\n{end}\n')
                program.chmod(0o500)
                self.have()
                shutil.copy2(program, self.store / digest(program))
                receipt = self.store / f'{made.source["after"]}.{self.target()}'
                receipt.write_text(f'{made.source["after"]}\n{self.target()}\n{digest(program)}\n')
                self.assertEqual(len(self.about_rust(self.plan(project))), 1)

    def test_r6_the_program_does_not_wait_for_what_the_person_types(self):
        project, source, program = self.project(), made.source['after'], self.root / 'reads'
        program.write_text(f'#!/bin/sh\ncat\necho "smff {source}"\n')
        self.have()
        shutil.copy2(program, self.store / digest(program))
        (self.store / digest(program)).chmod(0o500)
        (self.store / f'{source}.{self.target()}').write_text(f'{source}\n{self.target()}\n{digest(program)}\n')
        reader, writer = os.pipe()  # nobody writes in it, and it has no end
        self.addCleanup(os.close, writer)
        process = subprocess.Popen([sys.executable, LIB / 'update.py', '--release', made.after, 'plan', project, '--json'], env=self.env, stdin=reader,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
        os.close(reader)
        self.assertEqual(self.about_rust(json.loads(finish(process)[0])), [])

    def test_r6_only_who_can_use_the_command_is_told(self):
        project = self.project('factory')
        self.assertEqual(self.about_rust(self.plan(project)), [])
        self.assertIn(PYTHON, self.about_rust(self.plan(project, '--modules', 'factory,insight'))[0], 'it was never here, but it comes in Rust')
        self.assertNotIn('notes', self.apply(project))
        self.assertEqual(self.lines(project), [])
        self.assertEqual(self.about_rust(self.plan(project)), [])
        leaves = self.project(name='leaves')
        self.assertEqual(self.about_rust(self.plan(leaves, '--modules', 'program')), [], 'its module goes with this update')
        (leaves / PYTHON).write_text('# of the person')
        self.assertEqual(self.apply(leaves, '--modules', 'program')['conflicts'], [PYTHON], 'and it is a conflict as any other')
        self.assertEqual(len(self.about_rust(self.plan(project, '--modules', 'factory,insight'))), 1)

    def test_r7_what_was_left_of_a_module_that_went_is_not_another_switch(self):
        project = self.project()
        (project / PYTHON).write_text('# of the person')
        self.apply(project, '--modules', 'program')
        for release in (made.next, made.after, made.next):
            self.assertEqual(self.apply(project, release=release)['conflicts'], [PYTHON], 'it is told as any other, and stops nothing')
        self.assertEqual((project / PYTHON).read_text(), '# of the person')
        with (project / RUN).open('a') as launcher:
            launcher.write('# of the person')
        said = self.apply(project, release=made.after, code=1)
        self.assertIn('nothing was changed: this version changes', said)
        self.assertNotIn(PYTHON, said)

    def test_r7_a_file_of_the_core_that_was_a_conflict_before_its_switch_stops_it(self):
        project, path, record = self.project(), '.agents/lib/of_the_core.py', '.harness/installed.json'
        (project / path).write_text('# of the person')
        said = json.loads((project / record).read_text())
        said['files'][path], said['conflicts'] = {'ownership': 'framework', 'sha256': '0' * 64}, [path]
        (project / record).write_text(json.dumps(said))
        with mock.patch.object(update_text, 'SWITCHED', (path,)):
            self.assertIn(path, update_text.switch(project.resolve(), made.after, self.plan(project))[1])
        self.assertIn(path, self.apply(project)['conflicts'], 'one that only leaves stops nothing')

    def test_r6_a_module_that_comes_by_the_manifest_is_told_too(self):
        project, manifest = self.project('factory'), '.agents/agentic.json'
        self.apply(project)
        text = json.loads((project / manifest).read_text())
        text['modules'].append('insight')
        (project / manifest).write_text(json.dumps(text))
        [note] = self.about_rust(self.plan(project))
        self.assertIn('./rs/build.sh ' + made.source['after'], note)
        self.assertEqual(self.about_rust(self.apply(project)), [note])
        self.assertEqual(self.about_rust(self.plan(project)), [], 'nothing of it comes now')

    def test_r6_another_source_says_nothing_to_who_has_no_command_in_rust(self):
        project = self.project('factory')
        self.apply(project)
        self.assertEqual(self.about_rust(self.plan(project, release=made.next)), [])
        self.assertEqual(len(self.about_rust(self.plan(project, '--modules', 'factory,insight', release=made.next))), 1)

    def test_r6_no_file_is_promised_for_a_computer_where_the_program_was_not_run(self):
        targets, project = made.checkout_ / 'rs/targets.txt', self.project()
        whole = targets.read_text()
        self.addCleanup(targets.write_text, whole)
        for text, offered in ((f'{self.target()} a-name 2026-01-01 this one\n', True), (whole.replace(self.target(), 'another'), False)):
            targets.write_text(text)
            said = self.command(self.root, sys.executable, made.checkout_ / '.agents/lib/update.py', '--release', made.after, 'plan', project, '--json')
            [note] = self.about_rust(json.loads(said.stdout))
            self.assertIn('./rs/build.sh ' + made.source['after'], note)
            self.assertEqual('--pack=' + self.target() in note, offered, note)
            self.assertEqual(f'no file for {self.target()} yet' in note, not offered, note)

    def test_r6_the_program_of_a_later_version_is_another(self):
        project = self.project('later')
        self.have()
        self.assertEqual(self.lines(project), self.rust())
        self.assertEqual(self.about_rust(self.plan(project)), [])
        [note] = self.about_rust(self.plan(project, release=made.next))
        self.assertIn('./rs/build.sh ' + made.source['next'], note)
        self.have('next')
        self.assertEqual(self.about_rust(self.plan(project, release=made.next)), [])
        self.apply(project, release=made.next)
        self.assertEqual(self.lines(project), self.rust('next'))

    def test_r6_a_source_without_a_commit_is_built_where_it_is(self):
        release = Path(shutil.copytree(made.after, self.root / 'release'))
        (release / SOURCE).write_text(made.source['after'] + '\nuncommitted\n')
        record = json.loads((release / '.harness/installed.json').read_text())
        record['files'][SOURCE]['sha256'] = digest(release / SOURCE)
        (release / '.harness/installed.json').write_text(json.dumps(record))
        [note] = self.about_rust(self.plan(self.project(), release=release))
        self.assertNotIn('./rs/build.sh ' + made.source['after'], note)
        self.assertRegex(note, r'\./rs/build\.sh[ .]')


class ReturnTests(SwitchTest):
    def works(self, project):
        """The commands of before, in a computer with no Rust and no program."""
        self.assertFalse(self.store.exists())
        self.assertEqual(self.lines(project), ['python'])
        self.assertIn('framework ', self.command(project, BOOT, 'version').stdout)
        self.command(project, BOOT, 'brief')

    def setUp(self):
        super().setUp()
        folder = self.root / 'no rust'
        for name in ('cargo', 'rustc'):
            path = folder / name
            path.parent.mkdir(exist_ok=True)
            path.write_text(f'#!/bin/sh\ntouch {shlex.quote(str(self.root / "rust"))}\nexit 1\n')
            path.chmod(0o755)
        self.env['PATH'] = f'{folder}:{self.env["PATH"]}'
        self.addCleanup(lambda: self.assertFalse((self.root / 'rust').exists()))

    def test_r9_update_restore_returns_the_commands_without_the_program(self):
        for names in ('insight,program', 'insight', 'factory'):
            with self.subTest(names):
                project = self.project(names)
                before = content(project)
                self.apply(project)
                self.assertEqual(self.lines(project), [])
                self.update('restore', project)
                self.assertEqual(content(project), before)
                if 'insight' in names:
                    self.works(project)

    def test_r9_another_clone_returns_by_git(self):
        project = self.project()
        self.git(project, 'init', '-q')
        self.commit(project)
        self.apply(project)
        self.commit(project)
        clone = self.root / 'clone'
        self.git(self.root, 'clone', '-q', f'file://{project}', clone)
        self.assertEqual(self.lines(clone), [])
        for back in (('checkout', '-q', 'HEAD~1'), ('checkout', '-q', '-'), ('revert', '--no-edit', 'HEAD')):
            self.git(clone, *back)
            if back[-1] != '-':
                self.works(clone)
        self.assertEqual(self.git(clone, 'diff', '--name-only', 'HEAD~2', 'HEAD'), '')


if __name__ == '__main__':
    unittest.main()
