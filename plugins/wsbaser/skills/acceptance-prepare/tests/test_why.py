import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import helpers
import build
import why

FENCE = "```"


def write(tmp, text, name="why.md"):
    p = Path(tmp) / name
    p.write_text(text, encoding="utf-8")
    return p


class LoadDomain(unittest.TestCase):
    def test_load_domain_returns_object(self):
        dom = why.load_domain(helpers.FIXTURES / "why-good.md")
        self.assertIn("figures", dom)
        self.assertIn("<svg", dom["figures"][0]["html"])

    def test_missing_file(self):
        with self.assertRaises(why.WhyError) as cm:
            why.load_domain(Path("/nonexistent/why.md"))
        self.assertIn("/nonexistent/why.md", str(cm.exception))

    def test_no_block(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = write(tmp, "# just prose\n" + FENCE + "json\n{}\n" + FENCE + "\n")
            with self.assertRaises(why.WhyError) as cm:
                why.load_domain(p)
        self.assertIn(str(p), str(cm.exception))
        self.assertIn("no ```json domain block", str(cm.exception))

    def test_invalid_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = write(tmp, FENCE + "json domain\n{nope}\n" + FENCE + "\n")
            with self.assertRaises(why.WhyError) as cm:
                why.load_domain(p)
        self.assertIn("not valid JSON", str(cm.exception))

    def test_two_blocks_is_error(self):
        block = FENCE + "json domain\n{}\n" + FENCE + "\n"
        with tempfile.TemporaryDirectory() as tmp:
            p = write(tmp, block + "\n" + block)
            with self.assertRaises(why.WhyError):
                why.load_domain(p)

    def test_non_object_block_is_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = write(tmp, FENCE + "json domain\n[1]\n" + FENCE + "\n")
            with self.assertRaises(why.WhyError):
                why.load_domain(p)


class Resolve(unittest.TestCase):
    def test_inline_domain_untouched(self):
        d = {"domain": {"figures": []}}
        self.assertEqual(build.resolve_domain(d, None), [])
        self.assertEqual(d["domain"], {"figures": []})

    def test_needs_base_dir(self):
        d = {"domain": {"file": "why.md"}}
        errs = build.resolve_domain(d, None)
        self.assertEqual(errs, ["domain.file needs the run-data file's location"])

    def test_non_string_file(self):
        errs = build.resolve_domain({"domain": {"file": 3}}, Path("."))
        self.assertEqual(len(errs), 1)
        self.assertIn("domain.file", errs[0])

    def test_absolute_path(self):
        d = {"domain": {"file": str(helpers.FIXTURES / "why-good.md")}}
        self.assertEqual(build.resolve_domain(d, Path("/elsewhere")), [])
        self.assertIn("figures", d["domain"])


class BuildWithFile(unittest.TestCase):
    def test_build_uses_domain_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out = helpers.run_build("family-why-file", tmp, extra_files=["why-good.md"])
            self.assertEqual(code, 0, out)
            html = (Path(tmp) / "out.html").read_text(encoding="utf-8")
        self.assertIn("Gross pay becomes net pay.", html)

    def _cli(self, tmp):
        """Run build.py on the family-why-file fixture in tmp; return (code, stdout, stderr)."""
        shutil.copy(helpers.FIXTURES / "family-why-file.json", Path(tmp) / "run.json")
        proc = subprocess.run(
            [sys.executable, str(helpers.SCRIPTS / "build.py"), str(Path(tmp) / "run.json"), str(Path(tmp) / "out.html")],
            capture_output=True, text=True, encoding="utf-8",
        )
        return proc.returncode, proc.stdout, proc.stderr

    def _assert_one_clean_error(self, code, out, err):
        self.assertEqual(code, 1, out + err)
        self.assertEqual(len([l for l in out.splitlines() if l.startswith("error: domain.file")]), 1, out)
        self.assertNotIn("Traceback", out + err)

    def test_missing_why_file_is_one_error_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._assert_one_clean_error(*self._cli(tmp))

    def test_why_file_without_block_is_one_error_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "why-good.md").write_text("# prose only\n", encoding="utf-8")
            code, out, err = self._cli(tmp)
            self._assert_one_clean_error(code, out, err)
            self.assertIn("no ```json domain block", out)


if __name__ == "__main__":
    unittest.main()
