"""An api pass, then a ui pass on the page it built: scope.py -> step.py -> finish.py -> extract.py -> scope.py."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from audit_fixtures import clean_api_step
from helpers import FIXTURES, run_script


def check(what):
    return {"what": what, "expected": "600000", "actual": "600000", "ok": True}


class EndToEnd(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def ok(self, name, *args):
        rc, out, err = run_script(name, *args)
        self.assertEqual(rc, 0, f"{name}: {out}{err}")
        self.assertNotIn("warning:", out)
        self.assertNotIn("error:", out)
        return out

    def put(self, path, content):
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(json.dumps(content), encoding="utf-8")

    def test_api_pass_then_ui_pass(self):
        api = self.tmp / "api"
        api.mkdir()
        shutil.copy(FIXTURES / "three-layer" / "run-data.json", api / "run-data.json")

        # api pass: 1.1 (api) and 1.2 (sql) run, 2.1 (ui) is skipped
        out = self.ok("scope.py", api, "--env", "local", "--run-id", "r-1", "--layer", "api")
        self.assertIn("steps: 1.1, 1.2", out)
        self.put(api / "results" / "drafts" / "1.1.json", {"checks": [check("gross")], "calls": [
            {"method": "GET", "url": "/api/preview?access_token=abc123", "status": 200, "ms": 5,
             "req": "", "res": '{"gross": 600000}'}]})
        self.put(api / "results" / "drafts" / "1.2.json", {"checks": [check("stored gross")], "tables": [
            {"title": "Row", "cols": ["Gross"], "rows": [["600000"]], "source": "SQL: SELECT Gross FROM [{{SCHEMA}}].[P]"}]})
        self.ok("step.py", api, "r-1", "1.1", "--key", "1")
        self.ok("step.py", api, "r-1", "1.2")
        out = self.ok("finish.py", api)
        self.assertIn("2 pass, 1 skip", out)
        page = api / "payroll:canary-lite-acceptance.html"
        self.assertTrue(page.is_file())
        self.assertNotIn("abc123", page.read_text(encoding="utf-8"))

        # ui pass on a fresh work folder made from the built page
        ui = self.tmp / "ui"
        out = self.ok("extract.py", page, ui)
        self.assertIn("earlier automated run r-1", out)
        out = self.ok("scope.py", ui, "--env", "local", "--run-id", "r-2", "--layer", "ui")
        self.assertIn("steps: 2.1", out)
        self.assertIn("kept from the earlier run: 1.1, 1.2", out)
        self.assertNotIn("skip (layer not in scope)", out)
        run = json.loads((ui / "results" / "run.json").read_text(encoding="utf-8"))
        self.assertIs(run["partial"], True)
        self.assertEqual(run["scope"]["layer"], "ui")
        self.assertEqual(sorted(p.name for p in (ui / "results" / "steps").iterdir()), [])

        # finish the ui pass: the api results are kept next to the new ui result
        self.put(ui / "evidence" / "r-2" / "2.1-1.webp", b"RIFF")
        self.put(ui / "results" / "raw" / "2.1.json", {"ms": 2000, "checks": [check("on screen")],
                                                        "actions": ["opened the preview"]})
        self.ok("step.py", ui, "r-2", "2.1")
        out = self.ok("finish.py", ui)
        self.assertIn("partial re-run", out)
        final = json.loads((ui / "run-data.final.json").read_text(encoding="utf-8"))["results"]
        self.assertEqual({k: v["status"] for k, v in final["steps"].items()},
                         {"1.1": "pass", "1.2": "pass", "2.1": "pass"})
        self.assertEqual(final["steps"]["1.1"]["layer"], "api")
        self.assertEqual(final["run"]["id"], "r-2")

    def finish(self, wd, *args):
        rc, out, err = run_script("finish.py", wd, *args)
        self.assertEqual(rc, 0, out + err)
        return out

    def test_bad_evidence_run_is_not_a_pass_and_diffs(self):
        wd = self.tmp / "regress"
        wd.mkdir()
        shutil.copy(FIXTURES / "three-layer" / "run-data.json", wd / "run-data.json")
        self.put(wd / "results" / "run.json", {"id": "r-1", "finished": "2026-11-01T15:30:00Z"})
        self.put(wd / "results" / "steps" / "1.1.json", clean_api_step(id="1.1"))
        self.finish(wd)
        self.finish(wd, "--mark-published")

        self.put(wd / "results" / "run.json", {"id": "r-2", "finished": "2026-11-02T15:30:00Z"})
        self.put(wd / "results" / "steps" / "1.1.json", clean_api_step(
            id="1.1", status="fail", cause="product", issue="Gross differs", severity="wrong money",
            summary="Gross is wrong.", checks=[{"what": "gross", "expected": "600000", "actual": "590000", "ok": False}]))
        self.put(wd / "results" / "rca.json", [{"issue": "Gross differs", "rootCause": {
            "summary": "Rounding drops 10000.", "confidence": "high", "proof": "code reading only", "where": ["Calc.cs:10"]},
            "fix": {"notProposed": "test"}}])
        self.finish(wd)

        final = json.loads((wd / "run-data.final.json").read_text(encoding="utf-8"))["results"]
        self.assertEqual(final["run"]["newlyFailing"], ["1.1"])
        found = json.loads((wd / "results" / "findings.json").read_text(encoding="utf-8"))
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["severity"], "wrong money")
        self.assertTrue(found[0]["bugDraft"]["summary"].startswith("Bug:"))
        page = wd / "payroll:canary-lite-acceptance.html"
        self.assertIn("Copy bug draft", page.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
