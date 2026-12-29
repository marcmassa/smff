#!/usr/bin/env python3
"""Check pilot reports and release evidence offline. Publication needs separate authorization."""
import argparse
from datetime import date
import json
import math
from pathlib import Path
import re
import sys

import capabilities
import git_state
import inventory
import optional
import spec_paths

SCHEMA = Path(__file__).resolve().parents[1] / 'schemas/release-evidence.json'
PILOTS = 'docs/pilots'
VERSIONS = '.agents/schemas/versions.json'
TASK = re.compile(r'^\s*-\s*\[(.?)\]\s*\*\*(T\d+)\*\*', re.MULTILINE)
MILESTONE = {'id': 'FEAT-010', 'name': 'hybrid-team-stable-release'}
SPEC_TASKS = spec_paths.spec_dir_relative(MILESTONE) + '/tasks.md'
# Evidence can change after the candidate was tested.
EVIDENCE_FILES = {'feature_list.json'} | {spec + '/tasks.md' for spec in spec_paths.spec_dir_forms(MILESTONE)}
PUBLICATION = ('Publication is not part of readiness. Tagging, packaging, marketplace publication, '
               'and announcements need the maintainer\'s explicit authorization for these artifacts.')


def schema():
    data = json.loads(SCHEMA.read_text(encoding='utf-8'))
    if data.get('format_version') != 1:
        raise ValueError('unsupported release-evidence format_version')
    return data


def _text(value, label=None):
    text = value.strip() if isinstance(value, str) else ''
    if label and not text:
        raise ValueError(label + ' is required')
    return text


def _object(value):
    return value if isinstance(value, dict) else {}


def _load(path, label):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8'))
    except OSError:
        raise ValueError(label + ' not found')
    except ValueError as error:
        raise ValueError('{} is not valid JSON: {}'.format(label, error))


def _date(dates, edge):
    text = _text(dates.get(edge))
    try:
        day = date.fromisoformat(text)
    except ValueError:
        day = None
    if not day or day.isoformat() != text:
        raise ValueError(f'date_range.{edge} must be YYYY-MM-DD')
    return day


def validate_pilot(report, clis=None):
    """Check report structure. Only readiness decides which release it covers."""
    rules = schema()['pilot']
    format_version = _object(report).get('format_version')
    if type(format_version) is not int or format_version != 1:
        raise ValueError('pilot report must be an object with format_version 1')
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{2,40}', _text(report.get('id'), 'id')):
        raise ValueError('id must be lowercase letters, digits, and hyphens')
    if report.get('kind') not in rules['kinds']:
        raise ValueError('kind must be real or synthetic')
    if report.get('context') not in list(rules['contexts']):
        raise ValueError('context must be one of ' + ', '.join(rules['contexts']))
    dates = _object(report.get('date_range'))
    if _date(dates, 'from') > _date(dates, 'to'):
        raise ValueError('date_range ends before it starts')
    if not inventory.VERSION.fullmatch(_text(report.get('framework_version'))):
        raise ValueError('framework_version must be MAJOR.MINOR.PATCH')
    for field in ('work_summary', 'baseline'):
        _text(report.get(field), field)
    humans = _participants(report, clis)
    exercises = _object(report.get('exercises'))
    for name in rules['exercises']:
        entry = _object(exercises.get(name))
        if entry.get('done') is not True:
            raise ValueError(f'exercise {name} was not carried out')
        _text(entry.get('notes'), f'exercise {name} notes')
        version = _text(entry.get('framework_version'))
        if name in rules['on_the_candidate'] and not inventory.VERSION.fullmatch(version):
            raise ValueError(f'exercise {name} framework_version must be MAJOR.MINOR.PATCH')
    metrics = _object(report.get('metrics'))
    for name in rules['metrics']:
        value = metrics.get(name)
        if type(value) is int and value >= 0:
            continue
        if not name.endswith('_minutes'):
            raise ValueError(f'metric {name} must be a non-negative integer')
        if type(value) is not float or not math.isfinite(value) or value < 0:
            raise ValueError(f'metric {name} must be finite and non-negative')
    issues = report.get('unresolved_issues')
    if not isinstance(issues, list):
        raise ValueError('unresolved_issues must be a list (empty if none)')
    for issue in issues:
        if _object(issue).get('severity') not in rules['issue_severities']:
            raise ValueError('each unresolved issue needs a severity')
        _text(issue.get('summary'), 'unresolved issue summary')
    if report['kind'] == 'real':
        review = _object(report.get('human_review'))
        if review.get('reviewed') is not True:
            raise ValueError('the report has not been reviewed by a human')
        if _text(review.get('reviewer_role'), 'human_review.reviewer_role') not in humans:
            raise ValueError('reviewer_role must match a human participant')
        _text(review.get('evidence_ref'), 'human_review.evidence_ref')
    return report


