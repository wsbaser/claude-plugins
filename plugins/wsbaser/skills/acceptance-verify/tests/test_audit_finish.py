"""clipcheck.py, step.py and finish.py with the evidence audit wired in."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from helpers import FIXTURES, run_script
from audit_fixtures import clean_api_step, clean_ui_step


def wj(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(content), encoding="utf-8")


class AuditWiring(unittest.TestCase):
    def setUp(self):
        self.wd = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.wd, True)
        shutil.copy(FIXTURES / "three-layer" / "run-data.json", self.wd / "run-data.json")
        wj(self.wd / "results" / "run.json", {"id": "r-1", "finished": "2026-11-01T15:30:00Z"})

    def step_file(self, sid):
        return json.loads((self.wd / "results" / "steps" / f"{sid}.json").read_text(encoding="utf-8"))

    def final(self):
        return json.loads((self.wd / "run-data.final.json").read_text(encoding="utf-8"))["results"]

    def test_clipcheck_apply_marks_dropped_clip(self):
        wj(self.wd / "results" / "steps" / "2.1.json", {"id": "2.1", "video": {"src": "evidence/r-1/2.1.mp4", "dur": 5}})
        wj(self.wd / "results" / "steps" / "1.1.json", {"id": "1.1", "video": {"src": "evidence/r-1/1.1.mp4", "dur": 10}})
        wj(self.wd / "clip.json", [
            {"step": "2.1", "src": "evidence/r-1/2.1.mp4", "dur": 5, "measured": None, "error": "decode error at 1.0 s"},
            {"step": "1.1", "src": "evidence/r-1/1.1.mp4", "dur": 10, "measured": 3, "error": None}])
        rc, out, err = run_script("clipcheck.py", self.wd, "--apply", self.wd / "clip.json")
        self.assertEqual(rc, 0, out + err)
        dropped = self.step_file("2.1")
        self.assertNotIn("video", dropped)
        self.assertIn("decode error", dropped["clipDropped"])
        kept = self.step_file("1.1")
        self.assertIn("video", kept)
        self.assertNotIn("clipDropped", kept)

    def test_step_py_passes_severity_and_contract_flag(self):
        wj(self.wd / "results" / "drafts" / "1.1.json", {
            "checks": [{"what": "x", "expected": "1", "actual": "2", "ok": False}], "cause": "product",
            "summary": "wrong", "severity": "wrong money", "contractChecked": True})
        rc, out, err = run_script("step.py", self.wd, "r-1", "1.1")
        self.assertEqual(rc, 0, out + err)
        s = self.step_file("1.1")
        self.assertEqual(s["severity"], "wrong money")
        self.assertIs(s["contractChecked"], True)

    def test_finish_grades_and_summarizes(self):
        good = clean_api_step(id="1.1")
        bad = clean_api_step(id="1.2", checks=[{"what": "x", "actual": "1", "ok": True}], http=[])
        for s in (good, bad):
            wj(self.wd / "results" / "steps" / f"{s['id']}.json", s)
        rc, out, err = run_script("finish.py", self.wd)
        self.assertEqual(rc, 0, out + err)
        self.assertIn("audit: 1 valid, 0 weak, 1 invalid", out)
        self.assertIn("1 invalid", out)
        res = self.final()
        self.assertEqual(res["steps"]["1.2"]["audit"]["grade"], "invalid")
        self.assertEqual(res["steps"]["1.1"]["audit"]["grade"], "valid")
        self.assertIs(res["run"]["audit"]["notAPass"], True)
        self.assertEqual(res["run"]["audit"]["invalidSteps"], ["1.2"])

    def test_finish_refuses_a_credential(self):
        s = clean_api_step(id="1.1")
        s["http"][0]["res"] = '{"access_token": "abc123xyz"}'
        wj(self.wd / "results" / "steps" / "1.1.json", s)
        rc, out, err = run_script("finish.py", self.wd)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("error: step 1.1: a credential-looking string in the evidence", out)
        self.assertIn("credential", out)
        self.assertEqual(list(self.wd.glob("*-acceptance.html")), [])

    def test_refused_build_leaves_no_findings_file(self):
        s = clean_api_step(id="1.1", status="fail", cause="product", issue="Bad", summary="x",
                           checks=[{"what": "x", "expected": "1", "actual": "2", "ok": False}],
                           shots=[{"src": "evidence/r-1/missing.png"}])
        wj(self.wd / "results" / "steps" / "1.1.json", s)
        wj(self.wd / "results" / "rca.json", [{"issue": "Bad", "rootCause": {"summary": "s", "confidence": "high", "proof": "p"},
                                               "fix": {"summary": "f"}}])
        rc, out, err = run_script("finish.py", self.wd)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("error:", out)
        self.assertNotIn("findings", out.split("error:")[0])
        self.assertFalse((self.wd / "results" / "findings.json").exists())
        self.assertFalse((self.wd / "run-data.final.json").exists())

    def test_finish_refuses_a_credential_in_rca(self):
        wj(self.wd / "results" / "steps" / "1.1.json", clean_api_step(id="1.1"))
        wj(self.wd / "results" / "rca.json", [{"issue": "x", "rootCause": {"summary": "token leaked", "proof": "Authorization: Basic dXNlcjpwYXNz"}}])
        rc, out, err = run_script("finish.py", self.wd)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("error: results/rca.json", out)
        self.assertNotIn("dXNlcjpwYXNz", out)
        self.assertEqual(list(self.wd.glob("*-acceptance.html")), [])
        self.assertFalse((self.wd / "results" / "findings.json").exists())

    def test_partial_run_keeps_audit_of_kept_steps(self):
        for s in (clean_api_step(id="1.1"), clean_api_step(id="1.2", checks=[{"what": "x", "actual": "1", "ok": True}])):
            wj(self.wd / "results" / "steps" / f"{s['id']}.json", s)
        rc, out, err = run_script("finish.py", self.wd)
        self.assertEqual(rc, 0, out + err)
        shutil.copy(self.wd / "run-data.final.json", self.wd / "run-data.json")
        shutil.rmtree(self.wd / "results" / "steps")
        wj(self.wd / "results" / "run.json", {"id": "r-2", "partial": True, "finished": "2026-11-01T16:00:00Z"})
        shot = self.wd / "evidence" / "r1" / "2.1.png"
        shot.parent.mkdir(parents=True)
        shot.write_bytes(b"x")
        wj(self.wd / "results" / "steps" / "2.1.json", clean_ui_step(id="2.1", started="2026-11-01T15:21:03Z"))
        rc, out, err = run_script("finish.py", self.wd)
        self.assertEqual(rc, 0, out + err)
        res = self.final()
        self.assertEqual(res["steps"]["1.1"]["audit"]["grade"], "valid")
        self.assertEqual(res["steps"]["1.2"]["audit"]["grade"], "invalid")
        self.assertEqual(res["steps"]["2.1"]["audit"]["grade"], "valid")
        a = res["run"]["audit"]
        self.assertEqual((a["valid"], a["invalid"]), (2, 1))
        self.assertIn("audit: 2 valid, 0 weak, 1 invalid", out)


if __name__ == "__main__":
    unittest.main()
