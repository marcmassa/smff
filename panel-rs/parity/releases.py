"""A trusted fixture checkout with a tree for a tip, shared between both panels."""
from collections import Counter
import concurrent.futures
import fcntl
import json
import os
import subprocess
import time
import unittest

from newer import Checkout, HERE, put
import panel_framework


class Releases(Checkout):
    def setUp(self):
        super().setUp()
        self.start()
        self.project_root = self.project('installed', doc=b'main', extra=b'added', rewritten=b'export')
        self.base = self.home / 'cache/smff/releases'
        self.cache = self.base / self.tip
        self.exports = self.home / 'exports'
        self.exports.touch()
        git = self.home / 'git'
        git.write_text(git.read_text().replace('case "$*" in', '''case "$*" in
  *for-each-ref*) if test -f "$HOME/racing"; then echo "$PPID" >> "$HOME/racing"; fi ;;
esac
case "$*" in
  *" archive "*) echo archive >> "$HOME/exports"
    if test -f "$HOME/fail"; then echo "fatal: cannot archive" >&2; exit 1; fi ;;'''))
        self.py = panel_framework.origin(self.root)

    def fresh(self):
        result = subprocess.run([HERE / 'target/debug/examples/probe', '--framework', self.root],
                                input=str(self.project_root)+'\n', text=True, capture_output=True, timeout=15, check=True)
        return json.loads(result.stdout)

    def count(self, n):
        self.assertEqual(len(self.exports.read_text().splitlines()), n)

    def test_rust_then_python_and_changes(self):
        put(self.release, "odd/n'ame\n", b'contents').chmod(0o751)
        (self.release / 'link').symlink_to('odd')
        self.compare(self.project_root, 'current', False)
        folder = self.cache / 'release'
        self.assertEqual(panel_framework._seal(folder), (self.cache / 'seal').read_text())
        self.assertEqual(self.py.release(), (self.tip, folder))
        self.count(1)
        self.assertEqual([x.stat().st_mode & 0o777 for x in (self.base, self.cache)], [0o700, 0o700])
        for number, alter in enumerate((lambda: (folder / 'doc').write_text('mine'),
                                        lambda: (folder / 'extra').unlink(),
                                        lambda: (folder / 'extra').chmod(0o700),
                                        lambda: (folder / 'more').touch(),
                                        lambda: (folder / 'link').unlink(),
                                        lambda: (self.cache / 'seal').write_text('wrong')), 2):
            alter()
            self.compare(self.project_root, 'current', False)
            self.assertEqual((folder / 'doc').read_bytes(), b'main')
            self.assertEqual(panel_framework._seal(folder), (self.cache / 'seal').read_text())
            self.count(number)
        self.assertEqual(list(self.base.iterdir()), [self.cache])
        (folder / 'doc').write_text('tampered')
        (self.cache / 'seal').write_text(panel_framework._seal(folder))
        self.compare(self.project_root, 'current', False)
        self.assertEqual((folder / 'doc').read_bytes(), b'main')
        self.count(8)

    def test_python_then_rust_lock_and_cleanup(self):
        self.py.release()
        ages = {'a'*40: 90000, 'b'*40: 80000, '.new-old': 90000}
        for name, age in ages.items():
            (self.base / name).mkdir()
            os.utime(self.base / name, (time.time()-age,)*2)
        turn = put(self.home, 'config/smff/turns/one', b'{"running":{"id":"a"}, "ended":{}}')
        with turn.open('r+') as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            self.assertEqual(self.fresh()['state'], 'current')
            self.assertEqual({one.name for one in self.base.iterdir()}, {self.tip, *ages})
        self.assertEqual(self.fresh()['state'], 'current')
        self.assertEqual({one.name for one in self.base.iterdir()}, {self.tip, 'b'*40})
        self.count(1)

    def test_dir_lock_and_race(self):
        self.base.mkdir(parents=True)
        with concurrent.futures.ThreadPoolExecutor(3) as pool:
            lock = os.open(self.base, os.O_RDONLY)
            try:
                fcntl.flock(lock, fcntl.LOCK_EX)
                # Each probe asks for the main tip on startup and again
                # on renewal. Keep the lock until all three reached renewal.
                racing = self.home / 'racing'
                racing.touch()
                jobs = [pool.submit(self.fresh) for _ in range(3)]
                deadline = time.monotonic() + 10
                while True:
                    calls = Counter(racing.read_text().splitlines())
                    if sum(n >= 2 for n in calls.values()) == len(jobs):
                        break
                    self.assertLess(time.monotonic(), deadline, calls)
                    time.sleep(.01)
                self.count(0)
            finally:
                os.close(lock)
            results = [job.result() for job in jobs]
        self.assertEqual(results, [self.py.state(self.project_root)]*3)
        self.count(1)

    def test_failure_is_cached_and_a_new_tip_retries(self):
        (self.home / 'fail').touch()
        for i in range(2):
            result = json.loads(self.framework(self.project_root))
            self.assertIn('cannot archive', result['why'])
            self.assertEqual(result['state'], 'not known')
            if not i:
                (self.home / 'fail').unlink()
        self.count(1)
        self.assertFalse(list(self.base.iterdir()))
        put(self.root, 'new', b'new tip')
        self.tree()
        self.compare(self.project_root, 'current', False)
        self.count(2)

    def test_link_and_relative_cache(self):
        away = self.home / 'away'
        away.mkdir()
        for cache in (self.home / 'cache', self.home / ('long-' * 42)):
            os.environ['XDG_CACHE_HOME'] = str(cache)
            base = cache / 'smff/releases'
            base.parent.mkdir(parents=True)
            base.symlink_to(away)
            refused = self.fresh()
            self.assertEqual(refused['state'], 'not known')
            self.assertEqual(refused['why'], panel_framework.why(ValueError(f'{base} is not a folder of yours')))
            self.assertFalse(list(away.iterdir()))
        os.environ['XDG_CACHE_HOME'] = 'relative'
        self.assertEqual(self.fresh()['state'], 'current')
        self.assertTrue((self.home / '.cache/smff/releases' / self.tip / 'seal').is_file())


if __name__ == '__main__':
    unittest.main()
