import pathlib
import re
import sys
import unittest

HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "scripts"))

import protocol  # noqa: E402

SKILL = HERE.parent / "SKILL.md"
REFERENCE = HERE.parent / "references" / "generated-tests.md"


class SkillMdTest(unittest.TestCase):
    def test_frontmatter(self):
        text = SKILL.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\n"))
        front = text.split("---", 2)[1]
        self.assertIn("name: wsbaser:golden-tests", front)
        m = re.search(r"^description:\s*(.+)$", front, re.M)
        self.assertIsNotNone(m)
        self.assertLessEqual(len(m.group(1).strip()), 1024)
        self.assertIn("/wsbaser:golden-tests <module>", m.group(1))

    def test_every_script_and_reference_named_in_skill_md_exists(self):
        text = SKILL.read_text(encoding="utf-8")
        paths = set(re.findall(r"scripts/\w+\.py", text)) | set(re.findall(r"references/[\w-]+\.md", text))
        self.assertTrue(paths)
        for p in sorted(paths):
            root = HERE.parent
            if p.startswith("scripts/oracle.py") or p.startswith("scripts/check_oracle.py"):
                root = HERE.parents[1] / "calc-oracle"
            self.assertTrue((root / p).is_file(), p)

    def test_skill_md_names_every_cli_subcommand(self):
        text = SKILL.read_text(encoding="utf-8")
        for name in ("generate.py", "findings.py from-log", "findings.py mark-known", "mutate.py"):
            self.assertIn(name, text)

    def test_reference_documents_protocol(self):
        text = REFERENCE.read_text(encoding="utf-8")
        for const in (protocol.MISMATCH, protocol.KNOWN_CHANGED, protocol.UNRESOLVED):
            self.assertIn(const, text)
        self.assertIn("known.json", text)
        self.assertIn(r'<None Include="Golden\cases\*.json;Golden\known.json" '
                      'CopyToOutputDirectory="PreserveNewest" />', text)
        self.assertIn(r'<None Update="Golden\cases\*.json;Golden\known.json" '
                      'CopyToOutputDirectory="PreserveNewest" />', text)
        for s in ("note:", "FAILED", "failed count:", "Assert.Fail"):
            self.assertIn(s, text)
        self.assertRegex(text, r"## F-<\w+>: <case id> <result path>")

    def test_scripts_and_assets_have_no_module_specifics(self):
        pat = re.compile(r"\b(Payroll|Stadgreidsla)\b", re.I)
        base = HERE.parent
        files = list((base / "scripts").glob("*.py")) + list((base / "assets").glob("*"))
        for f in sorted(files):
            for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
                self.assertIsNone(pat.search(line), f"{f.name}:{n}: {line}")


if __name__ == "__main__":
    unittest.main()
