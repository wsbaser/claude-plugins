import contextlib
import io
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "scripts"))

import jsonio  # noqa: E402
from golden import CASE_FIELDS, validate_case  # noqa: E402
from miniyaml import load_file  # noqa: E402
import oracle  # noqa: E402
from oracle import find_pack, main, run  # noqa: E402

PACK = HERE / "fixtures" / "pack"
TODAY = "2026-12-01"


def no_fetch(url, form, timeout=30):
    raise AssertionError("network used")


class OracleRunTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = pathlib.Path(self._tmp.name)
        shutil.copytree(PACK, self.root / "pack")
        self.golden = self.root / "pack" / "Golden"

    def run_it(self, **kw):
        kw.setdefault("fetch", no_fetch)
        kw.setdefault("sleep", lambda s: None)
        today = kw.pop("today", TODAY)
        with contextlib.redirect_stdout(io.StringIO()):
            return run(self.golden, today, offline=kw.pop("offline", True), **kw)

    def snapshot(self):
        return {p.name: p.read_bytes() for p in (self.golden / "cases").glob("*.json")}

    def test_end_to_end_offline_on_pack(self):
        self.assertEqual(self.run_it(), 0)
        for name in ("rsk-2026.json", "rsk-601-2026.json"):
            cases = jsonio.load_file(self.golden / "cases" / name)
            self.assertTrue(cases)
            for c in cases:
                self.assertEqual(validate_case(c), [])
        report = (self.golden / "reconciliation.md").read_text(encoding="utf-8")
        self.assertRegex(report, r"efling \| workbook \| skipped: not implemented")

    def test_second_run_fetches_nothing_and_changes_no_case_file(self):
        self.assertEqual(self.run_it(), 0)
        first = self.snapshot()
        report1 = (self.golden / "reconciliation.md").read_bytes()
        self.assertEqual(self.run_it(offline=False), 0)
        self.assertEqual(self.snapshot(), first)
        self.assertEqual((self.golden / "reconciliation.md").read_bytes(), report1)

    def test_failed_source_returns_1_and_keeps_files(self):
        self.assertEqual(self.run_it(), 0)
        before = self.snapshot()
        shutil.rmtree(self.golden / "fixtures")
        self.assertEqual(self.run_it(), 1)
        self.assertEqual(self.snapshot(), before)

    def test_sources_option_keeps_other_files(self):
        self.assertEqual(self.run_it(), 0)
        before = self.snapshot()
        self.assertEqual(self.run_it(only={"rsk-601"}), 0)
        self.assertEqual(self.snapshot(), before)
        report = (self.golden / "reconciliation.md").read_text(encoding="utf-8")
        self.assertIn("rsk | http-calculator | skipped", report)

    def test_unsupported_http_variant_is_skipped_not_driven(self):
        p = self.golden / "oracle.yaml"
        p.write_text(p.read_text(encoding="utf-8").replace(
            "encoding: form-urlencoded", "encoding: multipart"), encoding="utf-8")
        self.assertEqual(self.run_it(fetch=no_fetch), 0)
        self.assertFalse((self.golden / "cases" / "rsk-2026.json").exists())

    def report_section(self, heading):
        text = (self.golden / "reconciliation.md").read_text(encoding="utf-8")
        return text.split(f"## {heading}\n")[1].split("\n## ")[0]

    def seed_disagreement(self):
        """The tie-breaker's 600000 row says 113953; the cached calculator result says 113952."""
        p = self.golden / "oracle.yaml"
        text = p.read_text(encoding="utf-8")
        self.assertEqual(text.count("Totals.Tax: 113952"), 1)
        p.write_text(text.replace("Totals.Tax: 113952", "Totals.Tax: 113953"), encoding="utf-8")

    def seed_known(self, name, marker):
        p = self.golden / "cases" / name
        cases = jsonio.load_file(p)
        cases[0] = {k: (marker if k == "known" else cases[0][k])
                    for k in CASE_FIELDS if k in cases[0] or k == "known"}
        jsonio.write_file(p, cases)

    def test_partial_run_of_tie_breaker_keeps_decisions_and_known(self):
        self.seed_disagreement()
        self.assertEqual(self.run_it(), 0)
        rsk = jsonio.load_file(self.golden / "cases" / "rsk-2026.json")[0]
        self.assertEqual(rsk["expected"]["Totals.Tax"], 113953)
        self.assertEqual(rsk["decisions"][0]["others"],
                         [{"source": "rsk", "caseId": rsk["id"], "value": 113952}])
        self.seed_known("rsk-2026.json", "F-1")
        self.seed_known("rsk-601-2026.json", "F-2")
        before = self.snapshot()
        decisions = self.report_section("Decisions")
        self.assertIn("rsk=113952", decisions)
        self.assertEqual(self.run_it(only={"rsk-601"}), 0)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.report_section("Decisions"), decisions)
        self.assertEqual(self.run_it(), 0)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.report_section("Decisions"), decisions)

    def test_report_has_an_empty_input_collisions_section(self):
        self.assertEqual(self.run_it(), 0)
        self.assertEqual(self.report_section("Input collisions").strip(), "None.")

    def drive_rsk(self, mutate):
        src = next(s for s in load_file(self.golden / "oracle.yaml")["sources"] if s["id"] == "rsk")
        mutate(src)
        location = next((self.golden / "fixtures" / "rsk").glob("*.json"))
        loc = jsonio.load_file(location)["location"]
        return oracle._drive(src, self.golden, TODAY, lambda url, form, timeout=30: (302, loc),
                             False, lambda s: None)

    def test_duplicate_case_id_in_a_source_fails_it(self):
        def two_cards_one_key(src):
            src["grid"]["card"] = [100, 50]
            src["key"] = "{{laun}}-{{pension}}"
        r = self.drive_rsk(two_cards_one_key)
        self.assertEqual(r.status, "failed")
        self.assertTrue(any("duplicate case id rsk-2026#600000-4" in e for e in r.errors), r.errors)

    def test_source_with_no_var_rows_fails(self):
        def empty(src):
            src["grid"] = {}
        r = self.drive_rsk(empty)
        self.assertEqual(r.status, "failed")
        self.assertTrue(any("no var rows" in e for e in r.errors), r.errors)

    def test_invalid_today_is_rejected_and_caches_nothing(self):
        shutil.rmtree(self.golden / "fixtures")
        def fetch(url, form, timeout=30):
            raise AssertionError("network used")
        self.assertEqual(self.run_it(today="2026-02-30", offline=False, fetch=fetch), 2)
        self.assertFalse((self.golden / "fixtures").exists())
        err = io.StringIO()
        with contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as cm:
            main([str(self.golden), "--offline", "--today", "2026-02-30"])
        self.assertEqual(cm.exception.code, 2)
        self.assertIn("--today", err.getvalue())

    def test_bad_oracle_returns_2(self):
        (self.golden / "oracle.yaml").write_text("module: x\nsources: [\n", encoding="utf-8")
        self.assertEqual(self.run_it(), 2)
        (self.golden / "oracle.yaml").write_text("module: x\n", encoding="utf-8")
        self.assertEqual(self.run_it(), 2)


