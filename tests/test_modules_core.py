"""The core without any module: a real `export --modules none` takes a feature from `pending` to `done`, and its
Python stays within a limit."""
import json
import re
import subprocess
import sys
from unittest import main

from install_support import complete
from m1_support import ROOT
from test_modules import LIB
from test_modules_install import BOOTSTRAP, MANIFEST, InstallTest

import optional  # noqa: E402

LIMIT = 5900
ID, NAME = 'FEAT-001', 'greeting'
SPEC, LOG = 'specs/FEAT-001-greeting/', 'progress/impl_greeting.md'
REQUIREMENTS = '''### R1 — Greet
- **Pattern:** Event
- WHEN a name is given, the service SHALL answer `Hello, <name>`.

### R2 — Blank name
- **Pattern:** Unwanted
- IF the name is blank, THEN the service SHALL raise `ValueError`.
'''
DESIGN = '''| `src/greeting.py` | create | the greeting |
| `tests/test_greeting.py` | create | its tests |

## Discarded Alternative

A class: one function has no state to keep.
'''
TASKS = '''## Phase 1 — Greeting

- [ ] **T1** — Answer the greeting _(R1)_
- [ ] **T2** — Test of the greeting _(R1)_

## Phase 2 — Refusal

- [ ] **T3** — Refuse a blank name, with its test _(R2)_

'''
CODE = 'def greet(name):\n    return "Hello, " + name\n'
REFUSAL = CODE.replace('    return', '    if not name.strip():\n        raise ValueError("blank name")\n    return')
TESTS = '''import unittest

from src.greeting import greet


class GreetingTests(unittest.TestCase):
    def test_r1_greets_by_name(self):
        self.assertEqual(greet("Ana"), "Hello, Ana")
'''
MORE_TESTS = '''
    def test_r2_refuses_a_blank_name(self):
        self.assertRaises(ValueError, greet, " ")
'''
CHECK = {'id': 'unit-tests', 'command': ['python3', '-m', 'unittest', 'discover', '-s', 'tests', '-t', '.'],
         'when': ['phase', 'delivery'], 'paths': ['src/**', 'tests/**'], 'required': True}
STRUCTURAL = 'no-team-policy-structural-gates-only'


class CoreTest(InstallTest):
    """One project for the class: the core alone, exported and initialised for one CLI, with every role."""
    MODULES = 'none'

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.core = cls.case.root.resolve() / 'core'
        cls.case.command(BOOTSTRAP, 'export', cls.core, '--modules', cls.MODULES, cwd=ROOT)
        complete(cls.core, id=ID, name=NAME, title='Greeting')
        cls.started = cls.case.command(
            './.agents/bootstrap.sh', 'init', '--apply', '--clis', 'claude-code', '--implementer', 'python=src/**,tests/**',
            '--add', 'harness', '--add', 'spec-author', '--add', 'reviewer', cwd=cls.core).stdout

    def say(self, project, command, *options, code=0, stdin=''):
        """What a bootstrap command prints; none may miss a module, whatever its exit code."""
        result = subprocess.run(['./.agents/bootstrap.sh', command] + list(options), cwd=str(project), env=self.env,
                                text=True, capture_output=True, input=stdin)
        self.assertEqual(result.returncode, code, (command, result.stdout, result.stderr))
        self.assertNotRegex(result.stdout + result.stderr, 'needs the module|No such file', command)
        self.assertEqual(bool(result.stderr), code != 0, (command, result.stderr))
        return result.stdout + result.stderr


