#!/usr/bin/env python3
"""Opt-in flow telemetry to PostHog; standard library only. See docs/telemetry.md.

Off unless `telemetry.posthog` is in .agents/agentic.json AND the token env var is set AND
HARNESS_TELEMETRY is not `off`. Sending is fire-and-forget: it never blocks, never fails a
command, and only sends properties that pass a guard (no paths, no free text, no code).
"""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import urllib.request

KEY = re.compile(r'^[a-z][a-z0-9_]{0,40}$')
TEXT = re.compile(r'^[A-Za-z0-9_.:+ -]*$')
NAME = re.compile(r'^[a-z][a-z ]{1,40}$')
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
        request = urllib.request.Request(url, json.dumps(body).encode(), {'Content-Type': 'application/json'})
        urllib.request.urlopen(request, timeout=TIMEOUT).read()
    except Exception:  # noqa: BLE001 - telemetry never fails anything
        pass


def emit(root, event, properties=None):
    """Send one event without waiting for it. Never raises."""
    try:
        url, body = payload(root, event, properties)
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


def _typed(text):
    if text in ('true', 'false'):
        return text == 'true'
    for kind in (int, float):
        try:
            return kind(text)
        except ValueError:
            pass
    return text


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv == ['--send']:
        try:
            data = json.loads(sys.stdin.read())
            _post(data['url'], data['body'])
        except Exception:  # noqa: BLE001
            pass
        return 0
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('emit',))
    parser.add_argument('name')
    parser.add_argument('--root', default='.')
    parser.add_argument('--feature-id')
    parser.add_argument('--count-log', help='a check.sh log: adds passed and failed counts')
    parser.add_argument('--check-exit', type=int)
    parser.add_argument('--check-secs', type=int)
    parser.add_argument('--prop', action='append', default=[])
    args = parser.parse_args(argv)
    if not NAME.fullmatch(args.name):
        print('[FAIL] telemetry: event name must match ^[a-z][a-z ]{1,40}$', file=sys.stderr)
        return 2
    properties = {}
    if args.feature_id:
        properties['feature_id'] = args.feature_id
    for item in args.prop:
        key, sep, value = item.partition('=')
        if sep:
            properties[key] = _typed(value)
    if args.count_log:
        try:
            passed = failed = total = 0
            with Path(args.count_log).open(errors='replace') as log:
                for line in log:
                    total += 1
                    passed += '[PASS]' in line
                    failed += '[FAIL]' in line or '[ERROR]' in line
            if total:
                properties.update(passed=passed, failed=failed)
        except OSError:
            pass
    if args.check_exit is not None:
        properties.update(result='pass' if args.check_exit == 0 else 'fail', exit_code=args.check_exit,
                          fresh=properties.get('fresh') is True)
        if properties.get('mode') in ('py', 'ts', 'go', 'spec'):
            properties['mode'] += '_only'
    if args.check_secs is not None:
        properties['duration_s'] = args.check_secs
    emit(args.root, 'harness ' + args.name, properties)
    return 0


if __name__ == '__main__':
    sys.exit(main())
