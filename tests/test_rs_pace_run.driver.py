"""Install identical module markers on both sides, then run the ordinary project or phase entry."""
import json
import os
from pathlib import Path
import sys

repo = Path(__file__).resolve().parents[1]
root = Path.cwd()
side, stage, *args = sys.argv[1:]
manifest = root / '.agents/agentic.json'
data = json.loads(manifest.read_bytes())
data['check_plan'] = dict(enabled=True)
if stage.endswith('scope'):
    data['quality_checks'] = [dict(id='text', command=['true'], paths=['*.txt'])]
if stage.startswith('phase'):
    for check in data['quality_checks']:
        check['when'] = ['phase']
manifest.write_text(json.dumps(data))
catalogue = root / '.agents/schemas/modules.json'
catalogue.parent.mkdir(exist_ok=True)
catalogue.write_bytes((repo / '.agents/schemas/modules.json').read_bytes())
for name in json.loads(catalogue.read_bytes())['modules']['pace']['paths']:
    (root / name).parent.mkdir(parents=True, exist_ok=True)
    (root / name).touch()
for name, data in [('.agents/program/source', 'a'*64+'\n'), ('rs/smff/Cargo.toml', '')]:
    (root / name).parent.mkdir(parents=True, exist_ok=True)
    (root / name).write_text(data)
args = ['--root', '.', *args]
if side == 'python':
    lib = repo / '.agents/lib'
    cmd = [lib / 'continuous.py', 'phase'] if stage.startswith('phase') else [lib / 'quality.py']
    os.execv(sys.executable, [sys.executable, '-B', *cmd, *args])
os.execv(side, [side, 'phase-checks' if stage.startswith('phase') else 'project-checks', *args])
