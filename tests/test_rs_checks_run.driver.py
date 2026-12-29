"""Prepare the same minimal checkout for both drivers and run the original Python functions."""
import json
import os
from pathlib import Path
import resource
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / '.agents/lib'))
root = Path.cwd()


def setup():
    (root / 'rs/smff').mkdir(parents=True, exist_ok=True)
    (root / 'rs/smff/Cargo.toml').touch()
    (root / '.agents/program').mkdir(parents=True, exist_ok=True)
    (root / '.agents/program/source').write_text('a' * 64 + '\n')
    (root / '.agents/schemas').mkdir(exist_ok=True)
    pace = dict(purpose='selection', paths=['.agents/lib/affected.py'], commands=[], settings=[])
    (root / '.agents/schemas/modules.json').write_text(json.dumps(dict(format_version=1, modules=dict(pace=pace))))


def main(side, *args):
    if args[0] == 'trace':
        # Git can refresh its index more than once. Compare whether the project's filter ran.
        status = subprocess.run([sys.executable, '-B', __file__, side, *args[1:]], timeout=8).returncode
        trace = root.parent / 'ran'
        data = trace.read_bytes()
        assert data and not data.replace(b'ran', b''), data
        trace.write_bytes(b'ran')
        return status
    if side == 'rss':
        done = subprocess.run(args, timeout=10, capture_output=True)
        assert done.returncode == 1, (done.returncode, done.stderr)
        peak = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
        sys.stdout.buffer.write(done.stdout)
        print(peak if sys.platform == 'darwin' else peak * 1024)
        return 0
    if args[0] == 'seed':
        setup()
        args = args[1:]
        place = root / '.agents/agentic.json'
        if 'quality_checks' not in json.loads(place.read_bytes()):
            place.write_text(json.dumps(dict(quality_checks=[dict(id='text', command=['true'], paths=['*.txt'])])))
        if 'leftover' in args:
            manifest = json.loads(place.read_bytes())
            # Both supervisors sample once a second. Leave a full poll before the deadline.
            manifest['quality_checks'][0].update(command=['sh', '-ec', './wait leftover; exec ./wait hang'],
                                                 timeout_seconds=2)
            place.write_text(json.dumps(manifest))
    if side != 'python':
        os.execv(side, [side, *args])

    import check_inputs
    import check_run
    import optional
    import quality
    if args[0] == 'inputs':
        check = json.loads(args[1])
        files = quality.project_files(root)
        base = check_inputs.base_of(root, check)
        old = json.loads(args[2]) if len(args) > 2 else base
        for item in (files, check_inputs.input_digest(root, check, files), base, check_inputs.changed_since(root, check, old)):
            print(json.dumps(item))
        return 0

    optional.ROOT = root
    checks = [check_run.one_part(c) for c in quality.manifest(root)['quality_checks']]
    seen = set()
    for check in checks:
        if check['id'] in seen:
            raise ValueError('check identifiers must be nonempty and unique: ' + check['id'])
        seen.add(check['id'])
    cache = quality.load_cache(root)
    passed = True
    for check in checks:
        files = quality.project_files(root) if check.get('paths') else []
        digest = quality.input_digest(root, check, files)
        prepared = check_run.prepare(check, root, cache, digest, quiet_pass='quiet' in args, whole='full' in args,
                                     extra={'EXTRA': 'planner'}, reuse='fresh' not in args)
        if isinstance(prepared, check_run.Ready):
            if 'argv' in args:
                print(json.dumps(prepared.command))
            ran = check_run.execute(prepared, root)
            result = check_run.finish(prepared, ran, cache, 'quiet' in args, 31, 'logs' if 'logs' in args else None,
                                      timed='timed' in args)
        else:
            result = prepared
        print(str(result.passed).lower(), str(result.succeeded).lower())
        for line in result.lines:
            print(line)
        if 'full' in args and not result.succeeded:
            check_run.forget(cache, check['id'])
        passed &= result.passed
    if 'dry' not in args:
        quality.save_cache(root, cache)
    return int(not passed)


if __name__ == '__main__':
    try:
        sys.exit(main(*sys.argv[1:]))
    except ValueError as error:
        print(error, file=sys.stderr)
        sys.exit(2)
