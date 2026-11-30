#!/usr/bin/env python3
"""Scaffold the hand-written part of a module's data pack and report what is left to fill.

    scaffold.py init <module> [--tests <BE test project dir> --pure-core <Type.Method>
                               --input-type <Type> [--invariant "<rule>"]...] [--fe <FE repo>]
    scaffold.py status <module> [--tests <BE test project dir>] [--fe <FE repo>]

init writes only files that do not exist yet and never overwrites one. It writes the recipe part
of the pack (the business rules and research dossier, oracle.yaml, its input template, the invariant
test class, the oracle source notes and, for a module without a built-in coverage layout,
coverage-layout.json); the skills generate the rest.
status prints one line per pack file: missing, todo (<n>) or ok, then `pack: ready` (exit 0) or
`pack: not ready` (exit 1). Usage and input errors print `error: ...` to stderr (exit 2).
"""
import argparse
import json
import re
import sys
from pathlib import Path

SKILLS = Path(__file__).resolve().parents[2]
ASSETS = Path(__file__).resolve().parents[1] / "assets"
for _p in (SKILLS / "calc-oracle" / "scripts", SKILLS / "acceptance-catalogue" / "scripts"):
    sys.path.insert(0, str(_p))

from check_oracle import check  # noqa: E402
from coverage import LAYOUTS  # noqa: E402
from miniyaml import YamlError, load_file  # noqa: E402

import pack_rules  # noqa: E402

MARKER = "TODO"
MODULE_RE = re.compile(r"^[a-z][a-z0-9]*(-[a-z0-9]+)*$")
IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)+$")
SKIP_TODO = '[Fact(Skip = "TODO: write this invariant")]'
DEFAULT_RULE = "Example rule holds for any input"


class PackError(ValueError):
    pass


def pascal(module):
    return "".join(part.capitalize() for part in module.split("-"))


def method_name(rule):
    words = re.findall(r"[A-Za-z0-9]+", rule)
    if not words:
        raise PackError(f"invariant {rule!r} has no letters or digits")
    name = "_".join([words[0][0].upper() + words[0][1:]] + words[1:])
    return "_" + name if name[0].isdigit() else name


def namespace(core_type):
    """Same rule as golden-tests: first two segments of the core type plus .Tests.Golden."""
    return ".".join(core_type.split(".")[:2]) + ".Tests.Golden"


def paths(module, tests=None, fe=None):
    """Every hand-written pack file as (label, path). Labels are stable for status output."""
    out = []
    if tests is not None:
        golden = Path(tests) / "Golden"
        out += [("oracle", golden / "oracle.yaml"),
                ("template", golden / "templates" / "input.json"),
                ("invariants", golden / f"{pascal(module)}InvariantTests.cs")]
    if fe is not None:
        accept = Path(fe) / "tests" / "acceptance" / module
        out += [("rules", accept / "rules.md"),
                ("dossier", accept / "domain" / "dossier.md"),
                ("sources", accept / "oracle" / "sources" / "sources.md")]
        if module not in LAYOUTS:
            out.append(("layout", accept / "coverage-layout.json"))
    return out


def _fill(name, tokens):
    text = (ASSETS / name).read_text(encoding="utf-8")
    for k, v in tokens.items():
        text = text.replace(f"__{k}__", v)
    return text


def _facts(rules):
    blocks, seen = [], {}
    for rule in rules or [DEFAULT_RULE]:
        rule = " ".join(rule.split())
        name = method_name(rule)
        if name.lower() in seen:
            raise PackError(f"duplicate invariant {rule!r} (same method as {seen[name.lower()]!r})")
        seen[name.lower()] = rule
        blocks.append(f"    // TODO: {rule}\n    {SKIP_TODO}\n    public void {name}()\n    {{\n    }}")
    return "\n\n".join(blocks)


def contents(module, args):
    """Text for each file init writes, keyed by label."""
    out = {}
    if args.tests is not None:
        ctype, _, cmethod = args.pure_core.rpartition(".")
        tokens = {"MODULE": module, "CORE_TYPE": ctype, "CORE_METHOD": cmethod,
                  "INPUT_TYPE": args.input_type, "NAMESPACE": namespace(ctype),
                  "CLASS": f"{pascal(module)}InvariantTests", "FACTS": _facts(args.invariant)}
        out["oracle"] = _fill("oracle.yaml.tmpl", tokens)
        out["template"] = json.dumps({MARKER: f"serialise one {args.input_type} here; put {{{{var}}}} "
                                               "where a row's vars go"}) + "\n"
        out["invariants"] = _fill("InvariantTests.cs.tmpl", tokens)
    if args.fe is not None:
        out["rules"] = _fill("rules.md.tmpl", {"MODULE": module})
        out["dossier"] = _fill("dossier.md.tmpl", {"MODULE": module})
        out["sources"] = _fill("sources.md.tmpl", {"MODULE": module})
        out["layout"] = (ASSETS / "coverage-layout.json.tmpl").read_text(encoding="utf-8")
    return out


