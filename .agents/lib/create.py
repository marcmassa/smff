#!/usr/bin/env python3
"""The command `create`: a new project, from a name and a few words to one that is ready. See docs/create.md.

    create --look=<folder>
    create --folder=<folder>  < what to build
    create --step=<folder>...
    create --agree=<folder> --digest=<digest> --by=<name>
    create --finish=<folder> --clis=<cli>[,<cli>]
    create --own=<folder>
    create --mend=<folder>

It answers in lines of JSON, or in its errors. Exit codes: 1, it failed; 2, it was refused; 3, the page changed; 130, it was interrupted.
"""
import argparse
from contextlib import contextmanager, suppress
from datetime import date
import fcntl
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

import create_files as files
from create_files import WHY, WORDS
from git_state import _git
import order_files
import order_record
from panel_actions import HERE, environment, whole
from panel_files import MANIFEST, Notes, load as loaded, readable, unseen, visible
import panel_list
import panel_look
import safe_fs

BOOTSTRAP = str(HERE / '.agents/bootstrap.sh')
MODULES = 'factory,insight'
AGAIN = '.git/smff/again'  # where the files of SMFF are made again
READY = '.git/smff/ready'  # where a project is set up and checked
FIELDS = 'root', 'why', 'step', 'left', 'faults', 'strange', 'page', 'digest', 'hidden', 'signed', 'old', 'order', 'change', 'own', 'mend', 'commit', 'clis'
SIGNS = signal.SIGINT, signal.SIGTERM, signal.SIGHUP


class Refused(ValueError):
    """Nothing was changed. `why` is a word of WHY."""

    def __init__(self, why):
        super().__init__('{}: {}'.format(why, WHY[why]))
        self.why = why


def run(*words, handles=()):
    """What a command says; ValueError when it fails. It runs where nobody has put a file for it."""
    left_out = 'HARNESS_CHECK_SESSION', 'HARNESS_CHECK_WAITED', 'HARNESS_CHECK_LOG', 'HARNESS_CHECK_LOG_DIR'
    done = subprocess.run(words, cwd=os.sep, env={name: value for name, value in environment().items() if not name.startswith('GIT_') and name not in left_out},
                          stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, pass_fds=handles)
    said = done.stdout.decode('utf-8', 'replace').strip()
    if done.returncode:
        raise ValueError(visible(said, True) or '{} ended with {}'.format(words[0], done.returncode))
    return said


def save(root, record):
    order_record.write_json(os.path.join(root, os.path.dirname(files.RECORD)), os.path.basename(files.RECORD), record)


def make(text, root=None):
    """The project is made beside its place and put there at once."""
    folder, why = files.place(text)
    if why:
        raise Refused(why)
    data = sys.stdin.buffer.read(WORDS + 1)
    words = data.decode('utf-8', 'replace')
    if not words.strip() or '\0' in words or len(data) > WORDS or words.encode() != data:
        raise Refused('words')
    holder, name = os.path.split(folder)
    signal.pthread_sigmask(signal.SIG_BLOCK, SIGNS)  # an interruption waits until the folder that is made can be taken away
    beside, lock = tempfile.mkdtemp(prefix=files.NEW, dir=holder), None
    try:
        lock = os.open(beside, order_record.FOLDER | os.O_CLOEXEC)
        signal.pthread_sigmask(signal.SIG_UNBLOCK, SIGNS)
        with suppress(OSError):  # a disk without locks
            fcntl.flock(lock, fcntl.LOCK_EX)
        made = os.path.join(beside, name)
        run('bash', BOOTSTRAP, 'export', made, '--modules', MODULES)
        said = _git(made, 'init', '-q')
        if said.returncode:
            raise ValueError(visible(said.stderr.decode('utf-8', 'replace'), True))
        os.mkdir(os.path.join(made, os.path.dirname(files.RECORD)), 0o700)
        save(made, {'version': 1, 'words': words, 'files': {name: files.mark(files.get(made, name)) for name in sorted(files.walk(made))}, 'git': files.runs(made)})
        os.sync()
        try:
            os.rename(made, folder)
        except OSError:
            raise Refused(files.place(text)[1] or 'taken')
    finally:
        shutil.rmtree(beside, ignore_errors=True)
        if lock is not None:
            os.close(lock)
    panel_list.add([folder], root)
    return {'root': folder}


def _own(root, record):
    return 'Read .agents/INSTALL.md in {} and finish the installation of SMFF that is begun there: see "Already installed". This is what I want to build:\n\n{}'.format(
        root, record['words'])


