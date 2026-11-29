#!/usr/bin/env python3
"""Orchestrator: drive every implemented source of an oracle, reconcile, write case files and report.

usage: oracle.py (<golden-dir> | --module <name> [--root .]) [--find] [--offline] [--today YYYY-MM-DD]
                 [--sources a,b]
"""
import argparse
import datetime
import os
import pathlib
import re
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).parent))

import casefiles  # noqa: E402
import http_calculator  # noqa: E402
import jsonio  # noqa: E402
import worked_example  # noqa: E402
from check_oracle import check, is_implemented  # noqa: E402
from golden import validate_case  # noqa: E402
from http_calculator import DriveResult, fetch_location  # noqa: E402
from miniyaml import YamlError, load_file  # noqa: E402
from reconcile import reconcile  # noqa: E402
from report import render_reconciliation  # noqa: E402

SKIP_DIRS = {".git", "bin", "obj", "node_modules"}
NOT_IMPLEMENTED = "skipped: not implemented"
NOT_SELECTED = "skipped: not selected"


def find_pack(root, module):
    """Return the Golden dir whose oracle.yaml names `module` (case-insensitive)."""
    root = pathlib.Path(root)
    seen, hits = [], []
    for dirpath, dirnames, _files in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        d = pathlib.Path(dirpath)
        if d.name != "Golden" or d.parent.suffix != ".Tests":
            continue
        path = d / "oracle.yaml"
        if not path.is_file():
            continue
        try:
            name = load_file(path).get("module")
        except (YamlError, OSError, AttributeError):
            continue
        if isinstance(name, str):
            seen.append(name)
            if name.lower() == module.lower():
                hits.append(d)
    if not hits:
        raise LookupError(f"no oracle for module {module!r}; modules seen: "
                          f"{', '.join(sorted(seen)) or 'none'}")
    if len(hits) > 1:
        raise LookupError(f"module {module!r} is in more than one pack: "
                          + ", ".join(str(h) for h in hits))
    return hits[0]


def _drive(source, golden_dir, today, fetch, offline, sleep):
    if not is_implemented(source):
        return DriveResult([], status=NOT_IMPLEMENTED)
    if source["kind"] == "http-calculator":
        result = http_calculator.drive(source, golden_dir, today, fetch=fetch,
                                       offline=offline, sleep=sleep)
    else:
        result = worked_example.drive(source, golden_dir)
    for c in result.cases:
        result.errors.extend(validate_case(c))
    if result.errors:
        result.status = "failed"
    return result


def _read_back(golden_dir, source_id):
    rx = re.compile(r"^" + re.escape(source_id) + r"-(\d{4})\.json$")
    cases_dir = pathlib.Path(golden_dir) / "cases"
    cases = []
    if cases_dir.is_dir():
        for p in sorted(cases_dir.iterdir()):
            if rx.match(p.name):
                data = jsonio.load_file(p)
                if isinstance(data, list):
                    cases.extend(c for c in data if isinstance(c, dict))
    return sorted(cases, key=lambda c: c.get("id", ""))


def _summary(sid, r):
    return (f"{sid}: {r.status}, {len(r.cases)} cases, {r.fetched} fetched, "
            f"{r.cached} cached, {len(r.errors)} errors")


def run(golden_dir, today, *, offline=False, only=None, fetch=fetch_location, sleep=time.sleep):
    golden_dir = pathlib.Path(golden_dir)
    try:
        oracle = load_file(golden_dir / "oracle.yaml")
    except YamlError as e:
        print(f"oracle.yaml {e}")
        return 2
    except OSError as e:
        print(f"oracle.yaml: {e}")
        return 2
    errs = check(oracle, golden_dir)
    if errs:
        print("\n".join(errs))
        return 2
    ids = [s["id"] for s in oracle["sources"]]
    unknown = sorted(set(only or ()) - set(ids))
    if unknown:
        print(f"--sources: unknown source id(s): {', '.join(unknown)}")
        return 2

    results = {}
    for s in oracle["sources"]:
        if only is not None and s["id"] not in only:
            results[s["id"]] = DriveResult([], status=NOT_SELECTED)
        else:
            results[s["id"]] = _drive(s, golden_dir, today, fetch, offline, sleep)

    rewrite = {sid for sid, r in results.items() if r.status == "driven"}
    all_cases = []
    for sid in ids:
        if sid in rewrite:
            all_cases.extend(sorted(results[sid].cases, key=lambda c: c["id"]))
        else:
            all_cases.extend(_read_back(golden_dir, sid))

    cases, decisions = reconcile(all_cases, oracle)
    write = casefiles.write_case_files(golden_dir, cases, rewrite)
    text = render_reconciliation(oracle, results, decisions, write, today)
    (golden_dir / "reconciliation.md").write_text(text, encoding="utf-8")

    for sid in ids:
        r = results[sid]
        print(_summary(sid, r))
        for e in r.errors:
            print(f"  {sid}: {e}")
    return 1 if any(r.status == "failed" for r in results.values()) else 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="oracle.py", description=__doc__.split("\n\n")[0])
    ap.add_argument("golden_dir", nargs="?", help="the Golden directory of a pack")
    ap.add_argument("--module", help="find the pack by the module name in its oracle.yaml")
    ap.add_argument("--root", default=".", help="where to search with --module (default .)")
    ap.add_argument("--find", action="store_true", help="print the resolved Golden dir and exit; drives nothing")
    ap.add_argument("--offline", action="store_true", help="never send a request")
    ap.add_argument("--today", default=None, help="retrieval date, YYYY-MM-DD (default today)")
    ap.add_argument("--sources", default=None, help="comma-separated source ids to drive")
    args = ap.parse_args(argv)
    if bool(args.golden_dir) == bool(args.module):
        ap.error("give either <golden-dir> or --module <name>")
    today = args.today or datetime.date.today().isoformat()
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", today):
        ap.error("--today must be YYYY-MM-DD")
    try:
        golden = pathlib.Path(args.golden_dir) if args.golden_dir else find_pack(args.root, args.module)
    except LookupError as e:
        print(e)
        return 2
    if args.find:
        print(golden)
        return 0
    only = {x for x in args.sources.split(",") if x} if args.sources else None
    return run(golden, today, offline=args.offline, only=only)


if __name__ == "__main__":
    sys.exit(main())
