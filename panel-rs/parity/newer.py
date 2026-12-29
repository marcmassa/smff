"""Compare the framework state of a release with projects. Use trees as tips, no commits or remotes."""
import hashlib
import json
import os
from pathlib import Path
import select
import shutil
import subprocess
import time
import unittest
from unittest.mock import patch

from reads import Fixture, HERE, ROOT
import inventory
import panel_framework

GIT = """#!/bin/sh
case "$*" in
  *for-each-ref*) echo "$(cat "$HOME/tree") main"; exit ;;
  *rev-list*)
    echo asked >> "$HOME/$WHO"
    if test -f "$HOME/broken"; then echo "fatal: missing blob object" >&2; exit 1; fi ;;
esac
exec "$REAL" "$@"
"""

EXPORT = """#!/bin/sh
test "$1" = export || exit 1
cp -R "$HOME/release" "$2"
"""


def put(root, path, data):
    file = root / path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(data)
    return file


def installed(root, files):
    entries = {}
    for path, data in files.items():
        put(root, path, data)
        entries[path] = dict(ownership='framework', sha256=hashlib.sha256(data).hexdigest())
    record = dict(format_version=1, manifest_format=1, work_record_format=1,
                  framework_version=inventory.declared()['framework_version'], files=entries)
    put(root, inventory.INVENTORY, json.dumps(record).encode())
    put(root, '.agents/schemas/modules.json', b'{"format_version": 1, "modules": {}}')


class Checkout(Fixture):
    def tree(self):
        self.git('add', '-A')
        self.tip = self.git('write-tree').decode()
        (self.home / 'tree').write_text(self.tip)

    def start(self, algorithm='sha1'):
        if algorithm == 'sha256':
            self.root = self.home / 'wide'
            self.root.mkdir()
            self.git('init', '-q', '--object-format=sha256', '-b', 'main')
        self.release = self.home / 'release'
        installed(self.release, {'doc': b'main', 'extra': b'added', 'rewritten': b'export'})
        put(self.root, '.agents/schemas/versions.json', inventory.VERSIONS.read_bytes())
        put(self.root, '.agents/schemas/modules.json', (self.release / '.agents/schemas/modules.json').read_bytes())
        put(self.root, '.agents/bootstrap.sh', EXPORT.encode()).chmod(0o755)
        put(self.root, 'doc', b'main')
        put(self.root, 'other-name', b'old')
        put(self.root, 'rewritten', b'source')
        self.tree()
        put(self.home, 'git', GIT.encode()).chmod(0o755)
        env = patch.dict(os.environ, PATH=str(self.home) + ':' + os.environ['PATH'], REAL=shutil.which('git'), WHO='python')
        env.start()
        self.addCleanup(env.stop)
        self.origin = panel_framework.origin(self.root)
        self.origin.made = lambda **_: (self.tip, self.release, set(inventory.load(self.release)['files']))
        self.proc = None

    def framework(self, project):
        # Origin::of asks Git immediately on startup. Subclasses finish
        # installing their Git wrapper after start(), before this first query.
        if self.proc is None:
            self.proc = subprocess.Popen([HERE / 'target/debug/examples/probe', '--framework', self.root],
                                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=dict(os.environ, WHO='rust'))
            self.addCleanup(self.close)
        print(project, file=self.proc.stdin, flush=True)
        if not select.select([self.proc.stdout], [], [], 35)[0]:
            raise TimeoutError('no framework reply for ' + str(project))
        answer = self.proc.stdout.readline()
        self.assertTrue(answer, 'framework probe closed before replying')
        return answer.rstrip()

    def close(self):
        try:
            self.proc.stdin.close()
            self.assertEqual(self.proc.wait(10), 0)
        finally:
            self.proc.stdout.close()
            if self.proc.poll() is None:
                self.proc.kill()
                self.proc.wait()

    def project(self, name, **files):
        root = self.home / name
        root.mkdir()
        self.git('init', '-q', '-b', 'main', str(root))
        installed(root, files)
        return root

    def compare(self, root, state, newer):
        py = self.origin.state(root)
        self.assertEqual((py['state'], py['newer']), (state, newer), py)
        self.assertEqual(self.framework(root), json.dumps(py))
        return py


