"""FEAT-024 T22. Every query uses the public planner in a private, offline build."""
import json
import os
from pathlib import Path
import random
import runpy
import shutil
import subprocess as sp
import sys
import tempfile
import unittest
from unittest.mock import patch

import rs_probe
import twins
from twins import observe, projects, scenarios, protection_projects
from twins.seed import put
import unseen
import affected
import check_inputs
import check_plan as cp
import test_check_plan as examples
from test_check_plan import check, split
from test_check_plan_runs import random_checks

HERE = Path(__file__).resolve()
ORACLE = HERE.with_suffix('.oracle')
oracle = runpy.run_path(str(ORACLE))
SEED = 241122
FAIL = dict(code=1, reason='The plan is refused before execution')
CARGO = ['cargo', 'test', '{affected:cargo}']


def setUpModule():
    global DRIVER, RS, BUILD_ENV
    work, BUILD_ENV = rs_probe._workspace()
    RS = work / 'rs'
    shutil.copytree(rs_probe.ROOT / 'rs', RS, ignore=shutil.ignore_patterns('target'))
    (RS / 'pace/examples').mkdir(exist_ok=True)
    shutil.copyfile(HERE.with_suffix('.rs'), RS / 'pace/examples/decision.rs')
    if sys.platform == 'darwin':
        BUILD_ENV['SDKROOT'] = sp.check_output(['/usr/bin/xcrun', '--show-sdk-path'], text=True, stderr=sp.PIPE).strip()
    BUILD_ENV['CARGO_PROFILE_DEV_DEBUG'] = '0'
    DRIVER = str(RS / 'target/debug/examples/decision')
    build()


def build():
    done = rs_probe.invoke(RS, 'cargo', 'build', '--offline', '--locked', '-j1', '-p', 'pace', '--example', 'decision',
                           env=BUILD_ENV, check=False, timeout=110)
    if done.returncode:
        raise AssertionError(done.stderr.decode())


def call(ask, cwd=None, env=None):
    return sp.run([DRIVER], cwd=cwd, env=env, input=json.dumps(ask).encode(), timeout=6, capture_output=True)


