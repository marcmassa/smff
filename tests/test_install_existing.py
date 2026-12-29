"""`export` into a folder that has files already: the team keeps every byte, whether it installs, refuses or stops."""
import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import sys
import unittest
from unittest import main

from m1_support import ROOT
from test_modules import ExportTest

sys.path.insert(0, str(ROOT / '.agents/adapters/_common'))

import inventory  # noqa: E402
import render_install  # noqa: E402
import update  # noqa: E402

BOOTSTRAP = ROOT / '.agents/bootstrap.sh'
README, IGNORE = 'README.md', '.gitignore'
THEIRS = {  # beside what SMFF writes, never on it
    'README.md': 'The shop\n', 'src/a file.py': 'print()\n', 'docs/guide.md': 'ours\n', 'docs/team-policy/ours.md': 'ours\n',
    '.githooks/commit-msg': '#!/bin/sh\n', '.agents/notes.md': 'ours\n', '.agents/skills/ours/SKILL.md': 'ours\n',
    '.agents/subagents/implementer/NOTES.md': 'ours\n', '.agents/subagents/templates/ours.md': 'ours\n',
    'specs/old.md': 'ours\n', 'hooks/deploy.sh': 'ours\n', 'steering/ours.md': 'ours\n', '.harness/ours.txt': 'ours\n',
    '.gitignore': '/specs/\r\ndist/  \r\n!/dist/keep\r\n*.log'}


def state(root):
    """{path: (mode, bytes, or the target of a link, or None for a folder)} of all there is, .git and the root included."""
    found = {}
    for path in [Path(root)] + sorted(Path(root).rglob('*')):
        content = os.readlink(str(path)) if path.is_symlink() else path.read_bytes() if path.is_file() else None
        found[path.relative_to(root).as_posix()] = (path.lstat().st_mode, content)
    return found


class ExistingTest(ExportTest):
    def setUp(self):
        super().setUp()
        self.root = self.root.resolve() / 'work'
        self.root.mkdir()
        self.repo = self.root / 'the shop'
        self.repo.mkdir()

    def write(self, name, text='ours\n', root=None):
        path = (root or self.repo) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode('utf-8'))
        return path

    def git(self, *args, cwd=None):
        return self.command('git', '-c', 'user.name=t', '-c', 'user.email=t@example.invalid', '-c', 'commit.gpgsign=false',
                            *args, cwd=cwd or self.repo, env=dict(self.env, GIT_OPTIONAL_LOCKS='0')).stdout

    def team(self):
        """A repository with work in every state, a hook and settings of its own."""
        for name, text in THEIRS.items():
            self.write(name, text)
        (self.repo / '.githooks/commit-msg').chmod(0o755)
        (self.repo / 'src').chmod(0o750)
        (self.repo / 'latest').symlink_to('docs/guide.md')
        self.git('init', '-q')
        self.git('config', 'core.hooksPath', '.git/hooks')
        self.git('add', '-A', '-f')
        self.git('commit', '-q', '-m', 'x')
        self.write('.git/hooks/pre-commit', '#!/bin/sh\nexit 1\n')
        self.write('src/staged.py')
        self.git('add', 'src/staged.py')
        self.write('docs/guide.md', 'not committed\n')
        self.write('src/untracked.py')
        self.git('status')

    def run_export(self, *options, dest=None):
        result = self.command(BOOTSTRAP, 'export', dest or self.repo, *options, ok=False)
        return result.returncode, result.stdout, result.stderr

    def install(self, during=None):
        """The last step of `export` alone, in this process and `during` a patch, from a project that is already built."""
        built, out, err = self.root / 'built', io.StringIO(), io.StringIO()
        shutil.copytree(str(self.release), str(built))
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), during or contextlib.nullcontext():
                return render_install.install_export(built, ROOT, self.repo), out.getvalue(), err.getvalue()
        finally:
            shutil.rmtree(str(built))

    def refused(self, *listed, run=None, before=None):
        """It exits 1, lists exactly these and leaves everything, beside the repository too, as it was."""
        before = before or state(self.root)
        code, said, errors = (run or self.install)()
        self.assertEqual((code, said), (1, ''), errors)
        self.assertEqual(state(self.root), before)
        first, *lines = errors.splitlines()
        self.assertRegex(first, '^ERROR: .*nothing was written')
        self.assertEqual([line.strip().split(' (')[0] for line in lines], list(listed), errors)


