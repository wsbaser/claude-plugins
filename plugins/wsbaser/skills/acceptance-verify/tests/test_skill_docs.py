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


if __name__ == "__main__":
    unittest.main()
