import copy
import re
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from helpers import FIXTURES, run_script
from contract import CAPTURE_MAX, check_call, check_calls, find_service, load_schema, match_route

SCHEMA = FIXTURES / "contract" / "schema" / "demo.json"
REQUESTS = FIXTURES / "contract" / "requests"
PREVIEW = "POST /api/demo/payslips/42/preview"


def calls(name):
    return json.loads((REQUESTS / name).read_text(encoding="utf-8"))["calls"]


def preview(**changes):
    """Call 1 of valid.json with its body changed: a value of DROP removes the key."""
    call = copy.deepcopy(calls("valid.json")[0])
    body = json.loads(call["req"])
    for k, v in changes.items():
        if v is DROP:
            body.pop(k, None)
        else:
            body[k] = v
    call["req"] = json.dumps(body, indent=2)
    return call


def listing(url):
    return {"method": "GET", "url": url, "req": "", "status": 200, "res": "[]"}


DROP = object()


class Contract(unittest.TestCase):
    def setUp(self):
        self.schemas = load_schema(SCHEMA)

    def check(self, call):
        return check_call(self.schemas, call)

    def rules(self, call):
        return [v["rule"] for v in self.check(call)]

    def test_valid_fixture_has_no_violations(self):
        r = check_calls(self.schemas, calls("valid.json"))
        self.assertEqual(r["schema"], "demo.json")
        self.assertEqual(r["checked"], 2)
        self.assertEqual(r["violations"], [])
        self.assertEqual(r["unmatched"], ["GET /api/lookups/companies"])

    def test_misspelled_field(self):
        v = check_calls(self.schemas, calls("misspelled-field.json"))["violations"]
        self.assertEqual([x["rule"] for x in v], ["unknown-field", "missing-field"])
        self.assertEqual(v[0]["at"], "grosPay")
        self.assertEqual(
            v[0]["message"],
            PREVIEW + ': unknown field "grosPay" in PreviewPayslipRequest (did you mean "grossPay"?)',
        )
        self.assertEqual(v[0]["request"], PREVIEW)
        self.assertEqual(v[0]["route"], "POST api/demo/payslips/{employeeId:int}/preview")
        self.assertEqual(v[1]["at"], "grossPay")
        self.assertEqual(v[1]["expected"], "grossPay present")
        self.assertEqual(v[1]["actual"], "absent")
        self.assertEqual(
            v[1]["message"], PREVIEW + ': missing required field "grossPay" in PreviewPayslipRequest'
        )

    def test_enum_as_string(self):
        v = check_calls(self.schemas, calls("enum-as-string.json"))["violations"]
        self.assertEqual(len(v), 1)
        self.assertEqual(v[0]["rule"], "enum-as-string")
        self.assertEqual(v[0]["at"], "kind")
        self.assertEqual(v[0]["expected"], "1")
        self.assertEqual(v[0]["actual"], '"Bonus"')
        self.assertTrue(
            v[0]["message"].endswith('sends enum PayKind as the name "Bonus", expected its number (1)'),
            v[0]["message"],
        )

    def test_enum_name_not_a_member(self):
        v = self.check(preview(kind="Holiday"))
        self.assertEqual(len(v), 1)
        self.assertEqual(v[0]["expected"], "a number of PayKind")
        self.assertTrue(v[0]["message"].endswith('as the name "Holiday", expected its number'))

    def test_missing_query(self):
        v = check_calls(self.schemas, calls("missing-query.json"))["violations"]
        self.assertEqual(len(v), 1)
        self.assertEqual(v[0]["rule"], "missing-query")
        self.assertEqual(v[0]["at"], "?period")
        self.assertEqual(v[0]["expected"], "?period=…")
        self.assertEqual(v[0]["actual"], "absent")
        self.assertTrue(v[0]["message"].endswith('missing required query parameter "period"'))

    def test_wrong_type_nested_path(self):
        v = self.check(preview(lines=[{"code": "100", "amount": 600000}]))
        self.assertEqual(len(v), 1)
        self.assertEqual(v[0]["rule"], "wrong-type")
        self.assertEqual(v[0]["at"], "lines[0].code")
        self.assertEqual(v[0]["expected"], "integer")
        self.assertEqual(v[0]["actual"], "string")
        self.assertTrue(v[0]["message"].endswith('field "lines[0].code" is string, expected integer'))

    def test_float_for_integer_and_null_value_type(self):
        v = self.check(preview(lines=[{"code": 100.5, "amount": 600000}]))
        self.assertEqual([x["rule"] for x in v], ["wrong-type"])
        self.assertTrue(v[0]["message"].endswith("is number, expected integer"))
        v = self.check(preview(lines=[{"code": 100, "amount": None}]))
        self.assertEqual([x["rule"] for x in v], ["wrong-type"])
        self.assertTrue(v[0]["message"].endswith('field "lines[0].amount" is null, expected number'))
        self.assertEqual(self.check(preview(note=None)), [])

    def test_unknown_and_missing_nested_field(self):
        v = self.check(preview(lines=[{"cod": 100}]))
        self.assertEqual([x["rule"] for x in v], ["unknown-field", "missing-field"])
        self.assertEqual(v[0]["at"], "lines[0].cod")
        self.assertIn("in PayslipLine", v[0]["message"])
        self.assertEqual(v[1]["at"], "lines[0].code")

    def test_required_null_is_missing(self):
        v = self.check(preview(grossPay=None))
        self.assertEqual(len(v), 1)
        self.assertEqual(v[0]["rule"], "missing-field")
        self.assertEqual(v[0]["actual"], "null")

    def test_enum_value_out_of_range(self):
        v = self.check(preview(kind=7))
        self.assertEqual([x["rule"] for x in v], ["enum-value"])
        self.assertTrue(v[0]["message"].endswith('field "kind" is 7, not a value of enum PayKind'))
        self.assertEqual(self.rules(preview(currency="GBP")), ["enum-value"])
        self.assertEqual(self.check(preview(currency="isk")), [])
        self.assertEqual(self.check(preview(currency=0)), [])

    def test_query_enum_names_and_unknown_query(self):
        self.assertEqual(self.check(listing("/api/demo/payslips?period=2026-11&kind=Bonus&page=1")), [])
        self.assertEqual(self.check(listing("/api/demo/payslips?period=2026-11&kind=bonus&page=1")), [])
        v = self.check(listing("/api/demo/payslips?period=2026-11&kind=Holiday&page=1"))
        self.assertEqual([x["rule"] for x in v], ["enum-value"])
        self.assertEqual(v[0]["at"], "?kind")
        self.assertTrue(
            v[0]["message"].endswith('query parameter "kind" is "Holiday", not a value of enum PayKind'),
            v[0]["message"],
        )
        v = self.check(listing("/api/demo/payslips?period=2026-11&kind=7"))
        self.assertEqual([x["rule"] for x in v], ["enum-value"])
        v = self.check(listing("/api/demo/payslips?perod=2026-11&kind=1&page=1"))
        self.assertEqual([x["rule"] for x in v], ["unknown-query", "missing-query"])
        self.assertEqual(v[0]["at"], "?perod")
        self.assertTrue(
            v[0]["message"].endswith('unknown query parameter "perod" (did you mean "period"?)'),
            v[0]["message"],
        )

    def test_path_param_type(self):
        call = calls("valid.json")[0]
        call["url"] = "/api/demo/payslips/abc/preview?period=2026-11"
        v = self.check(call)
        self.assertEqual([x["rule"] for x in v], ["path-param-type"])
        self.assertEqual(v[0]["at"], "{employeeId}")
        self.assertEqual(v[0]["actual"], '"abc"')
        self.assertTrue(v[0]["message"].endswith('path parameter "employeeId" is "abc", expected integer'))

    def test_bad_body(self):
        call = calls("valid.json")[0]
        call["req"] = "not json"
        v = self.check(call)
        self.assertEqual([x["rule"] for x in v], ["bad-body"])
        self.assertEqual(v[0]["actual"], "not json")
        self.assertEqual(v[0]["expected"], "JSON body of PreviewPayslipRequest")
        self.assertTrue(v[0]["message"].endswith("request body is not JSON"))
        self.assertEqual(self.check(listing("/api/demo/payslips?period=2026-11")), [])

    def test_body_cut_by_capture_is_not_checked_but_recorded(self):
        # capture.js pretty-prints the body, then cuts it at CAPTURE_MAX chars with no marker.
        call = preview(note="x" * (CAPTURE_MAX + 10))
        call["req"] = call["req"][:CAPTURE_MAX]
        call["url"] = call["url"].replace("?period=2026-11", "")  # the query is still checked
        r = check_calls(self.schemas, [call, calls("valid.json")[1]])
        self.assertEqual([x["rule"] for x in r["violations"]], ["missing-query"])
        self.assertEqual(r["uncheckedBodies"], [PREVIEW])
        self.assertEqual(r["checked"], 2)
        # One char short of the limit is not a cut: still a bad body, and no uncheckedBodies key.
        call["req"] = call["req"][:CAPTURE_MAX - 1]
        r = check_calls(self.schemas, [call])
        self.assertEqual([x["rule"] for x in r["violations"]], ["missing-query", "bad-body"])
        self.assertNotIn("uncheckedBodies", r)

    def test_capture_max_matches_capture_js(self):
        js = (Path(__file__).resolve().parents[1] / "scripts" / "capture.js.txt").read_text(encoding="utf-8")
        self.assertIn(f"const MAX = {CAPTURE_MAX};", js)

    def test_absolute_and_prefixed_urls_match(self):
        for url in ("https://host:7001/api/demo/payslips?period=x", "/gw/api/demo/payslips?period=x"):
            m = match_route(self.schemas, "GET", url)
            self.assertIsNotNone(m, url)
            self.assertEqual(m[1]["path"], "api/demo/payslips")
        self.assertEqual(self.check(listing("https://host:7001/api/demo/payslips?period=x")), [])
        self.assertIsNone(match_route(self.schemas, "GET", "/api/demo/payslipsX"))
        self.assertIsNone(match_route(self.schemas, "DELETE", "/api/demo/payslips"))
        m = match_route(self.schemas, "POST", "/api/demo/payslips/a%20b/preview")
        self.assertEqual(m[2], {"employeeId": "a b"})

    def test_case_insensitive_names(self):
        call = preview(grossPay=DROP, GrossPay=600000)
        self.assertEqual(self.check(call), [])
        self.assertEqual(self.check(listing("/api/demo/payslips?Period=2026-11")), [])

    def test_redacted_value_is_not_type_checked(self):
        self.assertEqual(self.check(preview(hours="[redacted]")), [])
        self.assertEqual(self.check(preview(apiToken="[redacted]", lines=[{"code": "[redacted]"}])), [])
        for name in ("valid.json", "misspelled-field.json", "enum-as-string.json", "missing-query.json"):
            for v in check_calls(self.schemas, calls(name))["violations"]:
                self.assertNotIn("[redacted]", v["message"])
                self.assertNotIn("apiToken", v["message"])

    def test_query_value_url_decoded(self):
        self.assertEqual(self.check(listing("/api/demo/payslips?period=2026%2D11")), [])
        v = self.check(listing("/api/demo/payslips?period=2026-11&page=1%2E5"))
        self.assertEqual([x["rule"] for x in v], ["wrong-type"])
        self.assertEqual(v[0]["at"], "?page")
        self.assertTrue(v[0]["message"].endswith('query parameter "page" is number, expected integer'))

    def test_load_schema_dir_and_errors(self):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, True)
        shutil.copy(SCHEMA, d / "demo.json")
        shutil.copy(SCHEMA, d / "other.json")
        loaded = load_schema(d)
        self.assertEqual([s["_file"] for s in loaded], ["demo.json", "other.json"])
        self.assertEqual(check_calls(loaded, [])["schema"], "demo.json, other.json")
        bad = d / "v2.json"
        bad.write_text(json.dumps({"schemaVersion": 2, "routes": []}), encoding="utf-8")
        with self.assertRaises(ValueError) as cm:
            load_schema(bad)
        self.assertIn("v2.json", str(cm.exception))
        bad.write_text("{not json", encoding="utf-8")
        with self.assertRaises(ValueError) as cm:
            load_schema(d)
        self.assertIn("v2.json", str(cm.exception))

    def test_cli_exit_codes(self):
        rc, out, err = run_script("contract.py", SCHEMA, REQUESTS / "valid.json")
        self.assertEqual(rc, 0, err)
        self.assertTrue(out.rstrip().endswith("2 checked, 0 violations, 1 unmatched"), out)
        rc, out, err = run_script("contract.py", SCHEMA, REQUESTS / "misspelled-field.json")
        self.assertEqual(rc, 1, err)
        self.assertIn('"grosPay"', out)
        self.assertTrue(out.rstrip().endswith("2 checked, 2 violations, 1 unmatched"), out)

    def test_cli_accepts_list_and_result_wrapper(self):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, True)
        end = json.loads((REQUESTS / "valid.json").read_text(encoding="utf-8"))
        (d / "list.json").write_text(json.dumps(end["calls"]), encoding="utf-8")
        (d / "wrapped.json").write_text(json.dumps({"result": end}), encoding="utf-8")
        for name in ("list.json", "wrapped.json"):
            rc, out, err = run_script("contract.py", SCHEMA, d / name)
            self.assertEqual(rc, 0, err)
            self.assertTrue(out.rstrip().endswith("2 checked, 0 violations, 1 unmatched"), out)


