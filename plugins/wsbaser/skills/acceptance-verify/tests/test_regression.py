"""regression.py: diff of two status maps, the baseline order, and finish.py wiring."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from helpers import FIXTURES, run_script
import regression
from audit_fixtures import clean_api_step


def wj(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(content), encoding="utf-8")


class Diff(unittest.TestCase):
    def test_pass_to_fail_is_newly_failing(self):
        d = regression.diff({"1": "pass"}, {"1": "fail"})
        self.assertEqual(d, {"newlyFailing": ["1"], "newlyPassing": []})

    def test_fail_to_pass_is_newly_passing(self):
        d = regression.diff({"1": "fail"}, {"1": "pass"})
        self.assertEqual(d, {"newlyFailing": [], "newlyPassing": ["1"]})

    def test_blocked_to_fail_is_newly_failing(self):
        self.assertEqual(regression.diff({"1": "blocked"}, {"1": "fail"})["newlyFailing"], ["1"])

    def test_still_failing_and_still_passing_are_in_neither(self):
        d = regression.diff({"1": "fail", "2": "pass"}, {"1": "fail", "2": "pass"})
        self.assertEqual(d, {"newlyFailing": [], "newlyPassing": []})

    def test_step_absent_from_baseline_is_in_neither(self):
        d = regression.diff({}, {"1": "fail", "2": "pass"})
        self.assertEqual(d, {"newlyFailing": [], "newlyPassing": []})

    def test_order_follows_current(self):
        d = regression.diff({"a": "pass", "b": "pass", "c": "fail"}, {"b": "fail", "a": "fail", "c": "pass"})
        self.assertEqual(d, {"newlyFailing": ["b", "a"], "newlyPassing": ["c"]})


class Baseline(unittest.TestCase):
    def setUp(self):
        self.wd = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.wd, True)

    def snap(self, rid, steps):
        wj(self.wd / "results" / "previous" / "run.json", {"id": rid, "finished": "t", "steps": steps})

    def emb(self, rid, steps):
        return {"run": {"id": rid}, "steps": {k: {"status": v} for k, v in steps.items()}}

    def test_snapshot_file_wins_when_id_differs(self):
        self.snap("r-1", {"1": "pass"})
        self.assertEqual(regression.baseline(self.wd, self.emb("r-0", {"1": "fail"}), "r-2"), ("r-1", {"1": "pass"}))

    def test_embedded_results_used_without_snapshot(self):
        self.assertEqual(regression.baseline(self.wd, self.emb("r-0", {"1": "fail"}), "r-2"), ("r-0", {"1": "fail"}))

    def test_same_run_id_gives_no_baseline(self):
        self.snap("r-2", {"1": "pass"})
        self.assertEqual(regression.baseline(self.wd, self.emb("r-2", {"1": "fail"}), "r-2"), (None, {}))

    def test_snapshot_with_current_id_falls_back_to_embedded_if_different(self):
        self.snap("r-2", {"1": "pass"})
        self.assertEqual(regression.baseline(self.wd, self.emb("r-1", {"1": "fail"}), "r-2"), ("r-1", {"1": "fail"}))


class FinishDiff(unittest.TestCase):
    def setUp(self):
        self.wd = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.wd, True)
        shutil.copy(FIXTURES / "three-layer" / "run-data.json", self.wd / "run-data.json")

    def run_it(self, rid, status, in_progress=False):
        steps = self.wd / "results" / "steps"
        shutil.rmtree(steps, ignore_errors=True)
        run = {"id": rid, "finished": f"2026-11-01T1{rid[-1]}:00:00Z"}
        if in_progress:
            run["inProgress"] = True
        wj(self.wd / "results" / "run.json", run)
        if status == "pass":
            s = clean_api_step(id="2.1")
            (self.wd / "results" / "rca.json").unlink(missing_ok=True)
        else:
            s = clean_api_step(id="2.1", status="fail", cause="product", summary="wrong", issue="Bad total",
                               checks=[{"what": "x", "expected": "1", "actual": "2", "ok": False}])
            wj(self.wd / "results" / "rca.json", [{"issue": "Bad total", "rootCause": {"summary": "total wrong", "confidence": "high", "proof": "code reading only", "where": ["a.cs"]}, "fix": {"notProposed": "test"}}])
        wj(steps / "2.1.json", s)
        rc, out, err = run_script("finish.py", self.wd)
        self.assertEqual(rc, 0, out + err)
        return out, json.loads((self.wd / "run-data.final.json").read_text(encoding="utf-8"))["results"]["run"]

    def publish(self):
        rc, out, err = run_script("finish.py", self.wd, "--mark-published")
        self.assertEqual(rc, 0, out + err)

    def previous(self):
        return json.loads((self.wd / "results" / "previous" / "run.json").read_text(encoding="utf-8"))

    def test_sequence(self):
        out, run = self.run_it("r-1", "pass")
        self.assertEqual((run["newlyFailing"], run["newlyPassing"], run["diffBase"]), ([], [], None))
        self.publish()
        self.assertEqual(self.previous()["id"], "r-1")

        out, run = self.run_it("r-2", "fail", in_progress=True)
        self.assertEqual(run["newlyFailing"], ["2.1"])
        self.publish()
        self.assertEqual(self.previous()["id"], "r-1")  # progress publish keeps the baseline

        out, run = self.run_it("r-2", "fail")
        self.assertEqual(run["newlyFailing"], ["2.1"])
        self.assertEqual(run["diffBase"]["id"], "r-1")
        self.assertIn("diff: 1 newly failing, 0 newly passing (against r-1)", out)
        self.publish()
        self.assertEqual(self.previous()["id"], "r-2")

        out, run = self.run_it("r-2", "fail")  # same id again
        self.assertEqual((run["newlyFailing"], run["newlyPassing"]), ([], []))

        out, run = self.run_it("r-3", "pass")
        self.assertEqual(run["newlyPassing"], ["2.1"])
        self.assertEqual(run["diffBase"]["id"], "r-2")


if __name__ == "__main__":
    unittest.main()