class Plans(unittest.TestCase):
    def compare(self, **ask):
        done = call(ask)
        try:
            expected = oracle['decision'](**ask)
        except ValueError as exc:
            self.assertEqual((done.returncode, done.stdout, done.stderr), (1, b'', f'[FAIL] check plan: {exc}\n'.encode()), ask)
            return
        self.assertEqual((done.returncode, done.stderr), (0, b''), ask)
        self.assertEqual(json.loads(done.stdout), expected, ask)

    def test_r2_twins(self):
        cases = []
        for project in sorted(scenarios.CHECKS | protection_projects.CHECKS | {'runs', 'linked-root', 'no-git'}):
            row = dict(name=project, project=project, kind='normal', stdin=json.dumps(dict(states=[[[], {}]])))
            if project in ('duplicate', 'bad-check'):
                row.update(kind='hostile' if project == 'duplicate' else 'broken', expected_exit=FAIL)
            if project in ('failed-need', 'required-light', 'optional-light'):
                first = 'need' if project == 'failed-need' else 'light'
                row['stdin'] = json.dumps(dict(states=[[[], {first: cp.FAILED}]]))
            cases.append(row)
        for group in ('prep', 'suite', 'absent'):
            cases.append(dict(name='group ' + group, project='parts', kind='normal',
                              stdin=json.dumps(dict(group=group, states=[[[], {'setup': cp.PASSED}]])),
                              **(dict(expected_exit=FAIL) if group == 'absent' else {})))
        twins.check(dict(command='check_plan', git=False, cases=cases),
                    python=[sys.executable, '-B', str(ORACLE)], rust=[DRIVER])

    def test_r2_python_examples(self):
        # Reuse every validation and plan example, including Python's exact error priority.
        original = examples.plan

        def both(*checks, **opts):
            self.compare(checks=list(checks), **opts)
            self.compare(checks=list(checks), validate=True)
            return original(*checks, **opts)

        with patch.object(examples, 'plan', both):
            for cls in (examples.RefusedTests, examples.PlanTests):
                for name in unittest.defaultTestLoader.getTestCaseNames(cls):
                    with self.subTest(name=name):
                        cls(name).debug()
        for bad in (dict(cores=0), dict(needs=['missing']), dict(when=False), dict(paths=[])):
            self.compare(checks=[check('ok', group='group'), check('unused', **dict(dict(when=['edit']), **bad))],
                         group='group')
        self.compare(checks=[split('x', 2, when=['edit'])], discovered=[check('x 1/2')])
        self.compare(checks=[check(' ', command=None), check(' ')])
        self.compare(checks=[check('x', command=[]), check('x')])
        self.compare(checks=[check('a', when=['full'], heavy=True, paths=None), check('b', when=['edit', 'edit'],
                                                                                      command=['{file}'])])

    def test_r2_failed_need(self):
        self.compare(checks=[check('later', needs=['dependent'], required=False),
                             check('dependent', needs=['need']), check('need', required=False)],
                     states=[[[], {'need': cp.FAILED}], [[], {'need': cp.FAILED, 'dependent': cp.NOT_RUN}]])

    def test_r2_required_light(self):
        self.compare(checks=[check('light'), check('heavy', heavy=True)], states=[[[], {'light': cp.FAILED}]])

    def test_r2_optional_light(self):
        self.compare(checks=[check('light', required=False), check('heavy', heavy=True)],
                     states=[[[], {'light': cp.FAILED}]])

    def test_r2_missing_result(self):
        self.compare(checks=[split('a', 2)], states=[[[], {'a 1/2': cp.PASSED}]])

    def test_r2_stable_even_for_large_recorded_times(self):
        times = [2**53, 2**53 + 1, float(2**53), 10**400, 10**400 + 1]
        self.compare(checks=[check(str(i)) for i in range(len(times))],
                     times={str(i): dict(seconds=x) for i, x in enumerate(times)})

    def test_r2_alone_and_shared_resources(self):
        for cores, mib in [(5, 1), (1, 1001)]:
            self.compare(checks=[check('big', cores=cores), check('small')], times={'big': {'mib': mib}},
                         states=[[[], {}], [['small'], {}], [['big'], {}], [[], {'big': cp.PASSED}]])
        self.compare(checks=[split('a', 2, uses=['x']), check('b', uses=['x']), check('c')],
                     discovered=[check('one'), check('two')], states=[[[], {}], [['one', 'a 1/2'], {}]])

    def test_r2_random_plans(self):
        rng = random.Random(SEED)
        good = bad = steps = 0
        for n in range(600):
            checks = random_checks(rng)
            for one in checks:
                if rng.random() < .5:
                    one['group'] = rng.choice(['a', 'b'])
            times = {key: dict(seconds=rng.choice([1, 2, 2.5, 'odd']), mib=rng.choice([100, 400, 1500, None]))
                     for one in checks for key in cp.names_of(one) if rng.random() < .6}
            ask = dict(checks=checks, run=rng.choice(list(cp.RUNS)), times=times, cores=rng.randint(1, 6),
                       group=rng.choice([None] * 4 + ['a', 'b']), discovered=[check('found'), check('also')])
            states = []
            try:
                plan = oracle['build'](**ask)
            except ValueError:
                bad += 1
            else:
                good += 1
                running, ended = [], {}
                while len(ended) < len(plan.items):
                    states.append([running.copy(), ended.copy()])
                    step = cp.step(plan, running, ended)
                    running.extend(i.name for i in step.start)
                    ended.update({left.item.name: cp.NOT_RUN for left in step.not_run})
                    self.assertTrue(running or step.not_run)
                    if running:
                        ended[running.pop(rng.randrange(len(running)))] = rng.choice([cp.PASSED] * 3 + [cp.FAILED])
                states.append([[], ended])
                steps += len(states)
            with self.subTest(seed=SEED, index=n):
                self.compare(**ask, states=states)
        self.assertGreater(min(good, bad), 100)
        self.assertGreater(steps, 700)

    def test_r4_unseen_declarations(self):
        cases = []
        with tempfile.TemporaryDirectory() as place:
            for bad in (True, False):
                project = Path(place) / str(bad)
                name = '.agents/agentic.json'
                put(project / name, json.dumps(dict(quality_checks=[check('x', needs=['x'] if bad else [])])).encode())
                cases.append(dict(project=project, stdin='{}', **(dict(decides=name, expected_exit=FAIL) if bad else {})))
            self.assertEqual(unseen.check([DRIVER], cases), 8)


