"""FEAT-021: what `export` gives to a project, and that a project runs nothing of an `rs/` that it has."""
import json
from pathlib import Path
import shlex
import shutil
import unittest

from program_support import BOOT, PROGRAM, ProgramTest, digest, script, source_digest

FILES = [(PROGRAM / name).as_posix() for name in ('run.sh', 'source')]
NOT_INSTALLED = r'\.agents/program/{} is not the one that SMFF installed'


def inventory(project):
    return json.loads((project / '.harness/installed.json').read_text())['files']


def tree(folder):
    return {path.relative_to(folder).as_posix(): path.read_bytes() for path in folder.rglob('*') if path.is_file()}


class ProjectsTest(ProgramTest):
    def setUp(self):
        super().setUp()
        self.script_cargo()
        self.template_ = self.template()
        self.source = source_digest(self.template_)

    def export(self, source, name, *modules):
        project = self.root / name
        self.command(source, BOOT, 'export', project, *(('--modules', *modules) if modules else ()))
        return project

    def program(self, project, code=0, **more):
        return self.command(project, BOOT, 'program', '--version', code=code, **more)

    def said_no(self, project, reason):
        said = self.program(project, code=2)
        self.assertEqual(said.stdout, '')
        self.assertRegex(said.stderr, reason)
        return said.stderr