def validate(args, init):
    if not MODULE_RE.fullmatch(args.module):
        raise PackError(f"module {args.module!r} must be lowercase words joined by '-' (a-z, 0-9)")
    if args.tests is None and args.fe is None:
        raise PackError("give --tests or --fe (BE test project dir, FE repo), or both")
    if args.tests is not None:
        tests = Path(args.tests)
        if not tests.is_dir():
            raise PackError(f"{tests} is not a directory")
        if tests.suffix != ".Tests":
            raise PackError(f"{tests.name}: the test project folder must end in .Tests, "
                            "or calc-oracle cannot find the pack")
        if init:
            if not args.pure_core:
                raise PackError("--tests needs --pure-core Type.Method")
            if not args.input_type:
                raise PackError("--tests needs --input-type Type")
            if not IDENT_RE.fullmatch(args.pure_core):
                raise PackError(f"--pure-core {args.pure_core!r} must be Type.Method with a namespace")
            if not IDENT_RE.fullmatch(args.pure_core.rpartition(".")[0]):
                raise PackError(f"--pure-core {args.pure_core!r}: the type needs a namespace (Type.Method)")
            if not IDENT_RE.fullmatch(args.input_type):
                raise PackError(f"--input-type {args.input_type!r} must be a namespaced type name")
    if args.fe is not None and not Path(args.fe).is_dir():
        raise PackError(f"{args.fe} is not a directory")


def init(args):
    texts = contents(args.module, args)  # raises before anything is written
    for label, path in paths(args.module, args.tests, args.fe):
        if path.exists():
            print(f"kept {path} (exists)")
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(texts[label], encoding="utf-8")
        print(f"wrote {path}")
    if args.fe is not None and args.module in LAYOUTS:
        print(f"{args.module} has a built-in coverage layout; no coverage-layout.json needed")
    print("next: replace every TODO, then run: scaffold.py status "
          f"{args.module}" + (f' --tests "{args.tests}"' if args.tests else "")
          + (f' --fe "{args.fe}"' if args.fe else ""))
    return 0


def _csproj_line(tests):
    projs = sorted(Path(tests).glob("*.csproj"))
    if not projs:
        return "csproj: missing (no *.csproj in the test project dir)", False
    text = projs[0].read_text(encoding="utf-8-sig", errors="replace")
    if re.search(r"Golden[\\/]cases", text):
        return f"csproj {projs[0].name}: ok", True
    return (f"csproj {projs[0].name}: missing content item for Golden/cases "
            "(golden-tests/references/generated-tests.md)"), False


def _rules_lines(path, text, related):
    """Status lines for rules.md: the check result, then every problem and every finding."""
    try:
        rules = pack_rules.parse(text)
    except pack_rules.RulesError as e:
        return [f"rules {path}: unreadable ({e})"], False
    texts = {k: p.read_text(encoding="utf-8-sig", errors="replace") if p.is_file() else None
             for k, p in related.items()}
    errs = pack_rules.problems(rules, pack_rules.scope(text), texts.get("invariants"), texts.get("dossier"))
    todo = text.count(MARKER)
    if todo and not any(MARKER in e for e in errs):
        errs.append(f"{todo} {MARKER} outside the table")
    found = pack_rules.findings(rules)
    head = f"rules {path}: " + (f"not ready ({len(errs)} problems)" if errs else f"ok ({len(rules)} rules)")
    lines = [head] + [f"  {e}" for e in errs]
    lines += [f"  finding {r.id}: code {r.code}" for r in found]
    return lines, not errs


def _file_line(label, path, related=None):
    if not path.is_file():
        return f"{label} {path}: missing", False
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    if label == "rules":
        lines, ok = _rules_lines(path, text, related or {})
        return "\n".join(lines), ok
    if label == "invariants":
        n = text.count(SKIP_TODO)
        return (f"{label} {path}: todo ({n} skipped)", False) if n else (f"{label} {path}: ok", True)
    n = text.count(MARKER)
    state = f"todo ({n})" if n else "ok"
    ready = n == 0
    if label == "oracle":
        try:
            errs = check(load_file(path), path.parent)
        except (YamlError, OSError, UnicodeDecodeError) as e:
            return f"{label} {path}: unreadable ({e})", False
        state += "; check: OK" if not errs else f"; check: {len(errs)} errors (first: {errs[0]})"
        ready = ready and not errs
    elif label == "layout":
        try:
            json.loads(text)
        except ValueError as e:
            return f"{label} {path}: unreadable ({e})", False
    return f"{label} {path}: {state}", ready


def status(args):
    ready = True
    missing = False
    all_paths = paths(args.module, args.tests, args.fe)
    related = {k: p for k, p in all_paths if k in ("invariants", "dossier")}
    for label, path in all_paths:
        line, ok = _file_line(label, path, related)
        missing = missing or line.endswith(": missing")
        ready = ready and ok
        print(line)
    if args.tests is not None:
        line, ok = _csproj_line(args.tests)
        ready = ready and ok
        print(line)
    if ready:
        print(f"pack: ready. next: /wsbaser:calc-oracle {args.module}")
        return 0
    if missing:
        print("missing files: run scaffold.py init first")
    print("pack: not ready")
    return 1


def main(argv):
    ap = argparse.ArgumentParser(prog="scaffold.py")
    ap.add_argument("command", choices=["init", "status"])
    ap.add_argument("module")
    ap.add_argument("--tests")
    ap.add_argument("--fe")
    ap.add_argument("--pure-core")
    ap.add_argument("--input-type")
    ap.add_argument("--invariant", action="append")
    args = ap.parse_args(argv)
    validate(args, args.command == "init")
    return init(args) if args.command == "init" else status(args)


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (PackError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        sys.exit(2)
