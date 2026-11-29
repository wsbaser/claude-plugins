"""Turn failing-run output into findings.md entries and mark findings as known."""
import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import pack as packmod  # noqa: E402
import protocol  # noqa: E402
from pack import golden, jsonio  # noqa: E402

HEADER = "# Findings\n"


@dataclass
class Finding:
    id: str
    case_id: str
    path: str
    expected: int
    actual: int
    source: str
    source_ref: str
    retrieved_at: str


def finding_id(case_id, path):
    return "F-" + golden.input_hash([case_id, path])[:6]


def build_findings(pack, failures):
    cases = {c["id"]: c for c in pack.cases}
    found, unresolved, changed = [], [], []
    for f in failures:
        case = cases.get(f.case_id)
        if case is None:
            raise ValueError(f"log names case {f.case_id!r} which is not in the pack (stale log?)")
        if f.actual is None:
            unresolved.append(f)
        elif f.kind == protocol.KNOWN_CHANGED:
            recorded = pack.known.get(f.case_id, {})
            if f.path not in recorded and f.actual != f.expected:
                # the case is known through another path; this path is a new open finding
                found.append(Finding(finding_id(f.case_id, f.path), f.case_id, f.path, f.expected,
                                     f.actual, case["source"], case["sourceRef"], case["retrievedAt"]))
            else:
                changed.append(f)
        elif f.kind == protocol.MISMATCH and "known" not in case:
            found.append(Finding(finding_id(f.case_id, f.path), f.case_id, f.path, f.expected,
                                 f.actual, case["source"], case["sourceRef"], case["retrievedAt"]))
    return found, unresolved, changed


def _entry(pack, f):
    core = pack.oracle.get("pureCore") or {}
    where = f"{core.get('type')}.{core.get('method')}"
    return (f"## {f.id}: {f.case_id} {f.path}\n"
            f"- Case: `{f.case_id}`\n"
            f"- Result path: `{f.path}`\n"
            f"- Expected: {f.expected} ({f.source}; {f.source_ref}; retrieved {f.retrieved_at})\n"
            f"- Actual: {f.actual}\n"
            f"- Where: not yet located (pure core: {where}); fill in by reading the calculation\n"
            "- Severity: wrong money\n"
            "- Status: open\n")


def _read(path):
    return Path(path).read_text(encoding="utf-8")


def append_new(findings_md, pack, findings):
    findings_md = Path(findings_md)
    text = _read(findings_md) if findings_md.exists() else HEADER
    present = set(re.findall(r"^## (F-[0-9a-f]{6})\b", text, re.MULTILINE))
    new = already = 0
    add = ""
    for f in findings:
        if f.id in present:
            already += 1
            continue
        present.add(f.id)
        add += "\n" + _entry(pack, f)
        new += 1
    if new or not findings_md.exists():
        if not text.endswith("\n"):
            text += "\n"
        findings_md.write_text(text + add, encoding="utf-8", newline="\n")
    return new, already


def _parse_entry(findings_md, fid):
    if not findings_md.exists():
        raise ValueError(f"{findings_md} does not exist; no finding {fid}")
    parts = re.split(r"(?m)^(?=## F-)", _read(findings_md))
    for part in parts:
        if re.match(rf"## {re.escape(fid)}\b", part):
            case = re.search(r"(?m)^- Case: `([^`]+)`", part)
            path = re.search(r"(?m)^- Result path: `([^`]+)`", part)
            actual = re.search(r"(?m)^- Actual:[ \t]*(.*?)[ \t]*$", part)
            if not (case and path and actual):
                raise ValueError(f"{fid}: entry lacks Case, Result path or Actual")
            if not re.fullmatch(r"-?\d+", actual.group(1)):
                raise ValueError(f"{fid}: actual {actual.group(1)!r} is not an integer")
            return case.group(1), path.group(1), int(actual.group(1))
    raise ValueError(f"no finding {fid} in {findings_md}")


def mark_known(golden_dir, fid):
    golden_dir = Path(golden_dir)
    case_id, path, actual = _parse_entry(golden_dir / "findings.md", fid)
    for f in sorted((golden_dir / "cases").glob("*.json")):
        data = jsonio.load_file(f)
        for i, case in enumerate(data):
            if isinstance(case, dict) and case.get("id") == case_id:
                break
        else:
            continue
        ids = {x for x in case.get("known", "").split(",") if x} | {fid}
        case["known"] = ",".join(sorted(ids))
        data[i] = {k: case[k] for k in golden.CASE_FIELDS if k in case}
        known_path = golden_dir / "known.json"
        known = jsonio.load_file(known_path) if known_path.exists() else {}
        known.setdefault(case_id, {})[path] = actual
        jsonio.write_file(f, data)
        jsonio.write_file(known_path, known)
        return
    raise ValueError(f"{fid}: case {case_id} not found in cases/*.json")


def _fmt(f):
    actual = "UNRESOLVED" if f.actual is None else f.actual
    return f"  {f.case_id} {f.path} expected={f.expected} actual={actual}"


def _from_log(args):
    golden_dir = Path(args.golden)
    failures = []
    for log in args.log:
        text = Path(log).read_text(encoding="utf-8-sig", errors="replace")
        failures.extend(protocol.parse_failures(text))
    pack = packmod.load_pack(golden_dir)
    found, unresolved, changed = build_findings(pack, failures)
    new, already = append_new(golden_dir / "findings.md", pack, found)
    print(f"new: {new}, already listed: {already}")
    if unresolved:
        print("UNRESOLVED (mapping problem, not findings):")
        print("\n".join(_fmt(f) for f in unresolved))
    if changed:
        print("KNOWN CHANGED (remove the marker or re-record):")
        print("\n".join(_fmt(f) for f in changed))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="findings.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("from-log")
    p.add_argument("golden")
    p.add_argument("--log", action="append", required=True)
    p = sub.add_parser("mark-known")
    p.add_argument("golden")
    p.add_argument("id")
    args = ap.parse_args(argv)
    try:
        if args.cmd == "from-log":
            return _from_log(args)
        mark_known(args.golden, args.id)
        print(f"marked {args.id} known")
        return 0
    except (ValueError, OSError) as e:  # PackError is a ValueError
        print(str(e), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
