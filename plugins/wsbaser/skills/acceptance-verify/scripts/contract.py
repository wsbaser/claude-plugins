#!/usr/bin/env python3
"""Check captured API requests against a request-contract schema (see references/contract-check.md).

    python contract.py <schema file|dir> <calls.json>

<calls.json> is a list of captured calls, an __av.end() output (its "calls"), or {"result": ...} around
either. Prints one line per violation and "<checked> checked, <n> violations, <n> unmatched"; exits 1
when there are violations, 0 otherwise, 2 on a bad schema or input file. Standard library only.
"""
import difflib
import json
import re
import sys
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

REDACTED = "[redacted]"
INT_RE = re.compile(r"^-?\d+$")
NUM_RE = re.compile(r"^-?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?$")
PARAM_RE = re.compile(r"^\{([^}:?=]+)(?::([^}?=]+))?\??\}$")
# capture.js (scripts/capture.js.txt, `MAX`) pretty-prints a JSON body, then cuts it at this many UTF-16
# units with no marker: a body that long which does not parse was cut, not malformed.
CAPTURE_MAX = 200000


# ---------------------------------------------------------------- schema


def load_schema(path):
    """A schema file, or every *.json in a directory sorted by name; each gets "_file"."""
    path = Path(path)
    files = sorted(path.glob("*.json")) if path.is_dir() else [path]
    schemas = []
    for f in files:
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            raise ValueError(f"{f.name}: not a readable JSON schema ({e})") from e
        version = data.get("schemaVersion") if isinstance(data, dict) else None
        if version != 1:
            raise ValueError(f"{f.name}: schemaVersion {version!r} is not supported (expected 1)")
        data["_file"] = f.name
        schemas.append(data)
    return schemas


# ---------------------------------------------------------------- routes


def _segments(path):
    return [s for s in path.strip("/").split("/") if s]


def match_route(schemas, method, url):
    """(schema, route, path_params) for the route whose template matches the URL's trailing segments."""
    method = method.upper()
    segs = [unquote(s) for s in _segments(urlsplit(url).path)]
    best, best_score = None, None
    for schema in schemas:
        for route in schema.get("routes", []):
            if route.get("method", "*") not in ("*", method):
                continue
            tmpl = _segments(route["path"].lstrip("~"))
            if not tmpl or len(tmpl) > len(segs):
                continue
            tail = segs[len(segs) - len(tmpl):]
            params, literals = {}, 0
            for t, s in zip(tmpl, tail):
                m = PARAM_RE.match(t)
                if m:
                    params[m.group(1)] = s
                elif t.lower() == s.lower():
                    literals += 1
                else:
                    break
            else:
                score = (literals, len(tmpl))
                if best_score is None or score > best_score:
                    best, best_score = (schema, route, params), score
    return best


# ---------------------------------------------------------------- violations


def _did_you_mean(name, candidates):
    by_lower = {c.lower(): c for c in candidates}
    hit = difflib.get_close_matches(name.lower(), list(by_lower), n=1, cutoff=0.75)
    return f' (did you mean "{by_lower[hit[0]]}"?)' if hit else ""


def _kind(v):
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "boolean"
    if isinstance(v, int):
        return "integer"
    if isinstance(v, float):
        return "number"
    if isinstance(v, str):
        return "string"
    return "array" if isinstance(v, list) else "object"


def _query_kind(s):
    if INT_RE.match(s):
        return "integer"
    if NUM_RE.match(s):
        return "number"
    return "boolean" if s.lower() in ("true", "false") else "string"


def _type_name(spec):
    t = spec.get("type", "any")
    if t == "enum":
        return f"enum {spec.get('enum')}"
    if t == "ref":
        return spec.get("ref", "object")
    return t


