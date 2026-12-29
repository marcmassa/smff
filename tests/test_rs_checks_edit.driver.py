"""Give both twins the same checkout, with the checks of the project at each edit. The oracle is continuous.py as it is."""
import json
import os
from pathlib import Path
import runpy
import sys

phase = runpy.run_path(str(Path(__file__).with_name('test_rs_checks_phase.driver.py')))
project = phase['project']


def main(side, way, *args):
    edits = way in ('edit', 'leftover')
    phase['prepare']('phase' if way == 'edit' else way)
    if edits:
        manifest = project / '.agents/agentic.json'
        data = json.loads(manifest.read_bytes())
        for check in data['quality_checks']:
            check['when'] = ['edit']
        manifest.write_text(json.dumps(data))
    if side != 'python':
        os.execv(side, [side, 'on-edit', '--root', '.', *args])
    import continuous
    try:
        return continuous.main(['on-edit', '--root', '.', *args])
    except (ValueError, KeyError, TypeError, OSError) as error:
        print('[FAIL] continuous checks: {}'.format(error), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main(*sys.argv[1:]))