class SuccessTests(ExistingTest):
    def test_r8_a_repository_keeps_every_byte_and_only_gains_our_files(self):
        self.team()
        before, status = state(self.root), self.git('status', '--short', '--untracked-files=all').splitlines()
        code, said, errors = self.run_export()
        self.assertEqual((code, errors), (0, ''))
        self.assertTrue(said.startswith('Exported portable template to {}\n'.format(self.repo)), said)
        after, release = state(self.root), state(self.release)
        ignore = self.repo.name + '/' + IGNORE
        theirs, ours = before.pop(ignore), after.pop(ignore)
        self.assertEqual({name: after.get(name) for name in before}, before)
        self.assertEqual((theirs[0], ours[1][:len(theirs[1])]), (ours[0], theirs[1]))

        new = {name[len(self.repo.name) + 1:]: entry for name, entry in after.items() if name not in before}
        ours = {name: entry for name, entry in release.items() if name not in (README, IGNORE, '.')}
        listed = set(inventory.load(self.repo)['files'])
        self.assertEqual({name for name, entry in ours.items() if entry[1] is not None} - {inventory.INVENTORY}, listed)
        self.assertEqual(set(new) - set(ours), set())
        self.assertLessEqual(listed, set(new))
        self.assertEqual({name: entry for name, entry in new.items() if name != inventory.INVENTORY},
                         {name: ours[name] for name in new if name != inventory.INVENTORY})
        self.assertEqual(listed & set(THEIRS), set())
        for name in ('check.sh', 'AGENTS.md', '.agents/lib'):
            self.assertEqual(new[name][0], (ROOT / name).stat().st_mode, name)
        now = self.git('status', '--short', '--untracked-files=all').splitlines()
        self.assertEqual(set(status) - set(now), set())
        self.assertEqual({line[:2] for line in set(now) - set(status) - {' M ' + IGNORE}}, {'??'})

    def test_r8_the_team_can_choose_modules_and_a_second_export_is_refused(self):
        self.team()
        code, said, _errors = self.run_export('--modules', 'team')
        self.assertEqual((code, '\nModules: team\n' in said), (0, True))
        self.assertFalse((self.repo / '.agents/lib/verify.py').exists())
        self.assertEqual((self.repo / 'docs/team-policy/ours.md').read_text(), 'ours\n')
        before = state(self.root)
        code, _said, errors = self.run_export()
        self.assertEqual((code, '\n  .harness/installed.json\n' in errors), (1, True))
        self.assertEqual(state(self.root), before)

    def test_r11_an_update_touches_no_file_of_the_team(self):
        self.team()
        theirs = set(state(self.repo)) - {'.'}
        self.assertEqual(self.run_export()[0], 0)
        before = state(self.repo)
        _document, found = inventory.status(self.repo)
        self.assertEqual((found['modified'], found['missing'], found['uncertain']), ([], [], []))
        plan = update.plan_update(self.repo, self.release)
        self.assertEqual({item['action'] for item in plan['actions']}, {'current', 'keep'})
        path = self.repo / '.agents/agentic.json'
        self.save_manifest(self.repo, dict(json.loads(path.read_text(encoding='utf-8')), modules=[]))
        plan = update.plan_update(self.repo, self.release)
        self.assertIn('remove', {item['action'] for item in plan['actions']})
        update.apply_update(self.repo, self.release, plan['plan_digest'])
        after = state(self.repo)
        self.assertEqual({name: after.get(name) for name in theirs}, {name: before[name] for name in theirs})

    def test_r8_a_worktree_reached_through_a_link_is_a_repository_too(self):
        self.write('docs/guide.md')
        self.git('init', '-q')
        self.git('add', '-A')
        self.git('commit', '-q', '-m', 'x')
        tree, link = self.root / 'tree', self.root / 'link'
        self.git('worktree', 'add', '-q', str(tree))
        link.symlink_to('tree')
        before = state(self.root)
        code, said, errors = self.run_export(dest=link)
        self.assertEqual((code, said, errors), (0, 'Exported portable template to {}\n'.format(tree), ''))
        after = state(self.root)
        self.assertEqual({name: after.get(name) for name in before}, before)
        self.assertTrue((tree / 'check.sh').is_file())

    def test_r8_a_readme_is_kept_whatever_it_is(self):
        for name, link in ((README, None), ('Readme.md', None), (README, 'docs/about.md'), (README, 'nowhere')):
            path = self.repo / name
            path.symlink_to(link) if link else path.write_text('ours\n')
            code, said, _errors = self.install()
            self.assertEqual((code, 'Kept as it was: {}\n'.format(name) in said), (0, True), said)
            self.assertEqual([one for one in os.listdir(str(self.repo)) if one.lower() == 'readme.md'], [name])
            self.assertEqual(os.readlink(str(path)) if link else path.read_text(), link or 'ours\n')
            self.assertNotIn(README, inventory.load(self.repo)['files'])
            self.assertIn(IGNORE, inventory.load(self.repo)['files'])
            shutil.rmtree(str(self.repo))
            self.repo.mkdir()

    def test_r8_an_empty_folder_gets_everything_and_its_inventory_lists_it(self):
        self.assertEqual(self.run_export(), (0, 'Exported portable template to {}\n'.format(self.repo), ''))
        new, absent, release = state(self.repo), self.root / 'absent', state(self.release)
        self.assertEqual({name: entry for name, entry in new.items() if name != '.'},
                         {name: entry for name, entry in release.items() if name != '.'})
        self.command(BOOTSTRAP, 'export', 'absent')
        self.assertEqual(state(absent), new)
        self.assertEqual(sorted(path.name for path in self.root.iterdir()), ['absent', self.repo.name])

    @unittest.skipIf(os.geteuid() == 0, 'root writes everywhere')
    def test_r8_a_folder_whose_parent_admits_nothing_new_can_still_be_used(self):
        self.root.chmod(0o555)
        self.addCleanup(self.root.chmod, 0o755)
        self.assertEqual(self.run_export()[0], 0)
        self.assertEqual(os.listdir(str(self.root)), [self.repo.name])


