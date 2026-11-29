"""Shared helpers for the acceptance-prepare tests (standard library only)."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
SCRIPTS = SKILL_DIR / "scripts"
FIXTURES = Path(__file__).resolve().parent / "fixtures"

if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))


def load(name):
    """Read tests/fixtures/<name>.json."""
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


def run_build(fixture_name, tmp, extra_files=()):
    """Copy the fixture (and any extra files, e.g. seed logs) into tmp and run build.py.

    Returns (exit_code, stdout). The page is written to <tmp>/out.html.
    """
    tmp = Path(tmp)
    shutil.copy(FIXTURES / f"{fixture_name}.json", tmp / f"{fixture_name}.json")
    for extra in extra_files:
        shutil.copy(FIXTURES / extra, tmp / Path(extra).name)
    proc = subprocess.run(
        [sys.executable, str(SCRIPTS / "build.py"), str(tmp / f"{fixture_name}.json"), str(tmp / "out.html")],
        capture_output=True, text=True, encoding="utf-8",
    )
    return proc.returncode, proc.stdout
