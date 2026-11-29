#!/usr/bin/env python3
"""Dry-run the seed script named by data.seed in <workdir>/run-data.json.

Usage: python seed.py <workdir> --env <url|local> --dry-run [--timeout SECONDS]

Runs `python <script> seed`, collects every `CREATED <json>` line, then always
runs `python <script> cleanup` with those records (reverse creation order) on
stdin, and writes <workdir>/seed-dryrun.log. The log names neither the
environment URL nor any credential: captured output is redacted first.

Environment: ACCEPTANCE_USER and ACCEPTANCE_PASSWORD are required;
ACCEPTANCE_BASE is required with --env local (a URL sets it); ACCEPTANCE_ALIAS
is passed through when set. Exit 0 when the dry run succeeded, 1 when it
failed, 2 on a usage or setup problem.
"""
import argparse
import hashlib
import json
import os
import re
import secrets
import signal
import subprocess
import sys
from pathlib import Path
from typing import Mapping

LOG_NAME = "seed-dryrun.log"
ESCAPE_ERROR = "data.seed.script must be a relative path inside the workdir"
STALE_ERROR = "seed script changed after the dry run; run it again"
FAILED_ERROR = "seed dry run failed (see seed-dryrun.log)"
REDACT_AS = {
    "ACCEPTANCE_PASSWORD": "[redacted]",
    "ACCEPTANCE_BASE": "[base]",
    "ACCEPTANCE_ALIAS": "[alias]",
    "ACCEPTANCE_USER": "[user]",
}


class UsageError(SystemExit):
    """A setup problem: exits 2; the message is printed to stderr when raised by run_dry_run."""

    def __init__(self, msg):
        super().__init__(2)
        self.msg = msg


def resolve_script(workdir: Path, ref) -> Path:
    """The seed script path for data.seed.script; ValueError when it is not inside the workdir."""
    if not isinstance(ref, str) or not ref.strip():
        raise ValueError(ESCAPE_ERROR)
    p = Path(ref)
    if p.is_absolute() or p.drive or ref.startswith(("/", "\\")):
        raise ValueError(ESCAPE_ERROR)
    root = Path(workdir).resolve()
    full = (root / p).resolve()
    if full == root or not full.is_relative_to(root):
        raise ValueError(ESCAPE_ERROR)
    return full


