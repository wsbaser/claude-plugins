#!/usr/bin/env python3
"""Grade each step's evidence `valid`, `weak` or `invalid`.

Usage: python audit.py <workdir>

AV_CONTRACT_ENFORCED=1 in the environment forces `not-contract-checked` to grade invalid.

Reads results/steps/*.json, writes `audit: {grade, reasons}` into each file and prints one line per
step (`<id> [<layer>]: <grade>`, then one indented line per reason). Exit 0 always: refusing to build
a page that holds a credential is finish.py's job.

The grade is the worst reason's grade. Reasons never repeat a credential, only say where it was found.
"""
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from http_evidence import SECRET, URL_SECRETS

CONTRACT_ENFORCED = (Path(__file__).resolve().parent / "contract_schema").is_dir()
WINDOW_SLACK_S = 2
RANK = {"valid": 0, "weak": 1, "invalid": 2}

BEARER = re.compile(r"(?i)bearer\s+(?!\[redacted\])[\w.\-=]{8,}")
JWT = re.compile(r"\beyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]{4,}")
AWS = re.compile(r"\bAKIA[0-9A-Z]{16}\b")
QUERY = re.compile(r"[?&]([\w.\-]+)=([^&#\s\"']*)")
BASIC = re.compile(r"(?i)\bauthorization\s*:\s*basic\s+(?!\[redacted\])[\w.\-=+/]{4,}")
CRED_KEYS = (set(URL_SECRETS) - {"code"}) | {"authorization", "cookie"}  # `code` is business data as a key (employee code)
AT_TOKEN = re.compile(r"\bAT\b|\bAT-")


def parse_time(value):
    if not isinstance(value, str):
        return None
    try:
        t = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def strings(node):
    """Every string reachable in a nested dict/list."""
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for v in node.values():
            yield from strings(v)
    elif isinstance(node, list):
        for v in node:
            yield from strings(v)


def has_credential(text):
    if SECRET.search(text) or BEARER.search(text) or JWT.search(text) or AWS.search(text) or BASIC.search(text):
        return True
    return any(name.lower() in URL_SECRETS and value != "[redacted]" for name, value in QUERY.findall(text))


def is_redacted(value):
    rest = value.replace("[redacted]", "").strip().lower()
    return rest in ("", "bearer", "basic")


def node_has_credential(node):
    """A credential in any string value, or under a credential-named key (password, Cookie, Authorization...)."""
    if isinstance(node, str):
        return has_credential(node)
    if isinstance(node, dict):
        for k, v in node.items():
            if (isinstance(k, str) and k.strip().lower() in CRED_KEYS and isinstance(v, str)
                    and v.strip() and not is_redacted(v)):
                return True
            if node_has_credential(v):
                return True
    elif isinstance(node, list):
        return any(node_has_credential(v) for v in node)
    return False


def evidence_has_credential(text):
    """Raw text, plus every string inside it when it parses as JSON (escaped quotes decode there)."""
    if has_credential(text):
        return True
    try:
        parsed = json.loads(text)
    except ValueError:
        return False
    return node_has_credential(parsed)


def has_pair(check):
    return isinstance(check, dict) and check.get("expected") not in (None, "") and "actual" in check


def reason(code, text, grade):
    return {"code": code, "text": text, "_grade": grade}


def pair_reasons(step):
    if step.get("status") != "pass" or step.get("method") != "asserted":
        return []
    checks = list(step.get("checks") or [])
    paired = sum(has_pair(c) for c in checks)
    if paired == 0:
        return [reason("no-pair", "Asserted pass with no check that records both an expected and an actual value.", "invalid")]
    if paired < len(checks):
        return [reason("partial-pair", f"{len(checks) - paired} of {len(checks)} checks lack an expected/actual pair.", "weak")]
    return []


def shot_reasons(step):
    if step.get("layer") != "ui":
        return []
    shots = step.get("shots") or []
    started, ms = parse_time(step.get("started")), step.get("ms")
    if not shots or started is None or not isinstance(ms, (int, float)):
        return []
    lo = started - timedelta(seconds=WINDOW_SLACK_S)
    hi = started + timedelta(milliseconds=ms, seconds=WINDOW_SLACK_S)
    out = []
    for i, shot in enumerate(shots, 1):
        at = parse_time(shot.get("at")) if isinstance(shot, dict) else None
        if at is not None and not lo <= at <= hi:
            out.append(reason("shot-outside-window", f"Screenshot {i} was taken outside the step's own time window.", "invalid"))
    first = shots[0].get("at") if isinstance(shots[0], dict) else None
    if step.get("status") in ("pass", "fail") and parse_time(first) is None:
        out.append(reason("no-timestamp", "The proof screenshot has no usable timestamp.", "weak"))
    return out


