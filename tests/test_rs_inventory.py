"""FEAT-023, R3. Compare inventory, pending and candidate."""
import json
import os
from pathlib import Path
import random
import sys
import tempfile
import unittest
from unittest.mock import patch

import rs_probe
from rs_probe import ROOT, Raised, ask, same
from test_rs_base_limit import invoke

import git_candidate as candidate
import inventory
import pending

JOINED = '--joined' in sys.argv
if JOINED:
    sys.argv.remove('--joined')


def document(**more):
    return dict(dict(format_version=1, framework_version='0.9.0', manifest_format=1, work_record_format=1, files={}), **more)


def entry(digest=None, owner='framework'):
    return dict(ownership=owner, sha256=digest)


class Project(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve() / 'shop'
        self.root.mkdir()

    def write(self, name, data):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(data, bytes):
            path.write_bytes(data)
        else:
            path.write_text(data if isinstance(data, str) else json.dumps(data), encoding='utf-8')
        return path

    def installed(self, *functions, framework=ROOT):
        for name in functions:
            module = pending if name in ('pending', 'is_new', 'left') else inventory
            with self.subTest(name=name):
                same(self, lambda: getattr(module, name)(self.root), module.__name__ + '.' + name,
                     root=self.root, framework=framework)


class Inventory(Project):
    def test_r3_versions_and_formats(self):
        same(self, inventory.declared, 'inventory.declared', framework=ROOT)
        for text in ('0.9.0', '1.000.９', '٠.٢.03\n', '1.0.0\n\n', '1.2.', 'v1.2.3', '1..3', '1.².3', '1.2.3.4',
                     '9' * 40 + '.0.0', '9' * 4301 + '.0.0', None, False, {}, 1.0,
                     *(s + '.0.0' for s in ('\U00010d41', '\U00011de0') if s.isdecimal())):
            same(self, lambda: inventory.version_key(text), 'inventory.version_key', text=text)
        for value in (1, 1.0, 0, False, True, None, ['1'], '1', {'v': '\u200b'}, 1.25):
            same(self, lambda: inventory.require_format('work_record', value), 'inventory.require_format',
                 framework=ROOT, kind='work_record', value=value)
        version = self.write('.agents/schemas/versions.json', {})
        with patch.object(inventory, 'VERSIONS', version):
            info = dict(framework_version='1.2.3', formats={'manifest': dict(current=2, supported=[1, 2])})
            for one in ({}, {'framework_version': 'one'}, '{', b'\xff', info):
                self.write(version, one)
                same(self, inventory.declared, 'inventory.declared', framework=self.root)
            same(self, lambda: inventory.require_format('manifest', 8), 'inventory.require_format',
                 framework=self.root, kind='manifest', value=8)
            for one in ([], 'null'):
                self.write(version, one)
                self.error(AttributeError, inventory.declared, 'inventory.declared', framework=self.root)

    def error(self, kind, work, name, **args):
        with self.assertRaises(kind) as python:
            work()
        with self.assertRaises(Raised) as rust:
            ask(name, **args)
        self.assertEqual(str(python.exception), str(rust.exception))

    def test_r3_manifest_and_inventory(self):
        self.installed('load', 'status', 'describe', 'check_manifest')
        for name, function in (('.agents/agentic.json', 'check_manifest'), (inventory.INVENTORY, 'load')):
            for data in ('{', b'\xff', b'\xef\xbb\xbf{}', '[1]', 'null', '{"é":\r\n!', {}, {'version': True},
                         {'version': 1.0}, {'version': 2}, '{"version":0,"version":1}'):
                self.write(name, data)
                self.installed(function)
        for change in (dict(format_version=False), dict(format_version=1.0), dict(work_record_format=2),
                       dict(manifest_format='1'), dict(files=[]), dict(framework_version='legacy'),
                       dict(framework_version='0.10.0'), dict(framework_version='9' * 65 + '.0.0'), dict(framework_version=None)):
            self.write(inventory.INVENTORY, document(**change))
            self.installed('load')
        for item in (None, {}, {'ownership': 'framework'}, entry(owner='mine'), entry('F' * 64), entry('a' * 64 + '\n'),
                     entry('b' * 63), entry(10 ** 63), entry('12' * 32), entry([])):
            self.write(inventory.INVENTORY, document(files={'one': item}))
            self.installed('load')
        path = self.root / inventory.INVENTORY
        path.unlink()
        path.symlink_to('target')
        self.installed('load', 'status')
        self.write('.harness/target', document())
        self.installed('load', 'status', 'left')

    def test_r3_names(self):
        for relative in (None, 1, [], '/', '..', '.', '', 'a//b', './a', 'a/', 'a/./b', '../etc', 'a/../etc', '/a',
                         '\\win', 'a\nb', 'a\u202eb', '.git/x', 'foo.../bar', 'a/\u200b', 'a\x00b', '\udcff'):
            same(self, lambda: inventory.plain_path(relative), 'inventory.plain_path', relative=relative)
            if isinstance(relative, str):
                self.write(inventory.INVENTORY, document(files={relative: entry()}))
                self.installed('load')

    def test_r3_payload_and_all_four_states(self):
        path = self.write('one', bytes(range(256)))
        digest = inventory.digest(path)
        for name in ('folder/value', 'b', 'a', 'a\nb', 'a\u200b', 'node_modules/x', '.git/config', 'x.pyc',
                     '__pycache__/x', '.harness/foo', 'folder/.env'):
            self.write(name, 'x')
        (self.root / 'link').symlink_to(path)
        (self.root / 'dir').symlink_to('folder')
        os.mkfifo(self.root / 'pipe')
        self.installed('payload')
        for file in (path, self.root, self.root / 'absent', self.root / 'missing/child', path / 'child',
                     self.root / 'link', self.root / 'folder/../one', Path('/etc/hosts')):
            with self.subTest(file=file):
                same(self, lambda: inventory.digest(file), 'inventory.digest', path=file)
        files = {key: entry(digest) for key in ('one', 'a\u200b', 'a\nb', 'link', 'nothing', 'folder', 'pipe', 'one/child')}
        files.update({'b': entry(), 'a': entry(owner='seed')})
        self.write(inventory.INVENTORY, document(files=files))
        self.installed('status', 'describe')
        self.write(inventory.INVENTORY, document(files={'one': {'ownership': 'framework'}}))
        self.error(KeyError, lambda: inventory.status(self.root), 'inventory.status', root=self.root, framework=ROOT)

    def test_r3_linked_roots(self):
        link = self.root.parent / 'link'
        link.symlink_to(self.root)
        self.root = link
        version = self.write('.agents/schemas/versions.json', inventory.declared())
        self.write('.agents/agentic.json', {})
        self.write('README.md', '<!--smff:write x-->')
        self.write(inventory.INVENTORY, document(files={'PROJECT.md': entry()}))
        with patch.object(inventory, 'VERSIONS', version):
            self.installed('load', 'status', 'describe', 'check_manifest', 'payload', 'pending', 'is_new', 'left', framework=link)
            same(self, inventory.declared, 'inventory.declared', framework=link)
            same(self, lambda: inventory.require_format('manifest', 1), 'inventory.require_format',
                 kind='manifest', value=1, framework=link)
        same(self, lambda: inventory.digest(version), 'inventory.digest', path=version)

    def test_r3_links_in_a_project(self):
        root = self.root
        (root / '.agents').mkdir()
        (root / '.harness').symlink_to(self.write('../shared/installed.json', document()).parent)
        file = self.write('shared-skills/x', '<!--smff:write x-->')
        (root / '.agents/skills').symlink_to('../shared-skills')
        (root / 'steering').symlink_to('shared-skills')
        (file.parent / 'a.md').symlink_to(file)
        for name in ('README.md', 'PROJECT.md'):
            (root / name).symlink_to(file)
        (root / '.agents/agentic.json').symlink_to(self.write('manifest', {}))
        files = {name: entry(inventory.digest(file)) for name in ('.agents/skills/x', 'README.md')}
        self.write(inventory.INVENTORY, document(files=files))
        self.installed('load', 'status', 'describe', 'check_manifest', 'payload', 'pending', 'is_new', 'left')

    def test_r3_search_without_listing(self):
        file = self.write('hidden/x', 'x')
        self.addCleanup(file.parent.chmod, 0o700)
        file.parent.chmod(0o311)
        self.installed('payload')
        same(self, lambda: inventory.digest(file), 'inventory.digest', path=file)

    def test_r3_depth_limit(self):
        # Python 3.15 can read these. Earlier decoders can raise RecursionError. The kernel stops at 1000.
        deep = '{"body":' * 3000 + 'true' + '}' * 3000
        self.write(inventory.INVENTORY, json.dumps(document())[:-1] + ',"extra":' + deep + '}')
        self.write('.agents/agentic.json', deep)
        self.write(pending.FEATURES, deep)
        for fn in (inventory.load, pending.left, inventory.check_manifest, pending.pending):
            try:
                self.assertIsNotNone(fn(self.root))
            except RecursionError:
                pass
            with self.assertRaisesRegex(Raised, 'nested too deep'):
                ask(fn.__module__ + '.' + fn.__name__, root=self.root, framework=ROOT)


class Pending(Project):
    def test_r3_marks_and_sections(self):
        for line in ('<!--smff:write-->', '<!--smff:write--> -->', '<!-- smff:write  How?  -->  ', '<!--smff:write! -->',
                     ' <!--smff:write\u2002x--> y -->', 'x <!--smff:write -->', '<!-- smff:writer x -->', '<!-- smff:write \n -->'):
            def marker():
                found = pending.MARKER.match(line)
                return found and found.group(1).strip()
            same(self, marker, 'pending.marker', line=line)
        parts = ['<!--', '-->', '<!-- smff:write x -->', '#', '##', ' ', '  ', '\t', '\n', 'a', 'b c', '```', '~~~',
                 '-', '\u2028', '# T ##', '\xa0', '<', '!--', '\n#\n', '\n   ### ###\n', '_', '\u0301']
        chance = random.Random(7)
        text = '\n'.join(''.join(chance.choices(parts, k=8)) for _ in range(1500))
        path = self.write('PROJECT.md', text)
        for sectioned in (False, True):
            same(self, lambda: pending._document(path, sectioned), 'pending.of_document', text=text, sectioned=sectioned)

    def test_r3_features_and_left(self):
        path = self.write(pending.FEATURES, '')
        for text in ('null', 'true', '2.0', '"x"', '[]', '{}', '{', '{"features":true}', '{"project":"smff:write", "features":[]}',
                     '{\n"features":0,\n"project":"smff:write  Name  "}', '{"project":"smff:writer","features":{}}'):
            path.write_text(text)
            same(self, lambda: pending._features(path), 'pending.of_features', text=text)
        self.write('steering/.z.md', '<!--smff:write z-->')
        self.write('steering/a.md', '<!--smff:write a-->')
        self.write('README.md', b'\xff\r\n<!-- smff:write x -->')
        self.write('DESIGN.md', '# D\r\n## Two')
        self.write('other', '\t\v\f ')
        self.write(r'a\b', 'x')
        for data in ('{', document(), document(files={'PROJECT.md': entry()}), None):
            if data is not None:
                self.write(inventory.INVENTORY, data)
            else:
                self.write('PROJECT.md', '# T')
                self.write(inventory.INVENTORY, '{')
            self.installed('pending', 'is_new')
            for name in ('', 'PROJECT.md', 'other', 'absent', 'README.md', 'steering/a.md', pending.FEATURES,
                         './PROJECT.md', 'PROJECT.md/', 'steering//a.md', 'a\\b', str(path), '../escape'):
                with self.subTest(name=name):
                    same(self, lambda: pending.left(self.root, name), 'pending.left', root=self.root, framework=ROOT, file=name)
        self.write(pending.FEATURES, b'\xff')
        self.installed('pending')


class Candidate(Project):
    def git(self, *args):
        env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
        env.update(GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_NOSYSTEM='1')
        return invoke(self.root, 'git', '-c', 'user.name=Test', '-c', 'user.email=test@example.com', *args,
                      env=env, timeout=10).stdout.decode().strip()

    def compare(self, function, **values):
        args = values.copy()
        if 'folder' in args:
            args['directory'] = args.pop('folder')
        same(self, lambda: getattr(candidate, function)(self.root, **args), 'candidate.' + function, root=self.root, **values)

    def snapshot(self):
        self.git('add', '.')
        self.git('commit', '-qm', 'one')
        return self.git('rev-parse', 'HEAD')

    def status(self):
        self.compare('worktree_clean')
        self.compare('candidate_paths_dirty')

    def test_r3_untracked_even_if_hidden(self):
        self.git('init', '-q')
        self.git('config', 'status.showUntrackedFiles', 'no')
        self.write('extra', 'x')
        self.assertFalse(candidate.worktree_clean(self.root))
        self.status()

    def test_r3_commits_names_history_and_changes(self):
        for names in ([], ['progress/', 'feature_list.json'], ['progress'], ['progress/x', 'feature_list.json\n']):
            same(self, lambda: candidate.only_state_paths(names), 'candidate.only_state_paths', paths=names)
        self.status()
        self.compare('paths_in_history', folder='docs/')
        self.git('init', '-q')
        self.compare('paths_in_history', folder='docs/')
        self.write('docs/x', b'\0\xff')
        self.write('docs/y', 'two').chmod(0o755)
        self.write('docs/*', '*')
        self.write('docs/:x', ':')
        self.write('docs/line\nend', 'hi')
        (self.root / 'link').symlink_to('docs/x')
        self.write('.gitignore', 'ignore\n')
        first = self.snapshot()
        self.git('mv', 'docs/x', 'new')
        second = self.snapshot()
        self.write('ignore', 'hidden')
        for path in (None, 'progress/work/note', 'feature_list.json', 'progress.txt', 'feature_list.json\n', 'new'):
            if path:
                self.write(path, 'dirty')
            self.status()
        self.git('mv', 'docs/y', 'moved')
        self.compare('candidate_paths_dirty')
        for relative in ('docs', 'docs/', 'docs/y', 'docs/x', 'docs/*', 'docs/:x', 'docs/line\nend', './docs/y', 'missing', 'link'):
            for function in ('tree_entry', 'optional_blob_at', 'regular_blob_at'):
                self.compare(function, revision=first, relative=relative)
        self.compare('regular_blob_at', revision='HEAD', relative='link', label='proof')
        self.compare('tree_entry', revision='unknown', relative='missing')
        self.compare('tree_entry', revision=first, relative='x\0y')
        self.compare('paths_in_history', folder='docs/')
        for left, right in ((first, second), (second, first), ('bad', second)):
            self.compare('changed_paths', base=left, candidate=right)
            self.compare('merge_base', first=left, second=right)
            self.compare('require_ancestor', ancestor=left, descendant=right, field='base')
        for value in (None, True, 1, 'HEAD', first, first.upper(), first + '\n', first + '\n\n', self.git('rev-parse', 'HEAD:new'),
                      'a' * 64, '0' * 40, first[:7]):
            self.compare('require_commit', value=value, field='revision')
        self.root /= 'docs'
        for value in ('0' * 40, 'a' * 40 + '\n'):
            self.compare('require_commit', value=value, field='id')
        self.compare('candidate_paths_dirty')
        self.compare('paths_in_history', folder='docs/')

    def test_r3_sha256_repository(self):
        self.git('init', '-q', '--object-format=sha256')
        self.write('progress\u200b/hidden', 'x')
        head = self.snapshot()
        self.compare('require_commit', value=head, field='head')
        self.compare('require_commit', value=head + '\n', field='head')
        self.compare('tree_entry', revision=head, relative='progress\u200b/hidden')

    def test_r3_submodule_changes_count(self):
        project = self.root
        self.git('init', '-q')
        self.root = project / 'child'
        self.root.mkdir()
        self.git('init', '-q')
        self.write('.gitattributes', 'file filter=a=b\n')
        self.write('file', 'first')
        head = self.snapshot()
        self.root = project
        self.write('.gitmodules', '[submodule "child"]\npath = child\n')
        self.git('add', '.gitmodules')
        self.git('update-index', '--add', '--cacheinfo', '160000', head, 'child')
        self.git('commit', '-qm', 'child')
        for value in (None, 'other'):
            if value:
                os.utime(self.write('child/file', value), (1, 1))
            self.status()
        self.git('-C', 'child', 'config', 'filter.a=b.clean', 'tr a-z A-Z')
        self.compare('candidate_paths_dirty')

    def test_r3_a_filter_of_the_project_decides_what_is_a_change(self):
        # As with Git LFS: what is committed is not what the folder has, and nobody changed it.
        self.git('init', '-q')
        self.git('config', 'filter.big.clean', 'tr a-z A-Z')
        self.write('.gitattributes', 'file filter=big\n')
        self.write('file', 'first')
        self.snapshot()
        os.utime(self.root / 'file', (1, 1))
        self.assertTrue(ask('candidate.worktree_clean', root=self.root))
        self.assertEqual(ask('candidate.candidate_paths_dirty', root=self.root), [])
        for text in ('first', 'other'):
            os.utime(self.write('file', text), (2, 2))
            self.status()
        self.compare('regular_blob_at', revision='HEAD', relative='file')

    def test_r3_a_revision_is_never_an_option(self):
        self.git('init', '-q')
        self.write('file', 'first')
        self.snapshot()
        with self.assertRaises(Raised):
            ask('candidate.changed_paths', root=self.root, base='--output=RAN', candidate='HEAD')
        self.assertFalse((self.root / 'RAN').exists())


class Shadows(Project):
    def test_r3_existing_cases(self):
        for module, names in ((pending, ('pending', 'is_new')), (inventory, ('load', 'status', 'payload'))):
            for name in names:
                rs_probe.shadow(module, name, lambda root, key=module.__name__ + '.' + name: (key, dict(root=root, framework=ROOT)))
        suites = ['test_install.' + name + 'Tests' for name in ('Marker', 'Heading', 'FeatureList', 'NewProject')]
        suites.extend(['test_inventory.ExportInventoryTests', 'test_inventory.LegacyAdoptionTests'])
        self.assertTrue(rs_probe.run(*suites))
        self.assertEqual(rs_probe.DIFFERENT, [])

    @unittest.skipUnless(JOINED, 'phases 3 and 4')
    def test_r3_joined(self):
        self.write('.agents/agentic.json', {'version': 1})
        self.write(inventory.INVENTORY, document(files={pending.BRIEF: entry()}))
        self.write(pending.FEATURES, {'features': []})
        args = dict(root=self.root, framework=ROOT)
        self.assertEqual(ask('optional.manifest', **args)['version'], ask('inventory.check_manifest', **args))
        self.assertEqual(ask('workflow_store.read_state_json', relative=inventory.INVENTORY, **args)[1], ask('inventory.load', **args))
        text = ask('safe_fs.read_text', relative=pending.FEATURES, **args)
        self.assertEqual(ask('pending.left', **args), [[pending.FEATURES, *p] for p in ask('pending.of_features', text=text)])


if __name__ == '__main__':
    unittest.main()