def _participants(report, clis):
    participants = report.get('participants')
    if not isinstance(participants, list) or not participants:
        raise ValueError('participants are required')
    if clis is None:
        clis = capabilities.load()['adapters']
    humans, tools = [], set()
    for person in participants:
        if _object(person).get('kind') not in ('human', 'agent'):
            raise ValueError('each participant is a human or an agent')
        role = _text(person.get('role'), 'participant role')
        cli = _text(person.get('cli'))
        if person.get('cli') is not None and cli not in clis:
            raise ValueError(f"unknown CLI: {person['cli']}")
        if person['kind'] == 'human':
            if person.get('consent') is not True:
                raise ValueError('every human participant must have given consent')
            humans.append(role)
            tools.add(cli)
    context = report['context']
    if context == 'small-team' and not 0 < len(humans) < len(participants):
        raise ValueError('a small-team pilot needs at least one human and one agent')
    if context == 'team' and len(tools - {''}) < 2:
        raise ValueError('a team pilot needs at least two humans and two supported CLIs, used by them')
    if context == 'one-cli-team' and (len(humans) < 2 or len(tools) != 1 or '' in tools):
        raise ValueError('a one-cli-team pilot needs at least two humans who use one CLI')
    computers = report.get('computers')
    if context == 'several-computers' and (type(computers) is not int or computers < 2 or not humans):
        raise ValueError('a several-computers pilot needs `computers`, two computers or more, and a human')
    return humans


def pilot_reports(root, clis=None):
    for path in sorted((Path(root) / PILOTS).glob('*.json')):
        try:
            yield path.name, validate_pilot(_load(path, path.name), clis), None
        except ValueError as error:
            yield path.name, None, str(error)


def _pilot_gaps(root, version, clis):
    rules, gaps, real, covered, older = schema()['pilot'], [], [], set(), {}
    for name, report, error in pilot_reports(root, clis):
        if error:
            gaps.append('pilot report {} is invalid: {}'.format(name, error))
        elif report['kind'] == 'real':
            real.append(report)
            others = [step for step in rules['on_the_candidate']
                      if report['exercises'][step]['framework_version'].strip() != version]
            if others:
                older.setdefault(report['context'], []).append(
                    '{} did {} on another'.format(report['id'], ', '.join(others)))
            else:
                covered.add(report['context'])
    for context in rules['required_contexts']:
        if context not in covered:
            why = ' that ended on {}: {}'.format(version, '; '.join(older[context])) if context in older else ''
            gaps.append('no reviewed real pilot report for the {} context{}'.format(context, why))
    limits = ['no real pilot covered the {} context: {}'.format(context, people)
              for context, people in rules['contexts'].items() if context not in covered]
    summaries = [' '.join(report['work_summary'].split()).casefold() for report in real]
    if len(set(summaries)) < len(summaries):
        gaps.append('pilot reports must describe distinct work')
    blockers = ['pilot {}: {}'.format(report['id'], issue['summary'])
                for report in real for issue in report['unresolved_issues'] if issue['severity'] == 'blocker']
    return gaps, blockers, limits


def _task_gaps(root):
    spec = spec_paths.find_spec_dir(root, MILESTONE, bases=(spec_paths.PRIMARY_BASE,), marker='tasks.md')
    if spec is None:
        return ['{} not found'.format(SPEC_TASKS)]
    tasks = TASK.findall((spec / 'tasks.md').read_text(encoding='utf-8'))
    required = [f'T{n}' for n in range(1, 28)]
    seen = {name for _, name in tasks}
    missing = [name for name in required if name not in seen]
    if missing:
        return ['milestone tasks not found in tasks.md: ' + ', '.join(missing)]
    unchecked = [name for mark, name in tasks if name in required and mark.lower() != 'x']
    return ['milestone tasks not checked: ' + ', '.join(unchecked)] if unchecked else []


def _evidence(path):
    return path in EVIDENCE_FILES or path.startswith(('releases/', 'progress/', 'docs/pilots/'))


def _ci_gaps(root, version, candidate):
    commits = optional.gate('team', 'git_candidate')
    try:
        record = _load(Path(root) / 'releases' / version / 'ci.json', 'releases/{}/ci.json'.format(version))
    except ValueError as error:
        return ['mandatory CI evidence: ' + str(error)]
    if not isinstance(record, dict):
        return ['mandatory CI evidence: ci.json must be an object']
    gaps, revision = [], record.get('revision')
    try:
        commits.require_commit(root, revision, 'CI revision')
        commits.require_ancestor(root, revision, candidate, 'CI revision')
        later = [path for path in commits.changed_paths(root, revision, candidate) if not _evidence(path)]
        if later:
            gaps.append(f"code changed after the CI run ({revision[:12]}): {', '.join(sorted(later)[:5])}")
    except ValueError as error:
        gaps.append('CI evidence: {}'.format(error))
    results, places, rules = _object(record.get('results')), _object(record.get('ran_on')), schema()['release']
    for combination in rules['ci_matrix']:
        if results.get(combination) != 'success':
            gaps.append('CI did not succeed on ' + combination)
        ran = _object(places.get(combination))
        system = _text(ran.get('system')).lower()
        if (_text(ran.get('where')) not in rules['ci_places'] or not _text(ran.get('architecture'))
                or not system.startswith(combination.split('-')[0])):
            gaps.append(f'CI evidence does not name where {combination} ran, its system and its architecture')
    return gaps if _text(record.get('run_reference')) else gaps + ['CI evidence names no run']


