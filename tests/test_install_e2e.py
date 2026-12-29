"""R12 from start to end: the commands of .agents/INSTALL.md, read from the page and run in the order of its steps as an
agent runs them, install SMFF in an empty folder and in a repository with code and agent settings of its own.

Where the page asks the agent to write (the brief, the agreement, each place left, the checks), this test writes what an
agent would for an invented project; where it asks the person, the person says yes. It proves the commands and what the
page says they print, not the judgement of an agent: the Closure of FEAT-012 tries that. Slow: about 10 seconds."""
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import tempfile
import unittest

from install_page import FENCE, MARKER, PAGE, ROOT, SENTENCE, SPAN, bullets, promised, prose, row, section, steps
from install_projects import ROOMS, SHOP

MISSING = [tool for tool in ('git', 'bash') if not shutil.which(tool)]
NAMES = re.compile(r'smff|harness[ _-]?sdd', re.I)  # R12: outside .agents/, docs/, check.sh and the generated files
OWN_NAMES = re.compile(r'smff|harness', re.I)  # and the project's own files name no part of SMFF at all
PLACE = re.compile(r'^(.+?):(\d+): (.*)$')


def state(root):
    """{path: bytes, or None for a folder} of the project, but Git's own folder and Python's caches."""
    return {path.relative_to(root).as_posix(): path.read_bytes() if path.is_file() else None
            for path in root.rglob('*') if '.git' not in path.relative_to(root).parts[:1]
            and '__pycache__' not in path.parts}


