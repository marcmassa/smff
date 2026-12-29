"""The record of generated files (.harness/generated.json) after each way a render can go (R9), and a project that is not new,
which renders as always (R11)."""
import json
import os
import shutil
import subprocess
import sys
from unittest import main, mock

from install_support import ROOT
from test_install_complete import APPLY, BOOTSTRAP, COMPLETE, SHAPED
from test_install_settings import CLIS, RECORD, SettingsTest, digest

# A render that is killed when it has just emptied .claude/settings.json to write it.
KILLED = '''
import os, sys
sys.path.insert(0, '.')
import render, render_adapters, render_core
write = render_adapters.write_file
def killed(path, *rest):
    if render_core.NOTED is None and path.name == 'settings.json':
        path.write_text('')
        os._exit(9)
    return write(path, *rest)
render_adapters.write_file = killed
render.main()
'''


class RecordTests(SettingsTest):
    def written(self, before):
        return {name: digest(self.project / name) for name in self.files() - before}

    def test_r9_prune_only_unchanged_files_of_this_cli(self):
        self.shape('claude-code')
        project = self.project
        original = project / '.claude/commands/spec.md'
        edited = project / '.claude/commands/approve.md'
        copied = project / '.claude/agents/retired.md'
        copied.write_bytes((project / '.claude/agents/implementer.md').read_bytes())
        edited.write_bytes(original.read_bytes())
        keep = {path: path.read_bytes() for path in (edited, copied)}
        manifest = json.loads((project / '.agents/agentic.json').read_text())
        self.manifest(commands=[cmd for cmd in manifest['commands'] if cmd['name'] not in ('spec', 'approve')])
        drift = self.say('--check', code=1)
        self.assertIn(str(original), drift)
        self.assertNotIn(str(edited), drift)
        self.assertNotIn(str(copied), drift)
        self.assertTrue(original.is_file())
        self.say('claude-code')
        self.assertFalse(original.exists())
        self.assertEqual({path: path.read_bytes() for path in keep}, keep)
        self.say('--check')

    def test_r9_a_retired_command_that_this_machine_did_not_write_so_is_drift_and_is_put_aside(self):
        self.shape('claude-code')
        place, record = self.project / '.claude/commands', self.project / RECORD
        manifest = json.loads((self.project / '.agents/agentic.json').read_text())
        written, before = (place / 'spec.md').read_bytes(), record.read_bytes()
        edited = written + b'A line of the team.\n'
        self.manifest(commands=[cmd for cmd in manifest['commands'] if cmd['name'] != 'spec'])
        self.say('claude-code')
        (place / 'ours.md').write_bytes(written)
        for name in ('approve 2.md', 'approve (1) (2).md'):
            (place / name).write_bytes((place / 'approve.md').read_bytes())
        self.assertIn('approve 2.md', self.say('--check', code=1))
        self.say('claude-code')
        self.assertEqual([one.name for one in place.glob('approve*')], ['approve.md'], 'what a synchronised folder leaves')
        for what in ('edited, or of another machine', 'after a clean', 'no record', 'a torn record'):
            with self.subTest(what):
                (place / 'spec.md').write_bytes(edited)
                if what == 'no record':
                    record.unlink()
                else:
                    record.write_bytes({'after a clean': b'{"format_version": 1, "clis": {"claude-code": {}}}',
                                        'a torn record': before[:40]}.get(what, before))
                shutil.rmtree(self.project / '.harness/cleaned', ignore_errors=True)
                drift = self.say('--check', code=1)
                self.assertIn('commands/spec.md', drift)
                self.assertNotIn('ours.md', drift)
                self.say('claude-code')
                self.assertFalse((place / 'spec.md').exists())
                self.assertEqual((self.project / '.harness/cleaned/.claude/commands/spec.md').read_bytes(), edited)
                self.assertEqual((place / 'ours.md').read_bytes(), written, 'a copy with another name is of the team')
                self.say('--check')

    def test_r9_the_record_holds_the_cli_and_the_digest_of_each_file_a_render_wrote(self):
        self.shape('cursor')
        self.assertEqual(json.loads((self.project / RECORD).read_text(encoding='utf-8'))['format_version'], 1)
        expected = {'cursor': self.record()['cursor']}
        self.assertIn('.cursor/rules/harness-sdd.mdc', expected['cursor'])
        for cli in CLIS + ('codex', 'claude-code'):  # the last one again
            before = self.files()
            self.say(cli)
            expected[cli] = dict(expected.get(cli, {}), **self.written(before))
            self.assertEqual(self.record(), expected, cli)
        self.assertTrue(all(expected[cli] for cli in CLIS))
        self.manifest(target_clis=['claude-code', 'opencode'])
        (self.project / '.claude/settings.json').unlink()
        self.say('--all')
        self.assertEqual(self.record(), expected, 'several, and a file that was deleted by hand')

        path = self.project / '.agents/agentic.json'
        commands = json.loads(path.read_text(encoding='utf-8'))['commands']
        self.manifest(commands=[command for command in commands if command['name'] != 'spec'])
        self.say('claude-code')
        del expected['claude-code']['.claude/commands/spec.md']
        self.assertEqual(self.record(), expected, 'a command that the manifest no longer has')
        self.say('clean')
        kept = {'claude-code': expected['claude-code'], 'opencode': expected['opencode']}
        self.assertEqual({cli: files for cli, files in self.record().items() if files}, kept)
        ignored = self.command('git', 'init', '-q', cwd=self.project) and self.command(
            'git', 'check-ignore', RECORD, cwd=self.project).stdout
        self.assertEqual(ignored.strip(), RECORD)

    def test_r9_a_render_that_stops_halfway_records_what_it_wrote(self):
        self.shape('cursor')
        self.before_the_briefs()
        before = self.files()
        (self.project / '.claude/commands/spec.md').mkdir(parents=True)
        self.assertNotEqual(self.run_in(BOOTSTRAP, 'claude-code')[0], 0)
        written = self.written(before)
        self.assertIn('.claude/agents/implementer.md', written)
        self.assertEqual(self.record()['claude-code'], written)
        self.say('clean')
        self.assertEqual(self.files(), before)

    def test_r9_a_render_that_is_killed_leaves_nothing_that_it_would_not_write_or_clean(self):
        self.shape('cursor')
        before = self.files()
        for again in (('claude-code',), ()):
            result = self.command(sys.executable, '-c', KILLED, '--cli', 'claude-code', '--root', self.project,
                                  cwd=self.project / '.agents/adapters/_common', ok=False)
            self.assertEqual(result.returncode, 9, result.stderr)
            self.assertEqual((self.project / '.claude/settings.json').read_bytes(), b'')
            self.assertFalse((self.project / '.claude/workflows').exists())
            for args in (again, ('clean',)):
                if args:
                    self.say(*args)
            self.assertEqual(self.files(), before)

    def test_r9_renders_at_the_same_time_leave_a_whole_record(self):
        self.shape('cursor')
        for cli in CLIS:
            self.say(cli)
        expected = self.record()
        for _time in range(3):
            self.forget()
            runs = [subprocess.Popen([BOOTSTRAP, cli], cwd=str(self.project), env=self.env, stdout=subprocess.DEVNULL)
                    for cli in CLIS]
            self.assertEqual([run.wait() for run in runs], [0] * len(CLIS))
            self.assertEqual(self.record(), expected)


