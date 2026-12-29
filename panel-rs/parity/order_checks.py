"""Action regressions on the wire, with private tools and projects."""
import json
import os
from pathlib import Path
import shutil
import sys
import unittest

from act import Pipe, fake_tip, write
import optional_actions as fixtures


class Orders(fixtures.Optional):
    slow = fixtures.Orders.slow
    wait_end = fixtures.Orders.wait_end
    gone = fixtures.Orders.gone

    def planted(self, folder, name='claude'):
        write(folder / name, '#!/bin/sh\n: > "$HOME/planted-program-ran"\nexit 91\n').chmod(0o755)
        self.addCleanup(lambda: self.assertFalse((self.home / 'planted-program-ran').exists()))

    def front(self, *folders):
        path = os.pathsep.join(map(str, (*folders, self.tools, Path(sys.executable).parent, '/usr/bin', '/bin')))
        self.pipe = Pipe(self, self.root, PATH=path)
        self.pipe.get('/data')

    def test_unrelated_broken_projects_never_block_start_or_supply_tools(self):
        other = self.home / 'odd'
        self.planted(other / 'bin')
        self.front(other / 'bin')
        write(self.kept, dict(version=1, projects=[self.project, str(other)]))
        for value in ('gitdir: ../missing/worktrees/gone', 'not a repository', 'gitdir: ../apart', 'gitdir: ..'):
            with self.subTest(value=value):
                (self.home / 'apart').mkdir(exist_ok=True)
                write(other / '.git', value + '\n')
                self.assertEqual(self.pipe.post(self.order)[0], 200)
        (other / '.git').unlink()
        (other / '.git/worktrees/missing').mkdir(parents=True)
        self.wait_end(self.send(self.order)['result']['id'])
        [call] = self.calls.read_text().splitlines()
        self.assertNotIn(str(other / 'bin'), json.loads(call)['env']['PATH'].split(os.pathsep))

    def test_unreadable_registrations_do_not_block_a_different_project(self):
        other = self.home / 'elsewhere'
        self.git('init', '-q', str(other))
        trees = other / '.git/worktrees'
        trees.mkdir(mode=0)
        self.addCleanup(trees.chmod, 0o700)
        write(self.kept, dict(version=1, projects=[self.project, str(other)]))
        code, shown = self.pipe.post(self.order)
        self.assertEqual(code, 200, shown)

    def test_stop_with_broken_sibling_and_missing_registration(self):
        name = self.slow()
        other = self.home / 'other'
        write(other / '.git', 'gitdir: ../gone/worktrees/x\n')
        write(self.kept, dict(version=1, projects=[self.project, str(other)]))
        (self.root / '.git/worktrees/half').mkdir(parents=True)
        stop = dict(project=self.project, action='order-stop', order=name)
        self.preview(stop)
        self.send(stop)
        self.assertEqual(self.wait_end(name)['result'], 'stopped')
        self.gone()

    def test_stop_only_visits_the_selected_order(self):
        name = self.slow()
        link = self.mine / 'o-1700000000000-abcdef'
        link.symlink_to(self.mine / name)
        stop = dict(project=self.project, action='order-stop', order=name)
        self.assertEqual(self.pipe.post(stop | dict(order=link.name))[0], 409)
        self.assertEqual(self.pipe.post(self.order)[0], 409)
        self.send(stop)
        self.assertEqual(self.wait_end(name)['result'], 'stopped')
        self.gone()

    def test_cli_with_a_personal_interpreter(self):
        tool = self.tools / 'claude'
        (self.tools / 'fixture-runtime').symlink_to(sys.executable)
        write(tool, '#!/usr/bin/env fixture-runtime\n' + tool.read_text().partition('\n')[2])
        self.assertIn('read', self.pipe.get('/orders')['clis']['claude']['may'])
        self.preview(self.order)
        self.wait_end(self.send(self.order)['result']['id'])

    def test_help_cannot_use_an_interpreter_linked_into_a_project(self):
        other, wrapper = self.home / 'elsewhere', self.home / 'wrapper'
        self.git('init', '-q', str(other))
        self.planted(other, 'node')
        wrapper.mkdir()
        (wrapper / 'node').symlink_to(other / 'node')
        (self.tools / 'node').symlink_to(sys.executable)
        tool = self.tools / 'claude'
        write(tool, '#!/usr/bin/env node\n' + tool.read_text().partition('\n')[2])
        write(self.kept, dict(version=1, projects=[self.project, str(other)]))
        self.front(wrapper)
        self.assertIn('read', self.pipe.get('/orders')['clis']['claude']['may'])
        self.wait_end(self.send(self.order)['result']['id'])
        self.assertNotIn(str(wrapper), json.loads(self.calls.read_text())['env']['PATH'].split(os.pathsep))

    def test_worktrees_are_not_settings(self):
        huge = self.root / '.claude/worktrees/other/movie'
        with write(huge, b'').open('wb') as stream:
            stream.truncate(128 * 1024 * 1024 + 1)
        self.preview(self.order)
        self.wait_end(self.send(self.order, lambda: write(huge, 'changed'))['result']['id'])

    def test_document_and_mcp_settings_are_rechecked(self):
        for name in ('AGENTS.md', 'CLAUDE.md', '.mcp.json'):
            with self.subTest(name=name):
                self.send(self.order, lambda: write(self.root / name, 'new'), 'refused')
        self.assertFalse(self.calls.exists())

    def test_program_in_another_listed_worktree_is_excluded_at_launch(self):
        other, work = self.home / 'other', self.home / 'copy'
        self.git('init', '-q', str(other))
        self.git('-C', str(other), 'worktree', 'add', '-q', '--orphan', '-b', 'side', str(work))
        (other / '.git/worktrees/incomplete').mkdir()
        self.planted(work / 'bin')
        self.planted(work / 'bin', 'ps')
        write(self.kept, dict(version=1, projects=[self.project, str(other)]))
        self.front(work / 'bin')
        self.wait_end(self.send(self.order)['result']['id'])
        self.assertNotIn(str(work / 'bin'), json.loads(self.calls.read_text())['env']['PATH'].split(os.pathsep))

    def test_another_spelling_of_a_listed_project(self):
        other = self.home / 'MiXeD'
        alias = self.home / 'mixed'
        self.git('init', '-q', str(other))
        self.planted(other / 'bin')
        if not alias.exists():
            alias.symlink_to(other)
        self.assertTrue(alias.samefile(other))
        write(self.kept, dict(version=1, projects=[self.project, str(other)]))
        self.front(alias / 'bin')
        self.assertIn('read', self.pipe.get('/orders')['clis']['claude']['may'])
        self.wait_end(self.send(self.order)['result']['id'])
        self.assertNotIn(str(alias / 'bin'), json.loads(self.calls.read_text())['env']['PATH'].split(os.pathsep))

    def test_index_refresh_at_yes_and_dispatch(self):
        data = self.startable()
        self.git('add', 'feature_list.json')
        self.assertEqual(self.pipe.post(data)[0], 200)
        def refresh():
            os.utime(self.list)
            self.git('status', '--porcelain')
            index = self.root / '.git/index'
            copy = index.with_suffix('.copy')
            shutil.copyfile(index, copy)
            copy.replace(index)
        refresh()
        self.send(data, refresh)

    def test_repeat_accepts_only_the_cache_root_link(self):
        tip = fake_tip(self.root)
        cache = self.home / 'alias'
        (self.home / 'cache').mkdir(exist_ok=True)
        cache.symlink_to(self.home / 'cache')
        pipe = Pipe(self, self.root, XDG_CACHE_HOME=str(cache))
        place = Path(pipe.get('/tip', self.project)['words']['verify-again']).parent
        write(place / 'verified.json', {tip: dict(result='pass')})
        action = dict(action='verify-again', project=self.project, commit=tip)
        self.send(action, pipe=pipe)
        self.assertTrue((place / 'repeat.log').exists())

    def test_repeat_rechecks_the_destination_of_the_cache(self):
        tip = fake_tip(self.root)
        cache = self.home / 'cache'
        cache.mkdir(exist_ok=True)
        place = Path(self.pipe.get('/tip', self.project)['words']['verify-again']).parent
        write(place / 'verified.json', {tip: dict(result='pass')})
        action = dict(action='verify-again', project=self.project, commit=tip)
        def switch():
            cache.rename(self.home / 'original')
            cache.symlink_to(self.home / 'other')
            write(self.home / 'other' / place.relative_to(cache) / 'verified.json', {tip: dict(result='pass')})
        row = self.send(action, switch, state='refused')
        self.assertEqual(row['why'], 'changed')
        self.assertFalse((place / 'repeat.log').exists())

    def test_unsafe_log_parent_is_refused_before_launch(self):
        tip = fake_tip(self.root)
        place = Path(self.pipe.get('/tip', self.project)['words']['verify-again']).parent
        outside = self.home / 'redirect'
        write(outside / 'verified.json', {tip: dict(result='pass')})
        place.parent.mkdir(exist_ok=True, parents=True)
        place.symlink_to(outside)
        action = dict(action='verify-again', project=self.project, commit=tip)
        row = self.send(action, state='refused')
        self.assertEqual(row['why'], 'log')
        self.assertFalse((outside / 'repeat.log').exists())
        self.assertFalse((self.home / 'ran').exists())


if __name__ == '__main__':
    unittest.main()
