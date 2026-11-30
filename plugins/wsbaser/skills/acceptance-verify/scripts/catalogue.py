#!/usr/bin/env python3
"""The single catalogue parser. Every later skill reads and writes the catalogue through this module.

The catalogue is a Markdown table with exactly these columns, in order:
    Family | Layer | Priority | Oracle | Pages | Status | Run | Signed
Status is one of: no code, open, prepared, run, signed. Only `prepared` and `run`
families are runnable (RUNNABLE). Priority is `P<n>` or `<n>`; lower runs first.

CLI (errors print `error: ...` to stderr and exit 1):
    catalogue.py <catalogue.md> rows
        JSON list of all rows.
    catalogue.py <catalogue.md> next [--families a,b] [--layer api|ui]
        JSON {family, priority, status, page} for the best runnable family
        (lowest priority number, file order on ties). With --layer only rows whose
        Layer cell (comma-separated) lists that layer count; the layer is api or ui. Exit 2 with
        `no prepared or run family` on stderr when none is left.
    catalogue.py <catalogue.md> mark-run <family> <run-id>
        Sets Status to `run` and Run to <run-id>, rewriting the file in place.
"""
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

COLUMNS = ("Family", "Layer", "Priority", "Oracle", "Pages", "Status", "Run", "Signed")
STATUSES = ("no code", "open", "prepared", "run", "signed")
RUNNABLE = ("prepared", "run")
LAYERS = ("api", "ui")

_SPLIT = re.compile(r"(?<!\\)\|")
_BR = re.compile(r"<br\s*/?>", re.IGNORECASE)
_LINK = re.compile(r"^\[[^\]]*\]\(([^)]+)\)$")
_LABEL = re.compile(r"^(api|ui)\s*:\s*(.*)$", re.IGNORECASE)
_PRIORITY = re.compile(r"^P?(\d+)$", re.IGNORECASE)


class CatalogueError(ValueError):
    pass


@dataclass(frozen=True)
class Row:
    family: str
    layer: str
    priority: int
    oracle: str
    pages: tuple
    status: str
    run: str
    signed: str
    line: int  # 0-based index into text.splitlines()


def _raw_cells(line):
    parts = _SPLIT.split(line.strip())
    if parts and parts[0].strip() == "":
        parts = parts[1:]
    if parts and parts[-1].strip() == "":
        parts = parts[:-1]
    return [p.strip() for p in parts]


def _unescape(cell):
    return cell.replace("\\|", "|")


def _escape(value):
    return value.replace("|", "\\|")


def _find_table(lines):
    """Return (header_index, [row line indexes])."""
    for i, line in enumerate(lines):
        if not line.strip().startswith("|"):
            continue
        if tuple(_unescape(c) for c in _raw_cells(line)) != COLUMNS:
            continue
        sep = i + 1
        if sep >= len(lines) or not re.fullmatch(r"[\s|:\-]+", lines[sep]) or "-" not in lines[sep]:
            raise CatalogueError(f"line {sep + 1}: expected the table separator line")
        rows = []
        j = sep + 1
        while j < len(lines) and lines[j].strip().startswith("|"):
            rows.append(j)
            j += 1
        return i, rows
    raise CatalogueError("no catalogue table found (header: " + " | ".join(COLUMNS) + ")")


def _split_pages(cell):
    if cell.strip() in ("", "-", "—"):
        return ()
    out = []
    for chunk in _BR.split(cell):
        out.extend(p.strip() for p in chunk.split(","))
    return tuple(p for p in out if p)


def parse(text):
    lines = text.splitlines()
    _, idxs = _find_table(lines)
    rows, seen = [], set()
    for i in idxs:
        n = i + 1
        cells = [_unescape(c) for c in _raw_cells(lines[i])]
        if len(cells) != len(COLUMNS):
            raise CatalogueError(f"line {n}: expected {len(COLUMNS)} cells, found {len(cells)}")
        family = cells[0].strip("`").strip()
        if not family:
            raise CatalogueError(f"line {n}: empty Family")
        if family in seen:
            raise CatalogueError(f"line {n}: duplicate family {family}")
        seen.add(family)
        m = _PRIORITY.match(cells[2])
        if not m:
            raise CatalogueError(f"line {n}: bad Priority {cells[2]!r} (use P1, P2, ...)")
        if cells[5] not in STATUSES:
            raise CatalogueError(f"line {n}: bad Status {cells[5]!r} (one of: {', '.join(STATUSES)})")
        rows.append(Row(family, cells[1], int(m.group(1)), cells[3], _split_pages(cells[4]),
                        cells[5], cells[6], cells[7], i))
    return rows


