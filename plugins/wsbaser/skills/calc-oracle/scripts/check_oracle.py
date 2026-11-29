#!/usr/bin/env python3
"""Static schema checker for oracle.yaml.

Usage: check_oracle.py <oracle.yaml>
Prints "OK: <n> sources" and exits 0, or one error per line and exits 1.
"""
import datetime
import json
import pathlib
import re
import sys
from decimal import Decimal

sys.path.insert(0, str(pathlib.Path(__file__).parent))

from golden import KEY_RE, SOURCE_ID_RE, is_result_path  # noqa: E402,F401
from miniyaml import YamlError, load_file  # noqa: E402

KINDS = ("http-calculator", "workbook", "worked-example", "reference-model")
IMPLEMENTED = {
    ("http-calculator", "form-urlencoded", "location-query"),
    ("worked-example", None, None),
}
TOP_KEYS = {"module", "pureCore", "inputType", "tieBreaker", "knownDisagreements", "sources"}
HTTP_KEYS = {"id", "kind", "title", "notes", "request", "response", "inputTemplate", "key",
             "form", "grid", "rows", "rateYear", "derived", "mapping"}
REQUEST_KEYS = {"method", "url", "encoding", "decimalSeparator", "delaySeconds", "preflight"}
WORKED_KEYS = {"id", "kind", "title", "notes", "inputTemplate", "derived", "rows"}
WORKED_ROW_KEYS = {"key", "sourceRef", "retrievedAt", "vars", "expected", "inputTemplate", "notes"}
WORKBOOK_KEYS = {"id", "kind", "title", "notes", "workbook", "inputs", "outputs", "mapping"}
MODEL_KEYS = {"id", "kind", "title", "notes", "model", "sequences", "mapping"}
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def is_implemented(source):
    kind = source.get("kind")
    req = source.get("request") if isinstance(source.get("request"), dict) else {}
    if kind == "http-calculator":
        triple = (kind, req.get("encoding"), source.get("response"))
    else:
        triple = (kind, None, None)
    return triple in IMPLEMENTED


def _str(v):
    return isinstance(v, str) and v != ""


def _num(v):
    return isinstance(v, (int, Decimal)) and not isinstance(v, bool)


def _scalar(v):
    return isinstance(v, (str, int, Decimal, bool)) and v is not None


def _real_date(s):
    if not (isinstance(s, str) and _DATE_RE.fullmatch(s)):
        return False
    try:
        datetime.date.fromisoformat(s)
    except ValueError:
        return False
    return True


class _Errs:
    def __init__(self):
        self.list = []

    def add(self, path, msg):
        self.list.append(f"{path}: {msg}")

    def keys(self, path, d, allowed, required=()):
        for k in d:
            if k not in allowed:
                self.add(f"{path}.{k}" if path else str(k), "unknown key")
        for k in required:
            if k not in d:
                self.add(f"{path}.{k}" if path else k, "missing required key")

    def is_map(self, path, v):
        if not isinstance(v, dict):
            self.add(path, "must be a mapping")
            return False
        return True

    def is_list(self, path, v, nonempty=False):
        if not isinstance(v, list):
            self.add(path, "must be a list")
            return False
        if nonempty and not v:
            self.add(path, "must not be empty")
            return False
        return True

    def need_str(self, path, d, k):
        if k in d and not _str(d[k]):
            self.add(f"{path}.{k}", "must be a non-empty string")

    def notes(self, path, d):
        if "notes" in d and self.is_list(f"{path}.notes", d["notes"]):
            for i, n in enumerate(d["notes"]):
                if not isinstance(n, str):
                    self.add(f"{path}.notes[{i}]", "must be a string")

    def mapping(self, path, v):
        if not self.is_map(path, v):
            return
        if not v:
            self.add(path, "must not be empty")
        for name, target in v.items():
            if not _str(name):
                self.add(path, f"output name {name!r} must be a non-empty string")
            if not is_result_path(target):
                self.add(f"{path}.{name}", f"{target!r} is not a result path")

    def str_map(self, path, v):
        if not self.is_map(path, v):
            return
        if not v:
            self.add(path, "must not be empty")
        for k, val in v.items():
            if not _str(val):
                self.add(f"{path}.{k}", "must be a non-empty string")

    def derived(self, path, v):
        if self.is_map(path, v):
            for k, expr in v.items():
                if not _str(expr):
                    self.add(f"{path}.{k}", "must be an expression string")

    def var_row(self, path, row):
        if self.is_map(path, row):
            for k, val in row.items():
                if not _scalar(val):
                    self.add(f"{path}.{k}", "must be a scalar")

    def template_file(self, path, rel, golden_dir):
        if golden_dir is None or not _str(rel):
            return
        f = pathlib.Path(golden_dir) / rel
        if not f.is_file():
            self.add(path, f"file {rel} not found")
            return
        try:
            json.loads(f.read_text(encoding="utf-8"))
        except ValueError as e:
            self.add(path, f"file {rel} is not valid JSON ({e})")


