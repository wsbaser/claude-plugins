import pathlib
import re
import unittest

HERE = pathlib.Path(__file__).parent
ROOT = HERE.parent
SKILL = ROOT / "SKILL.md"
RUN_DATA = ROOT / "references" / "run-data.md"


class SkillDocsTest(unittest.TestCase):
    def test_skill_md_names_new_inputs(self):
        text = SKILL.read_text(encoding="utf-8")
        for term in ("meta.scope", "<module>:<family>", "why.md", "seed.py", "catalogue.md",
                     "layer", "oracle", "expect.model"):
            self.assertIn(term, text, term)
        front = text.split("---", 2)[1]
        self.assertIn("name: wsbaser:acceptance-prepare", front)
        m = re.search(r"^description:\s*(.+)$", front, re.M)
        self.assertIsNotNone(m)
        self.assertLessEqual(len(m.group(1).strip()), 1024)
        self.assertIn("<module>:<family>", m.group(1))

    def test_every_script_and_reference_named_in_skill_md_exists(self):
        text = SKILL.read_text(encoding="utf-8")
        paths = set(re.findall(r"(?<![\w/])scripts/\w+\.py", text)) | set(re.findall(r"(?<![\w/])references/[\w-]+\.md", text))
        self.assertTrue(paths)
        for p in sorted(paths):
            self.assertTrue((ROOT / p).is_file(), p)

    def test_seed_script_exists(self):
        self.assertTrue((ROOT / "scripts" / "seed.py").is_file())

    def test_run_data_md_documents_fields(self):
        text = RUN_DATA.read_text(encoding="utf-8")
        for term in ("meta.scope", "layer", "oracle", "data.seed", "expect", "domain.file",
                     "ACCEPTANCE_PASSWORD"):
            self.assertIn(term, text, term)

    def test_scripts_have_no_module_specifics(self):
        pat = re.compile(r"\b(payroll|icelandic)\b", re.I)
        for f in sorted((ROOT / "scripts").glob("*.py")):
            for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
                self.assertIsNone(pat.search(line), f"{f.name}:{n}: {line}")


if __name__ == "__main__":
    unittest.main()
