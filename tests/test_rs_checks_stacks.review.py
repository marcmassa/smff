"""FEAT-024 T14. Stop a real supervised runner and challenge the registry while it is locked."""
import fcntl
import json
import os
from pathlib import Path
import subprocess as sp
import unittest

import test_rs_checks_stacks as support
from program_support import script

def barriers(source):
    """Stop only a private copy at a real lock conflict, read, or write."""
    text = source.read_text()
    for label, point in [('waiting', 'Err(std::fs::TryLockError::WouldBlock) => {'),
                         ('read', '(&file).take(LIST + 1).read_to_end(&mut bytes)?;'),
                         ('written', 'file.write_all(&output)?;')]:
        assert text.count(point) == 1
        text = text.replace(point, point + """
            if env::var("AT").as_deref() == Ok("%s") {
                // A second read on closed stdin could end the lock wait for us.
                static HELD: std::sync::Once = std::sync::Once::new();
                HELD.call_once(|| {
                    println!("held");
                    io::stdout().flush().unwrap();
                    io::stdin().read_exact(&mut [0]).unwrap();
                });
            }
        """ % label)
    source.write_text(text)


def setUpModule():
    support.setUpModule(barriers)

# Only the measurements are synthetic. turns checks session and group against live OS data.
SAMPLE = '''import os
from pathlib import Path
def row(pid, kib):
    try:
        group = os.getpgid(pid)
        if os.sys.platform.startswith('linux') and Path(f'/proc/{pid}/stat').read_text().split(') ')[-1].startswith('Z'):
            return
    except (ProcessLookupError, FileNotFoundError):
        return
    print(pid, group, 'S', kib, 0, 'Mon Dec 28 10:11:12 2026')
row(os.getppid(), 1)
for line in Path('project/log').read_text().splitlines():
    action, name, pid, sid = line.split()
    if action == 'up':
        row(int(name.split('-')[-1]), 40960 if os.environ['CAUSE'] == 'memory' else 1)
    else:
        row(int(pid), 1)
'''


