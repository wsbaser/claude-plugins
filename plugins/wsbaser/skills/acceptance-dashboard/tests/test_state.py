import json
import tempfile
import unittest
from pathlib import Path

import helpers
from helpers import run_script
import state


class StateTests(unittest.TestCase):
    def test_load_absent_is_empty(self):
        with tempfile.TemporaryDirectory() as d:
            s = state.load(Path(d) / "nope.json")
        self.assertEqual(s, {"version": 1, "findings": {}, "snapshot": {}})

    def test_save_load_round_trip(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "a" / "b" / "state.json"
            s = state.decide(state.load(p), "F-1", "known", ticket="PAY-1", now="2026-01-01T00:00:00Z")
            state.save(p, s)
            self.assertEqual(state.load(p), s)
            self.assertNotIn(b"\r", p.read_bytes())

    def test_known_requires_ticket(self):
        s = state.load("/nonexistent/x.json")
        for t in ("", "   "):
            with self.assertRaises(state.StateError):
                state.decide(s, "F-1", "known", ticket=t)

    def test_dismissed_requires_reason(self):
        s = state.load("/nonexistent/x.json")
        for r in ("", " \t "):
            with self.assertRaises(state.StateError):
                state.decide(s, "F-1", "dismissed", reason=r)

    def test_open_clears_ticket_and_reason(self):
        s = state.decide(state.load("/nonexistent/x.json"), "F-1", "known", ticket="PAY-1")
        s = state.decide(s, "F-1", "open")
        self.assertEqual(s["findings"]["F-1"]["state"], "open")
        self.assertEqual(s["findings"]["F-1"]["ticket"], "")
        self.assertEqual(s["findings"]["F-1"]["reason"], "")

    def test_unknown_decision_raises(self):
        with self.assertRaises(state.StateError):
            state.decide(state.load("/nonexistent/x.json"), "F-1", "fixed")

    def test_unknown_state_in_file_raises(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "s.json"
            p.write_text(json.dumps({"version": 1, "snapshot": {},
                                     "findings": {"F-1": {"state": "fixed"}}}), encoding="utf-8")
            with self.assertRaises(state.StateError):
                state.load(p)

    def test_bad_json_and_version_raise(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "s.json"
            p.write_text("{nope", encoding="utf-8")
            with self.assertRaises(state.StateError):
                state.load(p)
            p.write_text('{"version": 2}', encoding="utf-8")
            with self.assertRaises(state.StateError):
                state.load(p)

    def test_snapshot_replaces_and_sorts(self):
        s = state.with_snapshot(state.load("/nonexistent/x.json"), "t1", ["b", "a"], {"pay/api": "r1"})
        s = state.with_snapshot(s, "t2", ["z", "c"], {"pay/ui": "r2"})
        self.assertEqual(s["snapshot"], {"generated": "t2", "findings": ["c", "z"],
                                         "families": {"pay/ui": "r2"}})

    def test_import_merges_and_replaces(self):
        s = state.decide(state.load("/nonexistent/x.json"), "F-1", "known", ticket="OLD", now="t0")
        s = state.decide(s, "F-2", "dismissed", reason="r", now="t0")
        doc = {"version": 1, "findings": {
            "F-1": {"state": "dismissed", "reason": "new", "updated": "t1"},
            "F-3": {"state": "known", "ticket": "PAY-3", "updated": "t1"}}}
        out = state.import_findings(s, doc)
        self.assertEqual(out["findings"]["F-1"]["state"], "dismissed")
        self.assertEqual(out["findings"]["F-1"]["ticket"], "")
        self.assertEqual(out["findings"]["F-2"], s["findings"]["F-2"])
        self.assertEqual(out["findings"]["F-3"]["ticket"], "PAY-3")

    def test_import_validates(self):
        s = state.load("/nonexistent/x.json")
        bad = [{"version": 1, "findings": {"F": {"state": "fixed"}}},
               {"version": 1, "findings": {"F": {"state": "known"}}},
               {"version": 1, "findings": {"F": {"state": "dismissed", "reason": " "}}},
               {"version": 2, "findings": {}}]
        for doc in bad:
            with self.assertRaises(state.StateError):
                state.import_findings(s, doc)

    def test_cli_import(self):
        with tempfile.TemporaryDirectory() as d:
            p, j = Path(d) / "state.json", Path(d) / "db.json"
            j.write_text(json.dumps({"version": 1, "findings": {
                "F-1": {"state": "known", "ticket": "PAY-9"}}}), encoding="utf-8")
            rc, _, _ = run_script("state.py", p, "import", j)
            self.assertEqual(rc, 0)
            self.assertEqual(state.load(p)["findings"]["F-1"]["ticket"], "PAY-9")
            j.write_text(json.dumps({"version": 1, "findings": {"F-1": {"state": "x"}}}), encoding="utf-8")
            rc, _, err = run_script("state.py", p, "import", j)
            self.assertEqual(rc, 1)
            self.assertTrue(err.startswith("error:"))

    def test_cli_decide_then_show(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "state.json"
            rc, _, _ = run_script("state.py", p, "decide", "F-1", "known", "--ticket", "PAY-12")
            self.assertEqual(rc, 0)
            rc, out, _ = run_script("state.py", p, "show")
            self.assertEqual(rc, 0)
            self.assertIn("PAY-12", out)
            rc, _, err = run_script("state.py", p, "decide", "F-1", "known")
            self.assertEqual(rc, 1)
            self.assertTrue(err.startswith("error:"))


if __name__ == "__main__":
    unittest.main()
