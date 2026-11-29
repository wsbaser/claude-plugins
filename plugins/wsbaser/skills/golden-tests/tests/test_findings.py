import contextlib
import io
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
sys.path.insert(0, str(SKILL / "scripts"))

import findings  # noqa: E402
import jsonio  # noqa: E402
import pack  # noqa: E402
import protocol  # noqa: E402

FIXTURE = HERE / "fixtures" / "pack" / "Golden"
CASE = "rsk-2026#600000-4-100"
KNOWN_CASE = "rsk-2026#300000-4-100"


def mismatch(path="Totals.Tax", actual=113950, case=CASE, expected=113952,
             kind=protocol.MISMATCH):
    return protocol.Failure(kind, case, path, expected, actual)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.golden = self.tmp / "Golden"
        shutil.copytree(FIXTURE, self.golden)
        self.md = self.golden / "findings.md"
        self.pack = pack.load_pack(self.golden)

    def log(self, *failures, name="run.log"):
        p = self.tmp / name
        p.write_text("noise\r\n" + "\r\n".join(protocol.format_line(f) for f in failures) + "\r\n",
                     encoding="utf-8")
        return p


class BuildCase(Base):
    def test_finding_id_is_stable_and_prefixed(self):
        a = findings.finding_id(CASE, "Totals.Tax")
        self.assertEqual(a, findings.finding_id(CASE, "Totals.Tax"))
        self.assertRegex(a, r"^F-[0-9a-f]{6}$")
        self.assertNotEqual(a, findings.finding_id(CASE, "Totals.NetPay"))

    def test_build_findings_splits_the_three_kinds(self):
        m = mismatch()
        u = mismatch(path="Totals.NetPay", actual=None)
        k = mismatch(case=KNOWN_CASE, kind=protocol.KNOWN_CHANGED, actual=5, expected=62000)
        fs, unresolved, changed = findings.build_findings(self.pack, [m, u, k])
        self.assertEqual([f.path for f in fs], ["Totals.Tax"])
        self.assertEqual(fs[0].actual, 113950)
        self.assertEqual(fs[0].source, "rsk")
        self.assertEqual(unresolved, [u])
        self.assertEqual(changed, [k])

    def test_failure_of_known_case_with_mismatch_kind_is_not_a_finding(self):
        fs, un, ch = findings.build_findings(
            self.pack, [mismatch(case=KNOWN_CASE, expected=62000, actual=1)])
        self.assertEqual((fs, un, ch), ([], [], []))

    def test_known_changed_on_unrecorded_path_is_an_open_finding(self):
        k = mismatch(case=KNOWN_CASE, kind=protocol.KNOWN_CHANGED, path="Totals.NetPay",
                     actual=7, expected=9)
        fs, un, ch = findings.build_findings(self.pack, [k])
        self.assertEqual([(f.case_id, f.path, f.actual, f.source) for f in fs],
                         [(KNOWN_CASE, "Totals.NetPay", 7, "rsk")])
        self.assertEqual((un, ch), ([], []))

    def test_known_changed_on_recorded_path_stays_changed(self):
        k = mismatch(case=KNOWN_CASE, kind=protocol.KNOWN_CHANGED, path="Totals.Tax",
                     actual=5, expected=62000)
        fs, _, ch = findings.build_findings(self.pack, [k])
        self.assertEqual((fs, ch), ([], [k]))

    def test_unknown_case_in_log_raises(self):
        with self.assertRaisesRegex(ValueError, "rsk-2026#nope"):
            findings.build_findings(self.pack, [mismatch(case="rsk-2026#nope")])


class AppendCase(Base):
    def test_append_new_writes_entry_with_spec_fields(self):
        fs, _, _ = findings.build_findings(self.pack, [mismatch()])
        self.assertEqual(findings.append_new(self.md, self.pack, fs), (1, 0))
        fid = findings.finding_id(CASE, "Totals.Tax")
        text = self.md.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# Findings\n"))
        self.assertIn(
            f"## {fid}: {CASE} Totals.Tax\n"
            f"- Case: `{CASE}`\n"
            "- Result path: `Totals.Tax`\n"
            "- Expected: 113952 (rsk; test data mirroring the RSK calculator case; retrieved 2026-11-29)\n"
            "- Actual: 113950\n"
            "- Where: not yet located (pure core: _7C.Payroll.Calculation.PayrollCalculator.Calculate); "
            "fill in by reading the calculation\n"
            "- Severity: wrong money\n"
            "- Status: open\n", text)

    def test_append_is_idempotent_and_keeps_edits(self):
        fs, _, _ = findings.build_findings(self.pack, [mismatch()])
        findings.append_new(self.md, self.pack, fs)
        text = self.md.read_text(encoding="utf-8")
        edited = text.replace("not yet located (pure core: _7C.Payroll.Calculation.PayrollCalculator.Calculate); "
                              "fill in by reading the calculation", "Tax.cs line 40")
        self.assertNotEqual(text, edited)
        self.md.write_text(edited, encoding="utf-8")
        self.assertEqual(findings.append_new(self.md, self.pack, fs), (0, 1))
        self.assertEqual(self.md.read_text(encoding="utf-8"), edited)