class Review(support.Harness):
    def supervise(self, cause, expected):
        script(self.world / 'ps', f'#!{support.PY} -B\n' + SAMPLE)
        first, rest = self.env['PATH'].split(os.pathsep, 1)
        path = os.pathsep.join([first, str(self.world), rest])
        with self.active('supervise', PATH=path, DOWN='hold', CAUSE=cause) as gate:
            assignment = json.loads(self.ready(gate))
            self.assertTrue(list(self.root.glob('4300?')))
            if cause == 'term':
                gate.terminate()
            down = self.ready(gate, event=True)
            # Keep down alive past both the grace period and the death of its parent.
            self.assertEqual(gate.wait(timeout=8), expected)
            self.assertEqual(os.getsid(down), down)
            self.assertEqual(self.records()[0]['name'], assignment['HARNESS_STACK_NAME'])
            gate.stdin.write(b'x')
            self.assertEqual(self.ready(gate, event=True), down)
            self.gone(down)
            err = gate.stderr.read()
            if cause == 'memory':
                self.assertIn(b'group RSS 40 MiB exceeds 32 MiB', err)
        self.assertFalse(list(self.root.glob('4300?')))
        self.assertIn(b'stopped stack', self.call('sweep').stderr)
        self.assertEqual(self.records(), [])

    def test_r8_supervisor_term(self):
        self.supervise('term', 143)

    def test_r8_supervisor_timeout(self):
        self.supervise('time', 124)

    def test_r8_supervisor_memory(self):
        self.supervise('memory', 125)

    def test_r8_failed_down_after_stop_keeps_record(self):
        with self.active('db', HOLD='1', DOWN='fail') as gate:
            self.ready(gate)
            gate.terminate()
            err = gate.communicate(b'x', timeout=5)[1]
            self.assertEqual(gate.returncode, 143)
            self.assertIn(b'stop exited 3', err)
            self.assertEqual([e['pid'] for e in self.records()], [gate.pid])
        self.assertIn(b'stopped stack', self.call('sweep').stderr)
        self.assertFalse(list(self.root.glob('4300?')))

    def seed(self, *rows):
        self.registry.parent.mkdir(mode=0o700, exist_ok=True)
        self.registry.write_text(json.dumps(rows, indent=1, sort_keys=True))

    def test_r2_down_warns_if_project_is_gone(self):
        with self.active('db', HOLD='1') as gate:
            self.ready(gate)
            self.root.rename(self.world / 'gone')
            err = gate.communicate(b'x', timeout=4)[1]
            self.assertEqual(gate.returncode, 0)
            self.assertIn(b'left running: its project', err)
            self.assertIn(b'is gone', err)
            self.assertEqual(self.records(), [])

    def test_r2_unused_stack_checks_shape_before_launch_constraints(self):
        for change in (dict(up=['bad\0arg']), dict(down=['bad\0arg']), dict(timeout_seconds=2**64)):
            with self.subTest(change=change):
                unused = dict(self.service('broker'), **change)
                decl = support.declare(self.service(), unused)
                for driver in (support.ORACLE, support.DRIVER):
                    self.assertEqual(self.call('db', driver=driver, HARNESS_DECL=decl).stderr, b'')
                self.call('broker', code=2, HARNESS_DECL=decl)
                self.assertEqual(self.records(), [])
                self.assertFalse(any('-broker-' in r[1] for r in self.log()))

    def test_r2_r7_bad_text_warns_and_recovers(self):
        self.seed()
        bad = (b'[{', b'{}', b'null', b' \n ', b'\xef\xbb\xbf[]', b'\xff')
        for raw in bad:
            for action in ('sweep', 'db'):
                with self.subTest(raw=raw, action=action):
                    self.registry.write_bytes(raw)
                    err = self.call(action).stderr
                    self.assertIn(b'[WARN]', err)
                    self.assertIn(b'stacks.json', err)
                    self.assertEqual(self.registry.read_bytes(), b'[]')
        self.assertEqual([r[0] for r in self.log()], ['up', 'down'] * len(bad))

    def test_r7_ascii_registry_and_python_sweep(self):
        # The previous reader may use a single-byte locale. Non-BMP text
        # and a byte in an existing Unix path must retain their exact spelling.
        raw = dict(self.dead(), pid=os.getpid(), root=os.fsdecode(b'/tmp/\xff'))
        self.seed(raw)
        project = self.world / 'café-🌔'
        project.mkdir()
        settings = dict(EXPECT_ROOT=str(project), PROJECT=str(project))
        with self.active('db', HOLD='1', **settings) as gate:
            self.ready(gate)
            data = self.registry.read_bytes()
            rows = json.loads(data.decode('iso-8859-1'))
            self.assertEqual(rows[0], raw)
            self.assertEqual(rows[1]['root'], str(project))
            self.assertEqual(data, json.dumps(rows, indent=1, sort_keys=True).encode('ascii'))
            gate.kill()
            gate.wait(timeout=3)
        self.assertIn(b'stopped stack', self.call('sweep', driver=support.ORACLE, **settings).stderr)
        self.assertFalse(list(project.glob('4300?')))
        self.assertEqual(self.records(), [raw])

    def test_r7_cut_before_truncate(self):
        live = dict(self.dead(), pid=os.getpid())
        self.seed(self.dead(), live)
        previous = self.registry.stat().st_size
        with self.active('sweep', AT='written') as gate:
            self.assertEqual(self.ready(gate), b'held')
            gate.kill()
            gate.wait(timeout=3)
        current = json.dumps([live], indent=1, sort_keys=True).encode()
        self.assertEqual(self.registry.read_bytes(), current.ljust(previous))
        self.assertEqual(self.call('sweep', driver=support.ORACLE).stderr, b'')
        self.assertEqual(self.records(), [live])

    def test_r4_r7_loop_does_not_block_the_next_entry(self):
        loop = self.world / 'loop'
        loop.symlink_to(loop)
        broken, good = dict(self.dead(), root=str(loop)), self.dead()
        self.seed(broken, good)
        err = self.call('sweep').stderr
        self.assertIn(b'[WARN]', err)
        self.assertIn(b'loop', err)
        self.assertIn(b'[NOTE] stopped stack', err)
        self.assertEqual(self.records(), [broken])
        self.assertEqual([r[1] for r in self.log()], [good['name']])

    def test_r4_changed_or_replaced_at_either_verification(self):
        for stage in ('read', 'down'):
            for change in ('inode', 'same length', 'longer'):
                with self.subTest(stage=stage, change=change):
                    self.seed(self.dead())
                    old = self.registry.read_bytes()
                    stamp = self.registry.stat().st_mtime_ns
                    with self.active('sweep', AT=stage, DOWN='hold') as gate:
                        self.ready(gate, event=stage == 'down')
                        if change == 'inode':
                            # Retain the old inode's link count. Only the name changed.
                            self.registry.rename(self.world / 'other')
                            self.registry.write_bytes(old)
                            os.utime(self.registry, ns=(stamp, stamp))
                        elif change == 'same length':
                            self.registry.write_bytes(old.replace(b'old-db', b'new-db'))
                            os.utime(self.registry, ns=(stamp, stamp - 5_000_000_000))
                        else:
                            self.registry.write_bytes(old + b' ')
                        current = self.registry.read_bytes()
                        err = gate.communicate(b'x', timeout=5)[1]
                        self.assertEqual(gate.returncode, 0)
                        self.assertIn(b'stacks.json', err)
                        self.assertIn(b'replaced' if change == 'inode' else b'changed during use', err)
                        self.assertEqual(self.registry.read_bytes(), current)
                    self.assertEqual(len(self.log()), int(stage == 'down'))
                    (self.root / 'log').unlink(missing_ok=True)

    def test_r8_stop_while_recording_never_invokes_up(self):
        with self.active('db', AT='written', FORBID_UP='1') as gate:
            self.assertEqual(self.ready(gate), b'held')
            gate.terminate()
            gate.communicate(b'x', timeout=4)
            self.assertEqual(gate.returncode, 143)
            self.assertFalse(self.log())
            self.assertEqual([v['pid'] for v in self.records()], [gate.pid])
        self.call('sweep')
        self.assertEqual([row[0] for row in self.log()], ['down'])

    def test_r8_stop_during_lock_wait(self):
        self.seed()
        for arg in ('db', 'sweep'):
            with self.registry.open('r+') as handle:
                fcntl.flock(handle, fcntl.LOCK_EX)
                with self.active(arg, AT='waiting') as gate:
                    self.assertEqual(self.ready(gate), b'held')
                    gate.terminate()
                    gate.communicate(b'x', timeout=3)
                    self.assertEqual(gate.returncode, 143)
            self.assertFalse(self.log())
            self.assertEqual(self.records(), [])

    def test_r8_cleanup_after_a_signal_waits_for_a_busy_registry(self):
        with self.active('db', PLANNED='1', UP='wait', AT='waiting') as gate:
            child = self.ready(gate, event=True)
            with self.registry.open('r+') as handle:
                fcntl.flock(handle, fcntl.LOCK_EX)
                gate.terminate()
                self.assertEqual(self.ready(gate), b'held')
            gate.communicate(b'x', timeout=5)
            self.assertEqual(gate.returncode, 143)
        self.gone(child)
        self.assertEqual([row[0] for row in self.log()], ['up', 'down'])
        self.assertEqual(self.records(), [])

    def test_r8_stop_between_swept_stacks(self):
        first, next_one = self.dead(), self.dead()
        self.seed(first, next_one)
        with self.active('sweep', PAUSE_ON='[NOTE]') as gate:
            self.assertEqual(self.ready(gate), b'report')
            gate.terminate()
            gate.communicate(b'x', timeout=4)
            self.assertEqual(gate.returncode, 143)
        self.assertEqual([r[1] for r in self.log()], [first['name']])
        self.assertIn(next_one, self.records())

    def test_r2_r8_seventy_mib_in_either_direction(self):
        decl = support.declare(self.service(seconds=20))
        done = self.call('db', UP='large', DOWN='large', HARNESS_DECL=decl)
        self.assertEqual(done.stderr, b'')
        values = json.loads(done.stdout)
        self.assertEqual((values['EARLY'], values['LATE']), ('one', 'two'))
        self.assertFalse(list(self.root.glob('4300?')))
        for action in ('UP', 'DOWN'):
            done = self.call('db', code=int(action == 'UP'), HARNESS_DECL=decl, **{action: 'large-error'})
            self.assertTrue(done.stderr.endswith(('🌔'*1499+'!\n').encode()))
            self.assertNotIn(b'prefix', done.stderr)
            self.assertEqual(self.records(), [])


if __name__ == '__main__':
    unittest.main()
