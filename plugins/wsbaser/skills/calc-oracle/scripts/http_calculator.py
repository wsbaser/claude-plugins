#!/usr/bin/env python3
"""http-calculator driver: POST a form, read the result from the redirect Location.

Every response that carries a result (a 302 whose Location holds every mapped
output as a number) is cached under <Golden>/fixtures/<source-id>/<requestHash>.json
with its retrieval date, and an unchanged request is never sent again. Failed
responses are never cached.

Usage: http_calculator.py record <oracle.yaml> <source-id> '<vars-json>'
  Sends the one request for that var row (derived vars applied), writes (or
  replaces) the fixture in the oracle's Golden dir, and prints its path and
  parsed Location.
"""
import datetime
import json
import pathlib
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from decimal import Decimal

sys.path.insert(0, str(pathlib.Path(__file__).parent))

import jsonio  # noqa: E402
import miniyaml  # noqa: E402
from expand import TemplateError, apply_derived, render, render_form, var_rows  # noqa: E402
from golden import case_id, input_hash, round_krona, validate_case  # noqa: E402

USER_AGENT = "calc-oracle/1"
DEFAULT_DELAY_SECONDS = 1

_SPACES = re.compile(r"[\s  ]+")
_CURRENCY = re.compile(r"kr\.?$", re.IGNORECASE)
_BOTH = re.compile(r"^\d{1,3}(?:\.\d{3})+,\d+$")
_COMMA = re.compile(r"^\d+,\d+$")
_DOT_DECIMAL = re.compile(r"^\d+\.\d+$")
_DIGITS = re.compile(r"^\d+$")
_THOUSANDS_HEAD = re.compile(r"^[1-9]\d{0,2}$")


def parse_isk(s):
    """Parse a number written with "." thousands and/or "," decimals; raise ValueError if not one.

    Dot-only text is read as thousands only when every group after the first has
    three digits and the first is 1-3 digits without a leading zero ("576.000");
    otherwise the dot is a decimal mark ("0.035", "1234.500")."""
    if not isinstance(s, str):
        raise ValueError(f"not a number: {s!r}")
    text = _CURRENCY.sub("", _SPACES.sub("", s))
    sign = ""
    if text[:1] == "-":
        sign, text = "-", text[1:]
    if _DIGITS.match(text):
        plain = text
    elif "." in text and "," in text:
        if not _BOTH.match(text):
            raise ValueError(f"not a number: {s!r}")
        plain = text.replace(".", "").replace(",", ".")
    elif "," in text:
        if not _COMMA.match(text):
            raise ValueError(f"not a number: {s!r}")
        plain = text.replace(",", ".")
    elif "." in text:
        head, *groups = text.split(".")
        if _THOUSANDS_HEAD.match(head) and all(len(g) == 3 and _DIGITS.match(g) for g in groups):
            plain = head + "".join(groups)
        elif _DOT_DECIMAL.match(text):
            plain = text
        else:
            raise ValueError(f"not a number: {s!r}")
    else:
        raise ValueError(f"not a number: {s!r}")
    return Decimal(sign + plain)


def parse_location(location):
    """Query parameters of a Location; numeric values become Decimal, the rest stay str."""
    query = location.split("?", 1)[1] if "?" in location else ""
    out = {}
    for k, v in urllib.parse.parse_qsl(query, keep_blank_values=True):
        try:
            out[k] = parse_isk(v)
        except ValueError:
            out[k] = v
    return out