class _Checker:
    def __init__(self, schema, route, request):
        self.schema, self.route, self.request = schema, route, request
        self.route_name = f"{route.get('method', '*')} {route['path']}"
        self.out = []
        self.cut = False  # the body was cut by capture.js and not checked

    def add(self, rule, at, expected, actual, text):
        self.out.append({
            "rule": rule, "request": self.request, "route": self.route_name, "at": at,
            "expected": expected, "actual": actual, "message": f"{self.request}: {text}",
        })

    # --- enums (shared by body and query) ---

    def enum(self, spec, at, label, value, from_query):
        """Check an enum value; value is the JSON value, or the raw string for a query parameter.

        A name is accepted (any case) for a string-encoded enum and in the query, where ASP.NET's
        EnumConverter binds names; a number-encoded enum in a JSON body rejects names (enum-as-string).
        """
        key = spec.get("enum")
        enum = self.schema.get("enums", {}).get(key)
        if enum is None:
            return
        values = enum.get("values", {})
        by_lower = {n.lower(): n for n in values}
        encoding = spec.get("encoding") or enum.get("encoding", "number")
        flags = enum.get("flags", False)
        number = None
        if isinstance(value, str):
            names = [p.strip() for p in value.split(",")] if flags else [value]
            members = all(n.lower() in by_lower for n in names)
            if from_query and INT_RE.match(value):
                number = int(value)
            elif encoding == "string" or from_query:  # ASP.NET binds query enums by name too
                if not members:
                    self.add("enum-value", at, f"one of {', '.join(values)}", json.dumps(value),
                             f"{label} is {json.dumps(value)}, not a value of enum {key}")
                return
            else:
                if members:
                    n = 0
                    for name in names:
                        n |= values[by_lower[name.lower()]]
                    expected, suffix = str(n), f" ({n})"
                else:
                    expected, suffix = f"a number of {key}", ""
                self.add("enum-as-string", at, expected, f'"{value}"',
                         f'{label} sends enum {key} as the name "{value}", expected its number{suffix}')
                return
        elif isinstance(value, int) and not isinstance(value, bool):
            number = value
        if number is None:
            actual = _query_kind(value) if from_query else _kind(value)
            self.add("wrong-type", at, f"enum {key}", actual, f"{label} is {actual}, expected enum {key}")
        elif not flags and number not in values.values():
            shown = ", ".join(values) if encoding == "string" else ", ".join(str(v) for v in values.values())
            self.add("enum-value", at, f"one of {shown}", str(number),
                     f"{label} is {number}, not a value of enum {key}")

    # --- body ---

    def value(self, spec, at, v):
        if isinstance(v, str) and v == REDACTED:
            return
        label = f'field "{at}"'
        if v is None:
            if spec.get("nullable") or spec.get("type", "any") == "any":
                return
            expected = _type_name(spec)
            self.add("wrong-type", at, expected, "null", f"{label} is null, expected {expected}")
            return
        t = spec.get("type", "any")
        if t == "enum":
            self.enum(spec, at, label, v, False)
            return
        ok = {
            "string": isinstance(v, str),
            "integer": isinstance(v, int) and not isinstance(v, bool),
            "number": isinstance(v, (int, float)) and not isinstance(v, bool),
            "boolean": isinstance(v, bool),
            "array": isinstance(v, list),
            "object": isinstance(v, dict),
            "ref": isinstance(v, dict),
        }.get(t, True)
        if not ok:
            expected, actual = _type_name(spec), _kind(v)
            self.add("wrong-type", at, expected, actual, f"{label} is {actual}, expected {expected}")
        elif t == "array" and "items" in spec:
            for i, item in enumerate(v):
                self.value(spec["items"], f"{at}[{i}]", item)
        elif t == "object" and "values" in spec:
            for k, item in v.items():
                self.value(spec["values"], f"{at}.{k}", item)
        elif t == "ref":
            self.fields(spec.get("ref"), v, f"{at}.", ())

    def fields(self, type_key, obj, prefix, ignore):
        """Unknown fields first, then missing ones, then each present field's value."""
        type_def = self.schema.get("types", {}).get(type_key)
        if type_def is None:
            return
        ignored = {n.lower() for n in ignore}
        specs = {n: s for n, s in type_def.get("fields", {}).items() if n.lower() not in ignored}
        by_lower = {n.lower(): n for n in specs}
        present = {}
        for k, v in obj.items():
            if k.lower() in ignored:
                continue
            name = by_lower.get(k.lower())
            if name is None:
                at = prefix + k
                self.add("unknown-field", at, f"a field of {type_key}", at,
                         f'unknown field "{at}" in {type_key}' + _did_you_mean(k, specs))
            else:
                present[name] = v
        for name, spec in specs.items():
            if spec.get("required") and present.get(name) is None:
                at = prefix + name
                self.add("missing-field", at, f"{at} present", "null" if name in present else "absent",
                         f'missing required field "{at}" in {type_key}')
        for name, v in present.items():
            if not (v is None and specs[name].get("required")):
                self.value(specs[name], prefix + name, v)

    def body(self, req):
        type_key = self.route.get("body")
        if not type_key or req in ("", None):
            return  # no body in the contract, or capture.js could not read it (FormData, Blob)
        if isinstance(req, str):
            try:
                req = json.loads(req)
            except ValueError:
                if len(req.encode("utf-16-le", "surrogatepass")) // 2 >= CAPTURE_MAX:
                    self.cut = True  # cut by capture.js: the body cannot be checked, the call's query and path still are
                    return
                self.add("bad-body", "(body)", f"JSON body of {type_key}", req[:80], "request body is not JSON")
                return
        if not isinstance(req, dict):
            self.add("wrong-type", "(body)", type_key, _kind(req), f"request body is {_kind(req)}, expected {type_key}")
            return
        self.fields(type_key, req, "", self.route.get("notInBody", ()))

    # --- query and path ---

    def query_value(self, spec, name, raw):
        at, label = f"?{name}", f'query parameter "{name}"'
        if raw == "" or raw == REDACTED:
            return
        t = spec.get("type", "any")
        if t == "enum":
            self.enum(spec, at, label, raw, True)
            return
        ok = {
            "integer": bool(INT_RE.match(raw)),
            "number": bool(NUM_RE.match(raw)),
            "boolean": raw.lower() in ("true", "false"),
        }.get(t, True)
        if not ok:
            expected, actual = _type_name(spec), _query_kind(raw)
            self.add("wrong-type", at, expected, actual, f"{label} is {actual}, expected {expected}")

    def query(self, url):
        specs = self.route.get("query", {}) or {}
        by_lower = {n.lower(): n for n in specs}
        present = {}
        for k, values in parse_qs(urlsplit(url).query, keep_blank_values=True).items():
            name = by_lower.get(k.lower())
            if name is None:
                self.add("unknown-query", f"?{k}", f"a query parameter of {self.route_name}", k,
                         f'unknown query parameter "{k}"' + _did_you_mean(k, specs))
            else:
                present.setdefault(name, []).extend(values)
        for name, spec in specs.items():
            if spec.get("required") and not any(v != "" for v in present.get(name, [])):
                self.add("missing-query", f"?{name}", f"?{name}=…", "absent",
                         f'missing required query parameter "{name}"')
        for name, values in present.items():
            spec = specs[name]
            if spec.get("type") == "array":
                for v in values:
                    self.query_value(spec.get("items", {}), name, v)
            else:
                self.query_value(spec, name, values[-1])

    def path(self, params):
        specs = self.route.get("params", {}) or {}
        constraints = {}
        for seg in _segments(self.route["path"]):
            m = PARAM_RE.match(seg)
            if m:
                constraints[m.group(1)] = (m.group(2) or "").lower()
        for name, v in params.items():
            spec = next((s for n, s in specs.items() if n.lower() == name.lower()), {})
            if (constraints.get(name) == "int" or spec.get("type") == "integer") and not INT_RE.match(v):
                self.add("path-param-type", f"{{{name}}}", "integer", f'"{v}"',
                         f'path parameter "{name}" is "{v}", expected integer')


