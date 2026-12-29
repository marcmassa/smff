"""FEAT-023, R1 and R2. The ledger, `rs/ported.txt`, against what a project receives with each choice of modules.

A line of it is `<python|ported> <digest or -> <crate> <path>`. The digest is of the Python that was ported; `-` in the place of
the crate is for what is retired and not ported. What a switch deletes leaves the ledger.
"""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import shutil
import sys
import unittest

from program_support import BOOT, ROOT, ProgramTest, digest, script
import rust_check

sys.path.insert(0, str(ROOT / '.agents/lib'))
import optional  # noqa: E402

LEDGER = 'rs/ported.txt'
# Lines of Python in a whole export. A switch lowers it to what is left: with more than ROOM lines to spare the check fails.
# Of these, 32 are free for the branch feat/hybrid-team-stable-release, which adds 32 to release.py. Its merge lowers this to what is left.
CEILING = 25_693
ROOM = 60
LINE = re.compile(r'(?:python -|ported [0-9a-f]{64}) ([a-z]+|-) (\S.*)')
SHEBANG = re.compile(rb'#!.*\bpython[0-9.]*\b')
CALL = re.compile(rb'(?<![\w-])python(?:[23][0-9.]*\b|\s)')
HEREDOC = re.compile(rb'<<-?\s*[\'"]?(\w+)')
INLINE = re.compile(rb'\s-c\s+(["\'])')


def python_lines(path):
    """How many lines of Python a file has, or None. In any other language, those that call it and those of the program that
    they give it. Markdown is a text for people, and a comment calls nothing."""
    data = path.read_bytes()
    lines = data.splitlines()
    if path.suffix == '.py' or SHEBANG.match(data[:256]):
        return len(lines)
    if path.suffix == '.md':
        return None
    count, end = 0, None
    for line in lines:
        if end:
            count += 1
            end = None if end(line) else end
        elif CALL.search(line) and not line.lstrip().startswith(b'#'):
            count += 1
            here, inline = HEREDOC.search(line), INLINE.search(line)
            if here:
                end = lambda line, word=here[1]: line.strip() == word
            elif inline and inline[1] not in line[inline.end():].replace(b'\\' + inline[1], b''):
                end = lambda line, mark=inline[1]: mark in line.replace(b'\\' + mark, b'')
    return count or None


def with_python(project):
    found = {path.relative_to(project).as_posix(): python_lines(path) for path in project.rglob('*')
             if path.is_file() and not path.is_symlink()}
    return {name: lines for name, lines in found.items() if lines is not None}


def ledger(root):
    """{path: (digest or None, crate)}, and what is wrong with its form."""
    found, wrong = {}, []
    for number, line in enumerate((root / LEDGER).read_text().splitlines(), 1):
        if line.startswith('#'):
            continue
        said = LINE.fullmatch(line)
        if not said:
            wrong.append(f'{LEDGER}:{number}: it is not `<python|ported> <digest or -> <crate> <path>`')
            continue
        crate, path = said.groups()
        kept = line.split(' ')[1].strip('-') or None
        if path in found:
            wrong.append(f'{LEDGER}:{number}: {path} is there twice')
        if crate == '-' and kept or crate != '-' and not (root / 'rs' / crate / 'Cargo.toml').is_file():
            wrong.append(f'{LEDGER}:{number}: rs/{crate} is not a crate')
        found[path] = kept, crate
    return found, wrong


def compare(root, project, chosen):
    """What is wrong with the ledger of `root` for a project that has the core and the modules `chosen`."""
    listed, wrong = ledger(root)
    there, modules = with_python(project), optional.catalogue()
    known = {path for path in listed if optional.owner(path, modules) in (None, *chosen)}
    wrong += [f'{path} has Python and {LEDGER} does not name it' for path in sorted(there.keys() - known)]
    wrong += [f'{LEDGER} names {path}, which has no Python in a project' for path in sorted(known - there.keys())]
    for path in sorted(known & there.keys()):
        kept, crate = listed[path]
        if kept and kept != digest(project / path):
            wrong.append(f'{path} was ported and has changed: the same change is missing in rs/{crate}. In one commit: a case that '
                         f'fails in both languages, both corrections, and its new digest in {LEDGER}: {digest(project / path)}')
    return wrong


