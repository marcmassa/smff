"""T48. Export the last main line with FEAT-015 and today's distribution.
Exercise both of them with an empty store and with their normal program.
"""
import json
from pathlib import Path
import runpy
import shutil

from program_support import BOOT, ROOT, digest, source_digest
import rs_probe

support = runpy.run_path(str(Path(__file__).with_name('test_rs_story.project.py')))
Project, read, spec, ID, NAME, SPEC, LIST, fixture = (
    support[k] for k in ('Project', 'read', 'spec', 'ID', 'NAME', 'SPEC', 'LIST', 'fixture'))
BEFORE = '540c83173ebda163fbc10a8812a23e66a878c24f'
GUIDES = ('docs/factory.md', 'docs/quality-checks.md')
# Faults that were corrected: `accept` with an older Python, `--quiet` with another awk, a message of Bash 3.2 about a group, and an
# order that took its permission from its record. And where the matrix names a suite that passed to bun.
CORRECTED = ('.agents/lib/checks/options.sh', '.agents/lib/update.py', '.agents/bootstrap.sh', '.agents/lib/bootstrap-program.sh',
             *('.agents/lib/{}.py'.format(name) for name in ('orders', 'order_clis', 'order_files', 'order_left', 'order_processes')), 'docs/orders.md',
             '.agents/schemas/capabilities.json', 'docs/compatibility.md',
             # FEAT-025: a merge of SMFF runs the suites of its zones. A project without tests/zones.txt sees nothing of it.
             '.agents/lib/verify.py', '.agents/lib/integrate.py', '.agents/lib/checks/result.sh')
SOURCE = '.agents/program/source'
INVENTORY = '.harness/installed.json'


def snapshot(root):
    return {p.relative_to(root).as_posix(): (p.stat().st_mode & 0o111, digest(p))
            for p in root.rglob('*') if p.is_file() and '.git' not in p.relative_to(root).parts}


class Today(Project):
    def export(self, old):
        if old:
            origin = self.root / 'before'
            self.git(self.root, 'clone', '-q', '--shared', '--local', '--no-checkout', ROOT, origin)
            self.git(origin, 'checkout', '-q', '--detach', BEFORE)
        else:
            origin = self.template('after')
        installed = self.root / ('original' if old else 'current')
        self.command(origin, BOOT, 'export', installed)
        self.assertEqual((installed / SOURCE).read_text(), source_digest(origin) + '\n')
        for guide in GUIDES:
            self.assertEqual((installed / guide).read_bytes(), (origin / guide).read_bytes())
        return origin, installed

    def compare_files(self, before, after):
        # The source request changes with rs/. Two shipped guides describe
        # the Rust drain and Cargo selectors. Verify their hashes separately.
        old, new = snapshot(before), snapshot(after)
        self.assertEqual(old.keys(), new.keys())
        self.assertEqual({name for name in old if old[name] != new[name]}, {SOURCE, INVENTORY, *GUIDES, *CORRECTED})
        docs = []
        for root in (before, after):
            record = read(root / INVENTORY)
            for name in (SOURCE, *GUIDES, *CORRECTED):
                self.assertEqual(record['files'][name].pop('sha256'), digest(root / name))
            docs.append(record)
        self.assertEqual(*docs)
        for name in rs_probe.UNIT:
            self.assertIn('.agents/lib/' + name + '.py', old)

    def exercise(self, source, present):
        self.begin(source.name + ('-built' if present else '-empty'))
        self.env['SMFF_PROGRAMS'] = str(self.store if present else self.base / 'empty')
        root = self.project
        shutil.copytree(source, root)
        fixture(root)
        spec(root)
        (root / 'sail.txt').write_text('wind\n')
        self.g('init', '-q', '-b', 'main')
        head = self.save('today')
        initial = snapshot(root)
        version = self.call(BOOT, 'program', '--version', code=0 if present else 2)
        if present:
            self.assertEqual(version.stdout, 'smff ' + (root / SOURCE).read_text())
            for name in ('verify', 'workflow-check', 'project-checks', 'on-edit', 'proof-run'):
                self.assertEqual(self.call(BOOT, 'program', name, code=2).stderr, f"smff does not serve '{name}'\n")
        else:
            self.assertIn('this version is not built here', version.stderr)
        answers = []

        def ask(*args, code=0):
            said = self.call(*args, code=code)
            def stable(text):
                return text.replace(str(self.base), '<dir>').replace(head[:12], '<head>')
            answers.append((args, said.returncode, stable(said.stdout), stable(said.stderr), read(root / LIST)))

        key = ['--feature-id', ID]
        ask(BOOT, 'version')
        ask(BOOT, 'spec-check', *key)
        ask(BOOT, 'spec-digest', SPEC)
        ask(BOOT, 'workflow-digest', '--spec-dir', SPEC)
        ask(BOOT, 'workflow-transition', *key, '--target', 'spec_ready')
        ask(BOOT, 'workflow-approve', *key, '--reviewer', 'Ada', '--evidence-ref', 'meeting')
        ask(BOOT, 'workflow-validate', *key, '--target', 'in_progress')
        ask(BOOT, 'workflow-transition', *key, '--target', 'in_progress')
        ask(BOOT, 'workflow-run-hook', *key, '--event', 'on_implementation_start')
        ask(BOOT, 'workflow-recover', *key, '--event', 'on_check_pass',
            '--authorized-by', 'Ada', '--evidence-ref', 'none', code=1)
        ask(BOOT, 'workflow-review', *key, '--decision', 'invalid', '--reviewer', 'Kim', '--evidence-ref', 'no', code=1)
        ask(BOOT, 'workflow-check')
        ask(BOOT, 'suggest-checks')
        ask(BOOT, 'on-edit', '--file', 'sail.txt', '--reply-json')
        ask(BOOT, 'phase-checks', '--feature-name', NAME)
        ask('./check.sh', '--no-color', '--full')
        ask(BOOT, 'verify', '--status', code=3)
        ask(BOOT, 'verify', '--queue')
        ask(BOOT, 'integrate', '--status')
        self.assertEqual([x['commit'] for x in read(self.place / 'queue.json')], [head])
        self.assertEqual(read(root / LIST)['features'][0]['status'], 'in_progress')
        self.assertEqual([line.split()[0] for line in self.calls() if ' ' in line],
                         ['edit', 'phase', 'delivery', 'full'])
        final = snapshot(root)
        self.assertEqual([p for p in initial if initial[p] != final.get(p)], [LIST])
        created = {p: (final[p][0], (root / p).read_bytes().replace(head.encode(), b'<head>'))
                   for p in final.keys() - initial.keys()}
        return answers, created

    def test_r1_today(self):
        old, new = self.export(True), self.export(False)
        self.compare_files(old[1], new[1])
        reference = None
        for origin, installed in (old, new):
            self.env['SMFF_PROGRAMS'] = str(self.store)
            support['kit'].install(self, installed, origin)
            for present in (False, True):
                with self.subTest(version=origin.name, built=present):
                    answer = self.exercise(installed, present)
                    if reference is None:
                        reference = answer
                    self.assertEqual(answer, reference)
