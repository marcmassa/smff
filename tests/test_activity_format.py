"""The activity log for other programs (R11): docs/telemetry.md says what .agents/schemas/activity.json does, and a project
that builds with a program of its own, which knows only that format, appears in the panel with its agents and its tests."""
import json
import re
import subprocess
import sys
import threading
from unittest import TestCase, main

from panel_support import ROOT, PanelTest, feature

import activity  # noqa: E402
import events  # noqa: E402
import panel  # noqa: E402
import panel_actions  # noqa: E402
import panel_files  # noqa: E402
import panel_git  # noqa: E402
import panel_measures  # noqa: E402
import reports  # noqa: E402

SCHEMA = json.loads((ROOT / '.agents/schemas/activity.json').read_text(encoding='utf-8'))
PAGE = (ROOT / 'docs/telemetry.md').read_text(encoding='utf-8')
REPORTS = (ROOT / '.agents/lib/reports.py').read_text(encoding='utf-8')
LOG = PAGE.split('\n## The activity log\n')[1].split('\n## ')[0]


def rows(heading):
    """{first cell, without its marks: the other cells} of the table whose first column has this heading."""
    table = re.search(r'(?m)^\| {}.*\n\|[-|]+\n((?:\|.*\n)+)'.format(heading), LOG).group(1)
    cells = [[cell.strip() for cell in line.strip('|').split('|')] for line in table.splitlines()]
    return {first.strip('`'): others for first, *others in cells}


def fields(cell):
    """The fields that a cell names, as the schema has them: {name: its kind, or the list of its values}."""
    return {name: re.findall(r'`(\w+)`', kind) or kind for name, kind in re.findall(r'`(\w+)` \(([^)]*)\)', cell)}


