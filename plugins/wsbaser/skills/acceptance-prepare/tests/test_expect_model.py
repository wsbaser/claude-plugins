import copy
import unittest

import helpers
import build
import family_checks

TEMPLATE_JS = (helpers.SKILL_DIR / "assets" / "template.js.txt").read_text(encoding="utf-8")


def errs(d):
    return family_checks.check_expect(d)[0]


def with_expect(value, name="family-good"):
    d = copy.deepcopy(helpers.load(name))
    d["steps"][0]["expect"] = value
    return d, d["steps"][0]["id"]


class ExpectModel(unittest.TestCase):
    def test_valid_model_ok(self):
        d = helpers.load("family-good")
        self.assertTrue(any("expect" in s for s in d["steps"]))
        self.assertEqual(errs(d), [])
        self.assertEqual([e for e in build.validate(d)[0] if "expect" in e], [])

    def test_expect_string_is_error(self):
        d, sid = with_expect("x")
        self.assertEqual(errs(d), [f"step {sid}: expect must be an object"])

    def test_expect_list_is_error(self):
        d, sid = with_expect([])
        self.assertEqual(errs(d), [f"step {sid}: expect must be an object"])

    def test_expect_null_is_error(self):
        d, sid = with_expect(None)
        self.assertEqual(errs(d), [f"step {sid}: expect must be an object"])

    def test_model_list_is_error(self):
        d, sid = with_expect({"model": []})
        self.assertEqual(errs(d), [f"step {sid}: expect.model must be an object"])

    def test_model_missing_is_error(self):
        d, sid = with_expect({"oracle": "rsk-2026#x"})
        self.assertEqual(errs(d), [f"step {sid}: expect needs a model"])

    def test_blank_expect_oracle_is_error(self):
        d, sid = with_expect({"model": {"a": 1}, "oracle": "  "})
        self.assertEqual(errs(d), [f"step {sid}: expect.oracle must be a non-empty string"])

    def test_valid_on_ticket_page(self):
        d = copy.deepcopy(helpers.load("ticket-good"))
        d["steps"][0]["expect"] = {"model": {"a": 1}}
        self.assertEqual(errs(d), [])

    def test_wired_into_validate(self):
        d, sid = with_expect("x")
        self.assertIn(f"step {sid}: expect must be an object", build.validate(d)[0])

    def test_template_renders_model(self):
        self.assertIn("Expected state", TEMPLATE_JS)
        self.assertIn("s.expect", TEMPLATE_JS)


if __name__ == "__main__":
    unittest.main()