@unittest.skipIf(MISSING, 'the install runs {}, which is not installed here'.format(' and '.join(MISSING)))
class InstallFromThePageTests(unittest.TestCase):
    HANDLERS = {'Prepare the folder': 'prepare', 'Ask about the project': 'ask', 'Install the files': 'export',
                'Write the brief': 'brief', 'Show the brief': 'show', 'Wait for the answer': 'show',
                'Write the agreement': 'agree', 'Shape the installation': 'shape', 'Write what is left': 'left',
                "Add the project's checks": 'checks', 'Check everything': 'check_all', 'Tell the person': 'tell'}

    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='smff-e2e-')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        config = self.root / 'gitconfig'
        config.write_text('[user]\n\tname = Agent\n\temail = agent@example.invalid\n[commit]\n\tgpgsign = false\n'
                          '[init]\n\tdefaultBranch = main\n', encoding='utf-8')
        self.env = {key: value for key, value in os.environ.items() if not key.startswith('GIT_') and key != 'ROOT_DIR'}
        self.env.update(GIT_CONFIG_GLOBAL=str(config), GIT_CONFIG_NOSYSTEM='1', GIT_CEILING_DIRECTORIES=str(self.root))
        self.moved = []

    def run_line(self, line, cwd=None, **values):
        """One line of the page, its placeholders filled, in Bash: (exit code, what it printed on both streams)."""
        for key, value in dict(values, smff=ROOT, project=self.project).items():
            line = line.replace('<{}>'.format(key), shlex.quote(str(value)))
        self.assertNotRegex(line, r'<[a-z]', 'a placeholder this test cannot fill')
        result = subprocess.run(['bash', '-c', line], cwd=str(cwd or self.project), env=self.env, text=True,
                                capture_output=True)
        return result.returncode, result.stdout + result.stderr

    def as_promised(self, body, results, start='Done when'):
        patterns, exit_zero = promised(body, self.project, start)
        said = ''.join(output for _code, output in results)
        for pattern in patterns:
            self.assertRegex(said, pattern)
        if exit_zero:
            self.assertEqual([code for code, _output in results], [0] * len(results), said)

    def install(self, project):
        self.p, self.project = project, self.root / project['folder']
        self.project.mkdir()
        if project['files']:
            for name, text in project['files'].items():
                (self.project / name).parent.mkdir(parents=True, exist_ok=True)
                (self.project / name).write_text(text, encoding='utf-8')
            for line in ('git init -q', 'git add -A', 'git commit -q -m "The shop"'):
                self.assertEqual(self.run_line(line)[0], 0, line)
            self.first = self.run_line('git rev-parse HEAD')[1]
        numbers = []
        for number, title, body in steps(PAGE):
            self.assertIn(title, self.HANDLERS, 'step {} is new to this test'.format(number))
            getattr(self, self.HANDLERS[title])(body, [block.split('\n')[:-1] for block in FENCE.findall(body)])
            numbers.append(number)
        self.assertEqual(numbers, list(range(1, 13)))

    # The steps, in the words of the page.
    def prepare(self, body, blocks):
        self.assertFalse((self.project / '.agents/agentic.json').exists() or (self.project / '.harness').exists())
        status, switch = blocks[0]
        code, said = self.run_line(status, cwd=self.root)
        if self.p['files']:
            self.assertEqual((code, said), (0, ''))
            self.as_promised(body, [(code, said), self.run_line(switch, cwd=self.root)])
            return
        self.assertIn('not a git repository', said)  # "No branch is needed."
        spans = SPAN.findall(next(item for item in bullets(body) if 'in an empty folder' in item))
        command = next(span for span in spans if '<project>' in span)
        code, said = self.run_line(command, cwd=self.root)
        self.assertEqual(code, 0, said)
        self.assertIn(spans[spans.index(command) + 1], said)

    def ask(self, body, blocks):
        [questions] = blocks
        self.assertEqual(len([line for line in questions if re.match(r'\d+\. ', line)]), len(self.p['answers']))

    def export(self, body, blocks):
        [[line]] = blocks
        if self.p['reviewed']:  # answer 6: someone else reviews the work
            option = next(span for span in SPAN.findall(row('How the answers decide', 'Answer 6: someone else '
                          'approves or reviews the work')) if span.startswith('--modules '))
            self.assertIn('--modules factory', line)
            line = line.replace('--modules factory', option)
        result = self.run_moving(line, cwd=self.root)
        self.as_promised(body, [result])
        if self.p['files']:
            self.as_promised(body, [result], start='In a repository it can also print')
        modules = ['factory', 'team'] if self.p['reviewed'] else ['factory']
        self.assertEqual(self.manifest()['modules'], modules)

    def brief(self, body, blocks):
        self.write([place for place in self.markers('PROJECT.md') if self.heading(place) != 'Agreement'])
        code, said = self.run_line(blocks[0][0])
        lines = [line for line in said.splitlines() if line.startswith('PROJECT.md:')]
        sentence = SENTENCE.match(prose(body), prose(body).index('Done when')).group()
        agreement = next(span for span in SPAN.findall(sentence) if span.endswith('...'))[:-3].strip()
        self.assertEqual((code, len(lines)), (1, 1), said)
        self.assertIn(agreement, lines[0])

    def show(self, body, blocks):
        """The person reads the whole page and says yes to it."""
        self.assertEqual(blocks, [])
        self.assertEqual([self.heading(place) for place in self.markers('PROJECT.md')], ['Agreement'])

    def agree(self, body, blocks):
        self.write([place for place in self.markers('PROJECT.md') if self.heading(place) == 'Agreement'])
        code, said = self.run_line(blocks[0][0])
        self.assertEqual([line for line in said.splitlines() if line.startswith('PROJECT.md:')], [])

    def shape(self, body, blocks):
        [[line]] = blocks
        line = line.replace('<cli>[,<cli>]', self.p['clis'])
        line = line.replace("--implementer '<language>=<glob>[,<glob>]'",
                            ' '.join('--implementer ' + shlex.quote(spec) for spec in self.p['implementers']))
        self.as_promised(body, [self.run_moving(line)])
        claude = self.project / 'CLAUDE.md'
        if claude.is_file() and 'claude-code' in self.p['clis']:  # with the person's yes, and nothing else changed
            [item] = [item for item in bullets(body) if item.startswith('A `CLAUDE.md` of the team')]
            imported = re.search(r'add the line `([^`]+)` at its top', item).group(1)
            claude.write_bytes(imported.encode('utf-8') + b'\n' + claude.read_bytes())

    def left(self, body, blocks):
        [[line]] = blocks
        code, said = self.run_line(line)
        *places, last = said.splitlines()
        self.assertEqual(code, 1, said)
        self.assertRegex(last, r'^init: \d+ places? to write$')
        self.write([(match.group(1), int(match.group(2)), match.group(3)) for match in map(PLACE.match, places)])
        self.as_promised(body, [self.run_line(line)])
        register = next(span for span in SPAN.findall(prose(body)) if ' add-steering ' in span)
        for path in sorted((self.project / 'steering').glob('*.md')):  # so that the agents are told to read it
            code, said = self.run_line(register, name=path.stem)
            self.assertEqual(code, 0, said)

    def checks(self, body, blocks):
        code, said = self.run_line(blocks[0][0])
        self.assertEqual(code, 0, said)
        suggested = json.loads(said)
        if not self.p['files']:
            self.assertEqual(suggested, [], 'no code yet: none to add')
            return
        checks = []
        for check in suggested:
            if check['id'].endswith('unit-tests'):  # the command of the team's README; the whole suite is quick
                check = dict(check, command=['python3', '-m', 'unittest', 'discover', '-s', 'tests'],
                             when=['phase', 'delivery'])
            elif check.get('required', True) and not shutil.which(check['command'][0]):
                continue  # its tool is not installed here: left out
            checks.append(check)
        self.assertTrue([check for check in checks if 'delivery' in check['when']])
        self.save_manifest(dict(self.manifest(), quality_checks=checks))

    def check_all(self, body, blocks):
        self.as_promised(body, [self.run_line(line) for line in blocks[0]])

    def tell(self, body, blocks):
        """The person says yes to the commit, with the files Git does not see as the page says."""
        hidden, item = section('Files Git does not see'), None
        listing = next(span for span in SPAN.findall(prose(hidden)) if span.startswith('git status'))
        on_purpose = [span for span in SPAN.findall(bullets(hidden)[0]) if span.endswith('/')]
        keep = next(span for span in SPAN.findall(bullets(hidden)[0]) if span.startswith('git add -f'))
        rule, add = [span for span in SPAN.findall(bullets(hidden)[1]) if '<path>' in span]
        theirs = (self.p['files'] or {}).get('.gitignore', '').splitlines()
        forced = [keep]
        for line in self.run_line(listing)[1].splitlines():
            path = line[3:]
            if not line.startswith('!! ') or any(path.startswith(name) or '/' + name in path for name in on_purpose):
                continue
            code, why = self.run_line(rule, path=path)
            self.assertIn(why.split('\t')[0].split(':', 2)[2], theirs, 'SMFF hides a file it wrote: ' + why)
            forced.append(add.replace('<path>', shlex.quote(path)))
        for line in ['git add -A'] + forced + ['git commit -q -m "Install"']:
            code, said = self.run_line(line)
            self.assertEqual(code, 0, line + '\n' + said)
        self.assertEqual(self.run_line('git status --short')[1], '')

    # What the agent writes and moves.
    def markers(self, name):
        lines = (self.project / name).read_text(encoding='utf-8').split('\n')
        return [(name, number, match.group(1)) for number, match in enumerate(map(MARKER.match, lines), 1) if match]

    def heading(self, place):
        lines = (self.project / place[0]).read_text(encoding='utf-8').split('\n')[:place[1] - 1]
        return next(line for line in reversed(lines) if line.startswith('#')).lstrip('#').strip()

    def write(self, places):
        """Each place, from the last line up so that the others stay where they are, with the invented project's text."""
        for name in sorted({place[0] for place in places}):
            path, texts = self.project / name, self.p['texts'].get(name)
            if name == 'feature_list.json':
                self.write_features(path)
                continue
            if texts is None:  # "or delete this file"
                path.unlink()
                continue
            lines = path.read_text(encoding='utf-8').split('\n')
            for _name, number, instruction in sorted((place for place in places if place[0] == name), reverse=True):
                self.assertRegex(lines[number - 1], MARKER)
                title = self.heading((name, number))
                if 'then delete this line' in instruction:  # the project's name in the title above
                    above = max(index for index in range(number - 1) if lines[index].startswith('# '))
                    lines[above:number] = ['# ' + texts['title']]
                else:
                    lines[number - 1] = texts if isinstance(texts, str) else texts[title]
            path.write_text('\n'.join(lines), encoding='utf-8')

    def write_features(self, path):
        """The project's name and its first features, in the form of the page's example."""
        example = json.loads(next(span for span in SPAN.findall(prose(PAGE)) if span.startswith('{"id"')))
        data = json.loads(path.read_text(encoding='utf-8'))
        data['project'] = self.p['name']
        data['features'] = [dict(example, id='FEAT-{:03d}'.format(number), name=name, title=title,
                                 description=title + '.', agent=agent)
                            for number, (name, title, agent) in enumerate(self.p['features'], 1)]
        self.assertNotIn('<', json.dumps(data['features']))
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')

    def run_moving(self, line, cwd=None):
        """Run a line; when it lists files of the team in the way, move each as the page says and run it again."""
        before = state(self.project)
        code, said = self.run_line(line, cwd)
        if code and 'ERROR: nothing was' in said:
            self.assertEqual(state(self.project), before, 'a refusal changed files')
            listed = [line.strip().split(' (')[0] for line in said.splitlines()[1:] if line.startswith('  ')]
            self.assertTrue(listed, said)
            for path in listed:
                self.move(path)
            code, said = self.run_line(line, cwd)
        return code, said

    def move(self, path):
        """With the person's yes: to docs/previous/, by the command of the page; a CLI's settings are carried over."""
        command = next(span for span in SPAN.findall(row('Something is in the way', 'a path alone')) if '<path>' in span)
        (self.project / 'docs/previous' / path).parent.mkdir(parents=True, exist_ok=True)
        code, said = self.run_line(command, path=path)
        self.assertEqual(code, 0, said)
        self.moved.append(path)
        if path in self.p['carry']:
            other = re.search(r'in Claude Code, `([^`]+)`', row('Something is in the way', 'a path alone, with the '
                              'settings of a CLI')).group(1)
            (self.project / other).write_bytes((self.project / 'docs/previous' / path).read_bytes())

    def manifest(self):
        return json.loads((self.project / '.agents/agentic.json').read_text(encoding='utf-8'))

    def save_manifest(self, data):
        (self.project / '.agents/agentic.json').write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')

    # The end.
    def finished(self):
        code, said = self.run_line('./.agents/bootstrap.sh brief')
        self.assertEqual((code, [line for line in said.splitlines() if line.startswith('init:')]), (0, []), said)
        for path in (self.project / 'steering').glob('*.md'):
            self.assertIn('steering/' + path.name, said, 'the agents are not told of it')
        self.assertNotRegex(self.read('AGENTS.md'), r'\[e\.g\.', 'an example of the framework is left')
        record = json.loads((self.project / '.harness/generated.json').read_text(encoding='utf-8'))
        generated = {name for files in record['clis'].values() for name in files}
        found = []
        for folder, folders, files in os.walk(str(self.project)):
            relative = Path(folder).relative_to(self.project).as_posix()
            if relative == '.':
                folders[:] = [name for name in folders if name not in ('.git', '.agents', 'docs')]
            folders[:] = [name for name in folders if name != '__pycache__']  # they hold the path of this test
            for name in files:
                name = name if relative == '.' else relative + '/' + name
                if name != 'check.sh' and name not in generated and NAMES.search(self.read(name)):
                    found.append(name)
        self.assertEqual(found, [])
        own = ['PROJECT.md', 'README.md', 'DESIGN.md', 'feature_list.json']
        own += ['steering/' + path.name for path in (self.project / 'steering').glob('*.md')]
        self.assertEqual([name for name in own if OWN_NAMES.search(self.read(name))], [])

    def read(self, name):
        return (self.project / name).read_bytes().decode('utf-8', 'replace')

    def test_r12_a_convention_that_somebody_wrote_and_did_not_register_is_said_by_the_check(self):
        self.p, self.project = ROOMS, self.root / 'rooms'
        self.assertEqual(self.run_line('<smff>/.agents/bootstrap.sh export <project> --modules none', cwd=self.root)[0], 0)
        name = 'steering/global-conventions.md'
        said = "file '{}' in steering/ not declared".format(name)
        self.assertNotIn(said, self.run_line('./check.sh')[1], 'an example that nobody wrote')
        (self.project / name).write_text('Four spaces.\n', encoding='utf-8')
        self.assertIn(said, self.run_line('./check.sh')[1])

    def test_r12_from_an_empty_folder_the_page_ends_complete_and_names_smff_in_no_file_of_the_project(self):
        self.install(ROOMS)
        self.assertEqual(self.moved, [])
        self.assertFalse((self.project / 'steering/implementer-patterns.md').exists())
        self.finished()

    def test_r12_from_a_repository_the_page_ends_complete_and_every_byte_of_the_team_is_kept_or_moved(self):
        self.install(SHOP)
        self.assertEqual(self.moved, ['AGENTS.md', '.claude/settings.json'])
        for name, text in self.p['files'].items():
            data, now = text.encode('utf-8'), self.project / name
            if name in self.moved:
                self.assertEqual((self.project / 'docs/previous' / name).read_bytes(), data, name)
            elif name == '.gitignore':  # only the lines it lacked were added
                self.assertTrue(now.read_bytes().startswith(data))
            elif name == 'CLAUDE.md':  # the import, after the person's yes
                self.assertEqual(now.read_bytes(), b'@AGENTS.md\n' + data)
            else:
                self.assertEqual(now.read_bytes(), data, name)
        self.assertEqual(json.loads(self.read('.claude/settings.local.json')),
                         json.loads(self.p['files']['.claude/settings.json']))
        self.assertEqual(self.run_line('git rev-parse main')[1], self.first)  # their own branch is as it was
        self.finished()


if __name__ == '__main__':
    unittest.main()
