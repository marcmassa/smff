"""What the core says to an agent: its commands, its roles, AGENTS.md and the files made from them name a command or a
file of a module only under the condition that uses it."""
import json
import posixpath
import re
from pathlib import Path
from unittest import main

from test_modules_core import CoreTest
from test_modules_install import MANIFEST
from test_modules_missing import GENERATED

import optional  # noqa: E402

# Written by hand and read by an agent; what the renderers make of them is added in the test.
TEXTS = (r'AGENTS\.md', r'\.agents/[^/]+\.md', r'\.agents/(commands|harness|reviews|subagents)/.+\.md',
         r'specs/templates/.+\.md', r'README\.md', r'specs/README\.md', r'\.agents/adapters/[^/]+/README\.md',
         r'docs/(framework-map|framework-overview|framework-customization|quality-checks|sdd|workflow-contract)\.md')
# Folders that a text tells the agent to make, not files it points to: .agents/INSTALL.md moves a file of the team there.
MADE = ('docs/previous',)
# The only wordings that count as a condition, in lower case; each one is about the module that needs it.
CONDITIONS = {
    'team': ('declares `team_policy`', '`team_policy` is declared', 'under a team policy'),
    # Not `.agents/commands/fix.md`: a project without the module can have a /fix of its own there.
    'factory': ('if `.agents/lib/verify.py` exists',
                '`.agents/agentic.json#verification.require_full_before_done` is `true`'),
    'pace': ('declares `check_plan`',),
    'insight': ('declares `telemetry`', 'declares `context_digest`', 'if `.agents/lib/reports.py` exists'),
    'fleet': ('if `.agents/lib/update.py` exists',),
    'panel': ('if `.agents/lib/panel.py` exists', 'from the copy of smff'),
    'orders': ('if `.agents/lib/orders.py` exists', 'from the copy of smff'),
    'create': ('if `.agents/lib/create.py` exists', 'from the copy of smff'),
    'changes': ('if `docs/changes.md` exists', 'whoever says yes to the work of agents')}


def names():
    """{name as a text writes it: the module that owns it}: its commands, its slash commands and its files."""
    found = {'workflow-*': 'team'}
    for module, entry in optional.catalogue().items():
        # `program` has no files: what it had is in every project, and its command too.
        for name in entry['commands'] + entry['paths'] if entry['paths'] else ():
            found[name] = module
            if not name.endswith('/'):
                found[Path(name).name] = module
            if name.startswith('.agents/commands/'):
                found['/' + Path(name).stem] = module
    return found


OWNED = names()
NAMED = re.compile('|'.join(
    (r'(?<![\w-]){}' if '.' in name or name.endswith('/') else r'(?<![\w./>|-]){}(?![\w/-]|\.\w)').format(re.escape(name))
    for name in sorted(OWNED, key=len, reverse=True)))
STARTS = re.compile(r'\s*(?:[-*+]|\d+\.)\s|\s*\||#{1,6}\s')
ENDS = re.compile(r'[.;:]\s')


def units(text):
    """[line, text] of each paragraph, list item, table row and heading; in a fenced block, of each line, as code."""
    found, fence, open_ = [], False, False
    for number, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith('```'):
            fence, open_ = not fence, False
        elif fence:
            found.append([number, '`' + line.replace('`', ' ') + '`'])
        elif open_ and line.strip() and not STARTS.match(line):
            found[-1][1] += '\n' + line
        elif line.strip():
            found.append([number, line])
            open_ = True
        else:
            open_ = False
    return found


def unconditional(text):
    """`line: name` for each name of a module with no condition of that module before the end of its sentence, in the
    same paragraph, list item or row, or in the first sentence of its section: the text that follows a heading, up to
    the next heading of the same or a higher level. `verify` or `digest` is also an English word: it counts only as
    code or as the command given to bootstrap.sh."""
    found, sections, opened = [], [], None
    for number, unit in units(text):
        heading = re.match(r'(#{1,6})\s', unit)
        if heading:
            level = len(heading.group(1))
            sections = [section for section in sections if section[0] < level]
            sections.append((level, set()))
            opened = sections[-1][1]
        elif opened is not None:
            end = ENDS.search(unit)
            first = ' '.join(unit[:end.start() if end else len(unit)].lower().split())
            opened.update(module for module, words in CONDITIONS.items() if any(word in first for word in words))
            opened = None
        covered = set().union(*(section[1] for section in sections)) if sections else set()
        code = [span.span() for span in re.finditer(r'`[^`]+`', unit)]
        for match in NAMED.finditer(unit):
            name = match.group()
            if name.isalpha() and not (unit[:match.start()].endswith('bootstrap.sh ') or
                                       any(start < match.start() < end for start, end in code)):
                continue
            end = ENDS.search(unit, match.end())
            before = ' '.join(unit[:end.start() if end else len(unit)].lower().split())
            if OWNED[name] not in covered and not any(word in before for word in CONDITIONS[OWNED[name]]):
                found.append('{}: {}'.format(number + unit.count('\n', 0, match.start()), name))
    return found


