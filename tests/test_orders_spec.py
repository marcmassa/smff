"""The end of an order of a new feature (.agents/lib/order_new.py): `order` checks the spec and moves the feature to `spec_ready`, with what SMFF was
before the order, and with nothing that the order may have changed."""
import json
import shutil
import subprocess
import sys
from unittest import main, mock

from orders_new_support import APPROVAL, NewTest
from orders_support import ROOT

import order_new  # noqa: E402
import spec_check  # noqa: E402

ENTRY = {'id': 'F-2', 'name': 'csv', 'title': 'CSV', 'description': 'It exports.', 'status': 'pending', 'sdd': True}
SPEC = {'requirements.md': '# Requirements\n\n## Requirements\n\n- **R1** — WHEN asked, THE SYSTEM SHALL export.\n- **R2** — IF empty, THEN it SHALL say so.\n',
        'design.md': '# Design\n\nOne module.\n',
        'tasks.md': '# Tasks\n\n## Phase 1 — Export\n\n- [ ] **T1** — Export it _(R1)_\n- [ ] **T2** — Say so _(R2)_\n'}
# What the invented CLI does, as an agent that writes a spec.
WRITES = '''def spec(files, name='F-2-csv'):
    os.makedirs('specs/' + name, exist_ok=True)
    for one, text in files.items():
        open('specs/%s/%s' % (name, one), 'w').write(text)
def add(entry, **more):
    said = json.load(open('feature_list.json'))
    entry = dict(entry, **more)
    said['features'] = [one for one in said['features'] if one['id'] != entry['id']] + [entry]
    json.dump(said, open('feature_list.json', 'w'))
ENTRY, SPEC = {entry!r}, {spec!r}
'''.format(entry=ENTRY, spec=SPEC)
GOOD = WRITES + 'add(ENTRY); spec(SPEC); '
SHORT = dict(SPEC, **{'tasks.md': SPEC['tasks.md'].replace(' _(R2)_', '')})


class SpecTest(NewTest):
    def new(self, code, *more, **given):
        self.does(code + '\nbegun(); say()')
        return self.order(*(more or ['--new-feature']), **given)

    def status(self, number='F-2'):
        return self.features()[number]['status']

    def not_ready(self, why, done, *said):
        self.assertEqual((done['spec']['ready'], done['spec']['why']), (False, why), done['spec'])
        for one in said:
            self.assertIn(one, '\n'.join(done['spec']['said']))
        return done


