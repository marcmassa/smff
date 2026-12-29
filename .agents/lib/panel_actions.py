"""The actions of the panel: commands of SMFF that a person confirms on the page and that run one at a time.

A request names a row of `ACTIONS` and what the panel listed, and gets what will run with a code that serves once: only it runs
that, as shown. The answer comes at once; how each one goes is in the data of the panel, by its code. No command goes through a
shell: what a person wrote goes by standard input or in one `--name=value`. Each runs in a process apart (panel_run.py), which
goes on when the panel ends.
"""
from collections import namedtuple
from contextlib import suppress
import hashlib
import json
import os
from operator import attrgetter
from pathlib import Path
import re
import secrets
import shlex
import subprocess
import sys
import threading
import time
from types import SimpleNamespace
import unicodedata

from git_state import GIT_LOCATION
from panel_files import BLANK, object_of, readable, unseen, visible
import panel_run
from panel_run import MINUTES, Refused, recent

LARGEST = 64 * 1024  # bytes of a request
OUTPUT, MOST = 200000, 8000000  # bytes, from its end, of what a command said; and that it can take up on the disk while it runs
GRACE = 120  # seconds that a command has to leave things as they were, when its time is over
KEPT = 100  # actions that ended whose result is kept; and those of one request
HERE = Path(__file__).resolve().parents[2]  # the copy of SMFF that has this panel
LEFT_OUT = ('ROOT_DIR', 'HARNESS_VERIFY_DIR', *GIT_LOCATION)  # they would take a command to another project or place
JSON = re.compile(r'application/json(\s*;\s*charset="?utf-8"?)?', re.I)

# needs: {field: `value`, `text` (its standard input), or a kind of names that the panel lists}, besides `project`.
# command: its words. A `{field}` goes after `--name=` or after the word `--`; `{project}`, which is a whole path, can go alone.
# A word `--name={field}` whose field is empty is left out: only a kind whose names have the empty one lets it be.
# whose: which copy of SMFF runs it, the one of the `panel`, the one of the `project` or the one of the folder of the `spec`. minutes: its limit, much more than it needs;
# None: the field `minutes` says it. shown: the text that is confirmed, of its `Ready`, when it is more than what the person wrote.
# runs: whether it runs programs of the project, with all the environment of the panel. whys: {exit code: in a word, why it failed}.
# logged: whether it leaves its line in the activity log. names: the kind of its `project`. turn: of the `project` or the `list`.
Action = namedtuple('Action', 'needs command whose minutes runs whys logged shown names turn', defaults=(15, False, {}, True, attrgetter('text'), 'project', 'project'))
ACTIONS = {  # name, which goes in the activity log -> Action. No command is made in any other place
    # It changes nothing, so it leaves no line. The project's own program says what its render would change.
    'plan': Action({'release': 'release'}, ('update-plan', '{project}', '--release={release}', '--render', '--json'), 'panel', 2, True, logged=False),
    'update': Action({'release': 'release', 'plan': 'plan'}, ('update-apply', '{project}', '--release={release}', '--plan={plan}', '--render'), 'panel',
                     runs=True, whys={3: 'changed'}),
    'modules-plan': Action({'release': 'release', 'modules': 'modules'}, (
        'update-plan', '{project}', '--release={release}', '--modules={modules}', '--render', '--json'), 'panel', 2, True, logged=False),
    'modules': Action({'release': 'release', 'modules': 'modules', 'plan': 'modules plan'}, (
        'update-apply', '{project}', '--release={release}', '--modules={modules}', '--plan={plan}', '--render'), 'panel', runs=True, whys={3: 'changed'}),
    'undo': Action({'update': 'update', 'through': 'through'}, ('update-restore', '{project}', '--id={update}', '--through={through}'), 'panel',
                   whys={3: 'changed'}),
    'take': Action({'release': 'release', 'file': 'take', 'current': 'current'}, (
        'update-accept', '{project}', '--release={release}', '--current={current}', '--', '{file}'), 'panel', whys={3: 'changed'}),
    'keep': Action({'file': 'keep'}, ('update-keep', '{project}', '--', '{file}'), 'panel'),
    # `id`, `evidence` and the folder come from panel_decide.py, and `log`: with one, it goes on by itself once it began.
    'approve': Action({'feature': 'feature', 'digest': 'digest', 'tasks': 'tasks', 'read': 'value', 'reviewer': 'value', 'answers': 'value'}, (
        'workflow-approve', '--feature-id={id}', '--reviewer={reviewer}', '--evidence-ref={evidence}', '--spec-digest={digest}'), 'spec', 2),
    'start': Action({'feature': 'feature'}, ('workflow-transition', '--feature-id={id}', '--target=in_progress'), 'spec'),
    'verify': Action({'commit': 'commit'}, ('verify', '--queue', '--start', '{commit}'), 'project', 2),
    'verify-again': Action({'commit': 'commit'}, ('verify', '--fresh', '{commit}'), 'project', 2),
    # `number` is what the command calls the report; it comes from panel_decide.py.
    'answer': Action({'report': 'report', 'text': 'text'}, ('report', '--answer={number}', '--project={project}'), 'panel', 2),
    'add': Action({}, ('panel', '--root={started}', '--add={project}'), 'panel', 1, logged=False, names='looked', turn='list'),
    'remove': Action({}, ('panel', '--remove={project}'), 'panel', 1, whys={3: 'order'}, logged=False, turn='list')}
