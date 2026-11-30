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
    catalogue.py <catalogue.md> upsert <entries.json>
        entries.json is a list of {family, layer, priority ("P2" or 2), oracle?, status?,
        pages?, run?, signed?, covers?: [str]}. Creates the file when absent. Otherwise
        appends rows for new families after the last table row (existing rows are never
        rewritten, the file's line ending is kept) and merges `covers` into Coverage.
    catalogue.py <catalogue.md> next --status open[,prepared,...]
        Like `next` but picks among rows with the given statuses (default: prepared, run).
        With `open` a row without a page prints page "" instead of failing.

Coverage section (optional, after the table): a `## Coverage` heading followed by bullets
    - `family`: item one, item two
Each family must be a table row (coverage_map raises otherwise).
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


def next_row(rows, families=None, layer=None, statuses=RUNNABLE):
    bad = [x for x in statuses if x not in STATUSES]
    if bad:
        raise CatalogueError(f"bad status {', '.join(map(repr, bad))} (one of: {', '.join(STATUSES)})")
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
        if r.status in statuses and (best is None or r.priority < best.priority):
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


_HEADING = re.compile(r"^#{1,6}\s")
_COVERAGE = re.compile(r"^##\s+Coverage\s*$", re.IGNORECASE)
_BULLET = re.compile(r"^-\s+`([^`]+)`\s*:\s*(.*)$")


def _coverage_span(lines):
    """(heading index, end index exclusive) of the Coverage section, or None."""
    for i, line in enumerate(lines):
        if _COVERAGE.match(line.rstrip("\r\n")):
            j = i + 1
            while j < len(lines) and not _HEADING.match(lines[j]):
                j += 1
            return i, j
    return None


def _items(rest):
    return [x.strip() for x in rest.split(",") if x.strip()]


def coverage_map(text):
    """family -> items from the `## Coverage` bullets; {} when there is no section."""
    lines = text.splitlines()
    span = _coverage_span(lines)
    if span is None:
        return {}
    known = {r.family for r in parse(text)}
    out = {}
    for line in lines[span[0] + 1:span[1]]:
        m = _BULLET.match(line.strip())
        if not m:
            continue
        if m.group(1) not in known:
            raise CatalogueError(f"Coverage names {m.group(1)}, which is not a catalogue row")
        out.setdefault(m.group(1), [])
        out[m.group(1)].extend(i for i in _items(m.group(2)) if i not in out[m.group(1)])
    return out


def _entry(e):
    if not isinstance(e, dict):
        raise CatalogueError("each entry must be an object")
    family = str(e.get("family", "")).strip()
    if not family:
        raise CatalogueError("entry without family")
    m = _PRIORITY.match(str(e.get("priority", "")).strip())
    if not m:
        raise CatalogueError(f"{family}: bad priority {e.get('priority')!r} (use P1, P2, ...)")
    status = e.get("status", "open")
    if status not in STATUSES:
        raise CatalogueError(f"{family}: bad status {status!r} (one of: {', '.join(STATUSES)})")
    pages = e.get("pages", "")
    if isinstance(pages, (list, tuple)):
        pages = ", ".join(str(p) for p in pages)
    covers = e.get("covers") or []
    if isinstance(covers, str):
        covers = [covers]
    cells = [family, str(e.get("layer", "")).strip(), "P" + str(int(m.group(1))),
             str(e.get("oracle", "") or "—"), str(pages), status,
             str(e.get("run", "")), str(e.get("signed", ""))]
    covers = [str(c).strip() for c in covers if str(c).strip()]
    for v in cells + covers:
        if "\r" in v or "\n" in v:
            raise CatalogueError(f"{family}: line breaks are not allowed in cell values")
    return family, cells, covers


def _row_line(cells):
    return "| " + " | ".join(_escape(c) for c in cells) + " |"


def _bullet(family, items):
    return f"- `{family}`: " + ", ".join(items)


def upsert(text, entries, title="Catalogue"):
    """Append rows for new families and merge Coverage; existing rows are left byte-identical."""
    prepared, seen = [], set()
    for e in entries:
        family, cells, covers = _entry(e)
        if family in seen:
            raise CatalogueError(f"duplicate family {family} in entries")
        seen.add(family)
        prepared.append((family, cells, covers))
    if not text.strip():
        nl = "\n"
        out = [f"# {title}", "", "| " + " | ".join(COLUMNS) + " |", "|" + "---|" * len(COLUMNS)]
        out += [_row_line(c) for _, c, _ in prepared]
        out += ["", "## Coverage", ""]
        out += [_bullet(f, cv) for f, _, cv in prepared if cv]
        return nl.join(out) + nl
    nl = "\r\n" if text.split("\n", 1)[0].endswith("\r") else "\n"
    lines = text.splitlines(keepends=True)
    existing = {r.family for r in parse(text)}
    new_rows = [_row_line(c) + nl for f, c, _ in prepared if f not in existing]
    if new_rows:
        _, idxs = _find_table(text.splitlines())
        at = (idxs[-1] if idxs else _find_table(text.splitlines())[0] + 1) + 1
        if not lines[at - 1].endswith(("\n", "\r")):
            lines[at - 1] += nl
        lines[at:at] = new_rows
    for family, _, covers in prepared:
        if not covers:
            continue
        span = _coverage_span([l.rstrip("\r\n") for l in lines])
        if span is None:
            if lines and not lines[-1].endswith(("\n", "\r")):
                lines[-1] += nl
            lines += [nl, "## Coverage" + nl, nl]
            span = (len(lines) - 2, len(lines))
        start, end = span
        hit = next((i for i in range(start + 1, end)
                    if (m := _BULLET.match(lines[i].strip())) and m.group(1) == family), None)
        if hit is not None:
            have = _items(_BULLET.match(lines[hit].strip()).group(2))
            merged = have + [c for c in dict.fromkeys(covers) if c not in have]
            if merged != have:
                ending = lines[hit][len(lines[hit].rstrip("\r\n")):] or nl
                lines[hit] = _bullet(family, merged) + ending
            continue
        last = max([i for i in range(start + 1, end) if _BULLET.match(lines[i].strip())], default=None)
        if last is None:
            last = start
            if end - start == 1 or lines[start + 1].strip():
                lines.insert(start + 1, nl)
            last = start + 1
        if not lines[last].endswith(("\n", "\r")):
            lines[last] += nl
        lines.insert(last + 1, _bullet(family, list(dict.fromkeys(covers))) + nl)
    return "".join(lines)


def _main(argv):
    if len(argv) < 2 or argv[1] not in ("rows", "next", "mark-run", "upsert"):
        raise CatalogueError("usage: catalogue.py <catalogue.md> rows | next [--families a,b] [--layer api|ui] [--status s,...] | mark-run <family> <run-id> | upsert <entries.json>")
    path, cmd, rest = Path(argv[0]), argv[1], argv[2:]
    if cmd == "upsert":
        if len(rest) != 1:
            raise CatalogueError("usage: catalogue.py <catalogue.md> upsert <entries.json>")
        try:
            entries = json.loads(Path(rest[0]).read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            raise CatalogueError(f"cannot read entries {rest[0]}: {e}")
        if not isinstance(entries, list):
            raise CatalogueError("entries.json must be a JSON list")
        _write(path, upsert(_read(path) if path.is_file() else "", entries))
        return 0
    if not path.is_file():
        raise CatalogueError(f"cannot read {path}")
    text = _read(path)
    if cmd == "rows":
        print(json.dumps([asdict(r) for r in parse(text)], ensure_ascii=False, indent=2))
        return 0
    if cmd == "next":
        families, layer, statuses, i = None, None, None, 0
        while i < len(rest):
            if rest[i] in ("--families", "--layer", "--status") and i + 1 < len(rest):
                if rest[i] == "--families":
                    families = [f.strip() for f in rest[i + 1].split(",") if f.strip()]
                elif rest[i] == "--status":
                    statuses = tuple(s.strip() for s in rest[i + 1].split(",") if s.strip())
                else:
                    layer = rest[i + 1]
                i += 2
            else:
                raise CatalogueError(f"unexpected argument {rest[i]!r}")
        r = next_row(parse(text), families, layer, statuses or RUNNABLE)
        if r is None:
            print("no prepared or run family" if statuses is None else "no family with status " + ", ".join(statuses),
                  file=sys.stderr)
            return 2
        page = "" if (statuses and "open" in statuses and not r.pages) else page_for(r, layer)
        print(json.dumps({"family": r.family, "priority": r.priority, "status": r.status,
                          "page": page}, ensure_ascii=False))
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