class FeatureTests(CoreTest):
    def write(self, name, text):
        (self.project / name).parent.mkdir(exist_ok=True)
        (self.project / name).write_text(text, encoding='utf-8')

    def git(self, *args):
        self.command('git', *args, cwd=self.project)

    def commit(self, message):
        self.git('add', '-A')
        self.git('commit', '-q', '-m', message)

    def feature(self):
        return json.loads((self.project / 'feature_list.json').read_text(encoding='utf-8'))['features'][0]

    def from_template(self, name, cut, body, keep=None):
        """The template as far as `cut`, then `body`, then the template again from `keep`."""
        text = (self.project / 'specs/templates' / name).read_text(encoding='utf-8')
        text = text[:text.index(cut)] + body + (text[text.index(keep):] if keep else '')
        text = text.replace('{id}', ID).replace('{name}', NAME).replace('{Feature Name}', 'Greeting')
        self.write(SPEC + name, re.sub(r'\{[^{}]+\}', 'Greets a person by name.', text))

    def tick(self, *tasks):
        text = (self.project / SPEC / 'tasks.md').read_text(encoding='utf-8')
        for task in tasks:
            self.assertIn('- [ ] **{}**'.format(task), text)
            text = text.replace('- [ ] **{}**'.format(task), '- [x] **{}**'.format(task))
        self.write(SPEC + 'tasks.md', text)

    def move(self, target, code=0):
        said = self.say(self.project, 'workflow-transition', '--feature-id', ID, '--target', target, code=code)
        if code == 0:
            result = json.loads(said)
            self.closed = result.pop('closed', None)
            self.assertEqual(result, {'status': target, 'hook_failed': False, 'legacy': True, 'assurance': STRUCTURAL})
            self.assertEqual(self.feature()['status'], target)
        return said

    def test_a_feature_goes_from_pending_to_done_with_the_core_alone(self):
        self.from_pending_to_done()
        self.assertEqual([name for name in self.tree(self.project) if optional.owner(name)], [])

    def from_pending_to_done(self):
        self.project = project = self.copy('project', source=self.core)
        self.env.update({'GIT_AUTHOR_NAME': 't', 'GIT_AUTHOR_EMAIL': 't@example.invalid', 'GIT_COMMITTER_NAME': 't',
                         'GIT_COMMITTER_EMAIL': 't@example.invalid', 'GIT_CONFIG_GLOBAL': '/dev/null'})
        self.assertIn('init: COMPLETE', self.started)
        self.assertEqual(self.check(project), (0, []))
        manifest = json.loads((project / MANIFEST).read_text(encoding='utf-8'))
        self.save_manifest(project, dict(manifest, quality_checks=[CHECK]))
        self.git('init', '-q', '-b', 'main')
        self.commit('start')
        self.git('checkout', '-q', '-b', 'feat/greeting')

        # /spec
        brief = self.say(project, 'brief')
        self.assertIn('active: none\nnext pending: FEAT-001 greeting\n', brief)
        self.assertNotIn('init: ', brief)
        self.assertIn('[FAIL] workflow: missing spec artifact: requirements.md', self.move('spec_ready', code=1))
        (project / SPEC).mkdir()
        self.from_template('requirements.md', '### R1', REQUIREMENTS)
        self.from_template('design.md', '| `src/module/handler', DESIGN)
        self.from_template('tasks.md', '## Phase 1', TASKS, keep='## Closure')
        self.assertIn('## Found by the script\n\nNone.\n', self.say(project, 'spec-check', '--feature-id', ID))
        self.move('spec_ready')
        self.assertIn('| FEAT-001 | greeting | 2 | 5 | 3 (0, 2) | 0 |', self.say(project, 'approvals', '--questions'))
        self.assertIn('awaiting human approval: FEAT-001 greeting (specs/FEAT-001-greeting/)\n', self.say(project, 'brief'))

        # /approve
        approved = json.loads(self.say(project, 'workflow-approve', '--feature-id', ID, '--reviewer', 'Ana',
                                       '--evidence-ref', 'review of 21 December'))
        self.assertEqual(approved['approved'], ID)
        self.move('in_progress')
        recorded = self.feature()['spec_approval']
        self.assertEqual((recorded['reviewer'], recorded['spec_digest']), ('Ana', approved['spec_digest']))
        self.commit('spec')

        # /implement: a first phase with a defect its check finds, then its fix, then the second phase.
        said = self.say(project, 'workflow-validate', '--feature-id', ID, '--target', 'in_progress')
        self.assertEqual(json.loads(said)['spec_approval'], 'unchanged-since-approval')
        step = self.say(project, 'next-phase', '--feature-id', ID)
        self.assertTrue(step.startswith('next: build phase 1/3: Phase 1 — Greeting (open: T1, T2)\n'), step)
        for part in ('### R1 — Greet', '| `src/greeting.py` | create |', 'No implementation log yet', LOG):
            self.assertIn(part, step)
        self.assertNotIn('### R2', step)
        self.write('src/greeting.py', CODE.replace(', ', ' '))
        self.write('src/__init__.py', '')
        self.write('tests/__init__.py', '')
        self.write('tests/test_greeting.py', TESTS)
        self.write(LOG, '# Log\n\n## Phase 1 — Greeting\n\n- R1 → `test_r1_greets_by_name`\n')
        self.tick('T1', 'T2')
        edited = json.dumps({'tool_input': {'file_path': str(project / SPEC / 'tasks.md')}})
        said = self.say(project, 'on-edit', '--hook-input', stdin=edited, code=2)
        self.assertIn('phase complete in greeting: Phase 1 — Greeting\n[FAIL] unit-tests', said)
        step = self.say(project, 'next-phase', '--feature-id', ID)
        self.assertTrue(step.startswith('next: fix — the phase checks fail after phase 1/3: Phase 1'), step)
        self.assertIn("AssertionError: 'Hello Ana' != 'Hello, Ana'", step)
        self.write('src/greeting.py', CODE)
        step = self.say(project, 'next-phase', '--feature-id', ID)
        self.assertTrue(step.startswith('next: build phase 2/3: Phase 2 — Refusal (open: T3)\n'), step)
        self.assertRegex(step, r'\[L3-5\] Phase 1 — Greeting')
        self.commit('phase 1')
        self.write('src/greeting.py', REFUSAL)
        self.write('tests/test_greeting.py', TESTS + MORE_TESTS)
        self.tick('T3')
        self.assertEqual(self.say(project, 'next-phase', '--feature-id', ID),
                         'next: done — every phase of FEAT-001 is complete and its checks pass; hand it to /done '
                         '(closure tasks for /done: T8, T9)\n')
        self.commit('phase 2')

        # /done
        self.assertIn('2 requirements, 2 with a named test, 2 tests',
                      self.say(project, 'trace', '--feature-id', ID, '--write'))
        log = (project / LOG).read_text(encoding='utf-8')
        for number, test in ((1, 'greets_by_name'), (2, 'refuses_a_blank_name')):
            self.assertIn('| R{0} | `tests/test_greeting.py::test_r{0}_{1}` |\n'.format(number, test), log)
        copy = self.root.resolve() / 'review'
        self.say(project, 'review-copy', '--feature-id', ID, '--to', str(copy))
        self.assertEqual((copy / 'src/greeting.py').read_text(), REFUSAL)
        review = self.say(project, 'review-brief', '--feature-id', ID, '--workdir', str(copy), '--lens', 'security')
        for part in ('## Requirements (2)', '`{}`'.format(copy), LOG, '## Lens: security', 'APPROVE or CHANGES REQUIRED'):
            self.assertIn(part, review)
        self.assertIn('unfinished required tasks: T8, T9', self.move('done', code=1))
        self.tick('T8', 'T9')
        requirements = (project / SPEC / 'requirements.md').read_text(encoding='utf-8')
        self.write(SPEC + 'requirements.md', requirements + 'More.\n')
        self.assertIn('a human must re-approve', self.move('done', code=1))
        self.assertEqual(self.feature()['status'], 'in_progress')
        self.write(SPEC + 'requirements.md', requirements)
        delivery = self.command('./check.sh', '--no-color', cwd=project).stdout
        for part in ('[PASS] unit-tests (required)', '1 in-progress approved spec(s) unchanged',
                     '[SKIP] framework suites (optional)'):
            self.assertIn(part, delivery)
        said = self.move('done', code=1)
        for part in ('nobody has reviewed it', 'main has not received feat/greeting as it was reviewed'):
            self.assertIn(part, said)
        self.commit('closure')
        self.say(project, 'workflow-review', '--feature-id', ID, '--decision', 'approved', '--reviewer', 'Eva', '--evidence-ref', 'their report')
        self.commit('review')
        self.git('checkout', '-q', 'main')
        self.git('merge', '-q', '--no-ff', '-m', 'greeting', 'feat/greeting')
        self.move('done')
        self.assertEqual((self.closed['off'], self.closed['merged']['into'], self.closed['project_checks'], self.closed['not_in_the_main_line']),
                         ([], 'main', 1, 'nothing'))
        self.assertIn('features: 1 — done 1\nactive: none\n', self.say(project, 'brief'))
        self.assertEqual(self.check(project), (0, []))


