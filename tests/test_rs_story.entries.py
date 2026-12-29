"""FEAT-025 still has callers outside the gate table. Count actual marks, including failed imports."""
import re
import subprocess as sp

from program_support import BOOT


# Exercise the read paths. For orders, help alone loads the implementation
# and can never send anything to an agent. Never serve a panel or apply init.
def probes(test, key, spec):
    args = {
        'brief': [], 'order': ['--help'], 'panel': ['--look', test.project],
        'create': ['--look', test.project], 'init': ['--plan'],
        'review-copy': [*key, '--to', test.base / 'review'],
        'phase-brief': [*key, '--phase', '2'], 'review-brief': key,
        'spec-digest': [spec], 'spec-check': key, 'next-phase': [*key, '--json'],
        'trace': key, 'archive-log': ['progress/current.md'],
        'program': ['--version'], 'on-agent': ['--hook-input'], 'on-edit': ['--file', 'sail.txt'],
        'phase-checks': ['--feature-name', 'sailing'], 'workflow-check': [],
        'verify': ['--status'], 'integrate': ['--status'], 'emit': ['probe', '--log-only'],
        'digest': ['--all', '--check'], 'export': [test.base / 'export'],
        'report': ['progress/current.md'], 'pilot-validate': ['missing.json'],
        'inventory-adopt': [test.base / 'missing'], 'remove-steering': [],
    }
    for name in '''version capabilities approvals suggest-checks changes on-run-end
                   detect --detect --list-adapters --list-orphans --list-examples
                   profile --list-steering --list-hooks --help -h help --check prune --all'''.split():
        args[name] = []
    # Enter the argument readers of maintenance commands without making changes.
    for name in '''update-plan update-apply update-restore update-keep update-accept update-adopt
                   update-remove release-readiness clean add-agent remove-examples add-steering
                   add-hook remove-hook'''.split():
        args[name] = ['--help']
    return args


def survey(test, key, spec):
    todo = probes(test, key, spec)
    # A new command also needs a safe invocation here. Cover both dispatch
    # tables, using workflow-check for workflow-* and omitting the catch-all.
    body = (test.project / BOOT).read_text()
    early = body.split('case "${1:-}" in', 1)[1].split('\nesac', 1)[0]
    late = body.rsplit('case "${1:-help}" in', 1)[1]
    groups = re.findall(r'^    ([-\w*|]+)\)', early + '\n' + late, re.M)
    entries = [name for group in groups for name in group.split('|') if name != '*']
    test.assertCountEqual(entries, ['workflow-*' if name == 'workflow-check' else name for name in todo])
    found = {}
    for name, args in todo.items():
        ran = sp.run([BOOT, name, *args], cwd=test.project, env=test.env, input='', text=True,
                     capture_output=True, timeout=15)
        if test.mark.exists():
            found[name] = (ran.returncode, test.mark.read_text().splitlines())
            test.mark.unlink()
        elif name in ('spec-check', 'phase-brief', 'next-phase', 'review-brief', 'phase-checks', 'workflow-check'):
            test.assertEqual(ran.returncode, 0, (name, ran.stdout, ran.stderr))
    test.assertEqual(found, {
        'brief': (93, ['proofs']),
        'order': (93, ['workflow']),
        'panel': (93, ['workflow']),
        'create': (93, ['workflow']),
        'init': (93, ['quality']),
        'review-copy': (93, ['quality']),
    })
