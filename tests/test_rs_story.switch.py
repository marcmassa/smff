"""FEAT-025 rehearsal. Change callers in the disposable distribution, before export or commit.
No alternate launcher, flags in the shell, monkeypatches or PATH interceptors.
"""
import functools
from pathlib import Path
import shutil
import subprocess as sp
import sys

import rs_probe
from factory_support import TARGET
from program_support import BOOT, ROOT, digest, script, source_digest

LIB = Path('.agents/lib')
SECTIONS = LIB / 'checks'
SOURCE = '.agents/program/source'


def replace(root, name, old, new):
    path = root / name
    body = path.read_text()
    if body.count(old) != 1:
        raise AssertionError((name, old))
    path.write_text(body.replace(old, new))


# check.sh sets pipefail. A failed check must revoke even when the launcher
# disappears between begin and end. Only in that case lose unrelated passes too.
REVOKE = '''    if [[ $1 == end && ${3:-0} != 0 ]]; then
        local common
        if common=$(git -C "$ROOT_DIR" rev-parse --path-format=absolute --git-common-dir) &&
                [[ $common == /* && ! -L "$common/smff" ]]; then
            rm -f -- "$common/smff/checks.json"
        fi
    fi
'''


def switch_checks(root):
    # check-turn takes cwd and the command verbatim. proof-run takes the root AFTER the action.
    launch = '"$ROOT_DIR/.agents/bootstrap.sh" program '
    replace(root, 'check.sh', 'python3 "$ROOT_DIR/.agents/lib/check_resources.py"', launch + 'check-turn')
    args = ' "$1" "$ROOT_DIR" "${@:2}" 2>&1 | tail -n 1'
    replace(root, SECTIONS / 'options.sh',
            'proof() { python3 "$ROOT_DIR/.agents/lib/proof_runs.py"' + args + ' || true; }',
            'proof() {\n    ' + launch + 'proof-run' + args + ' && return 0\n' + REVOKE + '    return 0\n}')
    replace(root, SECTIONS / 'options.sh', 'proof_runs.py did not say', 'proof-run did not say')
    replace(root, SECTIONS / 'project.sh', 'python3 "$ROOT_DIR/.agents/lib/quality.py"', launch + 'project-checks')
    replace(root, SECTIONS / 'workflow.sh', 'python3 "$ROOT_DIR/.agents/lib/workflow_cli.py" --root "$ROOT_DIR" check',
            launch + 'workflow-check --root "$ROOT_DIR"')


# Run the hook before even the Python version check. A refusal of the launcher
# exits the subshell. A successful exec already wrote the one and only reply.
EDIT = '''    on-edit)
        for word in "${@:2}"; do
            if [ "$word" = --reply-json ]; then
                (run_program on-edit --root "$ROOT_DIR" "${@:2}") || echo '{}'
                exit 0
            fi
        done
        # A launcher error exits here. Successful exec replaces this trap.
        trap 'exit 1' EXIT
        run_program on-edit --root "$ROOT_DIR" "${@:2}"
        ;;
'''

# Preserve the worktree and the named failures for next-phase. A launcher refusal
# also exits 2, without a JSON answer. It must not hand out the next phase.
NEXT = '''        import json
        import subprocess
        args = [root / '.agents/bootstrap.sh', 'phase-checks', '--json', '--feature-name', feature['name']]
        if workdir:
            args += ['--workdir', workdir]
        reply = subprocess.run(args, stdout=subprocess.PIPE)
        if reply.returncode not in (0, 2):
            raise ValueError('phase-checks failed')
        answer = json.loads(reply.stdout)
        findings, failed = answer['findings'], answer['failed_checks']
        if answer['workdir'] != step['workdir']:
            raise ValueError('wrong worktree for phase-checks')
        if reply.returncode:'''


