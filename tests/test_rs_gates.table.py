"""R11. Read independently what is specified, what the shells call and what each unit accepts."""
import json
import re
import unittest
from pathlib import Path

import rs_probe
from program_support import BOOT, ROOT
import workflow_cli

LIB = ROOT / '.agents/lib'
DESIGN = ROOT / 'specs/FEAT-024-rust-gates/design.md'
TABLE = ROOT / 'rs/smff/src/entries.rs'
MODULES = json.loads((ROOT / '.agents/schemas/modules.json').read_bytes())['modules']
TEAM = MODULES['team']['commands']
UNITS = {name for unit in rs_probe.MODULES.values() for name in unit.split()} | {'$module'}


def rows(text):
    return [(name, kind.lower(), group.lower())
            for name, kind, group in re.findall(r'\("([^"]+)", (\w+), (\w+)\)', text)]


def design(text):
    table = text.split('## The entries of the gates\n', 1)[1].split('\n\n| Group |', 1)[1].split('\n\n', 1)[0]
    entries = []
    for line in table.splitlines()[2:]:
        group, today, commands, classes = map(str.strip, line.strip('|').split('|'))
        names = []
        if 'the same' in commands:
            for word in re.findall(r'`([^`]+)`', today):
                if word.startswith('workflow-{') and word.endswith('}'):
                    names.extend('workflow-' + op for op in word[10:-1].split(','))
                elif '.sh:' not in word:
                    names.append(word)
        names.extend(re.findall(r'`([^`]+)`', commands))
        # Preserve the source of each renamed entry too, ignoring line numbers.
        aliases = {
            'check-turn': ['check.sh', 'check_resources.py'],
            'project-checks': ['project.sh', 'quality.py'],
            'proof-run': ['options.sh', 'proof_runs.py begin', 'end'],
            'workflow-check': ['workflow.sh'],
        }
        references = [re.sub(r':\d+$', '', word) for word in re.findall(r'`([^`]+)`', today)
                      if '.sh:' in word or 'the same' not in commands]
        expected = [item for name in names for item in aliases.get(name, [])]
        if references != expected:
            raise AssertionError((names, references, expected))
        kinds = classes.split('; ')
        if len(kinds) == 1:
            kinds *= len(names)
        entries.extend((name, kind, group) for name, kind in zip(names, kinds, strict=True))
    return entries


def command_arms(body):
    """Read every pattern, including the ones with no quoted words at all."""
    arms = body.split('match command {', 1)[1].split('\n    }', 1)[0].strip()
    names = []
    while arms not in ('_ => None,', '_ => return None,'):
        # Today's arms are one expression on a line or one block. Fail
        # closed if a new shape needs a reader, including guards or constants.
        arm = re.match(r'("[\w-]+"(?:\s*\|\s*"[\w-]+")*)\s*=>\s*(?:\{[^{}>]*\},?|[^>\n]+,)', arms)
        if not arm:
            raise AssertionError(f'not a literal command arm: {arms[:80]}')
        names.extend(re.findall(r'"([\w-]+)"', arm[1]))
        arms = arms[arm.end():].lstrip()
    return names


def handlers():
    """Only serve's own command literals, including commands outside the five units."""
    found = {}
    for path in (ROOT / 'rs').glob('*/src/lib.rs'):
        source = path.read_text()
        if 'pub fn serve(' not in source:
            continue
        unit = path.parents[1].name
        body = source.split('pub fn serve(', 1)[1].split('\n}', 1)[0]
        if unit == 'pace':
            worker = (ROOT / 'rs/checks/src/turns.rs').read_text()
            name = re.search(r'pub const WORKER: &str = ("[^"]+");', worker)[1]
            body = body.replace('turns::WORKER', name)
        if 'match command {' in body:
            names = command_arms(body)
        elif body.partition('{')[2].strip() == 'None':
            continue
        else:
            # changes, proofs and the private worker compare one command.
            names = re.findall(r'\bcommand [!=]= "([\w-]+)"', body)
            if len(names) != 1 or len(re.findall(r'\bcommand\b', body)) != 2:
                raise AssertionError(f'unrecognized serve in {unit}')
        # A separate branch before or after a match must not add a name.
        words = re.findall(r'"([^"\s]+)"', body)
        if words != names + (['phase', 'setsid'] if unit == 'pace' else []):
            raise AssertionError(f'other command literals in {unit}: {words}')
        found[unit] = names
    return found


def extra():
    # FEAT-015, the private pace protocol and the team refusals (FEAT-025).
    return [('changes', 'other', 'changes'), ('zones', 'other', 'gates'), ('check-worker', 'gate', 'checks'),
            *((name, 'gate', 'team') for name in TEAM)]


