import copy
import tempfile
import unittest

import helpers
import build

TEMPLATE_JS = (helpers.SKILL_DIR / "assets" / "template.js.txt").read_text(encoding="utf-8")
TEMPLATE_HTML = (helpers.SKILL_DIR / "assets" / "template.html").read_text(encoding="utf-8")


def errors_of(d):
    return build.validate(d)[0]


class ScopeLayer(unittest.TestCase):
    def test_family_good_has_no_errors(self):
        self.assertEqual(errors_of(helpers.load("family-good")), [])

    def test_scope_other_value_is_error(self):
        d = helpers.load("family-good")
        d["meta"]["scope"] = "series"
        self.assertIn("meta.scope must be 'ticket' or 'family'", errors_of(d))

    def test_family_without_family_id_is_error(self):
        d = helpers.load("family-good")
        del d["meta"]["family"]
        self.assertTrue(any(e.startswith("meta.family is required") for e in errors_of(d)))

    def test_family_id_must_be_module_colon_family(self):
        d = helpers.load("family-good")
        d["meta"]["family"] = "payroll"
        self.assertTrue(any(e.startswith("meta.family is required") for e in errors_of(d)))

    def test_family_without_ac_is_error(self):
        d = helpers.load("family-good")
        d["ac"] = {}
        for s in d["steps"]:
            s.pop("ac", None)
        d.get("key", {}).pop("colAc", None)
        self.assertIn("family page needs ac: the family's assertions", errors_of(d))

    def test_family_with_app_base_is_error(self):
        d = helpers.load("family-good")
        d["meta"]["appBase"] = "https://dev.example.com"
        self.assertIn("family page: meta.appBase must be empty; the environment is asked at run time", errors_of(d))

    def test_family_with_alias_is_error(self):
        d = helpers.load("family-good")
        d["meta"]["alias"] = "acme"
        self.assertIn("family page: meta.alias must be empty; the environment is asked at run time", errors_of(d))

    def test_ticket_page_with_app_base_and_alias_is_fine(self):
        d = helpers.load("ticket-good")
        d["meta"]["appBase"] = "https://dev.example.com"
        d["meta"]["alias"] = "acme"
        self.assertEqual(errors_of(d), [])

    def test_family_step_without_layer_is_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out = helpers.run_build("family-step-no-layer", tmp)
            self.assertEqual(code, 1, out)
            self.assertIn("layer is required on a family page", out)
            self.assertIn("step 0.2: layer is required on a family page (api, ui or sql)", out)

    def test_ticket_step_without_layer_is_fine(self):
        d = helpers.load("ticket-good")
        self.assertTrue(all("layer" not in s for s in d["steps"]))
        self.assertEqual(errors_of(d), [])

    def test_ticket_step_with_bad_layer_is_error(self):
        d = helpers.load("ticket-good")
        d["steps"][0]["layer"] = "db"
        sid = d["steps"][0]["id"]
        self.assertIn(f"step {sid}: layer 'db' is not one of api, ui, sql", errors_of(d))

    def test_ticket_good_unchanged_warnings(self):
        self.assertEqual(build.validate(helpers.load("ticket-good"))[1], [])

    def test_template_shows_layer_badge(self):
        self.assertIn("s.layer", TEMPLATE_JS)
        self.assertIn("layer-", TEMPLATE_JS)
        self.assertIn(".layer", TEMPLATE_HTML)


    def _result_warnings(self, step_result):
        errors, warnings = [], []
        build.validate_results({"run": {"id": "r-1"}, "steps": {"1.2": step_result}}, ["1.2"], set(),
                               None, (), errors, warnings)
        return [w for w in warnings if "nothing to look at" in w]

    def test_sql_pass_with_key_table_needs_no_shot(self):
        check = {"what": "gross", "expected": "600000", "actual": "600000", "ok": True}
        table = {"title": "Row", "cols": ["Id"], "rows": [["7"]], "source": "SQL: SELECT 1", "key": True}
        self.assertEqual(self._result_warnings({"status": "pass", "layer": "sql", "checks": [check],
                                                "tables": [table]}), [])
        unkeyed = dict(table)
        del unkeyed["key"]
        self.assertEqual(len(self._result_warnings({"status": "pass", "layer": "sql", "checks": [check],
                                                    "tables": [unkeyed]})), 1)
        self.assertEqual(len(self._result_warnings({"status": "pass", "checks": [check]})), 1)

if __name__ == "__main__":
    unittest.main()
