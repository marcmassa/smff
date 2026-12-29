"""The only substitutions allowed in an observation. All need a named field and a reason."""
from datetime import datetime
import hashlib
import os
import re
import struct

from .observe import Failure

INDEXES = ['file:project/.git/index', 'file:real project/.git/index', 'file:main/.git/worktrees/project/index',
           'file:project/child/.git/index']  # also those of linked-root, worktree and submodule
MOMENT = rb'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ'
TEMP = rb'[a-z0-9_]{8}'
KINDS = {'root', 'pid', 'moment', 'temp', 'index-stat'}


def index_stat(data):
    """Git index v2/v3 with SHA-1. Retain paths, stages, object IDs, modes, flags and extensions."""
    def require(ok):
        if not ok:
            raise Failure('invalid or unsupported Git index for index-stat')

    require(len(data) >= 32 and hashlib.sha1(data[:-20]).digest() == data[-20:])
    body = bytearray(data[:-20])
    signature, version, count = struct.unpack_from('>4sII', body)
    require(signature == b'DIRC' and version in (2, 3))
    pos = 12
    for _ in range(count):
        require(pos + 62 < len(body))
        # Two timestamps (seconds and fractions), device and inode of this copy.
        body[pos:pos+24] = bytes(24)
        extended = body[pos+60] & 0x40
        require(not extended or version == 3)
        start = pos + (64 if extended else 62)
        end = body.find(b'\0', start)
        require(end > start)
        pos += (end - pos + 8) // 8 * 8
        require(pos <= len(body))
    return bytes(body) + hashlib.sha1(body).digest()


def temp_path(fields, rule, token):
    """Exactly one whole path, never a glob that can collapse two different files."""
    prefix, suffix = rule['after'], rule.get('before', '')
    pattern = re.compile(re.escape(prefix) + TEMP.decode() + re.escape(suffix))
    paths = {key.partition(':')[2] for key in fields if key.startswith('mode:')}
    matches = [path for path in paths if pattern.fullmatch(path)]
    if len(matches) != 1:
        raise Failure(f'temp path {prefix!r} matched {len(matches)} names')
    old = matches[0]
    random_part = old[len(prefix):len(prefix)+8].encode()
    new = prefix + token(random_part).decode() + suffix
    if new in paths:
        raise Failure(f'temp path collides with {new!r}')
    for key in list(fields):
        kind, _, path = key.partition(':')
        if path == old or path.startswith(old + '/'):
            fields[kind + ':' + new + path[len(old):]] = fields.pop(key)
    for key, path in fields.items():
        if key.startswith('hardlink:') and (path == old or path.startswith(old + '/')):
            fields[key] = new + path[len(old):]


def normalize(fields, rules, world, pid):
    """Match literal context on both sides. A missing or ambiguous substitution is an error."""
    temps = {}

    def token(raw):
        # A name printed by a command must still identify the same file after substitution.
        return temps.setdefault(raw, f'<temp-{len(temps)}>'.encode())

    patterns = dict(root=re.escape(os.fsencode(world)), pid=rb'(?<!\d)' + str(pid).encode() + rb'(?!\d)',
                    moment=MOMENT, temp=TEMP)
    for rule in rules:
        if rule['field'] == 'path':
            temp_path(fields, rule, token)
    original = fields.copy()
    for rule in rules:
        field, value = rule['field'], rule['value']
        if field == 'path':
            continue
        data = fields.get(field)
        if not isinstance(data, bytes):
            raise Failure(f'no byte field {field!r} for {value}')
        if value == 'index-stat':
            fields[field] = index_stat(data)
            continue
        prefix, suffix = (re.escape(rule.get(key, '').encode()) for key in ('after', 'before'))
        pattern = prefix + b'(' + patterns[value] + b')' + suffix
        found = list(re.finditer(pattern, data))
        if len(found) != 1:
            raise Failure(f'{field}: {value} matched {len(found)} times')
        match = found[0]
        if value == 'moment':
            try:
                datetime.strptime(match[1].decode(), '%Y-%m-%dT%H:%M:%SZ')
            except ValueError as error:
                raise Failure(f'{field}: invalid moment {match[1]!r}') from error
        first, last = match.span(1)
        marker = token(match[1]) if value == 'temp' else b'<' + value.encode() + b'>'
        if marker in original[field]:
            raise Failure(f'{field}: literal {marker!r} collides with normalization')
        fields[field] = data[:first] + marker + data[last:]


def text(value):
    return isinstance(value, str) and bool(value.strip())


def validate(case):
    for group in ('normalize', 'accept'):
        rules = case.get(group, [])
        if not isinstance(rules, list):
            raise Failure(f'{group} must be a list')
        accepted = set()
        for rule in rules:
            if not isinstance(rule, dict) or not text(rule.get('reason')):
                raise Failure(f'{group} needs a nonblank reason')
            field = rule.get('field')
            if not text(field):
                raise Failure(f'{group} needs one field')
            if group == 'accept':
                if set(rule) != {'field', 'reason', 'python', 'rust'} or field in accepted:
                    raise Failure(f'need one exact python/rust pair for {field}')
                if any(type(rule[k]) not in (int, str, type(None)) for k in ('python', 'rust')):
                    raise Failure(f'{field} needs a string, integer or null')
                if rule['python'] == rule['rust']:
                    raise Failure(f'{field} is not a difference')
                accepted.add(field)
                continue
            value = rule.get('value')
            if not text(value) or value not in KINDS or set(rule) - {'field', 'reason', 'value', 'after', 'before'}:
                raise Failure(f'unknown normalization for {field}')
            if any(not isinstance(rule.get(k, ''), str) for k in ('after', 'before')):
                raise Failure(f'{field} needs literal context')
            if value == 'index-stat':
                if field not in INDEXES or 'before' in rule or 'after' in rule:
                    raise Failure(f'index-stat requires one of {INDEXES}')
            elif field == 'path' and value != 'temp':
                raise Failure('only temp applies to a path')
            elif value == 'temp' and not text(rule.get('after')):
                raise Failure('temp needs a literal prefix in after')
