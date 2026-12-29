"""A project with the real SMFF, to run what `changes` prints for its next steps as a person copies it."""
import json
import re
import shutil

from proofs_support import KEPT
from test_changes_support import FEATURES, ROOT, SavingTest

PROOF = 'progress/proofs/total.json'


class StepsTest(SavingTest):
    """The commands are those of the real SMFF, in a project whose only check of its own is that `broken` is not there."""

    def setUp(self):
        super().setUp()
        self.git('worktree', 'remove', '--force', str(self.work))
        self.git('branch', '-q', '-D', 'feat/total')
        self.env.update(HOME=str(self.home), TMPDIR=str(self.tmp), PYTHONDONTWRITEBYTECODE='1')
        shutil.copy(ROOT / 'check.sh', self.shop)
        for name in ('bootstrap.sh', 'lib', 'schemas'):
            to = self.shop / '.agents' / name
            if (ROOT / '.agents' / name).is_dir():
                shutil.copytree(ROOT / '.agents' / name, to, ignore=shutil.ignore_patterns('__pycache__'))
            else:
                to.parent.mkdir(exist_ok=True)
                shutil.copy(ROOT / '.agents' / name, to)
        for path in (self.shop / '.agents/lib/checks').iterdir():
            if path.stem not in KEPT:
                path.write_text('true\n')
        modules = json.loads((ROOT / '.agents/schemas/modules.json').read_text())['modules']
        for name in modules['factory']['paths'] + modules['team']['paths']:
            if not name.endswith('/') and not (self.shop / name).exists():
                self.write(name, (ROOT / name).read_bytes())
        self.settings()
        self.write('.gitignore', '.harness/\n__pycache__/\n.env\nbuild/\nprogress/work/.workflow.lock\n')
        self.write('feature_list.json', json.dumps(FEATURES))
        self.write(PROOF, json.dumps({'format_version': 1, 'feature_id': 'F-1', 'since': self.first}))
        self.save('SMFF')

    def settings(self, **more):
        self.write('.agents/agentic.json', json.dumps(dict({'quality_checks': [{'id': 'own', 'command': ['sh', '-c', '! test -e broken']}]}, **more)))

    def command_of(self, said, word):
        """The one line of a command that has a word, as a person copies it, with what only they know."""
        found = [line[2:] for line in said.splitlines() if line.startswith('  ') and word in line]
        self.assertEqual(len(found), 1, said)
        for name, text in {'<who>': 'Eva', '<where they said it>': 'chat', '<why>': 'small', '<role>': 'human-reviewer', '<what>': 'records', '<message>': 'Sums'}.items():
            found[0] = found[0].replace(name, text)
        return found[0]

    def do(self, said, word, cwd=None, ok=True, text=None):
        """Runs it in a folder that is not of the project, unless it is one for the folder where it was asked."""
        command = self.command_of(said, word)
        place = self.write('message.txt', text or 'work\n', cwd or self.root)
        self.addCleanup(place.unlink, missing_ok=True)
        done = self.command('sh', '-c', command, cwd=cwd or self.root, ok=False)
        place.unlink()
        self.assertEqual(done.returncode == 0, ok, command + '\n' + done.stdout + done.stderr)
        return done.stdout + done.stderr

    def saves(self, name='total', root=None):
        """With the program in the place of the launcher, which is not built in this project."""
        said = self.changes(name, '--diff', root=root)
        self.keep(re.search(r'--save=(\w+)', said)[1], name=name, root=root)

    def lets_in(self, said, commit, line='main'):
        self.assertIn(f'integrate {commit} --into=main --message=', said)
        self.assertIn('[PASS] main moved to', self.do(said, ' integrate '))
        self.assertEqual(self.commit(line + '^2'), commit)
        self.assertEqual(self.git('log', '-1', '--format=%s', line).strip(), "Merge branch feat/total")
