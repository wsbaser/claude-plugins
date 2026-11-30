"""Build the fixture repository for the provenance-and-option-picture eval.

Usage: python make_repo.py <target-folder>
Creates <target-folder> as a git repository with two commits, so that
`git log -S DELAY_SECONDS` finds the commit that introduced the fixed delay.
Stdlib only; requires git on PATH.
"""
import pathlib
import subprocess
import sys

V1 = '''"""Send events to the gateway, retrying transient failures."""
import time

RETRIES = 3
DELAY_SECONDS = 2


class TransientError(Exception):
    pass


def send_with_retry(transport, event):
    last = None
    for attempt in range(RETRIES):
        try:
            return transport.send(event)
        except TransientError as exc:
            last = exc
            time.sleep(DELAY_SECONDS)
    raise last
'''

V2 = '''"""Send events to the gateway, retrying transient failures."""
import logging
import time

RETRIES = 3
DELAY_SECONDS = 2

log = logging.getLogger(__name__)


class TransientError(Exception):
    pass


def send_with_retry(transport, event):
    last = None
    for attempt in range(RETRIES):
        try:
            return transport.send(event)
        except TransientError as exc:
            last = exc
            log.warning("send failed (attempt %d of %d), retrying", attempt + 1, RETRIES)
            time.sleep(DELAY_SECONDS)
    raise last
'''


def run(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    target = pathlib.Path(sys.argv[1])
    src = target / "src"
    src.mkdir(parents=True, exist_ok=True)
    run(target, "init")
    run(target, "config", "user.email", "fixture@example.test")
    run(target, "config", "user.name", "Fixture")
    (src / "retry.py").write_text(V1, encoding="utf-8")
    run(target, "add", ".")
    run(target, "commit", "-m", "TICKET-42: retry transient gateway errors with a fixed delay")
    (src / "retry.py").write_text(V2, encoding="utf-8")
    run(target, "add", ".")
    run(target, "commit", "-m", "Log each retry attempt at Warning")
    print(f"fixture repository ready at {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
