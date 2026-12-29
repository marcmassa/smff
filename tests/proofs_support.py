"""Invented repositories for the proofs of a feature (.agents/lib/proof_code.py, proof_runs.py): each test makes its own."""
import contextlib
import io
import json
import os
import shutil
import sys

from m1_support import ROOT, RepositoryTest

LIBRARY = ROOT / '.agents/lib'
sys.path.insert(0, str(LIBRARY))

import proof_code  # noqa: E402
import proof_places  # noqa: E402
import proof_runs  # noqa: E402
import workflow_cli  # noqa: E402

KEPT = ('options', 'project', 'result')  # the sections of check.sh that say, run and end; the others look at the adapters and the like
SPEC = 'specs/F-1-total/'


class ProofTest(RepositoryTest):
    library = LIBRARY

    def setUp(self):
        super().setUp()
        self.root = self.root.resolve()
        self.shop = self.root / 'shop'
        self.shop.mkdir()
        self.env.update({'GIT_{}_{}'.format(who, what): 't@example.invalid' for who in ('AUTHOR', 'COMMITTER') for what in ('NAME', 'EMAIL')},
                        TMPDIR=str(self.root), PYTHONDONTWRITEBYTECODE='1')

    def git(self, *args, cwd=None, ok=True, **env):
        return self.command('git', *args, cwd=cwd or self.shop, ok=ok, env=dict(self.env, **env)).stdout.strip()

    def write(self, name, text, cwd=None):
        path = (cwd or self.shop) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text) if isinstance(text, bytes) else path.write_text(text, encoding='utf-8')

    def commit(self, message='work', cwd=None, **files):
        """Commit everything, with these files written first: `a_txt='x'` is a.txt."""
        for name, text in files.items():
            self.write(name if '.' in name else name.replace('_', '.'), text, cwd)
        self.git('add', '-A', cwd=cwd)
        self.git('commit', '-q', '--allow-empty', '-m', message, cwd=cwd)
        return self.git('rev-parse', 'HEAD', cwd=cwd)

    def settings(self, **manifest):
        (self.shop / '.agents').mkdir(exist_ok=True)
        self.save_manifest(self.shop, manifest)


def numbered(**lines):
    """A file of twenty lines, with some of them changed: `l3='x'` is the third."""
    return ''.join('{}\n'.format(lines.get('l{}'.format(number), 'line {}'.format(number))) for number in range(1, 21))


class WorkTest(ProofTest):
    """A repository with a main line and the work of a feature, `total`, in the branch `feat/total`: two commits, the last one in `self.seen`."""
    MAIN = 'main'

    def setUp(self):
        super().setUp()
        self.git('init', '-q', '-b', self.MAIN)
        self.first = self.commit('start', a_txt=numbered(), b_txt=numbered(), **{'progress/current_md': 'none\n'})
        self.on('feat/total', new=True)
        self.commit('the first part', a_txt=numbered(l3='ours'))
        self.seen = self.commit('the second part', b_txt=numbered(l3='ours'), n_txt='new\n')
        self.on(self.MAIN)

    def on(self, branch, new=False, at=()):
        self.git('checkout', '-q', *(['-b'] if new else []), branch, *at)

    def tip(self, name='HEAD'):
        return self.git('rev-parse', name)

    def moved(self, **files):
        """Somebody else commits in the main line: by default another line of a file of the work, and a file of their own."""
        self.on(self.MAIN)
        return self.commit('a colleague', **(files or {'a_txt': numbered(l17='theirs'), 'c_txt': 'theirs\n'}))

    def merged(self, *options, branch='feat/total'):
        self.on(self.MAIN)
        self.git('merge', '-q', '--no-edit', *(options or ('--no-ff',)), branch)
        return self.tip()