def _http(e, p, s, golden_dir):
    e.keys(p, s, HTTP_KEYS, ("id", "kind", "title", "request", "response", "inputTemplate",
                              "key", "form", "mapping"))
    e.need_str(p, s, "title")
    e.notes(p, s)
    req = s.get("request")
    if req is not None and e.is_map(f"{p}.request", req):
        rp = f"{p}.request"
        e.keys(rp, req, REQUEST_KEYS, ("method", "url", "encoding"))
        if "method" in req and req["method"] != "POST":
            e.add(f"{rp}.method", "must be POST")
        if "url" in req and not (isinstance(req["url"], str) and re.fullmatch(r"https://[^\s/]+\S*", req["url"])):
            e.add(f"{rp}.url", "must be an https URL")
        if "encoding" in req and req["encoding"] not in ("form-urlencoded", "multipart"):
            e.add(f"{rp}.encoding", "must be form-urlencoded or multipart")
        if "decimalSeparator" in req and req["decimalSeparator"] not in (".", ","):
            e.add(f"{rp}.decimalSeparator", 'must be "." or ","')
        if "delaySeconds" in req and not (_num(req["delaySeconds"]) and req["delaySeconds"] >= 0):
            e.add(f"{rp}.delaySeconds", "must be a number >= 0")
        pf = req.get("preflight")
        if "preflight" in req and e.is_map(f"{rp}.preflight", pf):
            e.keys(f"{rp}.preflight", pf, {"url", "fields"}, ("url", "fields"))
            if "url" in pf and not (isinstance(pf["url"], str) and pf["url"].startswith("https://")):
                e.add(f"{rp}.preflight.url", "must be an https URL")
            if "fields" in pf and e.is_list(f"{rp}.preflight.fields", pf["fields"]):
                for i, f in enumerate(pf["fields"]):
                    if not _str(f):
                        e.add(f"{rp}.preflight.fields[{i}]", "must be a non-empty string")
    if "response" in s and s["response"] not in ("location-query", "json"):
        e.add(f"{p}.response", "must be location-query or json")
    if "inputTemplate" in s:
        if not _str(s["inputTemplate"]):
            e.add(f"{p}.inputTemplate", "must be a non-empty string")
        else:
            e.template_file(f"{p}.inputTemplate", s["inputTemplate"], golden_dir)
    e.need_str(p, s, "key")
    if "form" in s and e.is_map(f"{p}.form", s["form"]):
        for k, v in s["form"].items():
            if not _scalar(v):
                e.add(f"{p}.form.{k}", "must be a scalar or template string")
    if "derived" in s:
        e.derived(f"{p}.derived", s["derived"])
    if "rateYear" in s and not (isinstance(s["rateYear"], int) and not isinstance(s["rateYear"], bool)):
        e.add(f"{p}.rateYear", "must be an int")
    if "mapping" in s:
        e.mapping(f"{p}.mapping", s["mapping"])
    grid, rows = s.get("grid"), s.get("rows")
    if grid is None and rows is None:
        e.add(p, "needs at least one of grid or rows")
    has_year = "rateYear" in s or (isinstance(s.get("derived"), dict) and "rateYear" in s["derived"])
    grid_ok = rows_ok = True
    if grid is not None:
        if e.is_map(f"{p}.grid", grid):
            if not grid:
                e.add(f"{p}.grid", "must be a non-empty mapping")
            for k, v in grid.items():
                if not (isinstance(v, list) and v):
                    e.add(f"{p}.grid.{k}", "must be a non-empty list")
                elif not all(_scalar(x) for x in v):
                    e.add(f"{p}.grid.{k}", "values must be scalars")
            grid_ok = "rateYear" in grid or not grid
        else:
            grid_ok = False
    if rows is not None:
        if e.is_list(f"{p}.rows", rows, nonempty=True):
            for i, r in enumerate(rows):
                e.var_row(f"{p}.rows[{i}]", r)
            rows_ok = all(isinstance(r, dict) and "rateYear" in r for r in rows)
        else:
            rows_ok = False
    if not has_year:
        if (grid is not None and not grid_ok) or (rows is not None and not rows_ok):
            e.add(p, "every var row must yield rateYear (grid key, row key or source rateYear)")


