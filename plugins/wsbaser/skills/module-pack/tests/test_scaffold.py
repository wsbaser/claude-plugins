import json
import re
import tempfile
import unittest
from pathlib import Path

from helpers import run_script
from check_oracle import check
from miniyaml import load_file
from oracle import find_pack

CORE = "_7c.Inventory.Costing.FifoCosting.Plan"
INPUT = "_7c.Inventory.Costing.CostingInput"


class Repo:
    """A throwaway BE + FE layout for one module."""

    def __init__(self, module="inventory", tests_name="7c.Inventory.Tests"):
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.be = root / "be"
        self.fe = root / "fe"
        self.tests = self.be / "Inventory Module" / tests_name
        self.tests.mkdir(parents=True)
        self.fe.mkdir()
        (self.tests / f"{tests_name}.csproj").write_text("<Project Sdk=\"Microsoft.NET.Sdk\">\n</Project>\n")
        self.module = module
        self.golden = self.tests / "Golden"
        self.accept = self.fe / "tests" / "acceptance" / module

    def init(self, *extra, core=CORE, input_type=INPUT):
        args = ["init", self.module, "--tests", self.tests, "--fe", self.fe]
        if core:
            args += ["--pure-core", core]
        if input_type:
            args += ["--input-type", input_type]
        return run_script("scaffold.py", *args, *extra)

    def status(self):
        return run_script("scaffold.py", "status", self.module, "--tests", self.tests, "--fe", self.fe)

    def close(self):
        self._tmp.cleanup()


def fill_everything(repo):
    """Replace every placeholder the way a finished pack would look."""
    oracle = repo.golden / "oracle.yaml"
    text = oracle.read_text(encoding="utf-8")
    text = text.replace('"TODO: name the document the rows are typed from"', '"IAS 2 textbook"')
    text = text.replace('"TODO-1"', '"fifo-1"')
    text = text.replace('"TODO: document, page and example number"', '"Textbook p. 12 ex. 3"')
    text = text.replace('retrievedAt: "TODO"', "retrievedAt: 2026-11-30")
    text = text.replace('{rateYear: "TODO"}', "{rateYear: 2026}")
    text = text.replace("TODO.ResultPath: 0", "Totals.Cost: 1200")
    oracle.write_text(text, encoding="utf-8")
    (repo.golden / "templates" / "input.json").write_text('{"Year": "{{rateYear}}"}', encoding="utf-8")
    inv = next(repo.golden.glob("*InvariantTests.cs"))
    inv.write_text(re.sub(r"\s*//\s*TODO.*|\(Skip = \"TODO[^\"]*\"\)", "", inv.read_text()), encoding="utf-8")
    src = repo.accept / "oracle" / "sources" / "sources.md"
    src.write_text("# sources\n\n| Source | Kind |\n|---|---|\n| IAS 2 | worked-example |\n", encoding="utf-8")
    layout = repo.accept / "coverage-layout.json"
    if layout.exists():
        data = json.loads(layout.read_text())
        for cat in data.values():
            cat["dirs"] = ["src"]
            cat.pop("_todo", None)
            if "glob" in cat:
                cat["glob"] = cat["glob"].replace("TODO", "Stock")
        layout.write_text(json.dumps(data), encoding="utf-8")
    csproj = next(repo.tests.glob("*.csproj"))
    csproj.write_text(
        '<Project Sdk="Microsoft.NET.Sdk">\n<ItemGroup>\n'
        '<None Update="Golden\\cases\\*.json;Golden\\known.json" CopyToOutputDirectory="PreserveNewest" />\n'
        "</ItemGroup>\n</Project>\n")


