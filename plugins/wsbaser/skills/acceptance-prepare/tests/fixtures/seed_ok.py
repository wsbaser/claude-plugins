"""Test seed script: creates two records, prints the base it talks to (must be redacted)."""
import json
import os
import sys

mode = sys.argv[1]
suffix = os.environ["ACCEPTANCE_SUFFIX"]
if mode == "seed":
    print("connecting to " + os.environ["ACCEPTANCE_BASE"])
    print("CREATED " + json.dumps({"kind": "employee", "id": 1, "name": "Seed A " + suffix}))
    print("CREATED " + json.dumps({"kind": "employee", "id": 2, "name": "Seed B " + suffix}))
elif mode == "cleanup":
    records = json.loads(sys.stdin.read() or "[]")
    print(f"cleanup got {len(records)} records")
