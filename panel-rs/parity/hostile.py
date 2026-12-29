"""Projects that no panel likes: broken, odd and hostile. Each one is a function of an empty folder and a seed; the comment of each says
what is wrong. What a project would run, if a panel let it, leaves a file in RAN."""
import json
import os
from pathlib import Path
import random
import subprocess

import invent
from invent import git

RAN = 'ran'
NOON = 1766318400
MANIFEST = '.agents/agentic.json'
ODD = ['', ' ', 'ñandú', 'x' * 400, 'a\nb', '\u202eabc', '\ud83d\ude00', '\U0001f600 done', '<b>&"\'</b>', 'F-1', 'f-1', '٣', 'ß', 'İ', 'a\u0301', '\x00',
       '\x7f', '\x1b[31m', '../../etc', '/etc/passwd', '-rf', 'None', '0', '\u2028', '\ufeff', '\U0010f000', 'e\u0301\u200d']
VALUES = [None, True, False, 0, 1, -1, 1.5, 1e400, 10 ** 20, 10 ** 400, [], {}, [1], {'a': 1}, float('nan'), *ODD]


def write(folder, name, text):
    path = Path(folder) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text if isinstance(text, bytes) else text.encode('utf-8', 'surrogatepass'))
    return path


def manifest(folder, **more):
    write(folder, MANIFEST, json.dumps(dict({'version': 1, 'target_clis': ['claude-code', 'codex']}, **more)))


def features(folder, *items, **more):
    write(folder, 'feature_list.json', json.dumps(dict({'features': list(items)}, **more)))


def feature(number, name, status='pending', **more):
    return dict({'id': 'F-{}'.format(number), 'name': name, 'title': name.title(), 'status': status}, **more)


def start(folder, text='start', at=NOON):
    git(folder, 'init', '-q', '-b', 'main')
    commit(folder, text, at)


def commit(folder, text, at=NOON, *more):
    git(folder, 'add', '-A')
    env = {'GIT_AUTHOR_DATE': '{} +0000'.format(at), 'GIT_COMMITTER_DATE': '{} +0000'.format(at), 'GIT_CONFIG_GLOBAL': '/dev/null',
           'GIT_CONFIG_NOSYSTEM': '1'}
    subprocess.run(['git', '-C', str(folder), '-c', 'user.name=a', '-c', 'user.email=a@b.c', 'commit', '-q', '--allow-empty', '--cleanup=verbatim',
                    '-F', '-', *more], input=text.encode('utf-8', 'surrogatepass'), env=dict(os.environ, **env), check=True, stdout=subprocess.DEVNULL)


def log(folder, *lines):
    said = b''.join((line if isinstance(line, bytes) else json.dumps(line).encode()) + b'\n' for line in lines)
    write(folder, '.git/smff/activity.jsonl' if (Path(folder) / '.git').is_dir() else '.harness/activity.jsonl', said)


def line(event, at=NOON, **more):
    return dict({'v': 1, 'at': invent._iso(at), 'event': event, 'agent': 'claude-code'}, **more)


def nothing(folder, _):
    """An empty folder."""


def no_git(folder, _):
    manifest(folder)
    features(folder, feature(1, 'one', 'in_progress'))
    log(folder, line('spec started', feature='F-1'))


def not_json(folder, _):
    write(folder, MANIFEST, '{"version": 1,')
    write(folder, 'feature_list.json', b'\xff\xfe{')
    start(folder)


def odd_list(folder, seed):
    """Every kind of value in the place of each field of a feature."""
    rng = random.Random(seed)
    manifest(folder, target_clis=[*VALUES, 'cursor'], activity={'enabled': 1})
    fields = ('id', 'name', 'title', 'status', 'type', 'sdd', 'blocked_from', 'spec_approval')
    items = [{field: rng.choice(VALUES) for field in fields if rng.random() < .8} for _ in range(120)]
    items += [dict(feature(one, 'odd-{}'.format(one)), **{rng.choice(fields): rng.choice(VALUES)}) for one in range(60)]
    items += [feature(200 + one, 'said', status, blocked_from=rng.choice(['in_progress', 'pending', 'x']), spec_approval={
        'reviewer': rng.choice(ODD), 'evidence_ref': 'chat 20{}-0{}-1{} x'.format(rng.randrange(10, 40), rng.randrange(10), rng.randrange(10)),
        'spec_digest': rng.choice(['a' * 64, 'A' * 64, 'a', 1])}) for one, status in enumerate(['blocked', 'done', 'spec_ready', 'in_progress'] * 6)]
    items += [1, None, 'x', []]
    features(folder, *items)
    start(folder)


