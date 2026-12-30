"""The command `order` (.agents/lib/orders.py) with invented CLIs: what a CLI is given, with which permission, and when none begins."""
import json
import os
import re
import stat
import subprocess
import sys
from unittest import main

from orders_support import CLAUDE_HELP, CODEX_HELP, LIB, ROOT, THREAD, OrdersTest

import optional  # noqa: E402

UUID = r'[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}'
NO_MCP = ['--disallowedTools', 'mcp__*']
READ = ['--permission-mode', 'plan', '--tools', 'Read,Grep,Glob', '--strict-mcp-config', '--setting-sources', 'user', *NO_MCP]
WRITE = ['--permission-mode', 'acceptEdits', '--strict-mcp-config', *NO_MCP]
NEVER_ASKS = ['-c', 'approval_policy="never"']
SKIPS = re.compile('danger|bypass|skip|yolo|full|allow|approv|trust|^-c|^--config', re.I)
HOSTILE = '--dangerously-skip-permissions\n$(touch here) `id` "\' \\ \x1b[31m ñ 漢 \U0001f600 --resume=x\r\n' + 'long ' * 40000 + '\n\n'


class TextTests(OrdersTest):
    def test_r13_the_text_arrives_whole_by_standard_input_and_in_no_other_place(self):
        for cli in ('claude', 'codex'):
            for folder in self.place().glob('o-*') if self.place().exists() else ():
                (folder / 'text').unlink()
            done = self.order(cli=cli, text=HOSTILE)
            call = self.calls()[-1]
            self.assertEqual((done['result'], call['text'], call['folder']), ('pass', HOSTILE, str(self.shop)))
            for said in call['words'] + list(call['env'].values()) + [json.dumps(done)]:
                self.assertNotIn('touch here', said)
            kept = [path for path in (self.shop / '.git/smff').rglob('*') if path.is_file() and b'touch here' in path.read_bytes()]
            self.assertEqual(kept, [self.place(done['id']) / 'text'])

    def test_r13_without_a_text_or_with_one_that_is_not_one_nothing_begins(self):
        for text in ('', ' \n\t', b'\xff\xfe', 'a\0b', 'x' * 600000):
            self.assertIn('text', self.order(text=text, code=2))
        self.assertEqual((self.calls(), self.place().exists()), ([], False))

    def test_r15_what_is_pressed_in_the_terminal_reaches_the_order_and_not_its_cli(self):
        self.order()
        [call] = self.calls()
        self.assertEqual(call['group'], call['pid'])


def skipping(words):
    """The words that could skip a permission. Only these two pairs, whole, are not: they take permissions away."""
    left = list(words)
    for pair in (NO_MCP, NEVER_ASKS):
        for at in range(len(left) - 1, 0, -1):
            if left[at - 1:at + 1] == pair:
                del left[at - 1:at + 1]
    return [word for word in left if SKIPS.search(word)]


