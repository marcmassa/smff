"""Review of T15/T16. The same private gate and helpers as the twin comparisons."""
import fcntl
import json
import os
import select
import shutil
import subprocess as sp
import sys

from twins import observe, projects, protections


class Review:
    def test_r2_r8_protections(self):
        for key in ('selector', 'inputs', 'forget', 'optional-forget'):
            t = protections.TRIALS[key]
            with self.subTest(key=key), projects.temporary(t.project) as world:
                _, status, out, err = observe.run(world, [*self.driver, *t.args], case=t.case(), timeout=60)
                self.assertEqual((status, protections.effect(world, t.effect)), t.expected, (out, err))
                self.assertIn(t.contains.encode(), out + err)
                self.assertNotIn(b'Traceback (most recent call last)', err)

    def fifo(self, name):
        place = self.root / name
        os.mkfifo(place)
        fd = os.open(place, os.O_RDWR)
        self.stack.callback(os.close, fd)
        return fd

    def parked(self, fd, job):
        self.assertIn(fd, select.select([fd, job.stdout], [], [], 60)[0], 'prepare did not reach the barrier')
        self.assertEqual(os.read(fd, 1), b'+')
        self.unlocked()

    def unlocked(self):
        root = os.open(self.root, os.O_RDONLY)
        try:
            # Immediate failure if prepare has the lock. Never wait for its 120 s timeout.
            fcntl.flock(root, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            self.fail('prepare holds the project lock')
        finally:
            os.close(root)

    def test_r8_stack_up_allows_another_run(self):
        self.make()
        start, release = self.fifo('start'), self.fifo('release')
        stack = dict(id='db', up=['sh', '-ec', 'printf + > start; read line < release'], down=['touch', 'down'])
        setup(self.root, test_stacks=[stack])
        a = dict(id='a', command=['true'], stack='db', paths=['src'])
        b = dict(id='b', command=['true'], paths=['src'])
        write(self.cache, dict(a='a'*64, b='b'*64))
        job = self.spawn([*self.probe, 'run', json.dumps(a)])
        try:
            self.parked(start, job)
            self.call('run', json.dumps(b), prefix=self.probe)
            self.assertIsNone(job.poll())
            other = json.loads(self.cache.read_bytes())['b']
            self.assertNotEqual(other, 'b'*64)
        finally:
            os.write(release, b'go\n')
            log = job.communicate(timeout=60)
        self.assertEqual(job.returncode, 0, log)
        saved = json.loads(self.cache.read_bytes())
        self.assertNotEqual(saved['a'], 'a'*64)
        self.assertEqual(saved['b'], other)
        self.assertTrue((self.root / 'down').exists())

    def test_r6_r8_eviction_and_publication_locked(self):
        # The first Judge after each marker reads the cache for that update.
        # Try the lock from the real Git child's process at precisely that read.
        self.make('normal')
        tools = self.world / 'tools'
        write(tools / 'git', f'#!{sys.executable} -B\n' + r"""
import fcntl, os, sys
from pathlib import Path
stage = Path('stage')
if '--literal-pathspecs' in sys.argv and stage.is_file():
    fd = os.open('.', os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        status = 'unlocked'
    except BlockingIOError:
        status = 'locked'
    os.close(fd)
    with open('observed', 'a') as log:
        print(stage.read_text().strip(), status, file=log)
    stage.unlink()
os.execv(os.environ['REAL_GIT'], sys.argv)
""", 0o755)
        stack = dict(id='db', up=['sh', '-ec', 'echo evict > stage'], down=['true'])
        setup(self.root, dict(id='a', stack='db', paths=['a.txt'], command=['sh', '-ec', 'echo save > stage']),
              test_stacks=[stack])
        write(self.cache, dict(a='a'*64))
        self.call(REAL_GIT=shutil.which('git', path=self.env['PATH']), PATH=f'{tools}:{self.env["PATH"]}')
        self.assertEqual((self.root / 'observed').read_text().splitlines(), ['evict locked', 'save locked'])

    def test_r8_done_cannot_restore_an_eviction(self):
        self.make('normal')
        hit = dict(id='a', command=['true'], paths=['a.txt'])
        self.call('run', json.dumps(hit), prefix=self.probe)
        saved = json.loads(self.cache.read_bytes())
        write(self.cache, dict(saved, b='b'*64))
        start, release = self.fifo('start'), self.fifo('release')
        tools = self.world / 'tools'
        write(tools / 'git', '''#!/bin/sh
if [ "$2" = -co ]; then printf + > start; read line < release; fi
exec "$REAL_GIT" "$@"
''', 0o755)
        env = self.env
        self.env = dict(env, REAL_GIT=shutil.which('git', path=env['PATH']), PATH=f'{tools}:{env["PATH"]}')
        job = self.spawn([*self.probe, 'run', json.dumps(hit)])
        self.env = env
        try:
            self.parked(start, job)
            failure = dict(id='b', command=['false'], paths=['a.txt'])
            self.call('run', json.dumps(failure), prefix=self.probe, code=1)
            self.assertEqual(json.loads(self.cache.read_bytes()), saved)
        finally:
            os.write(release, b'go\n')
            out, err = job.communicate(timeout=60)
        self.assertEqual(job.returncode, 0, err)
        self.assertIn(b'inputs unchanged', out)
        self.assertEqual(json.loads(self.cache.read_bytes()), saved)

    def test_r8_selected_done_merges_only_its_own_unchanged_pair(self):
        self.make('normal')
        for path in json.loads((self.root / '.agents/schemas/modules.json').read_bytes())['modules']['pace']['paths']:
            write(self.root / path)
        selected = dict(id='a', command=['true', '{affected:cargo}'], paths=['a.txt'])
        for evicted in ('a', 'b'):
            with self.subTest(evicted=evicted):
                write(self.cache, dict(a='a'*64, b='b'*64))
                self.env['HOLD_SELECTOR'] = '1'
                job = self.spawn([*self.probe, 'run', json.dumps(selected)])
                self.assertTrue(select.select([job.stdout], [], [], 60)[0])
                self.assertEqual(job.stdout.readline(), b'selecting\n')
                self.unlocked()
                failure = dict(id=evicted, command=['false'], paths=['a.txt'])
                self.call('run', json.dumps(failure), prefix=self.probe, code=1)
                out, err = job.communicate(b'go\n', timeout=60)
                self.assertEqual(job.returncode, 0, err)
                self.assertIn(b'no package', out)
                saved = json.loads(self.cache.read_bytes())
                if evicted == 'a':
                    self.assertEqual(saved, dict(b='b'*64))
                else:
                    self.assertEqual(set(saved), {'a', 'a#base'})
                    self.assertNotEqual(saved['a'], 'a'*64)
                    self.assertEqual(saved['a#base']['command'], selected['command'])

    def test_r2_r4_project_config_links_and_directories(self):
        self.make()
        for tool in ('npm', 'python'):
            write(self.root / '.venv/bin' / tool, '#!/bin/sh\necho "$*" > ran\n', 0o755)
        for name in ('package.json', 'setup.cfg', 'pyproject.toml', 'tox.ini'):
            config = self.root / name
            with self.subTest(name=name, kind='directory'):
                config.mkdir()
                self.call()
                self.assertFalse((self.root / 'ran').exists())
            config.rmdir()
            with self.subTest(name=name, kind='link'):
                npm = name == 'package.json'
                write(self.root / 'settings', dict(scripts=dict(test='')) if npm else '[pytest]')
                config.symlink_to('settings')
                self.call()
                self.assertEqual((self.root / 'ran').read_text().strip(), 'run test' if npm else '-m pytest -q')
                (self.root / 'ran').unlink()
            config.unlink()

    def test_r2_python_warnings_in_order(self):
        self.make()
        write(self.root / 'warn.py', r'"\d"')
        for filters, code in [('error', 1), ('ignore,error', 1), ('error,,ignore', 0)]:
            with self.subTest(filters=filters):
                py = self.call(PYTHONWARNINGS=filters, code=code, prefix=self.oracle)
                rs = self.call(PYTHONWARNINGS=filters, code=code)
                self.assertEqual(rs.stdout, py.stdout)

    def test_r4_isolated_compiler(self):
        self.make()
        write(self.root / 'json.py', 'open("imported", "w").close()\nraise SystemExit(4)')
        self.assertIn('1 files', self.call().stdout)
        self.assertFalse((self.root / 'imported').exists())

    def test_r4_manifest_changes_in_discovery(self):
        self.make()
        write(self.root / 'probe.py')
        tool = self.world / 'bin/python3'
        write(tool, """#!/bin/sh
echo '{}' > .agents/agentic.json
exec "$REAL" "$@"
""", 0o755)
        result = self.call(code=1, PATH=f'{tool.parent}:{self.env["PATH"]}', REAL=shutil.which('python3', path=self.env['PATH']))
        self.assertIn('agentic.json changed during discovery', result.stderr)

    def test_r4_denied_directory(self):
        for kind in ('empty', 'normal'):
            self.make(kind)
            folder = self.root / 'hidden'
            write(folder / 'invalid.py', 'return')
            folder.chmod(0)
            self.stack.callback(folder.chmod, 0o700)
            for mode in ('go', 'ts'):
                with self.subTest(kind=kind, mode=mode):
                    self.call('--mode', mode)
            for ignored in (False, True):
                write(self.root / '.gitignore', 'hidden/\n' if ignored else '')
                for mode in ('all', 'py'):
                    with self.subTest(kind=kind, ignored=ignored, mode=mode):
                        allow = ignored and kind == 'normal'
                        err = self.call('--mode', mode, code=0 if allow else 1).stderr
                        self.assertIn('hidden', err)
                        self.assertIn('[NOTE]' if allow else '[FAIL]', err)

    def test_r4_parser_overflow_names_the_file(self):
        self.make()
        # Some Python versions compile this expression. Exercise the real
        # parser when it rejects it, then force both errors at the same call.
        source = 'x=' + '+'*20000 + '1'
        try:
            compile(source, 'overflow.py', 'exec')
        except (MemoryError, RecursionError):
            overflow = self.root / 'overflow.py'
            write(overflow, source)
            self.assertRegex(self.call(code=1).stdout, r'overflow.py: (Memory|Recursion)Error')
            overflow.unlink()
        for name in ('memory', 'depth'):
            write(self.root / (name + '.py'), '# ' + name)
        tool = self.world / 'tools/python3'
        write(tool, f'#!{sys.executable} -B\n' + """
import sys
def compile(data, path, mode):
    if data == b'# memory':
        raise MemoryError
    raise RecursionError
exec(sys.argv[-1])
""", 0o755)
        out = self.call(code=1, PATH=f'{tool.parent}:{self.env["PATH"]}').stdout
        self.assertIn('memory.py: MemoryError', out)
        self.assertIn('depth.py: RecursionError', out)

    def test_r2_closed_stdout(self):
        self.make()
        setup(self.root, dict(id='later', command=['touch', 'ran']))
        reader, writer = os.pipe()
        os.close(reader)
        self.addCleanup(os.close, writer)
        for mode in ('all', 'spec', 'go', 'ts', 'py'):
            with self.subTest(mode=mode):
                result = sp.run([*self.gate, '--mode', mode], cwd=self.root, env=self.env, stdout=writer,
                                stderr=sp.PIPE, timeout=60)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertNotIn(b'panic', result.stderr)
                if mode != 'spec':
                    self.assertTrue((self.root / 'ran').exists())
                    (self.root / 'ran').unlink()

    def test_r2_pipe_closes_after_first_line(self):
        self.make()
        setup(self.root, dict(id='waiting', command=['sh', '-ec', 'read code; exit "$code"']),
              dict(id='last', command=['touch', 'ran']))
        for code in (0, 1):
            with self.subTest(code=code):
                job = self.spawn(self.gate)
                self.assertTrue(select.select([job.stdout], [], [], 60)[0])
                self.assertIn(b'python-syntax', job.stdout.readline())
                job.stdout.close()
                job.stdin.write(f'{code}\n'.encode())
                job.stdin.flush()
                self.assertEqual(job.wait(timeout=60), code)
                self.assertNotIn(b'panic', job.stderr.read())
                self.assertTrue((self.root / 'ran').exists())
                (self.root / 'ran').unlink()

    def registry(self):
        return self.world / 'tmp' / f'harness-checks-{os.getuid()}' / 'stacks.json'

    def test_r8_dead_stack_swept(self):
        self.make()
        stack = dict(id='db', up=['true'], down=['touch', 'swept'])
        setup(self.root, test_stacks=[stack])
        with sp.Popen(['true']) as child:
            child.wait(timeout=60)
        registry = self.registry()
        registry.parent.mkdir(mode=0o700)
        write(registry, [dict(pid=child.pid, root=str(self.root), name='old', down=stack['down'])], 0o600)
        self.assertIn('stopped stack old', self.call().stderr)
        self.assertTrue((self.root / 'swept').exists())
        self.assertEqual(registry.read_bytes(), b'[]')

    def test_r4_r8_close_failure_propagates(self):
        self.make()
        stack = dict(id='db', up=['true'], down=['touch', 'down'])
        setup(self.root, dict(id='use', stack='db', command=['chmod', '666', str(self.registry())]), test_stacks=[stack])
        self.assertIn('stack cleanup', self.call(code=1).stderr)
        self.assertTrue((self.root / 'down').exists())

    def test_r4_record_limit_includes_newline(self):
        self.make()
        record = self.root / '.harness/time'
        self.call('size', '7999997', prefix=self.probe)
        self.assertEqual(record.stat().st_size, 8_000_000)
        self.call('size', '7999998', prefix=self.probe, code=2)
        self.assertEqual(record.stat().st_size, 8_000_000)
