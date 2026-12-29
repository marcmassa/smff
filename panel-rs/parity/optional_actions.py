"""Both panels, the same temporary repository. The only agents on PATH are recorders."""
import json
import os
from pathlib import Path
import shlex
import shutil
import sys
import time
import unittest
from unittest.mock import patch

from act import Base, Pipe, write
from reads import ROOT
from queue_checks import wait_for
import panel_actions
import panel_orders
import panel_add
import panel_create
import order_new
import order_record

with patch.dict(os.environ, SMFF_TEST_PLACE='temporary'):
    from orders_support import CLAUDE_HELP, CODEX_HELP, CLI, THREAD

SYSTEM_PS = __name__ == '__main__' and '--system-ps' in sys.argv
if SYSTEM_PS:
    sys.argv.remove('--system-ps')

# The sandbox does not permit ps. Describe only this fixture's recorded children.
PS = r"""
import json, os, sys, time
from pathlib import Path
home = Path.home()
def present(pid):
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False
def stamp():
    return (home / 'stamp').read_text()
args = sys.argv[1:]
if args[:2] == ['-o', 'lstart=']:
    if present(int(args[-1])):
        print(stamp())
elif args[0] == '-ww':
    print('python3 ORDERS --json')
elif args[0] == '-ax':
    parent = os.getppid()
    print(parent, 1, parent, 'S', stamp())
    if (home / 'calls').exists():
        for line in (home / 'calls').read_text().splitlines():
            item = json.loads(line)
            if present(item['pid']) and not (home / str(item['pid'])).exists():
                print(item['pid'], 1, item['group'], 'S', stamp())
""".replace('ORDERS', str(ROOT / '.agents/lib/orders.py'))


class Optional(Base):
    def setUp(self):
        # Simulate the person for these fake orders even when the suite is
        # itself running inside a real order. Restore the caller on cleanup.
        env = patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop('SMFF_ORDER', None)
        super().setUp()
        # Pin the stub path before both servers (including the first probe).
        for name, help_text in [('claude', CLAUDE_HELP), ('codex', CODEX_HELP)]:
            write(self.home / (name + '.help'), help_text)
            cli = CLI.format(python=sys.executable, ran=str(self.home), thread=THREAD)
            cli = cli.replace('dict(name=name,', "dict(pipe=__import__('stat').S_ISFIFO(os.fstat(0).st_mode), name=name,")
            write(self.tools / name, cli).chmod(0o755)
        write(self.home / 'stamp', time.strftime('%a %b %d %H:%M:%S %Y', time.gmtime()))
        if not SYSTEM_PS or self._testMethodName == 'test_change_during_command_startup':
            write(self.tools / 'ps', '#!' + sys.executable + '\n' + PS).chmod(0o755)
        self.does = write(self.home / 'does.py', 'begun()\nsay()\n')
        self.calls = self.home / 'calls'
        self.mine = self.root / '.git/smff/orders'
        projects = self.decisions.projects
        self.orders = panel_orders.Part(projects, self.decisions)
        self.create = panel_create.Part(projects, self.orders)
        looks = panel_add.Looks(projects, self.create)
        self.actions = panel_actions.Actions(looks.listed, looks.check, looks.ended, looks.add)
        self.actions.apart.update(self.create.apart)
        self.addCleanup(self.orders.wait)
        self.addCleanup(self.orders.stop)
        self.addCleanup(self.create.stop)
        self.addCleanup(looks.stop)
        self.addCleanup(self.actions.stop)
        self.refresh()
        self.order = dict(action='order', project=self.project, folder=self.project, feature='', cli='claude',
                          minutes='1', may='read', text='Read a café. $(touch never)\nThen reply.')
        self.new = {k: v for k, v in self.order.items() if k not in ('may', 'feature')} | dict(action='order-new')

    def refresh(self):
        self.decisions.projects.data()
        self.pipe.get('/data')

    def preview(self, req, status=200):
        got, said = self.match(req)
        self.assertEqual(got, status, said)
        return said

    def send(self, req, change=lambda: None, state='pass', pipe=None):
        pipe = pipe or self.pipe
        code, shown = pipe.post(req)
        self.assertEqual(code, 200, shown)
        change()
        ticket = shown['code']
        status, reply = pipe.post(dict(codes=[ticket]))
        self.assertEqual(status, 200, reply)
        row = pipe.finish(ticket, timeout=150 if req['action'] == 'create-finish' else 45)
        self.assertEqual(row['state'], state, (row.get('why'), str(row.get('output'))[:350]))
        return row

    def prior(self, **fields):
        name = 'o-1700000000000-abcdef'
        write(self.mine / name / 'order.json', dict(cli='claude', session=THREAD, folder='.', result='pass',
              id=name, pid=9999, may='read', new=False, feature=None) | fields)
        return dict(project=self.project, action='order-more', order=name, may='read', minutes='2', text='Continue.')


