"""The test reports of a run of check.sh (.agents/lib/checks/result.sh): they are recorded whatever its result, and they
never change it, nor what --quiet prints, whatever they hold."""
import json
import re
import subprocess
from unittest import main

from test_activity_reports import CASE, SAMPLES
from test_activity_reports_safe import HOSTILE
from test_modules import ExportTest

MANIFEST, LOG, SAID = '.agents/agentic.json', '.git/smff/tests.jsonl', '  [INFO] test reports: '
# The tests of a project: they copy the reports of `made/` to a folder that git ignores, with the time of the copy.
TESTS = 'mkdir -p target/reports && cp made/* target/reports/ 2>/dev/null; echo ran >> target/runs; test ! -f broken'
GLOBS = {'test_reports': ['target/reports/**/*.xml']}


class CheckTest(ExportTest):
    def setUp(self):
        super().setUp()
        self.env = {key: value for key, value in self.env.items()
                    if not key.startswith(('CODEX_', 'HARNESS_', 'POSTHOG_')) and key not in ('CLAUDECODE', 'GEMINI_CLI')}
        # Its own place for the locks of check.sh: another run on this machine is not waited for.
        self.env.update(TMPDIR=str(self.root.resolve()), HARNESS_VERIFY_DIR=str(self.root.resolve() / 'place'),
                        PYTHONDONTWRITEBYTECODE='1', GIT_CONFIG_GLOBAL='/dev/null',
                        **{'GIT_{}_{}'.format(who, what): 't@example.invalid'
                           for who in ('AUTHOR', 'COMMITTER') for what in ('NAME', 'EMAIL')})

    def project(self, name, reports, without=(), **settings):
        """A repository whose required check leaves these reports, {name: text}."""
        project = self.copy(name, without)
        for path, text in dict(reports, **{'../.gitignore': 'target/\n.harness/\n'}).items():
            path = (project / 'made' / path).resolve()
            path.parent.mkdir(exist_ok=True)
            path.write_text(text)
        manifest = json.loads((project / MANIFEST).read_text(encoding='utf-8'))
        self.save_manifest(project, dict(manifest, quality_checks=[
            {'id': 'tests', 'command': ['sh', '-c', TESTS], 'paths': ['made/**', 'broken']}], **settings))
        self.command('git', 'init', '-q', '-b', 'main', cwd=project)
        self.commit(project)
        return project

    def commit(self, project):
        self.command('git', 'add', '-A', cwd=project)
        self.command('git', 'commit', '-q', '-m', 'state', cwd=project)
        return self.command('git', 'rev-parse', 'HEAD^{tree}', cwd=project).stdout.strip()

    def check(self, project, *options):
        """The exit code and what check.sh prints, without the name of the project."""
        result = subprocess.run(['./check.sh'] + list(options), cwd=str(project), env=self.env, text=True,
                                capture_output=True)
        self.assertEqual(result.stderr, '')
        return result.returncode, re.sub(r'python-syntax \(required\): \d+', 'python-syntax', result.stdout).replace(
            str(project), '<root>')

    def told(self, project):
        """(suite, tree) of each line since the last call."""
        log = project / LOG
        found = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
        log.unlink() if found else None
        return [(line['suite'], line['tree']) for line in found]