def _ended(root, record, said):
    """What is told of one that is over or was handed over, which is never ready."""
    if not record.get('over'):
        notes = Notes()
        theirs = notes.attempt('manifest', MANIFEST, loaded, os.path.join(root, MANIFEST), [root], default={})
        roles = isinstance(theirs, dict) and theirs.get('subagents')
        left = panel_look._left(root, theirs, notes) if roles else {'what': 'roles', 'count': 0, 'places': []}
        said.update(left=left, own=_own(root, record), why='; '.join('{where}: {why}'.format(**one) for one in notes.problems) or None)
    said['step'] = 'done' if record.get('over') else 'own' if said['left'] or said['why'] else 'ended'
    if said['step'] != 'own' and _git(root, 'rev-parse', '--verify', '-q', 'HEAD').returncode:
        said['commit'] = '{} && {}'.format(whole('git', '-C', root, 'add', '-A'), whole('git', '-C', root, 'commit', '-m', 'Start of the project'))
    return said


def told(folder):
    """(what is told of a creation, its record, {name: mark} of what it has). Its step is known by its files."""
    root = os.path.realpath(folder)
    record = files.load(root)
    said = dict(dict.fromkeys(FIELDS), root=root, faults=[], strange=[], hidden=0, signed=False, old=False)
    if record.get('over') or record.get('own'):
        return _ended(root, record, said), record, {}
    seen, odd = files.look(root, record)
    data = (files.get(root, files.PAGE) or (b'',))[0]
    text, digest = data.decode('utf-8', 'replace'), hashlib.sha256(data).hexdigest()
    sign, places = files.page(text, record)
    step = 'brief' if places else 'agree'
    if digest == record.get('agreed') == seen.get(files.PAGE):  # what was looked at, and not only what was read now
        places, said['faults'] = files.rest(root, seen, record)
        step = 'rest' if places or said['faults'] else 'finish'
    written = record.get('written')
    said.update(step=step, page=readable(text), digest=digest, hidden=unseen(text), signed=step == 'agree' and sign is None, own=_own(root, record), clis=record.get('clis'),
                left={'what': 'places', 'count': len(places), 'places': [[visible(name), line, visible(what)] for name, line, what in places]} if places else None,
                old=bool(written) and all(seen.get(name) == mark for name, mark in written.items()), strange=[dict(one, path=visible(one['path'])) for one in odd])
    if any(one['what'] in ('changed', 'gone') for one in odd):
        said['mend'] = whole('bash', BOOTSTRAP, 'create', '--mend=' + root)
    if 'will' in record:  # the settings of an agent program can be there, with their hooks
        said['why'] = str(Refused('begins')) if step != 'finish' else None
    elif not odd:  # no order begins with something that nobody expects
        said.update(order=files.order(files.BRIEF if step in ('brief', 'agree') else files.ORDERED, record['words'], said['faults']) if step != 'finish' or said['old'] else None,
                    change=files.order(files.CHANGE) if step != 'brief' else None)
    return said, record, seen


def steps(*folders):
    """A line for each one: a disk that does not answer holds no other."""
    def tell(folder):
        try:
            said = told(folder)[0]
        except (ValueError, OSError) as error:
            said = dict(dict.fromkeys(FIELDS), root=folder, why=visible(str(error)))
            try:
                os.lstat(os.path.join(folder, files.RECORD))
            except OSError as lost:  # `never`: it is no creation. A record that cannot be read may be of one
                said['never'] = isinstance(lost, (FileNotFoundError, NotADirectoryError))
        print(json.dumps(said) + '\n', end='', flush=True)
    asked = [threading.Thread(target=tell, args=(folder,), daemon=True) for folder in folders]
    for one in asked:
        one.start()
    for one in asked:
        one.join()


@contextmanager
def _alone(folder, but=None):
    """With the turn of the orders of the folder: none begins meanwhile, nor another of these commands."""
    root = os.path.realpath(folder)
    files.load(root)
    turn = order_record.lock(order_record.place(os.path.join(root, '.git'), make=True), root, 'create', 'write', [])
    try:
        said, record, seen = told(root)
        for one in ('own', 'over'):
            if record.get(one) and one != but:
                raise Refused(one)
        yield root, said, record, seen, turn
    finally:
        order_record.free(turn)
        os.close(turn)