def _matrix(root):
    try:
        data = capabilities.load(root)
        path = root / capabilities.DOCUMENT
        current = path.is_file() and path.read_text(encoding='utf-8') == capabilities.render(data)
        return data['adapters'], [] if current else ['compatibility matrix document is out of date']
    except (ValueError, OSError, KeyError, TypeError, AttributeError) as error:
        return None, [f'compatibility matrix is invalid: {error}']


def _defect_blockers(root, version):
    rules, gaps, blockers = schema(), [], []
    severities = rules['pilot']['issue_severities']
    name = f'releases/{version}/defects.json'
    try:
        defects = _load(root / name, name)
    except ValueError as error:
        return [f'register of defects: {error}'], []
    for entry in defects if isinstance(defects, list) else [None]:
        defect = _object(entry)
        summary = _text(defect.get('summary'))
        category = _text(defect.get('category'))
        severity = _text(defect.get('severity'))
        if (not summary or defect.get('status') not in rules['release']['defect_statuses']
                or category not in [*rules['release']['blocker_categories'], 'other']
                or (category == 'other' or 'severity' in defect) and severity not in severities):
            gaps.append('defects.json has a malformed entry')
        elif defect['status'] == 'resolved':
            if not _text(defect.get('disposition')):
                gaps.append('resolved defect without a disposition: ' + summary)
        elif category != 'other' or severity == 'blocker':
            blockers.append(f'{summary} ({category})')
    return gaps, blockers


def readiness(root, version):
    """Return the readiness report for a version. Reads only."""
    root = Path(root).resolve()
    if not inventory.VERSION.fullmatch(str(version)):
        raise ValueError('version must be MAJOR.MINOR.PATCH')
    candidate = git_state.head(root)
    try:
        declared = _object(_load(root / VERSIONS, VERSIONS)).get('framework_version')
    except ValueError:
        declared = None
    missing = [] if version == declared else ['framework_version is {}, not {}'.format(declared, version)]
    clis, matrix_gaps = _matrix(root)
    missing += _task_gaps(root) + _ci_gaps(root, version, candidate) + matrix_gaps
    pilot_gaps, pilot_blockers, limits = _pilot_gaps(root, version, clis)
    defect_gaps, defect_blockers = _defect_blockers(root, version)
    blockers = pilot_blockers + defect_blockers
    missing += pilot_gaps + defect_gaps + ['unresolved release blocker: ' + item for item in blockers]
    dirty = [path for path in optional.gate('team', 'git_candidate').candidate_paths_dirty(root) if not _evidence(path)]
    if dirty:
        missing.append('uncommitted changes outside evidence paths: ' + ', '.join(sorted(dirty)[:5]))
    return {'format_version': 1, 'version': version, 'candidate': candidate,
            'framework_version': declared, 'limits': limits,
            'status': 'ready' if not missing else 'release-candidate', 'missing': missing,
            'unresolved_blockers': len(blockers), 'publication': PUBLICATION}


def render(report):
    lines = ['release {} — {}'.format(report['version'], report['status']),
             'candidate {}'.format(report['candidate'])]
    lines += ['  missing: ' + item for item in report['missing']] + ['  limits: ' + item for item in report['limits']]
    return '\n'.join(lines + [report['publication']])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', default='.')
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('pilot').add_argument('file')
    ready = sub.add_parser('readiness')
    ready.add_argument('version')
    ready.add_argument('--write', action='store_true', help='also write releases/<version>/readiness.json')
    args = parser.parse_args(argv)
    try:
        if args.command == 'pilot':
            report = validate_pilot(_load(args.file, args.file), capabilities.load(args.root)['adapters'])
            message = 'valid report. Check eligibility with release-readiness' if report['kind'] == 'real' else \
                'synthetic: valid, but never counts as a real pilot'
            print('pilot {} ({}): {}'.format(report['id'], report['context'], message))
            return 0
        report = readiness(args.root, args.version)
        print(render(report))
        if args.write:
            target = Path(args.root) / 'releases' / args.version / 'readiness.json'
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(report, indent=2, sort_keys=True) + '\n', encoding='utf-8')
        return 0 if report['status'] == 'ready' else 1
    except (ValueError, OSError, KeyError) as error:
        print('[FAIL] release: {}'.format(error), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