def _check(schemas, call):
    """None when no route matches the call; else the _Checker that ran on it."""
    method = str(call.get("method") or "GET").upper()
    url = str(call.get("url") or "")
    match = match_route(schemas, method, url)
    if match is None:
        return None
    schema, route, params = match
    checker = _Checker(schema, route, f"{method} {urlsplit(url).path}")
    checker.path(params)
    checker.query(url)
    checker.body(call.get("req", ""))
    return checker


def check_call(schemas, call):
    """None when no route matches the call; else its list of violations."""
    checker = _check(schemas, call)
    return None if checker is None else checker.out


def check_calls(schemas, calls):
    """schema, checked, unmatched, violations; plus uncheckedBodies ("<METHOD> <path>" of each body capture.js
    cut at CAPTURE_MAX, so it was not checked) when there is one."""
    result = {"schema": ", ".join(s.get("_file", "") for s in schemas), "checked": 0,
              "unmatched": [], "violations": []}
    cut = []
    for call in calls:
        checker = _check(schemas, call)
        name = f"{str(call.get('method') or 'GET').upper()} {urlsplit(str(call.get('url') or '')).path}"
        if checker is None:
            result["unmatched"].append(name)
        else:
            result["checked"] += 1
            result["violations"].extend(checker.out)
            if checker.cut:
                cut.append(name)
    if cut:
        result["uncheckedBodies"] = cut
    return result