class ResultTests(CheckTest):
    def test_r17_the_result_and_the_quiet_output_are_the_same_whatever_the_reports_hold(self):
        hostile = {name.replace(' ', '-') + '.xml': HOSTILE[name]() for name in ('bomb', 'deep', 'attributes')}
        reports = dict(hostile, **{'pytest.xml': SAMPLES['pytest'], 'empty.xml': '', 'page.xml': '<html/>',
                                   'fail\n  [FAIL] x.xml': CASE.format('[FAIL] odd', 'a', 1)})
        plain, asks = self.project('plain', reports), self.project('asks', reports, checks=GLOBS)
        tree = self.command('git', 'rev-parse', 'HEAD^{tree}', cwd=asks).stdout.strip()
        read = 'suites recorded: 2; left out: 5 not readable as JUnit'
        for broken, options, said, code in (
                (False, ('--quiet', '--fresh'), read, 0), (False, ('--no-color', '--fresh'), read, 0),
                (False, ('--no-color', '--spec-only'), 'suites recorded: 0; left out: 7 not of this run', 0),
                (True, ('--quiet', '--fresh'), read, 1), (True, ('--no-color', '--fresh'), read, 1)):
            if broken:
                (plain / 'broken').write_text('')
                (asks / 'broken').write_text('')
            expected, found = self.check(plain, *options), self.check(asks, *options)
            self.assertEqual(expected[0], code, expected)
            if '--quiet' not in options:
                expected = code, expected[1] + SAID + said + '\n'
            self.assertEqual(found, expected, options)
            self.assertEqual(self.told(asks), [] if '--spec-only' in options else [
                (suite, None if broken else tree) for suite in ('pytest', '[FAIL] odd')])
        self.assertEqual(self.told(plain), [])
        manifest = json.loads((asks / MANIFEST).read_text(encoding='utf-8'))
        self.save_manifest(asks, dict(manifest, checks={'test_reports': '../*'}))
        self.assertEqual(self.check(asks, '--no-color', '--fresh'), (code, expected[1].replace(
            read, 'nothing read: checks.test_reports must be a list of paths inside the project')))

    def test_r17_a_run_whose_tests_passed_before_records_nothing_again(self):
        project = self.project('project', {'a.xml': CASE.format('a', 'b', 1)}, checks=GLOBS)
        tree = self.command('git', 'rev-parse', 'HEAD^{tree}', cwd=project).stdout.strip()
        self.assertEqual(self.check(project, '--quiet')[0], 0)
        self.assertEqual(self.told(project), [('a', tree)])
        code, output = self.check(project, '--no-color')
        self.assertIn('[PASS] tests (required): inputs unchanged since it last passed', output)
        self.assertTrue(output.endswith(SAID + 'suites recorded: 0; left out: 1 not of this run\n'), output[-300:])
        self.assertEqual((code, self.told(project)), (0, []))

    def test_r17_without_the_module_the_setting_fails_as_any_other_and_nothing_else_changes(self):
        reports = {'a.xml': CASE.format('a', 'b', 1)}
        without = self.project('without', reports, ('insight',))
        whole = self.project('whole', reports)
        for options in ('--quiet', '--no-color'):
            self.assertEqual(self.check(without, options, '--fresh'), self.check(whole, options, '--fresh'))
        manifest = json.loads((without / MANIFEST).read_text(encoding='utf-8'))
        self.save_manifest(without, dict(manifest, checks=GLOBS))
        code, output = self.check(without, '--no-color', '--fresh')
        self.assertEqual((code, re.findall(r'\[FAIL\] (.*) the module', output)), (1, ['modules: checks.test_reports needs']))
        self.assertNotIn(SAID, output)
        self.assertEqual([path.name for path in (without / '.git/smff').glob('*.jsonl')], [], 'no log: only what passed is there')


    def test_r17_the_last_step_ends_well_when_nobody_reads_what_it_says(self):
        project = self.project('project', {}, checks=GLOBS)
        for info in ('info() { return 1; }', 'info() { exit 9; }' , 'info() { echo "$1"; }'):
            script = (info + '; section() { :; }; ROOT_DIR=$PWD; EXIT_CODE=0; quality_mode=all; FRESH=; '
                      'CHECK_STARTED=0; . .agents/lib/checks/result.sh; echo "ends: $?"')
            said = self.command('bash', '-c', script, cwd=project).stdout
            self.assertTrue(said.endswith('ends: 0\n'), said)
            self.assertEqual('suites recorded: 0' in said, 'echo' in info)


class VerificationTests(CheckTest):
    def test_r17_a_full_verification_records_the_tests_of_its_commit_in_the_log_of_the_project(self):
        project = self.project('project', {'a.xml': CASE.format('a', 'b', 1)}, checks=GLOBS)
        first = self.command('git', 'rev-parse', 'HEAD^{tree}', cwd=project).stdout.strip()
        (project / 'made/a.xml').rename(project / 'made/b.xml')
        (project / 'made/b.xml').write_text(CASE.format('b', 'b', 1))
        second = self.commit(project)
        (project / 'src').mkdir()
        (project / 'src/new.txt').write_text('not committed\n')
        for commit, found in (('HEAD~1', [('a', first)]), ('HEAD', [('b', second)])):
            self.command('./.agents/bootstrap.sh', 'verify', commit, cwd=project)
            # The verification place keeps `target/` from one commit to the next: the report of `a` is still there.
            self.assertEqual(self.told(project), found)
        places = [path.name for path in (self.root / 'place').rglob('a.xml') if 'reports' in path.parts]
        self.assertEqual(places, ['a.xml'])
        events = [json.loads(line)['event'] for line in (project / '.git/smff/activity.jsonl').read_text().splitlines()]
        self.assertEqual(set(events), {'verification started', 'verification finished'})


if __name__ == '__main__':
    main()