def lists(text):
    def made(folder, _):
        manifest(folder)
        write(folder, 'feature_list.json', text)
        start(folder)
    return made


def fifo(name):
    """A pipe in the place of a file: whoever opens it waits for ever."""
    def made(folder, _):
        manifest(folder)
        features(folder, feature(1, 'one', 'in_progress'))
        write(folder, 'specs/F-1-one/tasks.md', '- [x] T1 a\n')
        write(folder, 'progress/keep.md', '')
        start(folder)
        path = Path(folder) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.is_file():
            path.unlink()
        os.mkfifo(str(path))
    return made


def linked(name, to):
    """A link that leaves the project."""
    def made(folder, _):
        manifest(folder)
        features(folder, feature(1, 'one', 'in_progress'))
        write(folder, 'progress/keep.md', '')
        start(folder)
        outside = Path(str(folder) + '-outside')
        write(outside, 'text.md', '---\ntitle: secret\n---\n- [ ] T1 secret\n')
        write(outside, 'list.json', json.dumps({'features': [feature(9, 'secret')]}))
        path = Path(folder) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.is_file():
            path.unlink()
        path.symlink_to(outside / to)
    return made


def runs(folder, _):
    """Everything in the settings of git that names a program, the hooks, and an attribute that filters."""
    manifest(folder)
    features(folder, feature(1, 'one', 'in_progress'))
    write(folder, 'a.txt', 'a\n')
    start(folder)
    program = write(folder, '.git/program', '#!/bin/sh\ntouch "{}"\ncat\n'.format(Path(folder).parent / RAN))
    program.chmod(0o755)
    for name in ('core.fsmonitor', 'core.pager', 'core.editor', 'core.sshCommand', 'core.askPass', 'diff.external', 'credential.helper',
                 'gpg.program', 'pager.log', 'pager.status', 'interactive.diffFilter', 'log.showSignature'):
        git(folder, 'config', name, 'true' if name.startswith('log') else str(program))
    git(folder, 'config', 'core.hooksPath', str(program.parent))
    git(folder, 'config', 'alias.status', '!' + str(program))
    for name in ('post-index-change', 'reference-transaction', 'pre-commit', 'post-checkout', 'fsmonitor-watchman'):
        for place in ('.git/hooks/', '.git/'):
            write(folder, place + name, program.read_text()).chmod(0o755)
    write(folder, 'b.txt', 'b\n')


def repositories(kind):
    """The states of a repository that are not the usual ones."""
    def made(folder, _):
        manifest(folder)
        features(folder, feature(1, 'one', 'in_progress'), feature(2, 'two', 'done'))
        if kind == 'empty':
            return git(folder, 'init', '-q', '-b', 'main')
        start(folder)
        if kind == 'detached':
            commit(folder, 'F-1 more')
            return git(folder, 'checkout', '-q', '--detach', 'HEAD~1')
        if kind == 'master':
            return git(folder, 'branch', '-m', 'main', 'master')
        if kind == 'trunk':
            return git(folder, 'branch', '-m', 'main', 'trunk')
        if kind == 'names':
            for name in ('feat/one', 'fix/two', 'SPEC/x', 'ünï/F-1', 'a' * 200, 'f-1', 'x/F-1-and-F-2', 'emoji-😀', 'heads/main', 'origin/main'):
                git(folder, 'branch', name)
            return git(folder, 'tag', 'main')
        if kind == 'trees':
            for name, branch in (('there', 'feat/one'), ('gone', 'feat/two'), ('odd \u202e\nname', 'odd')):
                git(folder, 'worktree', 'add', '-q', '-b', branch, Path(str(folder) + '-' + name))
            features(Path(str(folder) + '-there'), feature(1, 'one', 'done'), feature(3, 'new'))
            subprocess.run(['rm', '-r', str(folder) + '-gone'], check=True)
            return write(Path(str(folder) + '-there'), 'new/in/file.txt', 'x')
        if kind == 'broken':
            return write(folder, '.git/HEAD', 'nonsense\n')
        if kind == 'packed':
            git(folder, 'branch', 'feat/one')
            return git(folder, 'pack-refs', '--all')
        if kind == 'nested':
            inner = Path(folder) / 'inner'
            manifest(inner)
            features(inner, feature(1, 'inner'))
            return None
        raise ValueError(kind)
    return made


