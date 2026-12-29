"""FEAT-023 R2/R3. The kernel answers the same questions as events, git_state and impl_log."""
from datetime import datetime, timezone
import fcntl
import inspect
import json
import os
from pathlib import Path
import select
import sys
import tempfile
import unittest
from unittest.mock import patch

import rs_probe
from rs_probe import ask, same
from test_rs_base_limit import invoke

import activity
import events
import git_state
import impl_log
import optional


class Folder(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.shop = self.root / 'a shop'
        self.shop.mkdir()

    def compare(self, module, name, **args):
        same(self, lambda: getattr(module, name)(**args), module.__name__ + '.' + name, **args)


class Events(Folder):
    def test_r2_r3_every_event_field_and_choice_in_order(self):
        same(self, lambda: events.KNOWN, 'events.KNOWN')
        for event, fields in events.KNOWN.items():
            for field, kind in fields.items():
                if isinstance(kind, tuple):
                    for value in (*kind, 'other!', None, [kind[0]]):
                        log = {field: value, 'feature': 'F-6'}
                        same(self, lambda: events._known(event, log), 'events.known', event=event, log=log)

    def test_r3_each_kind_at_its_boundaries(self):
        limits = {
            'count': [-1, 0, 1.0, 10**15 - 1, 10**15, 10**50],
            'seconds': [-0.1, -0.0, 0, 10**9 - 0.1, 10**9, float('inf'), float('nan')],
            'word': ['a-Z_é.:+９', 'α' * 100, 'α' * 101, 'a b', 'a\u0345', '🙂', '\udc80'],
            'name': ['🙂' * 200, 'á' * 201, ' ', '\u2028', '\u200d', 'x\x00', '\udcff'],
            'names': [[], ['x'] * 50, ['x'] * 51, ['x', '']],
            'times': [[['a', 1]] * 10, [['x', 1]] * 11, [['a', True]], [['b', 1.2]], [['a', 2, 3]]],
            'moment': ['0000-82-33T24:61:99Z', '１２３４-12-01T10:20:30Z', '2000-01-01T00:00:00Z\n'],
            'commit': ['a' * 40, '1' * 64, 'a' * 40 + '\n', 'A' * 40, '0' * 41],
            'tree': ['a' * 64, '0' * 40, 'x' * 40],
        }
        self.assertEqual(limits.keys(), events.KINDS.keys())
        for kind, values in limits.items():
            for value in [None, False, '', {}, *values]:
                same(self, lambda: events.KINDS[kind](value), 'events.holds', kind=kind, value=value)

    def test_r3_lines_from_both_writers(self):
        # The probe listener gets a fixed clock and agent. Phase 8 owns rotation and the production listener.
        event = 'tests finished'
        at = datetime(2026, 12, 28, 1, 2, 3, tzinfo=timezone.utc)
        path = self.shop / '.harness/tests.jsonl'
        path.parent.mkdir()
        path.touch()
        log = dict(suite='ñ', seconds=1.5, feature='F-6', tree=None, failures=['x' * 200] * 50, extra='ignored')
        count = 30
        expected = {}
        with patch.object(activity, 'datetime') as clock, patch.dict(os.environ, HARNESS_AGENT='tester'):
            clock.now.return_value = at
            for who in ('python', 'rust'):
                activity.receive(self.shop, event, None, events._known(event, dict(log, suite=who)))
                expected[who] = path.read_bytes()
                path.write_bytes(b'')
            with path.open('ab') as held:
                fcntl.flock(held, fcntl.LOCK_EX)
                child = rs_probe.start('events.write', root=self.shop, event=event, log=dict(log, suite='rust'),
                                       count=count, at=int(at.timestamp()))
                try:
                    self.assertTrue(select.select([child.stdout], [], [], 5)[0])
                    self.assertEqual(child.stdout.readline(), b'locked by Python\n')
                    self.assertEqual(path.stat().st_size, 0)
                    fcntl.flock(held, fcntl.LOCK_UN)
                    for _ in range(count):
                        activity.receive(self.shop, event, None, events._known(event, dict(log, suite='python')))
                    self.assertEqual(rs_probe.answer(child, 15), count)
                finally:
                    if child.poll() is None:
                        child.kill()
                    child.communicate()
        self.assertCountEqual(path.read_bytes().splitlines(keepends=True), list(expected.values()) * count)

    def test_r3_joined_listeners(self):
        if not JOINED:
            self.skipTest('run with --joined after phase 4')
        files = ['.agents/lib/' + name + '.py' for name in ('one', 'two', 'three', 'absent')]
        for name in files[:-1]:
            (self.root / name).parent.mkdir(exist_ok=True, parents=True)
            (self.root / name).touch()
        catalogue = self.root / optional.CATALOGUE
        catalogue.parent.mkdir()
        modules = {name: dict(paths=paths, listeners=paths, purpose='test', settings=[], commands=[])
                   for name, paths in [('yes', files[:3]), ('no', files[3:])]}
        catalogue.write_text(json.dumps(dict(format_version=1, modules=modules, on_by_default=[])))
        listeners = [('yes', files[2], 'well'), ('yes', files[1], 'panic'), ('yes', files[0], 'error'),
                     ('no', files[3], 'well'), ('yes', 'other', 'well')]
        heard = []

        def report(module, name):
            def receive(root, event, properties, log):
                heard.append(['.agents/lib/' + name + '.py', event, properties, log])
                if name == 'one':
                    raise RuntimeError()
                if name == 'two':
                    raise SystemExit(1)
            return type('Recorder', (), dict(receive=staticmethod(receive)))

        with patch.object(optional, 'ROOT', self.root), patch.object(optional, 'report', report):
            for event, log in [('spec checked', dict(feature='F-1', ignored=True)), ('else', {}), ('spec checked', None)]:
                heard.clear()
                events.emit(self.root, event, {'private': 1}, log)
                self.assertEqual(len(heard), 3)
                same(self, lambda: heard, 'events.emit', root=self.root, event=event, log=log,
                     properties={'private': 1}, listeners=listeners)
            catalogue.write_text('{')
            self.assertEqual(ask('events.emit', root=self.root, event='test', listeners=listeners), [])


class Git(Folder):
    def git(self, *args, data=None):
        env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
        env.update(GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_NOSYSTEM='1')
        return invoke(self.shop, 'git', *args, env=env, data=data, timeout=10).stdout.strip().decode()

    def unknown(self, words, name, **args):
        """What the Python takes for "no" is an error here (R4 of FEAT-024)."""
        self.assertRaisesRegex(rs_probe.Raised, words, ask, 'git_state.' + name, **args)

    def history(self, root, relative):
        for name in ('path_history', 'historical_versions'):
            self.compare(git_state, name, root=root, relative=relative)

    def places(self, root):
        for name in ('common_folder', 'repository', 'verification_place', 'in_verification_tree', 'head', 'require_repository'):
            self.compare(git_state, name, root=root)

    def seed(self):
        # Import arbitrary bytes without asking the working filesystem to represent the names.
        self.git('init', '-q', '-b', 'main')
        stream = b''
        for n, change in enumerate([b'M 100644 inline a[*]\ndata 5\na\0b\nc\nM 100644 inline x\xff\ndata 1\nx\n'
                                    b'M 100644 inline a blob\ndata 1\nx\n',
                                    b'D a[*]\nD a blob\n', b'M 100644 inline a[*]\ndata 0\n\n']):
            stream += b'commit refs/heads/main\ncommitter A <b@c> 170000000%d +0000\ndata 1\nm\n' % n + change + b'\n'
        self.git('fast-import', '--quiet', data=stream)
        return self.git('rev-parse', 'HEAD')

    def test_r3_no_git_empty_broken_and_nested(self):
        self.places(self.shop)
        self.history(self.shop, 'a')
        with patch.dict(os.environ, PATH=str(self.root)):
            self.unknown('No such file', 'common_folder', root=self.shop)
        self.git('init', '-q')
        self.places(self.shop)
        self.history(self.shop, 'a')
        nested = self.shop / 'nested'
        nested.mkdir()
        self.places(nested)
        self.history(nested, 'a')
        (self.shop / '.git/config').write_text('[broken')
        for name in ('common_folder', 'repository', 'verification_place'):
            self.unknown('cannot know the repository: fatal: bad config', name, root=self.shop)
        self.unknown('cannot read the settings of Git: fatal: bad config', 'runs', roots=[self.shop])

    def test_r3_history_replacements_and_odd_refs(self):
        tip = self.seed()
        self.places(self.shop)
        odd = 'refs/heads/x;touch${IFS}ran;/é'
        self.git('update-ref', odd, 'HEAD~2')
        self.unknown('missing is an ancestor', 'is_ancestor', root=self.shop, ancestor='missing', descendant=tip)
        for ref in (odd, 'HEAD~1'):
            self.compare(git_state, 'is_ancestor', root=self.shop, ancestor=ref, descendant=tip)
        for name in ('a[*]', 'a*', 'x\udcff', 'not-there', '../outside', '--help'):
            self.history(self.shop, name)
        self.git('replace', tip, 'HEAD~2')
        with patch.dict(os.environ, GIT_NO_REPLACE_OBJECTS='1', GIT_DIR='/missing'):
            self.history(self.shop, 'a[*]')
            # R4 of FEAT-024. Only ancestry ignores the replacement.
            self.assertFalse(git_state.is_ancestor(self.shop, odd, tip))
            self.assertTrue(ask('git_state.is_ancestor', root=self.shop, ancestor=odd, descendant=tip))
        self.assertFalse((self.shop / 'ran').exists())

    def test_r3_broken_batch_headers_paths_and_objects(self):
        self.seed()
        for common in ('bad\udcfe', 'bad\udcff\udcfd'):
            self.compare(git_state, 'verification_place', root=self.shop, common=self.root / common)
        self.history(self.shop, 'a blob')  # a deletion gives "revision:a blob missing"
        self.history(self.shop, 'a\0b')
        (self.shop / '.git/refs/heads/main').write_text('b' * 40 + '\n')
        self.compare(git_state, 'head', root=self.shop)
        for name in ('path_history', 'historical_versions'):
            self.unknown('cannot read the commit of HEAD', name, root=self.shop, relative='a[*]')

    def test_r3_worktrees_verification_and_shallow(self):
        self.seed()
        tree = self.root / 'side\n'
        self.git('worktree', 'add', '-q', '--detach', '--no-checkout', tree)
        mark = tree / git_state.VERIFICATION_MARK
        mark.parent.mkdir()
        mark.touch()
        with patch.dict(os.environ, XDG_CACHE_HOME=str(self.root / 'cache'), GIT_COMMON_DIR='/else'):
            self.places(tree)
            self.history(tree, 'a[*]')
            for common in (self.shop / '.git', self.root / 'elsewhere'):
                for name in ('verification_place', 'repository'):
                    self.compare(git_state, name, root=tree, common=common)
        other = self.root / 'shallow'
        self.git('clone', '--no-checkout', '--depth=1', self.shop.as_uri(), other)
        self.places(other)
        for name in ('path_history', 'historical_versions'):
            self.unknown('only a part of its history', name, root=other, relative='a[*]')
        self.unknown('is an ancestor of HEAD', 'is_ancestor', root=other, ancestor=self.git('rev-parse', 'HEAD~2'), descendant='HEAD')

    def test_r3_settings_are_reported_and_do_not_run(self):
        self.seed()
        tracked = self.shop / 'tracked'
        tracked.write_text('before')
        self.git('add', 'tracked')
        tracked.write_text('after')
        marker = self.shop / 'ran'
        with (self.shop / '.git/config').open('ab') as out:
            out.write(b'''[core]
    fsmonitor = ./planted
    hooksPath = .
[diff "a"]
    textconv = ./planted
    external = ./planted
[filter "a=b"]
    clean = ./planted
    smudge = ./planted
[alias]
    odd = !./planted
    normal = status
[remote "test"]
    url = ext::./planted
[include]
    path = extra
[protocol "file"]
    allow = never
[unknown]
    cmd = x\\ny
    cmd = x\\ny
    helper
    driver = bad\xff
''')
        (self.shop / '.git/extra').write_text('[pager]\n log = ./planted\n')
        planted = self.shop / 'planted'
        planted.write_text('#!/bin/sh\ntouch ran\n')
        planted.chmod(0o755)
        (self.shop / '.gitattributes').write_text('tracked diff=a filter=a=b\n')
        same(self, lambda: git_state.runs(self.shop, self.shop), 'git_state.runs', roots=[self.shop] * 2)
        self.places(self.shop)
        self.history(self.shop, 'a[*]')
        self.assertFalse(marker.exists())
        # What the callers ask of the project of a person has its filters and its settings, in both languages.
        for args in (['status', '--porcelain=v1'], ['diff', '--', 'tracked'], ['odd'], ['no-such-command']):
            said = git_state._git(self.shop, *args)
            found = ask('git_state.git', root=self.shop, args=args)
            self.assertEqual((found['code'], found['out']), (said.returncode, said.stdout.decode('latin-1')), args)
        with patch.dict(os.environ, XDG_CACHE_HOME=f'{self.root}//a/./b/'):
            self.places(self.shop)

    def test_r3_process_start(self):
        for pid in (os.getpid(), 99999):
            self.compare(git_state, 'process_start', pid=pid)
        ps = self.root / 'ps'
        with patch.dict(os.environ, PATH=str(self.root), TZ='Asia/Tokyo'):
            for line in ('Sun Mar  3 09:08:07 2024', 'Tue Feb 29 01:02:03 2000', None, 'Sun Feb 29 2024', 'bad'):
                ps.write_text('#!/bin/sh\n[ "$LC_ALL:$TZ:$*" = "C:UTC0:-o lstart= -p 7" ] && ' + (f'echo "{line}"' if line else 'exit 1') + '\n')
                ps.chmod(0o755)
                if line and line.endswith(('29 2024', 'bad')):
                    self.unknown('process 7', 'process_start', pid=7)
                else:
                    self.compare(git_state, 'process_start', pid=7)


class Logs(Folder):
    def test_r3_headings_and_selection(self):
        for feature in ({}, {'name': None}, {'name': 'café'}, {'name': 7}):
            self.compare(impl_log, 'path', feature=feature)
        for title in ('fase ٠٢ — x', '*** PHASE03', 'fasE22xx', 'phase', 'one phase 2', 'Phase 0', '_phase 1'):
            for name in ('phase_heading', 'phase_number'):
                self.compare(impl_log, name, position=5, title=title)
        traces = ['R→test', 'R<n> <-> pruebas', 'R -> TESTS', 'xR ↔ tests', 'R → prueba', 'deviations R→test']
        for titles in [
                ['Phase 0', 'Phase 02', 'deviations', 'open-closed', 'pregunta', 'Q١', 'oldQ1', 'Q1a', 'Owner: answer',
                 'DUEÑO', 'bloque', 'abierta', 'Sin resolver', 'por decidir', 'Ronda', 'REVISIÓN', 'pre-review', 'fase3 review'],
                ['open', 'review', 'open items and deViations', 'round ٢', 'Reviews', 'Reviewing'],
                traces, traces + ['Trazabilidad', 'Traceability'], ['_review', 'xreview', 'review-2', 'Ronda 3'],
                ['review', 'not-open', 'open-source', 'xopen', 'Q11_', '_round3', 'x-rEVIEW']]:
            text = '\n'.join('## ' + title for title in titles)
            entries = impl_log.index(text)
            for previous in (None, 0, 2):
                same(self, lambda: impl_log.for_phase(entries, previous), 'impl_log.for_phase', text=text, previous=previous)
            same(self, lambda: impl_log.for_review(entries), 'impl_log.for_review', text=text)

    def test_r3_ranges_pointers_and_budget(self):
        root = self.root / 'link'
        root.symlink_to(self.shop)
        log = 'progress/impl_a.md'
        (root / 'progress').mkdir()
        (root / '.agents').mkdir()
        for data in (None, b'', b'# only prose', b'## Open   \xff  items\r\n\r\n',
                     b'## Phase 1\r\n### Open #\n#### Q2\n  \n# Review\n### Deviation\n', b'## open\n' * 24):
            if data is not None:
                (root / log).write_bytes(data)
            for choice, choose in [('phase', impl_log.for_phase), ('review', impl_log.for_review)]:
                same(self, lambda: impl_log.pointers(root, log, choose, what='work'), 'impl_log.pointers',
                     root=root, log=log, choose=choice, what='work')
        text = '# Title\r# ###\u0085## Phase   3\t  one\u00a0two ##\u2028### Nested\n\t~~~\n## x\n```\n#### a# #\n\v####### no\n###\n'
        self.compare(impl_log, 'index', text=text)
        (root / log).write_text(text)
        (root / 'feature_list.json').write_text(json.dumps({'features': [
            None, dict(name='a', status='in_progress'), dict(name='other', status='done')]}))
        for value in (None, True, 0, -1, 1.5, '2', 1, 100):
            (root / '.agents/agentic.json').write_text(json.dumps(dict(impl_log=dict(phase_section_lines=value))))
            self.compare(impl_log, 'budget', root=root)
            for names in (None, [], ['missing', 'a']):
                self.compare(impl_log, 'over_budget', root=root, names=names)
        for broken in (b'{', b'[]', b'\xff', b'{"impl_log":false}'):
            (root / '.agents/agentic.json').write_bytes(broken)
            self.compare(impl_log, 'budget', root=root)


class Today(unittest.TestCase):
    def test_r3_existing_cases(self):
        def shadow(module, name, fields, rust=None):
            def question(*args, **kwargs):
                return module.__name__ + '.' + (rust or name), dict(zip(fields.split(), args), **kwargs)
            rs_probe.shadow(module, name, question)

        shadow(events, '_known', 'event log', 'known')
        for name in ('common_folder', 'in_verification_tree', 'head', 'require_repository'):
            shadow(git_state, name, 'root')
        for name in ('path_history', 'historical_versions'):
            shadow(git_state, name, 'root relative')
        shadow(git_state, 'is_ancestor', 'root ancestor descendant')
        shadow(git_state, 'process_start', 'pid')
        # The phase brief closes over the previous phase number. The review
        # brief passes the review chooser directly.
        def pointers(root, log, chosen_by, shown=str, what='this task'):
            review = chosen_by is impl_log.for_review
            previous = None if review else inspect.getclosurevars(chosen_by).nonlocals['previous']
            return 'impl_log.pointers', dict(root=root, log=log, shown=shown(log), what=what,
                                             choose='review' if review else 'phase', previous=previous)

        rs_probe.shadow(impl_log, 'pointers', pointers)
        for name, fields in [('path', 'feature'), ('index', 'text'), ('phase_number', 'position title'),
                             ('for_phase', 'entries previous'), ('for_review', 'entries'),
                             ('phase_heading', 'position title'), ('budget', 'root'), ('over_budget', 'root names')]:
            shadow(impl_log, name, fields)
        suites = ['test_events.ListenerTests', 'test_impl_log', 'test_activity_file.PlaceTests',
                  'test_proofs_places.LostWorkTests.test_git_paths_keep_a_trailing_newline',
                  'test_workflow_classification.LightweightClassificationTests']
        if git_state.process_start(os.getpid()):
            suites.append('test_activity.RunTests.test_r10_the_start_of_a_process_is_in_utc_and_ends_with_it')
        self.assertTrue(rs_probe.run(*suites))
        self.assertEqual(rs_probe.DIFFERENT[:2], [])


JOINED = '--joined' in sys.argv
if __name__ == '__main__':
    if JOINED:
        sys.argv.remove('--joined')
    unittest.main()
