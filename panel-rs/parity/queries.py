"""Call the Rust example without a listening socket."""
import json
import subprocess

from reads import HERE


def query(root, kind, *args):
    raw = subprocess.run([HERE / 'target/debug/examples/query', root, kind, *args], timeout=30, capture_output=True)
    if raw.returncode:
        raise AssertionError(raw.stderr.decode(errors='replace'))
    return json.loads(raw.stdout)