def sha256_of(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def redact(text: str, values: Mapping) -> str:
    """Replace each non-empty secret value (and a URL's host) with its placeholder.

    Empty values are skipped: replacing "" would splice the placeholder between every character.
    """
    pairs = []
    for name, value in values.items():
        if not value:
            continue
        mark = REDACT_AS.get(name, "[redacted]")
        pairs.append((value, mark))
        if name == "ACCEPTANCE_BASE":
            stripped = value.rstrip("/")
            host = stripped.split("://", 1)[-1].split("/", 1)[0]
            pairs += [(stripped, mark), (host, mark)]
    # Longest first so the full URL wins over its host.
    # The password is always redacted; a one- or two-letter login or host would shred the log.
    keep = {p for p in pairs if p[0] and (p[1] == "[redacted]" or len(p[0]) >= 3)}
    if not keep:
        return text
    # One pass, longest value first: a placeholder already written is never redacted again.
    marks = {}
    for value, mark in sorted(keep, key=lambda p: (-len(p[0]), p[1] != "[redacted]")):
        marks.setdefault(value, mark)
    pattern = re.compile("|".join(re.escape(v) for v in marks))
    return pattern.sub(lambda m: marks[m.group(0)], text)


def _run(script: Path, mode: str, workdir: Path, env: dict, timeout: int, stdin_text=None):
    """Run one mode of the seed script. Returns (exit code or None, output text, timed out)."""
    posix = os.name == "posix"
    try:
        proc = subprocess.Popen(
            [sys.executable, str(script), mode], cwd=str(workdir), env=env,
            stdin=subprocess.PIPE if stdin_text is not None else subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            # Its own process group, so a timeout also kills anything the script started.
            start_new_session=posix,
        )
    except OSError as e:
        return None, f"could not start the script: {e.__class__.__name__}", False
    data = stdin_text.encode("utf-8") if stdin_text is not None else None
    try:
        out, _ = proc.communicate(data, timeout=timeout)
        return proc.returncode, out.decode("utf-8", "replace"), False
    except subprocess.TimeoutExpired:
        try:
            if posix:
                os.killpg(proc.pid, signal.SIGKILL)
            else:
                proc.kill()
        except OSError:
            proc.kill()
        out, _ = proc.communicate()  # the rest of what it printed before the kill
        return None, (out or b"").decode("utf-8", "replace"), True


def _header(mode, code, timed_out, timeout):
    if timed_out:
        return f"> {mode} (timed out after {timeout}s)"
    if code is None:
        return f"> {mode} (did not run)"
    return f"> {mode} (exit {code})"


def _indent(text):
    return [f"  {line}" for line in text.splitlines()]


def _fail(msg):
    print(f"error: {msg}", file=sys.stderr)
    raise UsageError(msg)


def run_dry_run(workdir: Path, env: str, timeout: int = 120, environ: Mapping = os.environ) -> bool:
    """Seed, then always clean up; write <workdir>/seed-dryrun.log. Returns True when both steps succeeded."""
    workdir = Path(workdir)
    values = {k: environ.get(k, "") for k in REDACT_AS}
    if env == "local":
        env_label = "local"
    elif isinstance(env, str) and env.startswith(("http://", "https://")):
        env_label = "remote"
        values["ACCEPTANCE_BASE"] = env
    else:
        _fail("--env must be a URL (http:// or https://) or 'local'")
    missing = [k for k in ("ACCEPTANCE_BASE", "ACCEPTANCE_USER", "ACCEPTANCE_PASSWORD") if not values[k]]
    if missing:
        _fail(f"missing environment variables: {', '.join(missing)}")

    run_data = workdir / "run-data.json"
    try:
        d = json.loads(run_data.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        _fail(f"cannot read {run_data}: {e.__class__.__name__}")
    seed_cfg = (d.get("data") or {}).get("seed") if isinstance(d, dict) else None
    if not isinstance(seed_cfg, dict) or "script" not in seed_cfg:
        _fail("run-data.json has no data.seed.script")
    ref = seed_cfg["script"]
    try:
        script = resolve_script(workdir, ref)
    except ValueError as e:
        _fail(str(e))
    if not script.is_file():
        _fail(f"data.seed.script '{ref}' not found")

    log_path = workdir / LOG_NAME
    log_path.unlink(missing_ok=True)  # never leave an older log standing for this run
    digest = sha256_of(script)
    suffix = "DRY" + secrets.token_hex(2)
    child_env = {k: v for k, v in os.environ.items() if not k.startswith("ACCEPTANCE_")}
    child_env.update({k: v for k, v in values.items() if v})
    child_env["ACCEPTANCE_SUFFIX"] = suffix
    # Without this a killed (timed-out) script loses its buffered CREATED lines.
    child_env["PYTHONUNBUFFERED"] = "1"

    code, out, seed_timed_out = _run(script, "seed", workdir, child_env, timeout)
    records, bad_lines = [], 0
    for line in out.splitlines():
        if line.startswith("CREATED "):
            try:
                records.append(json.loads(line[len("CREATED "):]))
            except ValueError:
                bad_lines += 1
    c_code, c_out, c_timed_out = _run(script, "cleanup", workdir, child_env, timeout,
                                      stdin_text=json.dumps(list(reversed(records))))
    # Records come from the raw output; only what goes into the log is redacted.
    out, c_out = redact(out, values), redact(c_out, values)

    ok = code == 0 and c_code == 0 and not seed_timed_out and not c_timed_out and not bad_lines
    lines = ["seed dry run", f"script: {Path(ref).as_posix()}", f"sha256: {digest}", f"env: {env_label}",
             f"suffix: {suffix}", _header("seed", code, seed_timed_out, timeout), *_indent(out),
             f"created: {len(records)}"]
    if bad_lines:
        lines.append(f"unreadable CREATED lines: {bad_lines} (not cleaned up)")
    lines += [_header("cleanup", c_code, c_timed_out, timeout), *_indent(c_out),
              f"result: {'ok' if ok else 'failed'}"]
    # Only the captured output is redacted (above): the structure lines hold no environment
    # values, and redacting them would let a short login or password corrupt the digest or result.
    log_path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return ok


def check_log_structure(log_text: str) -> list:
    """Errors for a log that is not a dry-run log or did not succeed (no script comparison)."""
    lines = log_text.splitlines() if isinstance(log_text, str) else []
    if not lines or lines[0] != "seed dry run":
        return [f"{LOG_NAME} is not a seed dry-run log; run scripts/seed.py <workdir> --env <url|local> --dry-run"]
    results = [l for l in lines if l.startswith("result: ")]
    if not results or results[-1] != "result: ok" or lines[-1] != "result: ok":
        return [FAILED_ERROR]
    return []


def check_log(log_text: str, script_path: Path) -> list:
    """Errors that make a dry-run log unusable for the page (malformed, failed, or stale)."""
    errors = check_log_structure(log_text)
    if errors and errors[0].startswith(f"{LOG_NAME} is not"):
        return errors
    lines = log_text.splitlines()
    shas = [l[len("sha256: "):] for l in lines if l.startswith("sha256: ")]
    try:
        current = sha256_of(script_path)
    except OSError:
        current = None
    if not shas or shas[0] != current:
        errors.append(STALE_ERROR)
    return errors


def main(argv=None):
    p = argparse.ArgumentParser(description="Dry-run the data.seed script of a run-data workdir.")
    p.add_argument("workdir")
    p.add_argument("--env", required=True, help="the environment URL, or 'local' to use ACCEPTANCE_BASE")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--timeout", type=int, default=120, help="seconds per script step (default 120)")
    a = p.parse_args(argv)
    if not a.dry_run:
        print("error: only --dry-run is implemented here; live seeding belongs to acceptance-verify", file=sys.stderr)
        sys.exit(2)
    if a.timeout <= 0:
        print("error: --timeout must be a positive number of seconds", file=sys.stderr)
        sys.exit(2)
    ok = run_dry_run(Path(a.workdir), a.env, timeout=a.timeout)
    print(f"{'ok' if ok else 'failed'}: wrote {Path(a.workdir) / LOG_NAME}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
