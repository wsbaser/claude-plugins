"""Test seed script: creates one record, then hangs."""
import json
import sys
import time

mode = sys.argv[1]
if mode == "seed":
    print("CREATED " + json.dumps({"kind": "employee", "id": 9}))
    time.sleep(60)
elif mode == "cleanup":
    records = json.loads(sys.stdin.read() or "[]")
    print(f"cleanup got {len(records)} records")
