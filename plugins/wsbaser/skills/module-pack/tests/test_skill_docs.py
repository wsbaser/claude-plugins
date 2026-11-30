import re
import unittest

from helpers import SKILL_DIR, SKILLS

SKILL = SKILL_DIR / "SKILL.md"
REF = SKILL_DIR / "references" / "pack-files.md"


class SkillDocsTest(unittest.TestCase):
    def setUp(self):
        self.skill = SKILL.read_text(encoding="utf-8")
        self.ref = REF.read_text(encoding="utf-8")

    def test_frontmatter(self):
        self.assertTrue(self.skill.startswith("---\n"))
        front = self.skill.split("---", 2)[1]
        self.assertIn("name: wsbaser:module-pack", front)
        m = re.search(r"^description:\s*(.+)$", front, re.M)
        self.assertIsNotNone(m)
        self.assertLessEqual(len(m.group(1).strip()), 1024)

    def test_named_paths_exist(self):
        paths = set(re.findall(r"(?<!\.\./)(?<![\w-]/)scripts/\w+\.py", self.skill))
        paths |= set(re.findall(r"(?<![\w-]/)references/[\w-]+\.md", self.skill))
        self.assertIn("scripts/scaffold.py", paths)
        for p in sorted(paths):
            self.assertTrue((SKILL_DIR / p).is_file(), p)
        for rel in re.findall(r"\.\./([\w-]+/(?:scripts|references)/[\w-]+\.(?:py|md))", self.skill):
            self.assertTrue((SKILLS / rel).is_file(), rel)

    def test_required_phrases(self):
        for n in ["never overwrite", "never invent", "calc-oracle", "pack: ready", ".Tests",
                  "pure core", "status", "rateYear", "wsbaser:review-page", "Review settled",
                  "references/research.md", 'model: "fable"', "finding", "dossier", "Scope",
                  "never decide an ambiguous rule"]:
            self.assertIn(n.lower(), self.skill.lower(), n)

    def test_research_reference(self):
        text = (SKILL_DIR / "references" / "research.md").read_text(encoding="utf-8")
        for n in ["Law and regulation", "Standards", "Established practice", "users' expectations",
                  "saturation", "Searched and not found", "/wsbaser:review-page", "Review settled",
                  'model: "fable"', "never edit product code", "caller-supplied issues",
                  "business rule", "dossier.md"]:
            self.assertIn(n, text, n)

    def test_decide_has_the_business_rule_kind(self):
        kind = (SKILLS / "decide" / "kinds" / "business-rule.md").read_text(encoding="utf-8")
        self.assertRegex(kind, r"^---\nwhen: .+\n---\n")

    def test_reference_covers_every_skill(self):
        for s in ["calc-oracle", "golden-tests", "acceptance-catalogue", "acceptance-prepare",
                  "acceptance-verify", "acceptance-dashboard"]:
            self.assertIn(s, self.ref, s)
        for f in ["rules.md", "domain/dossier.md"]:
            self.assertIn(f, self.ref, f)

    def test_readme_row(self):
        readme = (SKILLS.parent / "README.md").read_text(encoding="utf-8")
        self.assertIn("/wsbaser:module-pack", readme)

    def test_scripts_have_no_module_specifics(self):
        pat = re.compile(r"\b(Payroll|Inventory|rsk|krónur)\b", re.I)
        for f in list((SKILL_DIR / "scripts").glob("*.py")) + list((SKILL_DIR / "assets").iterdir()):
            self.assertIsNone(pat.search(f.read_text(encoding="utf-8")), f.name)


if __name__ == "__main__":
    unittest.main()
