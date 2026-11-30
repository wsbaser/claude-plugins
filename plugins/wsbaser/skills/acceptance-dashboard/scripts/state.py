#!/usr/bin/env python3
"""Finding decisions and the last-run snapshot for the acceptance dashboard.

Stores the text the user typed (ticket id, reason); no ticket-tracker calls.
"""
import argparse
import copy
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

STATES = ("open", "known", "dismissed")


class StateError(ValueError):
    pass


def _empty():
    return {"version": 1, "findings": {}, "snapshot": {}}


def load(path):
    p = Path(path)
    if not p.exists():
        return _empty()
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise StateError(f"{p}: not valid JSON ({e})")
    if not isinstance(data, dict) or data.get("version") != 1:
        raise StateError(f"{p}: unsupported version")
    findings = data.get("findings", {})
    if not isinstance(findings, dict):
        raise StateError(f"{p}: findings must be an object")
    for fid, rec in findings.items():
        st = rec.get("state") if isinstance(rec, dict) else None
        if st not in STATES:
            raise StateError(f"{p}: finding {fid}: unknown state {st!r}")
    return {"version": 1, "findings": findings, "snapshot": data.get("snapshot", {})}


def save(path, state):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(state, indent=2, sort_keys=True) + "\n"
    fd, tmp = tempfile.mkstemp(dir=p.parent, prefix=p.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        os.replace(tmp, p)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def decide(state, finding_id, decision, ticket="", reason="", now=None):
    if decision not in STATES:
        raise StateError(f"unknown state {decision!r}; expected one of {', '.join(STATES)}")
    ticket, reason = (ticket or "").strip(), (reason or "").strip()
    if decision == "known" and not ticket:
        raise StateError("known needs a ticket")
    if decision == "dismissed" and not reason:
        raise StateError("dismissed needs a reason")
    if decision != "known":
        ticket = ""
    if decision != "dismissed":
        reason = ""
    new = copy.deepcopy(state)
    new["findings"][finding_id] = {
        "state": decision, "ticket": ticket, "reason": reason,
        "updated": now or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    return new


def with_snapshot(state, generated, finding_ids, family_runs):
    new = copy.deepcopy(state)
    new["snapshot"] = {"generated": generated, "findings": sorted(finding_ids),
                       "families": dict(family_runs)}
    return new


def import_findings(state, doc):
    """Merge the findings of a dashboard/state doc into state; imported entries replace existing ones."""
    if not isinstance(doc, dict) or doc.get("version") != 1:
        raise StateError("import: unsupported version")
    findings = doc.get("findings", {})
    if not isinstance(findings, dict):
        raise StateError("import: findings must be an object")
    new = copy.deepcopy(state)
    for fid, rec in findings.items():
        st = rec.get("state") if isinstance(rec, dict) else None
        if st not in STATES:
            raise StateError(f"import: finding {fid}: unknown state {st!r}")
        ticket = str(rec.get("ticket") or "").strip()
        reason = str(rec.get("reason") or "").strip()
        if st == "known" and not ticket:
            raise StateError(f"import: finding {fid}: known needs a ticket")
        if st == "dismissed" and not reason:
            raise StateError(f"import: finding {fid}: dismissed needs a reason")
        new["findings"][fid] = {"state": st, "ticket": ticket if st == "known" else "",
                                "reason": reason if st == "dismissed" else "",
                                "updated": rec.get("updated") or ""}
    return new


def main(argv=None):
    ap = argparse.ArgumentParser(description="Dashboard finding state file.")
    ap.add_argument("file")
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("decide")
    d.add_argument("finding_id")
    d.add_argument("decision", choices=STATES)
    d.add_argument("--ticket", default="")
    d.add_argument("--reason", default="")
    sub.add_parser("show")
    i = sub.add_parser("import")
    i.add_argument("json_file")
    a = ap.parse_args(argv)
    try:
        s = load(a.file)
        if a.cmd == "decide":
            s = decide(s, a.finding_id, a.decision, a.ticket, a.reason)
            save(a.file, s)
        elif a.cmd == "import":
            try:
                doc = json.loads(Path(a.json_file).read_text(encoding="utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError) as e:
                raise StateError(f"{a.json_file}: not valid JSON ({e})")
            s = import_findings(s, doc)
            save(a.file, s)
        print(json.dumps(s, indent=2, sort_keys=True))
    except (StateError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