class PermissionTests(OrdersTest):
    def test_r14_what_skips_a_permission_is_known(self):
        self.assertEqual(skipping(['exec', *NEVER_ASKS, 'resume', *NO_MCP]), [])
        for words in (['-c', 'approval_policy="on-request"'], ['-c', 'approval_policy=never'], ['-c', 'sandbox_mode="danger-full-access"'], ['-c'],
                      ['-capproval_policy="never"'], ['--config', NEVER_ASKS[1]], ['--config=' + NEVER_ASKS[1]], [NEVER_ASKS[1]],
                      ['--allowedTools', 'mcp__*'], ['--disallowedTools', 'x'], ['--approve-for-me'], ['--trust'], ['--full-auto'],
                      ['--dangerously-bypass-hook-trust'], ['--permission-mode', 'bypassPermissions']):
            self.assertNotEqual(skipping(NEVER_ASKS + words + NO_MCP), [], words)

    def test_r14_the_options_of_each_permission_also_when_it_is_continued(self):
        for cli, may, begin, mode in (
                ('claude', 'read', ['-p', '--session-id', UUID, '--output-format', 'json'], READ),
                ('claude', 'write', ['-p', '--session-id', UUID, '--output-format', 'json'], WRITE),
                ('codex', 'read', ['exec', '--json', '-o', '.*/last', '--sandbox', 'read-only'], ['--ignore-rules', *NEVER_ASKS, '-']),
                ('codex', 'write', ['exec', '--json', '-o', '.*/last', '--sandbox', 'workspace-write'], ['--ignore-rules', *NEVER_ASKS, '-'])):
            done = self.order(cli=cli, may=may)
            words = self.calls()[-1]['words']
            self.assertEqual([re.fullmatch(one, word) is not None for one, word in zip(begin, words)], [True] * len(begin), words)
            self.assertEqual(words[len(begin):], mode)
            again = self.order('--resume=' + done['id'], text='And now?', may=may)
            then = self.calls()[-1]
            session = done['session']
            self.assertEqual(then['words'], ['-p', '--resume', session] + words[3:] if cli == 'claude' else
                             [again and word.replace(done['id'], again['id']) for word in words[:-1]] + ['resume', THREAD, '-'])
            self.assertEqual((then['text'], again['may'], again['session'], again['continues']), ('And now?', may, session, done['id']))
            self.assertEqual((skipping(words), skipping(then['words'])), ([], []))

    def test_r14_who_continues_it_can_choose_the_other_permission(self):
        done = self.order(may='write')
        self.assertEqual(self.order('--resume=' + done['id'], '--may=read')['may'], 'read')
        self.assertEqual(self.calls()[-1]['words'][5:], READ)
        self.order('--resume=' + done['id'], '--may=write')
        self.assertEqual(self.calls()[-1]['words'][5:], WRITE)

    def test_r14_the_permission_is_always_said_and_no_other_exists(self):
        for words in (['--cli=claude'], ['--cli=claude', '--may=all'], ['--cli=gemini', '--may=read'], ['--may=read'],
                      ['--cli=claude', '--may=read', '--dangerously-skip-permissions'], ['--cli=claude', '--may=read', 'words']):
            done = subprocess.run([sys.executable, str(LIB / 'orders.py'), '--root=' + str(self.shop)] + words, input=b'x', env=self.env,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            self.assertEqual((done.returncode, done.stdout), (2, b''), words)
        self.assertEqual(self.calls(), [])

    def test_r14_a_cli_whose_help_lacks_an_option_or_its_value_is_not_used(self):
        for name, said, lost in [('claude', CLAUDE_HELP, one) for one in (
                '--print', '--session-id', '--resume', '--output-format', '--permission-mode', '--tools', '--strict-mcp-config', '--setting-sources',
                '--disallowedTools', '"plan"', '"json"', '(user')] + [
                ('codex', CODEX_HELP, one) for one in (
                    '--json', '--output-last-message', '--sandbox', '--ignore-rules', '--config', '  resume ', 'read-only')]:
            self.cli(name, said.replace(lost, 'other'))
            self.assertIn(lost.strip(' "('), self.order(cli=name, may='read', code=2))
        for name, said, lost in (('claude', CLAUDE_HELP, '"acceptEdits"'), ('claude', CLAUDE_HELP, '--strict-mcp-config'),
                                 ('claude', CLAUDE_HELP, '--disallowedTools'), ('codex', CODEX_HELP, 'workspace-write'),
                                 ('codex', CODEX_HELP, '--ignore-rules'), ('codex', CODEX_HELP, '--config')):
            self.cli(name, said.replace(lost, 'other'))
            self.assertIn(lost.strip('"'), self.order(cli=name, may='write', code=2))
        self.assertEqual(self.calls(), [])
        self.cli('claude', CLAUDE_HELP.replace('"json"', '"other"') + '  --zoom  Another one, whose value is "json"\n')
        self.assertIn('--output-format json', self.order(may='write', code=2))
        self.cli('claude', CLAUDE_HELP.replace('  --tools <', '  --tools-other <') + '  --last  Not the same as --tools, nor --tools-more\n')
        self.order(may='read', code=2)
        self.order(may='write')
        self.assertEqual(len(self.calls()), 1)

    def test_r14_an_option_that_only_the_text_of_another_names_is_not_there(self):
        self.cli('claude', CLAUDE_HELP.replace('\n  --strict-mcp-config ', '\n  --other '))
        for may in ('read', 'write'):
            self.assertIn('--strict-mcp-config', self.order(may=may, code=2))
        self.assertEqual(self.calls(), [])

    def test_r14_nor_when_the_text_is_as_far_in_as_an_option_can_be(self):
        lost = CLAUDE_HELP.replace('\n  --setting-sources ', '\n  --other ')
        for text in ('--setting-sources user is for the settings', '--setting-sources <sources> says user', '--setting-sources\n      user, or another'):
            said = lost.replace('      Comma or space-separated', '      Comma or\n      ' + text + '\n      or space-separated')
            self.assertNotEqual(said, lost)
            self.cli('claude', said)
            self.assertIn('--setting-sources user', self.order(may='read', code=2))
        self.assertEqual(self.calls(), [])

    def test_r14_the_names_of_an_option_can_be_in_any_order(self):
        self.cli('claude', CLAUDE_HELP.replace('--disallowedTools, --disallowed-tools', '--disallowed-tools, --disallowedTools'))
        self.cli('codex', CODEX_HELP.replace('-o, --output-last-message', '--output-last-message, -o'))
        for cli in ('claude', 'codex'):
            self.order(cli=cli)

    def test_r14_a_help_in_colour_is_read(self):
        for cli, said in (('claude', CLAUDE_HELP), ('codex', CODEX_HELP)):
            self.cli(cli, re.sub(r'(?m)(?<![\w-])(--?\w[\w-]*|<[^>\n]+>|^  resume)', '\x1b[1;36m\\1\x1b[0m', said))
            self.order(cli=cli)

    def test_r14_a_cli_that_says_nothing_of_itself_or_never_ends_is_not_used(self):
        for body in ('cat {}; exit 1'.format(self.ran / 'claude.help'), 'exit 0', 'exit 1', 'echo oops; exit 1', 'kill -9 $$'):
            (self.bin / 'claude').write_text('#!/bin/sh\n' + body + '\n')
            self.order(code=2)
        self.assertEqual(self.calls(), [])

    def test_r13_a_cli_that_is_not_installed_or_is_a_program_of_the_project_is_not_used(self):
        (self.bin / 'codex').rename(self.shop / 'codex')
        said = self.order(cli='codex', code=2)
        self.assertIn('codex', said)
        for path in (str(self.shop), '.', ''):
            self.assertIn('codex', self.order(cli='codex', code=2, cwd=self.shop, env=dict(self.env, PATH=path + ':' + self.env['PATH'])))
        self.assertEqual(self.calls(), [])
        (self.shop / 'codex').rename(self.bin / 'codex')
        (self.root / 'codex').symlink_to('/usr/bin/false')
        self.order(cli='codex', env=dict(self.env, PATH='.:' + self.env['PATH']))
        self.assertEqual(len(self.calls()), 1, 'the one that is installed')


class EnvironmentTests(OrdersTest):
    def test_r15_the_cli_does_not_have_the_marks_of_the_session_nor_of_the_panel(self):
        gone = dict.fromkeys((
            'ROOT_DIR', 'HARNESS_VERIFY_DIR', 'HARNESS_AGENT', 'GIT_DIR', 'GIT_INDEX_FILE', 'CLAUDECODE', 'CLAUDE_PID', 'CLAUDE_CODE_SESSION_ID',
            'CLAUDE_CODE_CHILD_SESSION', 'CLAUDE_CODE_MESSAGING_SOCKET', 'CLAUDE_CODE_MESSAGING_TOKEN', 'CLAUDE_CODE_BRIDGE_SESSION_ID',
            'CLAUDE_CODE_ENTRYPOINT', 'CLAUDE_CODE_EXECPATH', 'CLAUDE_JOB_DIR', 'CLAUDE_ENV_FILE', 'CLAUDE_PROJECT_DIR', 'CODEX_THREAD_ID',
            'CODEX_SANDBOX', 'CODEX_SANDBOX_NETWORK_DISABLED', 'CODEX_SHELL', 'CODEX_CI', 'CODEX_INTERNAL_ORIGINATOR_OVERRIDE',
            'AI_AGENT', 'CLAUDE_CODE_STARTER_READS_FOLDER_SETTINGS'), 'x')
        kept = {'CODEX_HOME': '/of/the/person', 'CLAUDE_CONFIG_DIR': '/theirs', 'ANTHROPIC_API_KEY': 'k', 'CLAUDE_CODE_USE_BEDROCK': '1', 'ANY': 'one'}
        done = self.order(env=dict(self.env, **gone, **kept))
        env = self.calls()[-1]['env']
        self.assertEqual(set(gone) & set(env), set())
        self.assertEqual({name: env.get(name) for name in kept}, kept)
        self.assertEqual(env['SMFF_ORDER'], done['id'])

    def test_r1_an_order_does_not_begin_another(self):
        self.assertIn('inside', self.order(env=dict(self.env, SMFF_ORDER='o-1'), code=2))
        self.assertEqual(self.calls(), [])


class FolderTests(OrdersTest):
    def test_r15_no_other_order_begins_in_the_folder_and_one_does_in_another(self):
        self.does('begun(); time.sleep(60)')
        self.git('worktree', 'add', '-q', '-b', 'side', str(self.root / 'side'))
        _process, one = self.start()
        for folder in (self.shop, self.root / 'link'):
            if folder != self.shop:
                folder.symlink_to(self.shop)
            self.assertIn(one['id'], self.order('--folder=' + str(folder), code=2))
        _process, other = self.start('--folder=' + str(self.root / 'side'))
        self.assertEqual((one['folder'], other['folder']), ('.', str(self.root / 'side')))
        self.assertEqual(self.calls()[-1]['folder'], str(self.root / 'side'))
        self.assertTrue((self.place(other['id']) / 'order.json').is_file(), 'one place for the repository')
        self.assertEqual(len(self.calls()), 2)

    def test_r13_the_folder_is_a_copy_of_a_repository_whole(self):
        (self.shop / 'part').mkdir()
        (self.root / 'plain').mkdir()
        for folder in (self.shop / 'part', self.root / 'plain', self.root / 'none', self.shop / 'kept.txt', self.shop / '.git'):
            self.order('--folder=' + str(folder), code=2)
        self.assertEqual(self.calls(), [])

    def test_r15_two_that_begin_at_once_are_one(self):
        self.does('begun(); time.sleep(1.5); say()')
        both = [subprocess.Popen(self.words('--json'), env=self.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                for _ in range(4)]
        for process in both:
            process.stdin.write(b'x')
            process.stdin.close()
            process.stdin = None
        for process in both:
            process.communicate(timeout=60)
        self.assertEqual((sorted(process.returncode for process in both), len(self.calls())), ([0, 2, 2, 2], 1))


class ModuleTests(OrdersTest):
    def test_r20_the_module_is_small_and_works_from_the_command_without_the_panel(self):
        entry = optional.catalogue()['orders']
        files = {path for name in entry['paths'] for path in ((ROOT / name).rglob('*') if name.endswith('/') else [ROOT / name])}
        self.assertLess(sum(path.stat().st_size for path in files if path.is_file()), 140000)
        self.assertEqual(entry['commands'], ['order'])
        project = self.root / 'installed'
        self.command(ROOT / '.agents/bootstrap.sh', 'export', project, '--modules', 'orders', cwd=ROOT, env=dict(self.env, PATH=os.environ['PATH']))
        self.git('init', '-q', cwd=project)
        done = subprocess.run(['bash', '.agents/bootstrap.sh', 'order', '--cli=codex', '--may=read', '--json'], cwd=str(project), input=b'x',
                              env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual((done.returncode, json.loads(done.stdout.splitlines()[-1])['result']), (0, 'pass'), done.stderr)

    def test_r20_without_the_module_the_command_says_which_one_is_missing(self):
        project = self.root / 'installed'
        self.command(ROOT / '.agents/bootstrap.sh', 'export', project, '--modules', 'panel', cwd=ROOT, env=dict(self.env, PATH=os.environ['PATH']))
        done = subprocess.run(['bash', '.agents/bootstrap.sh', 'order', '--cli=codex', '--may=read'], cwd=str(project), input='x', env=self.env,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.assertEqual(done.returncode, 2)
        self.assertIn("order needs the module 'orders'", done.stderr)

    def test_r13_the_page_of_the_module_names_its_options(self):
        page = (ROOT / 'docs/orders.md').read_text(encoding='utf-8')
        for one in ('--cli', '--may', '--minutes', '--folder', '--resume', '--stop', '--until-closed', '--json', '--new-feature'):
            self.assertIn(one, page)
        self.assertLess(len(page.encode()), 6000)


class PrivateTests(OrdersTest):
    def test_r13_only_the_person_reads_what_is_kept(self):
        os.umask(os.umask(0o022))
        done = self.order(cli='codex')
        for path in [self.place()] + list(self.place().rglob('*')):
            if path.name != 'last':  # which the CLI writes itself, in a folder that nobody else enters
                self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o700 if path.is_dir() else 0o600, path)
        self.assertEqual((self.place(done['id']) / 'answer.md').read_text(), 'It is done.')

    def test_r13_a_place_that_is_a_link_is_not_followed(self):
        (self.root / 'away').mkdir()
        for name in ('smff', 'smff/orders'):
            path = self.shop / '.git' / name
            path.parent.mkdir(exist_ok=True)
            path.symlink_to(self.root / 'away')
            self.order(code=2)
            path.unlink()
        self.assertEqual((self.calls(), list((self.root / 'away').iterdir())), ([], []))


if __name__ == '__main__':
    main()
