import json
import tempfile
import unittest
from pathlib import Path

import helpers
from helpers import FIXTURES, run_script
import catalogue
from catalogue import CatalogueError, coverage_map, next_row, parse, upsert

TEXT = (FIXTURES / "catalogue.md").read_text(encoding="utf-8")

E = [
    {"family": "salary-components", "layer": "api", "priority": "P9", "status": "no code"},
    {"family": "bonus", "layer": "api, ui", "priority": 2, "oracle": "rsk-1",
     "covers": ["bonus calc", "bonus cap"]},
]


class Upsert(unittest.TestCase):
    def test_fresh_render_parses(self):
        out = upsert("", E)
        rows = parse(out)
        self.assertEqual([r.family for r in rows], ["salary-components", "bonus"])
        self.assertEqual([r.priority for r in rows], [9, 2])
        self.assertEqual([r.status for r in rows], ["no code", "open"])
        self.assertEqual([r.layer for r in rows], ["api", "api, ui"])
        self.assertEqual(coverage_map(out), {"bonus": ["bonus calc", "bonus cap"]})

    def test_idempotent(self):
        once = upsert("", E)
        self.assertEqual(upsert(once, E), once)

    def test_existing_rows_untouched(self):
        entries = [
            {"family": "journal", "layer": "api", "priority": "P1", "status": "no code"},
            {"family": "salary-components", "layer": "api", "priority": "P4"},
        ]
        out = upsert(TEXT, entries)
        old = TEXT.splitlines()
        new = out.splitlines()
        journal = next(l for l in old if "| journal |" in l)
        self.assertIn(journal, new)
        i = new.index(journal)
        self.assertTrue(new[i + 1].startswith("| salary-components |"))
        self.assertEqual(new[i + 2:i + 4], ["", "A trailing paragraph after the table."])
        self.assertEqual(new[:i + 1], old[:i + 1])

    def test_crlf_and_pipes_preserved(self):
        crlf = TEXT.replace("\n", "\r\n")
        out = upsert(crlf, [{"family": "pipes", "layer": "api", "priority": 3, "oracle": "a|b"}])
        self.assertNotIn("\n", out.replace("\r\n", ""))
        self.assertIn("a\\|b", out)
        self.assertEqual(next(r for r in parse(out) if r.family == "pipes").oracle, "a|b")
        old = crlf.split("\r\n")
        new = out.split("\r\n")
        self.assertEqual([l for l in new if l in old], old)

    def test_coverage_merge(self):
        a = upsert("", [{"family": "f", "layer": "api", "priority": 1, "covers": ["x", "y"]}])
        b = upsert(a, [{"family": "f", "layer": "api", "priority": 1, "covers": ["y", "z"]}])
        self.assertEqual(coverage_map(b), {"f": ["x", "y", "z"]})
        self.assertEqual(b.count("- `f`:"), 1)

    def test_coverage_section_created_at_end(self):
        out = upsert(TEXT, [{"family": "journal", "layer": "ui", "priority": 2, "covers": ["entries"]}])
        self.assertEqual(coverage_map(out), {"journal": ["entries"]})
        self.assertTrue(out.rstrip().endswith("- `journal`: entries"))

    def test_coverage_unknown_family_raises(self):
        text = upsert("", E) + "- `typo-family`: a\n"
        with self.assertRaises(CatalogueError) as cm:
            coverage_map(text)
        self.assertIn("typo-family", str(cm.exception))

    def test_coverage_none(self):
        self.assertEqual(coverage_map(TEXT), {})

    def test_next_status_open(self):
        rows = parse(TEXT)
        self.assertEqual(next_row(rows, statuses=("open",)).family, "journal")
        with self.assertRaises(CatalogueError):
            next_row(rows, statuses=("bogus",))

    def test_cli_upsert_creates_and_next_open(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "cat.md"
            ej = Path(d) / "e.json"
            ej.write_text(json.dumps(E), encoding="utf-8")
            code, _, err = run_script("catalogue.py", p, "upsert", ej)
            self.assertEqual(code, 0, err)
            self.assertTrue(p.is_file())
            code, out, _ = run_script("catalogue.py", p, "next", "--status", "open")
            self.assertEqual(code, 0)
            data = json.loads(out)
            self.assertEqual((data["family"], data["page"]), ("bonus", ""))
            code, _, err = run_script("catalogue.py", p, "next")
            self.assertEqual(code, 2)
            ej.write_text(json.dumps([{"family": "bonus", "layer": "api", "priority": 2}]), encoding="utf-8")
            self.assertEqual(run_script("catalogue.py", p, "upsert", ej)[0], 0)
            p.write_text(p.read_text(encoding="utf-8").replace("| open |", "| signed |"), encoding="utf-8")
            code, _, err = run_script("catalogue.py", p, "next", "--status", "open")
            self.assertEqual(code, 2)

    def test_bad_entry(self):
        with self.assertRaises(CatalogueError):
            upsert("", [{"family": "a", "layer": "api", "priority": 1, "status": "done"}])
        with self.assertRaises(CatalogueError):
            upsert("", [{"family": "a", "layer": "api", "priority": "x"}])
        d = {"family": "a", "layer": "api", "priority": 1}
        with self.assertRaises(CatalogueError):
            upsert("", [d, dict(d)])

    def test_line_breaks_rejected(self):
        d = {"family": "a", "layer": "api", "priority": 1}
        for bad in ({"oracle": "x\ny"}, {"pages": "p\r"}, {"covers": ["a\nb"]}, {"layer": "api\nui"}):
            with self.assertRaises(CatalogueError):
                upsert("", [{**d, **bad}])


if __name__ == "__main__":
    unittest.main()
