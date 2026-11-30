"""Tests for scripts/contract_schema, the request-contract schema emitter."""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from helpers import FIXTURES, SCRIPTS

CONTRACT = FIXTURES / "contract"
FIXTURE_SCHEMA = CONTRACT / "schema" / "demo.json"
BUILD_TIMEOUT = 600


def _build(project, out):
    proc = subprocess.run(
        ["dotnet", "build", str(project), "-o", str(out), "-v", "q"],
        capture_output=True, text=True, encoding="utf-8", timeout=BUILD_TIMEOUT,
    )
    return proc


@unittest.skipUnless(shutil.which("dotnet"), "dotnet SDK not installed")
class ContractSchemaEmitter(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.tmp = Path(cls._tmp.name)
        cls.asm = cls.tmp / "asm"
        cls.emitter = cls.tmp / "emitter"
        for project, out in ((CONTRACT / "TestContracts", cls.asm),
                             (SCRIPTS / "contract_schema", cls.emitter)):
            proc = _build(project, out)
            if proc.returncode != 0:
                cls._tmp.cleanup()
                raise AssertionError(
                    f"build of {project} failed:\n{proc.stdout}\n{proc.stderr}")

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def emit(self, *args, assembly=None):
        assembly = assembly or self.asm / "7c.Contracts.Demo.dll"
        proc = subprocess.run(
            ["dotnet", str(self.emitter / "ContractSchema.dll"),
             "--assembly", str(assembly), *map(str, args)],
            capture_output=True, text=True, encoding="utf-8", timeout=120,
        )
        return proc.returncode, proc.stdout, proc.stderr

    def out_dir(self, name):
        path = self.tmp / "out" / name
        path.mkdir(parents=True)
        return path

    def write_overlay(self, name, routes):
        path = self.tmp / name
        path.write_text(json.dumps(routes), encoding="utf-8")
        return path

    def test_emits_the_checked_in_fixture(self):
        out = self.out_dir("fixture")
        rc, stdout, stderr = self.emit("--out", out)
        self.assertEqual(rc, 0, stderr)
        emitted = out / "demo.json"
        self.assertEqual(json.loads(emitted.read_text(encoding="utf-8")),
                         json.loads(FIXTURE_SCHEMA.read_text(encoding="utf-8")))
        self.assertEqual(emitted.read_bytes(), FIXTURE_SCHEMA.read_bytes())
        self.assertIn("demo: 2 routes, 3 types, 2 enums, 1 validators", stdout)

    def test_twice_is_byte_identical(self):
        first, second = self.out_dir("first"), self.out_dir("second")
        for out in (first, second):
            rc, _, stderr = self.emit("--out", out)
            self.assertEqual(rc, 0, stderr)
        self.assertEqual((first / "demo.json").read_bytes(),
                         (second / "demo.json").read_bytes())

    def test_module_flag_names_the_file(self):
        out = self.out_dir("module")
        rc, _, stderr = self.emit("--out", out, "--module", "payroll")
        self.assertEqual(rc, 0, stderr)
        schema = json.loads((out / "payroll.json").read_text(encoding="utf-8"))
        self.assertEqual(schema["module"], "payroll")

    def test_overlay_adds_route(self):
        route = {"method": "DELETE", "path": "api/demo/payslips/{id:int}",
                 "params": {"id": {"type": "integer"}}, "query": {}, "body": None}
        overlay = self.write_overlay("overlay.json", [route])
        out = self.out_dir("overlay")
        rc, _, stderr = self.emit("--out", out, "--routes", overlay)
        self.assertEqual(rc, 0, stderr)
        routes = json.loads((out / "demo.json").read_text(encoding="utf-8"))["routes"]
        self.assertIn(route, routes)
        keys = [(r["method"], r["path"]) for r in routes]
        self.assertGreater(keys.index(("DELETE", "api/demo/payslips/{id:int}")),
                           keys.index(("GET", "api/demo/payslips")))

    def test_overlay_method_is_uppercased(self):
        path = "api/demo/payslips/{employeeId:int}/preview"
        overlay = self.write_overlay("lower-overlay.json", [
            {"method": "post", "path": path, "params": {"employeeId": {"type": "integer"}},
             "query": {}, "body": None}])
        out = self.out_dir("lower")
        rc, _, stderr = self.emit("--out", out, "--routes", overlay)
        self.assertEqual(rc, 0, stderr)
        routes = json.loads((out / "demo.json").read_text(encoding="utf-8"))["routes"]
        preview = [r for r in routes if r["path"] == path]
        self.assertEqual([r["method"] for r in preview], ["POST"])  # replaced the reflected route, not added
        self.assertIsNone(preview[0]["body"])

    def test_overlay_unknown_body_type_fails(self):
        overlay = self.write_overlay("bad-overlay.json", [
            {"method": "PUT", "path": "api/demo/x", "params": {}, "query": {},
             "body": "NoSuchType"}])
        rc, _, stderr = self.emit("--out", self.out_dir("bad"), "--routes", overlay)
        self.assertEqual(rc, 2)
        self.assertIn("NoSuchType", stderr)

    def test_missing_assembly_fails(self):
        rc, _, stderr = self.emit("--out", self.out_dir("missing"),
                                  assembly=self.tmp / "nope.dll")
        self.assertEqual(rc, 2)
        self.assertTrue(stderr.startswith("error:"), stderr)


if __name__ == "__main__":
    unittest.main()
