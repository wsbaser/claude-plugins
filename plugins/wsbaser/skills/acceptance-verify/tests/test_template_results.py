"""The Results tab shows the audit, the regression diff and findings (page built by finish.py)."""
import json
import re
import shutil
import tempfile
import unittest
from pathlib import Path

from helpers import FIXTURES, SKILL_DIR, run_script
from audit_fixtures import clean_api_step

TEMPLATE = SKILL_DIR.parent / "acceptance-prepare" / "assets" / "template.js.txt"


def wj(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(content), encoding="utf-8")


class ResultsTemplate(unittest.TestCase):
    def setUp(self):
        self.wd = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.wd, True)
        shutil.copy(FIXTURES / "three-layer" / "run-data.json", self.wd / "run-data.json")
        wj(self.wd / "results" / "run.json", {"id": "r-2", "finished": "2026-11-01T15:30:00Z"})

    def build(self):
        rc, out, err = run_script("finish.py", self.wd)
        self.assertEqual(rc, 0, out + err)
        page = next(self.wd.glob("*-acceptance.html")).read_text(encoding="utf-8")
        final = json.loads((self.wd / "run-data.final.json").read_text(encoding="utf-8"))["results"]
        return page, final

    def test_bad_run_page_has_blocks_and_finding(self):
        wj(self.wd / "results" / "previous" / "run.json", {"id": "r-1", "finished": "2026-10-30T10:00:00Z",
                                                          "steps": {"1.1": "pass", "1.2": "pass"}})
        wj(self.wd / "results" / "steps" / "1.1.json",
           clean_api_step(id="1.1", checks=[{"what": "x", "actual": "1", "ok": True}]))
        wj(self.wd / "results" / "steps" / "1.2.json", {
            "id": "1.2", "layer": "sql", "status": "fail", "cause": "product", "issue": "Gross differs",
            "checks": [{"what": "Gross", "expected": "600000", "actual": "598500", "ok": False}]})
        wj(self.wd / "results" / "rca.json", [{"issue": "Gross differs", "rootCause": {
            "summary": "rate table skipped", "confidence": "high", "proof": "code reading only", "where": ["Calc.cs:212"]},
            "fix": {"notProposed": "test"}}])
        page, final = self.build()
        self.assertEqual(final["run"]["audit"]["invalid"], 1)
        self.assertEqual(final["run"]["newlyFailing"], ["1.2"])
        for needle in ("Not a pass", "Since the last run", "Copy bug draft", "data-bug", "Bug: Gross differs"):
            self.assertIn(needle, page)

    def test_clean_run_page_is_not_flagged(self):
        wj(self.wd / "results" / "steps" / "1.1.json", clean_api_step(id="1.1"))
        page, final = self.build()
        self.assertEqual(final["run"]["audit"]["invalid"], 0)
        self.assertEqual(final["findings"], [])

    def test_template_builds_not_a_pass_only_on_invalid_count(self):
        src = TEMPLATE.read_text(encoding="utf-8")
        self.assertRegex(src, r"run\.audit\s*&&\s*run\.audit\.invalid\s*>\s*0")
        self.assertRegex(src, r"bad\s*\?\s*\"Not a pass: \"")
        self.assertEqual(len(re.findall(r"Not a pass", src)), 2)  # heading and sign-off summary

    def test_summary_text_says_not_a_pass_on_invalid_evidence(self):
        src = TEMPLATE.read_text(encoding="utf-8")
        m = re.search(r"function summaryText\(\).*?return lines\.join", src, re.S)
        self.assertIsNotNone(m)
        body = m.group(0)
        self.assertRegex(body, r"au\.invalid\s*>\s*0")
        self.assertIn("Not a pass: ", body)
        self.assertIn("invalidSteps", body)

    def test_heading_mentions_failing_criteria_with_invalid_evidence(self):
        src = TEMPLATE.read_text(encoding="utf-8")
        m = re.search(r"var head = bad(.*?)run\.inProgress", src, re.S)
        self.assertIn("acceptance criteria fail", m.group(1))

    def test_step_card_header_calls_audit_chip(self):
        src = TEMPLATE.read_text(encoding="utf-8")
        self.assertRegex(src, r"causeChip\(r\)\s*\+\s*auditChip\(r\.audit\)")


if __name__ == "__main__":
    unittest.main()
