"""A small repository and two invented agent CLIs, for the tests of the command `order`. No real CLI is ever found: PATH has only these.

An invented CLI answers `--help`, writes down what it was given in `ran/`, and then does what `ran/does.py` says."""
import json
import os
import shutil
import signal
import subprocess
import sys
import time

from m1_support import ROOT, RepositoryTest

if 'SMFF_TEST_PLACE' not in os.environ:  # an order leaves notes in the home of who runs it
    sys.exit('run it with its suite, tests/test_*.sh, which gives it a home of its own')
LIB = ROOT / '.agents/lib'
sys.path.insert(0, str(LIB))
CLAUDE_HELP = '''Usage: claude [options] [command] [prompt]

Options:
  --bare                            Minimal mode: ignores the settings files (add
                                    --strict-mcp-config to skip MCP servers too)
  --disallowedTools, --disallowed-tools <tools...>
      Comma or space-separated list of tool names to deny (e.g. "Bash(git *) Edit")
  --include-partial-messages        Include partial message chunks (only works with
                                    --output-format=stream-json)
  --output-format <format>          Output format (only works with
                                    --print): "text" (default), "json" (single result), or "stream-json"
  --permission-mode <mode>          Permission mode to use for the session (choices: "acceptEdits", "auto",
                                    "bypassPermissions", "manual", "dontAsk", "plan")
  -p, --print                       Print response and exit
  -r, --resume [value]              Resume a conversation by session ID
  --session-id <uuid>               Use a specific session ID for the conversation
  --setting-sources <sources>       Comma-separated list of setting sources to load (user, project, local).
  --strict-mcp-config               Only use built-in MCP servers and those from --mcp-config
  --tools <tools...>                Specify the list of available tools from the built-in set
'''
CODEX_HELP = '''Run Codex non-interactively

Usage: codex exec [OPTIONS] [PROMPT]
       codex exec [OPTIONS] <COMMAND> [ARGS]

Commands:
  resume  Resume a previous session by id or pick the most recent with --last
  help    Print this message

Options:
  -c, --config <key=value>
          Deprecated. Override a legacy configuration key.

  -s, --sandbox <SANDBOX_MODE>
          Select the sandbox policy to use when executing model-generated shell commands

          [possible values: read-only, workspace-write, danger-full-access]

      --strict-config
          Error out when config.toml contains fields that are not recognized
      --ignore-rules
          Do not load user or project execpolicy `.rules` files
      --json
          Print events to stdout as JSONL
  -o, --output-last-message <FILE>
          Specifies file where the last message from the agent should be written
'''
THREAD = '0199a213-81c0-7800-8aa1-bbab2a035a53'
CLI = '''#!{python}
import json, os, signal, subprocess, sys, time
name, ran = os.path.basename(sys.argv[0]), {ran!r}
if '--help' in sys.argv:
    with open(os.path.join(ran, 'helps'), 'a') as file:
        file.write(json.dumps([name] + sys.argv[1:]) + '\\n')
    print(open(os.path.join(ran, name + '.help')).read())
    sys.exit(0)
text = sys.stdin.buffer.read()
with open(os.path.join(ran, 'calls'), 'a') as file:
    file.write(json.dumps(dict(name=name, words=sys.argv[1:], text=text.decode('utf-8', 'replace'), env=dict(os.environ), folder=os.getcwd(),
                               pid=os.getpid(), group=os.getpgrp())) + '\\n')
def begun(*pids):
    with open(os.path.join(ran, 'began.new'), 'w') as file:
        json.dump([os.getpid(), *pids], file)
    os.rename(os.path.join(ran, 'began.new'), os.path.join(ran, 'began'))
def say(answer='It is done.', **more):
    if name == 'claude':
        words = sys.argv
        session = words[words.index('--session-id' if '--session-id' in words else '--resume') + 1]
        print(json.dumps(dict(dict(type='result', subtype='success', is_error=False, result=answer, session_id=session), **more)), flush=True)
    else:
        print(json.dumps(dict(type='thread.started', thread_id={thread!r})), flush=True)
        with open(sys.argv[sys.argv.index('-o') + 1], 'w') as file:
            file.write(answer)
        print(json.dumps(dict(type='turn.completed', usage=dict())), flush=True)
exec(open(os.path.join(ran, 'does.py')).read())
'''


