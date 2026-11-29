import copy
import pathlib
import re
import sys
import unittest
from decimal import Decimal

HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "scripts"))

from golden import (  # noqa: E402
    CASE_FIELDS, case_id, input_hash, is_result_path, parse_case_id, round_krona, validate_case,
)

CASE = {
    "id": "rsk-2026#600000-4-100",
    "source": "rsk",
    "sourceRef": "https://example.test/calc?laun=600000&pension=4",
    "retrievedAt": "2026-11-29",
    "rateYear": 2026,
    "kind": "single",
    "input": {"laun": 600000, "pension": 4, "creditUsed": 100},
    "expected": {"Totals.Tax": 113952, "Totals.NetPay": 462048, "Lines[code=100].Amount": 24000},
    "decisions": [],
}


class Golden(unittest.TestCase):
    def test_case_id_round_trip(self):
        self.assertEqual(case_id("rsk", 2026, "600000-4-100"), "rsk-2026#600000-4-100")
        self.assertEqual(parse_case_id("rsk-2026#600000-4-100"), ("rsk", 2026, "600000-4-100"))
        self.assertEqual(parse_case_id("rsk-601-2026#a"), ("rsk-601", 2026, "a"))
        for bad in ("rsk#a", "rsk-26x#a"):
            with self.assertRaises(ValueError):
                parse_case_id(bad)

    def test_result_paths(self):
        for p in ("Totals.Tax", "Lines[code=100].Amount"):
            self.assertTrue(is_result_path(p), p)
        for p in ("totals.tax", "Lines[100]", "Totals..Tax", ""):
            self.assertFalse(is_result_path(p), p)

    def test_round_krona_half_up(self):
        for v, want in ((Decimal("0.5"), 1), (Decimal("1.5"), 2), (Decimal("2.5"), 3),
                        (Decimal("-0.5"), -1), (Decimal("186443.49"), 186443), (7, 7)):
            self.assertEqual(round_krona(v), want)
        self.assertIsInstance(round_krona(Decimal("2.5")), int)

    def test_valid_case_has_no_errors(self):
        self.assertEqual(validate_case(CASE), [])
        self.assertEqual(tuple(CASE), tuple(f for f in CASE_FIELDS if f != "known"))
        with_known = dict(CASE, known="wsbaser:golden-tests: waiting on fix")
        self.assertEqual(validate_case(with_known), [])
        dec = dict(CASE, decisions=[
            {"note": "row note"},
            {"path": "Totals.Tax", "kept": {"source": "rsk", "caseId": "rsk-2026#a", "value": 1},
             "others": [{"source": "x", "caseId": "x-2026#a", "value": 2}], "reason": "r", "documented": True},
        ])
        self.assertEqual(validate_case(dec), [])

    def test_validate_case_reports_each_rule(self):
        def mutated(field, fn):
            c = copy.deepcopy(CASE)
            fn(c)
            errs = validate_case(c)
            self.assertTrue(errs, field)
            self.assertTrue(any(field in e for e in errs), (field, errs))
            self.assertTrue(all(e.startswith(c["id"] + ": ") for e in errs), errs)

        mutated("extra", lambda c: c.update(extra=1))
        mutated("decisions", lambda c: c.pop("decisions"))
        mutated("id", lambda c: c.update(id="nonsense"))
        mutated("source", lambda c: c.update(source="other"))
        mutated("rateYear", lambda c: c.update(rateYear=2025))
        mutated("sourceRef", lambda c: c.update(sourceRef=""))
        mutated("retrievedAt", lambda c: c.update(retrievedAt="2026-02-30"))
        mutated("retrievedAt", lambda c: c.update(retrievedAt="29-11-2026"))
        mutated("rateYear", lambda c: c.update(rateYear=True))
        mutated("rateYear", lambda c: c.update(rateYear=1999))
        mutated("kind", lambda c: c.update(kind="batch"))
        mutated("input", lambda c: c.update(input=[1]))
        mutated("expected", lambda c: c.update(expected={}))
        mutated("expected", lambda c: c.update(expected={"totals.tax": 1}))
        mutated("expected", lambda c: c.update(expected={"Totals.Tax": 1.5}))
        mutated("expected", lambda c: c.update(expected={"Totals.Tax": True}))
        mutated("known", lambda c: c.update(known=""))
        mutated("decisions", lambda c: c.update(decisions={"note": "x"}))
        mutated("decisions", lambda c: c.update(decisions=["x"]))

    def test_input_hash_stable(self):
        a = input_hash({"a": Decimal("1.0")})
        self.assertEqual(a, input_hash({"a": 1}))
        self.assertRegex(a, r"^[0-9a-f]{16}$")
        self.assertNotEqual(a, input_hash({"a": 2}))


    def test_trailing_newline_is_rejected(self):
        with self.assertRaises(ValueError):
            parse_case_id("rsk-2026#abc\n")
        self.assertFalse(is_result_path("Totals.Tax\n"))
        bad = copy.deepcopy(CASE)
        bad["source"], bad["id"] = "rsk\n", "rsk\n-2026#600000-4-100"
        self.assertTrue(validate_case(bad))
        bad = copy.deepcopy(CASE)
        bad["retrievedAt"] = "2026-11-29\n"
        self.assertTrue(any("retrievedAt" in e for e in validate_case(bad)))


if __name__ == "__main__":
    unittest.main()