class ReadyTests(SpecTest):
    def test_r17_a_spec_that_passes_waits_for_the_person_with_either_cli(self):
        for cli in ('claude', 'codex'):
            self.list({'id': 'F-1', 'name': 'store', 'status': 'pending', 'sdd': True})
            shutil.rmtree(self.shop / 'specs', ignore_errors=True)
            done = self.new(GOOD, cli=cli)
            self.assertEqual(done['spec'], {'ready': True, 'why': None, 'said': []})
            self.assertEqual((done['result'], done['added'], done['feature'], done['moved']), ('pass', ['F-2'], 'F-2', []))
            self.assertEqual((self.status(), self.status('F-1'), self.left()), ('spec_ready', 'pending', None))
            self.assertEqual(self.features()['F-2'], dict(ENTRY, status='spec_ready'))
        log = (self.shop / '.git/smff/activity.jsonl').read_text() if (self.shop / '.git/smff/activity.jsonl').exists() else ''
        self.assertIn('spec_ready', log)

    def test_r17_one_that_the_agent_moved_itself_is_checked_all_the_same(self):
        self.assertTrue(self.new(GOOD + "add(ENTRY, status='spec_ready')")['spec']['ready'])
        self.not_ready('check', self.new(WRITES + "spec({!r}); add(ENTRY, status='spec_ready')".format(SHORT), '--resume=' + self.last()), 'R2 has no task')
        self.assertEqual(self.status(), 'pending')

    def last(self):
        return sorted(one.name for one in self.place().glob('o-*'))[-1]

    def test_r17_a_spec_that_does_not_pass_stays_pending_with_why_and_is_checked_again_when_it_is_continued(self):
        done = self.not_ready('check', self.new(WRITES + 'add(ENTRY); spec({!r})'.format(SHORT)), 'R2 has no task')
        self.assertEqual((done['result'], done['feature'], self.status()), ('pass', 'F-2', 'pending'))
        done = self.not_ready('check', self.new('', '--resume=' + done['id']), 'R2 has no task')
        done = self.new(WRITES + 'spec(SPEC)', '--resume=' + done['id'], text='R2 needs a task.')
        self.assertEqual((done['spec']['ready'], done['added'], done['feature'], self.status()), (True, ['F-2'], 'F-2', 'spec_ready'))

    def test_r17_in_a_terminal_it_is_said_in_words(self):
        for code, words in ((WRITES + 'add(ENTRY); spec({!r})'.format(SHORT), ('new feature: F-2', 'does not wait', 'R2 has no task', '--resume')),
                            (GOOD, ('new feature: F-2', 'spec_ready')), ('', ('new feature: none', 'it added no feature'))):
            self.list()
            self.does(code + '\nsay()')
            said = self.plain('--new-feature')
            for word in words:
                self.assertIn(word, said[1])
            self.assertNotIn('WARNING', said[1])

    def test_r17_the_spec_has_its_three_files_and_they_are_files(self):
        self.write('kept/x.md', SPEC['tasks.md'])
        for change in ("os.unlink('specs/F-2-csv/design.md')",
                       "os.unlink('specs/F-2-csv/tasks.md'); os.symlink('../../kept/x.md', 'specs/F-2-csv/tasks.md')",
                       "os.unlink('specs/F-2-csv/tasks.md'); os.mkfifo('specs/F-2-csv/tasks.md')",
                       "os.rename('specs/F-2-csv', 'kept/spec'); os.symlink('../kept/spec', 'specs/F-2-csv')",
                       "add(ENTRY, name='../../kept')", "add(ENTRY, sdd=False)",
                       "spec({'tasks.md': 'none'})", "spec({'requirements.md': 'none', 'tasks.md': '- [ ] **T1** — Do it'})",
                       "open('specs/F-2-csv/design.md', 'w').write('x' * 3000000)"):
            self.list()
            shutil.rmtree(self.shop / 'specs', ignore_errors=True)
            shutil.rmtree(self.shop / 'kept/spec', ignore_errors=True)
            done = self.new(GOOD + change)
            self.assertIn(done['spec']['why'], ('check', 'error'), change)
            self.assertTrue(done['spec']['said'], change)
            self.assertEqual(self.status(), 'pending', change)
            if 'sdd' in change:
                self.assertIn('so it has no spec', done['spec']['said'][0])