class OrdersTest(RepositoryTest):
    def setUp(self):
        super().setUp()
        self.root = self.root.resolve()
        self.shop, self.bin, self.ran = self.root / 'shop', self.root / 'bin', self.root / 'ran'
        for folder in (self.shop, self.bin, self.ran):
            folder.mkdir()
        (self.bin / 'python3').symlink_to(sys.executable)
        for name, said in (('claude', CLAUDE_HELP), ('codex', CODEX_HELP)):
            self.cli(name, said)
        self.does('say()')
        self.env = {name: value for name, value in self.env.items() if not name.startswith(('CLAUDE', 'CODEX', 'HARNESS_', 'SMFF_ORDER'))}
        self.env.update(PATH='{}:/usr/bin:/bin'.format(self.bin), PYTHONDONTWRITEBYTECODE='1')
        self.git('init', '-q', '-b', 'main')
        self.write('kept.txt', 'as it was\n')
        self.write('gone.txt', 'here\n')
        self.git('add', '-A')
        self.git('commit', '-q', '-m', 'start')
        self.begun = []
        self.addCleanup(self.rest)

    def rest(self):
        for process in self.begun:
            if process.poll() is None:
                process.send_signal(signal.SIGTERM)
            process.communicate(timeout=30)

    def git(self, *args, cwd=None):
        return self.command('git', '-c', 'user.name=T', '-c', 'user.email=t@example.com', *args, cwd=cwd or self.shop).stdout

    def write(self, name, text, folder=None):
        path = (folder or self.shop) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def cli(self, name, said):
        (self.ran / (name + '.help')).write_text(said)
        (self.bin / name).write_text(CLI.format(python=sys.executable, ran=str(self.ran), thread=THREAD))
        (self.bin / name).chmod(0o755)

    def does(self, code):
        (self.ran / 'does.py').write_text(code)

    def words(self, *more, folder=None, cli='claude', may='write'):
        words = [sys.executable, str(LIB / 'orders.py'), '--root=' + str(folder or self.shop)]
        given = [one.split('=')[0] for one in more]
        permission = [] if '--stop' in given or '--may' in given or may is None else ['--may=' + may]
        return words + ([] if '--resume' in given or '--stop' in given else ['--cli=' + cli]) + permission + list(more)

    def order(self, *more, text='Do it.', code=0, env=None, cwd=None, **given):
        """The record of an order that ended; or what it said, when it did not begin."""
        done = subprocess.run(self.words('--json', *more, **given), input=text.encode() if isinstance(text, str) else text, env=env or self.env,
                              cwd=str(cwd or self.root), stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
        self.assertEqual(done.returncode, code, (done.stdout, done.stderr))
        return json.loads(done.stdout.splitlines()[-1]) if done.stdout else done.stderr.decode()

    def start(self, *more, text='Do it.', env=None, fds=(), suspends=False, **given):
        """An order whose CLI has begun: (its process, its record). `suspends`: as in a terminal, which can suspend it."""
        (self.ran / 'began').unlink(missing_ok=True)
        process = subprocess.Popen(self.words('--json', *more, **given), env=env or self.env, cwd=str(self.root), stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, pass_fds=fds, start_new_session=not suspends,
                                   preexec_fn=os.setpgrp if suspends else None)
        self.begun.append(process)
        process.stdin.write(text.encode())
        process.stdin.close()
        process.stdin = None
        said = json.loads(process.stdout.readline() or json.dumps({'error': process.stderr.read().decode()}))
        self.wait(lambda: (self.ran / 'began').exists(), said)
        return process, self.record(said['id'])

    def wait(self, true, said=None, seconds=20):
        end = time.time() + seconds
        while not true():
            self.assertLess(time.time(), end, said)
            time.sleep(0.02)

    def program(self, name, body):
        """A shell script that PATH finds first; in it, `{ran}`, `{help}` and `{real}`, the program with that name of the system."""
        path = self.bin / name
        path.unlink(missing_ok=True)
        path.write_text('#!/bin/sh\n' + body.format(ran=self.ran, help=self.ran / (name + '.help'), real=shutil.which(name, path='/usr/bin:/bin')) + '\n')
        path.chmod(0o755)

    def go(self, *more, text='Do it.', env=None, before='', **given):
        """The process of an order whose modules `before` changed."""
        words = self.words(*more, **given)
        if before:
            words[1:2] = ['-c', 'import sys, os, time\nsys.path.insert(0, {!r})\nimport order_files, order_record, order_run\nme = os.getpid()\n{}\n'
                          'import orders\nsys.exit(orders.main(sys.argv[1:]))'.format(str(LIB), before)]
        process = subprocess.Popen(words, env=env or self.env, cwd=str(self.root), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.begun.append(process)
        process.stdin.write(text.encode())
        process.stdin.close()
        process.stdin = None
        return process

    def plain(self, *more, **given):
        """(the code, what it said, its errors) of an order, as `go` starts it."""
        process = self.go(*more, **given)
        said, errors = process.communicate(timeout=60)
        return process.returncode, said.decode(), errors.decode()

    def pids(self):
        return json.loads((self.ran / 'began').read_text())

    def alive(self, *pids):
        """Those that still run; one that ended and that nobody has asked about does not."""
        said = subprocess.run(['ps', '-o', 'pid=,stat=', '-p', ','.join(map(str, pids))], stdout=subprocess.PIPE, text=True).stdout
        return [int(line.split()[0]) for line in said.splitlines() if not line.split()[1].startswith('Z')]

    def dead(self, pids, seconds=15):
        self.wait(lambda: not self.alive(*pids), pids, seconds)

    def calls(self):
        path = self.ran / 'calls'
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def place(self, name=None):
        return self.shop / '.git/smff/orders' / (name or '')

    def record(self, name):
        return json.loads((self.place(name) / 'order.json').read_text())

    def ended(self, name, seconds=25):
        self.wait(lambda: self.record(name)['result'] != 'running', name, seconds)
        return self.record(name)