def request_hash(method, url, form):
    return input_hash({"method": method, "url": url, "form": form})


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """The result lives in the redirect target's query string, so never follow it."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch_location(url, form, timeout=30):
    """POST the form urlencoded; return (status, Location header or None) without following redirects."""
    data = urllib.parse.urlencode(form).encode("ascii")
    req = urllib.request.Request(url, data=data, method="POST", headers={
        "User-Agent": USER_AGENT, "Content-Type": "application/x-www-form-urlencoded"})
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(req, timeout=timeout) as resp:
            return resp.status, resp.headers.get("Location")
    except urllib.error.HTTPError as e:
        try:
            return e.code, e.headers.get("Location")
        finally:
            e.close()


def fixture_path(golden_dir, source_id, rhash):
    return pathlib.Path(golden_dir) / "fixtures" / source_id / f"{rhash}.json"


@dataclass
class DriveResult:
    cases: list
    fetched: int = 0
    cached: int = 0
    errors: list = field(default_factory=list)
    status: str = "driven"


class _RowError(Exception):
    pass


def _request(source, vars):
    req = source["request"]
    form = render_form(source["form"], vars, req.get("decimalSeparator", "."))
    return req["method"], req["url"], form


def _write_fixture(path, source_id, method, url, form, rhash, today, status, location):
    path.parent.mkdir(parents=True, exist_ok=True)
    jsonio.write_file(path, {"source": source_id, "method": method, "url": url, "form": form,
                             "requestHash": rhash, "retrievedAt": today, "status": status,
                             "location": location})


def _expected(source, location, suffix=""):
    values = parse_location(location)
    expected = {}
    for output, path in source["mapping"].items():
        if output not in values:
            raise _RowError(f"output {output} missing from the result{suffix}")
        if not isinstance(values[output], Decimal):
            raise _RowError(f"output {output} is not numeric: {values[output]!r}{suffix}")
        expected[path] = round_krona(values[output])
    return expected


def _read_fixture(path, rel):
    try:
        fx = jsonio.load_file(path)
    except (OSError, ValueError) as e:
        raise _RowError(f"cannot read fixture {rel}: {e}")
    if not (isinstance(fx, dict) and isinstance(fx.get("location"), str)
            and isinstance(fx.get("retrievedAt"), str)):
        raise _RowError(f"cannot read fixture {rel}: needs location and retrievedAt")
    return fx


def drive(source, golden_dir, today, *, fetch=fetch_location, offline=False, sleep=time.sleep):
    """Turn every var row of an http-calculator source into a case, from the cache or one request each."""
    golden_dir = pathlib.Path(golden_dir)
    sid = source["id"]
    result = DriveResult(cases=[])
    try:
        template = jsonio.load_file(golden_dir / source["inputTemplate"])
        rows = var_rows(source)
    except (OSError, ValueError) as e:
        result.errors.append(f"{sid}: {e}")
        return result
    delay = source["request"].get("delaySeconds", DEFAULT_DELAY_SECONDS)
    sent = 0
    for vars in rows:
        key = None
        try:
            key = render(source["key"], vars)
            method, url, form = _request(source, vars)
            rhash = request_hash(method, url, form)
            path = fixture_path(golden_dir, sid, rhash)
            rel = f"fixtures/{sid}/{rhash}.json"
            if path.exists():
                fx = _read_fixture(path, rel)
                expected = _expected(source, fx["location"], f" (fixture {rel})")
                result.cached += 1
            elif offline:
                raise _RowError(f"cache miss {rhash} (offline)")
            else:
                if sent:
                    sleep(delay)
                sent += 1
                try:
                    status, location = fetch(url, form)
                except OSError as e:
                    raise _RowError(f"request failed: {e} (not cached)")
                if status != 302 or not location:
                    raise _RowError(f"HTTP {status}, no result (not cached)")
                expected = _expected(source, location, " (not cached)")
                _write_fixture(path, sid, method, url, form, rhash, today, status, location)
                result.fetched += 1
                fx = {"retrievedAt": today, "location": location}
            case = {
                "id": case_id(sid, vars["rateYear"], key),
                "source": sid,
                "sourceRef": f"{url} {rel}",
                "retrievedAt": fx["retrievedAt"],
                "rateYear": vars["rateYear"],
                "kind": "single",
                "input": render(template, vars),
                "expected": expected,
                "decisions": [{"note": n} for n in source.get("notes") or []],
            }
            problems = validate_case(case)
            if problems:
                raise _RowError("; ".join(problems))
            result.cases.append(case)
        except (_RowError, TemplateError, KeyError, ValueError, OSError) as e:
            label = key if isinstance(key, str) else repr(vars)
            msg = f"missing {e}" if isinstance(e, KeyError) else str(e)
            result.errors.append(f"{label}: {msg}")
    return result


def record(oracle_path, source_id, vars, today, fetch=fetch_location):
    """Send the one request for a var row and write (or replace) its fixture; return (path, location).

    Nothing is written unless the Location holds every mapped output as a number."""
    oracle_path = pathlib.Path(oracle_path)
    oracle = miniyaml.load_file(oracle_path)
    source = next((s for s in oracle.get("sources") or [] if s.get("id") == source_id), None)
    if source is None:
        raise SystemExit(f"no source {source_id!r} in {oracle_path}")
    vars = apply_derived(vars, source.get("derived"))
    method, url, form = _request(source, vars)
    rhash = request_hash(method, url, form)
    status, location = fetch(url, form)
    if status != 302 or not location:
        raise SystemExit(f"HTTP {status}, no result (not cached)")
    try:
        _expected(source, location, " (not cached)")
    except _RowError as e:
        raise SystemExit(f"{e}; Location: {location}")
    path = fixture_path(oracle_path.parent, source_id, rhash)
    _write_fixture(path, source_id, method, url, form, rhash, today, status, location)
    return path, location


def main(argv):
    if len(argv) != 4 or argv[0] != "record":
        print(__doc__.strip(), file=sys.stderr)
        return 2
    path, location = record(argv[1], argv[2], json.loads(argv[3], parse_float=Decimal),
                            datetime.date.today().isoformat())
    print(path)
    print(location)
    print(jsonio.dumps(parse_location(location)), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