def contract_reasons(step, enforced):
    if step.get("layer") == "ui" and step.get("http") and step.get("contractChecked") is not True:
        return [reason("not-contract-checked", "The step's requests were not checked against the contract.",
                       "invalid" if enforced else "weak")]
    return []


def record_reasons(step, run):
    suffix = run.get("suffix")
    out = []
    for rec in step.get("records") or []:
        if not isinstance(rec, dict) or rec.get("kind") != "created":
            continue
        label = str(rec.get("label", ""))
        ok = suffix in label if suffix else bool(AT_TOKEN.search(label))
        if not ok:
            out.append(reason("foreign-record", f"Created record '{label}' does not carry this run's suffix.", "invalid"))
    return out


def credential_reasons(step, evidence_texts, evidence_names):
    out = []
    if node_has_credential(step):
        out.append(reason("credential", "A credential-looking value is in the step file.", "invalid"))
    for text, name in zip(evidence_texts, evidence_names or [None] * len(evidence_texts)):
        if evidence_has_credential(text):
            where = f"evidence file {name}" if name else "the step's evidence"
            out.append(reason("credential", f"A credential-looking value is in {where}.", "invalid"))
    return out


def grade_step(step, run, contract_enforced=CONTRACT_ENFORCED, evidence_texts=(), evidence_names=None):
    """Grade one step dict. Pure: no file access."""
    found = (pair_reasons(step) + shot_reasons(step) + contract_reasons(step, contract_enforced)
             + record_reasons(step, run) + credential_reasons(step, list(evidence_texts), evidence_names))
    if step.get("clipDropped"):
        found.append(reason("clip-dropped", f"A damaged clip was removed ({step['clipDropped']}).", "weak"))
    grade = max((r["_grade"] for r in found), key=RANK.get, default="valid")
    return {"grade": grade, "reasons": [{"code": r["code"], "text": r["text"]} for r in found]}


def audit_workdir(wd, run, contract_enforced=CONTRACT_ENFORCED):
    """Grade every results/steps/*.json, write `audit` into each, return {step id: audit}."""
    wd = Path(wd)
    out = {}
    for path in sorted((wd / "results" / "steps").glob("*.json")):
        step = json.loads(path.read_text(encoding="utf-8"))
        sid = str(step.get("id", path.stem))
        files = sorted((wd / "evidence" / str(run.get("id", ""))).glob(f"{sid}-http-*.json"))
        texts = [f.read_text(encoding="utf-8", errors="replace") for f in files]
        step.pop("audit", None)
        step["audit"] = grade_step(step, run, contract_enforced, texts, [f.name for f in files])
        path.write_text(json.dumps(step, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        out[sid] = step["audit"]
    return out


def summarize(steps):
    """Counts over the steps that carry `audit`; any invalid step makes the run not a pass."""
    counts = {"valid": 0, "weak": 0, "invalid": 0}
    invalid = []
    for sid, step in steps.items():
        grade = (step.get("audit") or {}).get("grade")
        if grade in counts:
            counts[grade] += 1
            if grade == "invalid":
                invalid.append(sid)
    return {**counts, "notAPass": bool(invalid), "invalidSteps": invalid}


def read_run(wd):
    path = Path(wd) / "results" / "run.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    wd = Path(sys.argv[1])
    run = read_run(wd)
    if not run.get("id"):
        run = {**run, "id": wd.name}
    enforced = CONTRACT_ENFORCED or os.environ.get("AV_CONTRACT_ENFORCED") == "1"
    audits = audit_workdir(wd, run, enforced)
    for path in sorted((wd / "results" / "steps").glob("*.json")):
        step = json.loads(path.read_text(encoding="utf-8"))
        sid = str(step.get("id", path.stem))
        print(f"{sid} [{step.get('layer', '?')}]: {audits[sid]['grade']}")
        for r in audits[sid]["reasons"]:
            print(f"  {r['code']}: {r['text']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
