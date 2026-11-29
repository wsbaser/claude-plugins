"""Mutation check: change one line of a product file, expect the golden tests to fail, restore exactly."""
import argparse
import datetime
import hashlib
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))

import protocol  # noqa: E402

DETECTED, NOT_DETECTED = "DETECTED", "NOT_DETECTED"
INCONCLUSIVE, REVERT_DIFFERS = "INCONCLUSIVE", "REVERT_DIFFERS"

Runner = Callable[[], "tuple[int, str]"]


@dataclass
class Mutation:
    file: Path
    find: str
    replace: str


class MutationError(ValueError):
    pass


def _backup(m: Mutation) -> Path:
    return Path(str(m.file) + ".golden-mutate.bak")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _validate(m: Mutation) -> bytes:
    """Check every refusal condition without touching anything; return the file bytes."""
    if "\n" in m.find or "\r" in m.find or "\n" in m.replace or "\r" in m.replace:
        raise MutationError("find and replace must be single-line (no newline)")
    if not m.find:
        raise MutationError("find must not be empty")
    if m.find == m.replace:
        raise MutationError("find and replace are identical")
    bak = _backup(m)
    if bak.exists():
        raise MutationError(
            f"{bak} exists: a previous run did not finish. Restore with "
            f"`git checkout -- {m.file}` and delete the backup")
    data = Path(m.file).read_bytes()
    count = data.count(m.find.encode("utf-8"))
    if count == 0:
        raise MutationError(f"find text not present in {m.file}")
    if count > 1:
        raise MutationError(f"find text occurs {count} times in {m.file}; it must be unique")
    return data


def apply_mutation(m: Mutation) -> str:
    data = _validate(m)
    bak = _backup(m)
    shutil.copyfile(m.file, bak)
    try:
        Path(m.file).write_bytes(data.replace(m.find.encode("utf-8"), m.replace.encode("utf-8")))
    except BaseException:
        try:  # best effort: put the original back and drop the backup
            Path(m.file).write_bytes(data)
            bak.unlink()
        except OSError:
            pass
        raise
    return _sha(data)


def revert(m: Mutation, original_sha: str) -> None:
    bak = _backup(m)
    try:
        data = bak.read_bytes()
    except FileNotFoundError:
        raise MutationError(
            f"backup {bak} is missing; {m.file} may still be mutated. "
            f"Restore with `git checkout -- {m.file}`") from None
    Path(m.file).write_bytes(data)
    if _sha(data) != original_sha:
        raise MutationError(f"restored {m.file} hash {_sha(data)} != original {original_sha}")
    bak.unlink()


def dotnet_runner(project: Path, test_filter: str = "GoldenCaseTests",
                  dotnet: str = "dotnet") -> Runner:
    def run():
        def go(cmd):
            p = subprocess.run(cmd, capture_output=True, text=True, check=False)
            return p.returncode, (p.stdout or "") + (p.stderr or "")

        # Forced rebuild so the mutated source is always compiled; `dotnet test` has no
        # --no-incremental flag, `dotnet build` does.
        code, out = go([dotnet, "build", str(project), "--no-incremental"])
        if code != 0:
            return code, out
        code2, out2 = go([dotnet, "test", str(project), "--no-build", "--filter", test_filter])
        return code2, out + out2
    return run


_FAILED = re.compile(r"Failed:\s+(\d+)")


def _keys(output):
    return {(f.kind, f.case_id, f.path) for f in protocol.parse_failures(output)}


def _failed_count(output):
    m = _FAILED.search(output)
    return int(m.group(1)) if m else 0


def _build_broken(output):
    return any(s in output for s in ("error CS", "error MSB", "error NETSDK", "Build FAILED"))


def _unreadable(code, output):
    """Non-zero exit with nothing the protocol can read: not a verdict on the tests."""
    return code != 0 and not _keys(output) and not _FAILED.search(output)


