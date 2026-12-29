"""What the page is told of an order, and of the CLIs that can take one.

An order can change a record: what it says is checked here, and is only text for the page.
"""
import os
import threading

import order_clis
import order_record
from order_files import opened
from order_processes import same
from order_run import ANSWER, ENDS
from orders import LONGEST, WHYS
from panel_files import mark, moment, parted, readable, visible, word

TITLE, FILES = 140, 200  # characters of a title, and files that are named
PATIENCE = 3  # seconds that an answer waits for the help of the CLIs
MENDS = 'SMFF comprob', 'SMFF checked '  # how the page begins an order that corrects another
KEPT = {}  # path -> its mark, what `of` gives of it, and its process


def read(folder, name, most=ANSWER):
    """The end of a text of an order as it can be shown, or None."""
    try:
        with opened(folder / name) as file:
            file.seek(max(0, os.fstat(file.fileno()).st_size - most))
            return readable(order_clis.COLOUR.sub('', file.read(most).decode('utf-8', 'replace')).replace('\r\n', '\n'))
    except (OSError, ValueError):
        return None


def asked(folder, new):
    """What the person wrote, without the instructions around it."""
    text = read(folder, 'text') or ''
    if new and '\n----- the person says, ' in text:
        text = text.partition('\n----- the person says, ')[2].partition('\n')[2].rpartition('\n----- end, ')[0]
    return text


def _names(said, work=visible):
    return [work(one) for one in said if isinstance(one, str)][:FILES] if isinstance(said, list) else None


def of(folder, said, main):
    if said.get('cli') not in order_clis.CLIS or said.get('may') not in ('read', 'write') or not isinstance(said.get('folder'), str):
        raise ValueError('it is not a record')
    get = said.get
    minutes, more, new = get('minutes'), get('more'), get('new') is True
    moved, spec = get('moved'), get('spec') if new and isinstance(get('spec'), dict) else None
    return {'id': folder.name, 'cli': said['cli'], 'may': said['may'], 'folder': os.path.realpath(main / said['folder']), 'feature': word(get('feature')),
            'from': moment(get('from')), 'to': moment(get('to')), 'state': get('result') if get('result') in ENDS else 'running',
            'left': get('why') == 'left', 'panel': get('why') == 'panel', 'minutes': minutes if type(minutes) in (int, float) and 0 < minutes <= LONGEST else None,
            'continues': word(get('continues')), 'session': word(get('session')), 'title': asked(folder, new)[:3000], 'new': new,
            'files': _names(get('files')), 'more': (more if type(more) is int and 0 < more < 10 ** 9 else 0) + max(0, len(get('files') or ()) - FILES),
            'spec': spec and {'why': None if spec.get('ready') is True else spec['why'] if spec.get('why') in WHYS else 'error', 'said': _names(spec.get('said')) or []},
            'added': _names(get('added'), word) if new else None, 'answer': get('answer') is True, 'report': word(get('report')),
            'moved': [{'id': word(one.get('id')), 'status': word(one.get('status')), 'folder': visible(str(one.get('folder') or ''))} for one in moved if isinstance(one, dict)][:FILES] if isinstance(moved, list) else None}


def orders_in(place, main):
    """The orders of the folder `place`, the newest first; `main` is the main copy."""
    found = []
    for folder in sorted(place.iterdir(), reverse=True):
        path = folder / 'order.json'
        now = order_record.NAME.fullmatch(folder.name) and mark(path)
        if not now:
            continue
        if KEPT.get(path, (None,))[0] != now:
            try:
                said = order_record.saved(folder)
                KEPT[path] = now, of(folder, said, main), (said.get('pid'), said.get('since'))
            except (ValueError, TypeError, AttributeError):
                KEPT[path] = now, None, None
        _, said, process = KEPT[path]
        if said and said['state'] == 'running' and not (type(process[0]) is int and same(*process)):
            said = dict(said, state='cut', left=order_record.held(folder))
        found += [said] if said else []
    titles, own = {}, parted(one['title'] for one in found)
    for at, one in reversed(list(enumerate(found))):  # the title of what it corrects says more
        text = one['title']
        title = text.startswith(MENDS) and titles.get(one['continues']) or own.get(text) or text.strip('# \n').split('\n')[0].strip('# ')
        titles[one['id']] = title
        found[at] = dict(one, title=title[:TITLE] + '…' * (len(title) > TITLE))
    return found


class Clis:
    """CLI -> `why` it takes no order (`reading`, `absent`, `silent` or `old`) or None, what its help `lacks`, and what it `may`; `new`: write a new feature."""

    def __init__(self):
        self.clis, self.looking, self.lock = {}, None, threading.Lock()

    def _look(self):
        """Reads the help of each CLI, which starts no agent, when its program is another."""
        for cli, (words, *_) in order_clis.CLIS.items():
            try:
                path = order_clis.found(cli, ())
                now = path and order_clis.print_of(path)
                if cli in self.clis and self.clis[cli]['print'] == now:
                    continue
                text = order_clis._help(path, words, []) if path else ''
                lacks = {may: order_clis.lacks(cli, order_clis.row(cli, may.replace('new', 'write'), may == 'new'), text) for may in ('read', 'write', 'new')}
                why = 'absent' if not path else 'silent' if not text else 'old' if all(lacks.values()) else None
            except (OSError, ValueError):
                now, why, lacks = None, 'silent', {}
            self.clis[cli] = {'print': now, 'why': why, 'may': [may for may in lacks if not lacks[may]],
                              'lacks': sorted({one for all_ in lacks.values() for one in all_})}

    def known(self, wait=PATIENCE):
        with self.lock:
            if not (self.looking and self.looking.is_alive()):
                self.looking = threading.Thread(target=self._look, daemon=True)
                self.looking.start()
        self.looking.join(wait)
        none = {'why': 'reading', 'may': [], 'lacks': []}
        return {cli: {name: self.clis.get(cli, none)[name] for name in none} for cli in order_clis.CLIS}