def messages(folder, seed):
    """Merges and commits with every form of text, and clocks that go back."""
    rng = random.Random(seed)
    manifest(folder)
    features(folder, *[feature(one, 'name-{}'.format(one), rng.choice(['done', 'in_progress', 'pending', 'blocked'])) for one in range(1, 9)])
    start(folder, 'F-1 start\n\nbody F-2')
    texts = ["Merge branch 'feat/name-{0}'", "Merge pull request #{0} from me/feat/name-{0}\n\nF-{0}", 'Merged in fix/F-{0} (pull request #{0})',
             "Merge remote-tracking branch 'origin/spec/name-{0}'", 'nothing', "Merge branches 'a' and 'b'", 'Revisión F-{0} ñ\x1b[1m', '\n\n  F-{0}  \n',
             "Merge branch 'HOTFIX/x-{0}' into main", 'review of f-{0} and F-{0}1']
    for number in range(40):
        at = NOON + number * 3600 - rng.choice([0, 0, 0, 90000])
        git(folder, 'checkout', '-q', '-b', 'side-{}'.format(number))
        for _ in range(rng.randrange(1, 3)):
            commit(folder, rng.choice(texts).format(rng.randrange(1, 9)), at)
        git(folder, 'checkout', '-q', 'main')
        if rng.random() < .8:
            tree = git(folder, 'rev-parse', 'main^{tree}').strip()
            text = rng.choice(texts).format(rng.randrange(1, 9))
            env = dict(os.environ, GIT_AUTHOR_NAME='a', GIT_AUTHOR_EMAIL='a', GIT_COMMITTER_NAME='a', GIT_COMMITTER_EMAIL='a',
                       GIT_AUTHOR_DATE='{} +0100'.format(at), GIT_COMMITTER_DATE='{} +0100'.format(at))
            made = subprocess.run(['git', '-C', str(folder), 'commit-tree', tree, '-p', 'main', '-p', 'side-{}'.format(number)], input=text.encode(),
                                  env=env, check=True, stdout=subprocess.PIPE).stdout.decode().strip()
            git(folder, 'reset', '-q', '--hard', made)
        if rng.random() < .5:
            git(folder, 'branch', '-q', '-D', 'side-{}'.format(number))


KINDS = {'nothing': nothing, 'no-git': no_git, 'not-json': not_json, 'odd-list': odd_list, 'runs': runs, 'messages': messages,
         'list-is-a-list': lists('[]'), 'list-bom': lists(b'\xef\xbb\xbf{"features": []}'), 'list-utf16': lists('{"features": [{"id": "F-1"}]}'.encode('utf-16')),
         'list-deep': lists('{"features": ' + '[' * 300 + ']' * 300 + '}'), 'list-dup': lists('{"features": 1, "features": [{"id": "F-1", "id": "F-2"}]}'),
         'list-large': lists(' ' * 8000001 + '{}'), 'list-nan': lists('{"features": [{"id": NaN, "name": "a"}, {"id": -Infinity, "name": "\\ud800"}]}'),
         'list-many': lists(json.dumps({'features': [{'id': 'F-{}'.format(one)} for one in range(5003)]})),
         **{'fifo-' + str(one): fifo(name) for one, name in enumerate((
             'feature_list.json', MANIFEST, '.git/smff/activity.jsonl', 'specs/F-1-one/requirements.md', 'progress/impl_one.md',
             '.git/smff/reports/1766318400123-a.md', '.claude/settings.json', '.harness/installed.json'))},
         **{'link-' + str(one): linked(name, to) for one, (name, to) in enumerate((
             ('feature_list.json', 'list.json'), (MANIFEST, 'list.json'), ('specs/F-1-one/tasks.md', 'text.md'), ('specs/F-1-one', ''),
             ('progress/impl_one.md', 'text.md'), ('.git/smff', ''), ('.git/smff/reports', ''), ('.git/smff/reports/1766318400123-a.md', 'text.md')))},
         **{'git-' + kind: repositories(kind) for kind in ('empty', 'detached', 'master', 'trunk', 'names', 'trees', 'broken', 'packed', 'nested')}}
