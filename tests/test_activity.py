"""The activity log (.agents/lib/activity.py) as the commands write it: a line for each event, with only its fields,
in one place for each repository; what a verification and a merge leave in it; and its public format."""
from datetime import datetime
import http.server
import io
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile
import threading
import time
from unittest import main, mock

from m1_support import ROOT, RepositoryTest
from test_modules import ExportTest
from test_telemetry import Collector, TASKS

import activity  # noqa: E402
import events  # noqa: E402
import git_state  # noqa: E402
import integrate  # noqa: E402
import verify  # noqa: E402

LOG, TESTS = '.git/smff/activity.jsonl', '.git/smff/tests.jsonl'
MOMENT = r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ'
VARIABLE = {'at': MOMENT, 'since': MOMENT, 'run': r'[0-9a-f]{12}', 'pid': r'\d+', 'seconds': r'\d+(\.\d+)?'}
RESULT = ('section() { :; }; ROOT_DIR="$PWD"; EXIT_CODE=1; quality_mode=all; FRESH=; HARNESS_CHECK_LOG=check.log\n'
          '. .agents/lib/checks/result.sh')
# What check.sh tells while it runs in a verification tree, and its result.
CHECK = '''#!/bin/sh
for event in "checks finished" "tests finished" "spec checked"; do
  python3 {}/.agents/lib/emit.py "$event" --root . --log suite=core --log tests=3 --log result=pass
done
! grep -q broken src/*.txt
'''.format(ROOT)


def lines(path):
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()] if path.exists() else []


