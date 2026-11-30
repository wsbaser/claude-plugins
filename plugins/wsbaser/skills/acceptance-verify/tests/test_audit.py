import json
import shutil
import tempfile
import unittest
from pathlib import Path

from helpers import run_script
from audit import grade_step, summarize, audit_workdir
from audit_fixtures import clean_api_step, clean_ui_step, run


def codes(result):
    return [r["code"] for r in result["reasons"]]


class GradeStep(unittest.TestCase):
    def test_clean_ui_step_is_valid(self):
        res = grade_step(clean_ui_step(), run(), contract_enforced=True)
        self.assertEqual(res["grade"], "valid")
        self.assertEqual(res["reasons"], [])

    def test_asserted_pass_without_pair_is_invalid(self):
        for checks in ([], [{"what": "x", "ok": True}]):
            res = grade_step(clean_ui_step(checks=checks), run(), True)
            self.assertEqual(res["grade"], "invalid")
            self.assertIn("no-pair", codes(res))

    def test_some_checks_without_pair_is_weak(self):
        checks = [{"what": "x", "expected": "1", "actual": "1", "ok": True}, {"what": "y", "ok": True}]
        res = grade_step(clean_ui_step(checks=checks), run(), True)
        self.assertEqual(res["grade"], "weak")
        self.assertEqual(codes(res), ["partial-pair"])

    def test_failed_asserted_step_is_not_no_pair(self):
        checks = [{"what": "x", "expected": "1", "actual": "2", "ok": False}]
        res = grade_step(clean_ui_step(status="fail", checks=checks), run(), True)
        self.assertNotIn("no-pair", codes(res))
        res = grade_step(clean_ui_step(status="fail", checks=[{"what": "x", "ok": False}]), run(), True)
        self.assertNotIn("no-pair", codes(res))

    def test_shot_outside_window_is_invalid(self):
        res = grade_step(clean_ui_step(shots=[{"at": "2026-11-01T15:30:00Z"}]), run(), True)
        self.assertEqual(res["grade"], "invalid")
        self.assertIn("shot-outside-window", codes(res))
        res = grade_step(clean_ui_step(shots=[{"at": "2026-11-01T15:21:09Z"}]), run(), True)
        self.assertEqual(res["grade"], "valid")

    def test_step_without_clock_skips_window_check(self):
        step = clean_ui_step()
        del step["started"], step["ms"]
        self.assertEqual(grade_step(step, run(), True)["grade"], "valid")

    def test_proof_shot_without_timestamp_is_weak(self):
        res = grade_step(clean_ui_step(shots=[{"src": "a.png"}]), run(), True)
        self.assertEqual(res["grade"], "weak")
        self.assertIn("no-timestamp", codes(res))

    def test_ui_requests_not_contract_checked(self):
        step = clean_ui_step()
        del step["contractChecked"]
        weak = grade_step(step, run(), contract_enforced=False)
        self.assertEqual(weak["grade"], "weak")
        self.assertIn("not-contract-checked", codes(weak))
        strict = grade_step(step, run(), contract_enforced=True)
        self.assertEqual(strict["grade"], "invalid")
        self.assertIn("not-contract-checked", codes(strict))
        self.assertEqual(grade_step(clean_api_step(), run(), True)["grade"], "valid")

    def test_record_without_run_suffix_is_invalid(self):
        res = grade_step(clean_ui_step(records=[{"label": "Journal 4", "kind": "created"}]), run(), True)
        self.assertEqual(res["grade"], "invalid")
        self.assertIn("foreign-record", codes(res))
        mine = clean_ui_step(records=[{"label": "Journal AT-7f3-4", "kind": "created"}])
        self.assertEqual(grade_step(mine, run(suffix="AT-7f3"), True)["grade"], "valid")
        res = grade_step(clean_ui_step(), run(suffix="AT-7f3"), True)
        self.assertEqual(res["grade"], "invalid")
        existing = clean_ui_step(records=[{"label": "Journal 4", "kind": "existing"}])
        self.assertEqual(grade_step(existing, run(), True)["grade"], "valid")

    def test_dropped_clip_is_weak(self):
        res = grade_step(clean_ui_step(clipDropped="decode error"), run(), True)
        self.assertEqual(res["grade"], "weak")
        self.assertIn("clip-dropped", codes(res))

    def test_credential_in_step_is_invalid(self):
        for text in ('{"access_token": "abc123xyz"}', "Bearer eyJhbGciOiJIUzI1NiJ9",
                     "eyJhbGciOiJIUzI1.eyJzdWIiOiIxMjM0.SflKxwRJSMeKKF2QT4",
                     "AKIAIOSFODNN7EXAMPLE", "/cb?code=abc123&x=1"):
            step = clean_ui_step()
            step["http"][0]["res"] = text
            res = grade_step(step, run(), True)
            self.assertEqual(res["grade"], "invalid", text)
            self.assertIn("credential", codes(res), text)
            self.assertNotIn(text, json.dumps(res))
        res = grade_step(clean_ui_step(), run(), True, evidence_texts=['{"password":"hunter2"}'])
        self.assertEqual(res["grade"], "invalid")
        self.assertIn("credential", codes(res))
        self.assertNotIn("hunter2", json.dumps(res))

    def test_redacted_values_are_not_credentials(self):
        for text in ('{"access_token": "[redacted]"}', "Bearer [redacted]", "[email]", "/cb?code=[redacted]"):
            step = clean_ui_step()
            step["http"][0]["res"] = text
            self.assertEqual(grade_step(step, run(), True)["grade"], "valid", text)

    def test_credential_under_a_secret_key_is_invalid(self):
        cases = [{"values": {"password": "hunter2"}}, {"headers": {"Cookie": "sid=abc123"}},
                 {"headers": {"Authorization": "Basic dXNlcjpwYXNz"}}, {"headers": {"authorization": "Token abc"}},
                 {"client_secret": "zzz"}]
        for extra in cases:
            step = clean_ui_step()
            step["http"][0].update(extra)
            res = grade_step(step, run(), True)
            self.assertEqual(res["grade"], "invalid", extra)
            self.assertIn("credential", codes(res), extra)
            leaked = json.dumps(list(extra.values())[0]).split('"')[-2]
            self.assertNotIn(leaked, json.dumps(res))
        res = grade_step(clean_ui_step(), run(), True, evidence_texts=['{"headers": {"Cookie": "sid=abc123"}}'])
        self.assertEqual(res["grade"], "invalid")
        step = clean_ui_step()
        step["http"][0]["res"] = "Authorization: Basic dXNlcjpwYXNz"
        self.assertEqual(grade_step(step, run(), True)["grade"], "invalid")

    def test_redacted_secret_keys_stay_valid(self):
        for extra in ({"values": {"password": "[redacted]"}}, {"headers": {"Cookie": "[redacted]", "Authorization": "Bearer [redacted]"}},
                      {"values": {"password": ""}}):
            step = clean_ui_step()
            step["http"][0].update(extra)
            self.assertEqual(grade_step(step, run(), True)["grade"], "valid", extra)

    def test_code_field_is_not_a_credential_key(self):
        step = clean_ui_step()
        step["values"] = {"code": "E-1042"}
        step["http"][0]["res"] = '{"code": "E-1042"}'
        self.assertEqual(grade_step(step, run(), True)["grade"], "valid")
        for key in ("password", "token"):
            step = clean_ui_step()
            step["values"] = {key: "abc123"}
            self.assertEqual(grade_step(step, run(), True)["grade"], "invalid", key)
        step = clean_ui_step()
        step["http"][0]["res"] = "/cb?code=abc123"
        self.assertEqual(grade_step(step, run(), True)["grade"], "invalid")

    def test_expected_zero_or_false_counts_as_a_pair(self):
        for exp in (0, False, "0"):
            res = grade_step(clean_ui_step(checks=[{"what": "x", "expected": exp, "actual": exp, "ok": True}]), run(), True)
            self.assertEqual(res["grade"], "valid", exp)
        for exp in (None, ""):
            res = grade_step(clean_ui_step(checks=[{"what": "x", "expected": exp, "actual": "1", "ok": True}]), run(), True)
            self.assertIn("no-pair", codes(res))

    def test_blocked_and_skip_steps_are_valid(self):
        for step in ({"id": "3.1", "status": "blocked", "needs": "2.1"}, {"id": "3.2", "status": "skip"}):
            res = grade_step(step, run(), True)
            self.assertEqual(res["grade"], "valid")

    def test_worst_grade_wins_and_all_reasons_listed(self):
        res = grade_step(clean_ui_step(checks=[], clipDropped="x"), run(), True)
        self.assertEqual(res["grade"], "invalid")
        self.assertEqual(set(codes(res)), {"no-pair", "clip-dropped"})


