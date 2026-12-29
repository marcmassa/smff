"""FEAT-023, R3 and R8. `on-agent` in Rust, against what the Python did.

Each case gives one input to the program and compares every file that it leaves with what `bootstrap.sh on-agent` left when it was Python.
Those answers were kept by the commit before the switch, with the Python of then. Of the line, only its time is not compared: it has to be
that of the run. The hook whole, with its launcher, is in test_on_agent.py and test_agent_events.py.
"""
import hashlib
import json
import os
from pathlib import Path
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata
import unittest

import rust_crates
import test_agent_events
from test_agent_events import INPUTS, LOG, MANIFEST, ROOT, short
from test_rs_base_limit import group, invoke

PLACE = Path(tempfile.gettempdir(), 'log').resolve()
PROGRAM, RELEASE = PLACE / 'target/debug/smff', PLACE / 'release'
ENV = {name: value for name, value in os.environ.items()
       if not name.startswith(('CODEX_', 'HARNESS_', 'CLAUDE', 'GIT_', 'ROOT_DIR')) and name != 'GEMINI_CLI'}
START, AGENT, STOP, END = INPUTS['claude-code']
AT = re.compile(rb'"at": "(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ)"')
HOOK = ('--hook-input',)
SECONDS = 2  # R8
WHOLE = json.dumps(AGENT).encode()
KEPT = Path(__file__).resolve().parent / 'twins/answers/on_agent'  # what the Python did in each case, before it was deleted


def setUpModule():
    if RELEASE.exists():
        return
    rust_crates.require(Path(os.environ['BASE_REGISTRY']), PLACE / 'cargo/registry')
    env = dict(PATH=os.environ['PATH'], HOME=str(PLACE), TMPDIR=str(PLACE), CARGO_HOME=str(PLACE / 'cargo'), CARGO_NET_OFFLINE='true',
               RUSTUP_HOME=os.environ['RUSTUP_HOME'], RUSTUP_AUTO_INSTALL='0')
    done = invoke(PLACE, 'cargo', 'build', '--manifest-path', ROOT / 'rs/Cargo.toml', '--target-dir', PLACE / 'target', '-p', 'smff',
                  '--offline', '--locked', '-j', '4', env=env, check=False, timeout=110)
    if done.returncode:
        sys.exit(done.stderr.decode(errors='replace'))
    invoke(ROOT, ROOT / '.agents/bootstrap.sh', 'export', RELEASE, env=ENV)


def now():
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())


class HookTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(dir=PLACE)
        self.addCleanup(folder.cleanup)
        self.place, self.env = Path(folder.name), dict(ENV)
        self.project = self.new('project')
        self.log = self.project / LOG
        self.asked, self.kept = 0, []

    def new(self, name, git=True):
        for part in '.agents', 'docs':  # `insight` has files in both
            shutil.copytree(RELEASE / part, self.place / name / part)
        if git:
            self.git('init', '-q', '-b', 'main', at=name)
        return self.place / name

    def git(self, *args, at='project'):
        invoke(self.place / at, 'git', '-c', 'core.hooksPath=/dev/null', '-c', 'commit.gpgSign=false', '-c', 'user.name=t', '-c', 'user.email=t', *args, env=ENV)

    def program(self, options=HOOK, project=None):
        return [PROGRAM, 'on-agent', *options, '--root', project or self.project]

    def start(self, stdin=subprocess.PIPE):
        return group(list(map(str, self.program())), stdin=stdin, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=self.env)

    def tearDown(self):
        self.assertEqual(self.asked, len(self.kept), 'an answer of the Python that no case asks for')

    def tell(self, given=AGENT, options=HOOK, project=None, order=None):
        project, given = project or self.project, given if isinstance(given, bytes) else json.dumps(given).encode()
        began = time.monotonic()
        done = invoke(self.place, *(order or self.program(options, project)), env=self.env, data=given, check=False, timeout=20)
        took = time.monotonic() - began
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, b'', b''), options)
        self.assertLess(took, SECONDS)
        return took

    def unclosed(self, given):
        began = time.monotonic()
        with self.start() as child:
            child.stdin.write(given)
            child.stdin.flush()
            self.assertEqual((child.wait(timeout=5), child.stdout.read()), (0, b''))
        self.assertLess(took := time.monotonic() - began, SECONDS)
        return took

    def left(self):
        found = {}
        for folder, folders, files in os.walk(self.place):
            folders[:] = [name for name in folders if name not in ('.agents', 'docs')]
            for path in (Path(folder, name) for name in folders + files):
                has = path.read_bytes() if path.is_file() and not path.is_symlink() else None
                found[str(path)] = path.lstat().st_mode, has
        return found

    def case(self, given, options, project):
        """The digest of what a case gives, wherever its folder is: an answer is only of the case that it was kept for."""
        env = {name: value.replace(str(self.place), '') for name, value in self.env.items() if value != ENV.get(name)}
        had = self.log.read_bytes() if self.log.is_file() else b''
        said = given if isinstance(given, bytes) else json.dumps(given).encode()
        parts = [said, AT.sub(b'0', had), json.dumps([list(options), str(project.relative_to(self.place)), env], sort_keys=True).encode()]
        return hashlib.sha256(b'\0'.join(hashlib.sha256(part).digest() for part in parts)).hexdigest()[:16]

    def changes(self, before, left):
        """{path: [its mode, its text, or the digest of a long one]} of what a run changed; None for what it took away."""
        found = {}
        for path in sorted(path for path in {*before, *left} if before.get(path) != left.get(path)):
            mode, has = left.get(path, (None, None))
            text = has and (has.decode() if len(has) <= 300 else 'sha256 ' + hashlib.sha256(has).hexdigest())
            found[os.path.relpath(path, self.place)] = mode and [oct(mode), text]
        return found

    def both(self, given, options=HOOK, project=None):
        """The lines of the log that the program leaves. All that it changes is what the Python changed, which is kept. The log is then
        as it was."""
        project = project or self.project
        logs = {self.log, project / LOG, project / '.harness/activity.jsonl'}
        before, case, first = self.left(), self.case(given, options, project), now()
        self.tell(given, options, project)
        last, left = now(), self.left()
        for log in map(str, logs & set(map(Path, left))):
            mode, has = left[log]
            old = before.get(log, (0, None))[1]
            for at in AT.findall((has or b'').removeprefix(old or b'')) if has != old else ():
                self.assertTrue(first <= at.decode() <= last, at)
            left[log] = mode, has and (AT.sub(b'"at": 0', has) if has != old else has)
            if log not in before:
                Path(log).unlink()
            elif old is not None and has != old:
                Path(log).write_bytes(old)
            if str(Path(log).parent) not in before:
                Path(log).parent.rmdir()
        if not self.asked:
            self.kept = json.loads((KEPT / f'{self._testMethodName}.json').read_text(encoding='utf-8'))
        self.asked += 1
        self.assertLessEqual(self.asked, len(self.kept), 'a case without the answer of the Python')
        self.assertEqual([case, self.changes(before, left)], self.kept[self.asked - 1], f'{given!r:.300} {options}')
        return b''.join(has for path, (_, has) in left.items() if Path(path) in logs and has).splitlines()

    def wrote(self, count, given=AGENT, *args):
        found = self.both(given, *args)
        self.assertEqual(len(found), count, f'{given!r:.300} {args}')
        return json.loads(found[-1]) if found else None


