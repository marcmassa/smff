"""Bound each fixture, including processes that inherit its pipes."""
from contextlib import contextmanager, suppress
import os
import signal
import subprocess
import sys


@contextmanager
def group(args, **options):
    with subprocess.Popen(args, start_new_session=True, **options) as child:
        try:
            yield child
        finally:
            # Kill before Popen.__exit__ waits. The leader may already have
            # exited while another group member still holds an output pipe.
            if child.returncode is None:
                with suppress(ProcessLookupError):
                    os.killpg(child.pid, signal.SIGKILL)


def invoke(root, *args, env=None, check=True, data=None, timeout=70):
    with group(args, cwd=root, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
               stderr=subprocess.PIPE) as child:
        out, err = child.communicate(data, timeout=timeout)
        result = subprocess.CompletedProcess(args, child.returncode, out, err)
        if check:
            result.check_returncode()
        return result


if __name__ == '__main__':
    with group(sys.argv[1:]) as command:
        sys.exit(command.wait(timeout=120))