class FeatureTest(WorkTest):
    """The same repository with two features to start: F-1 `total`, whose work is already in `feat/total`, and F-2 `other`; F-3 `small` has no
    spec. Git does not see the records, so a change of branch leaves them as they are."""
    TEXTS = {'requirements': '### R1\nIt SHALL add.\n', 'design': '# Design\n', 'tasks': '- [x] **T1** — Add _(R1)_\n'}

    def setUp(self):
        for name in ('HARNESS_MAIN_BRANCH', 'SMFF_ORDER'):
            os.environ.pop(name, None)
        super().setUp()
        with (self.shop / '.git/info/exclude').open('a') as exclude:
            exclude.write('/feature_list.json\n/progress/\n/specs/\n/.agents/\n/.harness/\n')
        self.features()

    def features(self, folder=None):
        """The records of the project, in its folder or in that of another one."""
        features = [{'id': 'F-1', 'name': 'total', 'status': 'spec_ready'}, {'id': 'F-2', 'name': 'other', 'status': 'spec_ready'},
                    {'id': 'F-3', 'name': 'small', 'status': 'pending', 'sdd': False}]
        self.write('feature_list.json', json.dumps({'features': features}), folder)
        for feature in features[:2]:
            for name, text in self.TEXTS.items():
                self.write('specs/{id}-{name}/{0}.md'.format(name, **feature), text, folder)

    def say(self, command, *options, code=0, root=None):
        """What a command of the workflow prints: its result, or why it refuses, in which case no record changes."""
        root = root or self.shop
        before, out, err = self.records(root), io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            done = workflow_cli.main(['--root', str(root), command, *map(str, options)])
        self.assertEqual(done, code, out.getvalue() + err.getvalue())
        if not code:
            return json.loads(out.getvalue())
        self.assertEqual(self.records(root), before, 'a refusal changes nothing')
        return err.getvalue()

    def records(self, root=None):
        root = root or self.shop
        return {str(path): path.read_text() for path in [root / 'feature_list.json', *(root / 'progress/proofs').glob('*')]}

    def approve(self, feature='F-1', **options):
        return self.say('approve', '--feature-id', feature, '--reviewer', 'Ana', '--evidence-ref', 'chat', **options)

    def move(self, target, feature='F-1', *options, **more):
        return self.say('transition', '--feature-id', feature, '--target', target, *options, **more)

    def begin(self, feature='F-1', **more):
        self.approve(feature, **more)
        return self.move('in_progress', feature, **more)

    def review(self, *options, decision='approved', feature='F-1', **more):
        return self.say('review', '--feature-id', feature, '--decision', decision, '--reviewer', 'Eva', '--evidence-ref', 'chat', *options, **more)

    def feature(self, number='F-1'):
        return next(one for one in read(self.shop / 'feature_list.json')['features'] if one['id'] == number)

    def change(self, number='F-1', **changes):
        """By hand, in feature_list.json; None takes a field away."""
        data = read(self.shop / 'feature_list.json')
        for one in data['features']:
            if one['id'] == number:
                one.update(changes)
                for name in [name for name, value in changes.items() if value is None]:
                    del one[name]
        self.write('feature_list.json', json.dumps(data))

    def proof(self, name='total'):
        return read(self.shop / 'progress/proofs/{}.json'.format(name))


class CheckTest(ProofTest):
    """A project with the real check.sh and one check of its own, which runs what the variable BUILD says."""

    def project(self, folder=None):
        folder = folder or self.shop
        folder.mkdir(exist_ok=True)
        shutil.copy(str(ROOT / 'check.sh'), str(folder))
        for name in ('lib', 'schemas'):
            shutil.copytree(str(ROOT / '.agents' / name), str(folder / '.agents' / name), ignore=shutil.ignore_patterns('__pycache__'))
        for path in (folder / '.agents/lib/checks').iterdir():
            if path.stem not in KEPT:
                path.write_text('true\n')
        self.save_manifest(folder, {'quality_checks': [{'id': 'build', 'command': ['sh', '-c', 'eval "$BUILD"']}]})
        self.write('.gitignore', '.harness/\n__pycache__/\n', folder)
        self.write('a.txt', 'one\n', folder)
        return folder

    def start(self):
        self.project()
        self.git('init', '-q', '-b', 'main')
        return self.commit('start')

    def check(self, *options, build='true', cwd=None, code=0):
        """The warnings of a run of check.sh, which ends with that code."""
        done = self.command('./check.sh', *options, cwd=cwd or self.shop, env=dict(self.env, BUILD=build), ok=False)
        self.said = done.stdout + done.stderr
        self.assertEqual(done.returncode, code, self.said)
        return [line.strip() for line in self.said.splitlines() if '[WARN]' in line]

    def passed(self, commit='HEAD', cwd=None):
        """What is kept of the code of a commit; of what is there, with None."""
        folder = cwd or self.shop
        return proof_runs.runs(folder).get(proof_code.code(folder, commit))


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))
