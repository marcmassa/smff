"""Local action warnings and refusal messages in the embedded page."""
from pathlib import Path


def with_notice(body, path):
    if path == '/text-act.js':
        [old] = [line for line in body.splitlines() if line.startswith(b"  'act.why.system':")]
        return body.replace(old, (Path(__file__).resolve().parents[1] / 'src/action_reasons.js').read_bytes().rstrip())
    answer = b"    const said = await answer.json().catch(() => null);"
    body = body.replace(answer, (Path(__file__).resolve().parents[1] / 'src/action_excluded.js').read_bytes().rstrip())
    old = b"  renew(at('notice'), notice(view));"
    assert body.count(old) == 1
    return body.replace(old, (Path(__file__).resolve().parents[1] / 'src/action_notice.js').read_bytes().rstrip())
