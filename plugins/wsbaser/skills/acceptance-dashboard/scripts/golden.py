#!/usr/bin/env python3
"""Read golden-test results (TRX, findings.md, known.json) for the dashboard.

Absent or empty golden results give rate None, never 100%.
"""
import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

SEVERITIES = ("wrong money", "wrong state", "wrong message", "cosmetic")
MATCH_RE = re.compile(r'Golden_cases_match_the_oracle\(caseId: "(.*)"\)')
KNOWN_RE = re.compile(r'Known_findings_still_reproduce\(caseId: "(.*)"\)')
INT_RE = re.compile(r"-?\d+")


class GoldenError(ValueError):
    pass


def _outcome(el):
    return "pass" if el.get("outcome", "").lower() == "passed" else "fail"


def parse_trx(path):
    try:
        root = ET.parse(str(path)).getroot()
    except ET.ParseError as e:
        raise GoldenError(f"{path}: not valid XML ({e})")
    cases = {}
    for el in root.iter():
        if el.tag.rsplit("}", 1)[-1] != "UnitTestResult":
            continue
        name = el.get("testName", "")
        for rx, key in ((MATCH_RE, "match"), (KNOWN_RE, "known")):
            m = rx.search(name)
            if m:
                cases.setdefault(m.group(1), {"match": None, "known": None})[key] = _outcome(el)
    return {"cases": cases}


def _int(text, field, fid):
    m = INT_RE.search(text)
    if not m:
        raise GoldenError(f"{fid}: {field} has no integer: {text!r}")
    return int(m.group())


def parse_findings(path):
    text = Path(path).read_text(encoding="utf-8")
    out = []
    for block in re.split(r"(?m)^## (?=F-)", text)[1:]:
        lines = block.splitlines()
        fid = lines[0].split(":", 1)[0].strip()
        f = {}
        for line in lines[1:]:
            m = re.match(r"-\s*([^:]+):\s*(.*)$", line)
            if m:
                f[m.group(1).strip().lower()] = m.group(2).strip()
        severity = f.get("severity", "")
        if severity not in SEVERITIES:
            raise GoldenError(f"{fid}: bad severity {severity!r}")
        out.append({
            "id": fid,
            "case": f.get("case", "").strip("`"),
            "path": f.get("result path", "").strip("`"),
            "expected": _int(f.get("expected", ""), "expected", fid),
            "actual": _int(f.get("actual", ""), "actual", fid),
            "where": f.get("where", ""),
            "severity": severity,
            "status": f.get("status", ""),
        })
    return out


def load(trx=None, golden_dir=None):
    cases, findings, available = [], [], False
    if trx is not None:
        available = True
        for cid, c in sorted(parse_trx(trx)["cases"].items()):
            cases.append({"id": cid, **c})
    if golden_dir is not None:
        gd = Path(golden_dir)
        fm = gd / "findings.md"
        if fm.is_file():
            available = True
            findings = parse_findings(fm)
        elif (gd / "known.json").is_file():
            available = True
    agree = sum(1 for c in cases if c["match"] == "pass")
    failing = sum(1 for c in cases if c["match"] == "fail")
    known = sum(1 for c in cases if c["match"] is None and c["known"] is not None)
    total = agree + known + failing
    return {"available": available, "total": total, "agree": agree, "known": known,
            "failing": failing, "rate": agree / total if total else None,
            "cases": cases, "findings": findings}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Read golden-test results as JSON.")
    ap.add_argument("--trx")
    ap.add_argument("--golden")
    a = ap.parse_args(argv)
    try:
        for p in (a.trx, a.golden):
            if p and not Path(p).exists():
                raise GoldenError(f"{p}: not found")
        result = load(a.trx, a.golden)
    except (GoldenError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