class SameTests(HookTest):
    def test_r3_each_event_of_each_cli(self):
        for cli, given in INPUTS.items():
            for one in given + [dict(given[0], hook_event_name=name) for name in test_agent_events.TURNS]:
                said = self.wrote(1, one, ['--hook-input', '--agent', cli])
                self.assertEqual((said['agent'], said['session']), (cli, short(one['session_id'])))
        for source in ('compact', 'resume', ['compact']):
            self.wrote(int(source != 'compact'), dict(START, source=source))
        self.wrote(1, dict(END, source='compact'))

    def test_r8_no_text_of_a_session_is_written(self):
        secret = 'hunter2-the-merger'
        for given in INPUTS['claude-code'] + INPUTS['codex']:
            given = {name: value if name in ('hook_event_name', 'agent_type') else secret for name, value in given.items()}
            self.tell({**given, secret: secret, 'feature': secret, 'session': secret, 'id': secret, 'type': secret, 'worktree': secret})
            line = self.log.read_text().splitlines()[-1]
            self.assertNotIn(secret, line)

    def test_r3_r8_broken_and_hostile_input(self):
        more = WHOLE[:-1] + b', "x": '
        for given in [b'', b'\0', b'{', b'[]', b'null', b'"SubagentStop"', b'{}', WHOLE[:-1], WHOLE + b'}', b'\xff\xfe\0', more + b'"\xff"}',
                      more + b"'a'}", b'[' * 100_000, more + b'1, "session_id": ""}', WHOLE.replace(b'agent_id', b'x'),
                      WHOLE.replace(b'agent_type', b'x'), dict(AGENT, session_id='x\ud800'), dict(AGENT, agent_id='\udc80'),
                      *(dict(AGENT, session_id=x) for x in (None, '', 7, {'a': 1})), *(dict(AGENT, agent_type=x) for x in ('', None, 7)),
                      *(dict(AGENT, hook_event_name=x) for x in ('PreToolUse', ['Stop'], None, 'stop'))]:
            self.wrote(0, given)
        for given in [*(WHOLE.decode().encode(code) for code in ('utf-8-sig', 'utf-16', 'utf-16-be', 'utf-32', 'utf-32-le')), b' \r\n\t' + WHOLE + b'\n',
                      more + b'[NaN, -Infinity, 1e999, ' + b'9' * 4000 + b']}', more + b'[' * 900 + b']' * 900 + b'}', more + rb'"\ud800"}',
                      b'{"session_id": "\\ud800", ' + WHOLE[1:], json.dumps(dict(AGENT, session_id='é\U0010f7ff🙂\0'), ensure_ascii=False).encode(),
                      *(dict(AGENT, agent_type=x) for x in (
                          'my:role', 'A B', 'x' * 300, '\n', 'é９_\u0345 ①🙂', '\ud800a\udcff', '\U0010f7ffa', '../..', '"}\n{', '\u2028' * 101 + 'b'))]:
            self.wrote(1, given)

    def test_r3_r8_input_changed_at_random(self):
        chance, written = random.Random(23), 0
        for number in range(45):
            text = bytearray(json.dumps(chance.choice(INPUTS['claude-code'][:2] + INPUTS['codex'])).encode())
            for _ in range(chance.choice((1, 1, 2, 5))):
                place = chance.randrange(len(text))
                text[place:place + chance.randrange(3)] = chance.choice((b'', b'"', b'\\', b'}', b'\xc3', b'\\ud83d', b'\0'))
            written += len(self.both(bytes(text)))
            kind = (chr(chance.randrange(chance.choice((0x250, 0x3000, 0x20000)))) for _ in range(80))
            self.wrote(1, dict(AGENT, agent_type='x' + ''.join(one for one in kind if unicodedata.ucd_3_2_0.category(one) != 'Cn')))  # the same in each Python
        self.assertTrue(5 < written < 40, written)

    def test_r3_arguments(self):
        for count, table in (1, ['--agent codex', '--agent=codex', '--ag x', '--agent=', '--agent |', '--agent a --agent b', '--agent -', '--agent -5',
                                 '--agent -_x', '--agent=x_y', '--root /nowhere']), (0, [
                                     '--agent', '--agent -x', '--hook-input=1', '--h', '--help', '-h', '-hx', 'more', '|', '--other', '--agent --agent=x_y', '-']):
            for options in table:
                self.wrote(count, AGENT, ['--hook-input', *(one.replace('_', ' ').strip('|') for one in options.split())])
        for count, options in (1, ['--agent=x', '--ho']), (0, []), (0, ['--agent', 'x']):
            self.wrote(count, AGENT, options)

    def test_r3_the_name_of_the_cli(self):
        for agent, name, more in [
                ('x', 'x', {}), ('x', 'x', {'CLAUDECODE': '1'}), ('x', 'ours', {'HARNESS_AGENT': 'ours'}), ('x', 'unknown', {'HARNESS_AGENT': ''}),
                ('x', 'claude-code', {'HARNESS_AGENT': '', 'CLAUDECODE': '1'}), ('x', 'unknown', {'HARNESS_AGENT': 'two words'}), ('', 'unknown', {}),
                ('', 'claude-code', {'CLAUDECODE': '1', 'CODEX_X': ''}), ('', 'codex', {'CLAUDECODE': '', 'CODEX_X': ''}),
                ('', 'gemini', {'GEMINI_CLI': '1'})]:
            self.env = {**ENV, **more}
            self.assertEqual(self.wrote(1, AGENT, ['--hook-input', '--agent', agent])['agent'], name, more)