def switch(root):
    switch_checks(root)
    replace(root, BOOT, '    program) run_program', EDIT + '    program) run_program')
    replace(root, BOOT, 'python3 "$BOOTSTRAP_LIB/workflow_cli.py" --root "$ROOT_DIR" digest',
            'run_program spec-digest --root "$ROOT_DIR"')
    replace(root, BOOT, '''    on-edit|phase-checks|suggest-checks)
        case "$1" in on-edit) action=on-edit ;; phase-checks) action=phase ;; *) action=suggest ;; esac
        shift
        python3 "$BOOTSTRAP_LIB/continuous.py" "$action" --root "$ROOT_DIR" "$@"''',
            '''    phase-checks|suggest-checks)
        run_program "$1" --root "$ROOT_DIR" "${@:2}"''')
    replace(root, BOOT, 'python3 "$BOOTSTRAP_LIB/$module.py"', 'run_program "$module"')
    replace(root, BOOT, '''        operation="${1#workflow-}"
        shift
        python3 "$BOOTSTRAP_LIB/workflow_cli.py" --root "$ROOT_DIR" "$operation" "$@"''',
            '''        operation="$1"
        [ "$operation" != workflow-digest ] || operation=spec-digest
        run_program "$operation" --root "$ROOT_DIR" "${@:2}"''')
    # spec-check and next-phase share the brief reader. Only brief's to_finish needs proofs.
    replace(root, LIB / 'session_brief.py', '\nimport proofs\n', '\n')
    replace(root, LIB / 'session_brief.py', '    said = proofs.to_finish', '    import proofs\n    said = proofs.to_finish')
    replace(root, LIB / 'build_loop.py', '''        import continuous
        findings, failed = [], []
        if not continuous.phase(root, feature.get('name'), findings, workdir, failed, advise=False):''', NEXT)


def poison(test, root, mark):
    # The absolute destination travels in the blob, even into a detached
    # process with a clean environment or a different cwd, HOME and Git dir.
    test.assertEqual(len(rs_probe.UNIT), 22)
    for name in rs_probe.UNIT:
        path = root / LIB / (name + '.py')
        test.assertTrue(path.is_file(), path)
        script(path, f'''#!/usr/bin/env python3
with open({str(mark)!r}, 'a') as trace:
    trace.write({name!r} + '\\n')
raise SystemExit(93)
''')
    for args in (['python3', 'verify.py'], ['python3', '-c', 'import workflow'], ['./quality.py']):
        test.command(root / LIB, *args, code=93)
    test.assertEqual(mark.read_text().splitlines(), ['verify', 'workflow', 'quality'])
    mark.unlink()


@functools.cache
def binary(origin=None):
    """Like test_rs_gates, with the actual digest of the candidate, no extra example."""
    work, settings = rs_probe._workspace()
    env = settings.copy()
    rs = work / ('unswitched' if origin is None else origin.name) / 'rs'
    shutil.copytree((origin or ROOT) / 'rs', rs, ignore=shutil.ignore_patterns('target', '.DS_Store'))
    if sys.platform == 'darwin':
        env['SDKROOT'] = sp.check_output(['/usr/bin/xcrun', '--show-sdk-path'], text=True, stderr=sp.PIPE).strip()
    env.update(CARGO_PROFILE_DEV_DEBUG='0', SMFF_SOURCE=source_digest(origin or ROOT))
    flags = ['--features', 'unswitched'] if origin is None else []
    rs_probe.invoke(rs, 'cargo', 'build', '--offline', '--locked', '-j2', '-p', 'smff', *flags,
                    '--bin', 'smff', env=env, timeout=50)
    return rs / 'target/debug/smff', env['SMFF_SOURCE']


def install(test, project, origin=None):
    exe, source = binary(origin)
    test.store.mkdir(mode=0o700, parents=True, exist_ok=True)
    name = digest(exe)
    shutil.copy2(exe, test.store / name)
    (test.store / f'{source}.{TARGET}').write_text(f'{source}\n{TARGET}\n{name}\n')
    if (project / 'rs/inputs').exists():
        test.assertEqual(source_digest(project), source)
        (project / SOURCE).write_text(source + '\n')
    test.assertEqual((project / SOURCE).read_text(), source + '\n')
    test.assertEqual(test.command(project, BOOT, 'program', '--version').stdout, f'smff {source}\n')
    return source
