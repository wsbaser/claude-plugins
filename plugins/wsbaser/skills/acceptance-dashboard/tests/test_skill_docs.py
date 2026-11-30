import re
import unittest

from helpers import SKILL_DIR
import catalogue

SKILL = SKILL_DIR / "SKILL.md"
README = SKILL_DIR.parent.parent / "README.md"


class SkillDocsTest(unittest.TestCase):
    def setUp(self):
        self.skill = SKILL.read_text(encoding="utf-8")

    def test_frontmatter(self):
        self.assertTrue(self.skill.startswith("---\n"))
        front = self.skill.split("---", 2)[1]
        self.assertIn("name: wsbaser:acceptance-dashboard", front)
        m = re.search(r"^description:\s*(.+)$", front, re.M)
        self.assertIsNotNone(m)
        self.assertLessEqual(len(m.group(1).strip()), 1024)
        for trigger in ("/wsbaser:acceptance-dashboard <module>", "release gate",
                        "acceptance dashboard", "roll up the runs"):
            self.assertIn(trigger, m.group(1))

    def test_named_paths_exist(self):
        paths = set(re.findall(r"(?<!acceptance-verify/)(?<!\.\./)scripts/\w+\.py", self.skill))
        paths |= set(re.findall(r"(?:assets|references)/[\w.-]+\.(?:md|html)", self.skill))
        self.assertTrue(paths)
        for p in sorted(paths):
            self.assertTrue((SKILL_DIR / p).is_file(), p)
        self.assertTrue((SKILL_DIR / "../acceptance-verify/scripts/catalogue.py").resolve().is_file())

    def test_required_phrases(self):
        needles = ["catalogue.py", "rollup.py", "render.py", "--save-snapshot",
                   "dashboard-state.json", "state.py <state-file> import", "artifact-capabilities", "No tickets were filed",
                   "generate-test-report", "--store db", "dashboard/state", "nextSnapshot",
                   "session-10-acceptance-dashboard-skill-0jyou4/", "tax-card-monthly-preview"]
        needles += list(catalogue.STATUSES)
        for n in needles:
            self.assertIn(n, self.skill, n)

    def test_never_files_tickets(self):
        self.assertNotIn("file the ticket", self.skill)

    def test_readme_row(self):
        readme = README.read_text(encoding="utf-8")
        self.assertIn("/wsbaser:acceptance-dashboard", readme)
        self.assertIn("| Roll a module's signed acceptance runs, findings and golden results into one release-gate page |", readme)


if __name__ == "__main__":
    unittest.main()