class Newer(Checkout):
    def test_versions(self):
        self.start()
        self.compare(self.root, 'origin', None)
        self.compare(self.project('same', doc=b'main', extra=b'added', rewritten=b'export'), 'current', False)
        self.compare(self.project('add-only'), 'behind', False)
        self.compare(self.project('known', doc=b'old'), 'behind', False)
        self.compare(self.project('generated', rewritten=b'prior export'), 'behind', False)
        self.compare(self.project('known-removal', gone=b'old'), 'behind', False)
        self.compare(self.project('unknown-removal', gone=b'new'), 'ahead', True)
        newer = self.project('later', doc=b'future')
        self.compare(newer, 'ahead', True)
        (newer / 'doc').write_bytes(b'local')
        self.assertEqual(self.compare(newer, 'behind', False)['changed'], 1)
        (newer / inventory.INVENTORY).unlink()
        self.compare(newer, 'no record', None)
        for who in ('python', 'rust'):
            self.assertEqual((self.home / who).read_text().splitlines(), ['asked'])

    def test_data_publishes_the_background_comparison(self):
        self.start()
        project = self.project('later', doc=b'future')
        expected = self.origin.state(project)
        self.assertIs(expected['newer'], True)
        put(self.home, 'config/smff/panel.json', json.dumps(dict(version=1, projects=[str(project)])).encode())
        command = [HERE / 'target/debug/examples/probe', '--requests', self.root, ROOT]
        with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                              env=dict(os.environ, WHO='background')) as process:
            limit = time.monotonic() + 10
            while True:
                print('/data', file=process.stdin, flush=True)
                [found] = json.loads(process.stdout.readline())['projects']
                if found.get('framework') is not None:
                    self.assertEqual(found['framework'], expected)
                    break
                self.assertLess(time.monotonic(), limit)
                time.sleep(0.05)

    def test_cut_and_tip_invalidate_both_caches(self):
        self.start()
        project = self.project('later', doc=b'future')
        self.compare(project, 'ahead', True)
        shallow = self.root / '.git/shallow'
        shallow.touch()
        self.compare(project, 'not known', None)
        self.compare(self.project('old', doc=b'old'), 'behind', False)
        shallow.unlink()
        self.compare(project, 'ahead', True)
        put(self.root, 'now-known', b'future')
        self.tree()
        self.compare(project, 'behind', False)
        for who in ('python', 'rust'):
            self.assertEqual((self.home / who).read_text().count('asked'), 4)

    def test_sha256_and_long_list(self):
        self.start('sha256')
        many = {f'gone-{i}': b'old' for i in range(110)}
        self.compare(self.project('known', **many), 'behind', False)
        result = self.compare(self.project('new', **many, last=b'\0\xff'), 'ahead', True)
        self.assertEqual((len(result['files']['behind']), result['behind']), (100, 114))

    def test_conflicts_seeds_and_baseless_entries(self):
        self.start()
        project = self.project('changed', doc=b'unknown', extra=b'added', rewritten=b'export', seed=b'starter')
        record = project / inventory.INVENTORY
        data = json.loads(record.read_text())
        data['files']['seed']['ownership'] = 'seed'
        data['files']['doc']['sha256'] = None
        record.write_text(json.dumps(data))
        self.assertEqual(self.compare(project, 'not known', False)['unknown'], 1)
        data['files']['doc']['sha256'] = hashlib.sha256(b'base').hexdigest()
        record.write_text(json.dumps(data))
        self.assertEqual(self.compare(project, 'current', False)['changed'], 1)
        (project / 'doc').unlink()
        self.assertEqual(self.compare(project, 'current', False)['changed'], 1)

    def test_history_error_and_retry(self):
        self.start()
        project = self.project('later', doc=b'future')
        (self.home / 'broken').touch()
        self.compare(project, 'not known', None)
        (self.home / 'broken').unlink()
        self.compare(project, 'ahead', True)


if __name__ == '__main__':
    unittest.main()