class IgnoreTests(ExistingTest):
    def added(self, theirs, ours=b'# A\nbuild/\n.x\n\n# B\n!.y\n'):
        return render_install.lines_it_lacks(theirs, ours)

    def test_r8_an_ignore_file_receives_only_the_lines_it_lacks(self):
        for theirs, added in (
                (b'', b'# A\nbuild/\n.x\n# B\n!.y\n'), (b'dist\n', b'# A\nbuild/\n.x\n# B\n!.y\n'),
                (b'dist', b'\n# A\nbuild/\n.x\n# B\n!.y\n'), (b'build/\n!.y\n', b'# A\n.x\n'),
                (b'build/  \n.x\n', b'# B\n!.y\n'), (b'!.y\r\nbuild/\r\n', b'# A\r\n.x\r\n'),
                (b'!.y\r\nbuild/ \r\n.z', b'\r\n# A\r\n.x\r\n'), (b'.x\n!.y\nbuild/', b''),
                (b'\xef\xbb\xbfbuild/\n.x\n', b'# B\n!.y\n'), (b'# B\n.x\nbuild/\n', b'!.y\n'),
                # To Git these are other rules: a space before the name, a space that is part of it, a comment.
                (b' build/\n.x\\ \n#!.y\n', b'# A\nbuild/\n.x\n# B\n!.y\n'), (b'caf\xe9\nbuild/\n.x\n', b'# B\n!.y\n')):
            self.assertEqual(self.added(theirs), added, theirs)

    def test_r8_an_ignore_file_that_lacks_nothing_is_not_touched(self):
        path = self.repo / IGNORE
        path.write_bytes((self.release / IGNORE).read_bytes().replace(b'\n', b' \r\n') + b'mine')
        path.chmod(0o444)
        os.utime(str(path), (1, 1))
        before = path.read_bytes(), path.stat().st_mode, path.stat().st_mtime
        code, said, _errors = self.install()
        self.assertEqual((code, IGNORE in said), (0, False))
        self.assertEqual((path.read_bytes(), path.stat().st_mode, path.stat().st_mtime), before)
        self.assertNotIn(IGNORE, inventory.load(self.repo)['files'])

    def test_r8_git_reads_the_new_lines_after_the_old_ones(self):
        self.team()
        self.assertEqual(self.run_export()[0], 0)
        ignored = self.git('check-ignore', '--no-index', 'specs/x', 'dist/x', 'a.log', '.env', '.claude/x', 'src/x', '.agents/skills/x',
                           '.agents/skills/README.md').split()
        self.assertEqual(ignored, ['specs/x', 'dist/x', 'a.log', '.env', '.claude/x', '.agents/skills/x'])