class CommandTests(ExportTest):
    """The commands of a real project that is a git repository, with telemetry on."""

    def setUp(self):
        super().setUp()
        self.server = http.server.HTTPServer(('127.0.0.1', 0), Collector)
        self.server.received, self.server.raw = [], []
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.project = self.copy('project')
        self.env = {key: value for key, value in self.env.items()
                    if not key.startswith(('CODEX_', 'HARNESS_', 'POSTHOG_')) and key not in ('CLAUDECODE', 'GEMINI_CLI')}
        self.env.update(HARNESS_TELEMETRY_SYNC='1', POSTHOG_API_KEY='phc_test', HARNESS_AGENT='tester',
                        HARNESS_VERIFY_DIR=str(self.root.resolve() / 'place'), GIT_CONFIG_GLOBAL='/dev/null',
                        **{'GIT_{}_{}'.format(who, what): 't@example.invalid'
                           for who in ('AUTHOR', 'COMMITTER') for what in ('NAME', 'EMAIL')})
        manifest = json.loads((self.project / '.agents/agentic.json').read_text())
        self.save_manifest(self.project, dict(manifest, telemetry={'posthog': {
            'host': 'http://127.0.0.1:{}'.format(self.server.server_address[1])}}))
        self.write('feature_list.json', json.dumps({'features': [
            {'id': 'F-1', 'name': 'sample', 'title': 'Sample', 'status': 'spec_ready', 'sdd': True}]}))
        self.write('specs/F-1-sample/requirements.md', '### R1 — Rule\nThe tool SHALL work.\n')
        self.write('specs/F-1-sample/design.md', '# Design\n')
        self.write('specs/F-1-sample/tasks.md', TASKS)
        self.write('src/a.txt', 'a\n')
        self.write('check.sh', CHECK)
        self.write('check.log', '[PASS] a\n[PASS] b\n[FAIL] c\n')
        self.git('init', '-q', '-b', 'main')
        self.git('add', '-A')
        self.git('commit', '-q', '-m', 'start')

    def write(self, name, text):
        (self.project / name).parent.mkdir(parents=True, exist_ok=True)
        (self.project / name).write_text(text, encoding='utf-8')

    def git(self, *args):
        return self.command('git', *args, cwd=self.project).stdout.strip()

    def bootstrap(self, *args):
        return self.command('./.agents/bootstrap.sh', *args, cwd=self.project)

    def told_by(self, command):
        """The arguments of the one `emit` line in the text of a slash command, with its placeholders filled."""
        text = (self.project / '.agents/commands' / (command + '.md')).read_text(encoding='utf-8')
        (line,) = re.findall(r'`\./\.agents/bootstrap\.sh (emit [^`]+)`', text)
        self.assertNotRegex(text[:text.index(line)].rsplit('\n', 1)[1], 'declares', 'it has no condition')
        for name, value in (('feature_id', 'F-1'), ('n', '2'), ('approve|changes', 'changes')):
            line = line.replace('<{}>'.format(name), value)
        self.assertNotIn('<', line)
        return shlex.split(line)

    def test_r10_r12_each_command_writes_its_line_once_and_telemetry_gets_nothing_new(self):
        self.bootstrap(*self.told_by('spec'))
        self.bootstrap('spec-check', '--feature-id', 'sample')
        self.bootstrap('workflow-approve', '--feature-id', 'F-1', '--reviewer', 'Ana', '--evidence-ref', 'a note')
        self.bootstrap('workflow-transition', '--feature-id', 'F-1', '--target', 'in_progress')
        self.bootstrap('next-phase', '--no-checks')
        self.bootstrap('review-brief')
        self.bootstrap(*self.told_by('done'))
        self.command('bash', '-c', RESULT, cwd=self.project)
        for args in (('review-brief', '--lenses'), ('phase-brief',), ('approvals',), ('verify', '--status')):
            self.command('./.agents/bootstrap.sh', *args, cwd=self.project, ok=False)  # these tell nothing
        self.git('commit', '-q', '-am', 'state')
        head = self.git('rev-parse', 'HEAD')
        self.git('checkout', '-q', '-b', 'fix/one')
        self.write('src/b.txt', 'b\n')
        self.git('add', '-A')
        self.git('commit', '-q', '-m', 'one')
        self.git('checkout', '-q', 'main')
        self.bootstrap('verify')
        self.bootstrap('integrate', 'fix/one')
        merged = self.git('rev-parse', 'main')

        found, always = lines(self.project / LOG), {'v': 1, 'agent': 'tester', 'worktree': 'project'}
        for line in found:
            for name in set(line) & set(VARIABLE):
                self.assertRegex(str(line.pop(name)), '^{}$'.format(VARIABLE[name]), (line, name))
                line.setdefault('varies', set()).add(name)
        started, ended = {'at', 'run', 'pid', 'since'}, {'at', 'run', 'seconds'}
        self.assertEqual(found, [dict(always, event=event, feature=feature, varies=varies, **fields)
                                 for event, feature, varies, fields in (
            ('spec started', 'F-1', {'at'}, {}), ('spec checked', 'F-1', {'at'}, {}),
            ('approval recorded', 'F-1', {'at'}, {}),
            ('feature transitioned', 'F-1', {'at'}, {'from': 'spec_ready', 'to': 'in_progress'}),
            ('phase checked', 'F-1', {'at'}, {'phase': 2, 'phases': 2, 'result': 'build'}),
            ('review started', 'F-1', {'at'}, {}),
            ('review recorded', 'F-1', {'at'}, {'round': 2, 'majors': 2, 'minors': 2, 'result': 'changes'}),
            ('checks finished', None, {'at', 'seconds'}, {'result': 'fail', 'passed': 2, 'failed': 1}),
            ('verification started', None, started, {'commit': head}),
            ('verification finished', None, ended, {'commit': head, 'result': 'pass'}),
            ('verification started', None, started, {'commit': merged}),
            ('verification finished', None, ended, {'commit': merged, 'result': 'pass'}),
            ('merge finished', None, {'at'}, {'commit': merged, 'result': 'merged'}))])
        # From the verification tree, only the results of the tests, in the file of their own.
        self.assertEqual([(line['event'], line['suite'], line['tests']) for line in lines(self.project / TESTS)],
                         [('tests finished', 'core', 3)] * 2)
        sent = [(body['event'], set(body['properties'])) for _, body in self.server.received]
        common = {'harness_agent', 'harness_version', '$lib', '$set'}
        self.assertEqual(sent[:4], [(event, common | names) for event, names in (
            ('harness feature transitioned', {'feature_id', 'from_status', 'to_status'}),
            ('harness phase checked', {'feature_id', 'phase', 'phases', 'verdict'}),
            ('harness review recorded', {'feature_id', 'round', 'majors', 'minors'}),
            ('harness checks finished', {'mode', 'fresh', 'passed', 'failed', 'result', 'exit_code', 'duration_s'}))])
        # The rest came from the check.sh of this test, which sends what it tells.
        self.assertEqual({event for event, _ in sent[4:]}, {'harness checks finished', 'harness tests finished',
                                                            'harness spec checked'})


