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