def strings(value):
    """Every text in a JSON value."""
    if isinstance(value, str):
        return [value]
    items = value.values() if isinstance(value, dict) else value if isinstance(value, list) else ()
    return [text for item in items for text in strings(item)]


class TextTests(CoreTest):
    def rendered(self):
        """The core-only project with the files of every adapter, and the names of those files."""
        project = self.copy('project', source=self.core)
        before = {name for name in self.tree(project) if not name.startswith('.claude/')}
        commands = {command['name'] for command in json.loads((project / MANIFEST).read_text())['commands']}
        for cli, pattern in GENERATED.items():
            self.say(project, cli)
            self.say(project, cli, '--check')
            if cli == 'opencode':
                generated = set(json.loads((project / pattern).read_text())['command'])
            else:
                generated = {path.stem.replace('harness-', '') for path in (project.glob(pattern) if pattern else ())}
            self.assertEqual(generated, commands if pattern else set(), cli)
        return project, set(self.tree(project)) - before

    def test_what_a_module_owns_is_named_only_under_its_condition(self):
        project, generated = self.rendered()
        shipped = {name for name in self.tree(self.release) if not optional.owner(name)}
        written = {name for name in shipped if any(re.fullmatch(pattern, name) for pattern in TEXTS)}
        self.assertTrue({'AGENTS.md', '.agents/commands/done.md', '.agents/subagents/implementer/SUBAGENT.md'} <= written)
        self.assertTrue({'opencode.json', 'GEMINI.md', '.claude/agents/reviewer.md', '.cursor/commands/harness-done.md',
                         '.gemini/commands/done.toml', '.agents/hooks.json'} <= generated, generated)
        found, seen, missing = [], set(), []
        for name in sorted(written | generated):
            text = ((project if name in generated else self.release) / name).read_text(encoding='utf-8')
            for part in strings(json.loads(text)) if name.endswith('.json') else [text]:
                found += ['{}:{}'.format(name, line) for line in unconditional(part)]
                seen |= set(NAMED.findall(part))
                links = [posixpath.normpath(posixpath.join(posixpath.dirname(name), target))
                         for target in re.findall(r'\]\(([^)\s#]+)', part) if not re.match('[a-z]+:', target)]
                links += [path for path in re.findall(r'(?<![\w/-])docs/[\w./-]*\w', part)
                          if not optional.owner(path) and not path.startswith(MADE)]
                missing += ['{} -> {}'.format(name, path) for path in links
                            if path not in shipped and not any(file.startswith(path + '/') for file in shipped)]
        self.assertEqual(found, [], 'name it under a condition of CONDITIONS, or not at all')
        self.assertEqual(missing, [], 'the core alone does not have these files')
        self.assertTrue({'verify', '/fix', 'workflow-handoff', 'docs/team-policy.md'} <= seen, seen)

    def test_the_scan_finds_a_name_without_its_condition(self):
        for text, found in (
                ('Run `./.agents/bootstrap.sh verify --status`.', ['1: verify']),
                ('Run `./.agents/bootstrap.sh program --version`.', []),
                ('"$CLAUDE_PROJECT_DIR"/.agents/bootstrap.sh digest --all', ['1: digest']),
                ('If `.agents/lib/verify.py` exists, run `verify`. Then `integrate` moves\nmain.', []),
                ('Run `verify`. If `.agents/lib/verify.py` exists, it works.', ['1: verify']),
                ('Run `verify` if `.agents/lib/verify.py` exists.', []),
                ('- If `team_policy` is declared, run `verify`.', ['1: verify']),
                ('If `team_policy` is declared:\n- run workflow-init', ['2: workflow-init']),
                ('| `docs/team-policy.md` | The project declares `team_policy` |\n| `docs/telemetry.md` | Any |',
                 ['2: docs/telemetry.md']),
                ('Text.\n\n```\ndefect → /fix → integrate\n```\n', ['4: /fix', '4: integrate']),
                ('See the [policy](../docs/team-policy.md) and\n[digests](context-digest.md).',
                 ['1: docs/team-policy.md', '2: context-digest.md']),
                ('## Teams\n\nA project that declares `team_policy` runs `workflow-init`.\n\nRun `workflow-claim`.\n\n'
                 '## Other\n\nRun `workflow-claim`.', ['9: workflow-claim']),
                ('## Teams\n\nA project that declares `team_policy` runs `workflow-init`.\n\n### Deeper\n\nRun `workflow-claim`.'
                 '\n\n# Top\n\nRun `workflow-claim`.', ['11: workflow-claim']),
                ('## Teams\n\nThis part is short. If `team_policy` is declared, more.\n\nRun `workflow-claim`.',
                 ['5: workflow-claim']),
                ('You plan and you verify; emit a digest. `spec-digest`, `progress/digest/`, `fix/<item>`.', [])):
            self.assertEqual(unconditional(text), found, text)


if __name__ == '__main__':
    main()
