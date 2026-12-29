"""Digest-bound SDD approvals; local decisions are declared, never authenticated."""
import hashlib
from pathlib import Path
import re

DIGEST_PREFIX = b'harness-sdd-spec-v1\0'
TASK_PREFIX = b'harness-sdd-tasks-v1\0'
CHECKBOX_MARKER = re.compile(rb'^([ \t]*(?:[-*+]|\d+[.)])?[ \t]*\[).?(\])(?!\()', re.MULTILINE)


def spec_digest(requirements_bytes, design_bytes):
    """Hash raw bytes with unambiguous ordering and lengths; tasks are excluded."""
    digest = hashlib.sha256()
    digest.update(DIGEST_PREFIX)
    for content in (requirements_bytes, design_bytes):
        if not isinstance(content, bytes):
            raise ValueError('spec content must be bytes')
        digest.update(len(content).to_bytes(8, 'big'))
        digest.update(content)
    return digest.hexdigest()


def digest_from_spec_dir(spec_dir):
    directory = Path(spec_dir)
    return spec_digest((directory / 'requirements.md').read_bytes(),
                       (directory / 'design.md').read_bytes())


def task_structure_digest(tasks_bytes):
    """Hash tasks.md with completion markers blanked, so only progress is free to change."""
    if not isinstance(tasks_bytes, bytes):
        raise ValueError('task content must be bytes')
    normalized = CHECKBOX_MARKER.sub(rb'\1 \2', tasks_bytes)
    return hashlib.sha256(TASK_PREFIX + normalized).hexdigest()
