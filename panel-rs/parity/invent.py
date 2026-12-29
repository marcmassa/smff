"""Invented projects for the benchmark and the comparison of the two panels: a history, branches, worktrees, features with
their specs, a log, verifications and reports. The same seed gives the same project, but for the times of the log, which end now.
Nothing here is taken from a real project."""
import hashlib
import json
import os
from pathlib import Path
import random
import subprocess
import time

DAY = 24 * 3600
WHO = 'Somebody <somebody@example.invalid>'
WORDS = 'store read order price basket mail login search report image queue cache route theme ledger badge'.split()


def git(folder, *args, data=None):
    env = {key: value for key, value in os.environ.items() if not key.startswith('GIT_')}
    env.update(GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_NOSYSTEM='1')
    done = subprocess.run(['git', '-C', str(folder), *map(str, args)], input=data, env=env, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, check=False)
    if done.returncode:
        raise RuntimeError(done.stderr.decode('utf-8', 'replace'))
    return done.stdout.decode('utf-8', 'surrogateescape').strip()


class Import:
    """A history for `git fast-import`."""

    def __init__(self, now):
        self.said, self.marks, self.at = [], 0, now

    def commit(self, branch, text, files, at, parent=None, merge=None):
        self.marks += 1
        text = text.encode()
        head = 'commit refs/heads/{}\nmark :{}\ncommitter {} {} +0000\ndata {}\n'.format(branch, self.marks, WHO, int(at), len(text))
        self.said.append(head.encode() + text + b'\n')
        if parent:
            self.said.append('from :{}\n'.format(parent).encode())
        if merge:
            self.said.append('merge :{}\n'.format(merge).encode())
        for name, content in files.items():
            content = content.encode()
            self.said.append('M 100644 inline {}\ndata {}\n'.format(name, len(content)).encode() + content + b'\n')
        return self.marks


def _iso(at):
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(at))


def _spec(rng, number, done):
    tasks, requirements = ['# Tasks', ''], ['# Requirements', '']
    for phase in range(1, 4):
        tasks += ['## Phase {} — Part {}'.format(phase, phase), '']
        tasks += ['- [{}] **T{}** — Do it _(R{})_'.format('x' if done else rng.choice(' x'), phase * 10 + one, one) for one in range(1, 5)]
        tasks.append('')
    tasks += ['## Closure', '', '- [{}] **T99** — Run ./check.sh'.format('x' if done else ' ')]
    for one in range(1, 7):
        requirements += ['### R{} — Thing {}'.format(one, one), '- It SHALL do it.', '']
    log = '# Log\n\n' + ''.join('- R{} → `test_r{}_reads`\n'.format(one, one) for one in range(1, rng.randint(2, 7)))
    base = 'specs/F-{0}-{1}{0}/'.format(number, WORDS[number % len(WORDS)])
    return {base + 'tasks.md': '\n'.join(tasks) + '\n', base + 'requirements.md': '\n'.join(requirements) + '\n',
            base + 'design.md': '# Design\n\nText.\n', 'progress/impl_{}{}.md'.format(WORDS[number % len(WORDS)], number): log}


