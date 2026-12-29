"""R7/R8. Probe points exist only in the private source before the second build."""
from pathlib import Path
import runpy
import signal
import unittest

from factory_support import ask, head, results
import test_rs_integrate as suite
from test_rs_integrate import RS
from twins.seed import put

queue = runpy.run_path(str(Path(__file__).with_name('test_rs_integrate.queue.py')))
pause = 'use std::io::Write as _;' + runpy.run_path(str(Path(__file__).with_name('test_rs_verify_queue.ends.probes')))['LAST']
POINTS = {
    'integrate': [
        ('tree', 'tree::checkout(root, old, place)?;'),
        ('merge', 'let ended = git_as(Env::Place, tree, &args, None, None)?;'),
        ('candidate', 'let candidate = candidate::of(caller.root(), id)?;'),
        ('ran', 'let status = child.wait()?;'),
        ('judged', 'let code = self.judge(held, &new)?;'),
    ],
    'advance': [
        ('ready', '    *refused = None;'),
        ('moved', 'let now = tip(root, into)?;'),
        ('event', 'gate.event(new, "merged");'),
    ],
    'integrate_queue': [('retired', 'safe_fs::replace(place, &Name::new(QUEUE)?, text.as_bytes())')],
}
CUT = '''
if std::env::var("CUT").as_deref() == Ok("POINT") {
    rustix::process::kill_process(rustix::process::getpid(), rustix::process::Signal::KILL).unwrap();
    unreachable!();
}
'''


def setUpModule():
    suite.setUpModule()
    for module, points in POINTS.items():
        path = suite.build.RS / f'factory/src/{module}.rs'
        text = path.read_text()
        for name, line in points:
            assert text.count(line) == 1, line
            if name == 'retired':
                text = text.replace(line, 'let result = ' + line + ';' + CUT.replace('POINT', name) + 'result')
            else:
                text = text.replace(line, line + CUT.replace('POINT', name), 1)
        if module == 'advance':
            last = '    if let Some(top) = top {\n        attached(top, into, None)?;\n    }'
            assert text.count(last) == 1
            text = text.replace(last, pause + last)
        if module == 'integrate':
            proof = 'let kept = runs::runs(judge)?;'
            text = text.replace(proof, proof + pause.replace('"LAST"', '"PROOF"'))
        if module == 'integrate_queue':
            text = text.replace('drop(turn);', pause + 'drop(turn);')
        path.write_text(text)
    path = suite.build.RS / 'factory/src/verify.rs'
    wait = 'Err(TryLockError::WouldBlock) => sleep(STEP),'
    retire = 'let revoked = update(place, RESULTS, |data| {'
    text = path.read_text().replace(retire, pause.replace('"LAST"', '"RETIRE"') + retire)
    path.write_text(text.replace(wait, 'Err(TryLockError::WouldBlock) => {' + pause + 'sleep(STEP)},'))
    suite.build.build()


class Cuts(queue['Queue']):
    def cut(self, point):
        tip = self.topic('topic', ('topic', 'theirs'), ('a.txt', 'changed'))
        self.queue('topic')
        rc, out, err = ask(self.world, [*RS, '--drain'], CUT=point)
        self.assertEqual(rc, -signal.SIGKILL, (out, err))
        moved = point in ('moved', 'event', 'retired')
        self.assertEqual(self.queued(), [] if point == 'retired' else ['topic'])
        self.assertEqual(head(self.world) != self.head, moved)
        if moved:
            self.assertEqual(self.record()['result'], 'pass')
        elif point not in ('judged', 'ready'):
            self.assertEqual(results(self.world), {})
        put(self.root / 'other', b'person\n')
        self.git('commit', '-qam', 'person')
        if moved:
            self.assertEqual(self.git('show', 'main:a.txt'), 'changed')
            self.assertEqual(self.git('show', 'main:topic'), 'theirs')
        else:
            self.assertEqual(head(self.world, 'main^'), self.head)
        person = head(self.world)
        self.call('--drain')
        self.assertEqual(self.queued(), [])
        if moved:
            self.assertEqual(head(self.world), person)
            self.assertEqual(head(self.world, 'main^^2'), tip)
        else:
            self.merged(tip, person)
        self.assertEqual((self.root / 'topic').read_bytes(), b'theirs')
        self.assertEqual((self.root / 'other').read_bytes(), b'person\n')
        finished = [e['result'] for e in self.events() if e['event'] == 'merge finished']
        self.assertEqual(finished, [] if point == 'moved' else ['merged'])


for points in POINTS.values():
    for name, _ in points:
        setattr(Cuts, 'test_r7_r8_cut_' + name, lambda self, at=name: self.cut(at))


def load_tests(loader, tests, pattern):
    return unittest.TestSuite(Cuts(name) for name in vars(Cuts) if name.startswith('test_'))


if __name__ == '__main__':
    unittest.main()