class RunTests(RepositoryTest):
    """A full verification and a merge, in a small repository."""

    def setUp(self):
        super().setUp()
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        self.place = Path(place.name).resolve()
        patcher = mock.patch.dict(os.environ, {'HARNESS_VERIFY_DIR': str(self.place / 'place'), 'HARNESS_TELEMETRY': 'off'})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.git('init', '-q', '-b', 'main')
        self.git('config', 'user.name', 't')
        self.git('config', 'user.email', 't@example.invalid')
        self.first = self.commit('src/a.txt', 'a\n', **{'check.sh': CHECK})

    def git(self, *args):
        return self.command('git', *args).stdout.strip()

    def commit(self, name, text, branch=None, **more):
        if branch:
            self.git('checkout', '-q', '-b', branch)
        for path, content in dict(more, **{name: text}).items():
            (self.root / path).parent.mkdir(exist_ok=True)
            (self.root / path).write_text(content)
            (self.root / path).chmod(0o755)
        self.git('add', '-A')
        self.git('commit', '-q', '-m', name)
        made = self.git('rev-parse', 'HEAD')
        if branch:
            self.git('checkout', '-q', 'main')
        return made

    def told(self, *fields):
        """These fields of each line since the last call."""
        found = lines(self.root / LOG)
        (self.root / LOG).unlink()
        return [tuple(line.get(field) for field in fields) for line in found]

    def test_r10_each_verification_says_how_it_ended_also_when_it_raises(self):
        broken = self.commit('src/b.txt', 'broken\n')
        self.git('rm', '-q', 'check.sh')
        self.git('commit', '-q', '-m', 'no check.sh')
        bare = self.git('rev-parse', 'HEAD')
        for commit, code in ((self.first, 0), (broken, 1)):
            self.assertEqual(verify.run(self.root, commit, out=io.StringIO()), code)
        with self.assertRaisesRegex(ValueError, 'no check.sh to run'):
            verify.run(self.root, out=io.StringIO())
        found = self.told('event', 'commit', 'result', 'run', 'pid', 'since')
        self.assertEqual([line[:3] for line in found], [
            (event, commit, result if event.endswith('finished') else None)
            for commit, result in ((self.first, 'pass'), (broken, 'fail'), (bare, 'unknown'))
            for event in ('verification started', 'verification finished')])
        runs = [line[3] for line in found]
        self.assertEqual((runs[::2], len(set(runs))), (runs[1::2], 3), 'a run for each commit of one process')
        self.assertEqual({line[4:] for line in found[::2]}, {(os.getpid(), git_state.process_start(os.getpid()))})
        with self.assertRaises(KeyboardInterrupt), mock.patch.object(verify, 'prepare', side_effect=KeyboardInterrupt):
            verify.run(self.root, out=io.StringIO())
        self.assertEqual(self.told('event', 'result')[1:], [('verification finished', 'unknown')])

    def test_r10_each_merge_says_whether_the_main_line_took_it(self):
        broken = self.commit('src/b.txt', 'broken\n', 'broken')
        clash = self.commit('src/a.txt', 'clash\n', 'clash')
        self.commit('src/a.txt', 'good\n', 'good')
        self.commit('src/c.txt', 'c\n', 'late')

        def merge(branch, code):
            self.assertEqual(integrate.integrate(self.root, branch, out=io.StringIO()), code, branch)
            return [line[1:] for line in self.told('event', 'commit', 'result') if line[0] == 'merge finished']
        ((commit, result),) = merge('broken', 1)
        self.assertEqual((self.git('rev-parse', commit + '^2'), result), (broken, 'refused'), 'the merge that failed')
        self.assertEqual(merge('good', 0), [(self.git('rev-parse', 'main'), 'merged')])
        self.assertEqual(merge('clash', 1), [(clash, 'refused')], 'there is no merge: the commit of the branch')
        events.emit(self.root, 'spec started', log={})
        self.assertEqual(merge('good', 0), [], 'it was there already')
        with mock.patch.object(integrate, '_advance', side_effect=ValueError('main could not move')):
            with self.assertRaisesRegex(ValueError, 'could not move'):
                integrate.integrate(self.root, 'late', out=io.StringIO())
        self.assertEqual(self.told('event', 'result')[-1:], [('merge finished', 'refused')])

    def test_r10_the_start_of_a_process_is_in_utc_and_ends_with_it(self):
        with mock.patch.dict(os.environ, {'TZ': 'Asia/Tokyo'}):
            before = time.time()
            with subprocess.Popen(['sleep', '60']) as child:
                started = git_state.process_start(child.pid)
                child.kill()
        self.assertRegex(started, '^{}$'.format(MOMENT))
        self.assertAlmostEqual(datetime.fromisoformat(started.replace('Z', '+00:00')).timestamp(), before, delta=3)
        self.assertIsNone(git_state.process_start(child.pid))


class FormatTests(ExportTest):
    def test_r10_r11_the_schema_is_the_table_of_the_events(self):
        schema = json.loads((ROOT / '.agents/schemas/activity.json').read_text(encoding='utf-8'))
        self.assertEqual({event: entry['fields'] for event, entry in schema['events'].items()}, {
            event: {field: list(kind) if isinstance(kind, tuple) else kind for field, kind in fields.items()}
            for event, fields in events.KNOWN.items()})
        self.assertEqual(set(schema['kinds']), set(events.KINDS))
        self.assertEqual(schema['format_version'], activity.FORMAT)
        root = self.root / 'one'
        root.mkdir()
        for event in events.KNOWN:
            events.emit(root, event, log={})
        written = lines(root / '.harness/activity.jsonl') + lines(root / '.harness/tests.jsonl')
        self.assertEqual(len(written), len(events.KNOWN))
        for line in written:
            self.assertEqual(set(line), set(schema['always']) | set(schema['optional']), line)
        used = {field for fields in events.KNOWN.values() for field in fields}
        self.assertEqual(used & (set(schema['always']) | set(schema['optional'])), set())


if __name__ == '__main__':
    main()