class Entries(unittest.TestCase):
    def test_r2_fallible_writes(self):
        for unit in ('checks', 'pace', 'proofs', 'smff'):
            for path in (ROOT / 'rs' / unit / 'src').rglob('*.rs'):
                with self.subTest(path=path):
                    self.assertNotRegex(path.read_text(), r'\be?println!|\bprint_error\(')

    def shell(self, boot, sections):
        # Extract the actual case labels, not the earlier inventory exemptions.
        arms = re.findall(r'^    ([\w|*-]+)\)\n(.*?)^        ;;', boot.split('case "${1:-help}" in')[-1], re.M | re.S)
        entries = []
        for label, body in arms:
            names = label.split('|')
            if 'continuous.py' in body:
                self.assertIn('on-edit) action=on-edit ;; phase-checks) action=phase ;; *) action=suggest', body)
                self.assertIn('continuous.py" "$action" --root "$ROOT_DIR" "$@"', body)
                entries.extend((name, {'on-edit': 'hook', 'suggest-checks': 'other'}.get(name, 'gate'), 'checks') for name in names)
            elif '$module.py' in body:
                self.assertIn('module="$1"', body)
                self.assertIn('$module.py" --root "$ROOT_DIR" "$@"', body)
                self.assertCountEqual(names, MODULES['factory']['commands'])
                entries.extend((name, 'gate', 'merges') for name in names)
            elif 'workflow_cli.py' in body:
                if label == 'workflow-*':
                    self.assertIn('operation="${1#workflow-}"', body)
                    self.assertIn('workflow_cli.py" --root "$ROOT_DIR" "$operation" "$@"', body)
                    parser = workflow_cli.parser('check')
                    operations = parser._subparsers._group_actions[0].choices
                    self.assertIn('digest', operations)
                    self.assertIn('check', operations)
                    entries.extend(('workflow-' + op, 'gate', 'states') for op in operations if op not in ('digest', 'check'))
                else:
                    self.assertIn('workflow_cli.py" --root "$ROOT_DIR" digest --spec-dir "$1"', body)
                    entries.extend((name, 'gate', 'states') for name in names)
            elif 'run_program ' in body:
                self.assertIn(f'run_program {label} --root "$ROOT_DIR"', body)
                entries.append((label, 'other', 'changes'))
        self.assertRegex(boot, r'(?ms)^    on-agent\)\n.*?tell_agent "\$@"')
        self.assertIn('run_program on-agent "$@" --root "$ROOT_DIR"', boot)
        self.assertIn('program) run_program "${@:2}"', boot)
        self.assertCountEqual(re.findall(r'\brun_program (\S+)', boot), ['changes', 'on-agent', '"${@:2}"'])
        entries.append(('on-agent', 'hook', 'log'))

        # Look also outside the known arms and sections, so an added caller
        # (even a second call of the same script) cannot disappear in a set.
        calls = []
        for where, script in dict(sections, bootstrap=boot).items():
            for module in re.findall(r'([\w$-]+)\.py\b', script):
                if module in UNITS:
                    calls.append((where, module))
            self.assertNotRegex(script, r'bootstrap[.]sh\s+program\s+')
            # A unit is also called by its name alone, and the program without its launcher.
            self.assertNotRegex(script, r'(?:-m|\bimport|\bfrom)\s+(?:' + '|'.join(map(re.escape, UNITS)) + r')\b')
            if where != 'bootstrap':
                self.assertNotIn('program/run.sh', script)
                self.assertNotRegex(script, r'\brun_program\s+')
        self.assertCountEqual(calls, [
            ('bootstrap', 'continuous'), ('bootstrap', 'workflow_cli'), ('bootstrap', 'workflow_cli'),
            ('bootstrap', '$module'), ('check.sh', 'check_resources'), ('options', 'proof_runs'),
            ('project', 'quality'), ('workflow', 'workflow_cli'),
            ('options', 'proof_runs')])  # Also named in the empty-answer diagnostic.
        self.assertIn('proof_runs.py did not say how it began', sections['options'])
        self.assertIn('check_resources.py" "$BASH" "$ROOT_DIR/check.sh" "$@"', sections['check.sh'])
        self.assertIn('quality.py" --root "$ROOT_DIR" --mode', sections['project'])
        self.assertIn('workflow_cli.py" --root "$ROOT_DIR" check ', sections['workflow'])
        self.assertIn('proof_runs.py" "$1" "$ROOT_DIR" "${@:2}"', sections['options'])
        proofs = [(key, action) for key, script in sections.items() for action in re.findall(r'\$\(proof ([\w-]+)', script)]
        self.assertCountEqual(proofs, [('options', 'begin'), ('result', 'end')])
        entries.extend([('check-turn', 'gate', 'checks'), ('project-checks', 'gate', 'checks'),
                        ('workflow-check', 'gate', 'states'), ('proof-run', 'gate', 'proof')])
        return entries

    def test_r11_entries(self):
        def commands(path):
            return re.sub(r'(?m)^[ \t]*#.*$', '', path.read_text())

        boot = commands(ROOT / BOOT)
        check = commands(ROOT / 'check.sh')
        modules = re.search(r'check_modules=\((.*?)\)', check, re.S)[1].split()
        self.assertCountEqual(modules, [path.stem for path in (LIB / 'checks').glob('*.sh')])
        self.assertIn('source "$check_dir/$check_module.sh"', check)
        sections = {name: commands(LIB / 'checks' / (name + '.sh')) for name in modules}
        actual = self.shell(boot, {**sections, 'check.sh': check})
        specified = design(DESIGN.read_text())
        self.assertCountEqual(actual, [*specified, extra()[0]])
        table = rows(TABLE.read_text())
        self.assertCountEqual(table, specified + extra())
        by_unit = handlers()
        self.assertCountEqual([name for names in by_unit.values() for name in names], [row[0] for row in table])
        for unit, names in by_unit.items():
            groups = {'factory': ['merges'], 'flow': ['states', 'team'], 'proofs': ['proof']}.get(unit, [unit])
            want = [name for name, _, group in table if group in groups and name != 'check-worker']
            self.assertCountEqual(names, ['check-worker'] if unit == 'pace' else want, unit)


if __name__ == '__main__':
    unittest.main()