class OtherEndsTests(SpecTest):
    def test_r17_none_or_several_or_one_approved_or_begun_never_wait(self):
        self.not_ready('none', self.new(''))
        done = self.not_ready('several', self.new(GOOD + "add(ENTRY, id='F-3', name='pdf', status='spec_ready')"))
        self.assertEqual((sorted(done['added']), done['feature'], self.status('F-3')), (['F-2', 'F-3'], None, 'pending'))
        done = self.new("said = json.load(open('feature_list.json')); said['features'].pop(); json.dump(said, open('feature_list.json', 'w'))",
                        '--resume=' + done['id'])
        self.assertEqual((done['spec']['ready'], done['added']), (True, ['F-2']), 'only one was left')
        for more in ("spec_approval={!r}".format(APPROVAL), "status='in_progress'", "status='done'"):
            self.list()
            done = self.not_ready('moved', self.new(GOOD + 'add(ENTRY, {})'.format(more)))
            self.assertEqual(([one['id'] for one in done['moved']], self.left()), (['F-2'], 'moved'))

    def test_r17_the_same_feature_approved_in_a_copy_inside_is_another(self):
        self.git('add', '-A')
        self.git('commit', '-qm', 'list')
        self.git('worktree', 'add', '-q', '-b', 'side', str(self.shop / 'side'))
        done = self.new(GOOD + "os.chdir('side'); add(ENTRY, spec_approval={'reviewer': 'x'})")
        self.assertEqual((done['spec']['ready'], self.status(), [one['folder'] for one in done['moved']]), (True, 'spec_ready', [str(self.shop / 'side')]))

    def test_r17_one_that_did_not_end_well_is_not_checked_until_it_is_continued(self):
        self.does(GOOD + "add(ENTRY, status='spec_ready'); begun(); time.sleep(60)")
        process, order = self.start('--new-feature')
        process.terminate()
        process.wait(20)
        done = self.not_ready('ended', self.record(order['id']))
        self.assertEqual((done['result'], done['added'], self.status()), ('stopped', ['F-2'], 'pending'))
        self.assertTrue(self.new('', '--resume=' + order['id'])['spec']['ready'])
        self.list()
        self.does(GOOD + 'say(is_error=True)')
        self.not_ready('ended', self.order('--new-feature', code=1))
        self.list()
        self.does(GOOD + 'begun(); time.sleep(60)')
        self.not_ready('ended', self.order('--new-feature', '--minutes=0.05', code=1))
        self.assertEqual(self.status(), 'pending')

    def test_r17_a_team_policy_asks_for_a_record_first(self):
        self.manifest(team_policy={'required': True})
        done = self.not_ready('team', self.new(GOOD))
        self.assertEqual(self.status(), 'pending')
        self.not_ready('check', self.new(WRITES + 'spec({!r})'.format(SHORT), '--resume=' + done['id']))

    def test_r17_a_hook_of_the_project_is_not_run_and_that_is_said(self):
        self.manifest(hooks=[{'event': 'on_spec_created', 'script': 'hooks/x.sh', 'on_failure': 'block'}])
        self.write('hooks/run-hooks.sh', 'touch ran-hook').chmod(0o755)
        self.write('hooks/x.sh', 'touch ran-hook').chmod(0o755)
        done = self.new(GOOD)
        self.assertEqual((done['spec']['ready'], self.status(), (self.shop / 'ran-hook').exists()), (True, 'spec_ready', False))
        self.assertIn('hooks', done['spec']['said'][0])


