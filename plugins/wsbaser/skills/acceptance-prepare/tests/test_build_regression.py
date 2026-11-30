import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import helpers


class BuildRegression(unittest.TestCase):
    def test_ticket_good_builds(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out = helpers.run_build("ticket-good", tmp)
            self.assertEqual(code, 0, out)
            self.assertIn("built ", out)
            self.assertTrue((Path(tmp) / "out.html").is_file())

    def test_credential_in_run_data_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out = helpers.run_build("credential-in-run-data", tmp)
            self.assertEqual(code, 1, out)
            self.assertIn("error: looks like a bearer token", out)

    def test_family_good_fixture_loads(self):
        self.assertEqual(helpers.load("family-good")["meta"]["scope"], "family")


def build_with(res_extra, tmp, run_extra=None):
    """Build ticket-good with automated results (one passing step 1.1) plus the given extras."""
    d = helpers.load("ticket-good")
    run = {"id": "r-1", "inProgress": True}
    run.update(run_extra or {})
    d["results"] = {"run": run, "steps": {"1.1": {"status": "pass", "method": "observed", "shots": [{"src": "x.webp"}]}}}
    d["results"].update(res_extra)
    src = Path(tmp) / "d.json"
    src.write_text(json.dumps(d), encoding="utf-8")
    (Path(tmp) / "x.webp").write_bytes(b"x")
    proc = subprocess.run([sys.executable, str(helpers.SCRIPTS / "build.py"), str(src), str(Path(tmp) / "out.html")],
                          capture_output=True, text=True, encoding="utf-8")
    return proc.returncode, proc.stdout


def finding(**over):
    f = {"id": "a", "issue": "A", "severity": "wrong state", "steps": ["1.1"], "violates": None,
         "expected": {"text": "1", "source": ""}, "actual": "2", "repro": {}, "evidence": [], "where": None,
         "families": [], "rootCause": None,
         "bugDraft": {"summary": "Bug: A", "repro": "r", "expected": "1", "actual": "2", "whereToStart": ""}}
    f.update(over)
    return f


class BuildFindingsAudit(unittest.TestCase):
    def check(self, res_extra, expect_ok, fragment="", run_extra=None):
        with tempfile.TemporaryDirectory() as tmp:
            code, out = build_with(res_extra, tmp, run_extra)
            if expect_ok:
                self.assertEqual(code, 0, out)
            else:
                self.assertEqual(code, 1, out)
                self.assertIn(fragment, out)

    def test_build_rejects_bad_finding_severity(self):
        self.check({"findings": [finding(severity="huge")]}, False, "severity 'huge'")

    def test_build_rejects_finding_step_that_does_not_exist(self):
        self.check({"findings": [finding(steps=["9.9"])]}, False, "step '9.9' does not exist")

    def test_build_rejects_bug_draft_without_bug_prefix(self):
        bad = finding(bugDraft={"summary": "A is wrong"})
        self.check({"findings": [bad]}, False, "bugDraft.summary must start with 'Bug:'")

    def test_build_rejects_unknown_audit_grade(self):
        res = {"steps": {"1.1": {"status": "pass", "method": "observed", "shots": [{"src": "x.webp"}],
                                 "audit": {"grade": "great", "reasons": []}}}}
        self.check(res, False, "audit.grade 'great'")

    def test_build_accepts_findings_and_audit(self):
        res = {"findings": [finding()],
               "steps": {"1.1": {"status": "pass", "method": "observed", "shots": [{"src": "x.webp"}],
                                 "audit": {"grade": "valid", "reasons": []}}}}
        run = {"audit": {"valid": 1, "weak": 0, "invalid": 0, "notAPass": False, "invalidSteps": []},
               "newlyFailing": [], "newlyPassing": ["1.1"]}
        self.check(res, True, run_extra=run)


if __name__ == "__main__":
    unittest.main()