class PageTests(TestCase):
    def test_r19_the_page_names_each_action_that_leaves_a_line_and_no_other(self):
        said = LOG.split('The names of `action`: ')[1].split('To complete a plan')[0]
        logged = {name for name, action in panel_actions.ACTIONS.items() if action.logged}  # with those of `orders`: `panel` adds them
        self.assertIn('order', logged)
        self.assertEqual(set(re.findall(r'`([\w-]+)`', said)) - {'action', 'orders', 'create'}, logged)

    def test_r18_the_page_says_how_a_question_waits_and_is_answered(self):
        said = ' '.join(LOG.split('\n### Reports\n')[1].split())
        self.assertLessEqual(set(re.findall(r"add_argument\('(?:--answer|--read-answer|--wait|--minutes|--ask|--title|--by|--project)'", REPORTS)),
                             {"add_argument('{}'".format(name) for name in re.findall(r'--[a-z-]+', said)})
        for words in ('waits {} minutes'.format(reports.MINUTES), '{:,} at most'.format(reports.LONGEST), 'newest {}'.format(reports.KEEP),
                      '{} KB'.format(reports.LIMIT // 1024), '`<id>.answer.md`', '3 when there is no answer yet', 'An answer approves no spec'):
            self.assertIn(words, said)
        self.assertEqual(set(re.findall(r'`(\w+):`', said)), set(reports.FIELDS))

    def test_r11_the_page_has_every_event_and_field_of_the_schema_and_no_other(self):
        self.assertEqual({event: fields(others[-1]) for event, others in rows('Event').items()},
                         {event: entry['fields'] for event, entry in SCHEMA['events'].items()})

    def test_r11_the_page_has_what_every_line_has_and_the_kinds_of_the_values(self):
        said = {name: others[0] for name, others in rows('Field').items()}
        self.assertEqual(said, dict(dict.fromkeys(SCHEMA['always'], 'yes'), **dict.fromkeys(SCHEMA['optional'], 'no')))
        self.assertEqual(set(rows('Kind')), set(SCHEMA['kinds']))

    def test_r11_the_page_says_where_the_files_are_and_how_large(self):
        self.assertEqual(set(rows('File')), set(SCHEMA['files']) - {'folder'})
        self.assertIn('$(git rev-parse --git-common-dir)/smff/', SCHEMA['files']['folder'])
        limit = '{:,} bytes'.format(activity.LIMIT)
        for said in ('$(git rev-parse --git-common-dir)/smff/', '`.harness/`', '0700', '0600', limit, 'exclusive `flock`',
                     'shared `flock`', 'one write', '| `v` | yes | {}, '.format(SCHEMA['format_version'])):
            self.assertIn(said, LOG)
        self.assertIn(limit, SCHEMA['writing'])

    def test_r11_the_line_of_the_page_is_a_line_that_the_panel_reads_whole(self):
        [line] = re.findall(r'```json\n(.*)\n```', LOG)
        read, why = panel_files._event(line.encode())
        self.assertIsNone(why)
        said = json.loads(line)
        self.assertLessEqual(set(said) - set(SCHEMA['always']), set(events.KNOWN[said['event']]))
        self.assertEqual({name: read[name] for name in said if name not in ('v', 'at')},
                         {name: value for name, value in said.items() if name not in ('v', 'at')})


# A driver as another team could write it. It knows the page and nothing of SMFF: it runs in Python's isolated mode.
DRIVER = '''
import fcntl, json, os, subprocess, sys
from datetime import datetime, timedelta, timezone

LIMIT = 2000000
shared = subprocess.check_output(['git', 'rev-parse', '--git-common-dir'], text=True).strip()
place = os.path.join(shared, 'smff')
os.makedirs(place, mode=0o700, exist_ok=True)

def tell(seconds_ago, event, feature=None, **fields):
    at = datetime.now(timezone.utc) - timedelta(seconds=seconds_ago)
    line = dict(v=1, at=at.strftime('%Y-%m-%dT%H:%M:%SZ'), event=event, feature=feature, agent='brick-driver', **fields)
    data = json.dumps(line).encode() + b'\\n'
    path = os.path.join(place, 'tests.jsonl' if event == 'tests finished' else 'activity.jsonl')
    with os.fdopen(os.open(path, os.O_RDWR | os.O_CREAT | os.O_APPEND, 0o600), 'r+b', buffering=0) as log:
        fcntl.flock(log, fcntl.LOCK_EX)
        size = os.fstat(log.fileno()).st_size
        if size + len(data) >= LIMIT:
            kept = os.pread(log.fileno(), LIMIT // 2, size - LIMIT // 2).partition(b'\\n')[2]
            log.truncate(0)
            data = kept + data
        log.write(data)

tell(9, 'session started', session='s1')
tell(9, 'turn started', session='s1')
tell(8, 'agent started', 'F-1', session='s1', id='a1', type='bricklayer')
tell(7, 'agent started', 'F-1', session='s1', id='a2', type='inspector')
tell(6, 'agent finished', 'F-1', session='s1', id='a2', type='inspector')
tell(5, 'tests finished', suite='walls', tree=None, tests=12, failed=1, skipped=0, seconds=3.5,
     slowest=[['holds the roof', 2.5]], failures=['holds the roof'])
tell(4, 'work stopped', 'F-1', reason='budget')
print(*sorted({name.split('.')[0] for name in sys.modules if hasattr(sys.modules[name], '__file__')}))
'''


class OtherProgramTests(PanelTest):
    def setUp(self):
        super().setUp()
        self.features(feature(1, 'house', 'in_progress'))
        self.start()

    def test_r11_a_project_with_its_own_driver_appears_with_its_agents_and_tests(self):
        old = json.dumps({'v': 1, 'at': '2025-12-21T12:00:00Z', 'event': 'tests finished', 'feature': None, 'agent': 'brick-driver',
                          'suite': 'old', 'failures': ['x' * 190] * 40}) + '\n'
        tests = self.write('.git/smff/tests.jsonl', old * (activity.LIMIT // len(old)))
        self.assertGreater(tests.stat().st_size + 300, activity.LIMIT - len(old))
        self.write('.git/smff/tests.jsonl', tests.read_text() + ' ' * (activity.LIMIT - tests.stat().st_size - 2) + '\n')
        ran = subprocess.run([sys.executable, '-I', '-c', DRIVER], cwd=str(self.project), env=self.env, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual((ran.returncode, ran.stderr), (0, ''))
        ours = {path.stem for path in (ROOT / '.agents').rglob('*.py')}
        self.assertEqual(set(ran.stdout.split()) & ours, set(), 'the driver has nothing of SMFF')
        self.assertEqual([path.name for path in (self.project / '.agents').iterdir()], ['agentic.json'], 'nor has the project')
        self.assertLess(tests.stat().st_size, activity.LIMIT)

        server = panel.Server(0, self.project)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(panel_git._RUNNING.update, stopped=False)
        for done in (server.projects.stop, server.server_close, server.shutdown):
            self.addCleanup(done)
        [data] = server.projects.data()['projects']
        self.assertEqual((data['skipped'], data['problems']), ({'lines': 0, 'events': 0, 'versions': 0}, []))
        self.assertEqual(data['overview']['working'], 2, 'the session and the one that has not finished')
        [day] = server.projects.agents(None)['projects']
        self.assertEqual([(one['kind'], one.get('type'), one['cli'], one.get('feature'), one['working']) for one in day['agents']],
                         [('session', None, 'brick-driver', None, True), ('agent', 'bricklayer', 'brick-driver', 'F-1', True),
                          ('agent', 'inspector', 'brick-driver', 'F-1', False)])
        [sums] = server.projects.apart(panel_measures.of)['projects']
        self.assertIn({'suite': 'walls', 'test': 'holds the roof'}, sums['failing'])
        self.assertIn(('walls', 12, 3.5), [(run.get('suite'), run.get('tests'), run.get('seconds')) for one in sums['measures']
                                           if one['id'] == 'test_time' for run in one['rows']])
        [line] = server.projects.line()['projects']
        self.assertIn('budget', json.dumps(line['timeline']))


if __name__ == '__main__':
    main()