def agree(folder, digest, by):
    """The record goes first: a cut leaves a page that can be agreed to again."""
    by = re.sub(' +', ' ', by).strip()
    if not re.match(r'\w', by) or len(by) > 200 or unseen(by) or re.search('[<>\n\r\t]', by):
        raise Refused('by')
    with _alone(folder) as (root, said, record, seen, _):
        if said['strange'] or said['step'] != 'agree' or said['signed']:
            raise Refused('strange' if said['strange'] else 'signed' if said['signed'] else 'step')
        data, mode = files.get(root, files.PAGE)
        text = data.decode('utf-8')
        if hashlib.sha256(data).hexdigest() != digest:
            raise Refused('changed')
        lines, line = text.split('\n'), '{} · {}'.format(by, date.today().isoformat())
        at = files.page(text, record)[0]
        lines[at] = line + '\r' * lines[at].endswith('\r')
        data = '\n'.join(lines).encode()
        before = 'lines' in record and not any(files.rest(root, seen, record))
        record.update(lines=[*record.get('lines', ()), line], agreed=hashlib.sha256(data).hexdigest(), written={name: seen[name] for name in files.REST} if before else {})
        save(root, record)
        files.put(root, files.PAGE, data, mode)
    return {'root': root}


def own(folder):
    with _alone(folder, 'own') as (root, _, record, _, _):
        save(root, dict(record, own=True))
    return {'root': root, 'own': _own(root, record)}


def mend(folder):
    """Puts back the files of SMFF. What was in their place is kept in the Git folder."""
    with _alone(folder) as (root, _, record, seen, _):
        def wrong():
            return sorted(one['path'] for one in files.look(root, record)[1] if one['path'] in record['files'] and one['what'] in ('changed', 'gone'))
        mended = wrong()
        for name in mended:
            if name not in seen:
                files.named(root, name)
        names = wrong()
        if names:
            again = os.path.join(root, AGAIN)
            shutil.rmtree(again, ignore_errors=True)
            os.mkdir(again, 0o700)
            run('bash', BOOTSTRAP, 'export', os.path.join(again, 'x'), '--modules', MODULES)
            made = {name: files.get(root, '{}/x/{}'.format(AGAIN, name)) for name in names}
            if any(files.mark(made[name]) != record['files'][name] for name in names):
                shutil.rmtree(again)
                raise Refused('version')
            aside = '.git/smff/mended/{}'.format(time.time_ns())
            for name in names:
                with suppress(FileNotFoundError), safe_fs._directory_of(root, name) as (here, last), safe_fs._directory_of(root, aside + '/' + name, create=True) as (there, kept):
                    os.rename(last, kept, src_dir_fd=here, dst_dir_fd=there)
                files.put(root, name, *made[name])
            shutil.rmtree(again)
    return {'root': root, 'mended': mended}


def _same(root, there):
    """Refuses when the project has another thing than `there`, {name: mark}: what is not known here has no mark."""
    said, _, seen = told(root)
    if said['strange']:
        raise Refused('strange')
    if {name: mark for name, mark in seen.items() if mark} != there:
        raise Refused('moved')


def _copied(root, name, mark):
    """Copies a file, that has to be the one that was looked at."""
    there = files.get(root, name)
    if files.mark(there) != mark:
        _same(root, {})
    files.put(root, READY + '/' + name, *there)


def _set_up(root, record, seen, clis, turn):
    """Sets up a copy and checks it. Notes `checked`, its documents, and `will`, what each other file will be: None for one that goes."""
    ready, wanted, known = os.path.join(root, READY), {name: mark for name, mark in seen.items() if mark}, record['files']
    end, gone, work = {**known, **record.get('will', {})}, [files.CACHE], []
    mine = {name: mark for name, mark in wanted.items() if mark not in (known.get(name), end.get(name))}
    if os.path.islink(ready):  # all that follows would be done where it leads
        raise Refused('lost')
    if 'will' in record:
        made = files.marks(ready)
        if any(made.get(name) != mark for name, mark in end.items() if name not in files.DOCUMENTS):
            raise Refused('lost')
        if mine == record['checked']:
            return
        # A repeat that failed can have left there other documents. `init` writes one of them, so those of SMFF stay.
        fresh, gone = [name for name in wanted if name in mine or made.get(name) != end.get(name)], gone + [name for name in made if name not in end]
    else:
        shutil.rmtree(ready, ignore_errors=True)
        fresh = [name for name in wanted if name != files.GOES]
        work = [['init', '--apply', '--clis', clis], ['add-steering', 'global-conventions', '--applies-to', '*']]
    for name in gone:
        with suppress(FileNotFoundError):
            safe_fs.unlink(ready, name)
    for name in fresh:
        _copied(root, name, wanted[name])
    for here, names, _ in os.walk(ready):  # what no mark tells of, and a command there would run
        for name in {'.git', files.LEFT_OUT}.intersection(names):
            names.remove(name)
            shutil.rmtree(os.path.join(here, name))
    if _git(ready, 'init', '-q', '--template=').returncode:  # so that Git does not read the settings of the project
        raise ValueError('git init failed in ' + READY)
    for words in work:
        run('bash', os.path.join(ready, '.agents/bootstrap.sh'), *words, handles=[turn])
    for name, mark in mine.items():  # `init` can have changed one
        if files.mark(files.get(ready, name)) != mark:
            _copied(root, name, mark)
    run('bash', os.path.join(ready, 'check.sh'), '--quiet', handles=[turn])
    run('bash', os.path.join(ready, '.agents/bootstrap.sh'), 'init', '--pending', handles=[turn])
    _same(root, wanted)
    made = files.marks(ready)
    if any(name not in made and name != files.GOES and not name.startswith('.agents/subagents/') for name in known) or any(
            made.get(name) != mark for name, mark in mine.items()):  # the roles are renamed
        raise ValueError('the setting up took out files of SMFF, or changed a document')
    record.update(clis=clis, checked=mine, will={name: made.get(name) for name in sorted({*known, *made} - {*mine}) if made.get(name) != known.get(name)})
    save(root, record)