def make_pack(root, rel, module):
    d = root / rel / "Golden"
    d.mkdir(parents=True)
    (d / "oracle.yaml").write_text(f"module: {module}\n", encoding="utf-8")
    return d


class FindPackTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = pathlib.Path(self._tmp.name)

    def test_find_pack(self):
        a = make_pack(self.root, "A/X.Tests", "payroll")
        make_pack(self.root, "B/Y.Tests", "inventory")
        make_pack(self.root, "node_modules/Z.Tests", "payroll")
        self.assertEqual(find_pack(self.root, "PAYROLL"), a)
        with self.assertRaises(LookupError) as cm:
            find_pack(self.root, "nope")
        self.assertIn("inventory", str(cm.exception))
        make_pack(self.root, "C/W.Tests", "payroll")
        with self.assertRaises(LookupError):
            find_pack(self.root, "payroll")

    def test_find_pack_reads_a_bom_and_lists_unreadable_oracles(self):
        a = make_pack(self.root, "A/X.Tests", "payroll")
        (a / "oracle.yaml").write_bytes(b"\xef\xbb\xbfmodule: payroll\n")
        self.assertEqual(find_pack(self.root, "payroll"), a)
        broken = make_pack(self.root, "B/Y.Tests", "x")
        (broken / "oracle.yaml").write_text("module: x\nsources: [\n", encoding="utf-8")
        nomod = make_pack(self.root, "C/Z.Tests", "x")
        (nomod / "oracle.yaml").write_text("title: no module\n", encoding="utf-8")
        with self.assertRaises(LookupError) as cm:
            find_pack(self.root, "inventory")
        msg = str(cm.exception)
        self.assertIn("payroll", msg)
        self.assertIn("unreadable", msg)
        self.assertIn(str(broken / "oracle.yaml"), msg)
        self.assertIn(str(nomod / "oracle.yaml"), msg)

    def test_cli_module_flag(self):
        shutil.copytree(PACK, self.root / "Thing.Tests")
        env = dict(os.environ)
        script = HERE.parent / "scripts" / "oracle.py"
        r = subprocess.run([sys.executable, str(script), "--module", "payroll", "--root",
                            str(self.root), "--offline", "--today", TODAY],
                           capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("rsk: driven, 1 cases, 0 fetched, 1 cached, 0 errors", r.stdout)

    def test_cli_find_prints_pack_and_drives_nothing(self):
        shutil.copytree(PACK, self.root / "Thing.Tests")
        golden = self.root / "Thing.Tests" / "Golden"
        before = sorted(str(p) for p in golden.rglob("*"))
        script = HERE.parent / "scripts" / "oracle.py"
        r = subprocess.run([sys.executable, str(script), "--module", "payroll", "--root",
                            str(self.root), "--find"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(pathlib.Path(r.stdout.strip()), golden)
        self.assertEqual(sorted(str(p) for p in golden.rglob("*")), before)
        self.assertFalse((golden / "reconciliation.md").exists())
        r = subprocess.run([sys.executable, str(script), "--module", "nope", "--root",
                            str(self.root), "--find"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        self.assertIn("payroll", r.stdout)


if __name__ == "__main__":
    unittest.main()