def _read(path):
    """Read without newline translation so line endings survive a rewrite."""
    with open(path, encoding="utf-8", newline="") as f:
        return f.read()


def _write(path, text):
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def load(path):
    return parse(_read(path))


def layers_of(row):
    return {p.strip().lower() for p in row.layer.split(",") if p.strip()}


def next_row(rows, families=None, layer=None):
    if layer is not None and layer.lower() not in LAYERS:
        raise CatalogueError(f"--layer is api or ui; got {layer!r}")
    if families:
        known = {r.family for r in rows}
        unknown = [f for f in families if f not in known]
        if unknown:
            raise CatalogueError("unknown families: " + ", ".join(unknown))
        rows = [r for r in rows if r.family in families]
    if layer is not None:
        rows = [r for r in rows if layer.lower() in layers_of(r)]
    best = None
    for r in rows:
        if r.status in RUNNABLE and (best is None or r.priority < best.priority):
            best = r
    return best


def _url(page):
    m = _LINK.match(page)
    return m.group(1).strip() if m else page


def page_for(row, layer=None):
    if not row.pages:
        raise CatalogueError(f"{row.family} has no page")
    parsed = []
    for p in row.pages:
        m = _LABEL.match(p)
        parsed.append((m.group(1).lower(), _url(m.group(2).strip())) if m else (None, _url(p)))
    if layer is None:
        if len(parsed) > 1:
            raise CatalogueError(f"{row.family} has several pages; pass a layer (api or ui)")
        return parsed[0][1]
    layer = layer.lower()
    labelled = [u for lab, u in parsed if lab == layer]
    if len(labelled) == 1:
        return labelled[0]
    unlabelled = [u for lab, u in parsed if lab is None]
    if not labelled and len(unlabelled) == 1:
        return unlabelled[0]
    raise CatalogueError(f"{row.family} has no single {layer} page")


def set_cells(text, family, **cells):
    keys = [c.lower() for c in COLUMNS]
    for k in cells:
        if k not in keys:
            raise CatalogueError(f"unknown column {k!r}")
    if "status" in cells and cells["status"] not in STATUSES:
        raise CatalogueError(f"bad Status {cells['status']!r} (one of: {', '.join(STATUSES)})")
    rows = parse(text)
    target = next((r for r in rows if r.family == family), None)
    if target is None:
        raise CatalogueError(f"unknown families: {family}")
    lines = text.splitlines(keepends=True)
    original = lines[target.line]
    ending = original[len(original.rstrip("\r\n")):]
    raw = _raw_cells(original)
    for k, v in cells.items():
        raw[keys.index(k)] = _escape(str(v))
    lines[target.line] = "| " + " | ".join(raw) + " |" + ending
    return "".join(lines)


def mark_run(text, family, run_id):
    row = next((r for r in parse(text) if r.family == family), None)
    if row is None:
        raise CatalogueError(f"unknown families: {family}")
    if row.status not in RUNNABLE:
        raise CatalogueError(f"{family} has status {row.status!r}; only prepared or run can be marked run")
    return set_cells(text, family, status="run", run=run_id)


def _main(argv):
    if len(argv) < 2 or argv[1] not in ("rows", "next", "mark-run"):
        raise CatalogueError("usage: catalogue.py <catalogue.md> rows | next [--families a,b] [--layer api|ui] | mark-run <family> <run-id>")
    path, cmd, rest = Path(argv[0]), argv[1], argv[2:]
    if not path.is_file():
        raise CatalogueError(f"cannot read {path}")
    text = _read(path)
    if cmd == "rows":
        print(json.dumps([asdict(r) for r in parse(text)], ensure_ascii=False, indent=2))
        return 0
    if cmd == "next":
        families, layer, i = None, None, 0
        while i < len(rest):
            if rest[i] in ("--families", "--layer") and i + 1 < len(rest):
                if rest[i] == "--families":
                    families = [f.strip() for f in rest[i + 1].split(",") if f.strip()]
                else:
                    layer = rest[i + 1]
                i += 2
            else:
                raise CatalogueError(f"unexpected argument {rest[i]!r}")
        r = next_row(parse(text), families, layer)
        if r is None:
            print("no prepared or run family", file=sys.stderr)
            return 2
        print(json.dumps({"family": r.family, "priority": r.priority, "status": r.status,
                          "page": page_for(r, layer)}, ensure_ascii=False))
        return 0
    if len(rest) != 2:
        raise CatalogueError("usage: catalogue.py <catalogue.md> mark-run <family> <run-id>")
    _write(path, mark_run(text, rest[0], rest[1]))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(_main(sys.argv[1:]))
    except CatalogueError as e:
        print(f"error: {e}", file=sys.stderr)
        sys.exit(1)
