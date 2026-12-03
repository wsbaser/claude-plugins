import json
import shutil
import tempfile
import unittest
from pathlib import Path

from helpers import FIXTURES, run_script

CALL = {"method": "GET", "url": "/api/x", "status": 200, "ms": 12, "req": "", "res": "{}"}
CHECK = {"ok": True, "label": "gross", "got": "600000", "want": "600000"}


class StepLayers(unittest.TestCase):
    def setUp(self):
        self.wd = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.wd, True)
        shutil.copy(FIXTURES / "three-layer" / "run-data.json", self.wd / "run-data.json")

    def put(self, rel, content):
        p = self.wd / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            p.write_bytes(content)
        else:
            p.write_text(json.dumps(content), encoding="utf-8")

    def step(self, sid, *args):
        rc, out, err = run_script("step.py", self.wd, "r-1", sid, *args)
        p = self.wd / "results" / "steps" / f"{sid}.json"
        return rc, out, err, (json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None)

    def test_api_step_writes_no_clip(self):
        self.put("evidence/r-1/1.1.mp4", b"x")
        self.put("results/raw/1.1.json", {"ms": 4000, "checks": [CHECK], "calls": [CALL]})
        rc, out, err, r = self.step("1.1", "--layer", "api")
        self.assertEqual(rc, 0, err)
        self.assertNotIn("video", r)
        self.assertEqual(r["layer"], "api")
        self.assertEqual(r["status"], "pass")
        self.assertEqual(len(r["http"]), 1)
        self.assertNotIn("needs: actions", out)

    def test_layer_defaults_from_run_data(self):
        self.put("evidence/r-1/1.1.mp4", b"x")
        self.put("results/raw/1.1.json", {"ms": 4000, "checks": [CHECK], "calls": [CALL]})
        rc, out, err, r = self.step("1.1")
        self.assertEqual(rc, 0, err)
        self.assertEqual(r["layer"], "api")
        self.assertNotIn("video", r)

    def test_sql_step_tables_from_draft(self):
        table = {"title": "Row", "cols": ["Id"], "rows": [["7"]], "source": "SQL: SELECT Id FROM [{{SCHEMA}}].[X]"}
        self.put("results/drafts/1.2.json", {"checks": [CHECK], "tables": [table]})
        rc, out, err, r = self.step("1.2")
        self.assertEqual(rc, 0, err)
        self.assertTrue(r["tables"][0]["key"])
        self.assertEqual(r["tables"][0]["rows"], [["7"]])
        self.assertNotIn("video", r)
        self.assertEqual(r["status"], "pass")
        self.assertNotIn("needs: actions", out)

    def test_sql_step_without_sql_table_prints_needs(self):
        self.put("results/drafts/1.2.json", {"checks": [CHECK]})
        rc, out, err, r = self.step("1.2")
        self.assertIn("needs: tables", out)
        self.assertIn("api.py sql", out)

    def test_api_step_calls_from_draft(self):
        call = dict(CALL, res='{"password": "x"}')
        self.put("results/drafts/1.1.json", {"checks": [CHECK], "calls": [call]})
        rc, out, err, r = self.step("1.1")
        self.assertEqual(rc, 0, err)
        self.assertIn("[redacted]", r["http"][0]["res"])
        self.assertNotIn('"x"', r["http"][0]["res"])
        self.assertNotIn("calls", r)

    def test_draft_http_wins_and_is_redacted(self):
        e = dict(CALL, res='{"password": "x"}', req="Authorization: Bearer abc.def")
        self.put("results/raw/1.1.json", {"checks": [CHECK], "calls": [CALL, CALL]})
        self.put("results/drafts/1.1.json", {"http": [e]})
        rc, out, err, r = self.step("1.1")
        self.assertEqual(rc, 0, err)
        self.assertEqual(len(r["http"]), 1)
        self.assertIn("[redacted]", r["http"][0]["res"])
        self.assertNotIn('"x"', r["http"][0]["res"])
        self.assertNotIn("abc.def", r["http"][0]["req"])
        self.assertEqual(r["http"][0]["status"], 200)

    def step_text(self, sid):
        return (self.wd / "results" / "steps" / f"{sid}.json").read_text(encoding="utf-8")

    def test_draft_http_nested_header_dropped(self):
        e = dict(CALL, headers={"Authorization": "Bearer tok-nested-1234567890"},
                 extra={"deep": {"token": "tok-deep-1234567890"}}, req={"password": "pw-in-dict"})
        self.put("results/drafts/1.1.json", {"checks": [CHECK], "http": [e]})
        rc, out, err, r = self.step("1.1")
        self.assertEqual(rc, 0, err)
        h = r["http"][0]
        self.assertNotIn("headers", h)
        self.assertNotIn("extra", h)
        self.assertEqual(set(h) - {"method", "url", "status", "ms", "req", "res", "full", "key", "ok"}, set())
        text = self.step_text("1.1")
        for secret in ("tok-nested", "tok-deep", "pw-in-dict"):
            self.assertNotIn(secret, text)
        self.assertEqual(h["status"], 200)

    def test_url_query_secrets_redacted(self):
        url = "/api/x?page=2&access_token=abc123&Code=xyz789&apikey=k1k1#top"
        self.put("results/raw/1.1.json", {"checks": [CHECK], "calls": [dict(CALL, url=url)]})
        self.put("results/drafts/1.1.json", {"calls": [dict(CALL, url="/api/y?refresh_token=rrr999")]})
        rc, out, err, r = self.step("1.1")
        self.assertEqual(rc, 0, err)
        self.assertEqual(r["http"][0]["url"], "/api/x?page=2&access_token=[redacted]&Code=[redacted]&apikey=[redacted]#top")
        self.assertEqual(r["http"][1]["url"], "/api/y?refresh_token=[redacted]")
        self.put("results/drafts/1.1.json", {"http": [dict(CALL, url="https://dev.x/api?token=ttt555&q=1")]})
        rc, out, err, r = self.step("1.1")
        self.assertEqual(rc, 0, err)
        self.assertEqual(r["http"][0]["url"], "https://dev.x/api?token=[redacted]&q=1")
        text = self.step_text("1.1")
        for secret in ("abc123", "xyz789", "k1k1", "rrr999", "ttt555"):
            self.assertNotIn(secret, text)

    def test_api_step_without_call_prints_needs(self):
        self.put("results/drafts/1.1.json", {"checks": [CHECK]})
        rc, out, err, r = self.step("1.1")
        self.assertIn("needs: http", out)

    def test_ui_step_unchanged(self):
        self.put("evidence/r-1/2.1.mp4", b"x")
        self.put("results/raw/2.1.json", {"ms": 3000, "checks": [CHECK]})
        rc, out, err, r = self.step("2.1")
        self.assertEqual(rc, 0, err)
        self.assertEqual(r["video"], {"src": "evidence/r-1/2.1.mp4", "dur": 3.0})
        self.assertEqual(r["layer"], "ui")

    def test_layer_mismatch_is_error(self):
        rc, out, err, r = self.step("1.1", "--layer", "ui")
        self.assertNotEqual(rc, 0)
        self.assertIn("error:", out + err)
        self.assertIn("layer", out + err)
        self.assertIsNone(r)

    def test_step_without_layer_is_ui(self):
        p = self.wd / "run-data.json"
        data = json.loads(p.read_text(encoding="utf-8"))
        for s in data["steps"]:
            if s["id"] == "2.1":
                del s["layer"]
        p.write_text(json.dumps(data), encoding="utf-8")
        rc, out, err, r = self.step("2.1")
        self.assertEqual(rc, 0, err)
        self.assertEqual(r["layer"], "ui")

    def test_backend_defaults_to_real(self):
        self.put("results/raw/1.1.json", {"checks": [CHECK], "calls": [CALL]})
        rc, out, err, r = self.step("1.1")
        self.assertEqual(rc, 0, err)
        self.assertEqual(r["backend"], {"request": "real", "setup": "real"})
        self.assertIn("request real, setup real", out)

    def test_mock_workaround_without_backend_needs_it(self):
        self.put("results/run.json", {"workarounds": [{"name": "stub", "what": "answers GET /x", "kind": "mock"}]})
        self.put("results/raw/1.1.json", {"checks": [CHECK], "calls": [CALL]})
        self.put("results/drafts/1.1.json", {"workarounds": ["stub"]})
        rc, out, err, r = self.step("1.1")
        self.assertEqual(rc, 0, err)
        self.assertNotIn("backend", r)
        self.assertIn("needs: backend", out)

    def test_patch_workaround_keeps_real(self):
        self.put("results/run.json", {"workarounds": [{"name": "fill", "what": "fills a field", "kind": "patch"}]})
        self.put("results/raw/1.1.json", {"checks": [CHECK], "calls": [CALL]})
        self.put("results/drafts/1.1.json", {"workarounds": ["fill"]})
        rc, out, err, r = self.step("1.1")
        self.assertEqual(r["backend"], {"request": "real", "setup": "real"})

    def test_mocked_backend_from_draft(self):
        b = {"request": "mocked", "setup": "real", "why": "Dev answers 500 on activate.", "mocks": {"request": ["GET /x -> 1"]}}
        self.put("results/raw/1.1.json", {"checks": [CHECK], "calls": [CALL]})
        self.put("results/drafts/1.1.json", {"backend": b})
        rc, out, err, r = self.step("1.1")
        self.assertEqual(r["backend"], b)
        self.assertNotIn("needs: backend", out)

    def test_workaround_without_kind_needs_backend(self):
        self.put("results/run.json", {"workarounds": [{"name": "stub", "what": "answers GET /x"}]})
        self.put("results/raw/1.1.json", {"checks": [CHECK], "calls": [CALL]})
        self.put("results/drafts/1.1.json", {"workarounds": ["stub"]})
        rc, out, err, r = self.step("1.1")
        self.assertNotIn("backend", r)
        self.assertIn("needs: backend", out)

    def test_backend_record_is_redacted(self):
        b = {"request": "mocked", "setup": "real", "why": "token Bearer abc.def.ghi leaked",
             "mocks": {"request": ['GET /x -> {"password": "hunter2"}']}}
        self.put("results/raw/1.1.json", {"checks": [CHECK], "calls": [CALL]})
        self.put("results/drafts/1.1.json", {"backend": b})
        rc, out, err, r = self.step("1.1")
        self.assertNotIn("hunter2", json.dumps(r["backend"]))
        self.assertNotIn("abc.def.ghi", r["backend"]["why"])

    def test_mocked_backend_without_why_needs_it(self):
        self.put("results/raw/1.1.json", {"checks": [CHECK], "calls": [CALL]})
        self.put("results/drafts/1.1.json", {"backend": {"request": "real", "setup": "mocked"}})
        rc, out, err, r = self.step("1.1")
        self.assertIn("needs: backend.why", out)
        self.assertIn("needs: backend.mocks.setup", out)


if __name__ == "__main__":
    unittest.main()
