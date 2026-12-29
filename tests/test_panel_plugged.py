"""The views that other modules add to the panel (`plugged` of .agents/lib/panel.py and `plug` of .agents/panel/play.js), with their module and
without it: what is served, what the page asks for and what it shows, from two installations by `export`."""
import http.client
import json
import re
import shutil
import signal
import subprocess
import sys
from types import SimpleNamespace
from unittest import TestCase, main, mock

from m1_support import ROOT, RepositoryTest
from panel_page import PageTest, said, under
from test_panel_button import SERVED
from test_panel_page import MORE, OWN, PLUGGED, asked, words
from test_panel_server import ServedTest, ServerTest

import optional  # noqa: E402
import panel  # noqa: E402
import panel_create  # noqa: E402
import panel_measures  # noqa: E402
import panel_orders  # noqa: E402

FOLDER = ROOT / '.agents/measures'
LOADED = SERVED.replace("await import('./app.js');", r'''
Object.defineProperty(globalThis, 'navigator', { value: { languages: [input.language] }, configurable: true });
globalThis.cancelAnimationFrame = () => {};
const got = [];
const ask = globalThis.fetch;
globalThis.fetch = async (path, given) => { const answer = await ask(path, given); got.push([path, answer.status]); return answer; };
const index = await (await really.fetch(input.address)).text();
for (const [, path] of index.matchAll(/<script type="module" src="([^"]+)"/g)) await import(`.${path}`);
const until = async (ready) => { for (let turn = 0; turn < 500 && !ready(); turn += 1) await new Promise((done) => { really.wait(done, 20); }); return ready(); };
const loaded = () => !JSON.stringify(shown('view')).includes('"whole"') && shown('view').length > 2;
/** Each view that the bar has, once it has its data. */
async function views() {
  const found = [];
  const links = (tree) => (Array.isArray(tree) ? [...(tree[0] === 'a' ? [tree] : []), ...tree.slice(2).flatMap(links)] : []);
  for (const [, { href }, name] of links(shown('bar'))) {
    const asked = got.length;
    location.hash = href; heard.hashchange[0]();
    await until(() => got.slice(asked).some(([path]) => path === '/data') && loaded());
    await until(() => !/Reading|Leyendo/.test(JSON.stringify(shown('view'))));
    found.push([name, shown('view')]);
  }
  return found;
}
if (!await until(loaded)) throw new Error(JSON.stringify(shown('view')));
''')


class AddedTests(ServedTest):
    """The server of this checkout, which has them all."""

    def test_r20_the_files_of_an_installed_module_are_served_with_the_rules_of_the_panel(self):
        for path in [*FOLDER.iterdir(), *(ROOT / '.agents/orders').iterdir()]:
            there = '/{}/{}'.format(path.parent.name, path.name)
            code, headers, body = self.ask(there, secret=None)
            self.assertEqual((code, body), (200, path.read_bytes()), path.name)
            self.assertEqual(headers['Content-Type'], 'text/{}; charset=utf-8'.format('css' if path.suffix == '.css' else 'javascript'))
            self.assertEqual({name: headers[name] for name in panel.HEADERS}, panel.HEADERS)
            self.assertEqual(self.ask(there, Host='evil.example')[0], 403)
        for path in ('/measures/', '/measures/../panel/app.js', '/measures/%2e%2e/panel/app.js', '/measures//measures.js', '/measures/measures.js/', '/chart.css',
                     '/measures.js', '/panel/app.js', '/lib/panel.py', '/measures/panel_measures.py', '/measures/chart.css%00', '/measures\\chart.css'):
            self.assertEqual(self.ask(path)[::2], (404, b''), path)

    def test_r20_a_file_that_is_a_link_hidden_or_of_another_kind_is_not_served(self):
        for name in ('page.js', '.hidden.js', 'notes.md'):
            self.write('more/' + name, 'x', self.root)
        (self.root / 'more/link.js').symlink_to('/etc/hosts')
        self.write('panel/index.html', '', self.root)
        with mock.patch.object(panel, 'FILES', self.root):
            self.assertEqual({address: path.name for address, (path, _) in panel.served(['more']).items()}, {'/': 'index.html', '/more/page.js': 'page.js'})

    def test_r20_the_page_names_the_files_of_the_module_before_its_own_script(self):
        body = self.ask('/')[2].decode()
        self.assertEqual(re.findall(r'<script type="module" src="([^"]*)"', body), ['/measures/measures.js', '/measures/text-measures.js', '/orders/order-parts.js', '/orders/orders.js',
                                                                                   '/orders/text-orders.js', '/create/create.js', '/create/text-create.js', '/app.js'])
        self.assertEqual(re.findall(r'href="([^"]*)"', body)[-3:], ['/measures/chart.css', '/orders/orders.css', '/create/create.css'])
        whole = (ROOT / '.agents/panel/index.html').read_text(encoding='utf-8')
        self.assertEqual(re.sub(r'(?m)^<(?:link|script) [^\n]*"/(?:measures|orders|create)/.*\n', '', body), whole, 'and nothing else changes')

    def test_r20_the_catalogue_names_each_file_of_the_folder_of_a_module(self):
        for name in panel.PLUGGED:
            files = {path.relative_to(ROOT).as_posix() for path in (ROOT / '.agents' / name).iterdir()}
            self.assertEqual(files - set(optional.catalogue()[name]['paths']), set(), 'without one of them it is not installed, and check.sh says which')

    def test_r20_an_address_of_a_module_takes_no_place_of_the_panel(self):
        added = {address for one in panel.PLUGGED.values() for address in one.DATA}
        self.assertEqual(added, {'/measures', '/orders', '/order', '/create', '/place'})
        text = (ROOT / '.agents/lib/panel.py').read_text(encoding='utf-8')
        self.assertEqual({address for address in added if "'{}'".format(address) in text}, set())

    def test_r20_a_module_is_added_only_when_it_has_a_view_and_is_whole(self):
        self.assertEqual(panel.plugged(), {'measures': panel_measures, 'orders': panel_orders, 'create': panel_create})
        entries = {'measures': {'paths': ['.agents/lib/panel_measures.py']}, 'orders': {'paths': ['.agents/lib/panel_orders.py']}, 'fleet': {'paths': ['.agents/lib/fleet.py']}}
        there = {'measures': SimpleNamespace(DATA={})}
        with mock.patch.object(optional, 'catalogue', return_value=entries), mock.patch.object(optional, 'report', side_effect=lambda name, file: there.get(name)) as report:
            self.assertEqual(panel.plugged(), there)
        self.assertEqual([call.args for call in report.call_args_list], [('measures', 'panel_measures'), ('orders', 'panel_orders')])


