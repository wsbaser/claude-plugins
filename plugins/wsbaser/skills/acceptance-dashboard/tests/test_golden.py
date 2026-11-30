import json
import tempfile
import unittest
from pathlib import Path

import helpers
from helpers import FIXTURES, run_script
import golden

TRX = FIXTURES / "golden" / "results.trx"
GOLDEN = FIXTURES / "golden" / "Golden"


class GoldenTests(unittest.TestCase):
    def test_trx_counts(self):
        r = golden.load(trx=TRX)
        self.assertEqual((r["agree"], r["failing"], r["known"], r["total"]), (8, 1, 2, 11))
        self.assertAlmostEqual(r["rate"], 8 / 11)
        self.assertTrue(r["available"])
        self.assertFalse(any("none" in c["id"] for c in r["cases"]))

    def test_no_inputs_is_not_available(self):
        r = golden.load()
        self.assertFalse(r["available"])
        self.assertIsNone(r["rate"])
        self.assertEqual(r["total"], 0)

    def test_sentinel_only_trx(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "r.trx"
            p.write_text('<TestRun xmlns="x"><Results><UnitTestResult testName="&lt;none&gt;" '
                         'outcome="Passed"/></Results></TestRun>', encoding="utf-8")
            r = golden.load(trx=p)
        self.assertIsNone(r["rate"])
        self.assertTrue(r["available"])
        self.assertEqual(r["total"], 0)

    def test_findings_md_parsed(self):
        f = golden.parse_findings(GOLDEN / "findings.md")
        self.assertEqual(len(f), 2)
        self.assertTrue(all(x["id"].startswith("F-") for x in f))
        self.assertTrue(all(x["severity"] == "wrong money" for x in f))
        self.assertEqual([x["status"] for x in f], ["open", "known"])
        self.assertEqual((f[0]["expected"], f[0]["actual"]), (61990, 62490))
        self.assertIsInstance(f[0]["expected"], int)

    def test_load_golden_dir(self):
        r = golden.load(golden_dir=GOLDEN)
        self.assertEqual(len(r["findings"]), 2)
        self.assertTrue(r["available"])

    def test_bad_severity_and_bad_xml_raise(self):
        with tempfile.TemporaryDirectory() as d:
            md = Path(d) / "findings.md"
            md.write_text((GOLDEN / "findings.md").read_text().replace("wrong money", "urgent", 1))
            with self.assertRaises(golden.GoldenError):
                golden.parse_findings(md)
            bad = Path(d) / "b.trx"
            bad.write_text("<not xml")
            with self.assertRaises(golden.GoldenError):
                golden.parse_trx(bad)

    def test_cli_json_and_error_exit(self):
        rc, out, _ = run_script("golden.py", "--trx", TRX, "--golden", GOLDEN)
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(out)["agree"], 8)
        rc, _, err = run_script("golden.py", "--trx", FIXTURES / "nope.trx")
        self.assertEqual(rc, 2)
        self.assertTrue(err.startswith("error:"))


if __name__ == "__main__":
    unittest.main()