class InitTest(unittest.TestCase):
    def setUp(self):
        self.repo = Repo()

    def tearDown(self):
        self.repo.close()

    def test_writes_every_recipe_file(self):
        code, out, err = self.repo.init("--invariant", "Quantity is conserved per product")
        self.assertEqual(code, 0, err)
        for p in [self.repo.golden / "oracle.yaml",
                  self.repo.golden / "templates" / "input.json",
                  self.repo.golden / "InventoryInvariantTests.cs",
                  self.repo.accept / "oracle" / "sources" / "sources.md",
                  self.repo.accept / "coverage-layout.json"]:
            self.assertTrue(p.is_file(), p)
            self.assertIn(f"wrote {p}", out)
        self.assertIn("status", out)

    def test_writes_no_generated_file(self):
        self.repo.init()
        self.assertFalse((self.repo.golden / "cases").exists())
        self.assertFalse((self.repo.golden / "GoldenCaseTests.cs").exists())
        self.assertFalse((self.repo.accept / "catalogue.md").exists())
        self.assertFalse((self.repo.accept / "why.md").exists())

    def test_oracle_names_the_module_and_core_and_is_found(self):
        self.repo.init()
        data = load_file(self.repo.golden / "oracle.yaml")
        self.assertEqual(data["module"], "inventory")
        self.assertEqual(data["pureCore"], {"type": "_7c.Inventory.Costing.FifoCosting", "method": "Plan"})
        self.assertEqual(data["inputType"], INPUT)
        self.assertEqual(Path(find_pack(self.repo.be, "inventory")), self.repo.golden)

    def test_unfilled_oracle_fails_the_check(self):
        self.repo.init()
        self.assertTrue(check(load_file(self.repo.golden / "oracle.yaml"), self.repo.golden))

    def test_filled_oracle_passes_the_check(self):
        self.repo.init()
        fill_everything(self.repo)
        self.assertEqual(check(load_file(self.repo.golden / "oracle.yaml"), self.repo.golden), [])

    def test_invariant_class(self):
        self.repo.init("--invariant", "Quantity is conserved per product",
                       "--invariant", "A reversal restores the prior state!")
        cs = (self.repo.golden / "InventoryInvariantTests.cs").read_text()
        self.assertIn("namespace _7c.Inventory.Tests.Golden;", cs)
        self.assertIn("public class InventoryInvariantTests", cs)
        self.assertIn("public void Quantity_is_conserved_per_product()", cs)
        self.assertIn("public void A_reversal_restores_the_prior_state()", cs)
        self.assertEqual(cs.count('[Fact(Skip = "TODO: write this invariant")]'), 2)
        self.assertIn("// TODO: Quantity is conserved per product", cs)

    def test_default_invariant_placeholder(self):
        self.repo.init()
        cs = (self.repo.golden / "InventoryInvariantTests.cs").read_text()
        self.assertEqual(cs.count("[Fact(Skip"), 1)

    def test_multiword_module_class_name(self):
        repo = Repo(module="fixed-assets", tests_name="7c.FixedAssets.Tests")
        try:
            code, _, err = repo.init(core="_7c.FixedAssets.Depreciation.Calc.Run",
                                     input_type="_7c.FixedAssets.Depreciation.Input")
            self.assertEqual(code, 0, err)
            self.assertTrue((repo.golden / "FixedAssetsInvariantTests.cs").is_file())
        finally:
            repo.close()

    def test_never_overwrites(self):
        self.repo.golden.mkdir()
        (self.repo.golden / "oracle.yaml").write_text("module: inventory\n# mine\n", encoding="utf-8")
        code, out, _ = self.repo.init()
        self.assertEqual(code, 0)
        self.assertEqual((self.repo.golden / "oracle.yaml").read_text(), "module: inventory\n# mine\n")
        self.assertIn(f"kept {self.repo.golden / 'oracle.yaml'} (exists)", out)

    def test_built_in_layout_module_gets_no_layout_file(self):
        repo = Repo(module="payroll", tests_name="7C.Payroll.Tests")
        try:
            code, out, err = repo.init(core="_7C.Payroll.Calculation.PayrollCalculator.Calculate",
                                       input_type="_7C.Payroll.Calculation.PayrollCalculationInput")
            self.assertEqual(code, 0, err)
            self.assertFalse((repo.accept / "coverage-layout.json").exists())
            self.assertIn("built-in coverage layout", out)
        finally:
            repo.close()

    def test_layout_file_shape(self):
        self.repo.init()
        data = json.loads((self.repo.accept / "coverage-layout.json").read_text())
        self.assertEqual(set(data), {"endpoints", "validators", "warnings", "pages", "dialogs"})
        for cat in data.values():
            self.assertIn(cat["repo"], ("be", "fe"))
            self.assertTrue(all("TODO" in d for d in cat["dirs"]))

    def test_fe_only(self):
        code, out, err = run_script("scaffold.py", "init", "inventory", "--fe", self.repo.fe)
        self.assertEqual(code, 0, err)
        self.assertFalse(self.repo.golden.exists())
        self.assertTrue((self.repo.accept / "oracle" / "sources" / "sources.md").is_file())

    def test_input_errors(self):
        cases = [
            (["init", "inventory"], "--tests or --fe"),
            (["init", "Inventory!", "--fe", self.repo.fe], "module"),
            (["init", "inventory", "--tests", self.repo.tests, "--input-type", INPUT], "--pure-core"),
            (["init", "inventory", "--tests", self.repo.tests, "--pure-core", CORE], "--input-type"),
            (["init", "inventory", "--tests", self.repo.tests, "--pure-core", "Plan", "--input-type", INPUT],
             "Type.Method"),
            (["init", "inventory", "--tests", self.repo.be, "--pure-core", CORE, "--input-type", INPUT], ".Tests"),
            (["init", "inventory", "--tests", self.repo.tests, "--pure-core", CORE, "--input-type", INPUT,
              "--invariant", "x", "--invariant", "X"], "duplicate"),
        ]
        for args, needle in cases:
            with self.subTest(args=args[1:3]):
                code, out, err = run_script("scaffold.py", *args)
                self.assertEqual(code, 2, out + err)
                self.assertIn(needle, err)
                self.assertNotIn("Traceback", err)
        self.assertFalse(self.repo.golden.exists())