class PlantedTests(ProjectsTest):
    def test_r2_nothing_of_a_planted_rs_runs_nor_goes_out(self):
        project = self.export(self.template_, 'project', 'fleet,program')
        mark = self.root / 'ran'
        for name in ('build.sh', 'program.sh', 'cargo'):
            script(project / 'rs' / name, f'#!/bin/sh\ntouch {shlex.quote(str(mark))}\n')
        (project / 'rs/inputs').write_text('../outside\n')
        self.command(project, './rs/build.sh')
        self.assertTrue(mark.exists(), 'what is planted leaves its mark when something runs it')
        mark.unlink()
        self.said_no(project, 'this version is not built here')
        self.command(self.template_, './rs/build.sh')
        self.assertEqual(self.program(project).stdout, f'smff {self.source}\n')
        again = self.export(project, 'again', 'program')
        self.assertEqual((again / FILES[1]).read_text(), self.source + '\n', 'the request that the installation had')
        self.assertFalse((again / 'rs').exists())
        self.assertEqual(self.program(again).stdout, f'smff {self.source}\n')
        (project / FILES[1]).unlink()
        self.said_no(project, NOT_INSTALLED.format('source'))
        self.refused(project, 'has no source digest')
        self.assertFalse(mark.exists())

    def test_r2_r3_a_request_that_is_missing_or_is_not_a_digest_runs_nothing(self):
        project = self.export(self.template_, 'project', 'program')
        self.command(self.template_, './rs/build.sh')
        self.program(project)
        request, mark = project / FILES[1], self.root / 'ran'
        planted = script(self.root / 'planted', f'#!/bin/sh\ntouch {shlex.quote(str(mark))}\n')
        for text in (None, '', str(planted), '../planted', f'../{self.source}', self.source[:63], self.source + 'a', f' {self.source}', 'HEAD'):
            with self.subTest(text=text):
                request.unlink(missing_ok=True)
                if text is not None:
                    request.write_text(text + '\n')
                self.said_no(project, NOT_INSTALLED.format('source'))
                self.refused(project, 'has no source digest')  # the launcher too, by itself
        self.assertFalse(mark.exists())

    def test_r3_without_a_tool_of_digests_the_launcher_is_not_run(self):
        project = self.export(self.template_, 'project', 'program')
        self.command(self.template_, './rs/build.sh')
        folder = self.root / 'broken'
        for name in ('sha256sum', 'openssl', 'shasum'):
            script(folder / name, '#!/bin/sh\nexit 1\n')
        path = f'{folder}:{self.env["PATH"]}'
        self.assertIn('the SHA-256 of .agents/program/run.sh cannot be worked out', self.program(project, code=2, PATH=path).stderr)
        said = self.command(self.template_, BOOT, 'export', self.root / 'no', '--modules', 'program', code=1, PATH=path)
        self.assertIn('The digest of the source in rs/ cannot be worked out', said.stderr)

    def test_r3_a_changed_launcher_is_not_run_without_the_inventory_either(self):
        project, mark = self.export(self.template_, 'project', 'program'), self.root / 'ran'
        self.command(self.template_, './rs/build.sh')
        (project / '.harness/installed.json').unlink()
        script(project / FILES[0], f'touch {shlex.quote(str(mark))}\n')
        self.said_no(project, NOT_INSTALLED.format('run.sh'))
        self.assertFalse(mark.exists())
        self.assertEqual(self.program(self.template_).stdout, f'smff {self.source}\n', 'a checkout has no inventory')

    def test_r3_a_project_with_code_in_rs_is_not_a_checkout(self):
        """A clone whose Git ignores the record, and an `rs/` with the names of ours: none of it runs, nor a launcher that was changed."""
        project, mark = self.export(self.template_, 'project', 'insight'), self.root / 'ran'
        self.command(self.template_, './rs/build.sh')
        (project / '.harness/installed.json').unlink()
        leave = f'touch {shlex.quote(str(mark))}\n'
        for name in ('build.sh', 'source.sh'):
            script(project / 'rs' / name, leave)
        (project / 'rs/Cargo.toml').write_text('[workspace]\n')
        (project / 'rs/inputs').touch()
        whole = (project / FILES[0]).read_text()
        for text in (whole, leave + whole):
            (project / FILES[0]).write_text(text)
            self.said_no(project, NOT_INSTALLED.format('run.sh'))
            self.command(project, BOOT, 'on-agent', '--hook-input')
            self.assertFalse(mark.exists())

    def test_r7_the_hook_of_a_checkout_does_not_look_for_its_changes(self):
        """Nobody would read the warning, and to look for it runs a file of `rs/` in each turn."""
        self.command(self.template_, './rs/build.sh')
        mark = self.root / 'ran'
        code = self.template_ / 'rs/source.sh'
        code.write_text(f'touch {shlex.quote(str(mark))}\n' + code.read_text())
        self.command(self.template_, BOOT, 'on-agent', '--hook-input')
        self.assertFalse(mark.exists())

    def test_r7_a_checkout_that_changed_after_its_build_says_so(self):
        warning = 'The source of this checkout changed after its last build'
        self.command(self.template_, './rs/build.sh')
        for name in ('rs/target/local', 'rs/smff/.DS_Store'):
            (self.template_ / name).parent.mkdir(exist_ok=True)
            (self.template_ / name).write_text('not a source')
        self.assertEqual(self.program(self.template_).stderr, '')
        self.edit(self.template_)
        said = self.program(self.template_)
        self.assertEqual(said.stdout, f'smff {self.source}\n')
        self.assertIn(warning, said.stderr)
        self.command(self.template_, './rs/build.sh')
        self.assertEqual(self.program(self.template_).stderr, '')
        code = shlex.quote(str(self.template_ / 'rs/smff/src/main.rs'))
        script(self.root / 'tools/bin/during', f'#!/bin/sh\necho "// an edit meanwhile" >> {code}\n')
        self.command(self.template_, './rs/build.sh')
        self.assertIn(warning, self.program(self.template_).stderr)

    def test_r2_the_list_of_the_source_gives_no_command_to_the_look(self):
        self.command(self.template_, './rs/build.sh')
        mark, inputs = self.root / 'ran', self.template_ / 'rs/inputs'
        inputs.write_text(inputs.read_text() + f'-exec\ntouch\n{mark}\n{{}}\n+\n')
        said = self.program(self.template_)
        self.assertEqual((said.stdout, mark.exists()), (f'smff {self.source}\n', False))
        self.assertIn('Not a plain source path: -exec', said.stderr)
        self.assertIn('changed after its last build', said.stderr)