class AloneTests(TestCase):
    def test_r20_the_panel_has_every_word_and_every_style_that_it_uses_without_another_module(self):
        known, (keys, starts) = set(words(OWN)['es']), asked(OWN)
        self.assertEqual(keys - known, set())
        self.assertEqual([start for start in starts if not any(key.startswith(start) for key in known)], [])
        for name in PLUGGED:
            self.assertIn('view.' + name, set(words()['es']) - known)
        self.assertEqual([name for name, text in OWN.items() if name.endswith('.js') and re.search(r"from '\./[^']*'", text) and any(
            one not in OWN for one in re.findall(r"from '\./([^']*)'", text))], [])
        other = {one for files in MORE for name, text in files.items() if name.endswith('.css') for one in re.findall(r'\.([a-z][\w-]*)(?=[^{}]*\{)', text)}
        ours = {one for name, text in OWN.items() if name.endswith('.css') for one in re.findall(r'\.([a-z][\w-]*)(?=[^{}]*\{)', text)}
        drawn = {one for name, text in OWN.items() if name.endswith('.js') and name != 'chart.js' for said in re.findall(r"\bel\('\w+\.([\w.-]+)'|\bclass: '([\w -]+)'", text)
                 for one in re.split(r'[. ]', ''.join(said))}  # what chart.js draws is only for who asks it for a chart
        self.assertGreater(len(drawn), 80)
        self.assertEqual(drawn & other - ours, set())


