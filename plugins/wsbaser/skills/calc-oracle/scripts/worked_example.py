#!/usr/bin/env python3
"""worked-example driver: every row of the source becomes one case, with no request.

A row carries its own vars, expected values, sourceRef and retrievedAt. The input is the
row's inputTemplate (or the source's) rendered with the vars after the source's derived
vars are applied, exactly as the http-calculator driver renders it.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))

import jsonio  # noqa: E402
from expand import TemplateError, apply_derived, render  # noqa: E402
from golden import case_id, validate_case  # noqa: E402
from http_calculator import DriveResult  # noqa: E402


def drive(source, golden_dir):
    """Turn every row of a worked-example source into a case; a bad row is an error, not a crash."""
    golden_dir = pathlib.Path(golden_dir)
    sid = source["id"]
    result = DriveResult(cases=[])
    templates = {}
    for row in source.get("rows") or []:
        key = row.get("key") if isinstance(row, dict) else None
        label = key if isinstance(key, str) else repr(row)
        try:
            vars = apply_derived(row["vars"], source.get("derived", {}))
            rel = row.get("inputTemplate") or source["inputTemplate"]
            if rel not in templates:
                templates[rel] = jsonio.load_file(golden_dir / rel)
            case = {
                "id": case_id(sid, vars["rateYear"], key),
                "source": sid,
                "sourceRef": row["sourceRef"],
                "retrievedAt": row["retrievedAt"],
                "rateYear": vars["rateYear"],
                "kind": "single",
                "input": render(templates[rel], vars),
                "expected": dict(row["expected"]),
                "decisions": [{"note": n} for n in (source.get("notes") or []) + (row.get("notes") or [])],
            }
            problems = validate_case(case)
            if problems:
                raise ValueError("; ".join(problems))
            result.cases.append(case)
        except (TemplateError, KeyError, ValueError, OSError, TypeError, AttributeError) as e:
            msg = f"missing {e}" if isinstance(e, KeyError) else str(e)
            result.errors.append(f"{label}: {msg}")
    return result