class RefusalTests(ExistingTest):
    def test_r8_files_in_the_way_are_all_listed_and_nothing_is_written(self):
        self.team()
        names = ['.agents/subagents/implementer/SUBAGENT.md', '.githooks/pre-commit', '.harness/installed.json', 'AGENTS.md',
                 'check.sh', 'docs/sdd.md', 'docs/team-policy/example.json', 'feature_list.json', 'steering/global-conventions.md']
        for name in names:
            self.write(name)
        self.refused(*names, run=self.run_export)
        self.refused(*names, run=lambda: self.run_export('--modules', 'team'))

    def test_r8_a_link_a_file_or_a_folder_in_the_wrong_place_is_in_the_way(self):
        outside = self.write('guide.md', root=self.root / 'outside').parent
        self.write('documentation/guide.md')
        for name, make in (
                ('docs', lambda path: path.symlink_to(outside)), ('docs', lambda path: path.symlink_to('documentation')),
                ('docs', lambda path: path.symlink_to('nowhere')), ('docs', lambda path: path.write_text('ours\n')),
                ('.agents/lib', lambda path: path.symlink_to(outside)), ('.harness', lambda path: path.symlink_to(outside)),
                ('check.sh', lambda path: path.mkdir()), ('check.sh', lambda path: path.symlink_to('nowhere')),
                ('check.sh', lambda path: os.mkfifo(str(path))), (README, lambda path: path.mkdir()),
                (IGNORE, lambda path: path.symlink_to(outside / 'guide.md')), (IGNORE, lambda path: path.mkdir()),
                (IGNORE, lambda path: path.write_bytes('dist\n'.encode('utf-16')))):
            path = self.repo / name
            path.parent.mkdir(exist_ok=True)
            make(path)
            self.refused(name)
            path.rmdir() if path.is_dir() and not path.is_symlink() else path.unlink()

    def test_r8_the_same_name_in_another_case_is_in_the_way_on_any_disk(self):
        for name in ('Docs/guide.md', 'agents.md', '.Agents/x', 'specs/readme.md', '.GitIgnore', 'Readme.md'):
            self.write(name)
        self.refused('.Agents', '.GitIgnore', 'Docs', 'agents.md', 'specs/readme.md')

    def test_r8_nothing_is_written_in_another_repository(self):
        for name in ('docs', '.agents'):
            self.write(name + '/ours.md')
        self.git('init', '-q', cwd=self.repo / 'docs')
        self.write('.gitmodules', '[submodule "a"]\n\tpath = .agents\n\turl = ../a\n[submodule "b"]\n\tpath = hooks\n')
        (self.repo / 'hooks').mkdir()
        self.refused('.agents', 'docs', 'hooks')

    @unittest.skipIf(os.geteuid() == 0, 'root reads and writes everywhere')
    def test_r8_what_cannot_be_read_or_written_is_known_before_anything_is(self):
        for name, mode in (('docs', 0o555), ('docs', 0o300), (IGNORE, 0o444), (IGNORE, 0o200), ('', 0o555)):
            path = self.repo / name
            path.mkdir(exist_ok=True) if name != IGNORE else path.write_text('ours\n')
            before = state(self.root)
            path.chmod(mode)
            code, said, errors = self.install()
            path.chmod(before[path.relative_to(self.root).as_posix()][0])
            self.assertEqual((code, said, state(self.root)), (1, '', before))
            self.assertIn('\n  {} ('.format(name or '.'), errors)
            if name:
                path.rmdir() if path.is_dir() else path.unlink()

    def test_r8_a_destination_that_is_no_folder_or_is_the_source_is_refused(self):
        source = self.copy('source')
        same = self.root / 'SOURCE'  # the source itself, on a disk that ignores case
        same = same if same.exists() else source
        self.write('a file')
        before = state(self.root)
        for dest, problem in ((self.repo / 'a file', 'is not a folder'), (self.repo / 'a file/x', 'does not exist'),
                              (self.repo / 'no/x', 'does not exist'), (same / 'x', 'inside the source'),
                              (same, 'inside the source')):
            result = self.command(source / '.agents/bootstrap.sh', 'export', dest, ok=False,
                                  env=dict(self.env, PYTHONDONTWRITEBYTECODE='1'))
            self.assertEqual((result.returncode, result.stdout), (1, ''))
            self.assertRegex(result.stderr, '^ERROR: destination .*({})'.format(problem))
            self.assertEqual(state(self.root), before)


if __name__ == '__main__':
    main()