class MarkKnownCase(Base):
    def _add(self, *fl):
        fs, _, _ = findings.build_findings(self.pack, list(fl))
        findings.append_new(self.md, self.pack, fs)
        return [f.id for f in fs]

    def test_mark_known_sets_case_and_known_json(self):
        (fid,) = self._add(mismatch())
        findings.mark_known(self.golden, fid)
        cases = jsonio.load_file(self.golden / "cases" / "rsk-2026.json")
        case = next(c for c in cases if c["id"] == CASE)
        self.assertEqual(case["known"], fid)
        self.assertEqual(jsonio.load_file(self.golden / "known.json")[CASE], {"Totals.Tax": 113950})
        loaded = pack.load_pack(self.golden)
        self.assertEqual(loaded.known[CASE], {"Totals.Tax": 113950})
        before = (self.golden / "cases" / "rsk-2026.json").read_text(encoding="utf-8")
        findings.mark_known(self.golden, fid)
        self.assertEqual(before, (self.golden / "cases" / "rsk-2026.json").read_text(encoding="utf-8"))
        self.assertEqual(jsonio.load_file(self.golden / "known.json")[CASE], {"Totals.Tax": 113950})

    def test_mark_known_second_finding_joins_ids(self):
        a, b = self._add(mismatch(), mismatch(path="Totals.NetPay", actual=1, expected=462048))
        findings.mark_known(self.golden, b)
        findings.mark_known(self.golden, a)
        cases = jsonio.load_file(self.golden / "cases" / "rsk-2026.json")
        case = next(c for c in cases if c["id"] == CASE)
        self.assertEqual(case["known"], ",".join(sorted([a, b])))
        self.assertEqual(pack.load_pack(self.golden).known[CASE],
                         {"Totals.Tax": 113950, "Totals.NetPay": 1})

    def test_second_path_of_known_case_becomes_finding_and_can_be_marked(self):
        a, b = self._add(mismatch(), mismatch(path="Totals.NetPay", actual=1, expected=462048))
        findings.mark_known(self.golden, a)
        pk = pack.load_pack(self.golden)
        k = mismatch(path="Totals.NetPay", actual=1, expected=462048, kind=protocol.KNOWN_CHANGED)
        fs, _, ch = findings.build_findings(pk, [k])
        self.assertEqual(([f.id for f in fs], ch), ([b], []))
        self.assertEqual(findings.append_new(self.md, pk, fs), (0, 1))
        findings.mark_known(self.golden, b)
        cases = jsonio.load_file(self.golden / "cases" / "rsk-2026.json")
        case = next(c for c in cases if c["id"] == CASE)
        self.assertEqual(case["known"], ",".join(sorted([a, b])))

    def test_mark_known_refuses_unknown_id(self):
        self._add(mismatch())
        with self.assertRaises(ValueError):
            findings.mark_known(self.golden, "F-000000")

    def test_mark_known_refuses_missing_file(self):
        with self.assertRaises(ValueError):
            findings.mark_known(self.golden, "F-000000")


class CliCase(Base):
    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = findings.main(list(args))
            except SystemExit as e:
                code = e.code
        return code, out.getvalue(), err.getvalue()

    def test_cli_from_log_reports_unresolved_separately(self):
        log = self.log(mismatch(path="Totals.NetPay", actual=None), mismatch())
        code, out, _ = self.run_cli("from-log", str(self.golden), "--log", str(log))
        self.assertEqual(code, 0)
        self.assertIn("new: 1, already listed: 0", out)
        self.assertIn("UNRESOLVED (mapping problem, not findings)", out)
        self.assertNotIn("Totals.NetPay\n- Case", self.md.read_text(encoding="utf-8"))
        self.assertEqual(self.md.read_text(encoding="utf-8").count("\n## "), 1)
        code, out, _ = self.run_cli("from-log", str(self.golden), "--log", str(log))
        self.assertIn("new: 0, already listed: 1", out)

    def test_cli_mark_known_error_exit_2(self):
        code, _, err = self.run_cli("mark-known", str(self.golden), "F-ffffff")
        self.assertEqual(code, 2)
        self.assertTrue(err.strip())

    def test_cli_mark_known_roundtrip(self):
        log = self.log(mismatch())
        self.run_cli("from-log", str(self.golden), "--log", str(log))
        fid = findings.finding_id(CASE, "Totals.Tax")
        self.assertEqual(self.run_cli("mark-known", str(self.golden), fid)[0], 0)


if __name__ == "__main__":
    unittest.main()
