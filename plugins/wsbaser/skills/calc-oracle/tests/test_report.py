import pathlib
import sys
import unittest

HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "scripts"))

from casefiles import WriteReport  # noqa: E402
from http_calculator import DriveResult  # noqa: E402
from report import render_reconciliation  # noqa: E402

ORACLE = {
    "module": "payroll", "tieBreaker": "rsk-601",
    "pureCore": {"type": "X.Calc", "method": "Calculate"},
    "sources": [{"id": "rsk", "kind": "http-calculator"},
                {"id": "rsk-601", "kind": "worked-example"},
                {"id": "efling", "kind": "workbook"}],
}


def case(source, day):
    return {"id": f"{source}-2026#k", "retrievedAt": day}


def decision(documented):
    side = lambda s, v: {"source": s, "caseId": f"{s}-2026#k", "value": v}  # noqa: E731
    return {"path": "Totals.Tax", "kept": side("rsk-601", 1), "others": [side("rsk", 2)],
            "reason": "a | b", "documented": documented,
            "caseIds": ["rsk-2026#k", "rsk-601-2026#k"]}


def results(errors=()):
    return {
        "rsk": DriveResult(cases=[case("rsk", "2026-11-29"), case("rsk", "2026-11-01")],
                           fetched=1, cached=1, errors=list(errors),
                           status="failed" if errors else "driven"),
        "rsk-601": DriveResult(cases=[case("rsk-601", "2026-11-29")], status="driven"),
        "efling": DriveResult(cases=[], status="skipped: not implemented"),
    }


class ReportTest(unittest.TestCase):
    def render(self, res, decisions, collisions=()):
        return render_reconciliation(ORACLE, res, decisions, collisions, WriteReport([], [], [], []),
                                     "2026-11-29")

    def test_report_sections(self):
        text = self.render(results(), [decision(True)])
        for h in ("# Reconciliation — payroll", "## Sources", "## Decisions",
                  "## Undocumented disagreements", "## Errors",
                  "## Removed cases that had a known finding", "## Fixtures"):
            self.assertIn(h, text)
        self.assertIn("2026-11-29", text)
        self.assertIn("rsk-601", text)
        self.assertEqual(sum("Totals.Tax" in l for l in text.splitlines() if l.startswith("| ")), 1)
        self.assertIn("a \\| b", text)
        self.assertRegex(text, r"\| efling \| workbook \| skipped: not implemented \|")
        self.assertIn("2026-11-01 to 2026-11-29", text)
        errors = text.split("## Errors")[1].split("##")[0]
        self.assertIn("None.", errors)
        self.assertIn("None.", text.split("## Undocumented disagreements")[1].split("##")[0])

    def test_undocumented_and_errors_listed(self):
        text = self.render(results(["boom | x"]), [decision(False)])
        undoc = text.split("## Undocumented disagreements")[1].split("\n## ")[0]
        self.assertIn("design §8c item 6", undoc)
        self.assertIn("Totals.Tax", undoc)
        errors = text.split("## Errors")[1].split("\n## ")[0]
        self.assertIn("boom \\| x", errors)
        self.assertNotIn("None.", errors)

    def test_input_collisions_section(self):
        text = self.render(results(), [], [])
        self.assertIn("None.", text.split("## Input collisions")[1].split("\n## ")[0])
        coll = {"source": "rsk", "rateYear": 2026, "path": "Totals.Tax",
                "cases": [{"caseId": "rsk-2026#s0", "value": 1}, {"caseId": "rsk-2026#s50", "value": 2}]}
        section = self.render(results(), [], [coll]).split("## Input collisions")[1].split("\n## ")[0]
        self.assertIn("input model cannot tell", section)
        self.assertIn("| rsk | Totals.Tax | rsk-2026#s0=1, rsk-2026#s50=2 |", section)
        self.assertNotIn("None.", section)

    def test_deterministic(self):
        self.assertEqual(self.render(results(), [decision(True)]),
                         self.render(results(), [decision(True)]))


if __name__ == "__main__":
    unittest.main()
