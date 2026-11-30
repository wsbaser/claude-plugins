import re
import unittest

from helpers import SKILL_DIR, VERIFY_SCRIPTS
import catalogue

SKILL = SKILL_DIR / "SKILL.md"
FAMILIES = SKILL_DIR / "references" / "families.md"


class SkillDocsTest(unittest.TestCase):
    def setUp(self):
        self.skill = SKILL.read_text(encoding="utf-8")
        self.families = FAMILIES.read_text(encoding="utf-8")

    def test_frontmatter(self):
        self.assertTrue(self.skill.startswith("---\n"))
        front = self.skill.split("---", 2)[1]
        self.assertIn("name: wsbaser:acceptance-catalogue", front)
        m = re.search(r"^description:\s*(.+)$", front, re.M)
        self.assertIsNotNone(m)
        self.assertLessEqual(len(m.group(1).strip()), 1024)

    def test_named_paths_exist(self):
        paths = set(re.findall(r"(?<!acceptance-verify/)(?<!\.\./)scripts/\w+\.py", self.skill))
        paths |= set(re.findall(r"references/[\w-]+\.md", self.skill))
        self.assertTrue(paths)
        for p in sorted(paths):
            self.assertTrue((SKILL_DIR / p).is_file(), p)
        self.assertIn("../acceptance-verify/scripts/catalogue.py", self.skill)
        self.assertTrue((SKILL_DIR / "../acceptance-verify/scripts/catalogue.py").resolve().is_file())

    def test_required_phrases(self):
        needles = ["catalogue.py", "upsert", "coverage.py", "no code", "why.md",
                   "tax-card-monthly-preview", "next --status open", "nothing runs before"]
        needles += list(catalogue.STATUSES)
        for n in needles:
            self.assertIn(n, self.skill, n)

    def test_families_reference_lists_columns_and_statuses(self):
        self.assertIn(" | ".join(catalogue.COLUMNS), self.families)
        for s in catalogue.STATUSES:
            self.assertIn(s, self.families, s)

    def test_scope_statements(self):
        self.assertIn("never edit the table", self.skill)
        self.assertIn("does not build pages", self.skill)

    def test_worked_example_parses(self):
        m = re.search(r"```markdown\n(\|.*?)```", self.families, re.S)
        self.assertIsNotNone(m, "fenced example table missing")
        rows = catalogue.parse("# Example\n\n" + m.group(1))
        self.assertGreaterEqual(len(rows), 3)
        self.assertTrue(any(r.status == "no code" and r.priority == 9 for r in rows))


if __name__ == "__main__":
    unittest.main()
