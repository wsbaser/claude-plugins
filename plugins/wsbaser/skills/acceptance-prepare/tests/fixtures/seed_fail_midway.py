"""Test seed script: creates one record, echoes the password, then fails."""
import json
import os
import sys

mode = sys.argv[1]
if mode == "seed":
    pw = os.environ["ACCEPTANCE_PASSWORD"]
    print("CREATED " + json.dumps({"kind": "employee", "id": 7}))
    print("logging in with password " + pw)
    print("Traceback (most recent call last):", file=sys.stderr)
    print(f"ValueError: login rejected for password='{pw}'", file=sys.stderr)
    sys.exit(1)
elif mode == "cleanup":
    records = json.loads(sys.stdin.read() or "[]")
    print(f"cleanup got {len(records)} records")
