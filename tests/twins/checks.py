"""Regression cases for FEAT-023 R3. Exercise the copies as a command would."""
from contextlib import redirect_stderr
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

import twins
from . import observe, projects

HERE = Path(__file__).resolve().parent


def listing(**first):
    data = twins.read(HERE / 'cases/copy.json')
    data['cases'][0].update(first)
    return data


def program(source):
    return [sys.executable, '-B', '-c', 'import os,sys; from pathlib import Path; ' + source]


class Requirements(unittest.TestCase):
    def test_r3_usage_is_not_a_normal_result(self):
        usage = program('print("usage"); sys.exit(2)')
        with self.assertRaisesRegex(twins.Failure, 'expected exit 0'):
            twins.check(listing(), python=usage, rust=usage)
        data = listing(expected_exit=dict(code=2, reason='The requested check finds violations'))
        twins.check(data, python=usage, rust=usage)
        with self.assertRaisesRegex(twins.Failure, 'expected exit 2'):
            twins.check(data, python=program('pass'), rust=program('pass'))
        for value in (2, {'code': 2}, {'code': 2, 'reason': '  '}, {'code': True, 'reason': 'check'}):
            with self.subTest(value=value), self.assertRaisesRegex(twins.Failure, 'expected_exit'):
                twins.validate(listing(expected_exit=value))

    def test_r3_every_list_declares_git_and_git_requires_runs(self):
        data = listing()
        data.pop('git', None)
        with self.assertRaisesRegex(twins.Failure, 'git'):
            twins.validate(data)
        for value in (None, 1, 'false'):
            with self.subTest(value=value), self.assertRaisesRegex(twins.Failure, 'git'):
                twins.validate(dict(data, git=value))
        twins.validate(dict(data, git=False))
        with self.assertRaisesRegex(twins.Failure, 'runs'):
            twins.validate(dict(data, git=True))
        data['cases'][0]['project'] = 'runs'
        twins.validate(dict(data, git=True))

    def test_r3_environment_belongs_to_one_case(self):
        data = listing(LC_ALL='POSIX', TZ='UTC+4', umask='0027', args=['custom'])
        probe = program('print(os.environ["LC_ALL"], os.environ["TZ"], oct(os.umask(0)))')
        expected = program('print("POSIX UTC+4 0o27" if sys.argv[1:] else "C UTC 0o22")')
        twins.check(data, python=probe, rust=expected)
        twins.check(data, python=expected, rust=probe)
        for options in (dict(umask=22), dict(umask='1000'), dict(umask='078'), dict(TZ=None),
                        dict(LC_ALL='C\0'), dict(PATH='/tmp')):
            with self.subTest(options=options), self.assertRaises(twins.Failure):
                twins.validate(listing(**options))


