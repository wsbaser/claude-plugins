import re
import unittest

from helpers import SKILL_DIR


def read(rel):
    return (SKILL_DIR / rel).read_text(encoding="utf-8")


class SkillDocs(unittest.TestCase):
    def test_stage4_command(self):
        self.assertIn("/wsbaser:acceptance-verify <page> --layer api|ui --env <local | url+tenant>", read("SKILL.md"))

    def test_every_flag_documented(self):
        text = read("SKILL.md")
        for s in ("--layer", "--env", "--resume", "--step <id>", "--next", "--families",
                  "layer not in scope", "scripts/scope.py", "scripts/catalogue.py", "mark-run"):
            self.assertIn(s, text)

    def test_no_batch_and_stop_after_phase(self):
        text = read("SKILL.md")
        self.assertIn("whole-module batch", text)
        self.assertIn("stop after any phase", text)

    def test_env_asked_at_run_time(self):
        text = read("SKILL.md")
        self.assertIn("asked at run time", text)
        self.assertIn("never stored in the page", text)

    def test_results_reference(self):
        text = read("references/results.md")
        for s in ('"scope"', '"target"', '"layer"', "layer not in scope"):
            self.assertIn(s, text)

    def test_evidence_reference(self):
        text = read("references/evidence.md")
        section = re.search(r"## API steps.*?(?=\n## )", text, re.S).group(0)
        self.assertIn("no screencast", section)
        self.assertIn("api.py sql", text)

    def test_audit_diff_findings_docs(self):
        text = read("SKILL.md")
        for s in ("scripts/audit.py", "newlyFailing", "findings.json", "Copy bug draft", "not a pass",
                  "Filing a ticket is offered in the report and never done by this skill",
                  "only after the user has filed it"):
            self.assertIn(s, text)
        self.assertNotIn("Then add it to `meta.knownIssues` and republish.", text)
        results = read("references/results.md")
        for s in ('"audit"', "newlyFailing", "findings.json", "severity"):
            self.assertIn(s, results)

    def test_evidence_audit_section_names_every_code(self):
        text = read("references/evidence.md")
        section = re.search(r"## Evidence audit.*?(?=\n## |\Z)", text, re.S).group(0)
        for code in ("no-pair", "partial-pair", "shot-outside-window", "no-timestamp", "not-contract-checked",
                     "foreign-record", "clip-dropped", "credential"):
            self.assertIn(code, section)

    def test_contract_check_docs(self):
        text = read("references/contract-check.md")
        for s in ("dotnet run --project", "--assembly", "--out <workdir>/schema", "--routes", "--probe",
                  "unknown-field", "missing-field", "wrong-type", "enum-as-string", "enum-value", "missing-query",
                  "unknown-query", "path-param-type", "bad-body", "failure.where", "contractChecked",
                  "`cause` `product`", "needs: schema"):
            self.assertIn(s, text)
        skill = read("SKILL.md")
        for s in ("references/contract-check.md", "--schema", "--fe"):
            self.assertIn(s, skill)
        self.assertIn('"contract"', read("references/results.md"))


if __name__ == "__main__":
    unittest.main()
