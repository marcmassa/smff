"""Run the panel's offline parity suites and Rust checks, each in a bounded process group."""
import os
from pathlib import Path
import signal
import subprocess
import sys

PANEL = Path(__file__).resolve().parents[1]
PROBE = PANEL / 'target/debug/examples/probe'
ENV = dict(os.environ, CARGO_NET_OFFLINE='true', GIT_ALLOW_PROTOCOL='', GIT_CONFIG_GLOBAL=os.devnull,
           GIT_CONFIG_NOSYSTEM='1', PYTHONDONTWRITEBYTECODE='1')


def run(*words, limit=120):
    print('+', *words, flush=True)
    child = subprocess.Popen(words, cwd=PANEL, env=ENV, start_new_session=True, stdin=subprocess.DEVNULL)
    try:
        code = child.wait(limit)
    except subprocess.TimeoutExpired:
        raise SystemExit(f'Exceeded {limit} seconds')
    finally:
        try:
            os.killpg(child.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        child.wait()
    if code:
        raise SystemExit(code)


def main():
    run('cargo', 'fmt', '--all', '--check')
    common = ['--offline', '--locked', '-j', '4']
    run('cargo', 'clippy', *common, '--all-targets', '--all-features', '--', '-D', 'warnings', limit=300)
    run('cargo', 'test', *common, '--all-targets', '--all-features', '--', '--skip',
        'the_next_port_is_taken_only_when_none_was_asked_for', '--skip', 'only_its_own_page_with_the_secret_is_given_the_data', limit=300)
    run('cargo', 'build', *common, '--features', 'probe', '--examples', '--bin', 'smff-panel', limit=300)
    for suite in ('reads', 'post', 'look', 'search', 'review', 'reader_safety', 'reconnect', 'places', 'creations', 'creation_guards', 'guard_cases', 'action_views', 'errors', 'guards', 'filters', 'lists', 'modules', 'features', 'reports', 'newer', 'opened', 'recording', 'tip',
                  'order_views', 'ordered', 'releases', 'updates', 'decide', 'difference', 'plan'):
        run(sys.executable, '-B', f'parity/{suite}.py')
    for suite in ('act', 'action_env', 'act_fleet', 'queue_checks', 'rechecks', 'supervision', 'seal_checks', 'entry_checks',
                  'layouts', 'order_checks', 'order_review', 'stop_checks', 'optional_actions', 'create_actions'):
        run(sys.executable, '-B', f'parity/{suite}.py', limit=240)
    run(sys.executable, '-B', 'parity/shadow.py', '--probe', PROBE, 'test_panel_swarm', 'test_panel_measures')
    run(sys.executable, '-B', 'parity/patience.py', '--readers')


if __name__ == '__main__':
    main()
