"""Measures a panel over invented projects: start-up, first load, a quiet refresh, processes started and memory.

    bench.py [--projects 4,10,30] [--checkout FOLDER] NAME=COMMAND ...

Each COMMAND serves a panel; `{root}` in it becomes the folder it starts from. The git that a panel finds first counts itself, so the
processes are counted and not sampled; `--plain` takes that away, for the times."""
import argparse
import json
import os
from pathlib import Path
import resource
import shlex
import shutil
import subprocess
import tempfile
import time
import urllib.request

import invent

GIT = shutil.which('git')


def ask(address, secret, path='/data'):
    asked = urllib.request.Request(address + path, headers={'X-Panel-Secret': secret})
    with urllib.request.urlopen(asked, timeout=120) as answer:
        return answer.read()


def spent(pid):
    """(seconds of processor, MB in memory now) of a process."""
    said = subprocess.run(['ps', '-o', 'time=,rss=', '-p', str(pid)], stdout=subprocess.PIPE, text=True, check=True).stdout.split()
    parts = [float(part) for part in said[0].replace('-', ':').split(':')]
    return sum(part * 60 ** power for power, part in enumerate(reversed(parts))), int(said[1]) / 1024


def _end(panel):
    if panel.poll() is None:
        panel.terminate()
        panel.wait(20)
        panel.stdout.close()


def _cost(panel, before):
    """The processor that a panel and all its processes took."""
    _end(panel)
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    return {'cpu_first': after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime}


def run(command, listed, root, rounds, count):  # without rounds it ends after the first load: `cpu_all` is what that costs
    with tempfile.TemporaryDirectory() as home:
        home = Path(home)
        (home / 'config/smff').mkdir(parents=True)
        (home / 'config/smff/panel.json').write_text(json.dumps({'version': 1, 'projects': [str(one) for one in listed]}))
        env = dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(home / 'config'), XDG_CACHE_HOME=str(home / 'cache'), GIT_CONFIG_GLOBAL='/dev/null',
                   PYTHONDONTWRITEBYTECODE='1')
        calls = home / 'calls'
        if count:
            (home / 'bin').mkdir()
            (home / 'bin/git').write_text('#!/bin/sh\necho x >> {}\nexec {} "$@"\n'.format(calls, GIT))
            (home / 'bin/git').chmod(0o755)
            env['PATH'] = '{}:{}'.format(home / 'bin', env['PATH'])
        before, began = resource.getrusage(resource.RUSAGE_CHILDREN), time.monotonic()
        panel = subprocess.Popen([*shlex.split(command.format(root=root)), '--port', '0'], env=env, stdout=subprocess.PIPE, text=True)
        try:
            address, secret = panel.stdout.readline().split()[1].split('/#')
            found = {'start': time.monotonic() - began}
            began = time.monotonic()
            body = ask(address, secret)
            found['first'] = time.monotonic() - began
            if not rounds:
                while any(one.get('reading') or one.get('late') for one in json.loads(body)['projects']):
                    body = ask(address, secret)
                return _cost(panel, before)
            while any(one.get('reading') or one.get('late') for one in json.loads(body)['projects']):
                body = ask(address, secret)
            found['whole'], found['bytes'] = time.monotonic() - began, len(body)
            found['own'] = spent(panel.pid)[0]
            calls_first = calls.read_text().count('x') if calls.exists() else 0
            for _ in range(3):  # git is asked twice after a change
                time.sleep(0.3)
                ask(address, secret)
            found['settled'] = calls.read_text().count('x') if calls.exists() else 0
            cpu, began = spent(panel.pid)[0], time.monotonic()
            for _ in range(rounds):
                ask(address, secret)
            found['refresh'] = (time.monotonic() - began) / rounds
            now, found['memory'] = spent(panel.pid)
            found['refresh_cpu'] = (now - cpu) / rounds
            found['git'], found['git_quiet'] = calls_first, (calls.read_text().count('x') if calls.exists() else 0) - found['settled']
        finally:
            _end(panel)
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--projects', default='4,10,30')
    parser.add_argument('--rounds', type=int, default=20)
    parser.add_argument('--repeat', type=int, default=3)
    parser.add_argument('--checkout')
    parser.add_argument('panels', nargs='+')
    args = parser.parse_args()
    panels = [one.split('=', 1) for one in args.panels]
    with tempfile.TemporaryDirectory(prefix='panel-bench-') as folder:
        folder = Path(folder).resolve()
        projects = invent.many(folder, max(map(int, args.projects.split(','))))
        for size in map(int, args.projects.split(',')):
            for name, command in panels:
                runs = [run(command, projects[:size], args.checkout or projects[0], args.rounds, False) for _ in range(args.repeat)]
                best = {key: sorted(one[key] for one in runs)[len(runs) // 2] for key in runs[0]}
                best.update(run(command, projects[:size], args.checkout or projects[0], 0, False))
                best.update({key: value for key, value in run(command, projects[:size], args.checkout or projects[0], 5, True).items() if key.startswith('git')})
                print(json.dumps(dict({'panel': name, 'projects': size}, **{key: round(value, 4) for key, value in best.items()})), flush=True)


if __name__ == '__main__':
    main()
