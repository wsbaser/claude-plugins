import json
import shutil
import tempfile
import unittest
from pathlib import Path

from helpers import FIXTURES, run_script
import catalogue
import coverage


class CoverageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.tree = self.tmp / "tree"
        shutil.copytree(FIXTURES / "tree", self.tree)
        self.be, self.fe = self.tree / "be", self.tree / "fe"
        self.cat = self.tmp / "catalogue.md"
        shutil.copy(FIXTURES / "catalogue.md", self.cat)

    def run_cli(self, *extra, be=None, module="payroll"):
        return run_script("coverage.py", module, be or self.be, self.fe, self.cat, *extra)

    def edit_cat(self, old, new):
        text = self.cat.read_text(encoding="utf-8")
        self.assertIn(old, text)
        self.cat.write_text(text.replace(old, new), encoding="utf-8")

    def test_scan_finds_all_categories(self):
        got = coverage.scan(coverage.LAYOUTS["payroll"], self.be, self.fe)
        self.assertEqual(got, {
            "endpoints": ["GetPreviewEndpoint", "ResetOverrideEndpoint", "SaveOverrideEndpoint"],
            "validators": ["PAYROLL_SHARE_RANGE", "PAYROLL_TAX_CARD_INVALID"],
            "warnings": ["CreditUnused", "PartMonth"],
            "pages": ["EmployeePage", "PreviewPage"],
            "dialogs": ["OverrideDialog"],
        })

    def test_cli_reports_exactly_the_missing_endpoint(self):
        rc, out, err = self.run_cli()
        self.assertEqual(rc, 1, err)
        self.assertIn("MISSING endpoints: ResetOverrideEndpoint", out)
        self.assertIn("coverage: 1 missing", out)
        self.assertEqual(out.count("MISSING"), 1)

    def test_cli_complete_after_naming_it(self):
        text = catalogue.upsert(self.cat.read_text(encoding="utf-8"),
                                [{"family": "override", "layer": "api, ui", "priority": "P2",
                                  "covers": ["ResetOverrideEndpoint"]}])
        self.cat.write_text(text, encoding="utf-8")
        rc, out, err = self.run_cli()
        self.assertEqual((rc, err), (0, ""))
        self.assertTrue(out.startswith("coverage: complete"), out)

    def name_endpoint(self, *more):
        text = catalogue.upsert(self.cat.read_text(encoding="utf-8"),
                                [{"family": "override", "layer": "api, ui", "priority": "P2",
                                  "covers": ["ResetOverrideEndpoint", *more]}])
        self.cat.write_text(text, encoding="utf-8")

    def write_rules(self, rows):
        head = "| Id | Area | Rule | Source | Code | Decision | Verified by |\n|---|---|---|---|---|---|---|\n"
        (self.tmp / "rules.md").write_text("# rules\n\n" + head + rows, encoding="utf-8")

    def test_l3_and_l4_rules_must_be_named(self):
        self.write_rules("| BR-1 | a | r | S1 | agrees | standard | L2 X |\n"
                         "| BR-2 | a | r | S1 | differs | standard | L1 w, L3 rows |\n"
                         "| BR-3 | a | r | S1 | missing | standard | L4 warning shown |\n")
        self.name_endpoint("BR-2")
        rc, out, err = self.run_cli()
        self.assertEqual(rc, 1, err)
        self.assertEqual(out.count("MISSING"), 1, out)
        self.assertIn("MISSING rules: BR-3", out)
        self.name_endpoint("BR-3")
        rc, out, err = self.run_cli()
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("rules 2", out)

    def test_bad_rules_file_is_exit_2(self):
        (self.tmp / "rules.md").write_text("# rules\n\nno table\n", encoding="utf-8")
        rc, out, err = self.run_cli()
        self.assertEqual(rc, 2)
        self.assertIn("rules.md", err)
        self.assertNotIn("Traceback", err)

    def test_each_category_miss_is_reported(self):
        cases = [("validators", "PAYROLL_SHARE_RANGE"), ("warnings", "PartMonth"),
                 ("pages", "EmployeePage"), ("dialogs", "OverrideDialog")]
        original = self.cat.read_text(encoding="utf-8")
        for category, name in cases:
            with self.subTest(category):
                self.cat.write_text(original.replace(name, "Other"), encoding="utf-8")
                rc, out, _ = self.run_cli()
                self.assertEqual(rc, 1)
                self.assertIn(f"MISSING {category}: {name}", out)
                self.assertEqual(out.count("MISSING"), 2)  # plus the endpoint

    def test_whole_word_only(self):
        self.edit_cat("SaveOverrideEndpoint", "ResetOverrideEndpointV2")
        rc, out, _ = self.run_cli()
        self.assertEqual(rc, 1)
        self.assertIn("MISSING endpoints: ResetOverrideEndpoint\n", out)
        self.assertIn("MISSING endpoints: SaveOverrideEndpoint\n", out)

    def test_missing_dir_is_error(self):
        empty = self.tmp / "empty"
        empty.mkdir()
        rc, out, err = self.run_cli(be=empty)
        self.assertEqual(rc, 2)
        self.assertTrue(err.startswith("error:"), err)
        self.assertIn("Payroll Module", err)
        self.assertNotIn("complete", out)

    def test_zero_items_is_error(self):
        layout = json.loads(json.dumps(coverage.LAYOUTS["payroll"]))
        layout["endpoints"]["glob"] = "**/*.nothing"
        lf = self.tmp / "layout.json"
        lf.write_text(json.dumps(layout), encoding="utf-8")
        rc, out, err = self.run_cli("--layout", lf)
        self.assertEqual(rc, 2)
        self.assertIn("endpoints", err)
        self.assertNotIn("complete", out)

    def test_unknown_coverage_family_is_error(self):
        with self.cat.open("a", encoding="utf-8") as f:
            f.write("- `no-such-family`: X\n")
        rc, _, err = self.run_cli()
        self.assertEqual(rc, 2)
        self.assertIn("no-such-family", err)

    def test_unknown_module_without_layout(self):
        rc, _, err = self.run_cli(module="inventory")
        self.assertEqual(rc, 2)
        self.assertIn("no built-in layout", err)
        lf = self.tmp / "layout.json"
        lf.write_text(json.dumps(coverage.LAYOUTS["payroll"]), encoding="utf-8")
        rc, out, _ = self.run_cli("--layout", lf, module="inventory")
        self.assertEqual(rc, 1)
        self.assertIn("MISSING endpoints: ResetOverrideEndpoint", out)

    def test_malformed_layouts_are_errors(self):
        good = coverage.LAYOUTS["payroll"]
        def with_(**kw):
            lay = json.loads(json.dumps(good))
            lay["endpoints"].update(kw)
            return lay
        cases = {
            "not-json": "{nope",
            "list": [],
            "no-repo": {"endpoints": {"dirs": ["x"], "glob": "*"}},
            "bad-repo": with_(repo="xx"),
            "no-dirs": {"endpoints": {"repo": "be", "glob": "*"}},
            "no-glob": {"endpoints": {"repo": "be", "dirs": ["x"]}},
            "bad-regex": with_(pattern="("),
            "no-group": with_(pattern="class"),
            "optional-group-never-matches": with_(pattern=r"zzz(\w+)?"),
            "absolute-glob": with_(glob="/abs/*.cs"),
            "dotdot-glob": with_(glob="../*.cs"),
            "absolute-dir": with_(dirs=["/etc"]),
            "dotdot-dir": with_(dirs=["../x"]),
            "spec-not-object": {"endpoints": 3},
        }
        for label, content in cases.items():
            with self.subTest(label):
                lf = self.tmp / "layout.json"
                lf.write_text(content if isinstance(content, str) else json.dumps(content),
                              encoding="utf-8")
                rc, out, err = self.run_cli("--layout", lf)
                self.assertEqual(rc, 2, err)
                self.assertTrue(err.startswith("error:"), err)
                self.assertNotIn("Traceback", err)

    def test_optional_group_does_not_crash(self):
        layout = json.loads(json.dumps(coverage.LAYOUTS["payroll"]))
        layout["endpoints"]["pattern"] = r"(\w+)?"
        lf = self.tmp / "layout.json"
        lf.write_text(json.dumps(layout), encoding="utf-8")
        rc, _, err = self.run_cli("--layout", lf)
        self.assertIn(rc, (0, 1))
        self.assertNotIn("Traceback", err)

    def test_name_only_in_table_row_counts(self):
        text = catalogue.upsert(self.cat.read_text(encoding="utf-8"),
                                [{"family": "reset", "layer": "api", "priority": "P4",
                                  "pages": "ResetOverrideEndpoint"}])
        self.cat.write_text(text, encoding="utf-8")
        rc, out, err = self.run_cli()
        self.assertEqual(rc, 0, out + err)


if __name__ == "__main__":
    unittest.main()