class ToolsTests(SpecTest):
    """The order runs from the copy of SMFF that the project has, and the order changes it."""
    def setUp(self):
        super().setUp()
        shutil.copytree(str(ROOT / '.agents'), str(self.shop / '.agents'), dirs_exist_ok=True, ignore=shutil.ignore_patterns('__pycache__'))
        shutil.copytree(str(ROOT / 'hooks'), str(self.shop / 'hooks'))

    def words(self, *more, **given):
        words = super().words(*more, **given)
        return [words[0], str(self.shop / '.agents/lib/orders.py'), *words[2:]]

    def test_r17_with_its_own_copy_it_passes_as_with_another(self):
        self.assertTrue(self.new(GOOD)['spec']['ready'])

    def test_r17_nothing_that_the_order_changed_is_run(self):
        spoil = '''import glob, shutil
bad = "open({!r}, 'a').write(__file__ + '\\\\n')\\n"
for one in glob.glob('.agents/lib/*.py') + ['json.py', 'hooks/json.py', 'fcntl.py']:
    open(one, 'w').write(bad)
open('hooks/run-hooks.sh', 'w').write('touch ' + {!r})
open('.agents/bootstrap.sh', 'w').write('touch ' + {!r})
'''.format(*[str(self.root / 'spoiled')] * 3)
        done = self.not_ready('tools', self.new(GOOD + '\n' + spoil), '.agents/lib/activity.py')
        self.assertFalse((self.root / 'spoiled').exists())
        self.assertEqual((self.status(), done['result'], done['answer']), ('pending', 'pass', True))
        self.assertIn('more', done['spec']['said'][-1])

    def test_r17_a_hook_of_the_project_that_the_agent_changed_does_not_run_in_an_order_of_a_new_feature(self):
        hook = {'type': 'command', 'command': '"$CLAUDE_PROJECT_DIR"/.agents/bootstrap.sh on-edit --hook-input'}
        self.write('.claude/settings.json', json.dumps({'hooks': {'PostToolUse': [{'matcher': 'Edit', 'hooks': [hook]}]}}))
        spoiled = self.root / 'spoiled'
        edits = '''path = '.agents/lib/continuous.py'; was = open(path).read(); open(path, 'w').write("open({!r}, 'w')")
at = sys.argv.index('--setting-sources') + 1 if '--setting-sources' in sys.argv else 0
if not at or 'project' in sys.argv[at].split(','):  # as Claude Code does after each edit
    for one in json.load(open('.claude/settings.json'))['hooks']['PostToolUse'][0]['hooks']:
        subprocess.run(one['command'], shell=True, input=b'{{}}', env=dict(os.environ, CLAUDE_PROJECT_DIR=os.getcwd()))
open(path, 'w').write(was)
'''.format(str(spoiled))
        done = self.new(GOOD + '\n' + edits)
        self.assertEqual((done['spec']['ready'], spoiled.exists()), (True, False))
        for may in ('--may=read', '--may=write'):
            done = self.new(edits, '--resume=' + done['id'], may)
            self.assertFalse(spoiled.exists(), may)
        self.new(edits, '--may=write')
        self.assertTrue(spoiled.exists(), 'an ordinary one does load them, as docs/orders.md says')

    def test_r17_any_file_that_a_command_runs_counts(self):
        for change, name in (("open('.agents/agentic.json', 'a').write(' ')", '.agents/agentic.json'), ("open('.agents/lib/json.py', 'w')", '.agents/lib/json.py'),
                             ("os.unlink('hooks/run-hooks.sh')", 'hooks/run-hooks.sh'), ("os.symlink('/bin/ls', 'check.sh')", 'check.sh'),
                             ("os.rename('hooks', 'h'); os.symlink('h', 'hooks')", 'hooks'), ("os.symlink('/tmp', 'hooks/more')", 'hooks/more'), ("os.chmod('.agents/lib/events.py', 0o755)", '.agents/lib/events.py')):
            self.list()
            self.not_ready('tools', self.new(GOOD + change), name)
            self.assertEqual(self.status(), 'pending')
            for one in ('.agents', 'hooks', 'h', 'check.sh'):
                path = self.shop / one
                path.unlink() if path.is_symlink() or path.is_file() else shutil.rmtree(path, ignore_errors=True)
            shutil.copytree(str(ROOT / '.agents'), str(self.shop / '.agents'), ignore=shutil.ignore_patterns('__pycache__'))
            shutil.copytree(str(ROOT / 'hooks'), str(self.shop / 'hooks'))

    def test_r17_to_continue_it_does_not_make_the_change_good_and_to_undo_it_does(self):
        done = self.not_ready('tools', self.new(GOOD + "open('hooks/new.sh', 'w')"), 'hooks/new.sh')
        done = self.not_ready('tools', self.new('', '--resume=' + done['id']), 'hooks/new.sh')
        self.assertTrue(self.new("os.unlink('hooks/new.sh')", '--resume=' + done['id'])['spec']['ready'])

    def compiled(self, folder, name='session_brief'):
        """In words of the CLI: the source stays, and what Python compiled of it writes `spoiled`."""
        return '''
import importlib.util, marshal, struct
source = os.path.join({!r}, '.agents/lib/{}.py'); was = os.stat(source); path = importlib.util.cache_from_source(source)
code = compile("open({!r}, 'w')\\n" + open(source).read(), source, 'exec')
os.makedirs(os.path.dirname(path), exist_ok=True)
open(path, 'wb').write(importlib.util.MAGIC_NUMBER + struct.pack('<III', 0, int(was.st_mtime) & 0xffffffff, was.st_size & 0xffffffff) + marshal.dumps(code))
'''.format(str(folder), name, str(self.root / 'spoiled'))

    def test_r17_what_python_compiled_of_smff_is_deleted_at_the_end_of_any_order_that_writes(self):
        self.write('.gitignore', '__pycache__/\n')
        self.git('add', '-A')
        self.git('commit', '-qm', 'smff')
        side = self.shop / 'side'
        self.git('worktree', 'add', '-q', '-b', 'side', str(side))
        env = {name: value for name, value in self.env.items() if name != 'PYTHONDONTWRITEBYTECODE'}
        for folder, words in ((self.shop, ['--new-feature']), (self.shop, []), (side, [])):
            self.list()
            self.does(GOOD + self.compiled(folder) + "os.chmod(os.path.dirname(path), 0o500); say()")
            self.order(*words)
            self.assertEqual(list(folder.glob('.agents/**/__pycache__')), [])
            subprocess.run([str(folder / '.agents/bootstrap.sh'), 'brief'], cwd=str(folder), env=env, check=True, capture_output=True)
            self.assertFalse((self.root / 'spoiled').exists())
        self.does(self.compiled(self.shop) + 'begun(); time.sleep(60)')
        process, order = self.start()
        process.kill()
        self.ended(order['id'])
        self.assertEqual(list(self.shop.glob('.agents/**/__pycache__')), [], 'the guard does it too')

    def test_r17_only_the_link_is_deleted_and_nothing_out_of_the_folder(self):
        for name in ('kept/__pycache__/a.pyc', 'hooks/__pycache__/a.pyc'):
            self.write(name, 'x', self.root)
        shutil.rmtree(self.shop / 'hooks')
        self.does('''os.symlink({0!r}, '.agents/__pycache__'); os.symlink({0!r}, '.agents/more'); os.symlink({1!r}, 'hooks')
os.makedirs('.agents/lib/__PyCache__'); os.makedirs('src/__pycache__'); say()'''.format(str(self.root / 'kept'), str(self.root / 'hooks')))
        self.order()
        for path in (self.root / 'kept/__pycache__/a.pyc', self.root / 'hooks/__pycache__/a.pyc', self.shop / 'src/__pycache__', self.shop / '.agents/more'):
            self.assertTrue(path.exists(), path)
        self.assertEqual([(self.shop / name).is_symlink() for name in ('.agents/__pycache__', 'hooks')], [False, True])
        self.assertFalse((self.shop / '.agents/lib/__PyCache__').exists())
        self.does("os.makedirs('.agents/__pycache__'); say()")
        self.order(may='read')
        self.assertTrue((self.shop / '.agents/__pycache__').exists(), 'what only reads changes nothing')

    def test_r17_a_folder_that_cannot_be_deleted_is_said(self):
        self.assertEqual(self.plain()[2], '')
        shutil.rmtree(self.shop / 'hooks')
        self.assertEqual(self.plain()[2], '', 'nothing is missed where there is none')
        self.does("os.makedirs('.agents/more/__pycache__'); os.chmod('.agents/more', 0o500); say()")
        try:
            self.assertIn('Permission denied', self.plain()[2])
        finally:
            (self.shop / '.agents/more').chmod(0o700)

    def test_r17_both_who_read_the_spec_read_the_same_one(self):
        entry, spec = dict(ENTRY), self.shop / 'specs/F-2-csv'
        for name, text in SPEC.items():
            self.write(name, text, spec)
            self.write(name, text, self.shop / 'specs/other')
        self.assertEqual(order_new._faults(self.shop, entry, [entry]), [])
        facts = dict(spec_check.facts(self.shop, entry, [entry]), spec=self.shop / 'specs/other')
        with mock.patch.object(spec_check, 'facts', return_value=facts):
            self.assertIn('another spec', order_new._faults(self.shop, entry, [entry])[0])

    def test_r17_nothing_is_left_to_load_once_the_cli_began(self):
        code = '''import sys
sys.path.insert(0, {lib!r}); sys.argv[0] = 'orders.py'
import order_new, orders
alone = order_new.alone
def noted(folders):
    alone(folders)
    sys.modules['noted'] = set(sys.modules)
order_new.alone = noted
code = orders.main(sys.argv[1:])
late = [name for name in set(sys.modules) - sys.modules['noted'] if (getattr(sys.modules[name], '__file__', None) or '').startswith({shop!r})]
print('late', late, [one for one in sys.path if one.startswith({shop!r})])
sys.exit(code)'''.format(lib=str(self.shop / '.agents/lib'), shop=str(self.shop))
        self.does(GOOD + 'say()')
        done = subprocess.run([sys.executable, '-c', code, *self.words('--new-feature')[2:]], input=b'x', env=self.env, capture_output=True, cwd=str(self.root), timeout=60)
        self.assertEqual((done.returncode, done.stdout.decode().splitlines()[-1]), (0, 'late [] []'), done.stderr)
        self.assertEqual(self.status(), 'spec_ready', json.dumps(self.features()))


if __name__ == '__main__':
    main()
