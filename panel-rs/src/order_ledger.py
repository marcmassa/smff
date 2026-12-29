"""One approval snapshot for the candidates of all worktrees of one project."""
from collections import Counter
from functools import lru_cache
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, sys.argv[1])
import order_left
from panel_files import ENTRIES, LIST, inside, load
from workflow import feature_identity, validate_feature_list


@lru_cache(None)
def features(folder):
    roots = [os.path.realpath(folder)]
    entries = validate_feature_list(load(folder / order_left.LIST, roots))['features']
    counts = Counter(item['id'] for item in entries if isinstance(item.get('id'), str))
    inside(folder / order_left.MANIFEST, roots)
    return roots, {item['id']: item for item in entries[:ENTRIES]
                   if isinstance(item.get('id'), str) and counts[item['id']] == 1}


def moved(folder, number):
    roots, entries = features(folder)
    entry = entries[number]
    feature_identity(entry)
    inside(folder / 'progress/work' / (entry['name'] + '.json'), roots)
    return order_left.left(common, folder, entry) == 'moved'


common = Path(sys.argv[2])
orders = order_left.order_record.place(common)
# Reuse the panel's decision rules. The caches live only for this one request.
order_left._read = lru_cache(1)(order_left._read)
order_left._runs = lru_cache(None)(order_left._runs)
order_left._read(orders)
order_left.order_record.LARGEST = LIST
print(json.dumps([moved(Path(folder), number) for folder, number in json.load(sys.stdin)]))
