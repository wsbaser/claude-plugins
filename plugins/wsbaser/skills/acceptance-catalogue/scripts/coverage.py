#!/usr/bin/env python3
"""Check that a module catalogue names every endpoint, validator code, warning, page and dialog.

    coverage.py <module> <be repo> <fe repo> <catalogue.md> [--layout layout.json]

Prints `MISSING <category>: <identifier>` per miss then `coverage: <n> missing` (exit 1), or
`coverage: complete (...)` (exit 0). Usage or scan errors print `error: ...` to stderr (exit 2).
A layout is {category: {repo: be|fe, dirs: [...], glob, pattern, require?, stem_contains?, exclude_stem?}}.
Names are matched as whole tokens, case-sensitive; tokens come from catalogue.py only.
When a rules.md (module-pack's business rules) lies next to the catalogue, every rule verified at
L3 or L4 is a `rules` item too: its id (BR-<n>) must be named by a family.
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "acceptance-verify" / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "module-pack" / "scripts"))
import catalogue  # noqa: E402
import pack_rules  # noqa: E402
from catalogue import CatalogueError  # noqa: E402,F401

_FE = ["7c.FrontEnd.Shared/Modules/Payroll", "7c.FrontEnd.Shared/Modules/HRM"]
LAYOUTS = {
    "payroll": {
        "endpoints": {"repo": "be", "dirs": ["Payroll Module/7C.Payroll/Endpoints"],
                      "glob": "**/*.cs", "pattern": r"class\s+(\w+)"},
        "validators": {"repo": "be", "dirs": ["Payroll Module/7C.Payroll"],
                       "glob": "**/*Validator*.cs", "pattern": r'WithErrorCode\("([^"]+)"\)'},
        "warnings": {"repo": "be", "dirs": ["Payroll Module/7C.Payroll"],
                     "glob": "**/PayrollCalculationWarnings.cs", "pattern": r"const\s+string\s+(\w+)"},
        "pages": {"repo": "fe", "dirs": _FE, "glob": "**/*.razor", "require": "@page",
                  "exclude_stem": "Dialog"},
        "dialogs": {"repo": "fe", "dirs": _FE, "glob": "**/*.razor", "stem_contains": "Dialog"},
    },
}

_SKIP = {"bin", "obj", "node_modules"}
_TOKEN = re.compile(r"[A-Za-z0-9_#.\-]+")


class CoverageError(ValueError):
    pass


def _read(path):
    return path.read_text(encoding="utf-8-sig", errors="replace")


def _scan_category(name, spec, root):
    found = set()
    for d in spec["dirs"]:
        base = root / d
        if not base.is_dir():
            raise CoverageError(f"{name}: directory not found: {base}")
        for f in base.glob(spec["glob"]):
            if not f.is_file() or _SKIP & set(f.relative_to(base).parts[:-1]):
                continue
            if "pattern" in spec:
                for m in re.finditer(spec["pattern"], _read(f)):
                    if m.group(1):
                        found.add(m.group(1))
                continue
            stem = f.stem
            if "stem_contains" in spec and spec["stem_contains"] not in stem:
                continue
            if "exclude_stem" in spec and spec["exclude_stem"] in stem:
                continue
            if "require" in spec and spec["require"] not in _read(f):
                continue
            found.add(stem)
    if not found:
        raise CoverageError(f"{name}: no items found under {', '.join(spec['dirs'])} (glob {spec['glob']})")
    return sorted(found)


def validate_layout(layout):
    if not isinstance(layout, dict) or not layout:
        raise CoverageError("layout must be a non-empty JSON object of categories")
    for name, spec in layout.items():
        if not isinstance(spec, dict):
            raise CoverageError(f"layout {name}: must be an object")
        if spec.get("repo") not in ("be", "fe"):
            raise CoverageError(f"layout {name}: repo must be 'be' or 'fe'")
        dirs = spec.get("dirs")
        if not (isinstance(dirs, list) and dirs and all(isinstance(d, str) and d for d in dirs)):
            raise CoverageError(f"layout {name}: dirs must be a non-empty list of paths")
        for key in ("glob", "pattern", "require", "stem_contains", "exclude_stem"):
            if key in spec and not (isinstance(spec[key], str) and spec[key]):
                raise CoverageError(f"layout {name}: {key} must be a non-empty string")
        for rel in [*dirs, spec.get("glob", "")]:
            norm = rel.replace("\\", "/")
            if norm.startswith("/") or re.match(r"^[A-Za-z]:", norm) or ".." in norm.split("/"):
                raise CoverageError(f"layout {name}: {rel!r} must be a relative path without '..'")
        if "glob" not in spec:
            raise CoverageError(f"layout {name}: missing glob")
        if "pattern" in spec:
            try:
                if re.compile(spec["pattern"]).groups < 1:
                    raise CoverageError(f"layout {name}: pattern needs a capture group")
            except re.error as e:
                raise CoverageError(f"layout {name}: bad pattern: {e}")


def scan(layout, be, fe):
    validate_layout(layout)
    roots = {"be": Path(be), "fe": Path(fe)}
    return {name: _scan_category(name, spec, roots[spec["repo"]]) for name, spec in layout.items()}


def rule_items(catalogue_path):
    """Ids of the business rules the catalogue must name, or None when the module has no rules.md."""
    path = Path(catalogue_path).parent / "rules.md"
    if not path.is_file():
        return None
    try:
        return pack_rules.acceptance_ids(pack_rules.load(path))
    except pack_rules.RulesError as e:
        raise CoverageError(f"{path}: {e}")


def _tokens(text):
    out = set()
    for t in _TOKEN.findall(text):
        out.add(t)
        out.add(t.strip(".-"))
    out.discard("")
    return out


def named_tokens(catalogue_path):
    text = catalogue._read(catalogue_path)
    lines = text.splitlines()
    tokens = set()
    for row in catalogue.parse(text):
        tokens |= _tokens(lines[row.line])
    for items in catalogue.coverage_map(text).values():
        for item in items:
            tokens |= _tokens(item)
    return tokens


def misses(found, named):
    return {c: [i for i in items if i not in named] for c, items in found.items()
            if any(i not in named for i in items)}


def _main(argv):
    layout_path = None
    if "--layout" in argv:
        i = argv.index("--layout")
        if i + 1 >= len(argv):
            raise CoverageError("--layout needs a file")
        layout_path = Path(argv[i + 1])
        argv = argv[:i] + argv[i + 2:]
    if len(argv) != 4:
        raise CoverageError("usage: coverage.py <module> <be repo> <fe repo> <catalogue.md> [--layout layout.json]")
    module, be, fe, cat = argv
    if layout_path is not None:
        try:
            layout = json.loads(layout_path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as e:
            raise CoverageError(f"cannot read layout {layout_path}: {e}")
    elif module in LAYOUTS:
        layout = LAYOUTS[module]
    else:
        raise CoverageError(f"no built-in layout for module {module!r}; pass --layout layout.json")
    if not Path(cat).is_file():
        raise CoverageError(f"cannot read {cat}")
    found = scan(layout, be, fe)
    rules = rule_items(cat)
    if rules:
        found["rules"] = rules
    missing = misses(found, named_tokens(Path(cat)))
    n = sum(len(v) for v in missing.values())
    if n == 0:
        print("coverage: complete (" + ", ".join(f"{c} {len(v)}" for c, v in found.items()) + ")")
        return 0
    for c in found:
        for i in missing.get(c, []):
            print(f"MISSING {c}: {i}")
    print(f"coverage: {n} missing")
    return 1


if __name__ == "__main__":
    try:
        sys.exit(_main(sys.argv[1:]))
    except (CoverageError, CatalogueError, OSError, ValueError, NotImplementedError, re.error) as e:
        print(f"error: {e}", file=sys.stderr)
        sys.exit(2)
