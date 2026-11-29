"""Golden case model: ids, result paths, rounding, validation and input hashes."""
import datetime
import hashlib
import re
from decimal import ROUND_HALF_UP, Decimal

from jsonio import canonical

CASE_FIELDS = ("id", "source", "sourceRef", "retrievedAt", "rateYear", "kind",
               "input", "expected", "known", "decisions")
OPTIONAL_FIELDS = ("known",)
KINDS = ("single", "sequence")

SOURCE_ID_RE = r"^[a-z][a-z0-9]*(-[a-z0-9]+)*$"
KEY_RE = r"^[A-Za-z0-9][A-Za-z0-9.,_+-]*$"

_SEG = r"[A-Z][A-Za-z0-9]*(?:\[[A-Za-z][A-Za-z0-9]*=[^\]\s]+\])?"
_RESULT_PATH_RE = re.compile(rf"^{_SEG}(?:\.{_SEG})*$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def case_id(source, rate_year, key):
    return f"{source}-{rate_year}#{key}"


def parse_case_id(id):
    """Return (source, rate_year, key); raise ValueError on a malformed id."""
    if not isinstance(id, str) or "#" not in id:
        raise ValueError(f"bad case id {id!r}: missing '#'")
    left, key = id.split("#", 1)
    if "-" not in left:
        raise ValueError(f"bad case id {id!r}: expected <source>-<rateYear>#<key>")
    source, year = left.rsplit("-", 1)
    if not re.fullmatch(r"[0-9]{4}", year):
        raise ValueError(f"bad case id {id!r}: rate year {year!r} is not four digits")
    if not re.fullmatch(SOURCE_ID_RE, source):
        raise ValueError(f"bad case id {id!r}: source {source!r} does not match {SOURCE_ID_RE}")
    if not re.fullmatch(KEY_RE, key):
        raise ValueError(f"bad case id {id!r}: key {key!r} does not match {KEY_RE}")
    return source, int(year), key


def is_result_path(p):
    return isinstance(p, str) and _RESULT_PATH_RE.fullmatch(p) is not None


def round_krona(v):
    """Round to a whole number, half away from zero."""
    return int(Decimal(v).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def input_hash(obj):
    return hashlib.sha256(canonical(obj).encode("utf-8")).hexdigest()[:16]


def _is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _real_date(s):
    if not (isinstance(s, str) and _DATE_RE.fullmatch(s)):
        return False
    try:
        datetime.date.fromisoformat(s)
    except ValueError:
        return False
    return True


def _decision_errors(i, d):
    if not isinstance(d, dict):
        return [f"decisions[{i}] must be a dict"]
    if set(d) == {"note"}:
        return [] if isinstance(d["note"], str) and d["note"] else [f"decisions[{i}].note must be a non-empty str"]
    want = {"path", "kept", "others", "reason", "documented"}
    if set(d) != want:
        return [f"decisions[{i}] must be {{note}} or have exactly keys {sorted(want)}"]
    errs = []
    if not is_result_path(d["path"]):
        errs.append(f"decisions[{i}].path is not a result path")
    if not isinstance(d["reason"], str):
        errs.append(f"decisions[{i}].reason must be a str")
    if not isinstance(d["documented"], bool):
        errs.append(f"decisions[{i}].documented must be a bool")

    def side(label, e):
        if not (isinstance(e, dict) and set(e) == {"source", "caseId", "value"}
                and isinstance(e["source"], str) and isinstance(e["caseId"], str)):
            errs.append(f"decisions[{i}].{label} must be {{source, caseId, value}}")

    side("kept", d["kept"])
    if not isinstance(d["others"], list):
        errs.append(f"decisions[{i}].others must be a list")
    else:
        for j, o in enumerate(d["others"]):
            side(f"others[{j}]", o)
    return errs


def validate_case(case):
    """Return a list of error strings, each prefixed with the case id; empty means valid."""
    cid = case.get("id") if isinstance(case, dict) else None
    prefix = cid if isinstance(cid, str) else "<no id>"
    if not isinstance(case, dict):
        return [f"{prefix}: case must be a dict"]
    errs = []
    for k in CASE_FIELDS:
        if k not in case and k not in OPTIONAL_FIELDS:
            errs.append(f"missing field {k}")
    for k in case:
        if k not in CASE_FIELDS:
            errs.append(f"unknown field {k}")

    parsed = None
    if "id" in case:
        try:
            parsed = parse_case_id(case["id"])
        except ValueError as e:
            errs.append(f"id: {e}")
    if parsed:
        if "source" in case and parsed[0] != case["source"]:
            errs.append(f"source {case['source']!r} does not match id source {parsed[0]!r}")
        if "rateYear" in case and parsed[1] != case["rateYear"]:
            errs.append(f"rateYear {case['rateYear']!r} does not match id year {parsed[1]}")
    if "source" in case and not (isinstance(case["source"], str) and re.fullmatch(SOURCE_ID_RE, case["source"])):
        errs.append("source must match " + SOURCE_ID_RE)
    if "sourceRef" in case and not (isinstance(case["sourceRef"], str) and case["sourceRef"]):
        errs.append("sourceRef must be a non-empty str")
    if "retrievedAt" in case and not _real_date(case["retrievedAt"]):
        errs.append("retrievedAt must be a real YYYY-MM-DD date")
    if "rateYear" in case and not (_is_int(case["rateYear"]) and 2000 <= case["rateYear"] <= 2100):
        errs.append("rateYear must be an int in 2000-2100")
    if "kind" in case and case["kind"] not in KINDS:
        errs.append(f"kind must be one of {list(KINDS)}")
    if "input" in case and not isinstance(case["input"], dict):
        errs.append("input must be a dict")
    if "expected" in case:
        exp = case["expected"]
        if not (isinstance(exp, dict) and exp):
            errs.append("expected must be a non-empty dict")
        else:
            for p, v in exp.items():
                if not is_result_path(p):
                    errs.append(f"expected path {p!r} is not a result path")
                if not _is_int(v):
                    errs.append(f"expected value for {p!r} must be an int")
    if "known" in case and not (isinstance(case["known"], str) and case["known"]):
        errs.append("known must be a non-empty str when present")
    if "decisions" in case:
        if not isinstance(case["decisions"], list):
            errs.append("decisions must be a list")
        else:
            for i, d in enumerate(case["decisions"]):
                errs.extend(_decision_errors(i, d))
    return [f"{prefix}: {e}" for e in errs]
