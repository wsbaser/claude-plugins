"""findings.py: one entry per product issue, with a bug draft; finish.py writes results/findings.json."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from helpers import FIXTURES, run_script
import findings


def data(**over):
    d = {
        "meta": {"family": "payroll:canary-lite", "ticket": "payroll:canary-lite"},
        "steps": [{"id": "1.1", "t": "Open", "d": "Do 1.1", "ac": ["AC1"]},
                  {"id": "2.1", "t": "See it on screen", "d": "Do 2.1", "ac": ["AC1"]},
                  {"id": "2.3", "t": "Again", "d": "Do 2.3", "ac": []}],
        "ac": {"AC1": ["Gross from the rate table", ["1.1", "2.1"]]},
        "key": {"rows": [{"step": "2.1", "items": [{"text": "600000", "oracle": "rsk#1", "why": "Gross from the rate table"}]}]},
    }
    d.update(over)
    return d


def fail(**over):
    s = {"status": "fail", "cause": "product", "issue": "Gross differs",
         "checks": [{"what": "Gross", "expected": "600000", "actual": "598500", "ok": False}],
         "failure": {"where": "Calc.cs:212"}}
    s.update(over)
    return s


class Findings(unittest.TestCase):
    def test_one_entry_per_issue(self):
        steps = {"1.1": fail(), "2.1": fail(), "2.3": fail(issue="Other")}
        out = findings.build_findings(data(), steps, {})
        self.assertEqual([f["issue"] for f in out], ["Gross differs", "Other"])
        self.assertEqual(out[0]["steps"], ["1.1", "2.1"])

    def test_colliding_slugs_get_a_suffix(self):
        steps = {"1.1": fail(issue="Gross differs"), "2.1": fail(issue="Gross  differs!"), "2.3": fail(issue="gross differs")}
        ids = [f["id"] for f in findings.build_findings(data(), steps, {})]
        self.assertEqual(ids, ["gross-differs", "gross-differs-2", "gross-differs-3"])

    def test_sorted_by_severity_stable(self):
        steps = {"1.1": fail(issue="A", severity="cosmetic"), "2.1": fail(issue="B", severity="wrong money"),
                 "2.3": fail(issue="C", severity="cosmetic"), "9.9": fail(issue="D", severity="wrong money")}
        out = findings.build_findings(data(), steps, {})
        self.assertEqual([f["issue"] for f in out], ["B", "D", "A", "C"])

    def test_step_without_issue_gets_its_own_entry(self):
        out = findings.build_findings(data(), {"2.1": fail(issue=None)}, {})
        self.assertEqual(out[0]["id"], "step-2.1")
        self.assertEqual(findings.build_findings(data(), {"2.1": fail()}, {})[0]["id"], "gross-differs")

    def test_only_product_failures_count(self):
        steps = {"1.1": fail(cause="known"), "2.1": fail(cause="run"), "2.3": fail(cause="env"),
                 "x": {"status": "pass"}}
        self.assertEqual(findings.build_findings(data(), steps, {}), [])

    def test_severity_defaults_and_takes_the_worst(self):
        one = findings.build_findings(data(), {"2.1": fail()}, {})
        self.assertEqual(one[0]["severity"], "wrong state")
        two = findings.build_findings(data(), {"1.1": fail(severity="cosmetic"), "2.1": fail(severity="wrong money")}, {})
        self.assertEqual(two[0]["severity"], "wrong money")
        with self.assertRaises(ValueError) as cm:
            findings.build_findings(data(), {"2.1": fail(severity="bad")}, {})
        self.assertIn("2.1", str(cm.exception))

    def test_violates_oracle_else_ac(self):
        f = findings.build_findings(data(), {"2.1": fail()}, {})[0]
        self.assertEqual(f["violates"], {"kind": "oracle", "ref": "rsk#1", "text": "Gross from the rate table"})
        self.assertEqual(f["expected"]["source"], "oracle rsk#1: Gross from the rate table")
        g = findings.build_findings(data(), {"1.1": fail()}, {})[0]
        self.assertEqual(g["violates"], {"kind": "ac", "ref": "AC1", "text": "Gross from the rate table"})

    def test_expected_and_actual_from_failing_check_else_failure(self):
        f = findings.build_findings(data(), {"2.1": fail()}, {})[0]
        self.assertEqual((f["expected"]["text"], f["actual"]), ("600000", "598500"))
        st = fail(checks=[], failure={"expected": "A", "actual": "B", "where": "x:1"})
        g = findings.build_findings(data(), {"2.1": st}, {})[0]
        self.assertEqual((g["expected"]["text"], g["actual"]), ("A", "B"))

    def test_evidence_links_cover_check_shot_http_table(self):
        st = fail(shots=[{"src": "evidence/r/2.1-1.webp"}],
                  http=[{"method": "POST", "url": "/api/preview", "full": "evidence/r/2.1-http-1.json"}],
                  tables=[{"title": "Stored row"}])
        ev = findings.build_findings(data(), {"2.1": st}, {})[0]["evidence"]
        self.assertEqual([e["kind"] for e in ev], ["check", "shot", "http", "table"])
        self.assertEqual(ev[1]["src"], "evidence/r/2.1-1.webp")
        self.assertEqual(ev[2]["src"], "evidence/r/2.1-http-1.json")
        self.assertEqual(ev[2]["label"], "POST /api/preview")
        bare = findings.build_findings(data(), {"2.1": fail()}, {})[0]["evidence"]
        self.assertEqual([e["kind"] for e in bare], ["check"])

    def test_bug_draft_summary_starts_with_bug(self):
        f = findings.build_findings(data(), {"2.1": fail(values={"EMP": "AT-7 Anna"})}, {})[0]
        b = f["bugDraft"]
        self.assertTrue(b["summary"].startswith("Bug: "))
        self.assertIn("Calc.cs:212", b["whereToStart"])
        self.assertIn("Do 2.1", b["repro"])
        self.assertIn("EMP: AT-7 Anna", b["repro"])
        self.assertEqual(f["repro"]["data"], {"EMP": "AT-7 Anna"})

    def test_where_and_root_cause_carried(self):
        st = fail(failure={"where": "Calc.cs:212", "rootCause": {"summary": "Rounds early"}, "fix": {"summary": "Round last"}})
        f = findings.build_findings(data(), {"2.1": st}, {})[0]
        self.assertEqual((f["where"], f["rootCause"]), ("Calc.cs:212", "Rounds early"))
        self.assertIn("Round last", f["bugDraft"]["whereToStart"])
        self.assertIsNone(findings.build_findings(data(), {"2.1": fail()}, {})[0]["rootCause"])

    def test_families_include_affects(self):
        st = fail(failure={"where": "x:1", "affects": ["payroll:other", "payroll:canary-lite"]})
        f = findings.build_findings(data(), {"2.1": st}, {})[0]
        self.assertEqual(f["families"], ["payroll:canary-lite", "payroll:other"])

    def test_all_keys_present_and_json_serialisable(self):
        f = findings.build_findings(data(), {"2.1": fail()}, {})[0]
        for k in ("id", "issue", "severity", "steps", "violates", "expected", "actual", "repro", "evidence",
                  "where", "families", "rootCause", "bugDraft"):
            self.assertIn(k, f)
        for k in ("summary", "repro", "expected", "actual", "whereToStart"):
            self.assertIn(k, f["bugDraft"])
        json.dumps(f)


class FindingsFinish(unittest.TestCase):
    def setUp(self):
        self.wd = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.wd, True)
        shutil.copy(FIXTURES / "three-layer" / "run-data.json", self.wd / "run-data.json")
        self.put("results/run.json", {"id": "r-1", "finished": "2026-11-01T15:30:00Z"})

    def put(self, rel, content):
        p = self.wd / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(content), encoding="utf-8")

    def test_findings_json_written_by_finish(self):
        self.put("results/steps/1.1.json", {"id": "1.1", "status": "fail", "cause": "product", "issue": "Bad gross",
                 "summary": "x", "severity": "wrong money",
                 "checks": [{"what": "G", "expected": "1", "actual": "2", "ok": False}],
                 "http": [{"method": "GET", "url": "/a", "status": 200, "ms": 1}]})
        self.put("results/rca.json", [{"issue": "Bad gross", "rootCause": {"summary": "s", "confidence": "high", "proof": "p"},
                                       "fix": {"summary": "f"}}])
        rc, out, err = run_script("finish.py", self.wd)
        self.assertEqual(rc, 0, out + err)
        written = json.loads((self.wd / "results" / "findings.json").read_text(encoding="utf-8"))
        final = json.loads((self.wd / "run-data.final.json").read_text(encoding="utf-8"))["results"]
        self.assertEqual(written, final["findings"])
        self.assertEqual(written[0]["severity"], "wrong money")

    def test_no_product_failures_writes_empty_list(self):
        self.put("results/steps/1.1.json", {"id": "1.1", "status": "skip", "summary": "s"})
        rc, out, err = run_script("finish.py", self.wd)
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(json.loads((self.wd / "results" / "findings.json").read_text(encoding="utf-8")), [])
        final = json.loads((self.wd / "run-data.final.json").read_text(encoding="utf-8"))["results"]
        self.assertEqual(final["findings"], [])


if __name__ == "__main__":
    unittest.main()
