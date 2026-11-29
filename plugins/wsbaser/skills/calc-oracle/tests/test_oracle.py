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
from golden import validate_case  # noqa: E402
from oracle import find_pack, run  # noqa: E402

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
        return run(self.golden, TODAY, offline=kw.pop("offline", True), **kw)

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
