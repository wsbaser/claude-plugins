import pathlib
import sys
import tempfile
import unittest
from decimal import Decimal

HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "scripts"))

from jsonio import canonical, dumps, load_file, loads, write_file  # noqa: E402


class JsonIo(unittest.TestCase):
    def test_decimal_round_trip_without_float(self):
        self.assertEqual(dumps({"r": Decimal("0.0435"), "n": Decimal("576000.00")}), '{\n  "r": 0.0435,\n  "n": 576000\n}\n')
        self.assertEqual(loads('{"r": 0.0435}')["r"], Decimal("0.0435"))

    def test_canonical_is_key_order_independent(self):
        self.assertEqual(canonical({"b": 1, "a": Decimal("2.50")}), canonical({"a": Decimal("2.5"), "b": 1}))

    def test_canonical_compact_and_large_decimal(self):
        self.assertEqual(canonical({"b": [1, Decimal("1E+3")], "a": "é"}), '{"a":"é","b":[1,1000]}')

    def test_long_decimal_is_not_rounded(self):
        big = Decimal("12345678901234567890123456789.5")
        self.assertEqual(dumps({"x": big}), '{\n  "x": 12345678901234567890123456789.5\n}\n')
        self.assertEqual(canonical([Decimal("1234567890123456789012345678901234567890.100")]),
                         "[1234567890123456789012345678901234567890.1]")

    def test_file_round_trip_keeps_order_and_unicode(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "x.json"
            write_file(p, {"z": "ö", "a": Decimal("1.5")})
            self.assertEqual(p.read_bytes(), '{\n  "z": "ö",\n  "a": 1.5\n}\n'.encode("utf-8"))
            self.assertEqual(load_file(p), {"z": "ö", "a": Decimal("1.5")})


    def test_write_file_is_atomic_and_leaves_no_tmp(self):
        with tempfile.TemporaryDirectory() as d:
            path = pathlib.Path(d) / "x.json"
            write_file(path, {"a": 1})
            before = path.read_bytes()
            with self.assertRaises(ValueError):
                write_file(path, {"a": Decimal("NaN")})
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(sorted(p.name for p in pathlib.Path(d).iterdir()), ["x.json"])

    def test_load_file_strips_a_bom(self):
        with tempfile.TemporaryDirectory() as d:
            path = pathlib.Path(d) / "x.json"
            path.write_bytes(b"\xef\xbb\xbf" + b'{"a": 1.5}')
            self.assertEqual(load_file(path), {"a": Decimal("1.5")})


if __name__ == "__main__":
    unittest.main()
