"""One ledger lookup. Never turn a failed lookup into a standing approval."""
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, sys.argv[1])
import order_left
from panel_files import inside, load
from workflow import find_feature

common, folder, number = Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4]
roots = [os.path.realpath(folder)]
entry = find_feature(load(folder / order_left.LIST, roots), number)
inside(folder / order_left.MANIFEST, roots)
inside(folder / 'progress/work' / (entry['name'] + '.json'), roots)
print(json.dumps(order_left.left(common, folder, entry)))
