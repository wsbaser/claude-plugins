import copy
import http.server
import pathlib
import shutil
import sys
import tempfile
import threading
import unittest
from decimal import Decimal

HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "scripts"))

import jsonio  # noqa: E402
import miniyaml  # noqa: E402
from golden import round_krona, validate_case  # noqa: E402
from http_calculator import (drive, fetch_location, fixture_path, parse_isk,  # noqa: E402
                             parse_location, record)

FIX = HERE / "fixtures"
PACK = FIX / "pack" / "Golden"
PINNED = {"Skattstofn": 576000, "ReiknudStadgreidsla": 186444, "GreiddStadgreidsla": 113952,
          "UtborgudLaun": 462048}
(FIXTURE_FILE,) = sorted((PACK / "fixtures" / "rsk").glob("*.json"))
fixture = jsonio.load_file(FIXTURE_FILE)
LOCATION = fixture["location"]


def rsk_source():
    oracle = miniyaml.load_file(PACK / "oracle.yaml")
    return copy.deepcopy(next(s for s in oracle["sources"] if s["id"] == "rsk"))


class FakeFetch:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    def __call__(self, url, form, timeout=30):
        self.calls.append((url, dict(form)))
        return self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]


class TempPack:
    def __enter__(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self.tmp.name) / "Golden"
        shutil.copytree(PACK, self.dir)
        shutil.rmtree(self.dir / "fixtures")
        return self.dir

    def __exit__(self, *exc):
        self.tmp.cleanup()


def written(golden_dir):
    return sorted((golden_dir / "fixtures").rglob("*.json")) if (golden_dir / "fixtures").exists() else []


class ParseTests(unittest.TestCase):
    def test_parse_isk_formats(self):
        self.assertEqual(parse_isk("576000"), 576000)
        self.assertEqual(parse_isk("576.000"), 576000)
        self.assertEqual(parse_isk("186.444,50"), Decimal("186444.50"))
        self.assertEqual(parse_isk("4,5"), Decimal("4.5"))
        self.assertEqual(parse_isk("0.0435"), Decimal("0.0435"))
        self.assertEqual(parse_isk("-1.234"), -1234)
        self.assertEqual(parse_isk("1 234 kr."), 1234)
        self.assertEqual(parse_isk("1 234 kr"), 1234)
        self.assertEqual(parse_isk("1.234.567"), 1234567)
        self.assertEqual(parse_isk("0.035"), Decimal("0.035"))
        self.assertEqual(parse_isk("-0.125"), Decimal("-0.125"))
        self.assertEqual(parse_isk("1234.567"), Decimal("1234.567"))
        for bad in ("", "abc", " kr", "1,2,3", "1.2.3,4.5"):
            with self.assertRaises(ValueError, msg=bad):
                parse_isk(bad)

    def test_parse_location_keeps_text_and_blank(self):
        v = parse_location("/r?A=186.444&B=False&C=&D=4,5")
        self.assertEqual(v, {"A": Decimal(186444), "B": "False", "C": "", "D": Decimal("4.5")})
        self.assertEqual(parse_location("/r"), {})

    def test_rsk_600000_4pct_card100_parses_to_circular_values(self):
        values = parse_location((FIX / "rsk-location-600000-4-100.txt").read_text().strip())
        for name, want in PINNED.items():
            self.assertEqual(round_krona(values[name]), want, name)


