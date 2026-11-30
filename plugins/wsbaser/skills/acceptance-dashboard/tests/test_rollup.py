import json
import shutil
import tempfile
import unittest
from pathlib import Path

import helpers
from helpers import FIXTURES, run_script
import golden
import rollup
import state

FIX = FIXTURES / "rollup"
TRX = FIXTURES / "golden" / "results.trx"
GOLDEN = FIXTURES / "golden" / "Golden"
NOW = "2026-11-30T12:00:00Z"


def layer(dash, family, name):
    row = next(r for r in dash["matrix"] if r["family"] == family)
    return next(l for l in row["layers"] if l["layer"] == name)


def by_id(dash):
    return {f["id"]: f for f in dash["findings"]}


class RollupTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name) / "rollup"
        shutil.copytree(FIX, self.dir)
        self.results = self.dir / "results"
        self.catalogue = self.dir / "catalogue.md"
        self.state_path = self.dir / "state.json"

    def tearDown(self):
        self._tmp.cleanup()

    def roll(self, golden_result=None, st=None, catalogue_text=None):
        return rollup.roll_up(
            catalogue_text if catalogue_text is not None else self.catalogue.read_text(encoding="utf-8"),
            self.results,
            golden_result if golden_result is not None else golden.load(),
            st if st is not None else state.load(self.state_path),
            "payroll", NOW)

    def test_matrix_counts(self):
        d = self.roll()
        c = d["counts"]
        self.assertEqual(c["families"], 4)
        self.assertEqual(c["byStatus"], {"no code": 1, "open": 1, "prepared": 0, "run": 0, "signed": 2})
        self.assertEqual(layer(d, "tax-card-monthly-preview", "api")["state"], "fail")
        self.assertEqual(layer(d, "tax-card-monthly-preview", "ui")["state"], "no-evidence")
        self.assertEqual(layer(d, "overrides-reset", "api")["state"], "fail")
        self.assertEqual((c["signedNoEvidence"], c["signedFail"], c["signedPass"]), (1, 1, 0))
        for fam, status in (("journal", "open"), ("payroll-run", "no code")):
            row = next(r for r in d["matrix"] if r["family"] == fam)
            self.assertEqual(row["status"], status)
            self.assertTrue(row["layers"])
            for l in row["layers"]:
                self.assertEqual(l["state"], status)
                self.assertIsNone(l["audit"])
                self.assertIsNone(l["artifact"])
        self.assertEqual([l["layer"] for l in next(r for r in d["matrix"]
                                                   if r["family"] == "payroll-run")["layers"]], ["api", "ui"])
        self.assertEqual(d["module"], "payroll")
        self.assertEqual(d["generated"], NOW)
        self.assertEqual(d["stateStore"], "file")

    def test_ranking_order(self):
        d = self.roll()
        self.assertEqual([f["id"] for f in d["findings"]], ["b-step-1.4", "a-step-3.2", "c-step-5.1"])
        self.assertEqual(rollup.SEVERITY_RANK,
                         {"wrong money": 0, "wrong state": 1, "wrong message": 2, "cosmetic": 3})

    def test_state_applied_and_orphan(self):
        d = self.roll()
        f = by_id(d)
        self.assertEqual(f["c-step-5.1"]["state"], "dismissed")
        self.assertEqual(f["c-step-5.1"]["reason"], "Design accepts the offset")
        self.assertEqual(f["a-step-3.2"]["state"], "open")
        self.assertEqual(f["b-step-1.4"]["state"], "open")
        self.assertEqual([o["id"] for o in d["orphans"]], ["gone-1"])
        self.assertEqual(d["orphans"][0]["ticket"], "PAY-412")
        self.assertTrue(any("gone-1" in w for w in d["warnings"]))
        self.assertTrue(all(x["source"] == "acceptance" for x in d["findings"]))
        self.assertEqual(f["b-step-1.4"]["family"], "tax-card-monthly-preview")
        self.assertEqual(f["b-step-1.4"]["families"], ["tax-card-monthly-preview", "overrides-reset"])

    def test_newly_failing(self):
        d = self.roll()
        f = by_id(d)
        self.assertFalse(f["a-step-3.2"]["isNew"])
        self.assertTrue(f["b-step-1.4"]["isNew"])
        self.assertEqual(d["newlyFailing"]["findings"], ["b-step-1.4"])
        self.assertEqual(d["newlyFailing"]["steps"],
                         [{"family": "tax-card-monthly-preview", "layer": "api", "run": "r-2", "step": "3.2"}])
        snap = d["nextSnapshot"]
        self.assertEqual(snap["families"], {"tax-card-monthly-preview/api": "r-2", "overrides-reset/api": "r-1"})
        st = state.with_snapshot(state.load(self.state_path), NOW, snap["findings"], snap["families"])
        d2 = self.roll(st=st)
        self.assertEqual(d2["newlyFailing"]["steps"], [])
        self.assertEqual(d2["newlyFailing"]["findings"], [])

    def test_stale_run_and_no_evidence(self):
        text = self.catalogue.read_text(encoding="utf-8").replace("| signed | r-1 |", "| signed | r-0 |")
        d = self.roll(catalogue_text=text)
        self.assertEqual(layer(d, "overrides-reset", "api")["state"], "stale-run")
        self.assertTrue(any("overrides-reset" in w and "stale-run" in w for w in d["warnings"]))
        self.assertEqual(d["counts"]["signedPass"], 0)
        (self.results / "overrides-reset" / "run.json").unlink()
        d = self.roll()
        self.assertEqual(layer(d, "overrides-reset", "api")["state"], "no-evidence")
        self.assertTrue(any("overrides-reset" in w and "no-evidence" in w for w in d["warnings"]))
        self.assertEqual(d["counts"]["signedPass"], 0)
        self.assertEqual(d["counts"]["signedNoEvidence"], 2)

    def test_clean_signed_row_passes(self):
        findings = self.results / "tax-card-monthly-preview" / "api" / "findings.json"
        data = json.loads(findings.read_text(encoding="utf-8"))
        data[1]["families"] = ["tax-card-monthly-preview"]
        findings.write_text(json.dumps(data), encoding="utf-8")
        d = self.roll()
        self.assertEqual(layer(d, "overrides-reset", "api")["state"], "pass")
        self.assertEqual(d["counts"]["signedPass"], 1)

    def test_flags_kept(self):
        p = self.results / "overrides-reset" / "run.json"
        run = json.loads(p.read_text(encoding="utf-8"))
        run.update(inProgress=True, partial=True)
        p.write_text(json.dumps(run), encoding="utf-8")
        self.assertEqual(layer(self.roll(), "overrides-reset", "api")["flags"], ["in-progress", "partial"])

    def test_unsigned_rows_never_read_results(self):
        bad = {"id": "r-9", "audit": {"notAPass": 5}, "newlyFailing": ["1.1"]}
        for sub in ("journal", "journal/api"):
            (self.results / sub).mkdir(parents=True, exist_ok=True)
            (self.results / sub / "run.json").write_text(json.dumps(bad), encoding="utf-8")
            (self.results / sub / "findings.json").write_text("not json", encoding="utf-8")
        base = self.roll()["counts"]["signedFail"]
        d = self.roll()
        self.assertEqual(layer(d, "journal", "api")["state"], "open")
        self.assertEqual(d["counts"]["signedFail"], base)
        self.assertFalse(any(s["family"] == "journal" for s in d["newlyFailing"]["steps"]))

    def test_golden_unavailable_rate_text(self):
        d = self.roll()
        self.assertEqual(d["golden"]["rateText"], "no golden results")
        self.assertFalse(d["golden"]["available"])
        self.assertTrue(any("golden" in w for w in d["warnings"]))

    def test_golden_rate_text(self):
        d = self.roll(golden_result=golden.load(trx=TRX, golden_dir=GOLDEN))
        self.assertEqual(d["golden"]["rateText"], "8 of 11 cases agree (73 %)")
        g = [f for f in d["findings"] if f["source"] == "golden"]
        self.assertEqual(len(g), 2)
        for f in g:
            self.assertTrue(f["bugDraft"]["summary"].startswith("Bug:"))
        self.assertEqual(by_id(d)["F-a1b2c3"]["bugDraft"]["summary"], "Bug: rsk-2026-09 tax.withheld")
        self.assertEqual(by_id(d)["F-a1b2c3"]["bugDraft"]["whereToStart"],
                         "not yet located (pure core: Acme.Payroll.Calc.Tax)")
        self.assertFalse(any("golden" in w for w in d["warnings"]))

    def test_unknown_severity_raises(self):
        p = self.results / "tax-card-monthly-preview" / "api" / "findings.json"
        p.write_text(p.read_text(encoding="utf-8").replace('"cosmetic"', '"urgent"'), encoding="utf-8")
        with self.assertRaises(rollup.RollupError):
            self.roll()

    def test_unknown_state_raises(self):
        st = state.load(self.state_path)
        st["findings"]["a-step-3.2"] = {"state": "hidden"}
        with self.assertRaises(rollup.RollupError):
            self.roll(st=st)

    def test_cli_writes_dashboard_json(self):
        out = self.dir / "dashboard.json"
        rc, stdout, err = run_script("rollup.py", "payroll", self.catalogue, "--results", self.results,
                                     "--trx", TRX, "--golden", GOLDEN, "--state", self.state_path,
                                     "--out", out, "--store", "db")
        self.assertEqual(rc, 0, err)
        d = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(d["stateStore"], "db")
        self.assertEqual(stdout.strip(), "4 families, 5 findings (3 open), 3 newly failing")
        before = self.state_path.read_text(encoding="utf-8")
        self.assertEqual(json.loads(before)["snapshot"]["families"], {"tax-card-monthly-preview/api": "r-1"})
        rc, _, err = run_script("rollup.py", "payroll", self.catalogue, "--results", self.results,
                                "--state", self.state_path, "--out", out, "--save-snapshot")
        self.assertEqual(rc, 0, err)
        snap = json.loads(self.state_path.read_text(encoding="utf-8"))["snapshot"]
        self.assertEqual(snap["families"]["tax-card-monthly-preview/api"], "r-2")
        self.assertIn("gone-1", json.loads(self.state_path.read_text(encoding="utf-8"))["findings"])
        rc, _, err = run_script("rollup.py", "payroll", self.dir / "nope.md", "--results", self.results,
                                "--out", out)
        self.assertEqual(rc, 2)
        self.assertTrue(err.startswith("error:"))


if __name__ == "__main__":
    unittest.main()
