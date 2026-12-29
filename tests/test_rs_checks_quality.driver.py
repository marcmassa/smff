"""Add the same minimal checkout to both twins. Run the unmodified quality.py as the oracle."""
import json
import os
from pathlib import Path
import runpy
import sys

project = Path.cwd()
side, *args = sys.argv[1:]
manifest = project / '.agents/agentic.json'
if not (project / '.agents/program/source').exists():
    (project / '.agents/program').mkdir(parents=True, exist_ok=True)
    (project / '.agents/program/source').write_text('a' * 64 + '\n')
    (project / 'rs/smff').mkdir(parents=True)
    (project / 'rs/smff/Cargo.toml').touch()
catalogue = project / '.agents/schemas/modules.json'
catalogue.parent.mkdir(exist_ok=True)
catalogue.write_bytes((Path(__file__).resolve().parents[1] / '.agents/schemas/modules.json').read_bytes())
catalogue.with_name("versions.json").write_bytes((Path(__file__).resolve().parents[1] / ".agents/schemas/versions.json").read_bytes())
if args and args[0] in ('scope', 'single', 'leftover'):
    data = json.loads(manifest.read_bytes())
    if args[0] == 'scope':
        data['quality_checks'] = [dict(id='text', command=['true'], paths=['**/*.txt'])]
    elif args[0] == 'single':
        data.pop('check_plan')
        data['quality_checks'][1]['command'] = ['sh', '-ec', 'echo "$0" > ran', '{part}/{parts}']
    else:
        data['quality_checks'][0].update(command=['sh', '-ec', './wait leftover; exec ./wait hang'], timeout_seconds=2)
    manifest.write_text(json.dumps(data))
    args.pop(0)
if side != 'python':
    os.execv(side, [side, 'project-checks', '--root', '.', *args])

lib = Path(__file__).resolve().parents[1] / '.agents/lib'
sys.path.insert(0, str(lib))
import optional
optional.ROOT = project
sys.argv = [str(lib / 'quality.py'), '--root', '.', *args]
runpy.run_path(sys.argv[0], run_name='__main__')