class FindService(unittest.TestCase):
    FE = FIXTURES / "contract" / "fe"

    @staticmethod
    def route(method, path):
        schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
        return next(r for r in schema["routes"] if r["method"] == method and r["path"] == path)

    def line_of(self, where):
        rel, n = where.rsplit(":", 1)
        return (self.FE / rel).read_text(encoding="utf-8").splitlines()[int(n) - 1]

    def test_preview_route_names_the_service_using_the_constant(self):
        where = find_service(self.FE, self.route("POST", "api/demo/payslips/{employeeId:int}/preview"))
        self.assertRegex(where, r"^src/7c\.FrontEnd\.Infrastructure/Services/PayslipService\.cs:\d+$")
        self.assertIn("PreviewPayslip", self.line_of(where))

    def test_exact_template_beats_prefix(self):
        where = find_service(self.FE, self.route("GET", "api/demo/payslips"))
        self.assertRegex(where, r"^src/7c\.FrontEnd\.Infrastructure/Services/PayslipListService\.cs:\d+$")
        self.assertTrue(re.search(r"\bPayslips\b", self.line_of(where)), where)

    def test_literal_outside_infrastructure_is_ignored(self):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, True)
        decoy = self.FE / "src" / "7c.FrontEnd.Web" / "Pages" / "Decoy.cs"
        (d / "src" / "7c.FrontEnd.Web" / "Pages").mkdir(parents=True)
        shutil.copy(decoy, d / "src" / "7c.FrontEnd.Web" / "Pages" / "Decoy.cs")
        route = self.route("POST", "api/demo/payslips/{employeeId:int}/preview")
        self.assertIsNone(find_service(d, route))

    def test_unknown_route_is_none(self):
        self.assertIsNone(find_service(self.FE, {"method": "GET", "path": "api/other/x"}))


if __name__ == "__main__":
    unittest.main()