class Summarize(unittest.TestCase):
    def test_counts_and_not_a_pass(self):
        steps = {"1.1": {"audit": {"grade": "valid"}}, "2.1": {"audit": {"grade": "invalid"}},
                 "2.2": {"audit": {"grade": "weak"}}}
        s = summarize(steps)
        self.assertEqual(s, {"valid": 1, "weak": 1, "invalid": 1, "notAPass": True, "invalidSteps": ["2.1"]})

    def test_steps_without_audit_are_ignored(self):
        s = summarize({"1.1": {"status": "pass"}, "1.2": {"audit": {"grade": "weak"}}})
        self.assertEqual((s["valid"], s["weak"], s["invalid"]), (0, 1, 0))

    def test_all_valid_is_a_pass(self):
        s = summarize({"1.1": {"audit": {"grade": "valid"}}})
        self.assertFalse(s["notAPass"])
        self.assertEqual(s["invalidSteps"], [])


class AuditWorkdir(unittest.TestCase):
    def setUp(self):
        self.wd = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.wd, True)
        (self.wd / "results" / "steps").mkdir(parents=True)

    def put(self, step):
        (self.wd / "results" / "steps" / f"{step['id']}.json").write_text(json.dumps(step), encoding="utf-8")

    def read(self, sid):
        return json.loads((self.wd / "results" / "steps" / f"{sid}.json").read_text(encoding="utf-8"))

    def test_writes_audit_into_each_step_file(self):
        self.put(clean_ui_step())
        self.put(clean_api_step(id="1.1", checks=[]))
        out = audit_workdir(self.wd, run(), contract_enforced=True)
        self.assertEqual(out["2.1"]["grade"], "valid")
        self.assertEqual(out["1.1"]["grade"], "invalid")
        self.assertEqual(self.read("1.1")["audit"]["grade"], "invalid")
        self.assertEqual(self.read("2.1")["audit"], {"grade": "valid", "reasons": []})

    def test_scans_evidence_files_and_uses_run_suffix(self):
        self.put(clean_ui_step(records=[{"label": "Journal AT-7f3-4", "kind": "created"}]))
        ev = self.wd / "evidence" / "r1"
        ev.mkdir(parents=True)
        (ev / "2.1-http-1.json").write_text('{"password": "hunter2"}', encoding="utf-8")
        out = audit_workdir(self.wd, run(suffix="AT-7f3"), True)
        self.assertEqual(out["2.1"]["grade"], "invalid")
        self.assertEqual([r["code"] for r in out["2.1"]["reasons"]], ["credential"])
        self.assertIn("2.1-http-1.json", out["2.1"]["reasons"][0]["text"])
        self.assertNotIn("hunter2", json.dumps(out))

    def test_scans_json_encoded_evidence_with_escaped_quotes(self):
        self.put(clean_ui_step())
        ev = self.wd / "evidence" / "r1"
        ev.mkdir(parents=True)
        (ev / "2.1-http-1.json").write_text(json.dumps('{"password": "hunter2"}'), encoding="utf-8")
        self.assertIn("\\\"", (ev / "2.1-http-1.json").read_text(encoding="utf-8"))
        out = audit_workdir(self.wd, run(), True)
        self.assertEqual([r["code"] for r in out["2.1"]["reasons"]], ["credential"])

    def test_cli_prints_grades_and_exits_zero(self):
        self.put(clean_ui_step(checks=[]))
        code, out, _ = run_script("audit.py", self.wd)
        self.assertEqual(code, 0)
        self.assertIn("2.1 [ui]: invalid", out)
        self.assertIn("no-pair", out)


if __name__ == "__main__":
    unittest.main()
