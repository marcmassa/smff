"""Factory steps and audit of the disposable repository. Wait for the hook's drain, not a timer."""
import fcntl
import json
from pathlib import Path
import threading
import time


def read(path):
    return json.loads(path.read_bytes())


class Factory:
    def drained(self, commit, expected='PASS'):
        # Both queues publish verified.json atomically. The drain holds
        # drain.lock across verification, the finish event and queue removal.
        lock = self.place / 'drain.lock'
        log = self.place / 'drain.log'
        deadline = time.monotonic() + 20
        pause = threading.Event()
        results = self.place / 'verified.json'
        while time.monotonic() < deadline:
            if lock.is_file() and results.is_file() and commit in read(results):
                with lock.open() as handle:
                    try:
                        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    except BlockingIOError:
                        pass
                    else:
                        self.assertEqual(read(self.place / 'queue.json'), [])
                        self.assertIn(f'[{expected}] full verification of ' + commit[:12], log.read_text())
                        self.untouched()
                        return
            pause.wait(.04)
        self.fail(log.read_text() if log.exists() else 'the post-commit hook did not start a drain')

    def check_judge(self, row, rust):
        if rust:
            kind = 'installation' if self.installation else 'commit'
            self.assertEqual((row['judge'], row['program']), (kind, self.source))
        else:
            self.assertNotIn('judge', row)

    def check_run(self, commit, rust):
        row = read(self.place / 'verified.json')[commit]
        self.assertEqual((row['result'], row['exit'], row['tree']),
                         ('pass', 0, self.g('rev-parse', commit + '^{tree}')))
        self.check_judge(row, rust)
        self.assertEqual(Path(row['log']), self.place / 'logs' / (commit + '.log'))
        self.assertIn('check.sh: PASS', Path(row['log']).read_text())
        self.assertIn('full ' + commit, self.calls())
        tree = self.place / 'tree'
        source = '.agents/program/source'
        if self.clone and not rust:  # no build in a Python checkout, hence no ignored digest to copy
            self.assertFalse((tree / source).exists())
        else:
            self.assertEqual((tree / source).read_bytes(), (self.project / source).read_bytes())
        for file in ('check.sh', '.agents/bootstrap.sh', 'sail.txt'):
            self.assertEqual((tree / file).read_bytes(), (self.project / file).read_bytes())
        if self.installation:
            for file in ('feature_list.json', 'progress/proofs/sailing.json'):
                self.assertEqual(read(tree / file), read(self.project / file))
            if rust:
                self.assertEqual(read(tree / '.harness/installed.json'), read(self.project / '.harness/installed.json'))
        if self.clone:
            self.assertIn('suite ' + commit, self.calls())
            self.assertEqual((tree / 'tests/run-suites.sh').read_bytes(), (self.project / 'tests/run-suites.sh').read_bytes())

    def factory(self):
        main = self.g('rev-parse', 'main')
        ran = self.step('verify')
        self.assertIn('[PASS] full verification of ' + main[:12], ran.stdout)
        self.check_run(main, self.mode == 'rust')
        if self.mode == 'rust' and not self.installation:
            self.assertIn('judged by the commit, with its own program ' + self.source, ran.stdout)
        self.g('switch', '-qc', 'reef')
        route = self.project / 'route.txt'
        route.write_text('west\n')
        conflict = self.save('west')
        self.g('switch', '-qc', 'sea', 'main')
        route.write_text('east\n')
        first = self.save('east')
        self.step('verify', '--queue')
        self.assertEqual([x['commit'] for x in read(self.place / 'queue.json')], [first])
        self.step('verify', '--install-hooks')
        for hook in ('post-commit', 'post-merge'):
            body = (self.project / '.git/hooks' / hook).read_text()
            self.assertIn('./.agents/bootstrap.sh verify --queue --start', body)
        # A real commit triggers the installed hook. The two queued commits
        # need one run. The older one is covered, never given its own pass.
        route.write_text('east then north\n')
        tip = self.save('north')
        self.drained(tip)
        self.assertIn(first[:12] + ' is contained', (self.place / 'drain.log').read_text())
        self.assertEqual(set(read(self.place / 'verified.json')), {main, tip})
        self.check_run(tip, self.mode == 'rust')
        status = self.step('verify', '--status')
        self.assertIn('[PASS] ' + tip[:12], status.stdout)
        self.step('integrate', '--queue', 'sea')
        self.assertEqual([x['branch'] for x in read(self.place / 'integrate-queue.json')], ['sea'])
        merged = self.step('integrate', '--drain')
        self.assertIn('not verified again', merged.stdout)
        if self.installation and self.mode == 'rust':
            for said in (ran.stdout, (self.place / 'drain.log').read_text(), status.stdout, merged.stdout):
                self.assertIn('judged by the installation of this computer, not by the commit, with the program '
                              + self.source, said)
        self.assertEqual(read(self.place / 'integrate-queue.json'), [])
        self.g('switch', '-q', 'main')
        received = self.g('rev-parse', 'main')
        self.assertEqual(self.g('show', '-s', '--format=%P', received), main + ' ' + tip)
        self.assertEqual(self.g('rev-parse', 'main^{tree}'), self.g('rev-parse', 'sea^{tree}'))
        self.assertEqual(route.read_text(), 'east then north\n')
        refused = self.step('integrate', 'reef', code=1)
        self.assertIn('reef does not merge cleanly into main', refused.stdout)
        self.assertEqual(self.g('rev-parse', 'main'), received)
        self.assertEqual(set(read(self.place / 'verified.json')), {main, tip})
        return {main: 'done', tip: 'verified', received: 'merge', conflict: 'conflict'}

    def audit(self, names, proof):
        events = []
        started = {}
        for row in self.events():
            # Only clock, OS process and per-run identifiers vary. Check the
            # pairing and the exact object before translating it to its role.
            for field in ('at', 'seconds', 'pid', 'since'):
                row.pop(field, None)
            if 'commit' in row:
                row['commit'] = names[row['commit']]
            if row['event'] == 'verification started':
                started[row.pop('run')] = row['commit']
            if row['event'] == 'verification finished':
                self.assertEqual(started.pop(row.pop('run')), row['commit'])
            events.append(row)
        self.assertFalse(started)
        self.assertEqual([e['to'] for e in events if e['event'] == 'feature transitioned'],
                         ['spec_ready', 'in_progress', 'done'])
        if 'merge' in names.values():
            self.assertEqual([(e['commit'], e['result']) for e in events if e['event'] == 'merge finished'],
                             [('merge', 'merged'), ('conflict', 'refused')])
        self.assertEqual(self.g('status', '--porcelain'), '')
        self.assertEqual(self.g('show', 'main:sail.txt'), 'wind')
        if self.installation:
            self.assertEqual(self.g('ls-tree', '-r', '--name-only', 'main').splitlines(),
                             ['.gitignore', 'route.txt', 'sail.txt'])
        else:
            self.assertEqual(self.g('show', 'main:progress/proofs/sailing.json'), json.dumps(proof, indent=2))
            self.assertEqual(json.loads(self.g('show', 'main:feature_list.json')), self.states[-1])
        base = 'main~3' if 'merge' in names.values() and not self.installation else 'main~2'
        files = self.g('diff', '--name-status', base, 'main')
        proof.pop('since')
        for key in ('at', 'revision', 'code'):
            proof['review'].pop(key)
        proof['closed']['checks'].pop('at')
        proof['closed']['checks'].pop('commit')
        proof['closed']['merged'].pop('commit')
        self.untouched()
        # A clone has exactly one more check per run. It is the small suite,
        # on precisely the commits that the delivery check saw.
        calls = self.calls()
        deliveries = [s.split()[1] for s in calls if s.startswith('delivery ')]
        suites = [s.split()[1] for s in calls if s.startswith('suite ')]
        self.assertEqual(suites, deliveries if self.clone else [])
        changes = {str(i): state for i, state in enumerate(self.states)
                   if not i or state != self.states[i - 1]}
        return dict(codes=[list(row) for row in self.codes], records=changes, events=events,
                    proof=proof, main=files.splitlines(),
                    calls=[s.split()[0] for s in calls if not s.startswith('suite ')])
