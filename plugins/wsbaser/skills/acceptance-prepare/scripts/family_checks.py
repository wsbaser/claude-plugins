"""Checks that apply to family-scoped pages (and to the step `layer` field on any page)."""
import re

LAYERS = ("api", "ui", "sql")
SCOPES = ("ticket", "family")
FAMILY_ID = re.compile(r"^[a-z0-9][a-z0-9-]*:[a-z0-9][a-z0-9-]*$")


def is_family(d):
    return (d.get("meta") or {}).get("scope") == "family"


def check_scope(d):
    errors, warnings = [], []
    meta = d.get("meta") or {}
    scope = meta.get("scope", "ticket")
    if scope not in SCOPES:
        errors.append("meta.scope must be 'ticket' or 'family'")
        return errors, warnings
    if scope == "family":
        fam = meta.get("family")
        if not isinstance(fam, str) or not FAMILY_ID.match(fam):
            errors.append("meta.family is required on a family page and must look like <module>:<family>")
        if not d.get("ac"):
            errors.append("family page needs ac: the family's assertions")
        for k in ("appBase", "alias"):
            v = meta.get(k)
            if v is not None and (not isinstance(v, str) or v.strip()):
                errors.append(f"family page: meta.{k} must be empty; the environment is asked at run time")
    return errors, warnings


def check_layers(d):
    errors, warnings = [], []
    family = is_family(d)
    for s in d.get("steps", []):
        sid = s.get("id")
        layer = s.get("layer")
        if layer is None:
            if family:
                errors.append(f"step {sid}: layer is required on a family page (api, ui or sql)")
        elif layer not in LAYERS:
            errors.append(f"step {sid}: layer '{layer}' is not one of api, ui, sql")
    return errors, warnings


_NUMERIC = re.compile(r"^[-+]?\d[\d.,]*$")
_UNIT = re.compile(r"(%|kr|isk)$", re.IGNORECASE)


def is_numeric(text):
    """True for amounts such as '186 444', '4 %', '1.234,5', '-5', '113952 kr'."""
    if not isinstance(text, str):
        return False
    t = text.replace(" ", " ").strip(" ")
    t = _UNIT.sub("", t).strip(" ")
    t = t.replace(" ", "")
    return bool(_NUMERIC.match(t))


def _blank(o):
    return not isinstance(o, str) or not o.strip()


def check_oracles(d):
    errors, warnings = [], []
    fields = {}
    for g in (d.get("data") or {}).get("groups", []):
        for f in g.get("fields", []):
            if isinstance(f, dict) and "k" in f:
                fields[f["k"]] = f
    family = is_family(d)
    for r in (d.get("key") or {}).get("rows", []):
        sid = r.get("step")
        row_oracle = r.get("oracle")
        bad = "oracle" in r and _blank(row_oracle)
        items = [c for c in r.get("items", []) if isinstance(c, dict)]
        for c in items:
            if "oracle" in c and _blank(c["oracle"]):
                bad = True
        if bad:
            errors.append(f"key row '{sid}': oracle must be a non-empty string")
            continue
        if not family:
            continue
        for c in items:
            if c.get("oracle") or row_oracle:
                continue
            if c.get("v"):
                numeric = is_numeric(str((fields.get(c["v"]) or {}).get("value", "")))
            else:
                numeric = is_numeric(c.get("text"))
            if numeric:
                warnings.append(f"key row '{sid}': numeric Expect without oracle")
                break
    return errors, warnings


def check_expect(d):
    """Validate the step field `expect`: {"model": {...}, "oracle": "<non-empty string>" (optional)}."""
    errors, warnings = [], []
    for s in d.get("steps", []):
        if "expect" not in s:
            continue
        sid = s.get("id")
        ex = s["expect"]
        if not isinstance(ex, dict):
            errors.append(f"step {sid}: expect must be an object")
            continue
        if "model" not in ex:
            errors.append(f"step {sid}: expect needs a model")
        elif not isinstance(ex["model"], dict):
            errors.append(f"step {sid}: expect.model must be an object")
        if "oracle" in ex and _blank(ex["oracle"]):
            errors.append(f"step {sid}: expect.oracle must be a non-empty string")
    return errors, warnings