def _worked(e, p, s, golden_dir):
    e.keys(p, s, WORKED_KEYS, ("id", "kind", "title", "inputTemplate", "rows"))
    e.need_str(p, s, "title")
    e.notes(p, s)
    if "inputTemplate" in s:
        if not _str(s["inputTemplate"]):
            e.add(f"{p}.inputTemplate", "must be a non-empty string")
        else:
            e.template_file(f"{p}.inputTemplate", s["inputTemplate"], golden_dir)
    if "derived" in s:
        e.derived(f"{p}.derived", s["derived"])
    derived_year = isinstance(s.get("derived"), dict) and "rateYear" in s["derived"]
    if "rows" not in s or not e.is_list(f"{p}.rows", s["rows"], nonempty=True):
        return
    seen = set()
    for i, r in enumerate(s["rows"]):
        rp = f"{p}.rows[{i}]"
        if not e.is_map(rp, r):
            continue
        e.keys(rp, r, WORKED_ROW_KEYS, ("key", "sourceRef", "retrievedAt", "vars", "expected"))
        if "key" in r:
            if not (isinstance(r["key"], str) and re.fullmatch(KEY_RE, r["key"])):
                e.add(f"{rp}.key", f"must match {KEY_RE}")
            elif r["key"] in seen:
                e.add(f"{rp}.key", "duplicate key")
            else:
                seen.add(r["key"])
        e.need_str(rp, r, "sourceRef")
        if "retrievedAt" in r and not _real_date(r["retrievedAt"]):
            e.add(f"{rp}.retrievedAt", "must be a real YYYY-MM-DD date")
        if "vars" in r and e.is_map(f"{rp}.vars", r["vars"]):
            e.var_row(f"{rp}.vars", r["vars"])
            if "rateYear" not in r["vars"] and not derived_year:
                e.add(f"{rp}.vars", "must yield rateYear")
        if "expected" in r and e.is_map(f"{rp}.expected", r["expected"]):
            if not r["expected"]:
                e.add(f"{rp}.expected", "must not be empty")
            for path, v in r["expected"].items():
                if not is_result_path(path):
                    e.add(f"{rp}.expected.{path}", "key is not a result path")
                if not (isinstance(v, int) and not isinstance(v, bool)):
                    e.add(f"{rp}.expected.{path}", "must be an integer")
        if "inputTemplate" in r:
            if not _str(r["inputTemplate"]):
                e.add(f"{rp}.inputTemplate", "must be a non-empty string")
            else:
                e.template_file(f"{rp}.inputTemplate", r["inputTemplate"], golden_dir)
        e.notes(rp, r)


def _workbook(e, p, s, golden_dir):
    e.keys(p, s, WORKBOOK_KEYS, ("id", "kind", "title", "workbook", "inputs", "outputs", "mapping"))
    e.need_str(p, s, "title")
    e.need_str(p, s, "workbook")
    e.notes(p, s)
    for k in ("inputs", "outputs"):
        if k in s:
            e.str_map(f"{p}.{k}", s[k])
    if "mapping" in s:
        e.mapping(f"{p}.mapping", s["mapping"])


