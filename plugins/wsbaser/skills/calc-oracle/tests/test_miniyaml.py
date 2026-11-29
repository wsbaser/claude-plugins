import pathlib
import sys
import tempfile
import unittest
from decimal import Decimal

HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "scripts"))

from miniyaml import YamlError, load, load_file  # noqa: E402


class MiniYaml(unittest.TestCase):
    def test_nested_mapping_sequence_and_scalars(self):
        doc = load("module: payroll\npureCore:\n  type: A.B\n  method: Calculate\nsources:\n  - id: rsk\n    grid:\n      laun: [300000, 600000]\n      rate: 0.0435\n    rows:\n      - {laun: 1, ok: true}\n")
        self.assertEqual(doc["pureCore"], {"type": "A.B", "method": "Calculate"})
        self.assertEqual(doc["sources"][0]["grid"]["laun"], [300000, 600000])
        self.assertEqual(doc["sources"][0]["grid"]["rate"], Decimal("0.0435"))
        self.assertEqual(doc["sources"][0]["rows"][0], {"laun": 1, "ok": True})

    def test_quotes_comments_dates_and_nulls(self):
        doc = load('a: "x # y"  # c\nb: \'{{laun}}-{{pension}}\'\nd: 2026-01-12\ne:\nf: ~\n')
        self.assertEqual(doc, {"a": "x # y", "b": "{{laun}}-{{pension}}", "d": "2026-01-12", "e": None, "f": None})

    def test_rejects_unsupported_with_line_number(self):
        for text, line in (("a: |\n  x\n", 1), ("a: 1\nb: &x 2\n", 2), ("a:\n\tb: 1\n", 2), ("a: 1\na: 2\n", 2)):
            with self.assertRaises(YamlError) as cm:
                load(text)
            self.assertEqual(cm.exception.line, line, text)
            self.assertTrue(str(cm.exception).startswith("line %d: " % line))

    def test_more_rejections(self):
        for text, line in (("a: >\n  x\n", 1), ("a: *x\n", 1), ("a: !t 1\n", 1),
                           ("a: 1\n---\nb: 2\n", 2), ("a:\n  b: 1\n c: 2\n", 3),
                           ("a: 1\n  b: 2\n", 2)):
            with self.assertRaises(YamlError) as cm:
                load(text)
            self.assertEqual(cm.exception.line, line, text)

    def test_dotted_keys_and_quoted_values(self):
        doc = load('expected:\n  Totals.Tax: 113952\n  "Lines[code=100].Amount": 5\nx: "Lines[code=100].Amount"\nt: ["{{laun}}", \'a, b\', c]\nm: {k: "v: w", n: -3, r: -1.50}\n')
        self.assertEqual(doc["expected"], {"Totals.Tax": 113952, "Lines[code=100].Amount": 5})
        self.assertEqual(doc["x"], "Lines[code=100].Amount")
        self.assertEqual(doc["t"], ["{{laun}}", "a, b", "c"])
        self.assertEqual(doc["m"], {"k": "v: w", "n": -3, "r": Decimal("-1.50")})

    def test_sequences_of_mappings_and_same_indent_sequence(self):
        doc = load("a:\n- x\n- y: 1\n  z: 2\nb:\n  - - 1\n    - 2\n  - []\n")
        self.assertEqual(doc, {"a": ["x", {"y": 1, "z": 2}], "b": [[1, 2], []]})

    def test_bool_and_quoted_stay_strings(self):
        doc = load('a: true\nb: "true"\nc: "12"\nd: false\ne: null\n')
        self.assertEqual(doc, {"a": True, "b": "true", "c": "12", "d": False, "e": None})


    def test_load_file_strips_a_bom(self):
        with tempfile.TemporaryDirectory() as d:
            path = pathlib.Path(d) / "oracle.yaml"
            path.write_bytes(b"\xef\xbb\xbfmodule: payroll\n")
            self.assertEqual(load_file(path), {"module": "payroll"})


if __name__ == "__main__":
    unittest.main()
