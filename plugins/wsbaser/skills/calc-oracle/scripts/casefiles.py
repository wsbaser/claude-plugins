"""Write golden case files (one per source and rate year), preserving `known` markers by case id."""
import pathlib
import re
from dataclasses import dataclass, field

import jsonio
from golden import CASE_FIELDS, parse_case_id, validate_case


@dataclass
class WriteReport:
    """written: files created or changed; unchanged: files already holding the exact bytes
    (not rewritten, so mtimes stay stable); deleted: files for years with no cases left;
    removed_known: (case id, known) for dropped cases that carried a marker;
    invalid: validation errors of cases that were not written."""
    written: list = field(default_factory=list)
    deleted: list = field(default_factory=list)
    removed_known: list = field(default_factory=list)
    invalid: list = field(default_factory=list)
    unchanged: list = field(default_factory=list)


def _ordered(case):
    out = {k: case[k] for k in CASE_FIELDS if k in case}
    out["expected"] = {p: out["expected"][p] for p in sorted(out["expected"])}
    return out


def _existing(cases_dir, source):
    """Return {rateYear: path} for this source's files, matching the source id exactly."""
    rx = re.compile(r"^" + re.escape(source) + r"-(\d{4})\.json$")
    found = {}
    if cases_dir.is_dir():
        for p in sorted(cases_dir.iterdir()):
            m = rx.match(p.name)
            if m:
                found[int(m.group(1))] = p
    return found


def write_case_files(golden_dir, cases, rewrite_sources):
    golden_dir = pathlib.Path(golden_dir)
    cases_dir = golden_dir / "cases"
    report = WriteReport()

    valid = []
    for c in cases:
        if c.get("source") not in rewrite_sources:
            continue
        errs = validate_case(c)
        if errs:
            report.invalid.extend(errs)
        else:
            valid.append(c)

    for source in sorted(rewrite_sources):
        old_files = _existing(cases_dir, source)
        known = {}
        for p in old_files.values():
            data = jsonio.load_file(p)
            for oc in data if isinstance(data, list) else []:
                if isinstance(oc, dict) and oc.get("known"):
                    known[oc["id"]] = oc["known"]

        mine = sorted((c for c in valid if c["source"] == source), key=lambda c: c["id"])
        by_year = {}
        for c in mine:
            c = dict(c)
            if c["id"] in known:
                c["known"] = known[c["id"]]
            by_year.setdefault(parse_case_id(c["id"])[1], []).append(_ordered(c))

        for year, group in sorted(by_year.items()):
            path = cases_dir / f"{source}-{year}.json"
            text = jsonio.dumps(group)
            if path.exists() and path.read_text(encoding="utf-8") == text:
                report.unchanged.append(path)
                continue
            cases_dir.mkdir(parents=True, exist_ok=True)
            jsonio.write_file(path, group)
            report.written.append(path)

        for year, path in old_files.items():
            if year not in by_year:
                path.unlink()
                report.deleted.append(path)

        kept_ids = {c["id"] for g in by_year.values() for c in g}
        for cid in sorted(set(known) - kept_ids):
            report.removed_known.append((cid, known[cid]))
    return report