def ceiling(project, limit):
    lines = sum(with_python(project).values())
    if lines > limit:
        return [f'a project has {lines} lines of Python, and CEILING in tests/test_ported.py is {limit}: new code goes in Rust']
    if lines < limit - ROOM:
        return [f'a project has {lines} lines of Python: lower CEILING in tests/test_ported.py, now {limit}']
    return []


def choices():
    """The core alone, each module with those that it needs, and all of them. `export` takes out the files of each module that
    was not chosen, one module at a time: so what any other choice has is in these."""
    modules = optional.catalogue()

    def whole(name):
        return {name}.union(*map(whole, modules[name].get('needs', ())))
    return [(), *(tuple(one for one in modules if one in whole(name)) for name in modules), tuple(modules)]


class Exports(ProgramTest):
    def export(self, chosen):
        project = self.root / '-'.join(('with', *chosen))
        self.command(ROOT, BOOT, 'export', project, '--modules', ','.join(chosen) or 'none')
        return project

    def test_r1_r2_the_ledger_is_what_each_export_has(self):
        with ThreadPoolExecutor(3) as pool:
            projects = dict(zip(choices(), pool.map(self.export, choices())))
        for chosen, project in projects.items():
            with self.subTest(modules=chosen):
                self.assertEqual(compare(ROOT, project, chosen), [])
        self.assertEqual(ceiling(project, CEILING), [])

        # Its real files. A unit is ported when its Rust is joined: the kernel, whole, and the log. One line more in one of them is told.
        listed, _ = ledger(ROOT)
        ported = {path for path, (kept, _) in listed.items() if kept}
        self.assertLessEqual({path for path, (_, crate) in listed.items() if crate == 'kernel'} | {'.agents/lib/activity.py'}, ported)
        for path in sorted(ported):
            with self.subTest(path=path):
                whole = (project / path).read_bytes()
                (project / path).write_bytes(whole + b'# a line\n')
                self.assertRegex(compare(ROOT, project, chosen)[0], f'^{path} was ported and has changed: the same change is missing in rs/{listed[path][1]}')
                (project / path).write_bytes(whole)

        # The same, on a real export with something new in it.
        script(project / '.agents/lib/checks/new.sh', '#!/bin/bash\npython3 - <<EOF\nprint(1)\nEOF\n')
        (project / '.agents/lib/safe_fs.py').unlink()
        self.assertEqual(compare(ROOT, project, chosen), [
            f'.agents/lib/checks/new.sh has Python and {LEDGER} does not name it',
            f'{LEDGER} names .agents/lib/safe_fs.py, which has no Python in a project'])


