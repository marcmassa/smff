"""Projects whose texts and logs are made at random from the pieces that a panel looks for: the same seed makes the same project."""
import json
import random

from hostile import NOON, ODD, VALUES, feature, features, line, log, manifest, start, write
from invent import git

PIECES = ['- [x] ', '- [ ] ', '* [X]', '1. [ ]', '[]', '> ', '**', '__', 'T1', 'T12.3', 'T', ' — ', ': ', '-', '# ', '## ', '####### ', 'Phase 2 — ', 'Closure', 'Cierre',
          'closures', 'run ', 'ejecuta ', './check.sh', '. ', '; ', 'traceability', 'workflow-transition', 'R1', 'R2', 'R99', 'R1–R3', 'R1-R300', 'R2, R3', ' | ',
          'test_a', 'tests/b', 'latest_', 'ReadTests', 'a.test.ts', 'x::y', '\n', '\n', '\n', '\n  ', '\t', '\r\n', '\r', '\x0b', '\x0c', '\x85', '\u2028',
          'ñ', '٣', 'R٣', 'ſ', '\u212a', '\u00a0', '→', '\x00', '\u200b', '\u202e', 'word', ' ']
KINDS = ['spec started', 'spec checked', 'approval recorded', 'review started', 'feature transitioned', 'phase checked', 'work stopped',
         'review recorded', 'session started', 'session finished', 'turn started', 'turn finished', 'agent started', 'agent finished',
         'checks finished', 'tests finished', 'faults finished', 'verification started', 'verification finished', 'merge finished', 'unknown one']
STATES = ['pending', 'spec_ready', 'in_progress', 'blocked', 'done', 'odd']


def text(rng, pieces):
    return ''.join(rng.choice(PIECES) for _ in range(pieces))


def fields(rng, commits):
    """Fields that some event has, each one often right and sometimes not."""
    some = {'feature': ['F-1', 'F-2', 'one', 'F-2-two', 'F-9', 'same'], 'session': ['s1', 's2', 's3'], 'id': ['a1', 'a2', 's2'], 'type': ['builder', 'reviewer'],
            'from': STATES, 'to': STATES, 'phase': [1, 2], 'phases': [3], 'result': ['build', 'checks_failed', 'done', 'approve', 'changes', 'pass', 'fail',
                                                                                'merged', 'refused', 'unknown'],
            'failed_checks': [['a', 'b'], []], 'reason': ['person', 'budget'], 'round': [1, 2], 'majors': [0, 1], 'minors': [3], 'seconds': [1, 2.5, 0.1, 100.25],
            'passed': [5], 'failed': [0, 1, 2], 'suite': ['unit', 'all', 'ñ'], 'tree': [commits[0], None, 'a' * 40], 'tests': [10, 11], 'skipped': [0, 1],
            'slowest': [[['t1', 1.5], ['t2', 1]], [['t3', 0.001]]], 'failures': [[], ['t1'], ['t1', 't2']], 'caught': [3, 0], 'missed': [0, 1],
            'run': ['r1', 'r2', 'r3'], 'commit': commits, 'pid': [1, 999999], 'since': ['2025-12-21T12:00:00Z'], 'worktree': ['x', 'project'],
            'agent': ['claude-code', 'codex', 'verify', 'cursor']}
    return {name: rng.choice(VALUES) if rng.random() < .03 else rng.choice(values) for name, values in some.items() if rng.random() < .85}


def lines(rng, commits, count, now):
    at, found = now - count * 700, []
    for _ in range(count):
        at += rng.choice([0, 1, 60, 600, 1500, -30])
        said = dict(line(rng.choice(KINDS), at), **fields(rng, commits))
        if rng.random() < .05:
            said[rng.choice(['v', 'at', 'event'])] = rng.choice([*VALUES, '2025-12-21', '2025-12-21T12:00:00+02:30', '20251221T120000Z', 2])
        found.append(json.dumps(said).encode() if rng.random() < .97 else rng.choice([b'', b'{', b'\xff', b'[]', b'null', b'{"v": 1}', b'x' * 70000]))
    return found


def project(folder, seed, now):
    rng = random.Random(seed)
    manifest(folder, target_clis=rng.choice([['claude-code'], ['codex', 'gemini-cli'], [], 'x']))
    write(folder, 'a.txt', 'a')
    features(folder, *[feature(one, name, rng.choice(STATES), sdd=rng.random() < .8) for one, name in enumerate(('zero', 'one', 'two', 'same', 'same'))],
             feature(5, 'five', 'in_progress', spec_approval={'reviewer': 'me', 'evidence_ref': 'chat 2025-12-20'}))
    for name in ('specs/F-1-one', '.kiro/specs/F-2-two', 'specs/five', 'specs/nobody', 'specs/templates'):
        write(folder, name + '/tasks.md', text(rng, 400))
        write(folder, name + '/requirements.md', text(rng, 200))
        write(folder, name + '/design.md', b'\xff' + text(rng, 60).encode())
    for name in ('one', 'two', 'five'):
        write(folder, 'progress/impl_{}.md'.format(name), text(rng, 500))
    start(folder, at=now - 90000)
    commits = [git(folder, 'rev-parse', 'HEAD').strip(), 'b' * 40]
    git(folder, 'branch', 'feat/one')
    log(folder, *lines(rng, commits, 400, now))
    heads = ['---\ntitle: {}\nby: x\nfeature: F-1\nask: {}\n---\n'.format(rng.choice(ODD), 'long ' * 600), '---\nother: x\n---\n', '', '---\nby: only']
    for number in range(8):
        write(folder, '.git/smff/reports/{}-report-{}.md'.format((now - number * 1000) * 1000 + 7, number), rng.choice(heads) + text(rng, 300))
    for name in ('x.md', '1766318400123-UP.md', '1766318400123-.md', '٣٣٣٣٣٣٣٣٣٣٣٣٣-a.md'):
        write(folder, '.git/smff/reports/' + name, 'x')
    write(folder, '.git/smff/reports/1766318400999-large.md', 'x' * 600000)
    hooks = {'hooks': {event: [{'hooks': [{'command': rng.choice(['x on-agent', 'x'])}]}] for event in (
        'SessionStart', 'SessionEnd', 'SubagentStart', 'SubagentStop', 'UserPromptSubmit', 'Stop', 'StopFailure', 'Interrupt') if rng.random() < .9}}
    write(folder, '.claude/settings.json', json.dumps(hooks))
    write(folder, '.codex/hooks.json', json.dumps(dict(hooks, description=rng.choice(['x', 'AUTOGENERATED FROM .agents/agentic.json']))))
    if rng.random() < .7:
        write(folder, '.agents/lib/agent_events.py', '')
    return folder