# ---------------------------------------------------------------- CLI


def _calls_of(data):
    if isinstance(data, dict) and "result" in data:
        data = data["result"]
    if isinstance(data, dict):
        data = data.get("calls", [])
    if not isinstance(data, list):
        raise ValueError("expected a list of calls, an __av.end() output or {\"result\": ...}")
    return data


def main(argv):
    if len(argv) != 2:
        print(__doc__.strip().splitlines()[2].strip(), file=sys.stderr)
        return 2
    try:
        schemas = load_schema(argv[0])
        calls = _calls_of(json.loads(Path(argv[1]).read_text(encoding="utf-8")))
    except (OSError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    result = check_calls(schemas, calls)
    for v in result["violations"]:
        print(v["message"])
    print(f"{result['checked']} checked, {len(result['violations'])} violations, "
          f"{len(result['unmatched'])} unmatched")
    return 1 if result["violations"] else 0


# ---------------------------------------------------------------- FE service lookup

_STRING_RE = re.compile(r'@\$?"(?:[^"]|"")*"|\$@"(?:[^"]|"")*"|\$?"(?:[^"\\\n]|\\.)*"')
_CONST_RE = re.compile(r"\bconst\s+string\s+(\w+)\s*=")


def _norm_route(text):
    return re.sub(r"\{[^}]*\}", "{}", text.lstrip("/")).lower()


def _literal_body(token):
    return token[token.index('"') + 1 : -1]


def _infrastructure_files(fe_root):
    fe_root = Path(fe_root)
    files = []
    for d in fe_root.rglob("7c.FrontEnd.Infrastructure"):
        if not d.is_dir():
            continue
        for f in d.rglob("*.cs"):
            rel = f.relative_to(fe_root)
            if not {"bin", "obj"} & set(rel.parts):
                files.append((rel.as_posix(), f))
    return sorted(set(files))


def find_service(fe_root, route):
    """"<path relative to fe_root>:<line>" of the FE Infrastructure service building `route`, or None."""
    template = _norm_route(route["path"])
    prefix = template.split("{", 1)[0]
    files = [(rel, f.read_text(encoding="utf-8", errors="replace")) for rel, f in _infrastructure_files(fe_root)]
    best = None  # (score, rel, line, line text)
    for rel, text in files:
        for m in _STRING_RE.finditer(text):
            lit = _norm_route(_literal_body(m.group()))
            if lit == template:
                score = 2
            elif "/" in prefix and lit.startswith(prefix):
                score = 1
            else:
                continue
            if best is None or score > best[0]:
                line = text.count("\n", 0, m.start()) + 1
                best = (score, rel, line, text.splitlines()[line - 1])
    if best is None:
        return None
    _, rel, line, line_text = best
    if rel.endswith("Service.cs"):
        return f"{rel}:{line}"
    const = _CONST_RE.search(line_text)
    if const:
        word = re.compile(rf"\b{re.escape(const.group(1))}\b")
        for srel, stext in files:
            if srel.endswith("Service.cs"):
                for n, l in enumerate(stext.splitlines(), 1):
                    if word.search(l):
                        return f"{srel}:{n}"
    return f"{rel}:{line}"


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
