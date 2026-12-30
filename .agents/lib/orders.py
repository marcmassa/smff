#!/usr/bin/env python3
"""The command `order`, an order to an agent CLI of this machine. See docs/orders.md, also for its exit codes."""
import argparse
from contextlib import suppress
import json
import os
from pathlib import Path
import shutil
import signal
import stat
import sys
import time
import unicodedata
import uuid

import events
import git_state
import optional
import order_clis
import order_files
import order_left
import order_new
import order_record
from order_processes import MARK, Tree, follows, moment, runs, strange
from order_run import HANG, STEP, Order, complain, finish, moment_now, visible

TEXT = 512 * 1024  # bytes
MINUTES, LONGEST = 60, 24 * 60
SHOWN = 50  # features that are named in a terminal
WAIT = 25  # seconds for an order that was told to stop


def _root(folder):
    """(the copy of a repository in a folder, the git folder that its copies share, the main copy)."""
    root = Path(os.path.realpath(folder))
    if not root.is_dir():
        raise ValueError('{} is not a folder'.format(root))
    order_clis.own_path(order_files.copies(root))
    root = order_files.top(root)
    common = git_state.common_folder(root)
    return root, common, git_state.repository(root, common)


def _text():
    if sys.stdin.isatty():
        print('order: write the text, and then Ctrl-D in a line of its own', file=sys.stderr)
    data = sys.stdin.buffer.read(TEXT + 1)
    if len(data) > TEXT:
        raise ValueError('the text has more than {} KB'.format(TEXT // 1024))
    with suppress(UnicodeDecodeError):
        # What is not seen, a CLI may take away.
        first = next((one for one in data.decode('utf-8') if unicodedata.category(one)[0] not in 'CZM'), None)
        if first in ('/', '!'):
            raise ValueError('the text begins with `{0}`: a CLI can take it as a command of its own. Write a word before it: About {0}…'
                             .format(first))
        if first and b'\0' not in data:
            return data
    raise ValueError('the text of the order comes by standard input, in UTF-8, and is not empty')


def _panel(handle):
    if handle is None:
        return None
    kind = 0
    with suppress(OSError):
        kind = os.fstat(handle).st_mode if handle > 2 else 0
    if not stat.S_ISFIFO(kind) and not stat.S_ISSOCK(kind):
        raise ValueError('--until-closed is not the handle of a pipe that this process was given')
    os.set_blocking(handle, False)  # two processes look at it
    return handle


def _begin(args, tell):
    """Whether the order ended well; ValueError or OSError when nothing began."""
    if os.environ.get(MARK):
        raise ValueError('this is inside an order, and only the person begins one')
    panel, text, stopped = _panel(args.until_closed), _text(), []
    for sign in HANG:
        signal.signal(sign, lambda *_: stopped.append('signal'))
    root, common, main = _root(args.folder or args.root)
    if git_state.process_start(os.getpid()) is None:
        raise ValueError('`ps` does not say when a process began, so nothing could be stopped safely')
    before = {'cli': args.cli, 'may': args.may, 'session': str(uuid.uuid4()) if args.cli == 'claude' else None, 'minutes': MINUTES,
              'feature': args.feature, 'id': None, 'new': args.new_feature}
    first = None
    if args.resume is not None:
        first, before = order_record.find(common, args.resume)
        if runs(before):
            raise ValueError('{} still runs'.format(args.resume))
        if before.get('cli') not in order_clis.CLIS or (args.may or before.get('may')) not in ('read', 'write'):
            raise ValueError('the record of {} does not say its CLI and its permission'.format(args.resume))
        if not args.may and before['may'] == 'write':  # what an order wrote gives no permission
            raise ValueError('{} could write: say --may=write too'.format(args.resume))
        args.minutes = args.minutes or _minutes(str(before.get('minutes') or MINUTES))
        if not isinstance(before.get('session'), str) or not order_clis.SESSION.fullmatch(before['session']):
            raise ValueError('{} has no session to continue'.format(args.resume))
        root, theirs, _main = _root(os.path.join(main, before['folder']))
        if theirs != common:
            raise ValueError('{} is not of this repository'.format(root))
    cli, may, new = before['cli'], args.may or before['may'], before.get('new') is True
    noted = order_new.Before(root, [*(before.get('added') or ()), before.get('feature')], first) if new else None
    text = order_new.whole(text, order_new.brief(root)) if args.new_feature else text
    reports = optional.report('insight', 'reports')
    copies = order_files.copies(root)
    row = order_clis.row(cli, may, new)
    program, checked = order_clis.usable(cli, row, copies, stopped)
    orders = order_record.place(common, make=True)
    has = order_record.holder(order_record.turn(orders, root))[0]
    with suppress(ValueError):
        there, other = order_record.find(common, has)
        if not _followed(there, other):
            _strange(there, other)
            complain('nobody follows {0}. To end what is left of it: --stop={0}'.format(has))
    folder, turn = order_record.new(orders), None
    try:
        turn = order_record.lock(orders, root, folder.name, may, copies)
        start = order_files.look(root)
        head = git_state._git(root, 'rev-parse', '--verify', '-q', 'HEAD^{commit}').stdout.decode().strip() or None
        record = {**dict.fromkeys(('child', 'to', 'why', 'code', 'files', 'report', 'added', 'moved', 'spec')),
                  'id': folder.name, 'cli': cli, 'folder': '.' if root == main else str(root), 'feature': before.get('feature'), 'may': may, 'new': new,
                  'session': before['session'], 'commit': head, 'pid': os.getpid(), 'since': git_state.process_start(os.getpid()), 'from': moment_now(),
                  'result': 'running', 'continues': before['id'], 'minutes': args.minutes or MINUTES, 'more': 0, 'answer': False}
        order = Order(folder, record, root, turn, panel, stopped, noted)
        signal.signal(signal.SIGTSTP, lambda *_: None)  # who is suspended watches nothing
        order_record.write(folder, 'text', text)
        order_record.write_json(folder, 'start', start)
        if may == 'write':
            order_left.begin(orders, folder.name, root, new)
        if noted:
            order_record.write_json(folder, 'tools', noted.tools)
        order_record.save(folder, record)
        if order_clis.print_of(program) != checked:
            raise ValueError('{} changed after it was checked. Send the order again'.format(program))
        if stopped:
            raise ValueError(order_clis.BEFORE)
        os.makedirs(order_files.notes(), 0o700, exist_ok=True)
        order_record.write_json(order_files.notes(), folder.name, {'folders': [*map(str, copies)], 'runs': git_state.runs(*copies)})
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        if turn is not None:
            order_left.forget(orders, folder.name)
            order_record.free(turn)
        raise
    words = [program, *order_clis.words(cli, row, record['session'], str(folder / 'last'), args.resume is not None)]
    order_new.alone(copies)
    well = order.run(words, tell)
    _report(reports, folder, record, root)
    tell(record, folder)
    with suppress(OSError):
        order_record.prune(orders)
    return well


def _report(reports, folder, record, root):
    """Leaves the last answer as a report, if there is that module. How the order ended stays."""
    if not reports or not record['answer']:
        return
    try:
        data = (folder / 'answer.md').read_bytes()[:reports.LIMIT - 4096]  # with room for its header
        text = data.decode('utf-8', 'ignore')
        if text.strip():
            kept, _lock = reports.keep_text(root, text.encode(), '', {
                'title': reports._heading(text) or 'Answer of {}'.format(record['cli']), 'by': record['cli'], 'feature': record['feature'], 'order': record['id']})
            record['report'] = kept.name
            order_record.save(folder, dict(order_record.saved(folder), report=kept.name))
    except (OSError, ValueError) as error:
        complain('its answer is not among the reports: {}'.format(error))


def _child(record):
    child = record.get('child') or {}
    return child.get('pid'), moment(child.get('since'))


def _strange(folder, record):
    pid, start = _child(record)
    others = strange(pid, start, folder.name) if pid else set()
    for one in others:
        complain('nothing shows that the process {0} is of {1}, so it goes on. If it is: kill {0}'.format(one, folder.name))
    return others


def _followed(folder, record):
    return runs(record) and follows(record['pid']) and order_record.held(folder)


def _over(folder, record):
    """Ends what is left of an order that nobody follows. Whether nothing is, for sure."""
    others, (pid, start) = _strange(folder, record), _child(record)
    return Tree(None if others else pid, start, folder).end() and not others and not order_record.held(folder)  # by what is not found


def _stop(args, tell):
    """Ends an order, whoever began it. Whether it has ended."""
    _it, common, main = _root(args.folder or args.root)
    find = lambda: order_record.find(common, args.stop)  # noqa: E731
    folder, record = find()
    limit = time.monotonic() + WAIT
    root = main / record['folder']
    while _followed(folder, record):
        if time.monotonic() > limit:
            raise TimeoutError('{} has not ended yet'.format(args.stop))
        with suppress(OSError):
            os.kill(record['pid'], signal.SIGTERM)
            os.kill(record['pid'], signal.SIGCONT)  # one that is suspended does not hear
        time.sleep(STEP)
        folder, record = find()
    folder, record = find()
    if record['result'] == 'running' or record.get('why') == 'left':  # nobody follows it
        over = _over(folder, record)
        if root.is_dir() and _root(root)[1] != common:  # Git would run its settings
            raise ValueError('{} is not of this repository'.format(root))
        folder, record = find()  # its end can be written by now
        if record['result'] == 'running':
            if not finish(folder, record, root, 'cut', None if over else 'left'):
                return False
        elif record.get('why') == 'left' and over:
            record['why'] = None
            order_record.save(folder, record)
    tell(record)
    return record.get('why') != 'left'


def _teller(whole):
    def tell(record, folder=None):
        with suppress(OSError, ValueError):  # who listened may be gone
            print(json.dumps(record) if whole else visible('\n'.join(_said(record, folder))), flush=True)
    return tell


WHYS = {  # why a new feature does not wait for the person
    'ended': 'the order did not end well, so its spec was not checked. Continue it with --resume',
    'list': 'the list of features cannot be read, so what it added or approved is not known. Repair it, and approve again what you start',
    'none': 'it added no feature',
    'several': 'it added several features. Continue it with --resume to leave one',
    'moved': 'it is approved or begun already',
    'tools': 'files that the commands of SMFF run changed. If they are right: workflow-transition to spec_ready',
    'check': 'its spec does not pass. Continue the order with --resume',
    'team': 'the team policy asks for workflow-init, and then workflow-transition to spec_ready',
    'error': 'its spec could not be checked'}


def _said(record, folder):
    """How an order is, in lines."""
    if record['result'] == 'running':
        return ['order: {id}: {cli} works in {folder}, may {may}, {minutes} minutes at most. To stop it: Ctrl-C or --stop={id}'.format(**record)]
    said = [(folder / 'answer.md').read_text(encoding='utf-8')] if folder and record.get('answer') else []
    files, spec, moved = record.get('files'), record.get('spec'), record.get('moved') or ()
    said.append('order: {}: {}. Files that changed: {}'.format(
        record['id'], record['result'], 'not known' if files is None else ', '.join(map(repr, files)) or 'none'))
    if record.get('more'):
        said[-1] += ' and {} more'.format(record['more'])
    if record.get('why') == 'left':
        said[-1] += '. Something that it started may still run'
    if spec:
        said.append('order: new feature: {}. {}'.format(', '.join(record['added'] or ()) or 'none', 'It is in spec_ready: read its spec, and approve it'
                                                        if spec['ready'] else 'It does not wait for you: ' + WHYS[spec['why']]))
        said += ['  - ' + one for one in spec['said']]
    elif record.get('may') == 'write' and record.get('moved') is None:
        said.append('order: WARNING: ' + WHYS['list'])
    said += ['order: WARNING: {} got {} in {} while this order ran. Do not start it: read its spec, and approve it yourself'.format(
        one['id'], 'an approval' if one['approval'] else 'the state {}'.format(one['status']), one['folder']) for one in moved[:SHOWN]]
    if len(moved) > SHOWN:
        said.append('order: WARNING: and {} more, in its record'.format(len(moved) - SHOWN))
    return said


def _minutes(said):
    minutes = float(said)
    if not 0 < minutes <= LONGEST:
        raise ValueError(said)
    return int(minutes) if minutes.is_integer() else minutes


def _feature(said):
    if not events.KINDS['word'](said):
        raise ValueError(said)
    return said


def main(argv=None):
    parser = argparse.ArgumentParser(prog='order', allow_abbrev=False, description='Send an order to an agent CLI. Its text comes by standard input.')
    parser.add_argument('--root', default='.', help=argparse.SUPPRESS)
    parser.add_argument('--cli', choices=sorted(order_clis.CLIS))
    parser.add_argument('--may', choices=('read', 'write'), help='only to read, or to change files of its folder')
    parser.add_argument('--folder', help='the main copy or a worktree; by default, this project')
    parser.add_argument('--minutes', type=_minutes, help='its limit of time; {} by default, {} at most'.format(MINUTES, LONGEST))
    parser.add_argument('--feature', type=_feature)
    parser.add_argument('--new-feature', action='store_true', help='the text describes a new feature: add it and write its spec')
    parser.add_argument('--resume', metavar='ID', help='continue this order')
    parser.add_argument('--stop', metavar='ID', help='end this order and all that it started')
    parser.add_argument('--until-closed', type=int, metavar='FD')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    begins = args.resume is None and args.stop is None
    if begins != bool(args.cli) or begins and not args.may or args.resume is not None and args.stop is not None:
        parser.error('give --cli and --may, or --resume, or --stop')
    if args.new_feature and (not begins or args.may != 'write' or args.feature):
        parser.error('--new-feature needs --may=write, and goes with neither --feature nor --resume: a continued one stays what it was')
    try:
        return int(not (_begin if args.stop is None else _stop)(args, _teller(args.json)))
    except KeyboardInterrupt:
        complain('interrupted: the order may go on' if args.stop else order_clis.BEFORE)
        return 2
    except TimeoutError as error:
        complain(error)
        return 1
    except (ValueError, OSError) as error:
        complain(error)
        return 2


if __name__ == '__main__':
    sys.exit(main())