def workspace(root, count=3):
    keys = ['id-' + str(n) for n in range(count)]
    packages = [dict(id=key, name=f'p{n}', manifest_path=f'{root}/p{n}/Cargo.toml',
                     targets=[dict(kind=['lib'], name=f'p{n}')]) for n, key in enumerate(keys)]
    nodes = [dict(id=key, deps=[]) for key in keys]
    nodes[1]['deps'].append(dict(pkg=keys[0]))
    return dict(workspace_root=str(root), workspace_members=keys, packages=packages, resolve=dict(nodes=nodes))


def request(changed, command=CARGO, **extra):
    return dict(check=dict(id='unit', command=command), changed=changed, **extra)


class Cargo(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / 'with space'
        self.root.mkdir()
        self.bin = self.root.parent / 'bin'
        put(self.bin / 'cargo', HERE.with_suffix('.cargo').read_bytes(), True)
        self.trace = self.root / 'log'
        self.model = workspace(self.root)
        self.env = dict(BUILD_ENV, PATH=str(self.bin), PROJECT=str(self.root), CARGO_HOME=str(self.root / 'custom'),
                        GIT_SENTINEL='kept', TRACE=str(self.trace), REPLY=json.dumps(self.model), MODE='ok')

    def select(self, changed, command=CARGO, warning=None, **env):
        done = call(request(changed, command, root=str(self.root), report=True), env=dict(self.env, **env))
        self.assertEqual((done.returncode, done.stderr), (0, b''))
        result, lines = json.loads(done.stdout)
        if warning:
            self.assertEqual(len(lines), 1)
            self.assertIn('whole workspace', lines[0])
            self.assertIn(warning, lines[0])
            self.assertEqual(result, [['--workspace' if s in affected.SELECTORS else s for s in command], 'whole'])
        else:
            self.assertEqual(lines, [])
        return result

    def test_r2_selector_twins(self):
        model = json.dumps(workspace('/PROJECT'))
        cases = []
        for name, kind, cmd, changed in (
                ('transitive', 'normal', CARGO, ['p0/src/lib.rs']),
                ('only owners', 'normal', ['cargo', 'test', '{owners:cargo}'], ['p0/a']),
                ('empty', 'normal', CARGO, []),
                ('no target', 'broken', CARGO + ['--bin=absent'], ['p2/a']),
                ('twice', 'hostile', CARGO + ['{owners:cargo}'], [])):
            cases.append(dict(name=name, project='empty', kind=kind, stdin=json.dumps(request(changed, cmd)),
                              env=dict(HARNESS_MODEL=model), **(dict(expected_exit=FAIL) if name == 'twice' else {})))
        with patch.dict(os.environ, PATH=str(self.bin) + os.pathsep + os.environ['PATH']):
            twins.check(dict(command='affected', git=False, cases=cases),
                        python=[sys.executable, '-B', str(ORACLE)], rust=[DRIVER])

    def test_r2_r3_random_workspaces(self):
        rng = random.Random(SEED)
        kinds = sorted(affected.LIBRARY_KINDS | set(affected.NAMED.values()) | {'custom-build'})
        outcomes = set()
        for index in range(400):
            count = rng.randint(3, 10)
            model = workspace(self.root, count)
            dirs = ['p0', 'p0/p1'] + ['p' + str(i) for i in range(2, count)]
            for node, pkg, folder in zip(model['resolve']['nodes'], model['packages'], dirs):
                node['deps'] = [dict(pkg=key) for key in rng.sample(model['workspace_members'], rng.randrange(3))]
                pkg['targets'] = [dict(kind=[kind], name=rng.choice(['x', 'y'])) for kind in rng.sample(kinds, 2)]
                pkg['manifest_path'] = str(self.root / folder / 'Cargo.toml')
            rng.shuffle(model['packages'])
            changed = [p + '/removed.rs' for p in rng.sample(dirs, rng.randint(1, 3))]
            selector = rng.choice(list(affected.SELECTORS))
            command = ['env', 'X=1', 'cargo', 'test', selector]
            for _ in range(rng.randrange(4)):
                flag = rng.choice(sorted(affected.TARGET_FLAGS))
                if flag in affected.NAMED:
                    command.extend([flag + '=x'] if rng.randrange(2) else [flag, 'y'])
                else:
                    command.append(flag)
            command += ['--', '--lib', '--test', 'untouched']
            pkgs = affected.cargo_packages(model, self.root, changed, affected.SELECTORS[selector])
            cmd = affected.expand(command, selector, pkgs, affected.targets(model))
            expected = None if cmd is None else [cmd, 'whole' if pkgs == 'whole' else sorted(pkgs)]
            outcomes.add('skip' if not cmd else 'whole' if pkgs == 'whole' else 'partial')
            with self.subTest(seed=SEED, index=index):
                self.assertEqual(self.select(changed, command, REPLY=json.dumps(model)), expected)
        self.assertEqual(outcomes, {'skip', 'whole', 'partial'})

    def test_r3_real_cargo(self):
        # Cargo discovers members by glob, with a renamed build dependency and a dev edge.
        put(self.root / 'Cargo.toml', b'[workspace]\nmembers=["p*"]\nresolver="2"\n')
        put(self.root / '.cargo/config.toml', b'[net]\noffline=true\n')
        for n, extra in enumerate(['', '[build-dependencies]\nhelper={package="p0",path="../p0"}',
                                   '[dev-dependencies]\np1={path="../p1"}', '']):
            manifest = f'[package]\nname="p{n}"\nversion="0.1.0"\nedition="2021"\n{extra}\n'
            put(self.root / f'p{n}/Cargo.toml', manifest.encode())
            put(self.root / f'p{n}/src/lib.rs', b'')
        link = self.root.parent / 'link'
        link.symlink_to(self.root)
        with patch.dict(os.environ, BUILD_ENV, clear=True):
            ask = request(['p0/src/lib.rs'], root=str(link))
            expected = oracle['decision'](**ask)
            self.assertEqual(expected[1], ['p0', 'p1', 'p2'])
            actual = call(ask)
            self.assertEqual(actual.stderr, b'')
            self.assertEqual(json.loads(actual.stdout), expected)

    def test_r3_environment_and_retry(self):
        self.assertEqual(self.select(['p0/file'], MODE='retry')[1], ['p0', 'p1'])
        self.assertEqual(self.trace.read_text().splitlines(), ['metadata --format-version 1 --offline',
                                                               'metadata --format-version 1'])

    def test_r2_r3_linked_home_external_dependency(self):
        put(self.root / 'real/Cargo.toml', b'')
        (self.root / 'p0').symlink_to('real')
        self.model['packages'].append(dict(id='ext', source='registry+local'))
        self.model['resolve']['nodes'].append(dict(id='ext', deps=[]))
        self.model['resolve']['nodes'][1].update(deps=[dict(pkg='ext'), dict(pkg='id-0')],
                                                 dependencies=['ext', 'id-0'])
        for pkg in self.model['packages']:
            pkg.pop('targets', None)  # No target selection requested.
        self.assertEqual(self.select(['real/deleted'], REPLY=json.dumps(self.model))[1], ['p0', 'p1'])

    def test_r3_r4_git_or_missing_base(self):
        # Git belongs to check_inputs. Exercise the exact values crossing Decides::select.
        with projects.temporary('runs') as world, patch.dict(os.environ, observe.environment(world), clear=True):
            root = world / 'project'
            row = request([])['check']
            base = check_inputs.base_of(root, row)
            self.assertIsNotNone(base)
            self.assertEqual(check_inputs.changed_since(root, row, base), [])
            self.assertIsNone(self.select([]))
            for missing in (None, dict(base, commit='missing')):
                self.assertEqual(self.select(check_inputs.changed_since(root, row, missing))[1], 'whole')
            os.environ['PATH'] = str(self.bin)
            put(self.bin / 'git', b'#!/bin/sh\nexit 9\n', True)
            self.assertEqual(self.select(check_inputs.changed_since(root, row, base))[1], 'whole')
        self.assertFalse(self.trace.exists())

    def test_r4_cargo_failures(self):
        for mode, reason in [('fail', 'failed'), ('killed', 'killed'), ('large', '64 MB'), ('bytes', 'JSON'),
                             ('change', 'changed')]:
            with self.subTest(mode=mode):
                self.trace.unlink(missing_ok=True)
                self.select(['p2/a'], CARGO + ['--test=missing'], warning=reason, MODE=mode)
                self.assertEqual(len(self.trace.read_text().splitlines()), 2 if mode == 'fail' else 1)
        self.select(['p2/a'], warning='cargo metadata', PATH=str(self.root / 'absent'))
        self.select(['p0/a', 'shared'], warning='shared')
        for data in ('help', '', self.env['REPLY'][:-1], self.env['REPLY'] + 'extra', '{}', 'true'):
            self.select(['p0/a'], warning='cargo metadata', REPLY=data)

    def test_r4_incomplete_metadata(self):
        for path in [('packages', 1), ('resolve',), ('resolve', 'nodes', 1), ('resolve', 'nodes', 1, 'deps'),
                     ('resolve', 'nodes', 1, 'deps', 0, 'pkg'), ('packages', 0, 'targets'), ('packages', 0, 'manifest_path')]:
            model = workspace(self.root)
            value = model
            for key in path[:-1]:
                value = value[key]
            value.pop(path[-1])
            self.select(['p0/a'], CARGO + ['--lib'], warning='cargo metadata', REPLY=json.dumps(model))
        for change in (dict(deps=[dict(pkg='missing')]), dict(deps=[], dependencies=['id-0'])):
            model = workspace(self.root)
            model['resolve']['nodes'][1].update(change)
            self.select(['p0/a'], warning='cargo metadata', REPLY=json.dumps(model))

    def test_r4_unseen_cargo(self):
        cases = []
        for bad in (False, True):
            project = self.root / str(bad)
            put(project / 'Cargo.toml', b'bad\n' if bad else b'good\n')
            for n in range(3):
                put(project / f'p{n}/Cargo.toml', b'package\n')
            cases.append(dict(project=project, stdin=json.dumps(request(['p2/a'], fails='p0')),
                              env=dict(HARNESS_MODEL=json.dumps(workspace('/PROJECT'))),
                              **(dict(decides='Cargo.toml', expected_exit=FAIL) if bad else {})))
        with patch.dict(os.environ, PATH=str(self.bin) + os.pathsep + os.environ['PATH']):
            self.assertEqual(unseen.check([DRIVER], cases), 32)


if __name__ == '__main__':
    unittest.main()
