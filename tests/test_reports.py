"""The reports that an agent leaves for the person (.agents/lib/reports.py): where each one is, what it keeps, what it
refuses and what it never touches."""
import os
from pathlib import Path
import re
import shutil
import socket
import stat
import subprocess
import sys
from unittest import main, mock

from panel_support import LIB, ROOT
from report_support import ReportTest

import panel_documents  # noqa: E402
import reports  # noqa: E402

LIMIT = 512 * 1024


class KeepTests(ReportTest):
    def test_r22_the_command_keeps_the_text_as_it_was_sent_below_its_header(self):
        said = '\n# A *first* `result`\r\n\n---\ntitle: other\n---\n\tñ  \n\n'.encode()
        self.text(said)
        command = [str(self.project / '.agents/bootstrap.sh'), 'report', str(self.root / 'report.md'), '--by', 'Ana',
                   '--feature', 'F-1', '--ask', 'Go on?\nOr\tstop?']
        for name in ('.agents', 'docs'):
            shutil.copytree(str(ROOT / name), str(self.project / name), dirs_exist_ok=True)
        done = subprocess.run(command, cwd=str(self.project), env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True)
        self.assertEqual((done.returncode, done.stderr), (0, ''))
        [name] = self.kept()
        self.assertRegex(name, r'^\d{13}-a-first-result\.md$')
        self.assertEqual(done.stdout, 'report: {}\n'.format(self.folder / name))
        self.assertEqual((self.folder / name).read_bytes(), b'---\ntitle: A first result\nby: Ana\nfeature: F-1\n'
                                                            b'ask: Go on? Or stop?\n---\n' + said)

    def test_r22_only_its_owner_can_read_it(self):
        was = os.umask(0)
        self.addCleanup(os.umask, was)
        path = self.keep()
        self.assertEqual([stat.S_IMODE(one.stat().st_mode) for one in (path, self.folder)], [0o600, 0o700])
        self.assertEqual(self.kept(), [path.name], 'nothing of the writing is left')

    def test_r22_a_title_never_decides_where_it_goes(self):
        for title, slug in (('../../../outside', 'outside'), ('/etc/passwd', 'etc-passwd'), ('a/../../b\x00\n---\nby: x', 'a-b-by-x'),
                            ('..', 'report'), ('¿Qué? ñandú', 'que-nandu'), ('漢字', 'report'), ('x' * 500, 'x' * 60)):
            path = self.keep(title=title)
            self.assertEqual((path.parent, path.name[14:]), (self.folder, slug + '.md'), title)
            head = path.read_text(encoding='utf-8').split('\n---\n')[0].split('\n')
            self.assertEqual([line.split(':')[0] for line in head], ['---', 'title', 'by'], title)
            self.assertLessEqual(len(head[1]), 207)
        self.assertEqual({path.name for path in self.root.iterdir()}, {'project', 'report.md'})

    def test_r22_without_a_title_it_takes_the_first_heading_outside_code_or_the_name_of_the_file(self):
        for said, title in (('text\n```\n# no\n```\n## Yes ##', 'Yes ##'), ('~~~\n# no\n```\n# no\n~~~\n# Yes', 'Yes'),
                            ('#no\n#\n### Yes', 'Yes'), ('nothing', 'report')):
            self.assertIn('\ntitle: {}\nby: tester\n---\n'.format(title), self.keep(said).read_text(encoding='utf-8'))

    def test_r22_a_report_has_at_most_512_kb_with_its_header(self):
        whole = LIMIT - len('---\ntitle: T\nby: tester\n---\n')
        self.refused('too large', b'x' * (whole + 1), title='T')
        self.refused('too large', 'ñ'.encode() * LIMIT, title='T')
        path = self.keep(b'x' * whole, title='T')
        self.assertEqual(path.stat().st_size, LIMIT)
        self.assertEqual(len(panel_documents.report(str(path))), whole, 'and the panel shows all of it')

    def test_r22_what_is_not_a_report_is_refused_and_leaves_nothing(self):
        self.refused('not a text', b'\xff\xfe\x00')
        self.refused('empty', ' \n\n')
        self.refused('question', 'x', ask='x' * 2001)
        with self.assertRaises(OSError):
            reports.keep(self.project, self.root / 'absent.md')
        done = subprocess.run([sys.executable, str(LIB / 'reports.py'), 'absent.md', '--root', str(self.project)],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual((done.returncode, done.stdout, done.stderr[:15]), (1, '', '[FAIL] report: '))

    def test_r22_it_is_written_whole_or_not_at_all(self):
        self.keep()
        before = self.kept()
        for name in ('fsync', 'rename'):
            with mock.patch.object(reports.os, name, side_effect=OSError('no space')), self.assertRaises(OSError):
                self.keep('# Other')
            self.assertEqual(self.kept(), before, name)
        (self.folder / '.writing').write_text('half')  # of a command that was killed
        self.keep('# Other')
        self.assertEqual([name[14:] for name in self.kept()], ['done.md', 'other.md'])

    def test_r22_nothing_leaves_the_machine(self):
        env = {'POSTHOG_API_KEY': 'phc_test', 'HARNESS_TELEMETRY_SYNC': '1'}
        with mock.patch.dict(os.environ, env), \
                mock.patch.object(socket, 'socket', side_effect=AssertionError('it uses the network')), \
                mock.patch.object(socket, 'getaddrinfo', side_effect=AssertionError('it asks for an address')), \
                mock.patch.object(reports.telemetry, 'receive', side_effect=AssertionError('it is measured')):
            self.keep()
        self.assertFalse((self.project / '.git/smff/activity.jsonl').exists(), 'nor is it told to the modules that send')


class PlaceTests(ReportTest):
    def test_r22_every_worktree_of_a_repository_leaves_them_in_one_place(self):
        work = self.worktree('work', 'feat/x')
        (work / 'inner').mkdir()
        for root in (self.project, work, work / 'inner'):
            self.assertEqual(self.keep(root=root).parent, self.folder)
        self.assertEqual(len(self.kept()), 3)
        self.assertEqual(self.git('status', '--porcelain'), '')

    def test_r22_without_git_they_are_beside_the_log_in_the_project(self):
        plain = self.root / 'plain'
        self.manifest(plain)
        self.assertEqual(self.keep(root=plain).parent, plain / '.harness/reports')
        self.assertIn('/.harness/*', (ROOT / '.gitignore').read_text(encoding='utf-8').splitlines())

    def test_r22_only_the_newest_50_are_kept_and_nothing_else_is_deleted(self):
        self.folder.mkdir(parents=True)
        outside = self.write('outside.md', 'mine', self.root)
        others = ['notes.md', '0000000000001-Upper.md', '0000000000001-x.txt', '1-x.md', '0000000000001-x.md.bak']
        for name in others:
            (self.folder / name).write_text('mine')
        (self.folder / '0000000000002-link.md').symlink_to(outside)
        (self.folder / '0000000000003-folder.md').mkdir()
        old = ['{:013d}-old.md'.format(100 + number) for number in range(50)]
        for name in old:
            (self.folder / name).write_text('x')
        new = self.keep().name
        self.assertEqual(set(self.kept()), set(others + old[1:] + [new, '0000000000002-link.md', '0000000000003-folder.md']))
        self.assertEqual(outside.read_text(), 'mine')

    def test_r22_the_new_one_stays_when_the_clock_goes_back(self):
        self.folder.mkdir(parents=True)
        for number in range(50):
            (self.folder / '{:013d}-later.md'.format(9 * 10 ** 12 + number)).write_text('x')
        self.assertIn(self.keep().name, self.kept())
        self.assertEqual(len(self.kept()), 50)

    def test_r22_neither_folder_can_be_a_link(self):
        there = self.root / 'there'
        there.mkdir()
        for link in (self.folder, self.folder.parent):
            shutil.rmtree(str(self.folder.parent), ignore_errors=True)
            link.parent.mkdir(exist_ok=True)
            link.symlink_to(there)
            with self.assertRaises(OSError):
                self.keep()
            link.unlink()
        self.assertEqual(list(there.iterdir()), [])

    def test_r22_many_commands_at_once_lose_nothing(self):
        text = self.text()
        self.folder.mkdir(parents=True)
        for number in range(45):
            (self.folder / '{:013d}-old.md'.format(number)).write_text('x')
        running = [subprocess.Popen([sys.executable, str(LIB / 'reports.py'), str(text), '--root', str(self.project), '--title',
                                     'n{}'.format(number)], stdout=subprocess.PIPE, stderr=subprocess.PIPE) for number in range(12)]
        said = [one.communicate() + (one.returncode,) for one in running]
        self.assertEqual([(error, code) for _, error, code in said], [(b'', 0)] * 12)
        kept = self.kept()
        self.assertEqual((len(kept), len({name[:13] for name in kept})), (50, 50), 'each has a moment of its own')
        self.assertEqual({name[14:-3] for name in kept} - {'old'}, {'n{}'.format(number) for number in range(12)})
        for name in kept[-12:]:
            self.assertTrue((self.folder / name).read_text().endswith('---\n# Done\n\nIt works.\n'), name)

    def test_r22_the_panel_reads_what_the_command_writes(self):
        """The format is in both modules, because neither can import the other."""
        self.keep(title='A: b', by='Ana', feature='F-1', ask='Go on?')
        [said] = panel_documents.reports(str(self.folder.parent), panel_documents.Notes())
        self.assertEqual([said[name] for name in ('title', 'by', 'feature', 'ask')], ['A: b', 'Ana', 'F-1', 'Go on?'])
        self.assertEqual((panel_documents.REPORT, panel_documents.KEPT, panel_documents.FIELDS),
                         (reports.LIMIT, reports.KEEP, reports.FIELDS))
        self.assertEqual(re.sub('[()]', '', panel_documents.NAME.pattern), reports.NAME.pattern)


if __name__ == '__main__':
    main()