class Projects(unittest.TestCase):
    def world(self, kind):
        projects.need(kind)
        area = tempfile.TemporaryDirectory()
        self.addCleanup(area.cleanup)
        seed = Path(area.name).resolve() / 'seed'
        projects.prepare(seed, kind)
        world = seed.parent / 'copy'
        observe.copy(seed, world)
        self.assertEqual(observe.snapshot(world), observe.snapshot(seed))
        return world

    def test_r3_root_reached_through_a_link(self):
        world = self.world('linked-root')
        self.assertTrue((world / 'project').is_symlink())
        self.assertEqual((world / 'project').resolve().parent, world)
        data = listing(project='linked-root', args=['{project}'])
        left = program('print(Path(sys.argv[1]).is_symlink() and Path(sys.argv[1]).samefile(".")) if sys.argv[1:] else None')
        right = program('print(True) if sys.argv[1:] else None')
        twins.check(data, python=left, rust=right)

    def test_r3_linked_folder(self):
        world = self.world('linked-folder')
        folder = world / 'project/.agents/skills'
        self.assertEqual(os.readlink(folder), '../shared-skills')
        self.assertTrue(any(folder.glob('*/SKILL.md')))
        data = listing(project='linked-folder')
        with self.assertRaisesRegex(twins.Failure, 'file:project/shared-skills/touched'):
            twins.check(data, python=program('pass'), rust=program('Path(".agents/skills/touched").touch()'))

    def test_r3_submodule_dirty_only_inside_child(self):
        world = self.world('submodule')
        self.assertTrue(projects.git(world, 'ls-tree', 'HEAD', 'child').startswith(b'160000 commit '))
        self.assertEqual(projects.git(world, 'status', '--porcelain'), b'')
        (world / 'project/child/a.txt').write_bytes(b'dirty\n')
        self.assertIn(b'child', projects.git(world, 'status', '--porcelain'))

    def test_r3_worktree_links_remain_in_this_copy(self):
        world = self.world('worktree')
        self.assertTrue((world / 'project/.git').is_file())
        common = projects.git(world, 'rev-parse', '--git-common-dir').decode().strip()
        self.assertEqual((world / 'project' / common).resolve(), world / 'main/.git')
        paths = projects.git(world, 'worktree', 'list', '--porcelain').splitlines()
        self.assertEqual({os.fsencode(world / name) for name in ('main', 'project')},
                         {line[9:] for line in paths if line.startswith(b'worktree ')})
        projects.git(world, 'branch', 'new')
        self.assertTrue((world / 'main/.git/refs/heads/new').is_file())
        self.assertFalse((world.parent / 'seed/main/.git/refs/heads/new').exists())

    def test_r3_names_or_an_explicit_disk_notice(self):
        with redirect_stderr(io.StringIO()) as errors:
            world = self.world('names')
        names = os.listdir(os.fsencode(world / 'project'))
        for name in ('nfc-é'.encode(), 'nfd-e\u0301'.encode(), b'raw-\xff'):
            with self.subTest(name=name):
                if name not in names:
                    self.assertIn(repr(name), errors.getvalue())
        if errors.getvalue():
            print(errors.getvalue(), end='', file=sys.stderr)

    def test_r3_unreadable_during_command_but_every_change_is_seen(self):
        world = self.world('unreadable')
        locked = world / 'project/locked'
        self.assertEqual(locked.stat().st_mode & 0o777, 0)
        data = listing(project='unreadable')
        change = program('p=Path("locked"); assert p.stat().st_mode & 0o777 == 0; '
                         'p.chmod(0o700); (p/"hidden").write_bytes(b"edited"); p.chmod(0)')
        with self.assertRaisesRegex(twins.Failure, 'file:project/locked/hidden'):
            twins.check(data, python=program('pass'), rust=change)

    def test_r3_git_filter_decides_if_the_tree_is_clean(self):
        world = self.world('runs')
        self.assertNotEqual(projects.git(world, 'show', 'HEAD:a.txt'), (world / 'project/a.txt').read_bytes())
        self.assertEqual(projects.git(world, 'status', '--porcelain'), b'')
        self.assertTrue((world / 'ran').is_file())
        self.assertIn(b'a.txt', projects.git(self.world('runs'), '-c', 'filter.test.clean=cat', 'status', '--porcelain'))


class OnAgent(unittest.TestCase):
    def test_r3_on_agent_has_real_answers(self):
        plan = twins.read(HERE / 'cases/on-agent.json')
        self.assertIs(plan['git'], True)
        kept = twins.saved(HERE / 'answers/on-agent.json', plan)
        events = {'session': 'session started', 'project-filter': 'turn started', 'shared-log': 'agent started',
                  'resolved-name': 'agent finished', 'linked-skills': 'turn finished', 'nested-repository': 'turn finished',
                  'interrupted': 'turn finished', 'local-log': 'session finished', 'injected-line': 'agent started'}
        self.assertTrue(events.keys() <= kept.keys())
        for name, entry in kept.items():
            with self.subTest(case=name):
                changes = entry['changes']
                self.assertEqual((changes['exit'], changes['stdout'], changes['stderr']), (0, '', ''))
                if name not in events:  # compact continues the current session, malformed or blocked inputs do nothing
                    self.assertEqual(set(changes), {'exit', 'stdout', 'stderr'})
                    continue
                [line] = [value for key, value in changes.items() if key.startswith('file:') and key.endswith('/activity.jsonl')]
                self.assertEqual(json.loads(line)['event'], events[name])
                self.assertNotIn('private text', line)
