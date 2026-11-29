import pathlib
import re
import sys
import unittest

HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "scripts"))

SKILL = HERE.parent / "SKILL.md"


class SkillMdTest(unittest.TestCase):
    def test_frontmatter(self):
        text = SKILL.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\n"))
        front = text.split("---", 2)[1]
        self.assertIn("name: wsbaser:calc-oracle", front)
        m = re.search(r"^description:\s*(.+)$", front, re.M)
        self.assertIsNotNone(m)
        self.assertLessEqual(len(m.group(1).strip()), 1024)

    def test_every_script_and_reference_named_in_skill_md_exists(self):
        text = SKILL.read_text(encoding="utf-8")
        paths = set(re.findall(r"scripts/\w+\.py", text)) | set(re.findall(r"references/[\w-]+\.md", text))
        self.assertTrue(paths)
        for p in sorted(paths):
            self.assertTrue((HERE.parent / p).is_file(), p)

    def test_scripts_have_no_module_specifics(self):
        pat = re.compile(r"\b(Payroll|rsk|Stadgreidsla|krónur)\b", re.I)
        for f in sorted((HERE.parent / "scripts").glob("*.py")):
            for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
                self.assertIsNone(pat.search(line), f"{f.name}:{n}: {line}")


if __name__ == "__main__":
    unittest.main()