class ApartTests(CoreTest):
    """What left the core for FEAT-020, so that its proofs fit in it."""
    LEFT = {'fleet': ('export',), 'team': ('git_candidate', 'workflow_commands')}

    def cli(self, project, *args):
        return self.command(sys.executable, project / LIB / 'workflow_cli.py', *args, cwd=project, ok=False)

    def test_r4_the_core_alone_has_nothing_of_what_left_it_and_passes(self):
        for module, names in self.LEFT.items():
            for name in names:
                self.assertEqual(optional.owner(LIB + name + '.py'), module)
                self.assertFalse((self.core / LIB / (name + '.py')).exists(), name)
        self.assertEqual(self.check(self.copy('project', source=self.core)), (0, []))

    def test_r4_a_command_of_team_says_its_module_whatever_its_options(self):
        for name in optional.catalogue()['team']['commands']:
            for options in ((), ('--nonsense',), ('--feature-id', ID)):
                said = self.cli(self.core, '--root', self.core, name[len('workflow-'):], *options)
                self.assertEqual((said.returncode, said.stdout), (1, ''), name)
                self.assertIn('[FAIL] workflow: {} needs the module \'team\', which is not installed'.format(name), said.stderr)
        said = self.cli(self.core, 'nonsense')
        self.assertEqual((said.returncode, "invalid choice: 'nonsense'" in said.stderr), (2, True), said.stderr)
        self.assertNotIn('claim', self.cli(self.core, '--help').stdout)
        self.assertIn('claim', self.cli(self.release, '--help').stdout)

    def test_r4_a_command_of_the_core_works_with_a_broken_catalogue(self):
        project = self.copy('project', source=self.core)
        (project / 'specs/FEAT-001-greeting').mkdir()
        for name in ('requirements.md', 'design.md', 'tasks.md'):
            (project / SPEC / name).write_text('- [ ] **T1** — One\n')
        (project / '.agents/schemas/modules.json').write_text('{broken')
        feature = ('--feature-id', ID)
        for args in (('check',), ('digest', '--spec-dir', SPEC), ('validate', *feature, '--target', 'spec_ready'),
                     ('run-hook', *feature, '--event', 'on_review_start')):
            said = self.cli(project, *args)
            self.assertEqual((said.returncode, said.stderr), (0, ''), args)


