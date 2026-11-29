import tempfile
import unittest

import helpers
import build
import family_checks

TEMPLATE_JS = (helpers.SKILL_DIR / "assets" / "template.js.txt").read_text(encoding="utf-8")
TEMPLATE_HTML = (helpers.SKILL_DIR / "assets" / "template.html").read_text(encoding="utf-8")
WARN = "numeric Expect without oracle"


def oracle_warnings(d):
    return [w for w in build.validate(d)[1] if WARN in w]


class Oracle(unittest.TestCase):
    def test_is_numeric(self):
        for t in ("186 444", "186444", "4 %", "1.234,5", "-5", "113952 kr"):
            self.assertTrue(family_checks.is_numeric(t), t)
        for t in ("200 OK", "AT1", "Lines[code=100].Amount", ""):
            self.assertFalse(family_checks.is_numeric(t), t)

    def test_family_good_has_no_oracle_warning(self):
        self.assertEqual(oracle_warnings(helpers.load("family-good")), [])

    def test_numeric_without_oracle_warns(self):
        d = helpers.load("family-numeric-no-oracle")
        ws = oracle_warnings(d)
        self.assertEqual(len(ws), 1)
        self.assertIn("0.3", ws[0])
        with tempfile.TemporaryDirectory() as tmp:
            code, out = helpers.run_build("family-numeric-no-oracle", tmp)
        self.assertEqual(code, 0)
        self.assertIn("warning: key row", out)

    def test_one_warning_per_row(self):
        d = helpers.load("family-numeric-no-oracle")
        d["key"]["rows"][0]["items"].append({"text": "5"})
        d["key"]["cols"].append("Tax")
        d["key"]["colAc"].append("AC2")
        self.assertEqual(len(oracle_warnings(d)), 1)

    def test_row_oracle_covers_items(self):
        d = helpers.load("family-numeric-no-oracle")
        d["key"]["rows"][0]["oracle"] = "rsk-2026#1"
        self.assertEqual(oracle_warnings(d), [])

    def test_item_level_oracle_overrides_row(self):
        d = helpers.load("family-numeric-no-oracle")
        d["key"]["rows"][0]["items"][0]["oracle"] = "rsk-2026#1"
        self.assertEqual(oracle_warnings(d), [])

    def test_field_value_numeric_warns(self):
        d = helpers.load("family-numeric-no-oracle")
        d["data"] = {"groups": [{"title": "G", "fields": [{"k": "gross", "value": "600 000"}]}]}
        d["key"]["rows"][0]["items"] = [{"v": "gross"}]
        self.assertEqual(len(oracle_warnings(d)), 1)

    def test_blank_oracle_is_error(self):
        for bad in ("", "  ", 5):
            d = helpers.load("family-good")
            d["key"]["rows"][0]["oracle"] = bad
            self.assertIn("key row '0.3': oracle must be a non-empty string", build.validate(d)[0])
            d = helpers.load("family-good")
            d["key"]["rows"][0]["items"][0]["oracle"] = bad
            self.assertIn("key row '0.3': oracle must be a non-empty string", build.validate(d)[0])

    def test_ticket_page_never_gets_oracle_warning(self):
        d = helpers.load("ticket-good")
        sid = d["steps"][0]["id"]
        d["key"] = {"cols": ["Gross"], "rows": [{"step": sid, "context": "x", "items": [{"text": "186 444"}]}]}
        self.assertNotIn("scope", d["meta"])
        self.assertEqual(oracle_warnings(d), [])

    def test_template_shows_oracle(self):
        self.assertIn(".oracle", TEMPLATE_JS)
        self.assertIn("orc", TEMPLATE_JS)
        self.assertIn(".orc", TEMPLATE_HTML)


if __name__ == "__main__":
    unittest.main()
