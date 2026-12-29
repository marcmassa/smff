"""The agent CLIs that can receive an order: what each is given and what it says.

No row skips the permissions of a CLI, its sandbox or its trust of hooks. A CLI is used only if its help has all that the row needs.
"""
from collections import namedtuple
from contextlib import suppress
import json
import os
import re
import shutil
import signal
import subprocess
import tempfile
import time

from git_state import GIT_LOCATION
from order_files import inside, opened
from order_processes import MARK

SESSION = re.compile(r'[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}')
GIVEN = os.environ.get('PATH', '')
BEFORE = 'it was stopped before it began'
HELP = 20  # seconds that the help of a CLI can take
MOST, LINE, SAID = 4000000, 65536, 200000  # bytes: of an answer in JSON, of a line that is looked at, and of the output
COLOUR = re.compile(r'\x1b\[[0-?]*[ -/]*[@-~]')
# An entry of a help: its names, what each takes, and its text, two spaces away or in the next line, further in. A line of the text of
# another entry can begin with the name of an option, but has neither.
ENTRY = re.compile(r'(?m)^( {1,8})(-{0,2}\w[\w-]*(?:, --?\w[\w-]*)*)(?:[ =]?[<\[][^<>\[\]\n]*[>\]](?:\.{3})?)*(?=  +\S| *\n\1 +\S)')
# needs: [option, or `option value` that it must have]. may: {permission: (its words, what else it needs)}.
Cli = namedtuple('Cli', 'help needs may')
USER = '--setting-sources', 'user'  # no setting or hook of the project


def _claude(mode, mine, *tools):
    return (('--permission-mode', mode, *tools, '--strict-mcp-config', *mine, '--disallowedTools', 'mcp__*'),
            ['--permission-mode ' + mode, *tools[:1], '--strict-mcp-config', '--disallowedTools', *filter(None, [' '.join(mine)])])


def _codex(mode):  # nothing leaves the sandbox, by a rule or an approval
    return ('--sandbox', mode, '--ignore-rules', '-c', 'approval_policy="never"'), ['--sandbox ' + mode, '--ignore-rules', '--config']


CLIS = {  # `new`: to write, in an order of a new feature. An option that takes several values, as --tools, goes before another option or is the last
    'claude': Cli(('--help',), ['--print', '--session-id', '--resume', '--output-format json'], {
        'read': _claude('plan', USER, '--tools', 'Read,Grep,Glob'),
        'new': _claude('acceptEdits', USER), 'write': _claude('acceptEdits', ())}),
    'codex': Cli(('exec', '--help'), ['--json', '--output-last-message', 'resume'], {
        'read': _codex('read-only'), 'write': _codex('workspace-write')})}
# What a session leaves in what it starts, and what would take a command to another project.
LEFT_OUT = re.compile('|'.join((
    'ROOT_DIR', 'HARNESS_VERIFY_DIR', 'HARNESS_AGENT', *GIT_LOCATION,
    'CLAUDECODE', 'CLAUDE_(PID|JOB_DIR|ENV_FILE|PROJECT_DIR|EFFORT)', 'AI_AGENT',
    'CLAUDE_CODE_((SESSION|CHILD|MESSAGING|BRIDGE)_.*|ENTRYPOINT|EXECPATH|STARTER_READS_FOLDER_SETTINGS)',
    'CODEX_(THREAD_ID|SHELL|CI|SANDBOX|SANDBOX_NETWORK_DISABLED|INTERNAL_ORIGINATOR_OVERRIDE|MANAGED_.*)')))


def found(name, folders):
    """A program of PATH, or None; ValueError when it is in these folders."""
    path = shutil.which(name)
    there = path or shutil.which(name, path=os.pathsep.join(filter(os.path.isabs, GIVEN.split(os.pathsep))))
    if there and inside(there, folders):
        raise ValueError('{} is installed at {}, inside the project, which could change it. Install it out of the project'.format(name, there))
    return path


def own_path(folders):
    """Leaves in PATH only absolute folders out of these."""
    os.environ['PATH'] = os.pathsep.join(one for one in os.environ.get('PATH', '').split(os.pathsep)
                                         if os.path.isabs(one) and not inside(one, folders)) or os.devnull  # an empty one is this folder
    for name in ('git', 'ps'):
        found(name, folders)


def environment(name):
    return {**{key: value for key, value in os.environ.items() if not LEFT_OUT.fullmatch(key)}, MARK: name}


