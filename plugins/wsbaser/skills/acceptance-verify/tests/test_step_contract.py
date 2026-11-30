"""step.py checks a ui step's requests against the contract schema."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from helpers import FIXTURES, run_script

CONTRACT = FIXTURES / "contract"
SCHEMA = CONTRACT / "schema" / "demo.json"
FE = CONTRACT / "fe"
WHERE_RE = r"^src/7c\.FrontEnd\.Infrastructure/Services/PayslipService\.cs:\d+$"


def wj(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(content), encoding="utf-8")


class StepContract(unittest.TestCase):
    def setUp(self):
        self.wd = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.wd, True)
        shutil.copy(FIXTURES / "three-layer" / "run-data.json", self.wd / "run-data.json")
        wj(self.wd / "results" / "run.json", {"id": "r-1", "finished": "2026-11-01T15:30:00Z"})

    def run_step(self, sid, *args):
        rc, out, err = run_script("step.py", self.wd, "r-1", sid, *args)
        p = self.wd / "results" / "steps" / f"{sid}.json"
        return rc, out, err, (json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None)

    def raw(self, fixture, sid="2.1"):
        dest = self.wd / "results" / "raw" / f"{sid}.json"
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(CONTRACT / "requests" / f"{fixture}.json", dest)

    def step(self, fixture, *args, schema=True, fe=True):
        self.raw(fixture)
        flags = (["--schema", SCHEMA] if schema else []) + (["--fe", FE] if fe else [])
        return self.run_step("2.1", *flags, *args)

    def test_valid_request_passes_and_is_marked_checked(self):
        rc, out, err, r = self.step("valid")
        self.assertEqual(rc, 0, err)
        self.assertEqual(r["status"], "pass")
        self.assertIs(r["contractChecked"], True)
        self.assertEqual(r["contract"]["checked"], 2)
        self.assertEqual(r["contract"]["violations"], [])
        self.assertEqual(r["contract"]["unmatched"], ["GET /api/lookups/companies"])
        self.assertNotIn("cause", r)
        self.assertIn("contract: 2 checked, 0 violations, 1 unmatched", out)

    def test_misspelled_field_fails_with_field_and_service(self):
        rc, out, err, r = self.step("misspelled-field")
        self.assertEqual(rc, 0, err)
        self.assertEqual(r["status"], "fail")
        self.assertEqual(r["cause"], "product")
        self.assertIs(r["contractChecked"], True)
        self.assertRegex(r["failure"]["where"], WHERE_RE)
        self.assertIn("grosPay", r["failure"]["diagnosis"])
        self.assertIn("grosPay", out)
        bad = [c for c in r["checks"] if c["ok"] is False]
        self.assertTrue(any(c["what"].startswith("Request contract: POST api/demo/payslips/{employeeId:int}/preview")
                            for c in bad), bad)
        self.assertTrue(any(c["what"] == "Gross on screen" and c["ok"] is True for c in r["checks"]))

    def test_enum_as_string_fails(self):
        rc, out, err, r = self.step("enum-as-string")
        self.assertEqual(rc, 0, err)
        self.assertEqual(r["status"], "fail")
        self.assertEqual(r["contract"]["violations"][0]["rule"], "enum-as-string")

    def test_missing_query_fails(self):
        rc, out, err, r = self.step("missing-query")
        self.assertEqual(rc, 0, err)
        self.assertEqual(r["status"], "fail")
        self.assertEqual(r["contract"]["violations"][0]["at"], "?period")

    def test_planted_field_rename_names_the_field(self):
        data = json.loads((CONTRACT / "requests" / "valid.json").read_text(encoding="utf-8"))
        self.assertIn('"hours"', data["calls"][0]["req"])
        data["calls"][0]["req"] = data["calls"][0]["req"].replace('"hours"', '"hoursWorked"')
        wj(self.wd / "results" / "raw" / "2.1.json", data)
        rc, out, err, r = self.run_step("2.1", "--schema", SCHEMA, "--fe", FE)
        self.assertEqual(rc, 0, err)
        self.assertEqual(r["status"], "fail")
        self.assertIn('unknown field "hoursWorked" in PreviewPayslipRequest', out)

    def test_known_cause_and_draft_where_are_kept(self):
        wj(self.wd / "results" / "drafts" / "2.1.json", {"cause": "known", "failure": {"where": "Handwritten.cs:1"}})
        rc, out, err, r = self.step("misspelled-field")
        self.assertEqual(rc, 0, err)
        self.assertEqual(r["status"], "fail")
        self.assertEqual(r["cause"], "known")
        self.assertEqual(r["failure"]["where"], "Handwritten.cs:1")
        self.assertIn("grosPay", r["failure"]["diagnosis"])

    def test_without_fe_where_says_how_to_locate(self):
        rc, out, err, r = self.step("misspelled-field", fe=False)
        self.assertEqual(rc, 0, err)
        self.assertEqual(r["failure"]["where"], "7c.FrontEnd.Infrastructure (pass --fe to locate the service)")

    def test_schema_from_workdir(self):
        (self.wd / "schema").mkdir()
        shutil.copy(SCHEMA, self.wd / "schema" / "demo.json")
        rc, out, err, r = self.step("valid", schema=False)
        self.assertEqual(rc, 0, err)
        self.assertIs(r["contractChecked"], True)
        self.assertEqual(r["contract"]["schema"], "demo.json")

    def test_no_schema_leaves_step_unchecked(self):
        rc, out, err, r = self.step("misspelled-field", schema=False)
        self.assertEqual(rc, 0, err)
        self.assertEqual(r["status"], "pass")
        self.assertNotIn("contractChecked", r)
        self.assertNotIn("contract", r)
        self.assertIn("needs: schema", out)

    def test_contract_violation_fails_every_ac_of_a_multi_ac_step(self):
        data = json.loads((self.wd / "run-data.json").read_text(encoding="utf-8"))
        step = next(s for s in data["steps"] if s["id"] == "2.1")
        step["ac"] = ["AC1", "AC2"]
        wj(self.wd / "run-data.json", data)
        raw = json.loads((CONTRACT / "requests" / "misspelled-field.json").read_text(encoding="utf-8"))
        raw["checks"] = [dict(raw["checks"][0], ac="AC1"), dict(raw["checks"][0], what="Net on screen", ac="AC2")]
        wj(self.wd / "results" / "raw" / "2.1.json", raw)
        rc, out, err, r = self.run_step("2.1", "--schema", SCHEMA, "--fe", FE)
        self.assertEqual(rc, 0, err)
        self.assertEqual(r["status"], "fail")
        self.assertEqual(r["acs"], {"AC1": "fail", "AC2": "fail"})
        self.assertEqual(r["method"], "asserted")
        keys = list(r)
        self.assertEqual(keys[keys.index("status"):keys.index("status") + 3], ["status", "method", "acs"])
        # Without a violation the per-AC verdicts are the checks' own.
        raw["calls"] = json.loads((CONTRACT / "requests" / "valid.json").read_text(encoding="utf-8"))["calls"]
        wj(self.wd / "results" / "raw" / "2.1.json", raw)
        rc, out, err, r = self.run_step("2.1", "--schema", SCHEMA, "--fe", FE)
        self.assertEqual(r["status"], "pass")
        self.assertEqual(r["acs"], {"AC1": "pass", "AC2": "pass"})

    def test_draft_cannot_claim_a_ui_step_checked(self):
        wj(self.wd / "results" / "drafts" / "2.1.json", {"contractChecked": True})
        rc, out, err, r = self.step("misspelled-field", schema=False)
        self.assertEqual(rc, 0, err)
        self.assertNotIn("contractChecked", r)
        self.assertIn("needs: schema", out)

    def test_cut_body_is_printed_as_not_checked(self):
        data = json.loads((CONTRACT / "requests" / "valid.json").read_text(encoding="utf-8"))
        body = json.loads(data["calls"][0]["req"])
        body["note"] = "pay note " * 22300  # words, not one long token: scrub's email pattern is slow on those
        data["calls"][0]["req"] = json.dumps(body, indent=2)[:200000]
        wj(self.wd / "results" / "raw" / "2.1.json", data)
        rc, out, err, r = self.run_step("2.1", "--schema", SCHEMA, "--fe", FE)
        self.assertEqual(rc, 0, err)
        self.assertEqual(r["status"], "pass")
        self.assertEqual(r["contract"]["uncheckedBodies"], ["POST /api/demo/payslips/42/preview"])
        self.assertIn("contract: body of POST /api/demo/payslips/42/preview cut at 200000 chars, not checked", out)

    def test_bad_schema_exits_with_error(self):
        bad = self.wd / "bad.json"
        bad.write_text('{"schemaVersion": 2}', encoding="utf-8")
        self.raw("valid")
        rc, out, err, r = self.run_step("2.1", "--schema", bad)
        self.assertNotEqual(rc, 0)
        self.assertIn("error: bad.json", err)
        self.assertIsNone(r)

    def test_api_step_is_not_checked(self):
        self.raw("misspelled-field", sid="1.1")
        rc, out, err, r = self.run_step("1.1", "--schema", SCHEMA)
        self.assertEqual(rc, 0, err)
        self.assertEqual(r["status"], "pass")
        self.assertNotIn("contract", r)
        self.assertNotIn("contractChecked", r)
        self.assertNotIn("contract:", out)

    def test_audit_grades_checked_ui_step_valid(self):
        rc, out, err, r = self.step("valid")
        self.assertEqual(rc, 0, err)
        rc, out, err = run_script("audit.py", self.wd)
        self.assertEqual(rc, 0, out + err)
        self.assertIn("2.1 [ui]:", out)
        self.assertNotIn("not-contract-checked", out)

    def test_finish_finding_carries_where(self):
        wj(self.wd / "results" / "drafts" / "2.1.json", {"summary": "The preview request misspells grossPay."})
        rc, out, err, r = self.step("misspelled-field")
        self.assertEqual(rc, 0, err)
        # A final build needs a root cause for every product failure; this one names no `where` of its own.
        wj(self.wd / "results" / "rca.json", [{"steps": ["2.1"], "rootCause": {
            "summary": "The FE request DTO misspells grossPay.", "confidence": "high", "proof": "contract check"}}])
        rc, out, err = run_script("finish.py", self.wd)
        self.assertEqual(rc, 0, out + err)
        found = json.loads((self.wd / "results" / "findings.json").read_text(encoding="utf-8"))
        self.assertEqual(len(found), 1, found)
        self.assertRegex(found[0]["where"], WHERE_RE)


if __name__ == "__main__":
    unittest.main()
