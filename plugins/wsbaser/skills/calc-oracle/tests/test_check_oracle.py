import copy
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "scripts"))

from check_oracle import check, is_implemented  # noqa: E402
from miniyaml import load_file  # noqa: E402

PACK_DIR = HERE / "fixtures" / "pack" / "Golden"
PACK = PACK_DIR / "oracle.yaml"
SCRIPT = HERE.parent / "scripts" / "check_oracle.py"


def pack():
    return copy.deepcopy(load_file(PACK))


def m_tiebreaker(o):
    o["tieBreaker"] = "nope"


def m_dup(o):
    o["sources"][1]["id"] = "rsk"


def m_bad_id(o):
    o["sources"][0]["id"] = "RSK"


def m_kind(o):
    o["sources"][0]["kind"] = "oracle"


def m_unknown_key(o):
    o["sources"][0]["mapings"] = {}


def m_target(o):
    o["sources"][0]["mapping"]["GreiddStadgreidsla"] = "totals.tax"


def m_http(o):
    o["sources"][0]["request"]["url"] = "http://reiknivelarws.rsk.is/StadgreidslaForm"


def m_date(o):
    o["sources"][1]["rows"][0]["retrievedAt"] = "2026-13-01"


def m_str_expected(o):
    o["sources"][1]["rows"][0]["expected"]["Totals.Tax"] = "113952"


def m_no_rate_year(o):
    del o["sources"][0]["grid"]["rateYear"]


def m_empty_grid(o):
    o["sources"][0]["grid"] = {}


def m_disagree(o):
    o["knownDisagreements"][0]["sources"] = ["rsk", "ghost"]


class CheckOracleTests(unittest.TestCase):
    def test_pack_oracle_is_valid(self):
        self.assertEqual(check(load_file(PACK), PACK_DIR), [])

    def test_each_rule_reports(self):
        cases = [
            ("tieBreaker", m_tiebreaker, "tieBreaker"),
            ("duplicate id", m_dup, "sources[1].id"),
            ("bad id", m_bad_id, "sources[0].id"),
            ("unknown kind", m_kind, "sources[0].kind"),
            ("unknown key", m_unknown_key, "sources[0].mapings"),
            ("mapping target", m_target, "sources[0].mapping.GreiddStadgreidsla"),
            ("http url", m_http, "sources[0].request.url"),
            ("bad date", m_date, "sources[1].rows[0].retrievedAt"),
            ("str expected", m_str_expected, "sources[1].rows[0].expected.Totals.Tax"),
            ("no rateYear", m_no_rate_year, "sources[0]"),
            ("disagreement source", m_disagree, "knownDisagreements[0].sources"),
            ("empty grid", m_empty_grid, "sources[0].grid"),
        ]
        for name, mutate, path in cases:
            with self.subTest(name):
                o = pack()
                mutate(o)
                errs = check(o, PACK_DIR)
                self.assertTrue(any(path in e for e in errs), (path, errs))

    def test_no_rate_year_message(self):
        o = pack()
        m_no_rate_year(o)
        self.assertTrue(any("rateYear" in e for e in check(o, PACK_DIR)))

    def test_missing_template_file(self):
        o = pack()
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(check(o), [])
            errs = check(o, pathlib.Path(d))
        self.assertTrue(any("sources[0].inputTemplate" in e for e in errs), errs)

    def test_template_must_be_json(self):
        with tempfile.TemporaryDirectory() as d:
            g = pathlib.Path(d)
            (g / "templates").mkdir()
            (g / "templates" / "monthly.json").write_text("{not json")
            errs = check(pack(), g)
        self.assertTrue(any("sources[0].inputTemplate" in e for e in errs), errs)

    def test_is_implemented(self):
        srcs = {s["id"]: s for s in pack()["sources"]}
        self.assertTrue(is_implemented(srcs["rsk"]))
        self.assertTrue(is_implemented(srcs["rsk-601"]))
        self.assertFalse(is_implemented(srcs["efling"]))
        multi = copy.deepcopy(srcs["rsk"])
        multi["request"]["encoding"] = "multipart"
        self.assertFalse(is_implemented(multi))

    def test_cli_exit_codes(self):
        r = subprocess.run([sys.executable, str(SCRIPT), str(PACK)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("OK: 3 sources", r.stdout)
        with tempfile.TemporaryDirectory() as d:
            shutil.copytree(PACK_DIR, pathlib.Path(d) / "Golden")
            p = pathlib.Path(d) / "Golden" / "oracle.yaml"
            p.write_text(p.read_text().replace("tieBreaker: rsk-601", "tieBreaker: ghost"))
            r = subprocess.run([sys.executable, str(SCRIPT), str(p)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 1)
            self.assertIn("tieBreaker", r.stdout)
            p.write_text("module: [unclosed\n  - x\n")
            r = subprocess.run([sys.executable, str(SCRIPT), str(p)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 1)
            self.assertIn("oracle.yaml line", r.stdout)


if __name__ == "__main__":
    unittest.main()
