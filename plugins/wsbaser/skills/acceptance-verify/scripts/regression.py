#!/usr/bin/env python3
"""Mark steps that newly fail or newly pass against the previous run of the same page.

The previous run is, in order: results/previous/run.json when its id differs from the current run id;
else the page's embedded results when their run id differs; else none.
"""
import json
from pathlib import Path


def diff(previous, current):
    """Step ids newly failing and newly passing, in the order of `current`."""
    failing = [s for s, st in current.items() if st == "fail" and s in previous and previous[s] != "fail"]
    passing = [s for s, st in current.items() if st == "pass" and previous.get(s) == "fail"]
    return {"newlyFailing": failing, "newlyPassing": passing}


def snapshot_file(wd):
    return Path(wd) / "results" / "previous" / "run.json"


def read_snapshot(wd):
    f = snapshot_file(wd)
    if not f.is_file():
        return None
    try:
        snap = json.loads(f.read_text(encoding="utf-8"))
    except ValueError:
        return None
    return snap if isinstance(snap, dict) and snap.get("id") else None


def baseline(wd, embedded, run_id):
    """(previous run id, {step id: status}), or (None, {}) when there is nothing to compare with."""
    snap = read_snapshot(wd)
    if snap and snap["id"] != run_id:
        return snap["id"], dict(snap.get("steps") or {})
    rid = ((embedded or {}).get("run") or {}).get("id")
    if rid and rid != run_id:
        return rid, {sid: r.get("status") for sid, r in ((embedded or {}).get("steps") or {}).items()}
    return None, {}


def snapshot(wd, run, steps):
    """Write results/previous/run.json from a final run and its steps ({id: result or status})."""
    f = snapshot_file(wd)
    f.parent.mkdir(parents=True, exist_ok=True)
    statuses = {sid: (r.get("status") if isinstance(r, dict) else r) for sid, r in steps.items()}
    f.write_text(json.dumps({"id": run.get("id"), "finished": run.get("finished"), "steps": statuses}, indent=1),
                 encoding="utf-8", newline="\n")
