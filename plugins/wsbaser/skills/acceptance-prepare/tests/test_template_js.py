import pathlib
import shutil
import subprocess
import tempfile
import unittest

TEMPLATE_JS = pathlib.Path(__file__).parent.parent / "assets" / "template.js.txt"


class TemplateJsTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_template_js_parses(self):
        with tempfile.TemporaryDirectory() as d:
            js = pathlib.Path(d) / "template.js"
            js.write_text(TEMPLATE_JS.read_text(encoding="utf-8"), encoding="utf-8")
            r = subprocess.run(["node", "--check", str(js)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
