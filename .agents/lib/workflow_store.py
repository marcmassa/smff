"""Workflow state persistence: symlink-safe reads, compare-and-swap writes.

What changes two files at once, with a journal, is in workflow_io (module `team`); every project refuses to go on
while a journal is there.

Every mutation runs under safe_fs.workflow_lock and writes only if each file
still holds the exact text that was validated, so a stale snapshot never
overwrites a newer file.
"""
import json
from pathlib import Path

import safe_fs
from safe_fs import StateConflict, workflow_lock  # noqa: F401  (re-exported)

JOURNAL = 'progress/work/.transition-journal.json'
FEATURE_LIST = 'feature_list.json'


def load_json(path):
    """Read JSON from a path outside workflow state (manifest, schema, policy)."""
    return json.loads(Path(path).read_text(encoding='utf-8'))


def repository_path(root, configured, field):
    """Resolve a configured path, refusing traversal and symlink escapes."""
    if not (isinstance(configured, str) and configured.strip()):
        raise ValueError(field + ' must be a path')
    base = Path(root).resolve()
    resolved = (base / configured).resolve()
    try:
        resolved.relative_to(base)
    except ValueError:
        raise ValueError(field + ' must stay inside the repository')
    return resolved


def parse_json(text, label):
    try:
        return json.loads(text)
    except ValueError as error:
        raise ValueError('{} is not valid JSON: {}'.format(label, error))


def render_json(value):
    return json.dumps(value, indent=2, ensure_ascii=False) + '\n'


def read_state_json(root, relative):
    """Return (text, value) for a state file, or (None, None) when absent."""
    text = safe_fs.read_text(root, relative)
    return (None, None) if text is None else (text, parse_json(text, relative))


def write_state_json(root, relative, expected_text, value):
    safe_fs.write_if_unchanged(root, relative, expected_text, render_json(value))


def refuse_incomplete(root):
    if safe_fs.exists(root, JOURNAL):
        raise ValueError('incomplete workflow mutation detected ({}); inspect it, then run '
                         './.agents/bootstrap.sh workflow-rollback'.format(JOURNAL))
