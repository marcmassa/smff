"""Set up a project or a real clone. Only the small suite below may run inside the clone."""
import json
from pathlib import Path
import runpy
import subprocess as sp
from types import SimpleNamespace

from program_support import BOOT, ROOT, ProgramTest, script

HERE = Path(__file__).resolve()
kit = SimpleNamespace(**runpy.run_path(str(HERE.with_name('test_rs_story.switch.py'))))
LIST = 'feature_list.json'
ID = 'FEAT-801'
NAME = 'sailing'
SPEC = f'specs/{ID}-{NAME}'
PROOF = f'progress/proofs/{NAME}.json'
MANIFEST = '.agents/agentic.json'
RUNNER = 'tests/run-suites.sh'
SMALL = '''#!/bin/bash
set -eu
test -s sail.txt
echo "suite $(git rev-parse HEAD)" >> "$STORY_LOG"
echo '[PASS] small suite'
'''
HOOKS = ['on_spec_created', 'on_spec_approved', 'on_implementation_start', 'on_code_edit',
         'on_phase_complete', 'on_review_start', 'on_feature_done']
HOOK = '''#!/bin/bash
set -eu
echo "$HOOK_EVENT" >> "$STORY_LOG"
if [ "$HOOK_EVENT" = on_implementation_start ]; then
    ./.agents/bootstrap.sh spec-digest specs/"$FEATURE_ID-$FEATURE_NAME"
fi
if [ "$HOOK_EVENT" = on_review_start ]; then
    echo 'reviewer unavailable'
    exit 7
fi
'''
STAGES = ['edit', 'phase', 'delivery', 'full']


def read(path):
    return json.loads(path.read_bytes())


def fixture(root):
    manifest = read(root / MANIFEST)
    checks = []
    for stage in STAGES:
        run = 'echo "' + stage + ' $(git rev-parse HEAD)" >> "$STORY_LOG"; test -s sail.txt'
        if stage == 'delivery':
            run += ' && grep -qx wind sail.txt'
        checks.append(dict(id='sail-' + stage, command=['sh', '-ec', run], when=[stage], cache=False))
    manifest.update(quality_checks=checks, verification={'require_full_before_done': True},
                    hooks=[
                        dict(event=name, script='hooks/story.sh', on_failure='error') for name in HOOKS])
    (root / MANIFEST).write_text(json.dumps(manifest, indent=2) + '\n')
    script(root / 'hooks/story.sh', HOOK)
    (root / LIST).write_text(json.dumps(dict(features=[dict(id=ID, name=NAME, sdd=True, status='pending')])))
    (root / 'sail.txt').write_text('dock\n')


def spec(root):
    folder = root / SPEC
    folder.mkdir(parents=True)
    (folder / 'requirements.md').write_text('### R1 — Sail\nThe boat SHALL sail with wind.\n')
    (folder / 'design.md').write_text('# Design\nOne line in sail.txt.\n')
    (folder / 'tasks.md').write_text('## Phase 1\n- [ ] T1 — Rig the boat (R1)\n## Phase 2\n- [ ] T2 — Sail (R1)\n')


class Project(ProgramTest):
    def begin(self, name):
        self.base = self.root / name
        self.base.mkdir()
        self.project = self.base / 'boat'
        self.trace = self.base / 'calls'
        self.mark = self.base / 'python'
        self.place = self.base / 'verify'
        self.records = self.project / '.git/smff'
        self.env.update(HARNESS_VERIFY_DIR=str(self.place), STORY_LOG=str(self.trace),
                        GIT_AUTHOR_NAME='Example', GIT_AUTHOR_EMAIL='person@example.com',
                        GIT_COMMITTER_NAME='Example', GIT_COMMITTER_EMAIL='person@example.com',
                        GIT_AUTHOR_DATE='2026-01-01T10:00:00Z', GIT_COMMITTER_DATE='2026-01-01T10:00:00Z',
                        GIT_ALLOW_PROTOCOL='file', LC_ALL='C')

    def make(self, mode, clone, installation=False):
        self.begin(mode + ('-clone' if clone else ''))
        self.installation = installation
        self.clone = clone
        self.mode = mode
        self.checked_by_rust = mode in ('rust', 'python-first')
        root = self.project
        if clone:
            # Git objects are borrowed read-only. Refs, hooks, worktrees and the index are private.
            self.git(self.base, 'clone', '-q', '--local', '--shared', '--single-branch', ROOT, root)
            self.g('checkout', '-qB', 'main')
            # A checkout that is on main would leave its published main here, and the main line of the story would be another.
            for name in self.g('remote').split():
                self.g('remote', 'remove', name)
            script(root / RUNNER, SMALL)
            distribution = root
        else:
            distribution = self.template(mode + '-source')
        if mode == 'rust':
            kit.switch(distribution)
            kit.poison(self, distribution, self.mark)
        elif self.checked_by_rust:
            # Mixed runs retain the Python dispatcher. Both languages enter by
            # bootstrap.sh. The inner check.sh is fixed for the life of each repo.
            kit.switch_checks(distribution)
        if not clone:
            self.command(distribution, BOOT, 'export', root)
            self.g('init', '-q', '-b', 'main')
        if mode != 'python':
            self.source = kit.install(self, root)
        if mode == 'rust':
            missing = self.command(root, BOOT, 'on-edit', '--file', 'sail.txt', '--reply-json',
                                   SMFF_PROGRAMS=str(self.base / 'absent'))
            self.assertEqual(missing.stdout, '{}\n')
            self.assertIn('No program was run', missing.stderr)
            self.command(root, BOOT, 'on-edit', '--file', 'sail.txt', code=1,
                         SMFF_PROGRAMS=str(self.base / 'absent'))
            for name in kit.rs_probe.UNIT:
                self.assertIn(str(self.mark), (root / kit.LIB / (name + '.py')).read_text())
        fixture(root)
        if installation:
            ignored = sorted('/' + p.name for p in root.iterdir() if p.name not in ('.git', '.gitignore', 'sail.txt'))
            (root / '.gitignore').write_text('\n'.join(ignored) + '\n')
            for path in ('.agents/bootstrap.sh', '.harness/installed.json', 'check.sh', LIST, PROOF, SPEC):
                self.g('check-ignore', '-q', path)
        self.save('pending')
        if clone:
            self.assertEqual(self.g('show', 'HEAD:' + RUNNER), SMALL.strip())
        else:
            self.assertFalse((root / RUNNER).exists())
        self.untouched()

    def untouched(self):
        if self.mark.exists():
            self.fail('A gate still ran in Python: ' + self.mark.read_text())

    def g(self, *args):
        return self.git(self.project, *args)

    def save(self, label):
        self.g('add', '-A')
        self.g('commit', '-qm', label)
        return self.g('rev-parse', 'HEAD')

    def save_records(self, label):
        if self.installation:
            # Approvals, spec and review remain local. No empty commits.
            self.assertEqual(self.g('status', '--porcelain'), '')
        else:
            self.save(label)

    def call(self, *args, code=0, stdin=''):
        p = sp.run(args, cwd=self.project, env=self.env, input=stdin, text=True, capture_output=True, timeout=25)
        self.untouched()
        self.assertEqual(p.returncode, code, (args, p.stdout, p.stderr))
        return p

    def calls(self):
        return self.trace.read_text().splitlines() if self.trace.exists() else []

    def events(self):
        return [json.loads(line) for line in (self.records / 'activity.jsonl').read_text().splitlines()]
