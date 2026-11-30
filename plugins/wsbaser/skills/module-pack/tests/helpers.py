"""Shared helpers for the module-pack tests (standard library only)."""
import subprocess
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
SKILLS = SKILL_DIR.parent
SCRIPTS = SKILL_DIR / "scripts"
ORACLE_SCRIPTS = SKILLS / "calc-oracle" / "scripts"

for p in (ORACLE_SCRIPTS, SCRIPTS):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))


def run_script(name, *args):
    """Run scripts/<name> with the given args. Returns (returncode, stdout, stderr)."""
    proc = subprocess.run(
        [sys.executable, str(SCRIPTS / name), *map(str, args)],
        capture_output=True, text=True, encoding="utf-8",
    )
    return proc.returncode, proc.stdout, proc.stderr
