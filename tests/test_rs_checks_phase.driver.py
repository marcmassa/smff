"""Give both twins the same minimal checkout. The oracle is continuous.py as it is, with a planner that a file scripts."""
import json
import os
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / '.agents/lib'))
project = Path.cwd()


def prepare(way):
    manifest = project / '.agents/agentic.json'
    if not (project / '.agents/program/source').exists():
        (project / '.agents/program').mkdir(parents=True, exist_ok=True)
        (project / '.agents/program/source').write_text('a' * 64 + '\n')
        (project / 'rs/smff').mkdir(parents=True)
        (project / 'rs/smff/Cargo.toml').touch()
    schemas = project / '.agents/schemas'
    schemas.mkdir(exist_ok=True)
    for name in ('modules.json', 'versions.json'):
        shutil.copyfile(ROOT / '.agents/schemas' / name, schemas / name)
    if way == 'as-is':
        return
    data = json.loads(manifest.read_bytes())
    data.pop('check_plan', None)
    for check in data.setdefault('quality_checks', []):
        check['when'] = ['phase']
        if way == 'leftover':
            check.update(command=['sh', '-ec', './wait leftover; exec ./wait hang'], timeout_seconds=2)
    if way == 'scope':
        data['quality_checks'] = [dict(id='text', command=['true'], paths=['**/*.txt'], when=['phase'])]
    if way == 'hook-fail':
        data['hooks'][0]['event'] = 'on_phase_complete'
    manifest.write_text(json.dumps(data))


def scripted():
    """The planner of check_work.py in this process: its `main` writes, and its `run` reads, what the script tells."""
    import check_groups
    import check_plan
    import check_resources
    import check_work
    script = project / 'script.json'
    if not script.exists():
        return
    script = json.loads(script.read_bytes())

    class Item:
        def __init__(self, name, required):
            self.name, self.required = name, required

    def go(*_args, tell, **_options):
        for item in script['items']:
            one = Item(item['id'], item['required']) if 'id' in item else None
            tell(item['lines'], one, item.get('succeeded', True))
        return script['end'] is True

    def run(command, *_args, **_options):
        code = check_work.main(command[2:])
        if isinstance(script['end'], str):
            said = Path(command[-1])
            said.write_text(''.join(said.read_text().splitlines(True)[:-1]))
            code = 125
        return code if isinstance(script['end'], (bool, str)) else 128 + script['end']
    check_work.check_pace.run, check_resources.run = go, run
    check_resources.planned = lambda _root: check_groups.supervise
    check_plan.in_run = lambda _check, _stage: True
    names = [item['id'] for item in script['items'] if 'id' in item]
    check_work.declared = lambda _root: [dict(id=name) for name in names or ['none']]
    check_plan.names_of = lambda check: [check['id']]
    refused = os.environ.get('HARNESS_REFUSED')

    def validate(_checks):
        if refused:
            raise ValueError(refused)
    check_plan.validate = validate


def answered(args):
    """`next-phase` in this process: what it asks of continuous.phase, and what it prints of it."""
    import continuous
    given = dict(zip(args[::2], args[1::2]))
    findings, failed = [], []
    root, workdir = Path('.').resolve(), given.get('--workdir')
    passed = continuous.phase(root, given.get('--feature-name'), findings, workdir, failed, advise=False)
    step = dict(workdir=str(Path(workdir).resolve() if workdir else root), findings=findings, failed_checks=failed)
    print(json.dumps(step, indent=2, ensure_ascii=False))
    return 0 if passed else 2


def main(side, way, *args):
    prepare(way)
    if side != 'python':
        os.execv(side, [side, 'phase-checks', '--root', '.', *args])
    import continuous
    import optional
    optional.ROOT = project
    scripted()
    try:
        if '--json' in args:
            return answered([arg for arg in args if arg != '--json'])
        return continuous.main(['phase', '--root', '.', *args])
    except (ValueError, KeyError, TypeError, OSError) as error:
        print('[FAIL] continuous checks: {}'.format(error), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main(*sys.argv[1:]))