class Orders(Optional):
    def test_preview_and_refusals(self):
        self.preview(self.order | dict(feature='F-1'))
        self.preview(self.order | dict(cli='codex', may='write'))
        self.assertEqual(self.preview(self.new)['text'], order_new.whole(self.new['text'].encode(), order_new.brief(self.project)).decode())
        for fields in [dict(folder='/'), dict(project='/'), dict(cli='shell'), dict(may='all'), dict(feature='else'),
                       dict(minutes='0'), dict(minutes='1441'), dict(minutes='nan'), dict(text=''), dict(extra='yes')]:
            self.preview(self.order | fields, 409)
        more = self.prior()
        self.preview(more)
        self.preview(more | dict(order='../other'), 409)
        stop = dict(project=self.project, action='order-stop', order=more['order'])
        self.assertEqual(self.preview(stop, 409)['why'], 'over')
        self.prior(session=None)
        self.assertEqual(self.preview(more, 409)['why'], 'session')
        self.prior(why='left')
        self.preview(stop)
        self.assertEqual(self.preview(self.order, 409)['why'], 'order')
        self.assertFalse(self.calls.exists())

    def test_no_module_no_address_or_action(self):
        pipe = Pipe(self, self.root, home=self.root)
        for action in ('order', 'order-new', 'order-more', 'order-stop', 'create', 'create-agree', 'create-own', 'create-finish'):
            self.assertEqual(pipe.post(dict(project=self.project, action=action)), [409, dict(why='action')])
        for path in ('/orders','/order','/place','/create'):
            self.assertIsNone(pipe.get(path))

    def test_installing_one_module_does_not_enable_the_other(self):
        catalogue = '.agents/schemas/modules.json'
        modules = json.loads((ROOT / catalogue).read_text())['modules']
        more = self.prior()
        for name in ('create', 'orders'):
            home = self.home / name
            for file in (catalogue, *modules[name]['paths']):
                write(home / file, (ROOT / file).read_bytes())
            pipe = Pipe(self, self.root, home=home)
            pipe.get('/data')
            if name == 'create':
                self.assertIsNotNone(pipe.get('/create'))
                self.assertIsNone(pipe.get('/orders'))
                self.assertIsNone(pipe.get('/order', self.project, more['order']))
                self.assertEqual(pipe.post(self.order), [409, dict(why='action')])
            else:
                self.assertIsNotNone(pipe.get('/order', self.project, more['order']))
                self.assertIsNone(pipe.get('/create'))
                self.assertIsNone(pipe.get('/place', self.project))
                self.assertEqual(pipe.post(self.order)[0], 200)
                self.assertEqual(pipe.post(dict(action='create-own', project=self.project)), [409, dict(why='action')])

    def test_no_permission_no_start(self):
        write(self.tools / 'claude', '#!/bin/sh\necho old\n')
        for data in (self.order, self.new, self.prior()):
            self.assertEqual(self.preview(data, 409)['why'], 'cli')

    def test_link_cannot_supply_a_new_brief_or_a_resume_folder(self):
        value = write(self.home / 'secret', 'outside the project')
        link = self.root / 'progress/current.md'
        link.parent.mkdir(exist_ok=True)
        link.symlink_to(value)
        status, said = self.pipe.post(self.new)
        self.assertNotIn('outside the project', str(said))
        self.assertEqual(status, 409)
        link.unlink()
        (self.home / 'alias').symlink_to(self.root)
        self.assertEqual(self.pipe.post(self.prior(folder=str(self.home / 'alias')))[0], 409)
        self.assertFalse(self.calls.exists())

    def test_another_projects_linked_refs_cannot_block_a_preview(self):
        other = self.home / 'elsewhere'
        (other / '.git').mkdir(parents=True)
        (other / '.git/refs').symlink_to(self.home / 'offline')
        write(self.kept, dict(version=1, projects=[self.project, str(other)]))
        code, shown = self.pipe.post(self.order)
        self.assertEqual(code, 200, shown)

    def test_cannot_resume_a_record_skipped_by_the_page(self):
        req = self.prior()
        # Keep valid JSON so a reader with a higher limit would authorize it.
        path = self.mine / req['order'] / 'order.json'
        path.write_bytes(path.read_bytes().ljust(8000001, b' '))
        self.assertIsNone(self.pipe.get('/order', self.project, req['order']))
        self.assertEqual(self.pipe.post(req)[0], 409)

    def test_cli_settings_are_part_of_the_confirmation(self):
        for cli, name in [('claude', '.claude/settings.json'), ('codex', '.codex/config.toml')]:
            self.send(self.order | dict(cli=cli, may='write'), lambda: write(self.root / name, ''), 'refused')
        self.assertFalse(self.calls.exists())

    def test_project_program_cannot_supply_help(self):
        bad = write(self.root / 'bin/claude', '#!/bin/sh\n: > "$HOME/unsafe"\nexit 1\n')
        bad.chmod(0o755)
        link = self.home / 'links/claude'
        link.parent.mkdir()
        link.symlink_to(bad)
        path = os.pathsep.join(map(str, (link.parent, bad.parent, self.tools, '/usr/bin', '/bin')))
        pipe = Pipe(self, self.root, PATH=path)
        pipe.get('/data')
        self.assertEqual(pipe.post(self.order)[0], 200)
        self.assertFalse((self.home / 'unsafe').exists())

    def test_preview_help_reaps_writers(self):
        tool = self.tools / 'claude'
        write(tool, tool.read_text().replace("if '--help' in sys.argv:", """if '--help' in sys.argv:
    child = subprocess.Popen(['/bin/sleep', '8'])
    with open(os.path.join(ran, 'writer'), 'w') as f:
        print(child.pid, file=f)
"""))
        self.assertEqual(self.pipe.post(self.order)[0], 200)
        pid = int((self.home / 'writer').read_text())
        def done():
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return True
        try:
            wait_for(done, 2)
        finally:
            if not done():
                os.kill(pid, 9)

    def test_cli_receives_a_pipe_even_for_long_prompts(self):
        data = self.new | dict(text='A' * 59000)
        shown = self.preview(data)
        self.wait_end(self.send(data)['result']['id'])
        [call] = self.calls.read_text().splitlines()
        self.assertTrue(json.loads(call)['pipe'])
        self.assertEqual(json.loads(call)['text'], shown['text'])

    def test_record_replaced_before_the_cli_is_refused(self):
        real = shlex.quote(shutil.which('git'))
        write(self.tools / 'git', """#!/bin/sh
case "$*" in
    *" config --list -z")
        for file in "$HOME"/shop/.git/smff/orders/o-*/text; do
            test -f "$file" && echo changed > "$file"
        done ;;
esac
exec """ + real + ' "$@"\n').chmod(0o755)
        result = self.send(self.order, state='refused')
        self.assertEqual(result['why'], 'changed')
        self.assertFalse(self.calls.exists())
        [path] = self.mine.glob('o-*/order.json')
        self.assertEqual(json.loads(path.read_text())['result'], 'fail')

    def test_command_help_cannot_leave_a_child(self):
        tool = self.tools / 'claude'
        write(tool, tool.read_text().replace("if '--help' in sys.argv:", """if '--help' in sys.argv:
    if os.getcwd() == '/' and os.environ.get('PANEL_HELP_FIXTURE'):
        subprocess.Popen([sys.executable, '-B', '-c', 'import time; time.sleep(1);open(' + repr(ran+'/stray') + ',"w").close()'])
"""))
        pipe = Pipe(self, self.root, PANEL_HELP_FIXTURE='1')
        pipe.get('/data')
        self.wait_end(self.send(self.order, pipe=pipe)['result']['id'])
        time.sleep(1.1)
        self.assertFalse((self.home / 'stray').exists())

    def test_changed_during_cli_help(self):
        tool = self.tools / 'claude'
        replacement = write(self.home / 'replacement', tool.read_text())
        replacement.chmod(0o755)
        write(tool, '#!/bin/sh\n: > "$HOME/help-started"\nwhile test -e "$HOME/replacement"; do sleep .05; done\ncat "$HOME/claude.help"\n')
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(1) as pool:
            result = pool.submit(self.pipe.post, self.order)
            try:
                wait_for((self.home / 'help-started').exists)
            finally:
                replacement.replace(tool)
            self.assertEqual(result.result(), [409, dict(why='changed')])

    def test_change_during_command_startup(self):
        # The command asks ps before generating the prompt again.
        with (self.tools / 'ps').open('a') as file:
            file.write('\nif args[:2] == ["-o","lstart="]:\n    (home / "late").write_text("different")\n')
        link = self.root / 'progress/current.md'
        write(link, 'as confirmed')
        os.link(link, self.home / 'late')
        row = self.send(self.new, state='refused')
        self.assertEqual(row['why'], 'changed')
        self.assertFalse(self.calls.exists())

    def via_python(self, req):
        code = self.actions.confirm(req)['code']
        self.actions.run([code])
        wait_for(lambda: self.actions.one(code)['state'] != 'running', 25)
        row = self.actions.one(code)
        self.assertEqual(row['state'], 'pass', row)
        return row

    def test_agent_arguments_against_the_reference(self):
        for req in (self.order, self.new, self.order | dict(cli='codex', may='write')):
            row = self.via_python(req)
            self.wait_end(row['result']['id'])
            before = json.loads(self.calls.read_text().splitlines()[-1])
            self.wait_end(self.send(req)['result']['id'])
            after = json.loads(self.calls.read_text().splitlines()[-1])
            def normalized(item):
                words = item['words'][:]
                for arg in ('--session-id', '-o'):
                    if arg in words:
                        words[words.index(arg)+1] = 'unique'
                return item['text'], item['folder'], words
            self.assertEqual(normalized(after), normalized(before))

    def test_order_accepts_stable_link_and_rechecks_its_target(self):
        target = write(self.home / 'shared', 'first')
        (self.root / '.agents/alias').symlink_to(target)
        data = self.order | dict(minutes='5')
        self.assertEqual(self.preview(data)['minutes'], 5)
        self.send(data, lambda: write(target, 'changed'), 'refused')
        self.assertFalse(self.calls.exists())

    def test_seal_covers_cli_brief_and_session(self):
        self.send(self.new, lambda: write(self.root / 'progress/current.md', 'changed'), 'refused')
        self.send(self.prior(), lambda: self.prior(session='0' + THREAD[1:-1] + '1'), 'refused')
        def change():
            with (self.tools / 'claude').open('a') as file:
                file.write('\n# different\n')
        self.send(self.order, change, 'refused')
        self.assertFalse(self.calls.exists())

    def wait_end(self, name):
        def read():
            try:
                row = json.loads((self.mine / name / 'order.json').read_text())
                return row if row['result'] != 'running' else None
            except (FileNotFoundError, ValueError):
                return None
        return wait_for(read, 25)

    def test_actual_input_permissions_and_resume(self):
        for req in (self.order, self.new, self.order | dict(cli='codex', may='write')):
            shown = self.preview(req)
            row = self.send(req)
            name = row['result']['id']
            self.wait_end(name)
            called = json.loads(self.calls.read_text().splitlines()[-1])
            self.assertEqual(called['text'], shown['text'])
            self.assertNotIn(req['text'], ' '.join(called['words']))
            self.assertEqual(called['folder'], self.project)
            self.assertEqual(called['env']['SMFF_ORDER'], name)
            self.assertIn('plan' if req == self.order else 'workspace-write' if req['cli']=='codex' else 'acceptEdits',
                          called['words'])
        more = dict(action='order-more', order=name, project=self.project, text='Continue.', may='read', minutes='2')
        self.preview(more)
        self.wait_end(self.send(more)['result']['id'])
        last = json.loads(self.calls.read_text().splitlines()[-1])
        self.assertIn('resume', last['words'])
        self.assertIn('read-only', last['words'])

    def slow(self, start=None, *, deadline=False, **fields):
        (self.home / 'began').unlink(missing_ok=True)
        write(self.does, """def end(*_):
    # ps excludes zombies. The parent still has to wait for this PID.
    open(os.path.join(ran, str(os.getpid())), 'w').close()
    sys.exit(0)
signal.signal(signal.SIGTERM, end)
begun()
time.sleep(22)
""")
        one = (start or self.send)(self.order | fields)
        if deadline:
            return one['result']
        wait_for((self.home / 'began').exists)
        return one['result']['id']

    def gone(self, pid=None):
        pid = pid or json.loads(self.calls.read_text().splitlines()[-1])['pid']
        def reaped():
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return True
        wait_for(reaped)

    def test_order_stop_and_folder_lock(self):
        name = self.slow()
        self.assertEqual(self.preview(self.order, 409)['why'], 'order')
        stop = dict(action='order-stop', order=name, project=self.project)
        self.preview(stop)
        self.send(stop)
        self.assertEqual(self.wait_end(name)['result'], 'stopped')
        self.gone()

    def test_panels_can_stop_each_others_orders(self):
        for begin, end in [(self.send, self.via_python), (self.via_python, self.send)]:
            name = self.slow(start=begin)
            self.preview(self.order, 409)
            end(dict(action='order-stop', order=name, project=self.project))
            self.assertEqual(self.wait_end(name)['result'], 'stopped')
            self.gone()

    def test_deadline_while_the_pipe_is_full(self):
        tool = self.tools / 'claude'
        write(tool, tool.read_text().replace('text = sys.stdin.buffer.read()', "text = b''"))
        self.deadline(text='x'*60000)

    def test_deadline(self):
        self.deadline()

    def deadline(self, **fields):
        row = self.slow(deadline=True, minutes='0.05', **fields)
        self.assertEqual(self.wait_end(row['id'])['result'], 'limit')
        self.gone(row['child']['pid'])

    def test_shutdown(self):
        name = self.slow()
        self.pipe.child.stdin.close()
        self.pipe.child.wait(25)
        self.assertEqual(self.wait_end(name)['why'], 'panel')
        self.gone()

    def test_panel_death(self):
        name = self.slow()
        self.pipe.child.kill()
        self.pipe.child.wait(5)
        self.assertEqual(self.wait_end(name)['why'], 'panel')
        self.gone()


if __name__ == '__main__':
    unittest.main()
