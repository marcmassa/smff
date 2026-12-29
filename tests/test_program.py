"""FEAT-021: an explicit offline build and the program a project requests."""
import json
import stat
import unittest

from program_support import BOOT, PROGRAM, ROOT, ProgramTest, digest, source_digest


class ProgramTests(ProgramTest):
    def setUp(self):
        super().setUp()
        self.share_crates(self.home / '.cargo')

    def export(self):
        project = self.root / 'example project'
        self.command(ROOT, BOOT, 'export', project, '--modules', 'program')
        self.assertFalse(self.store.exists())
        return project

    def test_r1_r7_build_publishes_the_version_of_the_copied_source(self):
        checkout = self.checkout('checkout')
        (checkout / 'rs/target').mkdir()
        (checkout / 'rs/target/local').write_text('not a source file')
        (checkout / 'pages').mkdir()
        (checkout / 'pages/start.html').write_text('a page')
        with (checkout / 'rs/inputs').open('a') as inputs:
            inputs.write('pages/start.html\n')
        expected = source_digest(checkout)
        self.command(checkout, './rs/build.sh')
        self.assertEqual((checkout / PROGRAM / 'source').read_text(), expected + '\n')
        [receipt] = self.store.glob(expected + '.*')
        source, target, binary = receipt.read_text().splitlines()
        self.assertEqual((source, receipt.name), (expected, f'{expected}.{target}'))
        program = self.store / binary
        self.assertEqual(digest(program), binary)
        for path, mode in ((self.store, 0o700), (receipt, 0o600), (program, 0o500)):
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), mode, path)
        self.assertEqual(self.command(checkout, program, '--version').stdout, f'smff {expected}\n')
        self.assertEqual(list((checkout / 'rs/target').iterdir()), [checkout / 'rs/target/local'])

    def test_r2_r6_export_records_only_the_launcher_and_the_request(self):
        project = self.export()
        self.assertFalse((project / 'rs').exists())
        files = sorted((project / PROGRAM).iterdir())
        self.assertEqual([path.name for path in files], ['run.sh', 'source'])
        self.assertLess(sum(path.stat().st_size for path in files), 4000)
        inventory = json.loads((project / '.harness/installed.json').read_text())['files']
        for path in files:
            self.assertEqual(inventory[path.relative_to(project).as_posix()],
                             {'ownership': 'framework', 'sha256': digest(path)})
        self.assertNotIn('/.agents/program/source', (project / '.gitignore').read_text().splitlines())
        self.assertEqual((project / PROGRAM / 'source').read_text().splitlines()[0], source_digest(ROOT))

    def test_r1_r4_r7_run_the_printed_command_in_another_clone(self):
        project = self.export()
        expected = source_digest(ROOT)
        missing = self.command(project, BOOT, 'program', '--version', code=2)
        self.assertEqual(missing.stdout, '')
        self.assertFalse(self.store.exists())
        [command] = [line for line in missing.stderr.splitlines() if line.startswith('./rs/build.sh')]
        self.assertEqual(command, f'./rs/build.sh {expected}')
        self.history('seed')
        other = self.root / 'another checkout'
        self.git(self.root, 'clone', '-q', f'file://{self.root}/seed', other)
        self.assertFalse((other / PROGRAM / 'source').exists())
        self.command(other, *command.split())
        answer = self.command(project, BOOT, 'program', '--version')
        self.assertEqual((answer.stdout, answer.stderr), (f'smff {expected}\n', ''))


if __name__ == '__main__':
    unittest.main()
