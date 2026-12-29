"""Compare one command over a complete case list. See tests/twins/README.md."""
import argparse
from pathlib import Path
import shlex
import signal
import sys
import time

import twins


def project():
    parser = argparse.ArgumentParser(description="Run an argv in a private twins project. With no argv, time creation.")
    parser.add_argument('--holder', choices=['python', 'rust'], default='python')
    parser.add_argument('--timeout', type=float, default=5)
    parser.add_argument('name', choices=sorted(twins.projects.PROJECTS) + ['all'])
    parser.add_argument('argv', nargs=argparse.REMAINDER)
    args = parser.parse_args(sys.argv[2:])
    names = sorted(twins.projects.PROJECTS) if args.name == 'all' else [args.name]
    for name in names:
        start = time.monotonic()
        with twins.projects.temporary(name, holder=args.holder) as world:
            if not args.argv:
                print(f'{name} {(time.monotonic() - start) * 1000:.1f} ms')
                continue
            _, code, out, err = twins.observe.run(world, args.argv, timeout=args.timeout, case={'project': name})
            sys.stdout.buffer.write(out)
            sys.stderr.buffer.write(err)
            if code:
                return code
    return 0


def main():
    if sys.argv[1:2] == ['project']:
        try:
            sys.exit(project())
        except (OSError, ValueError, twins.Failure) as error:
            sys.exit(f'twins: {error}')

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=['compare', 'record', 'verify', 'replay'])
    parser.add_argument('cases', type=Path)
    parser.add_argument('--answers', type=Path)
    parser.add_argument('--python', type=shlex.split, help='Python command prefix, shell quoting, no shell expansion')
    parser.add_argument('--rust', type=shlex.split, help='program command prefix, built automatically for on-agent')
    parser.add_argument('--timeout', type=float, default=5, help='seconds per invocation')
    args = parser.parse_args()
    try:
        plan = twins.read(args.cases)
        if args.answers and args.answers.resolve() == args.cases.resolve():
            raise twins.Failure('answers would overwrite cases')
        if isinstance(plan, dict) and plan.get('command') == 'on-agent' and args.rust is None and args.python is None:
            from twins import on_agent
            on_agent.check(plan, args.mode, args.answers, args.timeout)
        else:
            twins.check(plan, mode=args.mode, python=args.python, rust=args.rust, answers=args.answers, timeout=args.timeout)
    except (OSError, ValueError, twins.Failure) as error:
        sys.exit(f'twins: {error}')
    print(f'{args.mode} {plan["command"]}: {len(plan["cases"])} cases passed')


if __name__ == '__main__':
    def stop(signum, frame):
        sys.exit(128 + signum)

    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, stop)
    main()
