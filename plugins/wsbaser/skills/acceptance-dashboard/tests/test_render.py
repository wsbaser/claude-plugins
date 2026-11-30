import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import helpers
from helpers import FIXTURES, SKILL_DIR, run_script
import golden
import render
import rollup
import state

TEMPLATE = SKILL_DIR / "assets" / "template.html"
MARKER = render.MARKER
NOW = "2026-11-30T12:00:00Z"


def payload(html):
    """The JSON text assigned to window.__DASHBOARD__ in the rendered page."""
    m = re.search(r"window\.__DASHBOARD__ = (.*?);\n", html, re.S)
    assert m, "no window.__DASHBOARD__ assignment"
    return m.group(1)


def decode(js_text):
    """Parse the payload the way the page does. `<\\!--` is a JS string escape (it reads as
    `<!--`) but not a JSON one, so undo it before json.loads; everything else is plain JSON."""
    return json.loads(js_text.replace("<\\!--", "<!--"))


def scripts(html):
    return re.findall(r"<script[^>]*>(.*?)</script>", html, re.S)


MINI = "<html><body><script>\nwindow.__DASHBOARD__ = " + MARKER + ";\n</script></body></html>"


class RenderTests(unittest.TestCase):
    def test_marker_replaced_once(self):
        d = {"module": "payroll", "findings": []}
        out = render.render(d, MINI)
        self.assertNotIn(MARKER, out)
        self.assertIn("window.__DASHBOARD__ = ", out)
        self.assertEqual(decode(payload(out)), d)

    def test_dangerous_strings_escaped(self):
        nasty = "</script><!--    "
        d = {"findings": [{"id": "x", "actual": nasty}]}
        out = render.render(d, MINI)
        body = scripts(out)
        self.assertEqual(len(body), 1)
        for raw in ("</", "<!--", " ", " "):
            self.assertNotIn(raw, body[0])
        self.assertEqual(decode(payload(out))["findings"][0]["actual"], nasty)

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_dangerous_strings_round_trip_in_js(self):
        nasty = "</script><!--     \"quoted\" \\"
        out = render.render({"actual": nasty}, MINI)
        with tempfile.TemporaryDirectory() as d:
            js = Path(d) / "page.js"
            js.write_text("var window = {};\n" + scripts(out)[0]
                          + "\nprocess.stdout.write(JSON.stringify(window.__DASHBOARD__));\n",
                          encoding="utf-8")
            r = subprocess.run(["node", str(js)], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(json.loads(r.stdout)["actual"], nasty)

    def test_missing_or_duplicate_marker_raises(self):
        with self.assertRaises(ValueError):
            render.render({}, "<script>window.__DASHBOARD__ = null;</script>")
        with self.assertRaises(ValueError):
            render.render({}, MINI + MINI)

    def test_template_has_sections(self):
        src = TEMPLATE.read_text(encoding="utf-8")
        positions = []
        for sid in ("summary", "matrix", "new", "findings", "golden", "warnings"):
            m = re.search(r'id="%s"' % sid, src)
            self.assertIsNotNone(m, sid)
            positions.append(m.start())
        self.assertEqual(positions, sorted(positions), "sections out of order")
        for needle in ("Copy bug draft", "Copy state JSON", "dashboard-state.json",
                       "function loadState", "function saveDecision",
                       "known needs a ticket", "dismissed needs a reason"):
            self.assertIn(needle, src)
        self.assertEqual(src.count(MARKER), 1)
        low = src.lower()
        for banned in ("ji" + "ra", "ticket creation", "create ticket", "file a ticket", "createissue"):
            self.assertNotIn(banned, low)

    def test_template_has_no_external_requests(self):
        src = TEMPLATE.read_text(encoding="utf-8")
        self.assertNotRegex(src, r'<(script|link|img)[^>]+(src|href)="https?:')
        self.assertNotIn("fetch(", src)
        self.assertIn("prefers-color-scheme", src)

    def test_template_never_injects_html(self):
        src = TEMPLATE.read_text(encoding="utf-8")
        self.assertNotIn("innerHTML", src)
        self.assertNotIn("insertAdjacentHTML", src)
        self.assertNotIn("document.write", src)

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_template_js_parses(self):
        body = scripts(TEMPLATE.read_text(encoding="utf-8"))
        self.assertTrue(body)
        with tempfile.TemporaryDirectory() as d:
            js = Path(d) / "template.js"
            js.write_text("\n".join(body), encoding="utf-8")
            r = subprocess.run(["node", "--check", str(js)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)

    def run_text_helpers(self, expr):
        """Evaluate `expr` against window.DashboardText (the template's pure helpers) under node."""
        m = re.search(r'<script id="dashboard-text">(.*?)</script>', TEMPLATE.read_text(encoding="utf-8"), re.S)
        self.assertIsNotNone(m, "no dashboard-text script block")
        with tempfile.TemporaryDirectory() as d:
            js = Path(d) / "helpers.js"
            js.write_text("var window = {};\n" + m.group(1) + "\nvar T = window.DashboardText;\n"
                          + "process.stdout.write(JSON.stringify(" + expr + "));\n", encoding="utf-8")
            r = subprocess.run(["node", str(js)], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r.returncode, 0, r.stderr)
            return json.loads(r.stdout)

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_evidence_objects_render_as_text_and_links(self):
        f = {"id": "x", "evidence": [
            {"step": "3.2", "kind": "check", "label": "Total matches"},
            {"step": "3.2", "kind": "shot", "src": "https://claude.ai/artifact/aaa#s"},
            {"step": "4", "kind": "http", "label": "GET /api/x", "src": "javascript:alert(1)"},
            {"step": "5", "kind": "shot", "src": "shots/5.png"}]}
        items = self.run_text_helpers("T.evidenceItems(%s)" % json.dumps(f))
        self.assertEqual(items, [
            {"text": "step 3.2 check Total matches", "href": None},
            {"text": "step 3.2 shot https://claude.ai/artifact/aaa#s", "href": "https://claude.ai/artifact/aaa#s"},
            {"text": "step 4 http GET /api/x", "href": None},
            {"text": "step 5 shot shots/5.png", "href": None}])
        draft = self.run_text_helpers("T.bugDraftText(%s)" % json.dumps(f))
        ev_line = next(l for l in draft.splitlines() if l.startswith("Evidence: "))
        self.assertEqual(ev_line, "Evidence: step 3.2 check Total matches; step 3.2 shot "
                         "https://claude.ai/artifact/aaa#s; step 4 http GET /api/x; step 5 shot shots/5.png")
        self.assertNotIn("{", draft)

    def test_store_line_follows_runtime_store(self):
        src = TEMPLATE.read_text(encoding="utf-8")
        self.assertIn('(this page only until you copy it)', src)
        self.assertNotIn("D.stateStore", src)
        self.assertIn('<button type="button" id="copy-state" hidden>', src)

    def test_end_to_end_render_of_rollup_fixture(self):
        fix = FIXTURES / "rollup"
        d = rollup.roll_up((fix / "catalogue.md").read_text(encoding="utf-8"), fix / "results",
                           golden.load(), state.load(fix / "state.json"), "payroll", NOW)
        out = render.render(d, TEMPLATE.read_text(encoding="utf-8"))
        self.assertTrue(out.strip())
        self.assertIn("<section", out)
        self.assertIn("b-step-1.4", out)
        self.assertEqual(decode(payload(out)), json.loads(json.dumps(d)))


class RenderCliTests(unittest.TestCase):
    def test_cli_writes_out_file(self):
        with tempfile.TemporaryDirectory() as t:
            src = Path(t) / "dashboard.json"
            src.write_text(json.dumps({"module": "payroll", "findings": []}), encoding="utf-8")
            out = Path(t) / "dashboard.html"
            code, stdout, stderr = run_script("render.py", src, "--out", out)
            self.assertEqual(code, 0, stderr)
            self.assertIn("window.__DASHBOARD__ = ", out.read_text(encoding="utf-8"))

    def test_cli_stdout_and_bad_json(self):
        with tempfile.TemporaryDirectory() as t:
            src = Path(t) / "dashboard.json"
            src.write_text("{}", encoding="utf-8")
            code, stdout, _ = run_script("render.py", src)
            self.assertEqual(code, 0)
            self.assertIn("window.__DASHBOARD__ = {}", stdout)
            src.write_text("{nope", encoding="utf-8")
            code, _, stderr = run_script("render.py", src)
            self.assertEqual(code, 2)
            self.assertIn("error:", stderr)


if __name__ == "__main__":
    unittest.main()
