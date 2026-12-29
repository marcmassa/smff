"""Use only the build checkout's fleet reader. No renderer, project import or action."""
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, sys.argv[1])
import inventory
import optional
from panel_files import visible, why


def generated(root, render):
    # Even edits outside inventory (for example to CLI settings) invalidate
    # a previous render. Only metadata of the known output places is needed.
    record = render.render_record.load(root, quiet=True)
    names = {render.RECORD}
    for cli, places in render.render_record.PLACES.items():
        names.update(places)
        names.update(record.get(cli, {}))
        names.update(render._in_places(root, cli))
    marks = []
    for path in sorted(names):
        try:
            st = os.lstat(root / path)
        except (FileNotFoundError, NotADirectoryError):
            marks.append((path, None))
        else:
            marks.append((path, [st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns]))
    return marks


def read(root, release, names):
    found = {}
    try:
        update = optional.gate('fleet', 'update')
        body = update.plan_update(root, release, render=False, modules=names)
        record = inventory.load(root)
        conflicts = record.get('conflicts')
        found.update(body=body, known=list(record['files']) + (conflicts if isinstance(conflicts, list) else []))
        render = optional.gate('fleet', 'update_render')
        found['generated'] = generated(root, render)
        clis = render.rendered(root, quiet=True)
        found['clis'] = clis
        found['notes'] = update.notes(root, release, dict(body, render={'clis': clis}))
    except Exception as error:
        found['error'] = visible(why(error, 2000))
    return found


print(json.dumps(read(Path(sys.argv[2]), Path(sys.argv[3]), json.loads(sys.argv[4]))))
