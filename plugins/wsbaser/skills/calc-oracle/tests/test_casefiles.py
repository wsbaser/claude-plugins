import os
import pathlib
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "scripts"))

import jsonio  # noqa: E402
from casefiles import write_case_files  # noqa: E402


def case(source, key, year=2026, **extra):
    c = {"id": f"{source}-{year}#{key}", "source": source, "sourceRef": "ref",
         "retrievedAt": "2026-11-29", "rateYear": year, "kind": "single",
         "input": {"laun": 1}, "expected": {"Totals.Tax": 5, "Totals.NetPay": 1},
         "decisions": []}
    c.update(extra)
    return c


class CaseFilesTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.golden = pathlib.Path(self._tmp.name)
        (self.golden / "cases").mkdir()

    def path(self, name):
        return self.golden / "cases" / name

    def test_writes_one_sorted_file_per_source_year(self):
        b, a = case("rsk", "b"), case("rsk", "a")
        b["expected"] = {"Totals.Tax": 5, "EmployerCosts.Total": 2}
        r = write_case_files(self.golden, [b, a, case("rsk", "z", 2027)], {"rsk"})
        p = self.path("rsk-2026.json")
        self.assertEqual(sorted(x.name for x in r.written), ["rsk-2026.json", "rsk-2027.json"])
        self.assertIsInstance(jsonio.load_file(p), list)
        b["expected"] = {"EmployerCosts.Total": 2, "Totals.Tax": 5}
        a["expected"] = {"Totals.NetPay": 1, "Totals.Tax": 5}
        self.assertEqual(p.read_text(encoding="utf-8"), jsonio.dumps([a, b]))

    def test_known_is_preserved_by_id(self):
        old = case("rsk", "600000-4-100", known="F-3")
        jsonio.write_file(self.path("rsk-2026.json"), [old])
        new = case("rsk", "600000-4-100")
        new["decisions"] = [{"note": "n"}]
        write_case_files(self.golden, [new], {"rsk"})
        got = jsonio.load_file(self.path("rsk-2026.json"))[0]
        self.assertEqual(got["known"], "F-3")
        keys = list(got)
        self.assertLess(keys.index("known"), keys.index("decisions"))

    def test_source_with_errors_keeps_its_old_files(self):
        jsonio.write_file(self.path("rsk-2026.json"), [case("rsk", "a", known="F-1")])
        p = self.path("rsk-2026.json")
        os.utime(p, (1_000_000, 1_000_000))
        before, mtime = p.read_bytes(), p.stat().st_mtime_ns
        r = write_case_files(self.golden, [case("efling", "a")], {"efling"})
        self.assertEqual(p.read_bytes(), before)
        self.assertEqual(p.stat().st_mtime_ns, mtime)
        self.assertEqual(r.deleted, [])

    def test_prefix_source_does_not_touch_longer_source_files(self):
        jsonio.write_file(self.path("rsk-601-2026.json"), [case("rsk-601", "a")])
        r = write_case_files(self.golden, [case("rsk", "a")], {"rsk"})
        self.assertTrue(self.path("rsk-601-2026.json").exists())
        self.assertEqual(r.deleted, [])

    def test_dropped_known_case_is_reported(self):
        jsonio.write_file(self.path("rsk-2026.json"),
                          [case("rsk", "a", known="F-9"), case("rsk", "b")])
        jsonio.write_file(self.path("rsk-2025.json"), [case("rsk", "c", 2025, known="F-8")])
        r = write_case_files(self.golden, [case("rsk", "b")], {"rsk"})
        self.assertEqual(sorted(r.removed_known),
                         [("rsk-2025#c", "F-8"), ("rsk-2026#a", "F-9")])
        self.assertEqual([p.name for p in r.deleted], ["rsk-2025.json"])
        self.assertFalse(self.path("rsk-2025.json").exists())

    def test_invalid_case_is_not_written(self):
        bad = case("rsk", "bad")
        bad["expected"] = {"Totals.Tax": 1.5}
        r = write_case_files(self.golden, [bad, case("rsk", "ok")], {"rsk"})
        ids = [c["id"] for c in jsonio.load_file(self.path("rsk-2026.json"))]
        self.assertEqual(ids, ["rsk-2026#ok"])
        self.assertEqual(len(r.invalid), 1)
        self.assertIn("rsk-2026#bad", r.invalid[0])

    def test_identical_bytes_are_not_rewritten(self):
        cases = [case("rsk", "a")]
        write_case_files(self.golden, cases, {"rsk"})
        p = self.path("rsk-2026.json")
        os.utime(p, (1_000_000, 1_000_000))
        r = write_case_files(self.golden, cases, {"rsk"})
        self.assertEqual(p.stat().st_mtime_ns, 1_000_000 * 10**9)
        self.assertEqual(r.written, [])
        self.assertEqual(r.unchanged, [p])


if __name__ == "__main__":
    unittest.main()