def over_limit(root):
    """None, or what to say of a core with more than LIMIT lines of Python."""
    sizes = {name: len((root / name).read_bytes().splitlines()) for name in
             (path.relative_to(root).as_posix() for path in (root / LIB).rglob('*.py')) if not optional.owner(name)}
    if sum(sizes.values()) <= LIMIT:
        return None
    largest = sorted(sizes, key=sizes.get, reverse=True)[:5]
    return ('the core has {} lines of Python in {} and its limit is {}; largest: {}. Move what is optional to a module, or '
            'shorten it. Raising LIMIT is a decision for the reviewer, never for the change that passes it.').format(
                sum(sizes.values()), LIB, LIMIT,
                ', '.join('{} ({})'.format(name[len(LIB):], sizes[name]) for name in largest))


class SizeTests(CoreTest):
    def test_the_core_is_within_its_limit(self):
        problem = over_limit(ROOT)
        if problem:
            self.fail(problem)

    def test_a_line_over_the_limit_fails_and_names_the_largest_files(self):
        lines = {'checks/new.py': LIMIT - 30, 'small.py': 10, 'other.py': 20, 'verify.py': LIMIT, 'digest.sh': LIMIT}
        (self.root / LIB / 'checks').mkdir(parents=True)
        for name, count in lines.items():
            (self.root / LIB / name).write_text('# line\n' * count)
        self.assertIsNone(over_limit(self.root), 'neither a module nor a shell file counts')
        (self.root / LIB / 'other.py').write_text('# line\n' * 21)
        problem = over_limit(self.root)
        self.assertIn('the core has {} lines of Python in {} and its limit is {}; '.format(LIMIT + 1, LIB, LIMIT), problem)
        self.assertIn('; largest: checks/new.py ({}), other.py (21), small.py (10). '.format(LIMIT - 30), problem)
        self.assertIn('Raising LIMIT is a decision for the reviewer', problem)

    def test_an_installed_project_has_no_limit(self):
        project = self.copy('project', source=self.core)
        (project / LIB / 'ours.py').write_text('# ours\n' * (LIMIT + 1))
        self.assertEqual(self.check(project), (0, []))


if __name__ == '__main__':
    main()
