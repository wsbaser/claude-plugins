#!/usr/bin/env python3
"""Embed dashboard.json in assets/template.html and write one self-contained page.

The template holds the marker `/*__DASHBOARD_JSON__*/null` exactly once; it is replaced by
the dashboard JSON (assigned to `window.__DASHBOARD__`). The JSON is made safe for a
<script> block: `</` becomes `<\\/`, `<!--` becomes `<\\!--`, and U+2028 / U+2029 become
`\\u2028` / `\\u2029`. The page reads the data with textContent only.

CLI:
    render.py dashboard.json [--out dashboard.html] [--template file]
Without --out the page goes to stdout. Bad input: `error: ...`, exit 2.
"""
import argparse
import json
import sys
from pathlib import Path

MARKER = "/*__DASHBOARD_JSON__*/null"
DEFAULT_TEMPLATE = Path(__file__).resolve().parent.parent / "assets" / "template.html"


def script_safe_json(data):
    text = json.dumps(data, ensure_ascii=False, sort_keys=False)
    return (text.replace("<!--", "<\\!--").replace("</", "<\\/")
            .replace("\u2028", "\\u2028").replace("\u2029", "\\u2029"))


def render(dashboard, template_text):
    count = template_text.count(MARKER)
    if count != 1:
        raise ValueError(f"template must contain the marker {MARKER} exactly once (found {count})")
    return template_text.replace(MARKER, script_safe_json(dashboard))


def main(argv=None):
    ap = argparse.ArgumentParser(description="Render dashboard.json into the dashboard page.")
    ap.add_argument("dashboard")
    ap.add_argument("--out")
    ap.add_argument("--template", default=str(DEFAULT_TEMPLATE))
    a = ap.parse_args(argv)
    try:
        data = json.loads(Path(a.dashboard).read_text(encoding="utf-8"))
        html = render(data, Path(a.template).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:  # json.JSONDecodeError is a ValueError
        print(f"error: {e}", file=sys.stderr)
        return 2
    if a.out:
        Path(a.out).write_text(html, encoding="utf-8", newline="\n")
        print(f"wrote {a.out}")
    else:
        sys.stdout.buffer.write(html.encode("utf-8"))
        sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
