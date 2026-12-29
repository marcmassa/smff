"""Locked, compare-and-swap changes to the work records of a project with a team policy.

Every operation that changes state reads feature_list.json and the work record
under the workflow lock, validates exactly the text it read, and writes only if
that text is still on disk. Concurrent commands therefore serialize, and a
stale snapshot can never overwrite a newer record.

os.rename makes one file atomic; it cannot make feature_list.json and a work
record change together. The journal records intent first, so a crash between
writes is detected instead of being mistaken for a consistent state. Recovery
only restores the prior state; the transition is then rerun and revalidated.
"""
import os
from pathlib import Path, PurePosixPath

import git_state
import safe_fs
from team_policy import load_active_policy
from workflow import STATUSES, find_feature
from workflow_state import load_state_text, read_record_text, record_relative
from workflow_store import (FEATURE_LIST, JOURNAL, StateConflict, refuse_incomplete, load_json, render_json,
                            workflow_lock, write_state_json)

UNMANAGED = 'this operation requires an active team_policy in .agents/agentic.json'
SCHEMA = Path(__file__).resolve().parents[1] / 'schemas/work-record.json'
TYPES = {'string': str, 'array': list}
# Optional or nullable nested fields; a wrong type is refused instead of crashing later.
NESTED = {'approval': (dict, type(None)), 'handoff': (dict, str, type(None)),
          'lightweight': (dict,), 'checks': (list,), 'closing_review': (dict, type(None)),
          'pending_hook': (dict,), 'scope_changes': (list,), 'blocked_from': (str,),
          'blocked_reason': (str,), 'spec_dir': (str, type(None)), 'branch': (str, type(None)),
          'worktree': (str, type(None)), 'superseded_evidence': (list,),
          'claim': (dict,), 'claim_history': (list,), 'handoff_history': (list,)}
LIST_OF_OBJECTS = ('evidence', 'checks', 'scope_changes')


def validate_record(record):
    if not isinstance(record, dict):
        raise ValueError('work record must be an object')
    schema = load_json(SCHEMA)
    if record.get('format_version') != schema['format_version']:
        raise ValueError('unsupported work record format_version {!r}; this framework supports '
                         '{}: migrate the record before retrying'.format(
                             record.get('format_version'), schema['format_version']))
    for field, kind in schema['required'].items():
        value = record.get(field)
        if not isinstance(value, TYPES[kind]) or (kind == 'string' and not value.strip()):
            raise ValueError('work record {} must be a nonempty {}'.format(field, kind))
    for field in schema['present_nullable']:
        if field not in record:
            raise ValueError('work record must declare ' + field)
    for field, kinds in NESTED.items():
        if field in record and not isinstance(record[field], kinds):
            raise ValueError('work record {} has an invalid type'.format(field))
    for field in LIST_OF_OBJECTS:
        if not all(isinstance(item, dict) for item in record.get(field) or []):
            raise ValueError('work record {} entries must be objects'.format(field))
    if not (record['branch'] or record['worktree']):
        raise ValueError('work record requires a branch or worktree')
    if record['risk'] not in ('full', 'lightweight'):
        raise ValueError('work record risk must be full or lightweight')
    if record['status'] not in STATUSES:
        raise ValueError('work record status is invalid')
    if not git_state.OBJECT_ID.match(record['revision']):
        raise ValueError('work record revision must be a full Git object id')


def managed(root):
    """Load what a record-changing operation needs, refusing unmanaged projects."""
    root_path, text, data = load_state_text(root)
    refuse_incomplete(root_path)
    policy = load_active_policy(root_path)
    if policy is None:
        raise ValueError(UNMANAGED)
    return root_path, text, data, policy


def update_record(root, feature_id, mutate):
    """Apply mutate(root_path, feature, policy, record) to the current record, atomically."""
    with workflow_lock(root):
        root_path, _text, data, policy = managed(root)
        feature = find_feature(data, feature_id)
        text, record = read_record_text(root_path, feature)
        if record is None:
            raise ValueError('no work record for {}; run workflow-init first'.format(feature_id))
        if record['feature_id'] != feature['id'] or record['status'] != feature.get('status'):
            raise ValueError('work record is inconsistent with feature_list')
        result = mutate(root_path, feature, policy, record)
        validate_record(record)
        write_state_json(root_path, record_relative(feature), text, record)
    return result


def _allowed_journal_path(relative):
    if relative == FEATURE_LIST:
        return True
    path = PurePosixPath(relative)
    return (not path.is_absolute() and len(path.parts) == 3 and path.parts[:2] == ('progress', 'work')
            and path.suffix == '.json' and not path.name.startswith('.')
            and '..' not in path.parts)


def create_exclusive(root, relative, text):
    with safe_fs._directory_of(root, relative, create=True) as (descriptor, name):
        handle = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644,
                         dir_fd=descriptor)
        with os.fdopen(handle, 'w', encoding='utf-8') as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.fsync(descriptor)


def _begin(root, feature_id, target, entries):
    body = render_json({'format_version': 1, 'feature_id': feature_id, 'target': target,
                        'files': entries})
    try:
        create_exclusive(root, JOURNAL, body)
    except FileExistsError:
        refuse_incomplete(root)
        raise


def commit_transition(root, feature_id, target, changes):
    """Apply [(relative, before_text, after_text)] under the lock and a write-ahead journal.

    `before_text` must be the text the caller validated. If any file differs now,
    nothing is written (compare-and-swap), so a stale snapshot cannot win.
    """
    entries = [{'path': relative, 'before': before, 'after': after}
               for relative, before, after in changes]
    with workflow_lock(root):
        refuse_incomplete(root)
        for entry in entries:
            if not _allowed_journal_path(entry['path']):
                raise ValueError('transition names a path outside workflow state')
            if not isinstance(entry['before'], str):
                raise ValueError('transition requires the validated prior text of ' + entry['path'])
            if safe_fs.read_text(root, entry['path']) != entry['before']:
                raise StateConflict('{} changed after validation; nothing was written, rerun '
                                    'the transition'.format(entry['path']))
        _begin(root, feature_id, target, entries)
        try:
            for entry in entries:
                safe_fs.write_text(root, entry['path'], entry['after'])
        except Exception:
            # An ordinary failure can undo itself. A hard crash skips this and is
            # caught later because the journal remains on disk.
            for entry in entries:
                safe_fs.write_text(root, entry['path'], entry['before'])
            safe_fs.unlink(root, JOURNAL)
            raise
        safe_fs.unlink(root, JOURNAL)
