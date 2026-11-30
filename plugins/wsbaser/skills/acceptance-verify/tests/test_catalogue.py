import json
import shutil
import tempfile
import unittest
from pathlib import Path

import helpers
from helpers import FIXTURES, run_script
import catalogue
from catalogue import CatalogueError, next_row, page_for, parse, set_cells, mark_run

TEXT = (FIXTURES / "catalogue.md").read_text(encoding="utf-8")


def row(rows, family):
    return next(r for r in rows if r.family == family)


class Catalogue(unittest.TestCase):
    def setUp(self):
        self.rows = parse(TEXT)

    def test_parse_rows(self):
        rows = self.rows
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[0].family, "payroll-run")
        self.assertEqual(rows[1].priority, 2)
        self.assertEqual(rows[1].pages, ("api: https://claude.ai/artifact/aaa", "ui: https://claude.ai/artifact/bbb"))
        self.assertEqual(rows[2].run, "r-1")
        self.assertEqual(rows[4].priority, 2)

    def test_next_by_priority(self):
        self.assertEqual(next_row(self.rows).family, "tax-card-monthly-preview")

    def test_next_tie_keeps_file_order(self):
        rows = parse(set_cells(TEXT, "year-rollover", priority="P2"))
        self.assertEqual(next_row(rows).family, "tax-card-monthly-preview")

    def test_next_families_limits(self):
        self.assertEqual(next_row(self.rows, ["year-rollover", "journal"]).family, "year-rollover")

    def test_next_unknown_family_is_error(self):
        with self.assertRaises(CatalogueError) as cm:
            next_row(self.rows, ["nope"])
        self.assertIn("unknown families: nope", str(cm.exception))

    def test_next_none_left(self):
        text = TEXT
        for r in self.rows:
            text = set_cells(text, r.family, status="signed")
        self.assertIsNone(next_row(parse(text)))

    def test_page_for_layer(self):
        r = row(self.rows, "tax-card-monthly-preview")
        self.assertEqual(page_for(r, "ui"), "https://claude.ai/artifact/bbb")
        self.assertEqual(page_for(r, "api"), "https://claude.ai/artifact/aaa")
        with self.assertRaises(CatalogueError) as cm:
            page_for(r)
        self.assertIn("several pages", str(cm.exception))

    def test_page_for_link_and_single(self):
        self.assertEqual(page_for(row(self.rows, "overrides-reset")), "https://claude.ai/artifact/ccc")
        self.assertEqual(page_for(row(self.rows, "year-rollover"), "ui"), "https://claude.ai/artifact/ddd")

    def test_page_for_no_page(self):
        with self.assertRaises(CatalogueError) as cm:
            page_for(row(self.rows, "payroll-run"))
        self.assertIn("has no page", str(cm.exception))

    def test_bad_status_names_line(self):
        with self.assertRaises(CatalogueError) as cm:
            parse(TEXT.replace("| open |", "| opened |"))
        self.assertIn("line 11", str(cm.exception))
        self.assertIn("opened", str(cm.exception))

    def test_missing_table(self):
        with self.assertRaises(CatalogueError) as cm:
            parse("# nothing\n")
        self.assertIn("no catalogue table", str(cm.exception))

    def test_wrong_cell_count(self):
        with self.assertRaises(CatalogueError):
            parse(TEXT.replace("| open | | |", "| open | |"))

    def test_duplicate_family(self):
        with self.assertRaises(CatalogueError):
            parse(TEXT.replace("| journal |", "| year-rollover |"))

    def test_bad_priority(self):
        with self.assertRaises(CatalogueError) as cm:
            parse(TEXT.replace("| P3 |", "| high |"))
        self.assertIn("Priority", str(cm.exception))

    def test_cells_with_escaped_pipe_link_and_br(self):
        text = TEXT.replace("| rsk-2026 | api: https://claude.ai/artifact/aaa, ui: https://claude.ai/artifact/bbb |",
                            "| a \\| b | [x](https://claude.ai/artifact/1)<br>ui: https://claude.ai/artifact/2 |")
        r = row(parse(text), "tax-card-monthly-preview")
        self.assertEqual(r.oracle, "a | b")
        self.assertEqual(len(r.pages), 2)
        self.assertEqual(page_for(r, "ui"), "https://claude.ai/artifact/2")

    def test_row_without_trailing_pipe(self):
        lines = TEXT.splitlines()
        self.assertTrue(lines[8].endswith("|"))
        lines[8] = lines[8].rstrip("|").rstrip()
        self.assertEqual(parse("\n".join(lines) + "\n"), self.rows)

    def test_set_cells_preserves_rest(self):
        out = set_cells(TEXT, "journal", status="prepared")
        a, b = TEXT.splitlines(keepends=True), out.splitlines(keepends=True)
        self.assertEqual(len(a), len(b))
        diff = [i for i in range(len(a)) if a[i] != b[i]]
        self.assertEqual(diff, [10])
        self.assertEqual(row(parse(out), "journal").status, "prepared")
        out2 = set_cells(TEXT, "journal", oracle="x | y")
        self.assertIn("x \\| y", out2)
        self.assertEqual(row(parse(out2), "journal").oracle, "x | y")

    def test_set_cells_rejects_bad_status(self):
        with self.assertRaises(CatalogueError):
            set_cells(TEXT, "journal", status="done")

    def test_mark_run(self):
        out = parse(mark_run(TEXT, "tax-card-monthly-preview", "r-9"))
        r = row(out, "tax-card-monthly-preview")
        self.assertEqual((r.status, r.run), ("run", "r-9"))
        for fam in ("overrides-reset", "journal", "payroll-run"):
            with self.assertRaises(CatalogueError):
                mark_run(TEXT, fam, "r-9")

    def _tmp(self, text=TEXT):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        p = Path(d) / "catalogue.md"
        p.write_text(text, encoding="utf-8")
        return p

    def test_cli_next(self):
        code, out, _ = run_script("catalogue.py", self._tmp(), "next", "--layer", "ui")
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(data["page"], "https://claude.ai/artifact/bbb")
        self.assertEqual(data["family"], "tax-card-monthly-preview")

    def test_cli_next_none_exit_2(self):
        text = TEXT
        for r in self.rows:
            text = set_cells(text, r.family, status="signed")
        code, _, err = run_script("catalogue.py", self._tmp(text), "next")
        self.assertEqual(code, 2)
        self.assertIn("no prepared or run family", err)

    def test_cli_mark_run(self):
        p = self._tmp()
        code, _, _ = run_script("catalogue.py", p, "mark-run", "tax-card-monthly-preview", "r-9")
        self.assertEqual(code, 0)
        r = row(catalogue.load(p), "tax-card-monthly-preview")
        self.assertEqual((r.status, r.run), ("run", "r-9"))

    def test_cli_mark_run_keeps_line_endings(self):
        for eol in (b"\r\n", b"\n"):
            original = TEXT.replace("\n", eol.decode()).encode("utf-8")
            p = self._tmp()
            p.write_bytes(original)
            code, _, _ = run_script("catalogue.py", p, "mark-run", "tax-card-monthly-preview", "r-9")
            self.assertEqual(code, 0)
            a, b = original.split(eol), p.read_bytes().split(eol)
            self.assertEqual(len(a), len(b))
            self.assertEqual([i for i in range(len(a)) if a[i] != b[i]], [7])
            self.assertEqual(p.read_bytes().count(b"\r\n"), original.count(b"\r\n"))

    def test_next_layer_reads_layer_column(self):
        rows = parse(set_cells(TEXT, "journal", status="prepared", priority="P1"))
        self.assertEqual(next_row(rows).family, "journal")
        self.assertEqual(next_row(rows, layer="api").family, "tax-card-monthly-preview")
        self.assertEqual(next_row(rows, layer="ui").family, "journal")
        self.assertEqual(next_row(rows, ["year-rollover", "journal"], layer="api").family, "year-rollover")
        self.assertIsNone(next_row(rows, ["journal"], layer="api"))

    def test_cli_next_layer_skips_other_layer_rows(self):
        p = self._tmp(set_cells(TEXT, "journal", status="prepared", priority="P1"))
        code, out, err = run_script("catalogue.py", p, "next", "--layer", "api")
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertEqual(data["family"], "tax-card-monthly-preview")
        self.assertEqual(data["page"], "https://claude.ai/artifact/aaa")

    def test_cli_next_layer_sql_refused(self):
        code, out, err = run_script("catalogue.py", self._tmp(), "next", "--layer", "sql")
        self.assertEqual(code, 1)
        self.assertTrue(err.startswith("error: "), err)
        self.assertIn("api or ui", err)
        self.assertEqual(out, "")

    def test_cli_rows_and_error(self):
        p = self._tmp()
        code, out, _ = run_script("catalogue.py", p, "rows")
        self.assertEqual(code, 0)
        self.assertEqual(len(json.loads(out)), 5)
        code, _, err = run_script("catalogue.py", p, "mark-run", "journal", "r-1")
        self.assertEqual(code, 1)
        self.assertTrue(err.startswith("error: "))


if __name__ == "__main__":
    unittest.main()