def _model(e, p, s, golden_dir):
    e.keys(p, s, MODEL_KEYS, ("id", "kind", "title", "model", "sequences", "mapping"))
    e.need_str(p, s, "title")
    e.need_str(p, s, "model")
    e.need_str(p, s, "sequences")
    e.notes(p, s)
    if "mapping" in s:
        e.mapping(f"{p}.mapping", s["mapping"])


_KIND_CHECKS = {"http-calculator": _http, "worked-example": _worked,
                "workbook": _workbook, "reference-model": _model}


def check(oracle, golden_dir=None):
    """Return a list of error strings (empty when the oracle is valid)."""
    e = _Errs()
    if not isinstance(oracle, dict):
        return ["oracle: must be a mapping"]
    e.keys("", oracle, TOP_KEYS, ("module", "pureCore", "inputType", "tieBreaker", "sources"))
    for k in ("module", "inputType"):
        if k in oracle and not _str(oracle[k]):
            e.add(k, "must be a non-empty string")
    pc = oracle.get("pureCore")
    if "pureCore" in oracle and e.is_map("pureCore", pc):
        e.keys("pureCore", pc, {"type", "method"}, ("type", "method"))
        for k in ("type", "method"):
            e.need_str("pureCore", pc, k)

    ids = []
    sources = oracle.get("sources")
    if "sources" in oracle and e.is_list("sources", sources, nonempty=True):
        for i, s in enumerate(sources):
            p = f"sources[{i}]"
            if not e.is_map(p, s):
                continue
            sid = s.get("id")
            if "id" in s:
                if not (isinstance(sid, str) and re.fullmatch(SOURCE_ID_RE, sid)):
                    e.add(f"{p}.id", f"must match {SOURCE_ID_RE}")
                elif sid in ids:
                    e.add(f"{p}.id", f"duplicate source id {sid!r}")
                else:
                    ids.append(sid)
            kind = s.get("kind")
            if kind not in _KIND_CHECKS:
                e.add(f"{p}.kind", f"must be one of {', '.join(KINDS)}")
                e.keys(p, s, HTTP_KEYS | WORKED_KEYS | WORKBOOK_KEYS | MODEL_KEYS, ("id", "kind"))
                continue
            _KIND_CHECKS[kind](e, p, s, golden_dir)

    tb = oracle.get("tieBreaker")
    if "tieBreaker" in oracle and tb not in ids:
        e.add("tieBreaker", f"{tb!r} is not the id of a source")

    kd = oracle.get("knownDisagreements")
    if "knownDisagreements" in oracle and e.is_list("knownDisagreements", kd):
        for i, d in enumerate(kd):
            p = f"knownDisagreements[{i}]"
            if not e.is_map(p, d):
                continue
            e.keys(p, d, {"path", "sources", "reason"}, ("path", "sources", "reason"))
            if "path" in d and not is_result_path(d["path"]):
                e.add(f"{p}.path", "is not a result path")
            e.need_str(p, d, "reason")
            if "sources" in d and e.is_list(f"{p}.sources", d["sources"]):
                if len(d["sources"]) < 2:
                    e.add(f"{p}.sources", "needs at least 2 source ids")
                for j, sid in enumerate(d["sources"]):
                    if sid not in ids:
                        e.add(f"{p}.sources[{j}]", f"{sid!r} is not the id of a source")
    return e.list


def main(argv):
    if len(argv) != 2:
        print("usage: check_oracle.py <oracle.yaml>")
        return 2
    try:
        oracle = load_file(argv[1])
    except YamlError as ex:
        print(f"oracle.yaml {ex}")
        return 1
    except OSError as ex:
        print(f"oracle.yaml: {ex}")
        return 1
    errs = check(oracle, pathlib.Path(argv[1]).parent)
    if errs:
        print("\n".join(errs))
        return 1
    print(f"OK: {len(oracle['sources'])} sources")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
