import pathlib
import sys
import unittest
from decimal import Decimal

HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "scripts"))

import miniyaml  # noqa: E402
from expand import TemplateError, apply_derived, render, render_form, var_rows  # noqa: E402

PACK = HERE / "fixtures" / "pack" / "Golden"


class ExpandTests(unittest.TestCase):
    def test_grid_product_order(self):
        src = {"grid": {"a": [1, 2], "b": [3]}, "rows": [{"a": 9, "b": 9}]}
        self.assertEqual(var_rows(src), [{"a": 1, "b": 3}, {"a": 2, "b": 3}, {"a": 9, "b": 9}])

    def test_empty_grid_and_duplicates(self):
        src = {"grid": {}, "rows": [{"a": 1}, {"a": 1}, {"a": 2}]}
        self.assertEqual(var_rows(src), [{"a": 1}, {"a": 2}])
        self.assertEqual(var_rows({"rows": [{"a": 1}]}), [{"a": 1}])

    def test_source_rate_year_and_derived(self):
        src = {"rateYear": 2026, "derived": {"pensionRate": "pension / 100"}, "rows": [{"pension": 4}]}
        (row,) = var_rows(src)
        self.assertEqual(row["pensionRate"], Decimal("0.04"))
        self.assertEqual(row["rateYear"], 2026)

    def test_row_rate_year_wins(self):
        src = {"rateYear": 2026, "rows": [{"rateYear": 2025}]}
        self.assertEqual(var_rows(src), [{"rateYear": 2025}])

    def test_derived_integral_becomes_int_and_chains(self):
        out = apply_derived({"card": 100}, {"share": "card / 100", "twice": "-(share + 1) * 2"})
        self.assertEqual(out["share"], 1)
        self.assertIsInstance(out["share"], int)
        self.assertEqual(out["twice"], -4)

    def test_derived_overwrites_existing(self):
        self.assertEqual(apply_derived({"a": 1}, {"a": "a + 1"})["a"], 2)

    def test_derived_rejects_calls(self):
        for expr in ("__import__('os')", "a ** 2", "a.real", "1 +"):
            with self.assertRaises(TemplateError, msg=expr):
                apply_derived({"a": 1}, {"x": expr})

    def test_derived_unknown_name_and_zero_division(self):
        with self.assertRaises(TemplateError):
            apply_derived({}, {"x": "nope + 1"})
        with self.assertRaises(TemplateError):
            apply_derived({"a": 1}, {"x": "a / 0"})

    def test_render_typed_and_embedded(self):
        self.assertEqual(
            render({"x": "{{laun}}", "k": "{{laun}}-{{pension}}"}, {"laun": 600000, "pension": 4}),
            {"x": 600000, "k": "600000-4"},
        )

    def test_render_lists_and_decimal_text(self):
        out = render(["{{r}}", {"s": "v={{r}}"}, 5], {"r": Decimal("0.50")})
        self.assertEqual(out, [Decimal("0.50"), {"s": "v=0.5"}, 5])

    def test_render_unknown_var(self):
        with self.assertRaises(TemplateError) as cm:
            render({"x": "{{missing}}"}, {})
        self.assertEqual(str(cm.exception), "unknown variable 'missing'")

    def test_render_form_strings_and_separator(self):
        form = {"R": "{{r}}", "L": "{{l}}"}
        vars_ = {"r": Decimal("0.5"), "l": 600000}
        self.assertEqual(render_form(form, vars_, ","), {"R": "0,5", "L": "600000"})

    def test_render_form_keeps_text_and_bool_plain(self):
        out = render_form({"a": "x.y", "b": "{{f}}", "c": "1.5"}, {"f": True}, ",")
        self.assertEqual(out, {"a": "x.y", "b": "True", "c": "1.5"})

    def test_pack_source_rows(self):
        oracle = miniyaml.load_file(PACK / "oracle.yaml")
        source = next(s for s in oracle["sources"] if s["id"] == "rsk")
        rows = var_rows(source)
        self.assertEqual(
            rows,
            [{"rateYear": 2026, "laun": 600000, "pension": 4, "card": 100,
              "pensionRate": Decimal("0.04"), "cardShare": 1}],
        )
        self.assertIsInstance(rows[0]["cardShare"], int)


if __name__ == "__main__":
    unittest.main()
