"""Order records and details from the same reader as the Python panel. Never dispatch an action."""
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, sys.argv[1])
import git_state
import order_record
import order_shown
from panel_files import LIST
from panel_orders import TAIL

# Match the other JSON reads of the panel, including if a file grows after stat.
order_record.LARGEST = LIST


class Directories:
    """Only direct children. A link named like an order must not expose another folder."""
    def __init__(self, path):
        self.path = path
        self.skipped = 0

    def iterdir(self):
        with os.scandir(self.path) as entries:
            for one in entries:
                if not order_record.NAME.fullmatch(one.name) or not one.is_dir(follow_symlinks=False):
                    continue
                folder = Path(one.path)
                try:
                    size = (folder / 'order.json').lstat().st_size
                except FileNotFoundError:
                    continue
                if size > LIST:
                    self.skipped += 1
                    continue
                yield folder


def read(common, number=None):
    place = order_record.place(common)
    directories = Directories(place)
    orders = order_shown.orders_in(directories, git_state.repository(None, common))
    if number is None:
        skipped = directories.skipped
        noun = 'file' if skipped == 1 else 'files'
        problem = f'Skipped {skipped} order.json {noun} larger than {LIST} bytes' if skipped else None
        return orders, problem
    for one in orders:
        if one['id'] == number:
            folder = place / one['id']
            if folder.is_symlink():
                break
            return dict(one, text=order_shown.asked(folder, one['new']),
                        reply=order_shown.read(folder, 'answer.md') if one['answer'] else None,
                        output=order_shown.read(folder, 'output', TAIL) if one['state'] not in ('running', 'pass') else None)


print(json.dumps(read(Path(sys.argv[2]), *sys.argv[3:])))