class PresentProjectTests(SettingsTest):
    def setUp(self):
        super().setUp()
        self.before_the_briefs()

    def test_a_reader_keeps_the_whole_old_command_across_a_render(self):
        self.shape('cursor')
        path = self.write('.claude/commands/approve.md', 'previous command\n')
        path.chmod(0o640)
        with path.open('rb') as reader:
            self.say('claude-code')
            self.assertEqual(reader.read(), b'previous command\n')
        self.assertIn(b'.agents/commands/approve.md', path.read_bytes())
        self.assertEqual(path.stat().st_mode & 0o777, 0o640)

    def test_a_render_keeps_a_relative_link_and_the_mode_of_its_target(self):
        self.shape('cursor')
        target = self.write('shared/settings.json')
        target.chmod(0o600)
        link = self.project / '.claude/settings.json'
        link.parent.mkdir()
        link.symlink_to('../shared/settings.json')
        self.say('claude-code')
        self.assertTrue(link.is_symlink())
        self.assertIn('AUTOGENERATED', target.read_text())
        self.assertEqual(target.stat().st_mode & 0o777, 0o600)

    def test_a_failed_replacement_leaves_the_command_and_no_temporary_file(self):
        with mock.patch.object(sys, 'path', [str(ROOT / '.agents/adapters/_common')] + sys.path):
            import render_core
        path = self.write('commands/approve.md')
        with mock.patch.object(os, 'replace', side_effect=OSError('replacement failed')):
            with self.assertRaisesRegex(OSError, 'replacement failed'):
                render_core.write_file(path, 'new command', False, None)
        self.assertEqual(path.read_bytes(), b'ours\n')
        self.assertEqual(list(path.parent.iterdir()), [path])

    def test_a_render_does_not_detach_an_existing_hard_link(self):
        self.shape('cursor')
        path = self.write('GEMINI.md')
        alias = self.project / 'other.md'
        os.link(path, alias)
        self.say('gemini-cli')
        self.assertTrue(alias.samefile(path))
        self.assertNotEqual(alias.read_bytes(), b'ours\n')

    def test_r11_a_render_replaces_what_is_there_as_always(self):
        self.shape('cursor')
        outside = self.root / 'outside'
        outside.mkdir()
        for name in ('GEMINI.md', 'opencode.json', '.gemini/commands/spec.toml'):
            self.write(name)
        (self.project / '.claude').symlink_to(outside, target_is_directory=True)
        for cli, name in (('gemini-cli', 'GEMINI.md'), ('opencode', 'opencode.json'), ('claude-code', '.claude/settings.json')):
            said = self.say(cli)
            self.assertIn('  WROTE: {}\n'.format(self.project / name), said)
            self.assertNotIn('WARN', said)
            self.assertNotEqual((self.project / name).read_text(encoding='utf-8'), 'ours\n')
        self.assertEqual(self.run_in(BOOTSTRAP, '--check')[0], 0)
        self.write('.claude/settings.json')
        self.assertEqual(self.run_in(BOOTSTRAP, '--check')[0], 1, 'also through a link')

    def test_r11_a_render_works_where_the_record_cannot_be_written(self):
        self.shape('cursor')
        shutil.rmtree(str(self.project / '.harness'))
        outside = self.root / 'outside'
        outside.mkdir()
        (self.project / '.harness').symlink_to(outside, target_is_directory=True)
        said = self.say('gemini-cli')
        self.assertIn('  WROTE: {}\n'.format(self.project / 'GEMINI.md'), said)
        self.assertIn(RECORD + ' was not written', said)
        self.assertIn('removed: GEMINI.md\nremoved: .gemini\n', self.say('clean'))
        self.assertEqual(list(outside.iterdir()), [])

    def test_r11_init_apply_replaces_what_is_there_as_always(self):
        self.write('.claude/settings.json')
        self.write('GEMINI.md')
        self.assertEqual(self.run_in(BOOTSTRAP, *APPLY), (0, SHAPED + COMPLETE, ''))
        self.assertIn('AUTOGENERATED', (self.project / '.claude/settings.json').read_text(encoding='utf-8'))
        self.assertEqual((self.project / 'GEMINI.md').read_text(), 'ours\n', 'the difference: clean deleted it')


if __name__ == '__main__':
    main()