class InstalledTests(ServerTest, PageTest):
    OWN = LOADED

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.case = RepositoryTest('run')
        cls.case.setUp()
        cls.addClassCleanup(cls.case.doCleanups)
        cls.installed = {}
        for name, modules in (('with', 'panel,measures'), ('without', 'panel')):
            cls.installed[name] = cls.case.root / name
            cls.case.command(ROOT / '.agents/bootstrap.sh', 'export', cls.installed[name], '--modules', modules, cwd=ROOT)

    def opened(self, name):
        """The panel of an installation: (its address, its key), with its files where node runs them."""
        root = self.installed[name]
        process = self.process = subprocess.Popen([sys.executable, str(root / '.agents/lib/panel.py'), '--root', str(self.project), '--port', '0'], text=True,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
        for close in (process.stderr.close, process.stdout.close, process.wait, lambda: process.send_signal(signal.SIGINT)):
            self.addCleanup(close)
        line = process.stdout.readline()
        self.assertRegex(line, r'^panel: http://', name)
        for path in [*self.folder.glob('*.js'), *self.folder.glob('measures')]:
            shutil.rmtree(str(path)) if path.is_dir() else path.unlink()
        for path in (root / '.agents/panel').glob('*.js'):
            shutil.copy(str(path), str(self.folder))
        if (root / '.agents/measures').exists():
            shutil.copytree(str(root / '.agents/measures'), str(self.folder / 'measures'))
        return re.search(r'(http://[^/]+)/#(\S+)', line).groups()

    def seen(self, name, view='projects', language='en'):
        """What the page of an installation shows in each view of its bar, and first at the address of one."""
        address, secret = self.opened(name)
        found = self.run_page("const first = [shown('bar'), shown('view')]; end({ first, views: await views(), got });",
                              {'address': address, 'hash': '#{}/{}'.format(secret, view), 'language': language, 'now': 0})
        self.assertEqual([one for one in found['got'] if one[1] != 200], [], 'no request fails')
        return found

    def ask(self, address, path, secret=None):
        connection = http.client.HTTPConnection(address.split('//')[1], timeout=20)
        self.addCleanup(connection.close)
        connection.request('GET', path, headers={panel.SECRET: secret} if secret else {})
        answer = connection.getresponse()
        return answer.status, answer.read()

    def test_r20_with_the_module_its_view_is_between_the_agents_and_the_architecture(self):
        for language, names in (('en', ['Projects', 'Line', 'Agents', 'Measures', 'Architecture']), ('es', ['Proyectos', 'Línea', 'Agentes', 'Métricas', 'Arquitectura'])):
            found = self.seen('with', 'measures', language)
            self.assertEqual([name for name, _ in found['views']], names)
            self.assertEqual([said(one) for one in under(found['first'][0], 'a') if one[1].get('aria-current') == 'page'], [names[3]])
            self.assertEqual(len(under(found['views'][3][1], name='without')), 3, 'the parts of the view, with the measures that have no record')
            self.assertIn('/measures', [path for path, _ in found['got']])

    def test_r20_without_the_module_nothing_names_its_view_nor_asks_for_it(self):
        for language, names in (('en', ['Projects', 'Line', 'Agents', 'Architecture']), ('es', ['Proyectos', 'Línea', 'Agentes', 'Arquitectura'])):
            found = self.seen('without', 'measures', language)
            self.assertEqual([name for name, _ in found['views']], names)
            self.assertEqual([said(one) for one in under(found['first'][0], 'a') if one[1].get('aria-current') == 'page'], names[:1], 'its address opens the first view')
            self.assertTrue(under(found['first'][1], name='project'), 'with the projects in it')
            self.assertEqual([path for path, _ in found['got'] if 'measures' in path], [])
            shown = json.dumps([found['first'], found['views'][:3]], ensure_ascii=False)
            self.assertNotRegex(shown, '(?i)measures|métricas')

    def test_r20_without_the_module_the_server_answers_that_nothing_is_there(self):
        address, secret = self.opened('without')
        for path in ('/measures', '/measures/measures.js', '/measures/text-measures.js', '/measures/chart.css'):
            self.assertEqual(self.ask(address, path, secret), (404, b''), path)
        code, body = self.ask(address, '/')
        self.assertEqual((code, body), (200, (ROOT / '.agents/panel/index.html').read_bytes()))
        for path in re.findall(r'(?:href|src)="([^"]*)"', body.decode()):
            self.assertEqual(self.ask(address, path)[0], 200, path)
        code, body = self.ask(address, '/data', secret)
        self.assertEqual((code, json.loads(body)['projects'][0]['marks']), (200, {}))

    def altered(self, change):
        """An installation with the module after `change(its folder, the module's folder, its Python file)`."""
        root = self.installed['altered'] = self.root / 'altered'
        shutil.rmtree(str(root), ignore_errors=True)
        shutil.copytree(str(self.installed['with']), str(root))
        change(root, root / '.agents/measures', root / '.agents/lib/panel_measures.py')
        return root

    def alone(self, words=None):
        """The altered installation has the panel without the module, and the terminal says why, or nothing."""
        found = self.seen('altered', 'measures')
        self.assertEqual([name for name, _ in found['views']], ['Projects', 'Line', 'Agents', 'Architecture'])
        address, secret = self.opened('altered')
        for path in ('/measures', '/measures/measures.js', '/measures/chart.css', '/measures/more.js'):
            self.assertEqual(self.ask(address, path, secret), (404, b''), path)
        self.process.send_signal(signal.SIGINT)
        told = self.process.communicate(timeout=30)[1]
        self.assertEqual(told.count("panel: the module 'measures' is left out: "), 1 if words else 0, told)
        self.assertRegex(told, words or '^$')

    def test_r20_a_module_that_is_older_or_damaged_is_left_out_and_the_terminal_says_so(self):
        for text, words in (('def (\n', 'invalid syntax'), ('<<<<<<< ours\n', 'panel_measures.py, line 1'), ('import nothing_like_it\n', 'nothing_like_it'),
                            ('def measures(raw):\n    return {}\n', 'DATA'), ('DATA = 7\n', 'DATA'), ('raise SystemExit(3)\n', '3')):
            self.altered(lambda root, folder, python: python.write_text(text))
            self.alone(words)

    def test_r20_a_module_whose_folder_is_a_link_is_left_out_and_the_terminal_says_so(self):
        def link(root, folder, python):
            folder.rename(root / 'outside')
            (root / 'outside/more.js').write_text('// from outside')
            folder.symlink_to(root / 'outside')
        self.altered(link)
        self.alone('is a link')

    def test_r20_a_module_without_one_of_its_files_is_not_installed_and_the_check_says_which(self):
        names = sorted(path.name for path in FOLDER.iterdir())
        for lost in [*([name] for name in names), names]:
            def lose(root, folder, python):
                (folder / 'note.md').write_text('of the project')
                for name in lost:
                    (folder / name).unlink()
            root = self.altered(lose)
            partial = self.case.command(sys.executable, root / '.agents/lib/optional.py', '--partial', cwd=root).stdout
            self.assertEqual([name for name in names if '.agents/measures/' + name in partial], lost, partial)
        self.alone()


if __name__ == '__main__':
    main()
