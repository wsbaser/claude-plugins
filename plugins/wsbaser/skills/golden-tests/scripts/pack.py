"""Load and validate a golden pack (oracle.yaml, cases/*.json, known.json)."""
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "calc-oracle" / "scripts"))

import check_oracle  # noqa: E402
import golden  # noqa: E402
import jsonio  # noqa: E402
import miniyaml  # noqa: E402

_TYPE_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*$")
_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class PackError(ValueError):
    def __init__(self, errors):
        self.errors = list(errors)
        super().__init__("\n".join(self.errors))


@dataclass
class Pack:
    golden_dir: Path
    oracle: dict
    cases: list = field(default_factory=list)
    skipped_sequences: list = field(default_factory=list)
    known: dict = field(default_factory=dict)


def _is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _identifier_errors(oracle):
    errs = []
    pc = oracle.get("pureCore")
    if isinstance(pc, dict):
        for key, rx in (("type", _TYPE_RE), ("method", _IDENT_RE)):
            v = pc.get(key)
            if isinstance(v, str) and not rx.fullmatch(v):
                errs.append(f"oracle.yaml: pureCore.{key} {v!r} is not a plain identifier")
    v = oracle.get("inputType")
    if isinstance(v, str) and not _TYPE_RE.fullmatch(v):
        errs.append(f"oracle.yaml: inputType {v!r} is not a plain type name")
    return errs


def _load_oracle(golden_dir, errs):
    path = golden_dir / "oracle.yaml"
    try:
        oracle = miniyaml.load_file(path)
    except FileNotFoundError:
        errs.append("oracle.yaml: file not found")
        return None
    except (ValueError, OSError) as e:
        errs.append(f"oracle.yaml: {e}")
        return None
    errs.extend(f"oracle.yaml: {e}" for e in check_oracle.check(oracle, golden_dir))
    if isinstance(oracle, dict):
        errs.extend(_identifier_errors(oracle))
    return oracle


def _load_cases(golden_dir, errs):
    cases_dir = golden_dir / "cases"
    files = sorted(cases_dir.glob("*.json")) if cases_dir.is_dir() else []
    if not files:
        errs.append("cases: no cases/*.json files found")
        return {}
    by_id = {}
    for f in files:
        label = f"cases/{f.name}"
        try:
            data = jsonio.load_file(f)
        except (ValueError, OSError) as e:
            errs.append(f"{label}: {e}")
            continue
        if not isinstance(data, list):
            errs.append(f"{label}: must hold a list of cases")
            continue
        for case in data:
            cerrs = golden.validate_case(case)
            errs.extend(f"{label}: {e}" for e in cerrs)
            cid = case.get("id") if isinstance(case, dict) else None
            if isinstance(case, dict):
                for p in case["expected"] if isinstance(case.get("expected"), dict) else ():
                    if isinstance(p, str) and "|" in p:
                        errs.append(f"{label}: {cid}: expected path {p!r} contains '|'")
            if not isinstance(cid, str):
                continue
            if cid in by_id:
                errs.append(f"{label}: duplicate case id {cid} (also in {by_id[cid][0]})")
                continue
            by_id[cid] = (label, case, not cerrs)
    if not by_id and not errs:
        errs.append("cases: no cases found")
    return by_id


def _load_known(golden_dir, by_id, errs):
    path = golden_dir / "known.json"
    known = {}
    data = {}
    if path.exists():
        try:
            data = jsonio.load_file(path)
        except (ValueError, OSError) as e:
            errs.append(f"known.json: {e}")
            data = {}
        if not isinstance(data, dict):
            errs.append("known.json: must hold an object keyed by case id")
            data = {}
        for cid, paths in data.items():
            entry = by_id.get(cid)
            if entry is None:
                errs.append(f"known.json: {cid}: no such case")
                continue
            case = entry[1]
            if not isinstance(case, dict) or case.get("kind") != "single":
                errs.append(f"known.json: {cid}: not a single case")
                continue
            if "known" not in case:
                errs.append(f"known.json: {cid}: case is not marked known")
                continue
            if not isinstance(paths, dict) or not paths:
                errs.append(f"known.json: {cid}: must map result paths to recorded values")
                continue
            expected = case.get("expected") if isinstance(case.get("expected"), dict) else {}
            ok = {}
            for p, v in paths.items():
                if "|" in p:
                    errs.append(f"known.json: {cid}: path {p!r} contains '|'")
                elif p not in expected:
                    errs.append(f"known.json: {cid}: path {p!r} is not in expected")
                elif not _is_int(v):
                    errs.append(f"known.json: {cid}: recorded value for {p!r} must be an int")
                elif v == expected[p]:
                    errs.append(f"known.json: {cid}: recorded value for {p!r} equals the expected value")
                else:
                    ok[p] = v
            known[cid] = ok
    for cid, (label, case, _) in by_id.items():
        if isinstance(case, dict) and "known" in case and case.get("kind") == "single" \
                and cid not in data:
            errs.append(f"{label}: {cid}: known case has no recorded value in known.json")
    return known


def load_pack(golden_dir):
    golden_dir = Path(golden_dir)
    errs = []
    oracle = _load_oracle(golden_dir, errs)
    by_id = _load_cases(golden_dir, errs)
    known = _load_known(golden_dir, by_id, errs)
    if errs:
        raise PackError(errs)
    single = [c for _, c, _ in by_id.values() if c["kind"] == "single"]
    seq = [c["id"] for _, c, _ in by_id.values() if c["kind"] == "sequence"]
    return Pack(golden_dir, oracle, sorted(single, key=lambda c: c["id"]), sorted(seq), known)