class StatusTest(unittest.TestCase):
    def setUp(self):
        self.repo = Repo()

    def tearDown(self):
        self.repo.close()

    def test_fresh_scaffold_lists_work_left(self):
        self.repo.init("--invariant", "a", "--invariant", "b")
        code, out, err = self.repo.status()
        self.assertEqual(code, 1, err)
        self.assertRegex(out, r"oracle\.yaml.*todo \(\d+\).*check: \d+ errors")
        self.assertRegex(out, r"InventoryInvariantTests\.cs.*todo \(2 skipped\)")
        self.assertRegex(out, r"input\.json.*todo")
        self.assertRegex(out, r"sources\.md.*todo")
        self.assertRegex(out, r"coverage-layout\.json.*todo")
        self.assertRegex(out, r"csproj.*missing content item")
        self.assertIn("pack: not ready", out)

    def test_missing_files(self):
        code, out, _ = self.repo.status()
        self.assertEqual(code, 1)
        self.assertRegex(out, r"oracle\.yaml.*missing")
        self.assertIn("scaffold.py init", out)

    def test_filled_pack_is_ready(self):
        self.repo.init("--invariant", "a")
        fill_everything(self.repo)
        code, out, err = self.repo.status()
        self.assertEqual(code, 0, out + err)
        self.assertIn("check: OK", out)
        self.assertIn("pack: ready", out)
        self.assertIn("calc-oracle", out)

    def test_bad_yaml_is_reported_not_raised(self):
        self.repo.init()
        (self.repo.golden / "oracle.yaml").write_text("module: [unclosed\n", encoding="utf-8")
        code, out, err = self.repo.status()
        self.assertEqual(code, 1)
        self.assertRegex(out, r"oracle\.yaml.*unreadable")
        self.assertNotIn("Traceback", err)


if __name__ == "__main__":
    unittest.main()
