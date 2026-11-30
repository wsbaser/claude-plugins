#!/usr/bin/env python3
"""Read and check a module's business rules file (tests/acceptance/<module>/rules.md).

The file holds a `## Scope` list of the functional areas under test (`- <area-id>: what it does`)
and one table, the rules the module must follow, researched from standards, law and the users'
expectations independently of the code:

    | Id | Area | Rule | Source | Code | Decision | Verified by |

- Id: BR-<digits>, unique.
- Area: an area id from Scope. Every area needs at least one rule, and a `## <area-id>` section in
  the research dossier (domain/dossier.md) when one is given.
- Rule, Source: non-empty text.
- Code: starts with agrees, differs, missing or unknown (what the code does today).
- Decision: `standard` (the source leaves no choice), `owner <review-id>#<issue-id>` (settled on a
  review page) or `open` (waiting for the owner).
- Verified by: comma list; each item starts with L1, L2, L3 or L4. `L2 <Method>` names an invariant
  test; L3 and L4 rules must be named in the catalogue's Coverage section.

Used by scaffold.py status and by acceptance-catalogue's coverage.py. Standard library only.
"""
import re
from pathlib import Path

HEADER = ["Id", "Area", "Rule", "Source", "Code", "Decision", "Verified by"]
ID_RE = re.compile(r"^BR-\d+$")
AREA_RE = re.compile(r"^[a-z][a-z0-9]*(-[a-z0-9]+)*$")
SCOPE_RE = re.compile(r"^[-*]\s+`?([^`:\s]+)`?\s*:\s*(.*)$")
CODE_STATES = ("agrees", "differs", "missing", "unknown")
DECISION_RE = re.compile(r"^(standard|open|owner [a-z0-9-]+#[A-Za-z0-9-]+)$")
LAYER_RE = re.compile(r"^L([1-4])\b\s*(.*)$")
MARKER = "TODO"


class RulesError(ValueError):
    pass


class Rule:
    def __init__(self, line, cells):
        self.line = line
        self.id, self.area, self.rule, self.source, self.code, self.decision, self.verified = cells

    @property
    def code_state(self):
        return self.code.split()[0].lower() if self.code.split() else ""

    def layers(self):
        """[(layer number, rest)] from the Verified by cell."""
        out = []
        for item in [p.strip() for p in self.verified.split(",") if p.strip()]:
            m = LAYER_RE.match(item)
            out.append((int(m.group(1)), m.group(2).strip()) if m else (0, item))
        return out


def _cells(line):
    s = line.strip()
    if not (s.startswith("|") and s.endswith("|")):
        return None
    return [c.strip() for c in s[1:-1].split("|")]


def parse(text):
    """Return the rules. Raise RulesError when the table is missing or has the wrong header."""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        cells = _cells(line)
        if cells is None or "Id" not in cells:
            continue
        if cells != HEADER:
            raise RulesError(f"line {i + 1}: rules table header must be | {' | '.join(HEADER)} |")
        rules = []
        for j in range(i + 2, len(lines)):
            row = _cells(lines[j])
            if row is None:
                break
            if len(row) != len(HEADER):
                raise RulesError(f"line {j + 1}: expected {len(HEADER)} cells, found {len(row)}")
            rules.append(Rule(j + 1, row))
        return rules
    raise RulesError("no rules table (| " + " | ".join(HEADER) + " |)")


def scope(text):
    """Area ids listed as bullets under the `## Scope` heading, in file order."""
    out, inside = [], False
    for line in text.splitlines():
        if line.startswith("#"):
            inside = line.lstrip("#").strip().lower() == "scope"
            continue
        m = SCOPE_RE.match(line.strip()) if inside else None
        if m:
            out.append(m.group(1))
    return out


def load(path):
    return parse(Path(path).read_text(encoding="utf-8-sig"))


def problems(rules, areas, invariants_text=None, dossier_text=None):
    """Every reason the rules are not ready, one string each. Empty when ready."""
    out, seen = [], set()
    if not rules:
        out.append("the table has no rules")
    if not areas:
        out.append("Scope lists no functional area (- <area-id>: what it does)")
    for a in areas:
        if MARKER in a or not AREA_RE.match(a):
            out.append(f"scope area {a!r}: must be a lowercase id such as stock-receipt")
            continue
        if areas.count(a) > 1 and a not in seen:
            out.append(f"scope area {a}: listed twice")
            seen.add(a)
        if not any(r.area == a for r in rules):
            out.append(f"scope area {a}: no rule (research it, or drop it from Scope with the owner's consent)")
        if dossier_text is not None and not re.search(rf"^##\s+`?{re.escape(a)}`?\s*$", dossier_text, re.M):
            out.append(f"scope area {a}: no '## {a}' section in the research dossier")
    seen = set()
    for r in rules:
        where = f"line {r.line} {r.id or '(no id)'}"
        if any(MARKER in c for c in (r.id, r.area, r.rule, r.source, r.code, r.decision, r.verified)):
            out.append(f"{where}: still has {MARKER}")
            continue
        if not ID_RE.match(r.id):
            out.append(f"{where}: id must be BR-<number>")
        elif r.id in seen:
            out.append(f"{where}: duplicate id")
        seen.add(r.id)
        if r.area not in areas:
            out.append(f"{where}: area {r.area!r} is not in Scope")
        if not r.rule:
            out.append(f"{where}: rule is empty")
        if not r.source:
            out.append(f"{where}: source is empty (cite the document, or the review that settled it)")
        if r.code_state not in CODE_STATES:
            out.append(f"{where}: code must start with {', '.join(CODE_STATES)}")
        elif r.code_state == "unknown":
            out.append(f"{where}: code is unknown (read the code and say agrees, differs or missing)")
        if not DECISION_RE.match(r.decision):
            out.append(f"{where}: decision must be standard, open or owner <review-id>#<issue-id>")
        elif r.decision == "open":
            out.append(f"{where}: decision is open (settle it with /wsbaser:review-page)")
        layers = r.layers()
        if not layers:
            out.append(f"{where}: verified by is empty")
        for n, rest in layers:
            if n == 0:
                out.append(f"{where}: verified by {rest!r} must start with L1, L2, L3 or L4")
            elif n == 2 and invariants_text is not None:
                if not rest:
                    out.append(f"{where}: L2 needs the invariant test method name")
                elif not re.search(rf"\bvoid\s+{re.escape(rest)}\s*\(", invariants_text):
                    out.append(f"{where}: L2 test {rest} is not in the invariant test class")
    return out


def acceptance_ids(rules):
    """Ids of rules verified at L3 or L4: the catalogue must name each one."""
    return sorted({r.id for r in rules if ID_RE.match(r.id) and any(n in (3, 4) for n, _ in r.layers())})


def findings(rules):
    """Rules where the code does not do what the rule says (business violations to report)."""
    return [r for r in rules if r.code_state in ("differs", "missing")]