Ready = namedtuple('Ready', 'made action project where feature folder command text minutes what given')  # what: the same for the same thing


def asked(headers, file):
    """(what the body of a request says, None), or (None, the status that refuses it)."""
    kinds, sizes = headers.get_all('Content-Type') or [], headers.get_all('Content-Length') or []
    if len(kinds) != 1 or not JSON.fullmatch(kinds[0]):  # a form of another page can only send other kinds
        return None, 415
    if headers.get_all('Transfer-Encoding') or len(sizes) != 1 or not re.fullmatch('[0-9]+', sizes[0]):
        return None, 411
    if len(sizes[0]) > 9 or int(sizes[0]) > LARGEST:
        return None, 413
    body = file.read(int(sizes[0]))
    try:
        said = json.loads(body.decode('utf-8')) if len(body) == int(sizes[0]) else None
    except (ValueError, RecursionError):
        said = None
    return (said, None) if isinstance(said, dict) else (None, 400)


def _seen(character):
    """Whether it is seen where it is, and changes nothing around it: no other space, control, mark nor filler."""
    return character.isprintable() and unicodedata.category(character)[0] != 'M' and character not in BLANK


def shown(word):
    """A word of a command as a shell takes it, with the characters that would not be seen, or would change the rest, by number."""
    if all(map(_seen, word)):
        return shlex.quote(word)
    return "$'{}'".format(''.join(chr(byte) if 32 <= byte < 127 and byte not in b"'\\" else '\\{:03o}'.format(byte)
                                  for byte in os.fsencode(word)))


def _usable(value):
    try:
        return bool(value.strip()) and b'\0' not in value.encode('utf-8')
    except UnicodeEncodeError:  # half of a character
        return False


def _shown_in(said):
    """What a command said in JSON, with every text of it as it can be shown."""
    if isinstance(said, dict):
        return {visible(name): _shown_in(value) for name, value in said.items()}
    return visible(said) if isinstance(said, str) else [_shown_in(one) for one in said] if isinstance(said, list) else said


def result(output):
    """The object of JSON in the last line of an output, or None. One that was cut is none."""
    return object_of((output or '').rstrip('\n').rpartition('\n')[2])


def _tell(error):
    with suppress(OSError):
        print('panel: {}: {}'.format(type(error).__name__, error), file=sys.stderr)


def whole(*words):
    return ' '.join(map(shown, words))


def environment():
    return dict({name: value for name, value in os.environ.items() if name not in LEFT_OUT}, PYTHONDONTWRITEBYTECODE='1',
                HARNESS_AGENT='panel')  # who tells the events, also when an agent opened the panel