def words(cli, may, session, last, again):
    """What goes after the program. `again`: it continues that session."""
    permission = CLIS[cli].may[may][0]
    if cli == 'claude':
        return ['-p', '--resume' if again else '--session-id', session, '--output-format', 'json', *permission]
    return ['exec', '--json', '-o', last, *permission, *(['resume', session] if again else []), '-']


def _help(path, asked, stopped):
    """What a CLI says of its options; '' when it fails or `stopped` has something."""
    with tempfile.TemporaryFile() as output:
        process = subprocess.Popen([path, *asked], cwd='/', env=environment(''), stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.DEVNULL,
                                   start_new_session=True)
        limit = time.monotonic() + HELP
        while process.poll() is None and not stopped and time.monotonic() < limit:
            time.sleep(0.02)
        if process.returncode is None:
            os.killpg(process.pid, signal.SIGKILL)
        if process.wait() or stopped:
            return ''
        output.seek(0)
        return COLOUR.sub('', output.read(MOST).decode('utf-8', 'replace'))


def _has(said, option, value=None):
    """Whether a help has an entry for this option or command, with this value in it."""
    entries = list(ENTRY.finditer(said))
    for one, after in zip(entries, entries[1:] + [None]):
        if option in one.group(2).split(', '):
            return value is None or bool(re.search(r'(?<![\w-]){}(?![\w-])'.format(re.escape(value)), said[one.end():after and after.start()]))
    return False


def print_of(path):
    said = os.stat(path)
    return said.st_dev, said.st_ino, said.st_size, said.st_mtime_ns, said.st_ctime_ns


def usable(cli, may, folders, stopped):
    """(the program of a CLI, its print), out of these folders and with what this permission needs; or ValueError."""
    path = found(cli, folders)
    if path is None:
        raise ValueError('{} is not installed: it is in no whole folder of PATH out of the project'.format(cli))
    try:
        checked, said = print_of(path), _help(path, CLIS[cli].help, stopped)
    except OSError as error:
        raise ValueError('{} does not start: {}'.format(path, error))
    if stopped:
        raise ValueError(BEFORE)
    lost = lacks(cli, may, said)
    if lost:
        raise ValueError('this version of {} cannot receive an order: its help does not have {}'.format(cli, ', '.join(lost)))
    return path, checked


def row(cli, may, new):
    return 'new' if new and may == 'write' and 'new' in CLIS[cli].may else may


def lacks(cli, may, said):
    return [need for need in CLIS[cli].needs + CLIS[cli].may[may][1] if not _has(said, *need.split())]


def _object(line):
    """An object of JSON, or the last result of a list; or {}."""
    try:
        said = json.loads(line.decode('utf-8', 'replace'))
    except (ValueError, RecursionError):
        return {}
    if isinstance(said, list):
        said = next((one for one in reversed(said) if isinstance(one, dict) and one.get('type') == 'result'), None)
    return said if isinstance(said, dict) else {}


class Heard:
    """What a CLI printed: its `session`, whether it `failed`, and the end of its `output`."""

    def __init__(self, cli):
        self.cli, self.session, self.failed = cli, None, False
        self.output, self.answered, self.line = bytearray(), bytearray(), bytearray()

    def add(self, data, answer):
        """`answer`: it is of its standard output."""
        self.output += data
        del self.output[:-SAID]
        if answer and self.cli == 'claude':
            self.answered += data
            del self.answered[:-MOST]
        elif answer:
            *whole, last = data.split(b'\n')
            for part in whole:
                self._line(bytes(self.line + part))
                self.line.clear()
            if len(self.line) <= LINE:
                self.line += last

    def _line(self, line):
        said = _object(line) if len(line) <= LINE else {}
        if said.get('type') == 'thread.started':
            self._session(said.get('thread_id'))
        elif said.get('type') in ('turn.completed', 'turn.failed'):
            self.failed = said['type'] == 'turn.failed'

    def _session(self, value):
        if isinstance(value, str) and SESSION.fullmatch(value):
            self.session = value

    def end(self, last):
        """The last answer, or None. `last`: the file where Codex leaves it."""
        if self.cli == 'codex':
            self._line(bytes(self.line))
            with suppress(OSError):
                with opened(last) as file:
                    return file.read(MOST).decode('utf-8', 'replace') or None
            return None
        said = _object(bytes(self.answered).rstrip().rpartition(b'\n')[2])
        self._session(said.get('session_id'))
        self.failed = said.get('is_error') is True
        return said['result'] if isinstance(said.get('result'), str) and said['result'] else None
