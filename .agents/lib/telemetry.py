#!/usr/bin/env python3
"""Opt-in flow telemetry to PostHog, told by events.py; standard library only. See docs/telemetry.md.

Off unless `telemetry.posthog` is in .agents/agentic.json AND the token env var is set AND
HARNESS_TELEMETRY is not `off`. Sending is fire-and-forget: it never blocks, never fails a
command, and only sends properties that pass a guard (no paths, no free text, no code).
"""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys

KEY = re.compile(r'^[a-z][a-z0-9_]{0,40}$')
TEXT = re.compile(r'^[A-Za-z0-9_.:+ -]*$')
DEFAULT_HOST = 'https://us.i.posthog.com'
TIMEOUT = 3


def _settings(root):
    try:
        manifest = json.loads((Path(root) / '.agents/agentic.json').read_text())
        config = (manifest.get('telemetry') or {}).get('posthog')
    except (OSError, ValueError, AttributeError):
        return None
    if not isinstance(config, dict) or os.environ.get('HARNESS_TELEMETRY', '').strip().lower() == 'off':
        return None
    token = os.environ.get(str(config.get('token_env') or 'POSTHOG_API_KEY'), '')
    if not token:
        return None
    host = config.get('host') or os.environ.get('POSTHOG_HOST') or DEFAULT_HOST
    return {'token': token, 'host': str(host).rstrip('/'), 'project': config.get('project_label')}


def agent():
    if os.environ.get('HARNESS_AGENT'):
        return os.environ['HARNESS_AGENT']
    if os.environ.get('CLAUDECODE'):
        return 'claude-code'
    if any(name.startswith('CODEX_') for name in os.environ):
        return 'codex'
    if os.environ.get('GEMINI_CLI'):
        return 'gemini'
    return 'unknown'


def _version(root):
    for base in (Path(root), Path(__file__).resolve().parents[2]):
        try:
            return json.loads((base / '.agents/schemas/versions.json').read_text())['framework_version']
        except (OSError, ValueError, KeyError):
            continue
    return 'unknown'


def _safe_text(value):
    return isinstance(value, str) and len(value) <= 64 and TEXT.fullmatch(value) is not None


def guard(properties):
    """Keep only keys and values that cannot carry code, paths or free text."""
    kept = {}
    for key, value in (properties or {}).items():
        if not isinstance(key, str) or not KEY.fullmatch(key):
            continue
        if isinstance(value, (bool, int, float)) or _safe_text(value):
            kept[key] = value
        elif isinstance(value, list) and len(value) <= 20 and all(_safe_text(item) for item in value):
            kept[key] = list(value)
    return kept


def payload(root, event, properties):
    settings = _settings(root)
    if settings is None:
        return None, None
    who = agent()
    props = guard(properties)
    props.update(harness_agent=who, harness_version=_version(root))
    if _safe_text(settings['project']) and settings['project']:
        props['harness_project'] = settings['project']
    props['$lib'] = 'harness-sdd'
    props['$set'] = {'tooling': 'agent-factory', 'agent': who, '$internal_or_test_user': True}
    body = {'api_key': settings['token'], 'event': event,
            'distinct_id': os.environ.get('HARNESS_TELEMETRY_DISTINCT_ID') or who + '-factory',
            'properties': props, 'timestamp': datetime.now(timezone.utc).isoformat()}
    return settings['host'] + '/i/v0/e/', body


def _post(url, body):
    try:
        import urllib.request  # only here: it is slow to load, and most events send nothing
        request = urllib.request.Request(url, json.dumps(body).encode(), {'Content-Type': 'application/json'})
        urllib.request.urlopen(request, timeout=TIMEOUT).read()
    except Exception:  # noqa: BLE001 - telemetry never fails anything
        pass


def receive(root, event, properties, log):
    """Send one event of events.py without waiting for it: only its `properties`, never `log`. Never raises."""
    if properties is None:
        return
    try:
        url, body = payload(root, 'harness ' + event, properties)
        if url is None:
            return
        if os.environ.get('HARNESS_TELEMETRY_SYNC') == '1':
            _post(url, body)
            return
        child = subprocess.Popen([sys.executable, __file__, '--send'], stdin=subprocess.PIPE,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        child.stdin.write(json.dumps({'url': url, 'body': body}).encode())
        child.stdin.close()
    except Exception:  # noqa: BLE001
        pass


def main(argv=None):
    """`--send`: post the request on standard input, in the process that `receive` leaves behind."""
    if (sys.argv[1:] if argv is None else argv) != ['--send']:
        print('Usage: telemetry.py --send, with a request on standard input; to tell an event: emit.py', file=sys.stderr)
        return 2
    try:
        data = json.loads(sys.stdin.read())
        _post(data['url'], data['body'])
    except Exception:  # noqa: BLE001
        pass
    return 0


if __name__ == '__main__':
    sys.exit(main())