class Actions:
    """What the person can do in one panel. `listed(kind, project)` gives the names that the page was given;
    `check(action, given)`, what the person must know before, or raises Refused;
    `ended(action, given, said)` is told how it ended, and can correct it; and `add(action, given)` gives the fields that no page sends."""

    def __init__(self, listed, check, ended, add=lambda *_: {}):
        self.listed, self.check, self.ended, self.add = listed, check, ended, add
        self.ready = {}  # code -> what it runs, until it is used
        self.asked = {}  # code that was used -> its `ready`, what is `said` of it and its `output`, in the order in which they run
        self.change, self.working, self.stopped = threading.Condition(), False, False
        self.left = []  # the processes that may still write in a log
        self.apart = {}  # action of another module -> what runs it at once, without the turn of its project

    def answer(self, request):
        """(status, what the page is told). 409 is for what is refused, and 400 for a list of projects that cannot be read."""
        try:
            return 200, self.run(request['codes']) if set(request) == {'codes'} else self.confirm(request)
        except ValueError as error:
            return 409 if isinstance(error, Refused) else 400, {'why': str(error)}
        except Exception as error:  # noqa: BLE001 - nothing ran
            _tell(error)
            return 409, {'why': 'system'}

    def confirm(self, request):
        """What will run, whole, and its code. Nothing runs."""
        if 'action' not in request:
            raise Refused('request')
        name, given = request['action'], {field: value for field, value in request.items() if field != 'action'}
        action = ACTIONS.get(name) if isinstance(name, str) else None
        if action is None:
            raise Refused('action')
        kinds = dict({'project': action.names}, **action.needs)
        if set(given) != set(kinds) or not all(isinstance(value, str) for value in given.values()):
            raise Refused('request')
        for field, kind in kinds.items():
            if kind in ('value', 'text'):
                if not _usable(given[field]):
                    raise Refused('value')
            elif given[field] not in self.listed(kind, given['project']):
                if given[field] in self.listed('before ' + kind, given['project']):
                    raise Refused('other')
                raise Refused('name')
        words, loose = [], {field: given[field] for field, kind in kinds.items() if kind != 'text'}
        loose.update(self.add(name, loose))
        for word in action.command:
            said = word.format(**loose)
            if '={' in word and said == word.partition('{')[0]:
                continue
            if said.startswith('-') and not word.startswith('-') and '--' not in words:
                raise Refused('value')
            words.append(said)
        if not all(map(_usable, words)):
            raise Refused('value')
        project = given['project']
        folder = {'panel': str(HERE), 'project': project}.get(action.whose) or loose['folder']
        found = self.check(name, loose)
        what = json.dumps([name, {field: value for field, value in given.items() if field != 'project' or action.turn == 'list'}], sort_keys=True)
        code, now = secrets.token_urlsafe(32), time.time()
        ready = Ready(now, name, project, self._place(action, project),
                      loose.get('feature') or None, folder,
                      ('bash', os.path.join(folder, '.agents/bootstrap.sh'), *words),
                      next((given[field] for field, kind in kinds.items() if kind == 'text'), ''), action.minutes or float(loose['minutes']),
                      hashlib.sha256(what.encode()).hexdigest(), loose)
        with self.change:
            self.ready = {one: said for one, said in self.ready.items() if recent(said.made, now)}
            self.ready[code] = ready
        return {'code': code, 'action': name, 'project': project, 'command': whole(*ready.command), 'text': readable(action.shown(ready)),
                'hidden': unseen(ready.text), 'minutes': ready.minutes,
                'runs': action.runs or action.whose != 'panel', 'open': found, 'tasks': loose.get('confirmed')}

    @staticmethod
    def _place(action, project):
        return None if action.turn == 'list' else panel_run.place(project)  # it may be gone, or on a disk that does not answer

    def run(self, codes):
        """Accepts all that these codes confirm, or nothing, and says how each one is. A page that lost its answer can ask again."""
        if not isinstance(codes, list) or not all(isinstance(code, str) for code in codes) or not 0 < len(set(codes)) == len(codes) <= KEPT:
            raise Refused('request')
        with self.change:
            if not all(code in self.asked for code in codes):
                if self.stopped:
                    raise Refused('closing')
                if not all(code in self.ready and recent(self.ready[code].made, time.time()) for code in codes):
                    raise Refused('code')
                for code in codes:
                    ready = self.ready[code]
                    alone = self.apart.get(ready.action)
                    one = SimpleNamespace(ready=ready, output=None, said={
                        'id': code, 'action': ready.action, 'project': ready.project, 'feature': ready.feature, 'state': 'running' if alone else 'waiting',
                        'why': None, 'since': int(time.time()) if alone else None, 'seconds': None, 'pid': None, 'open': None})
                    if alone:
                        threading.Thread(target=self._go, args=(one, alone), daemon=True).start()
                    elif not self.working:
                        threading.Thread(target=self._work, daemon=True).start()  # it waits for `change`
                        self.working = True
                    self.asked[code] = one  # only now: without its thread it can be asked for again
                    del self.ready[code]
                ended = [code for code, one in self.asked.items() if one.said['state'] not in ('waiting', 'running')]
                for code in ended[:max(0, len(self.asked) - KEPT)]:
                    del self.asked[code]
            return {'actions': [dict(self.asked[code].said) for code in codes]}

    def told(self):
        """How each action is, in order: `waiting`, `running`, `pass`, `fail`, `limit` (its time was over), `lost` (nobody knows how it
        ended) or `refused`, with its `why`, and what was `open` when it began. With those of another panel, while they run."""
        with self.change:
            found = {code: dict(one.said) for code, one in self.asked.items()}
        for said in panel_run.running():
            if found.get(said.get('id'), {}).get('state') not in ('waiting', 'running'):
                found[said.get('id')] = {name: value for name, value in said.items() if name != 'what'}
        return list(found.values())

    def one(self, code):
        """An action with its command, what it printed and the `result` in that; None when it is not known."""
        said, one = next((said for said in self.told() if said['id'] == code), None), self.asked.get(code)
        return said and dict(said, command=one and whole(*one.ready.command), output=one and one.output, result=one and _shown_in(result(one.output)))

    def _work(self):
        """Runs what waits, one after another, also of several projects, and ends when nothing does."""
        while True:
            with self.change:
                one = next((one for one in self.asked.values() if one.said['state'] == 'waiting'), None)
                if one is None:
                    self.working = False
                    self.change.notify_all()
                    return
                one.said['state'] = 'running'
            self._go(one, self._run)

    def _go(self, one, work):
        try:
            action, project = ACTIONS[one.ready.action], one.ready.project
            if project not in self.listed(action.names, project) or self._place(action, project) != one.ready.where:
                raise Refused('gone')
            said = work(one)
        except Exception as error:  # noqa: BLE001 - nothing ran, and the next one does
            if not isinstance(error, Refused):
                _tell(error)
            said = {'state': 'refused', 'why': str(error) if isinstance(error, Refused) else 'system'}
        self.ended(one.ready.action, one.ready.given, said)
        with self.change:
            one.output = said.pop('output', None)
            one.said.update(said)

    def _run(self, one):
        """How it ended. It takes the turn of its project when its place in the line comes, and not before."""
        ready = one.ready
        turn = panel_run.take(ready.project, ready.where, ready.what, ready.made)
        try:
            one.said['open'] = self.check(ready.action, ready.given)  # in its turn, with nothing of another panel in the middle
            process = subprocess.Popen([sys.executable, panel_run.__file__], cwd=str(HERE), env=environment(), stdin=subprocess.PIPE,
                                       stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True, pass_fds=(turn,))
        finally:
            os.close(turn)
        self.left = [left for left in self.left if left.poll() is None] + [process]
        with process.stdout, suppress(ValueError):  # a line that was cut, of a process that was killed
            with suppress(OSError), process.stdin:
                process.stdin.write(json.dumps(dict(
                    turn=turn, running=dict(one.said, what=ready.what), command=ready.command, folder=ready.folder, text=ready.text,
                    seconds=ready.minutes * 60, grace=GRACE, most=MOST, kept=OUTPUT, logged=ACTIONS[ready.action].logged, log=ready.given.get('log'))).encode())
            for line in process.stdout:
                said = json.loads(line)
                if said['state'] != 'running':
                    code = said.pop('code', None)
                    if said['state'] == 'fail':
                        said['why'] = ACTIONS[ready.action].whys.get(code)
                    return dict(said, output=visible(said['output'], True)) if 'output' in said else said
                with self.change:
                    one.said.update(said)
        return {'state': 'lost'}

    def stop(self):
        """Lets no other command begin, and waits for the one that runs. An interruption ends the wait, and not the command."""
        with self.change:
            self.stopped = True
            for one in self.asked.values():
                if one.said['state'] == 'waiting':
                    one.said.update(state='refused', why='closing')
            if self.working:
                with suppress(OSError):  # its terminal may be gone
                    print('panel: waiting for the command that runs. Interrupt it again to leave it running alone.', flush=True)
            while self.working:
                self.change.wait(0.5)  # by steps: an interruption that comes just before a wait does not end it