def project(folder, seed=1, merges=60, files=300, worktrees=3, log=1500, now=None):
    """Makes a project at `folder`, and gives it."""
    folder, rng, now = Path(folder), random.Random(seed), int(now or time.time())
    folder.mkdir(parents=True)
    git(folder, 'init', '-q', '-b', 'main')
    at, features, story = now - 60 * DAY, [], Import(now)
    first = {'.agents/agentic.json': json.dumps({'version': 1, 'target_clis': ['claude-code', 'codex', 'cursor']}),
             '.gitignore': '*.log\nbuild/\n', 'README.md': 'An invented project.\n'}
    first.update({'src/part{}/file{}.txt'.format(number % 17, number): 'text {}\n'.format(rng.random()) * 20 for number in range(files)})
    main = story.commit('main', 'start', first, at)
    step = 58 * DAY // max(merges, 1)
    for number in range(1, merges + 1):
        at += step
        name = '{}{}'.format(WORDS[number % len(WORDS)], number)
        feature = {'id': 'F-{}'.format(number), 'name': name, 'title': 'The {} of {}'.format(name, seed), 'status': 'done', 'sdd': number % 5 != 0}
        if feature['sdd']:
            feature['spec_approval'] = {'spec_digest': hashlib.sha256('{}{}'.format(seed, number).encode()).hexdigest(), 'reviewer': 'owner',
                                        'evidence_ref': 'said on {}'.format(time.strftime('%Y-%m-%d', time.gmtime(at)))}
        fix = number % 7 == 0
        branch = 'fix/{}'.format(name) if fix else 'feat/{}'.format(name)
        if not fix:
            features.append(feature)
        side = story.commit('side', 'feat: begin F-{}'.format(number), {'src/new{}.txt'.format(number): 'x\n'}, at - step * 0.8, main)
        tree = {'feature_list.json': json.dumps({'features': features}, indent=2)}
        tree.update({} if fix else _spec(rng, number, True))
        side = story.commit('side', 'feat: the review of F-{} asks for more\n\nMore text.'.format(number), tree, at - step * 0.3, side)
        main = story.commit('main', "Merge branch '{}'".format(branch), {**tree, 'src/new{}.txt'.format(number): 'x\n'}, at, main, side)
    git(folder, 'fast-import', '--quiet', data=b''.join(story.said))
    git(folder, 'branch', '-D', 'side')
    states = ['in_progress', 'spec_ready', 'blocked', 'pending']
    for number in range(merges + 1, merges + 7):
        name = '{}{}'.format(WORDS[number % len(WORDS)], number)
        features.append({'id': 'F-{}'.format(number), 'name': name, 'title': 'Next {}'.format(name), 'status': states[number % 4]})
        for path, text in _spec(rng, number, False).items():
            (folder / path).parent.mkdir(parents=True, exist_ok=True)
            (folder / path).write_text(text)
    git(folder, 'reset', '-q', '--hard', 'main')
    (folder / 'feature_list.json').write_text(json.dumps({'features': features}, indent=2))
    for number in range(worktrees):
        feature = features[-1 - number]
        git(folder, 'worktree', 'add', '-q', '-b', 'feat/' + feature['name'], folder.parent / '{}-{}'.format(folder.name, number))
    (folder / 'loose.txt').write_text('not committed')
    _log(folder, rng, features, log, now)
    return folder


def _log(folder, rng, features, lines, now):
    home = folder / '.git/smff'
    (home / 'reports').mkdir(parents=True)
    told, tests, at = [], [], now - 13 * DAY
    step = 13 * DAY / max(lines, 1)

    def say(event, to=told, **more):
        to.append(json.dumps(dict({'v': 1, 'at': _iso(at), 'event': event, 'feature': None, 'agent': 'claude-code', 'worktree': folder.name}, **more)))
    for number in range(lines // 6):
        feature, session = rng.choice(features)['id'], hashlib.sha256('{}'.format(number // 4).encode()).hexdigest()[:12]
        agent = hashlib.sha256('a{}'.format(number).encode()).hexdigest()[:12]
        say('turn started', session=session)
        at += step
        say('phase checked', feature=feature, phase=1 + number % 4, phases=4, result=rng.choice(['build', 'checks_failed', 'done']), failed_checks=[])
        at += step
        say('agent started', session=session, id=agent, type=rng.choice(['builder', 'reviewer', 'explorer']))
        at += step
        commit = hashlib.sha1(str(number).encode()).hexdigest()
        say('verification finished', run=str(number), commit=commit, result=rng.choice(['pass', 'pass', 'fail']), seconds=rng.randint(30, 900))
        say('tests finished', tests, suite=rng.choice(['unit', 'web']), tree=commit, tests=120, failed=number % 3, skipped=1, seconds=rng.random() * 90,
            slowest=[['test_{}'.format(one), round(rng.random() * 9, 3)] for one in range(10)], failures=['test_{}'.format(one) for one in range(number % 3)])
        at += 2 * step
        say('agent finished', session=session, id=agent, type='builder')
        say('turn finished', session=session)
        at += step
    (home / 'activity.jsonl').write_text('\n'.join(told) + '\n')
    (home / 'tests.jsonl').write_text('\n'.join(tests) + '\n')
    for number in range(4):
        (home / 'reports' / '{}-report-{}.md'.format((now - number * DAY) * 1000, number)).write_text(
            '---\ntitle: Report {}\nby: codex\nask: Go on?\n---\n# Done\n\n- One\n'.format(number))


def many(folder, count, **more):
    """`count` projects of different sizes, as those of a person are."""
    sizes = [(120, 900, 6), (40, 300, 3), (60, 500, 4), (15, 120, 1), (25, 200, 2)]
    found = []
    for number in range(count):
        merges, files, trees = sizes[number % len(sizes)]
        found.append(project(Path(folder) / 'project-{}'.format(number), seed=number + 1, merges=merges, files=files, worktrees=trees, **more))
    return found
