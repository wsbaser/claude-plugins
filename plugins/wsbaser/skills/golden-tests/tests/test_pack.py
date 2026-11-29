import copy
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))

import pack  # noqa: E402
from pack import PackError, load_pack  # noqa: E402

FIXTURE = HERE / "fixtures" / "pack" / "Golden"
A = "rsk-2026#600000-4-100"
B = "rsk-2026#300000-4-100"


class PackCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name) / "Golden"
        shutil.copytree(FIXTURE, self.dir)

    def cases(self):
        return json.loads((self.dir / "cases" / "rsk-2026.json").read_text())

    def put_cases(self, cs, name="rsk-2026.json"):
        (self.dir / "cases" / name).write_text(json.dumps(cs))

    def put_known(self, obj):
        (self.dir / "known.json").write_text(json.dumps(obj))

    def edit_oracle(self, old, new):
        p = self.dir / "oracle.yaml"
        t = p.read_text()
        self.assertIn(old, t)
        p.write_text(t.replace(old, new))

    def errors(self):
        with self.assertRaises(PackError) as cm:
            load_pack(self.dir)
        return cm.exception.errors

    def assertErr(self, errs, *parts):
        self.assertTrue(any(all(p in e for p in parts) for e in errs), (parts, errs))


class LoadTests(PackCase):
    def test_loads_fixture(self):
        p = load_pack(self.dir)
        self.assertEqual([c["id"] for c in p.cases], [B, A])
        self.assertEqual(p.known, {B: {"Totals.Tax": 61990}})
        self.assertEqual(p.skipped_sequences, [])
        self.assertEqual(p.oracle["module"], "payroll")

    def test_fixture_cases_pass_validate_case(self):
        sys.path.insert(0, str(Path(pack.__file__).resolve().parents[2] / "calc-oracle" / "scripts"))
        import golden
        for c in self.cases():
            self.assertEqual(golden.validate_case(c), [])

    def test_no_known_json_is_empty(self):
        cs = self.cases()
        del cs[1]["known"]
        self.put_cases(cs)
        (self.dir / "known.json").unlink()
        self.assertEqual(load_pack(self.dir).known, {})

    def test_sequence_cases_are_skipped_and_listed(self):
        cs = self.cases()
        s = copy.deepcopy(cs[0])
        s["id"] = "rsk-2026#seq-1"
        s["kind"] = "sequence"
        self.put_cases(cs + [s])
        p = load_pack(self.dir)
        self.assertEqual(p.skipped_sequences, ["rsk-2026#seq-1"])
        self.assertEqual(len(p.cases), 2)


class KnownTests(PackCase):
    def test_known_without_recorded_value_refused(self):
        (self.dir / "known.json").unlink()
        self.assertErr(self.errors(), B, "known.json")

    def test_known_json_entry_for_unknown_or_unmarked_case_refused(self):
        self.put_known({B: {"Totals.Tax": 61990}, A: {"Totals.Tax": 1},
                        "rsk-2026#999-1-1": {"Totals.Tax": 1}})
        errs = self.errors()
        self.assertErr(errs, A, "not marked known")
        self.assertErr(errs, "rsk-2026#999-1-1", "no such case")

    def test_recorded_value_equal_to_expected_refused(self):
        self.put_known({B: {"Totals.Tax": 62000}})
        self.assertErr(self.errors(), B, "equals the expected")

    def test_recorded_path_not_in_expected_refused(self):
        self.put_known({B: {"Totals.Other": 5}})
        self.assertErr(self.errors(), B, "not in expected")

    def test_recorded_value_must_be_int(self):
        self.put_known({B: {"Totals.Tax": True}})
        self.assertErr(self.errors(), B, "must be an int")


class InvalidTests(PackCase):
    def test_duplicate_case_id_across_files_refused(self):
        cs = self.cases()
        self.put_cases([cs[0]], "other.json")
        self.assertErr(self.errors(), "duplicate case id", A)

    def test_invalid_case_refused_with_its_id(self):
        cs = self.cases()
        cs[0]["expected"]["Totals.Tax"] = "x"
        self.put_cases(cs)
        self.assertErr(self.errors(), A, "must be an int")

    def test_invalid_oracle_refused(self):
        self.edit_oracle("tieBreaker: rsk-601", "tieBreaker: nope")
        self.assertErr(self.errors(), "oracle.yaml:", "tieBreaker")

    def test_no_cases_dir_or_empty_refused(self):
        shutil.rmtree(self.dir / "cases")
        self.assertErr(self.errors(), "no cases")
        (self.dir / "cases").mkdir()
        self.assertErr(self.errors(), "no cases")
        self.put_cases([])
        self.assertErr(self.errors(), "no cases")

    def test_case_file_must_hold_list(self):
        self.put_cases({"a": 1})
        self.assertErr(self.errors(), "rsk-2026.json", "list")

    def test_path_with_pipe_refused(self):
        cs = self.cases()
        cs[0]["expected"]["Lines[code=1|2].Amount"] = 5
        self.put_cases(cs)
        self.assertErr(self.errors(), A, "'|'")

    def test_hostile_identifiers_refused(self):
        bad = 'X; System.IO.File.Delete("a")'
        self.edit_oracle("method: Calculate", f"method: '{bad}'")
        self.edit_oracle("type: _7C.Payroll.Calculation.PayrollCalculator",
                         f"type: '{bad}'")
        self.edit_oracle("inputType: _7C.Payroll.Calculation.PayrollCalculationInput",
                         f"inputType: '{bad}'")
        errs = self.errors()
        self.assertErr(errs, "pureCore.type")
        self.assertErr(errs, "pureCore.method")
        self.assertErr(errs, "inputType")

    def test_all_errors_reported_together(self):
        self.edit_oracle("tieBreaker: rsk-601", "tieBreaker: nope")
        cs = self.cases()
        cs[0]["expected"]["Totals.Tax"] = "x"
        self.put_cases(cs)
        self.put_known({B: {"Totals.Tax": 62000}})
        errs = self.errors()
        self.assertErr(errs, "oracle.yaml:")
        self.assertErr(errs, A)
        self.assertErr(errs, "equals the expected")
        self.assertGreaterEqual(len(errs), 3)


if __name__ == "__main__":
    unittest.main()
