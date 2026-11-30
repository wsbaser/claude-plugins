"""The roadmap gate: audit.py grades each bad-evidence fixture invalid for the named reason."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import FIXTURES, SCRIPTS

BAD = {
    "bad-no-pair": ("1.1", "api", "no-pair"),
    "bad-shot-window": ("2.1", "ui", "shot-outside-window"),
    "bad-no-contract": ("2.1", "ui", "not-contract-checked"),
    "bad-record": ("1.1", "api", "foreign-record"),
    "bad-credential": ("1.1", "api", "credential"),
}


def audit(name):
    tmp = Path(tempfile.mkdtemp())
    wd = tmp / name
    shutil.copytree(FIXTURES / "audit" / name, wd)
    env = {**os.environ, "AV_CONTRACT_ENFORCED": "1"}
    proc = subprocess.run([sys.executable, str(SCRIPTS / "audit.py"), str(wd)],
                          capture_output=True, text=True, encoding="utf-8", env=env)
    shutil.rmtree(tmp, True)
    return proc


class AuditFixtures(unittest.TestCase):
    def test_bad_fixtures_are_invalid_for_the_named_reason(self):
        for name, (sid, layer, code) in BAD.items():
            with self.subTest(name):
                proc = audit(name)
                self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                self.assertIn(f"{sid} [{layer}]: invalid", proc.stdout)
                self.assertIn(f"  {code}:", proc.stdout)

    def test_weak_clip_is_weak(self):
        out = audit("weak-clip").stdout
        self.assertIn("2.1 [ui]: weak", out)
        self.assertIn("  clip-dropped:", out)

    def test_clean_is_valid_for_every_step(self):
        out = audit("clean").stdout
        grades = re.findall(r"^\S+ \[\w+\]: (\w+)$", out, re.M)
        self.assertEqual(grades, ["valid", "valid"], out)


if __name__ == "__main__":
    unittest.main()