def finish(folder, clis):
    """Puts in the project what a copy has, once all passed. It can be cut and repeated anywhere."""
    def tell(error):
        raise ValueError(str(error))
    with _alone(folder, 'over') as (root, said, record, seen, turn):
        if not record.get('over'):
            if said['strange'] or said['step'] != 'finish':
                raise Refused('strange' if said['strange'] else 'step')
            if record.get('clis', clis) != clis:
                raise Refused('clis')
            _set_up(root, record, seen, clis, turn)
            for name, mark in record['will'].items():
                now, there = seen.get(name), files.get(root, READY + '/' + name)
                if now == mark:
                    continue
                if files.mark(files.get(root, name)) != now or files.mark(there) != mark:
                    raise Refused('moved')
                if not now and os.path.lexists(os.path.join(root, name)):
                    raise ValueError('{}: take out what is in its place, and set it up again'.format(name))
                if mark:
                    files.put(root, name, *there)
                else:
                    safe_fs.unlink(root, name)
            order_files.clean(root, tell)
            _same(root, {name: mark for name, mark in {**record['files'], **record['will'], **record['checked']}.items() if mark})
            save(root, dict({name: value for name, value in record.items() if name not in ('checked', 'will', 'clis')}, over=True))
        shutil.rmtree(os.path.join(root, READY), ignore_errors=True)
    return {'root': root, 'step': 'done'}


def _path(folders):
    """Leaves in PATH only whole folders out of these."""
    os.environ['PATH'] = os.pathsep.join(one for one in os.environ.get('PATH', '').split(os.pathsep) if os.path.isabs(one) and not any(
        (path + os.sep).startswith(folder.rstrip('/') + os.sep) for path in (one, os.path.realpath(one)) for folder in folders)) or os.devnull


WORK = {'look': files.asked, 'folder': make, 'step': steps, 'agree': agree, 'finish': finish, 'own': own, 'mend': mend}
NEEDS = {'agree': ['digest', 'by'], 'finish': ['clis']}


def main(argv=None):
    parser = argparse.ArgumentParser(prog='create', allow_abbrev=False, usage=__doc__.split('\n\n')[1].strip())
    parser.add_argument('--root', help=argparse.SUPPRESS)
    what = parser.add_mutually_exclusive_group(required=True)
    for name in WORK:
        what.add_argument('--' + name)
    for name in sum(NEEDS.values(), []):
        parser.add_argument('--' + name)
    parser.add_argument('more', nargs='*')
    args = vars(parser.parse_args(argv))
    name = next(name for name in WORK if args[name] is not None)
    more = {one: args[one] for one in sum(NEEDS.values(), []) if args[one] is not None}
    if list(more) != NEEDS.get(name, []) or args['more'] and name != 'step':
        parser.error('that is not how --{} goes'.format(name))
    if name not in ('look', 'folder'):
        _path([args[name], *args['more']])
    try:
        said = WORK[name](args[name], *args['more'], **more, **({'root': args['root']} if name == 'folder' else {}))
        if said:
            print(json.dumps(said), flush=True)
    except (ValueError, OSError) as error:
        print('create: {}'.format(error), file=sys.stderr)
        return 1 if not isinstance(error, Refused) else 3 if error.why == 'changed' else 2
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == '__main__':
    os.chdir(os.sep)
    for sign in SIGNS:
        signal.signal(sign, signal.default_int_handler)
    sys.exit(main())