def _fmt(keys):
    return [f"  {k}|{c}|{p}" for k, c, p in sorted(keys)] or ["  (none)"]


def _write_log(log_path, today, m, sections, verdict):
    lines = [f"date: {today}", f"file: {m.file}", f"find: {m.find}", f"replace: {m.replace}"]
    for title, body in sections:
        lines.append(f"{title}:")
        lines.extend(body)
    lines.append(f"verdict: {verdict}")
    Path(log_path).write_bytes(("\n".join(lines) + "\n").encode("utf-8"))


def run_check(m: Mutation, runner: Runner, log_path: Path, today: str) -> str:
    _validate(m)  # refusals happen before anything is run or touched
    base_code, base_out = runner()
    base_keys, base_failed = _keys(base_out), _failed_count(base_out)
    sections = [("baseline failures", _fmt(base_keys) + [f"  failed count: {base_failed}"])]
    if _build_broken(base_out) or _unreadable(base_code, base_out):
        sections.append(("note", ["  baseline build error or no readable test result; "
                                  "nothing was mutated"]))
        _write_log(log_path, today, m, sections, INCONCLUSIVE)
        return INCONCLUSIVE

    sha = apply_mutation(m)
    revert_err = None
    runner_exc = None
    try:
        mut_code, mut_out = runner()
    except BaseException as e:
        runner_exc = e
    try:
        revert(m, sha)
    except MutationError as e:
        revert_err = e
    if runner_exc is not None:
        if revert_err is not None:
            runner_exc.add_note(f"ALSO the revert failed, {m.file} may be left mutated: {revert_err}")
        raise runner_exc
    mut_keys, mut_failed = _keys(mut_out), _failed_count(mut_out)
    new_keys = mut_keys - base_keys
    sections.append(("mutated failures", _fmt(mut_keys) + [f"  failed count: {mut_failed}"]))
    sections.append(("new failures", _fmt(new_keys)))

    if revert_err is not None:
        sections.append(("revert", [f"  FAILED: {revert_err}"]))
        _write_log(log_path, today, m, sections, REVERT_DIFFERS)
        return REVERT_DIFFERS
    sections.append(("revert", [f"  ok, sha256 {sha}"]))
    _, final_out = runner()
    final_keys, final_failed = _keys(final_out), _failed_count(final_out)
    sections.append(("final failures", _fmt(final_keys) + [f"  failed count: {final_failed}"]))

    if (final_keys, final_failed) != (base_keys, base_failed):
        verdict = REVERT_DIFFERS
    elif _build_broken(mut_out) or _unreadable(mut_code, mut_out):
        verdict = INCONCLUSIVE
    elif new_keys or mut_failed > base_failed:
        verdict = DETECTED
    else:
        verdict = NOT_DETECTED
    _write_log(log_path, today, m, sections, verdict)
    return verdict


_EXIT = {DETECTED: 0, NOT_DETECTED: 1, REVERT_DIFFERS: 1, INCONCLUSIVE: 2}


def main(argv=None, runner=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--file", required=True, type=Path)
    ap.add_argument("--find", required=True)
    ap.add_argument("--replace", required=True)
    ap.add_argument("--project", required=True, type=Path)
    ap.add_argument("--golden", required=True, type=Path)
    ap.add_argument("--filter", default="GoldenCaseTests")
    ap.add_argument("--today", default=None)
    a = ap.parse_args(argv)
    if runner is None:
        if shutil.which("dotnet") is None:
            print("dotnet not found on PATH; nothing was touched", file=sys.stderr)
            return 2
        runner = dotnet_runner(a.project, a.filter)
    today = a.today or datetime.date.today().isoformat()
    m = Mutation(a.file, a.find, a.replace)
    try:
        verdict = run_check(m, runner, a.golden / "mutation.log", today)
    except MutationError as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    print(verdict)
    return _EXIT[verdict]


if __name__ == "__main__":
    sys.exit(main())