class ExportTests(ProjectsTest):
    def test_r6_the_launcher_comes_with_any_list_and_needs_the_digest_of_the_source(self):
        """Since FEAT-023 a hook of `insight` is in Rust, and the launcher is of the core. The name `program` stays, for the lists that have it."""
        without = tree(self.export(self.template_, 'without', 'factory'))
        with_it = tree(self.export(self.template_, 'with it', 'factory,program'))
        self.assertEqual(set(with_it) ^ set(without), set())
        self.assertLessEqual({*FILES}, set(without))
        self.assertEqual(sorted(name for name in without if without[name] != with_it[name]), ['.agents/agentic.json', '.harness/installed.json'])
        records = [json.loads(files['.harness/installed.json']) for files in (without, with_it)]
        for record in records:
            record['files'].pop('.agents/agentic.json', None)
        self.assertEqual(*records)
        self.command(self.template_, './rs/build.sh')
        self.assertEqual(self.program(self.root / 'without').stdout, f'smff {self.source}\n')
        (self.template_ / 'rs/link').symlink_to('Cargo.toml')
        for modules in ('factory', 'program', 'none'):
            said = self.command(self.template_, BOOT, 'export', self.root / 'no', '--modules', modules, code=1)
            self.assertIn('Not a plain source path: rs/link', said.stderr)
            self.assertFalse((self.root / 'no').exists())

    def test_r6_without_a_list_both_files_come_and_no_source_nor_executable(self):
        project = self.export(self.template_, 'project')
        self.assertNotIn('modules', json.loads((project / '.agents/agentic.json').read_text()))
        self.assertEqual(sorted(path.relative_to(project).as_posix() for path in (project / PROGRAM).iterdir()), FILES)
        self.assertLess(sum((project / name).stat().st_size for name in FILES) + len('uncommitted\n'), 4000)
        for name in FILES:
            self.assertEqual(inventory(project)[name], {'ownership': 'framework', 'sha256': digest(project / name)})
        self.assertEqual([path for path in project.rglob('*') if path.suffix == '.rs' or path.name in ('rs', 'Cargo.toml')], [])
        self.git(project, 'init', '-q')
        self.assertEqual(self.git(project, 'status', '--porcelain', '--ignored', '-uall', '--', FILES[1]), f'?? {FILES[1]}')

    def test_r1_r6_an_archive_without_git_gives_the_same_request(self):
        shutil.rmtree(self.template_ / '.git')
        self.assertEqual((self.export(self.template_, 'project', 'program') / FILES[1]).read_text(), self.source + '\n')
        self.git(self.root, 'init', '-q')  # a repository of others above it does not have this source
        self.assertEqual((self.export(self.template_, 'other', 'program') / FILES[1]).read_text(), self.source + '\n')

    def test_r4_a_source_without_a_commit_is_said_and_only_its_checkout_builds_it(self):
        (self.template_ / 'rs/target').mkdir()
        (self.template_ / 'rs/target/local').write_text('not a source')
        (self.template_ / 'rs/smff/.DS_Store').write_text('of the Finder')  # nor this one
        project = self.export(self.template_, 'committed', 'program')
        self.assertEqual((project / FILES[1]).read_text(), self.source + '\n')
        settings = self.home / 'settings'
        settings.write_text('[status]\n\tshowUntrackedFiles = no\n')
        for name in ('rs/new.txt', 'rs/ignored.pyc'):  # an ignored file is in the digest too
            (self.template_ / name).write_text('something\n')
            other = self.export(self.template_, name[3:], 'program')
            self.assertEqual((other / FILES[1]).read_text().splitlines()[1:], ['uncommitted'])
            (self.template_ / name).unlink()
        (self.template_ / 'rs/new.txt').write_text('something\n')
        self.env['GIT_CONFIG_GLOBAL'] = str(settings)
        project = self.export(self.template_, 'project', 'program')
        self.env['GIT_CONFIG_GLOBAL'] = '/dev/null'
        source = source_digest(self.template_)
        self.assertEqual((project / FILES[1]).read_text(), f'{source}\nuncommitted\n')
        self.assertIn('Its source had no commit when it was installed', self.said_no(project, 'not built here'))
        clone = self.root / 'clone'
        self.git(self.root, 'clone', '-q', f'file://{self.template_}', clone)
        self.assertIn('it had no commit', self.command(clone, './rs/build.sh', source, code=2).stderr)
        self.command(self.template_, './rs/build.sh')
        self.assertEqual(self.program(project).stdout, f'smff {source}\n')
        shutil.rmtree(self.store)
        self.commit(self.template_)
        self.git(clone, 'pull', '-q')
        self.command(clone, './rs/build.sh', source)
        self.program(project)


if __name__ == '__main__':
    unittest.main()