class PlaceTests(HookTest):
    def test_r3_worktrees_no_git_and_odd_names(self):
        self.git('add', '-A')
        self.git('commit', '-q', '-m', 'one')
        side = self.place / 'side\ntree'
        self.git('worktree', 'add', '-q', '-b', 'side', side)
        self.env.update(GIT_DIR=str(self.place / 'else'), GIT_COMMON_DIR=str(self.place / 'else'))
        self.assertNotIn('worktree', self.wrote(1, AGENT, HOOK, side))
        inner = self.new('project/inner', git=False)  # the log is that of the repository that has it
        self.assertEqual(self.wrote(1, AGENT, HOOK, inner)['worktree'], 'inner')
        for name, git in ('no git', False), ('ñ 🙂', True), ('x' * 201, False):
            self.wrote(1, AGENT, HOOK, self.new(name, git))
        (self.place / 'link').symlink_to(self.project)
        self.assertEqual(self.wrote(1, AGENT, HOOK, self.place / 'link')['worktree'], 'project')
        self.env['PATH'] = str(self.place)
        self.tell()
        self.assertFalse(self.log.exists() or (self.project / '.harness').exists(), 'nobody knows where it is')

    def test_r3_verification_tree_and_settings(self):
        mark, manifest = self.project / '.harness/verification-tree', self.project / MANIFEST
        mark.parent.mkdir()
        mark.touch()
        self.wrote(0)
        mark.unlink()
        for count, text in [(0, '{'), (0, '\ufeff{}'), (1, '{}'), (0, '{"activity": null}'), (1, '{"activity": {}}'), (1, '{"activity": 1}'),
                            (0, '{"activity": {"enabled": false}}'), (0, '{"activity": {"enabled": {}}}'), (1, '{"activity": {"enabled": "false"}}')]:
            manifest.write_text(text, encoding='utf-8')
            self.wrote(count)
        for to in 'nothing', 'agentic.json':
            manifest.unlink()
            manifest.symlink_to(to)
            self.wrote(1)

    def test_r3_r8_without_insight_it_does_not_wait(self):
        catalogue = self.project / '.agents/schemas/modules.json'
        whole = catalogue.read_text()
        catalogue.write_text('{')
        self.wrote(0)
        catalogue.write_text(whole)
        (self.project / '.agents/lib/reports.py').unlink()
        self.wrote(0)
        self.assertLess(self.unclosed(b''), 0.9)

    def test_r3_r8_a_log_that_is_something_else(self):
        away, folder = self.place / 'away', self.log.parent
        away.mkdir()
        (away / 'activity.jsonl').write_text('mine\n')
        for place, to in (folder, away), (folder, self.place / 'no'), (self.log, away / 'activity.jsonl'), (self.log, self.place / 'no'):
            if place == self.log:
                folder.mkdir(exist_ok=True)
            place.symlink_to(to)
            self.both(AGENT)
            place.unlink()
        self.assertEqual((away / 'activity.jsonl').read_text(), 'mine\n')
        for make in Path.mkdir, os.mkfifo, lambda path: path.touch(0o400):
            make(self.log)
            self.wrote(0)
            self.log.rmdir() if self.log.is_dir() else self.log.unlink()
        folder.rmdir()
        folder.write_text('a file\n')
        self.wrote(0)


if __name__ == '__main__':
    unittest.main()
