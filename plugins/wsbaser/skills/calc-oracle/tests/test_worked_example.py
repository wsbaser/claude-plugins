import copy
import pathlib
import sys
import unittest

HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "scripts"))

import http_calculator  # noqa: E402
import miniyaml  # noqa: E402
from golden import input_hash  # noqa: E402
from worked_example import drive  # noqa: E402

PACK = HERE / "fixtures" / "pack" / "Golden"


def source(id):
    oracle = miniyaml.load_file(PACK / "oracle.yaml")
    return copy.deepcopy(next(s for s in oracle["sources"] if s["id"] == id))


def no_fetch(*a, **k):
    raise AssertionError("no request expected")


class WorkedExampleTests(unittest.TestCase):
    def test_pack_rows_become_cases(self):
        result = drive(source("rsk-601"), PACK)
        self.assertEqual(result.errors, [])
        self.assertEqual((result.fetched, result.cached), (0, 0))
        self.assertEqual([c["id"] for c in result.cases],
                         ["rsk-601-2026#600000-4-100", "rsk-601-2026#300000-4-100"])
        first = result.cases[0]
        self.assertEqual(first["expected"], {"Totals.Tax": 113952, "Totals.NetPay": 462048})
        self.assertEqual(first["retrievedAt"], "2026-11-29")
        self.assertEqual(first["kind"], "single")
        self.assertEqual(first["source"], "rsk-601")
        http = http_calculator.drive(source("rsk"), PACK, "2026-12-01", fetch=no_fetch)
        self.assertEqual(http.errors, [])
        self.assertEqual(input_hash(first["input"]), input_hash(http.cases[0]["input"]))

    def test_row_notes_go_to_decisions(self):
        src = source("rsk-601")
        src["notes"] = ["source note"]
        src["rows"][0]["notes"] = ["row note"]
        result = drive(src, PACK)
        self.assertEqual(result.cases[0]["decisions"], [{"note": "source note"}, {"note": "row note"}])
        self.assertEqual(result.cases[1]["decisions"], [{"note": "source note"}])

    def test_row_with_unknown_var_is_an_error_not_a_crash(self):
        src = source("rsk-601")
        del src["rows"][0]["vars"]["laun"]
        result = drive(src, PACK)
        self.assertEqual([c["id"] for c in result.cases], ["rsk-601-2026#300000-4-100"])
        self.assertEqual(len(result.errors), 1)
        self.assertIn("600000-4-100", result.errors[0])


if __name__ == "__main__":
    unittest.main()