class Rules(ProgramTest):
    """A checkout and a project of two files, to break one rule at a time."""

    def setUp(self):
        super().setUp()
        self.here, self.there = self.root / 'checkout', self.root / 'project'
        for folder in (self.here / 'rs/kernel', self.there / '.agents/lib'):
            folder.mkdir(parents=True)
        (self.here / 'rs/kernel/Cargo.toml').touch()
        (self.there / '.agents/lib/one.py').write_text('a = 1\nb = 2\n')
        script(self.there / 'check.sh', '#!/bin/bash\n# python3 is needed\npython3 one.py\n')
        self.write('python - kernel .agents/lib/one.py', 'python - - check.sh')

    def write(self, *lines):
        (self.here / LEDGER).write_text('# A note\n' + '\n'.join(lines) + '\n')

    def wrong(self, *reasons):
        found = compare(self.here, self.there, ())
        self.assertEqual(len(found), len(reasons), found)
        for said, reason in zip(found, reasons):
            self.assertRegex(said, reason)

    def test_r1_a_file_too_many_and_one_missing(self):
        self.wrong()
        (self.there / '.agents/lib/two.py').touch()
        self.wrong(r'two\.py has Python and rs/ported\.txt does not name it')
        (self.there / '.agents/lib/two.py').unlink()
        (self.there / '.agents/lib/one.py').unlink()
        self.wrong(r'names \.agents/lib/one\.py, which has no Python')

    def test_r1_python_inside_another_language(self):
        for name, text, lines in (
                ('new.sh', 'python3 -I - "$1" <<\'PY\'\nimport os\nPY\necho\n', 3),
                ('new.sh', 'said=$(x | python3 -I -c "\nimport os\nprint(\\"a\\")\n" 2>&1)\necho\n', 4),
                ('new.sh', "python3 -c 'print(1)'\necho\n", 1),
                ('new.sh', 'PY=python3\n$PY one.py\n', 1),
                ('new.sh', 'exec /usr/bin/python3.12 one.py\n', 1),
                ('new.sh', 'exec python one.py\n', 1),
                ('new', '#!/usr/bin/env python3\npass\n', 2),
                ('new.json', '{"command": ["python3", "one.py"]}\n', 1),
                ('new.yml', 'steps:\n  - run: python3 one.py\n', 1)):
            with self.subTest(text=text):
                path = script(self.there / name, text)
                self.assertEqual(python_lines(path), lines)
                self.wrong(f'{name} has Python')
                path.unlink()
        for name, text in (('new.sh', 'echo\n# python3 one.py\n'), ('new.md', 'Run `python3 one.py`\n'),
                           ('new.json', '{"label": "python", "path": "one.py"}\n'), ('new.sh', 'echo pythonic-python-x\n')):
            with self.subTest(text=text):
                path = script(self.there / name, text)
                self.wrong()
                path.unlink()

    def test_r2_what_was_ported_is_not_changed_alone(self):
        path = self.there / '.agents/lib/one.py'
        self.write(f'ported {digest(path)} kernel .agents/lib/one.py', 'python - - check.sh')
        self.wrong()
        with path.open('a') as code:
            code.write('c = 3\n')
        self.wrong(f'one.py was ported and has changed: the same change is missing in rs/kernel.*{digest(path)}')

    def test_r1_a_line_more_and_a_switch_that_does_not_lower_the_ceiling(self):
        self.assertEqual(ceiling(self.there, 3), [])
        self.assertRegex(ceiling(self.there, 2)[0], '3 lines of Python.*CEILING.* is 2')
        self.assertEqual(ceiling(self.there, 3 + ROOM), [])
        self.assertRegex(ceiling(self.there, 4 + ROOM)[0], 'lower CEILING')

    def test_r1_the_form_of_the_ledger(self):
        one, two = 'python - kernel .agents/lib/one.py', 'python - - check.sh'
        for line, reason in ((one, 'twice'), ('python abc kernel x.py', 'it is not'), ('ported - kernel x.py', 'it is not'),
                             ('python -', 'it is not')):
            with self.subTest(line=line):
                self.write(one, two, line)
                self.wrong(f'{LEDGER}:4: .*{reason}')
        self.write('python - nowhere .agents/lib/one.py', two)
        self.wrong('rs/nowhere is not a crate')
        self.write(one, f'ported {"0" * 64} - check.sh')
        self.assertIn('rs/- is not a crate', compare(self.here, self.there, ())[0])


class Crates(unittest.TestCase):
    def test_r1_every_crate_is_built_asked_and_has_a_limit(self):
        folders = {path.parent.name for path in (ROOT / 'rs').glob('*/Cargo.toml')}
        members = re.search(r'members = \[(.*?)\]', (ROOT / 'rs/Cargo.toml').read_text(), re.S)[1]
        self.assertEqual(sorted(re.findall(r'"(\w+)"', members)), sorted(folders))
        self.assertEqual(sorted(rust_check.MODULE_BYTES), sorted(folders - {'smff'}))
        asked = re.findall(r'^    (\w+)::serve,$', (ROOT / 'rs/smff/src/main.rs').read_text(), re.M)
        self.assertEqual(sorted(asked), sorted(folders - {'smff', 'base', 'kernel'}))
        # Who opens an empty one reads that it is. `changes` is filled by its own feature (FEAT-015).
        for name in sorted(folders - {'changes'}):
            text = (ROOT / 'rs' / name / 'src' / ('main.rs' if name == 'smff' else 'lib.rs')).read_text()
            self.assertEqual('**Empty:**' in text, 'fn serve(_command' in text, name)
        ported = {crate for _, crate in ledger(ROOT)[0].values()} - {'-'}
        self.assertLessEqual(ported, folders - {'smff', 'base'})


if __name__ == '__main__':
    unittest.main()