class DriveTests(unittest.TestCase):
    def test_drive_uses_cache_and_never_fetches(self):
        def boom(*a, **k): raise AssertionError("fetched")
        r = drive(rsk_source(), PACK, "2026-12-01", fetch=boom)
        self.assertEqual((r.fetched, r.cached, r.errors), (0, 1, []))
        c = r.cases[0]
        self.assertEqual(c["id"], "rsk-2026#600000-4-100")
        self.assertEqual(c["expected"]["Totals.Tax"], 113952)
        self.assertEqual(c["expected"]["Totals.NetPay"], 462048)
        self.assertEqual(c["retrievedAt"], fixture["retrievedAt"])   # not "2026-12-01"
        self.assertEqual(validate_case(c), [])

    def test_cached_case_shape(self):
        src = rsk_source()
        c = drive(src, PACK, "2026-12-01", fetch=None, offline=True).cases[0]
        self.assertEqual(list(c), ["id", "source", "sourceRef", "retrievedAt", "rateYear", "kind",
                                   "input", "expected", "decisions"])
        self.assertEqual(c["sourceRef"], f"{src['request']['url']} fixtures/rsk/{FIXTURE_FILE.name}")
        self.assertEqual(c["expected"]["Lines[code=100].Amount"], 24000)
        self.assertEqual(c["input"], {"RateYear": 2026, "Card": {"Share": 1},
                                      "Pension": {"Rate": Decimal("0.04")},
                                      "Lines": [{"Code": 100, "Amount": 600000}]})
        self.assertEqual((c["kind"], c["rateYear"], c["decisions"]), ("single", 2026, []))

    def test_notes_become_decisions(self):
        src = rsk_source()
        src["notes"] = ["card at 100%"]
        c = drive(src, PACK, "2026-12-01", offline=True).cases[0]
        self.assertEqual(c["decisions"], [{"note": "card at 100%"}])

    def test_miss_fetches_once_writes_dated_fixture_and_sleeps_between(self):
        with TempPack() as golden:
            src = rsk_source()
            src["grid"]["laun"] = [600000, 700000]
            src["request"]["delaySeconds"] = 2
            fake, sleeps = FakeFetch((302, LOCATION)), []
            r = drive(src, golden, "2026-12-01", fetch=fake, sleep=sleeps.append)
            self.assertEqual((r.fetched, r.cached, r.errors), (2, 0, []))
            self.assertEqual(sleeps, [2])
            self.assertEqual([f["Laun"] for _, f in fake.calls], ["600000", "700000"])
            files = written(golden)
            self.assertEqual(len(files), 2)
            for f in files:
                d = jsonio.load_file(f)
                self.assertEqual(d["retrievedAt"], "2026-12-01")
                self.assertEqual(list(d), ["source", "method", "url", "form", "requestHash",
                                           "retrievedAt", "status", "location"])
                self.assertEqual(f, fixture_path(golden, "rsk", d["requestHash"]))
            self.assertEqual([c["retrievedAt"] for c in r.cases], ["2026-12-01"] * 2)

            def boom(*a, **k): raise AssertionError("fetched")
            r2 = drive(src, golden, "2027-01-05", fetch=boom, sleep=sleeps.append)
            self.assertEqual((r2.fetched, r2.cached, r2.errors), (0, 2, []))
            self.assertEqual(sleeps, [2])
            self.assertEqual(r2.cases, r.cases)

    def test_non_302_is_an_error_and_not_cached(self):
        with TempPack() as golden:
            src = rsk_source()
            src["grid"]["laun"] = [600000, 700000, 800000]
            fake = FakeFetch((200, None), (500, None), (302, None))
            r = drive(src, golden, "2026-12-01", fetch=fake, sleep=lambda s: None)
            self.assertEqual(r.cases, [])
            self.assertEqual(r.errors, [
                "600000-4-100: HTTP 200, no result (not cached)",
                "700000-4-100: HTTP 500, no result (not cached)",
                "800000-4-100: HTTP 302, no result (not cached)",
            ])
            self.assertEqual(written(golden), [])

    def test_network_exception_is_a_row_error(self):
        def down(*a, **k): raise OSError("unreachable")
        with TempPack() as golden:
            r = drive(rsk_source(), golden, "2026-12-01", fetch=down)
            self.assertEqual(r.cases, [])
            self.assertEqual(len(r.errors), 1)
            self.assertTrue(r.errors[0].startswith("600000-4-100: "), r.errors)
            self.assertIn("not cached", r.errors[0])
            self.assertEqual(written(golden), [])

    def test_offline_miss_is_an_error(self):
        def boom(*a, **k): raise AssertionError("fetched")
        with TempPack() as golden:
            r = drive(rsk_source(), golden, "2026-12-01", fetch=boom, offline=True)
            self.assertEqual((r.cases, r.fetched, r.cached), ([], 0, 0))
            self.assertEqual(len(r.errors), 1)
            self.assertRegex(r.errors[0], r"^600000-4-100: cache miss [0-9a-f]{16} \(offline\)$")

    def test_missing_mapped_output_is_a_row_error(self):
        src = rsk_source()
        src["mapping"]["Nope"] = "Totals.Other"
        r = drive(src, PACK, "2026-12-01", offline=True)
        self.assertEqual(r.cases, [])
        self.assertEqual(len(r.errors), 1)
        self.assertTrue(r.errors[0].startswith("600000-4-100: "), r.errors)
        self.assertIn("Nope", r.errors[0])

    def test_non_numeric_mapped_output_is_a_row_error(self):
        with TempPack() as golden:
            src = rsk_source()
            fake = FakeFetch((302, "/r?GreiddStadgreidsla=abc&UtborgudLaun=1&Lifeyrissjodur=1"))
            r = drive(src, golden, "2026-12-01", fetch=fake)
            self.assertEqual(r.cases, [])
            self.assertEqual(len(r.errors), 1)
            self.assertIn("GreiddStadgreidsla", r.errors[0])
            self.assertIn("not cached", r.errors[0])
            self.assertEqual(written(golden), [])

    def test_result_without_a_mapped_output_is_not_cached(self):
        with TempPack() as golden:
            fake = FakeFetch((302, "/Villa?msg=error"))
            r = drive(rsk_source(), golden, "2026-12-01", fetch=fake)
            self.assertEqual(r.cases, [])
            self.assertEqual(len(r.errors), 1)
            self.assertIn("missing", r.errors[0])
            self.assertEqual(written(golden), [])
            fake = FakeFetch((302, LOCATION))
            r = drive(rsk_source(), golden, "2026-12-01", fetch=fake)
            self.assertEqual((r.fetched, r.errors), (1, []))
            self.assertEqual(len(written(golden)), 1)

    def test_record_does_not_write_a_result_without_mapped_outputs(self):
        with TempPack() as golden:
            vars = {"rateYear": 2026, "laun": 600000, "pension": 4, "card": 100}
            with self.assertRaises(SystemExit) as cm:
                record(golden / "oracle.yaml", "rsk", vars, "2026-12-01",
                       fetch=FakeFetch((302, "/Villa?msg=error")))
            self.assertIn("not cached", str(cm.exception))
            self.assertEqual(written(golden), [])

    def test_unreadable_fixture_error_names_the_file(self):
        with TempPack() as golden:
            shutil.copytree(PACK / "fixtures", golden / "fixtures")
            FIXTURE_COPY = golden / "fixtures" / "rsk" / FIXTURE_FILE.name
            FIXTURE_COPY.write_text('{"source": "rsk", "loc', encoding="utf-8")

            def boom(*a, **k): raise AssertionError("fetched")
            r = drive(rsk_source(), golden, "2026-12-01", fetch=boom)
            self.assertEqual(r.cases, [])
            self.assertEqual(len(r.errors), 1)
            self.assertIn(f"fixtures/rsk/{FIXTURE_FILE.name}", r.errors[0])


class _Handler(http.server.BaseHTTPRequestHandler):
    seen = []

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0))).decode("ascii")
        self.seen.append(("POST", self.path, body, self.headers.get("User-Agent")))
        self.send_response(302)
        self.send_header("Location", "/r?Laun=1")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        self.seen.append(("GET", self.path, "", self.headers.get("User-Agent")))
        self.send_response(200)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *a):
        pass


class FetchTests(unittest.TestCase):
    def test_fetch_location_does_not_follow_redirect(self):
        _Handler.seen = []
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            url = f"http://127.0.0.1:{server.server_address[1]}/form"
            got = fetch_location(url, {"Laun": "600000", "Rate": "0,04"}, timeout=5)
        finally:
            server.shutdown()
            server.server_close()
            thread.join()
        self.assertEqual(got, (302, "/r?Laun=1"))
        self.assertEqual(len(_Handler.seen), 1, _Handler.seen)
        method, path, body, agent = _Handler.seen[0]
        self.assertEqual((method, path, agent), ("POST", "/form", "calc-oracle/1"))
        self.assertIn("Laun=600000", body.split("&"))
        self.assertFalse(any(m == "GET" for m, *_ in _Handler.seen))


if __name__ == "__main__":
    unittest.main()
